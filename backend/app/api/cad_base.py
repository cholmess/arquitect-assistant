import json
from pathlib import PurePath
from fastapi import APIRouter,File,Form,HTTPException,UploadFile
from fastapi.responses import Response
from starlette.concurrency import run_in_threadpool
from app.core.cad_base import MAX_DXF,inventory,cad_catalog,export_cad_package,cad_schedule_proposal,cad_schedule_export
from app.core.anchor_drafting import make_overlay
from app.core.cad_execution import run as execute

router=APIRouter()

async def read_cad(file):
    data=await file.read(MAX_DXF+1)
    if len(data)>MAX_DXF:raise HTTPException(413,'Máximo 15 MB de DXF.')
    return PurePath(file.filename or '').name,data

@router.post('/inventory')
async def cad_inventory(file:UploadFile=File(...)):
    try:
        _,data=await read_cad(file)
        return await run_in_threadpool(execute,"inventory",{},[data])
    except HTTPException:raise
    except ValueError as exc:raise HTTPException(422,str(exc)) from exc
    finally:await file.close()

@router.post('/catalog')
async def cad_room_catalog(file:UploadFile=File(...),manifest:str=Form(...)):
    try:
        name,data=await read_cad(file)
        return await run_in_threadpool(execute,"catalog",{"name":name,"config":json.loads(manifest)},[data])
    except HTTPException:raise
    except ValueError as exc:raise HTTPException(422,str(exc)) from exc
    except Exception as exc:raise HTTPException(422,'No se pudo obtener catálogo CAD.') from exc
    finally:await file.close()

def propose(name,data,config,rules):
    return make_overlay(cad_catalog(name,data,config),rules)

@router.post('/propose')
async def cad_propose(file:UploadFile=File(...),manifest:str=Form(...),rules:str=Form(...)):
    try:
        if len(rules)>512*1024:raise HTTPException(413,'Reglas demasiado extensas.')
        name,data=await read_cad(file)
        return await run_in_threadpool(execute,"propose",{"name":name,"config":json.loads(manifest),"rules":json.loads(rules)},[data])
    except HTTPException:raise
    except ValueError as exc:raise HTTPException(422,str(exc)) from exc
    except Exception as exc:raise HTTPException(422,'No se pudo proponer colocaciones CAD.') from exc
    finally:await file.close()

@router.post('/export')
async def cad_export(file:UploadFile=File(...),manifest:str=Form(...),rules:str=Form(...),confirmation_sha256:str=Form(...)):
    try:
        if len(rules)>512*1024:raise HTTPException(413,'Reglas demasiado extensas.')
        name,data=await read_cad(file)
        result=await run_in_threadpool(execute,"export",{"name":name,"config":json.loads(manifest),"rules":json.loads(rules),"confirmed":confirmation_sha256},[data])
        return Response(result,media_type='application/zip',headers={'Content-Disposition':'attachment; filename="copias-cad-documentales.zip"','Cache-Control':'no-store'})
    except HTTPException:raise
    except ValueError as exc:raise HTTPException(422,str(exc)) from exc
    except Exception as exc:raise HTTPException(422,'No se pudo producir copia CAD.') from exc
    finally:await file.close()

async def schedule_args(file,manifest,schedule,templates):
    name,data=await read_cad(file)
    rows=await schedule.read(512*1024+1);temp=await templates.read(256*1024+1)
    if len(rows)>512*1024 or len(temp)>256*1024:raise HTTPException(413,'Cuadro o plantilla demasiado extensos.')
    return name,data,json.loads(manifest),rows,json.loads(temp)

@router.post('/schedule/propose')
async def cad_schedule_preview(file:UploadFile=File(...),manifest:str=Form(...),schedule:UploadFile=File(...),templates:UploadFile=File(...)):
    try:
        name,data,config,rows,temp=await schedule_args(file,manifest,schedule,templates)
        return await run_in_threadpool(execute,"schedule_preview",{"name":name,"config":config,"templates":temp},[data,rows])
    except HTTPException:raise
    except ValueError as exc:raise HTTPException(422,str(exc)) from exc
    except Exception as exc:raise HTTPException(422,'No se pudo generar propuesta por cuadro CAD.') from exc
    finally:
        for f in (file,schedule,templates):await f.close()

@router.post('/schedule/export')
async def cad_schedule_generate(file:UploadFile=File(...),manifest:str=Form(...),schedule:UploadFile=File(...),templates:UploadFile=File(...),confirmation_sha256:str=Form(...)):
    try:
        name,data,config,rows,temp=await schedule_args(file,manifest,schedule,templates)
        data=await run_in_threadpool(execute,"schedule_export",{"name":name,"config":config,"templates":temp,"confirmed":confirmation_sha256},[data,rows])
        return Response(data,media_type='application/zip',headers={'Content-Disposition':'attachment; filename="copias-cad-cuadro.zip"','Cache-Control':'no-store'})
    except HTTPException:raise
    except ValueError as exc:raise HTTPException(422,str(exc)) from exc
    except Exception as exc:raise HTTPException(422,'No se pudo generar cuadro CAD.') from exc
    finally:
        for f in (file,schedule,templates):await f.close()


@router.post('/overlay/preview')
async def direct_overlay_preview(file:UploadFile=File(...),spec:UploadFile=File(...),unit:str=Form(...),level:str=Form(...),confirm_coordinates:bool=Form(...),separate:bool=Form(False)):
    from app.core.cad_base import cad_overlay_preview
    try:
        name,data=await read_cad(file);raw=await spec.read(2*1024*1024+1)
        if len(raw)>2*1024*1024:raise HTTPException(413,'Contrato demasiado extenso.')
        return await run_in_threadpool(execute,"standalone_preview" if separate else "overlay_preview",{"name":name,"unit":unit,"level":level,"spec":json.loads(raw),"confirm_coordinates":confirm_coordinates},[data])
    except HTTPException:raise
    except ValueError as exc:raise HTTPException(422,str(exc)) from exc
    except Exception as exc:raise HTTPException(422,'No se pudo preparar superposición CAD.') from exc
    finally:
        await file.close();await spec.close()


@router.post('/overlay/export')
async def direct_overlay_export(file:UploadFile=File(...),spec:UploadFile=File(...),unit:str=Form(...),level:str=Form(...),confirm_coordinates:bool=Form(...),confirmation_sha256:str=Form(...),separate:bool=Form(False)):
    from app.core.cad_base import cad_overlay_export
    try:
        name,data=await read_cad(file);raw=await spec.read(2*1024*1024+1)
        if len(raw)>2*1024*1024:raise HTTPException(413,'Contrato demasiado extenso.')
        result=await run_in_threadpool(execute,"standalone_export" if separate else "overlay_export",{"name":name,"unit":unit,"level":level,"spec":json.loads(raw),"confirm_coordinates":confirm_coordinates,"confirmed":confirmation_sha256},[data])
        return Response(result,media_type='application/zip',headers={'Content-Disposition':'attachment; filename="overlay-cad-documental.zip"','Cache-Control':'no-store'})
    except HTTPException:raise
    except ValueError as exc:raise HTTPException(422,str(exc)) from exc
    except Exception as exc:raise HTTPException(422,'No se pudo exportar contrato CAD.') from exc
    finally:
        await file.close();await spec.close()


@router.post('/normalize/preview')
async def normalize_preview(file:UploadFile=File(...)):
    try:
        _,data=await read_cad(file)
        return await run_in_threadpool(execute,"normalize_preview",{},[data])
    except HTTPException:raise
    except ValueError as exc:raise HTTPException(422,str(exc)) from exc
    finally:await file.close()

@router.post('/normalize/export')
async def normalize_export(file:UploadFile=File(...),confirmation_sha256:str=Form(...)):
    try:
        _,data=await read_cad(file)
        result=await run_in_threadpool(execute,"normalize_export",{"confirmed":confirmation_sha256},[data])
        return Response(result,media_type='application/zip',headers={'Content-Disposition':'attachment; filename="normalizacion-cad-verificada.zip"','Cache-Control':'no-store'})
    except HTTPException:raise
    except ValueError as exc:raise HTTPException(422,str(exc)) from exc
    finally:await file.close()

@router.post('/annotation/catalog')
async def annotation_catalog(file:UploadFile=File(...),manifest:str=Form(...)):
    try:
        name,data=await read_cad(file)
        return await run_in_threadpool(execute,"annotation_catalog",{"name":name,"config":json.loads(manifest)},[data])
    except HTTPException:raise
    except ValueError as exc:raise HTTPException(422,str(exc)) from exc
    finally:await file.close()

@router.post('/annotation/propose')
async def annotation_propose(file:UploadFile=File(...),manifest:str=Form(...),rules:str=Form(...)):
    try:
        if len(rules)>512*1024:raise HTTPException(413,'Reglas demasiado extensas.')
        name,data=await read_cad(file)
        return await run_in_threadpool(execute,"annotation_propose",{"name":name,"config":json.loads(manifest),"rules":json.loads(rules)},[data])
    except HTTPException:raise
    except ValueError as exc:raise HTTPException(422,str(exc)) from exc
    finally:await file.close()

@router.post('/annotation/export')
async def annotation_export(file:UploadFile=File(...),manifest:str=Form(...),rules:str=Form(...),confirmation_sha256:str=Form(...)):
    try:
        if len(rules)>512*1024:raise HTTPException(413,'Reglas demasiado extensas.')
        name,data=await read_cad(file)
        result=await run_in_threadpool(execute,"annotation_export",{"name":name,"config":json.loads(manifest),"rules":json.loads(rules),"confirmed":confirmation_sha256},[data])
        return Response(result,media_type='application/zip',headers={'Content-Disposition':'attachment; filename="overlay-cad-anotaciones.zip"','Cache-Control':'no-store'})
    except HTTPException:raise
    except ValueError as exc:raise HTTPException(422,str(exc)) from exc
    finally:await file.close()

@router.post('/analysis/preview')
async def original_source_analysis(file:UploadFile=File(...)):
    try:
        name,data=await read_cad(file)
        return await run_in_threadpool(execute,"source_analysis_preview",{"name":name},[data])
    except HTTPException:raise
    except ValueError as exc:raise HTTPException(422,str(exc)) from exc
    finally:await file.close()

@router.post('/calibration/lines')
async def calibration_lines(file:UploadFile=File(...),layer:str=Form(...),source_analysis:str|None=Form(None)):
    try:
        if source_analysis is not None and len(source_analysis)>2048:raise HTTPException(413,'Confirmación demasiado extensa.')
        name,data=await read_cad(file)
        return await run_in_threadpool(execute,"calibration_lines",{"name":name,"layer":layer,"source_analysis":json.loads(source_analysis) if source_analysis is not None else None},[data])
    except HTTPException:raise
    except ValueError as exc:raise HTTPException(422,str(exc)) from exc
    finally:await file.close()

@router.post('/calibration/preview')
async def calibration_preview(file:UploadFile=File(...),request:str=Form(...)):
    try:
        if len(request)>32*1024:raise HTTPException(413,'Solicitud de calibración demasiado extensa.')
        name,data=await read_cad(file)
        return await run_in_threadpool(execute,"calibration_preview",{"name":name,"request":json.loads(request)},[data])
    except HTTPException:raise
    except ValueError as exc:raise HTTPException(422,str(exc)) from exc
    finally:await file.close()

@router.post('/office-titleblock/catalog')
async def office_titleblock_catalog(file:UploadFile=File(...)):
    try:
        _,data=await read_cad(file)
        return await run_in_threadpool(execute,"office_titleblock_catalog",{},[data])
    except HTTPException:raise
    except ValueError as exc:raise HTTPException(422,str(exc)) from exc
    finally:await file.close()


@router.post('/office-titleblock/preview')
async def office_titleblock_preview(file:UploadFile=File(...),request:str=Form(...)):
    try:
        if len(request)>128*1024:raise HTTPException(413,'Selección de viñeta demasiado extensa.')
        _,data=await read_cad(file)
        return await run_in_threadpool(execute,"office_titleblock_preview",{"request":json.loads(request)},[data])
    except HTTPException:raise
    except ValueError as exc:raise HTTPException(422,str(exc)) from exc
    finally:await file.close()


@router.post('/office-titleblock/export')
async def office_titleblock_export(file:UploadFile=File(...),request:str=Form(...),confirmation_sha256:str=Form(...)):
    try:
        if len(request)>128*1024:raise HTTPException(413,'Selección de viñeta demasiado extensa.')
        _,data=await read_cad(file)
        result=await run_in_threadpool(execute,"office_titleblock_export",{"request":json.loads(request),"confirmed":confirmation_sha256},[data])
        return Response(result,media_type='application/zip',headers={'Content-Disposition':'attachment; filename="vineta-nativa-documental.zip"','Cache-Control':'no-store'})
    except HTTPException:raise
    except ValueError as exc:raise HTTPException(422,str(exc)) from exc
    finally:await file.close()

@router.post('/office-titleblock/flat-catalog')
async def office_titleblock_flat_catalog(file:UploadFile=File(...),layout:str=Form(...),layer:str=Form(...)):
    try:
        _,data=await read_cad(file)
        return await run_in_threadpool(execute,"office_titleblock_flat_catalog",{"layout":layout,"layer":layer},[data])
    except HTTPException:raise
    except ValueError as exc:raise HTTPException(422,str(exc)) from exc
    finally:await file.close()
