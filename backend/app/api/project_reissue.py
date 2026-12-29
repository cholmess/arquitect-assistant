import json
from pathlib import PurePath
from fastapi import APIRouter,File,Form,HTTPException,UploadFile
from fastapi.responses import Response
from starlette.concurrency import run_in_threadpool
from app.core.project_reissue import inspect_project,compute,export
from app.core.issue_assembly import MAX_ARCHIVE
from app.core.plan_compiler import MAX_FILE
router=APIRouter()

async def prior(file):
    b=await file.read(MAX_ARCHIVE+1)
    if len(b)>MAX_ARCHIVE:raise HTTPException(413,'Paquete previo máximo 48 MB.')
    return b

async def inputs(previous,baseline,current,config,revision):
    p=await prior(previous);a=await baseline.read(MAX_FILE+1);b=await current.read(MAX_FILE+1)
    if len(a)>MAX_FILE or len(b)>MAX_FILE or len(config)>64*1024:raise HTTPException(413,'Máximo 16 MB por IFC.')
    return p,PurePath(baseline.filename or '').name,a,PurePath(current.filename or '').name,b,json.loads(config),revision

@router.post('/inspect')
async def project_inspect(previous:UploadFile=File(...)):
    try:return await run_in_threadpool(inspect_project,await prior(previous))
    except HTTPException:raise
    except ValueError as exc:raise HTTPException(422,str(exc)) from exc
    except Exception as exc:raise HTTPException(422,'No se pudo abrir la emisión previa.') from exc
    finally:await previous.close()

@router.post('/preview')
async def project_preview(previous:UploadFile=File(...),baseline:UploadFile=File(...),current:UploadFile=File(...),config:str=Form(...),revision:str=Form(...)):
    try:return await run_in_threadpool(compute,*await inputs(previous,baseline,current,config,revision))
    except HTTPException:raise
    except ValueError as exc:raise HTTPException(422,str(exc)) from exc
    except Exception as exc:raise HTTPException(422,'No se pudo preparar la nueva emisión.') from exc
    finally:
        for f in (previous,baseline,current):await f.close()

@router.post('/export')
async def project_export(previous:UploadFile=File(...),baseline:UploadFile=File(...),current:UploadFile=File(...),config:str=Form(...),revision:str=Form(...),confirmation_sha256:str=Form(...)):
    try:
        b=await run_in_threadpool(export,*await inputs(previous,baseline,current,config,revision),confirmation_sha256)
        return Response(b,media_type='application/zip',headers={'Content-Disposition':'attachment; filename="proyecto-emision-completa.zip"','Cache-Control':'no-store'})
    except HTTPException:raise
    except ValueError as exc:raise HTTPException(422,str(exc)) from exc
    except Exception as exc:raise HTTPException(422,'No se pudo completar la emisión.') from exc
    finally:
        for f in (previous,baseline,current):await f.close()
