import json
from pathlib import PurePath
from fastapi import APIRouter,File,Form,HTTPException,UploadFile
from fastapi.responses import Response
from starlette.concurrency import run_in_threadpool
from app.core.anchor_revision import reconcile,reissue

router=APIRouter()

async def inputs(baseline,current,recipe,config,revision):
    limit=16*1024*1024
    a=await baseline.read(limit+1);b=await current.read(limit+1);r=await recipe.read(2*1024*1024+1)
    if len(a)>limit or len(b)>limit or len(r)>2*1024*1024 or len(config)>64*1024:
        raise HTTPException(413,'Archivos demasiado extensos.')
    return PurePath(baseline.filename or '').name,a,PurePath(current.filename or '').name,b,json.loads(r),json.loads(config),revision

@router.post('/preview')
async def preview(baseline:UploadFile=File(...),current:UploadFile=File(...),recipe:UploadFile=File(...),config:str=Form(...),revision:str=Form(...)):
    try:return await run_in_threadpool(reconcile,*await inputs(baseline,current,recipe,config,revision))
    except HTTPException:raise
    except ValueError as exc:raise HTTPException(422,str(exc)) from exc
    except Exception as exc:raise HTTPException(422,'No se pudo reproducir la revisión de anclajes.') from exc
    finally:
        for f in (baseline,current,recipe):await f.close()

@router.post('/export')
async def export(baseline:UploadFile=File(...),current:UploadFile=File(...),recipe:UploadFile=File(...),config:str=Form(...),revision:str=Form(...),confirmation_sha256:str=Form(...)):
    try:
        data=await run_in_threadpool(reissue,*await inputs(baseline,current,recipe,config,revision),confirmation_sha256)
        return Response(data,media_type='application/zip',headers={'Content-Disposition':'attachment; filename="reemision-documental.zip"','Cache-Control':'no-store'})
    except HTTPException:raise
    except ValueError as exc:raise HTTPException(422,str(exc)) from exc
    except Exception as exc:raise HTTPException(422,'No se pudo exportar la revisión de anclajes.') from exc
    finally:
        for f in (baseline,current,recipe):await f.close()
