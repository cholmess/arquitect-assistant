import json
from pathlib import PurePath
from fastapi import APIRouter,File,Form,HTTPException,UploadFile
from fastapi.responses import Response
from starlette.concurrency import run_in_threadpool
from app.core.plan_compiler import MAX_FILE,MAX_TOTAL,compile_plans

router=APIRouter()

@router.post('/generate')
async def generate(files: list[UploadFile]=File(...),manifest: str=Form(...)):
    try:
        if not 1<=len(files)<=6:raise ValueError('Máximo seis modelos IFC.')
        docs=[];size=0
        for f in files:
            name=PurePath(f.filename or '').name
            blob=await f.read(MAX_FILE+1);size+=len(blob)
            if len(blob)>MAX_FILE or size>MAX_TOTAL:raise HTTPException(413,'Máximo 16 MB por IFC, 60 MB totales.')
            docs.append((name,blob))
        result=await run_in_threadpool(compile_plans,docs,json.loads(manifest))
        return Response(result,media_type='application/zip',headers={'Content-Disposition':'attachment; filename="planos-borrador.zip"','Cache-Control':'no-store'})
    except HTTPException:raise
    except ValueError as exc:raise HTTPException(422,str(exc)) from exc
    except Exception as exc:raise HTTPException(422,'No se pudo compilar el paquete de planos.') from exc
    finally:
        for f in files:await f.close()
