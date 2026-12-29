import json
from pathlib import PurePath
from fastapi import APIRouter,File,Form,HTTPException,UploadFile
from fastapi.responses import Response
from starlette.concurrency import run_in_threadpool
from app.core.ifc_products import MAX_BYTES
from app.core.ifc_product_delta import compare,export
from app.core.ifc_product_closure import draft
from app.core.ifc_product_scope import DEFAULT_PROFILE

router=APIRouter()

async def _call(a,b,fn,*params):
    try:
        args=[]
        for file in (a,b):
            blob=await file.read(MAX_BYTES+1)
            if len(blob)>MAX_BYTES:raise HTTPException(413,"Máximo 16 MB por versión IFC.")
            args.extend([PurePath(file.filename or "").name,blob])
        return await run_in_threadpool(fn,*args,*params)
    except HTTPException:raise
    except ValueError as exc:raise HTTPException(422,str(exc)) from exc
    except Exception as exc:raise HTTPException(422,"No se pudo verificar comparación de productos IFC.") from exc
    finally:
        await a.close();await b.close()

@router.post("/preview")
async def revision_preview(baseline:UploadFile=File(...),current:UploadFile=File(...),confirm_common_coordinates:bool=Form(False),scope_profile:str=Form(DEFAULT_PROFILE)):
    return await _call(baseline,current,compare,confirm_common_coordinates,scope_profile)

@router.post("/export")
async def revision_export(baseline:UploadFile=File(...),current:UploadFile=File(...),confirm_common_coordinates:bool=Form(False),confirmation_sha256:str=Form(...),scope_profile:str=Form(DEFAULT_PROFILE)):
    data=await _call(baseline,current,export,confirm_common_coordinates,confirmation_sha256,scope_profile)
    return Response(data,media_type="application/zip",headers={"Content-Disposition":'attachment; filename="ifc-product-revision.zip"', "Cache-Control":"no-store"})


@router.post("/closure-draft")
async def closure_draft(baseline:UploadFile=File(...),current:UploadFile=File(...),
                        confirm_common_coordinates:bool=Form(False),confirmation_sha256:str=Form(...),mappings_json:str=Form(...)):
    try:
        if len(mappings_json)>65536:raise ValueError
        mappings=json.loads(mappings_json)
    except (ValueError,RecursionError) as exc:
        await baseline.close();await current.close()
        raise HTTPException(422,"Mapeos documentales inválidos o exceden límites.") from exc
    return await _call(baseline,current,draft,confirm_common_coordinates,confirmation_sha256,mappings)
