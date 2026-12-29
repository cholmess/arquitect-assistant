from fastapi import APIRouter,File,Form,HTTPException,UploadFile
from fastapi.responses import Response
from starlette.concurrency import run_in_threadpool
from app.core.issue_assembly import MAX_ARCHIVE,preview,assemble
router=APIRouter()

async def inputs(previous,delta):
    a=await previous.read(MAX_ARCHIVE+1);b=await delta.read(MAX_ARCHIVE+1)
    if len(a)>MAX_ARCHIVE or len(b)>MAX_ARCHIVE:raise HTTPException(413,'Máximo 48 MB por paquete.')
    return a,b

@router.post('/preview')
async def issue_preview(previous:UploadFile=File(...),delta:UploadFile=File(...)):
    try:return await run_in_threadpool(preview,*await inputs(previous,delta))
    except HTTPException:raise
    except ValueError as exc:raise HTTPException(422,str(exc)) from exc
    except Exception as exc:raise HTTPException(422,'No se pudo verificar el ensamblaje.') from exc
    finally:
        await previous.close();await delta.close()

@router.post('/export')
async def issue_export(previous:UploadFile=File(...),delta:UploadFile=File(...),confirmation_sha256:str=Form(...)):
    try:
        b=await run_in_threadpool(assemble,*await inputs(previous,delta),confirmation_sha256)
        return Response(b,media_type='application/zip',headers={'Content-Disposition':'attachment; filename="emision-documental-completa.zip"','Cache-Control':'no-store'})
    except HTTPException:raise
    except ValueError as exc:raise HTTPException(422,str(exc)) from exc
    except Exception as exc:raise HTTPException(422,'No se pudo ensamblar la emisión documental.') from exc
    finally:
        await previous.close();await delta.close()
