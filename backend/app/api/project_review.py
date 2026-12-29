from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from fastapi.responses import Response
from starlette.concurrency import run_in_threadpool
import json
from app.core.project_review import build, detail, artifact, sheet_preview, export
from app.core.issue_assembly import MAX_ARCHIVE

router=APIRouter()

async def _blob(package):
    blob=await package.read(MAX_ARCHIVE+1)
    if len(blob)>MAX_ARCHIVE:raise HTTPException(413,'Máximo 48 MB por paquete.')
    return blob

@router.post('/inspect')
async def inspect_review(package:UploadFile=File(...)):
    try:
        result=await run_in_threadpool(build,await _blob(package))
        return result
    except HTTPException:raise
    except ValueError as exc:raise HTTPException(422,str(exc)) from exc
    except Exception as exc:raise HTTPException(422,'No se pudo analizar la evidencia documental.') from exc
    finally:await package.close()

@router.post('/detail')
async def review_detail(package:UploadFile=File(...),queue_sha256:str=Form(...),item_id:str=Form(...),offset:int=Form(0)):
    try:return await run_in_threadpool(detail,await _blob(package),queue_sha256,item_id,offset)
    except HTTPException:raise
    except ValueError as exc:raise HTTPException(422,str(exc)) from exc
    except Exception as exc:raise HTTPException(422,'No se pudo consultar la evidencia.') from exc
    finally:await package.close()

@router.post('/artifact')
async def review_artifact(package:UploadFile=File(...),queue_sha256:str=Form(...),path:str=Form(...)):
    try:
        b=await run_in_threadpool(artifact,await _blob(package),queue_sha256,path)
        return Response(b,media_type='application/octet-stream',headers={'Content-Disposition':'attachment; filename="'+path.replace('/','_')+'"','Cache-Control':'no-store','X-Content-Type-Options':'nosniff'})
    except HTTPException:raise
    except ValueError as exc:raise HTTPException(422,str(exc)) from exc
    except Exception as exc:raise HTTPException(422,'No se pudo recuperar el archivo verificado.') from exc
    finally:await package.close()

@router.post('/preview-sheet')
async def preview_sheet(package:UploadFile=File(...),queue_sha256:str=Form(...),path:str=Form(...)):
    try:
        b=await run_in_threadpool(sheet_preview,await _blob(package),queue_sha256,path)
        return Response(b,media_type='image/png',headers={'Cache-Control':'no-store','X-Content-Type-Options':'nosniff'})
    except HTTPException:raise
    except ValueError as exc:raise HTTPException(422,str(exc)) from exc
    except Exception as exc:raise HTTPException(422,'No se pudo generar la vista previa.') from exc
    finally:await package.close()

@router.post('/export')
async def export_review(package:UploadFile=File(...),queue_sha256:str=Form(...),reviewer:str=Form(...),decisions:str=Form(...)):
    try:
        if len(decisions)>4*1024*1024:raise HTTPException(413,'Decisiones demasiado extensas.')
        b=await run_in_threadpool(export,await _blob(package),queue_sha256,reviewer,json.loads(decisions))
        return Response(b,media_type='application/zip',headers={'Content-Disposition':'attachment; filename="checklist-revision-documental.zip"','Cache-Control':'no-store'})
    except HTTPException:raise
    except ValueError as exc:raise HTTPException(422,str(exc)) from exc
    except Exception as exc:raise HTTPException(422,'No se pudo exportar el checklist.') from exc
    finally:await package.close()
