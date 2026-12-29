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
