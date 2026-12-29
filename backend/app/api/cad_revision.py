import json
from pathlib import PurePath

from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from fastapi.responses import Response
from starlette.concurrency import run_in_threadpool

from app.core.cad_revision import MAX_BYTES, MAX_FILES, preview, apply

router=APIRouter()


async def run(files, manifest, action):
    try:
        if not 1<=len(files)<=MAX_FILES:
            raise ValueError("Máximo 12 archivos.")
        config=json.loads(manifest)
        docs=[]
        size=0
        for f in files:
            name=PurePath(f.filename or '').name
            if not name.lower().endswith('.dxf') or '\\' in name:
                raise ValueError("Solo archivos DXF.")
            data=await f.read(MAX_BYTES+1)
            size+=len(data)
            if size>MAX_BYTES:
                raise HTTPException(413,"Máximo 15 MB totales.")
            docs.append((name,data))
        return await run_in_threadpool(action,docs,config)
    except HTTPException:
        raise
    except ValueError as exc:
        raise HTTPException(422,str(exc)) from exc
    except Exception as exc:
        raise HTTPException(422,"No se pudo procesar este paquete DXF.") from exc
    finally:
        for f in files:
            await f.close()


@router.post('/preview')
async def preview_changes(files: list[UploadFile]=File(...), manifest: str=Form(...)):
    return await run(files,manifest,preview)


@router.post('/apply')
async def apply_changes(files: list[UploadFile]=File(...), manifest: str=Form(...)):
    result=await run(files,manifest,apply)
    return Response(result,media_type='application/zip',headers={'Content-Disposition':'attachment; filename="copias-dxf.zip"','Cache-Control':'no-store'})


async def schedule_run(baseline,current,files,manifest,action):
    from app.core.schedule_revision import MAX_CSV_BYTES
    from app.core.ifc_source import MAX_IFC_BYTES, prepare_ifc
    try:
        if not 1<=len(files)<=MAX_FILES:
            raise ValueError("Máximo 12 archivos DXF.")
        extensions=[PurePath(f.filename or '').suffix.lower() for f in (baseline,current)]
        if extensions not in (['.csv','.csv'],['.ifc','.ifc']):
            raise ValueError("Carga dos versiones del mismo formato: CSV o IFC STEP.")
        limit=MAX_IFC_BYTES if extensions[0]=='.ifc' else MAX_CSV_BYTES
        before=await baseline.read(limit+1)
        after=await current.read(limit+1)
        if max(len(before),len(after))>limit:
            raise HTTPException(413,"Máximo 16 MB por IFC o 512 KB por CSV.")
        source_context=None
        if extensions[0]=='.ifc':
            before,after,source_context=await run_in_threadpool(prepare_ifc,before,after)
        config=json.loads(manifest)
        docs=[]
        size=0
        for f in files:
            name=PurePath(f.filename or '').name
            if not name.lower().endswith('.dxf') or '\\' in name:
                raise ValueError("Solo archivos DXF.")
            blob=await f.read(MAX_BYTES+1)
            size+=len(blob)
            if size>MAX_BYTES:
                raise HTTPException(413,"Máximo 15 MB totales de DXF.")
            docs.append((name,blob))
        return await run_in_threadpool(action,before,after,docs,config,source_context)
    except HTTPException:
        raise
    except ValueError as exc:
        raise HTTPException(422,str(exc)) from exc
    except Exception as exc:
        raise HTTPException(422,"No se pudo procesar el cuadro y los DXF.") from exc
    finally:
        for f in [baseline,current,*files]:
            await f.close()


@router.post('/schedule/discover')
async def discover_schedule(baseline: UploadFile=File(...),current: UploadFile=File(...),files: list[UploadFile]=File(...)):
    from app.core.schedule_revision import discover
    return await schedule_run(baseline,current,files,'{}',lambda b,c,f,_,ctx:discover(b,c,f,ctx))


@router.post('/schedule/preview')
async def schedule_preview(baseline: UploadFile=File(...),current: UploadFile=File(...),files: list[UploadFile]=File(...),manifest: str=Form(...)):
    from app.core.schedule_revision import preview_schedule
    return await schedule_run(baseline,current,files,manifest,preview_schedule)


@router.post('/schedule/apply')
async def schedule_apply(baseline: UploadFile=File(...),current: UploadFile=File(...),files: list[UploadFile]=File(...),manifest: str=Form(...)):
    from app.core.schedule_revision import apply_schedule
    data=await schedule_run(baseline,current,files,manifest,apply_schedule)
    return Response(data,media_type='application/zip',headers={'Content-Disposition':'attachment; filename="copias-dxf-cuadro.zip"','Cache-Control':'no-store'})


@router.post('/reissue/inspect')
async def reissue_inspect(archive: UploadFile=File(...)):
    from app.core.reissue import MAX_ARCHIVE_BYTES,inspect_archive
    try:
        data=await archive.read(MAX_ARCHIVE_BYTES+1)
        return await run_in_threadpool(inspect_archive,data)
    except ValueError as exc:
        raise HTTPException(422,str(exc)) from exc
    finally:
        await archive.close()


async def reissue_run(archive,files,manifest,action):
    from app.core.reissue import MAX_ARCHIVE_BYTES,MAX_PDF_BYTES
    try:
        if not 1<=len(files)<=MAX_FILES:
            raise ValueError("Máximo 12 PDF.")
        data=await archive.read(MAX_ARCHIVE_BYTES+1)
        config=json.loads(manifest)
        docs=[];size=0
        for f in files:
            name=PurePath(f.filename or '').name
            pdf=await f.read(MAX_PDF_BYTES+1)
            size+=len(pdf)
            if size>MAX_PDF_BYTES:
                raise HTTPException(413,"Máximo 50 MB de PDF.")
            docs.append((name,pdf))
        return await run_in_threadpool(action,data,docs,config)
    except HTTPException:
        raise
    except ValueError as exc:
        raise HTTPException(422,str(exc)) from exc
    except Exception as exc:
        raise HTTPException(422,"No se pudo verificar el paquete.") from exc
    finally:
        for f in [archive,*files]:
            await f.close()


@router.post('/reissue/verify')
async def reissue_verify(archive: UploadFile=File(...),files: list[UploadFile]=File(...),manifest: str=Form(...)):
    from app.core.reissue import verify_reissue
    return await reissue_run(archive,files,manifest,verify_reissue)


@router.post('/reissue/package')
async def reissue_package(archive: UploadFile=File(...),files: list[UploadFile]=File(...),manifest: str=Form(...)):
    from app.core.reissue import package_reissue
    data=await reissue_run(archive,files,manifest,package_reissue)
    return Response(data,media_type='application/zip',headers={'Content-Disposition':'attachment; filename="reemision-para-revision.zip"','Cache-Control':'no-store'})
