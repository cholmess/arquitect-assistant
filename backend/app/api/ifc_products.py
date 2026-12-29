import json
from pathlib import PurePath
from fastapi import APIRouter,File,Form,HTTPException,UploadFile
from fastapi.responses import Response
from starlette.concurrency import run_in_threadpool

from app.core.ifc_products import MAX_BYTES,inspect,package,propose_overlay,export_overlay
from app.core.ifc_product_scope import DEFAULT_PROFILE

router=APIRouter()


async def _call(file,fn,*args):
    try:
        name=PurePath(file.filename or "").name
        blob=await file.read(MAX_BYTES+1)
        if len(blob)>MAX_BYTES:raise HTTPException(413,"Máximo 16 MB por IFC.")
        return await run_in_threadpool(fn,name,blob,*args)
    except HTTPException:raise
    except ValueError as exc:raise HTTPException(422,str(exc)) from exc
    except Exception as exc:raise HTTPException(422,"No se pudo verificar registro IFC.") from exc
    finally:await file.close()

@router.post("/inspect")
async def inspect_products(file:UploadFile=File(...),scope_profile:str=Form(DEFAULT_PROFILE)):
    return await _call(file,inspect,scope_profile)

@router.post("/export")
async def export_register(file:UploadFile=File(...),confirmation_sha256:str=Form(...),scope_profile:str=Form(DEFAULT_PROFILE)):
    data=await _call(file,package,confirmation_sha256,scope_profile)
    return Response(data,media_type="application/zip",headers={"Content-Disposition":'attachment; filename="ifc-product-register.zip"', "Cache-Control":"no-store"})

def _request(raw):
    try:
        if len(raw.encode("utf-8"))>512*1024:raise ValueError
        return json.loads(raw)
    except (ValueError,TypeError) as exc:raise HTTPException(422,"Solicitud de selección inválida o superior a 512 KB.") from exc

@router.post("/overlay/preview")
async def overlay_preview(file:UploadFile=File(...),request:str=Form(...)):
    try:return await _call(file,propose_overlay,_request(request))
    finally:await file.close()

@router.post("/overlay/export")
async def overlay_export(file:UploadFile=File(...),request:str=Form(...),confirmation_sha256:str=Form(...)):
    try:data=await _call(file,export_overlay,_request(request),confirmation_sha256)
    finally:await file.close()
    return Response(data,media_type="application/zip",headers={"Content-Disposition":'attachment; filename="ifc-product-overlay.zip"', "Cache-Control":"no-store"})
