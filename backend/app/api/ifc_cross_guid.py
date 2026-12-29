"""Separate bounded cross-GUID candidate and human-declared review endpoints."""
import json
from pathlib import PurePath
from fastapi import APIRouter,File,Form,HTTPException,UploadFile
from fastapi.responses import JSONResponse
from starlette.concurrency import run_in_threadpool
from app.core.ifc_cross_guid import candidates,confirm
from app.core.ifc_products import MAX_BYTES

router=APIRouter()

async def _call(a,b,fn,*params):
    try:
        args=[]
        for file in (a,b):
            data=await file.read(MAX_BYTES+1)
            if len(data)>MAX_BYTES:raise HTTPException(413,"Máximo 16 MB por versión IFC.")
            args.extend([PurePath(file.filename or "").name,data])
        result=await run_in_threadpool(fn,*args,*params)
        return JSONResponse(result,headers={"Cache-Control":"no-store"})
    except HTTPException:raise
    except ValueError as exc:raise HTTPException(422,str(exc)) from exc
    except Exception as exc:raise HTTPException(422,"No se pudo verificar candidatos Tag IFC.") from exc
    finally:
        await a.close();await b.close()

@router.post("/candidates")
async def candidate_report(baseline:UploadFile=File(...),current:UploadFile=File(...),scope_profile:str=Form(...),
                           confirm_common_coordinates:bool=Form(False),baseline_register_sha256:str=Form(...),
                           current_register_sha256:str=Form(...),comparison_sha256:str=Form(...)):
    return await _call(baseline,current,candidates,scope_profile,confirm_common_coordinates,baseline_register_sha256,current_register_sha256,comparison_sha256)

@router.post("/declare")
async def declared_report(baseline:UploadFile=File(...),current:UploadFile=File(...),scope_profile:str=Form(...),
                          confirm_common_coordinates:bool=Form(False),baseline_register_sha256:str=Form(...),
                          current_register_sha256:str=Form(...),comparison_sha256:str=Form(...),
                          candidate_report_sha256:str=Form(...),declared_by:str=Form(...),mappings_json:str=Form(...)):
    try:
        if len(mappings_json.encode("utf-8"))>256*1024:raise ValueError
        def unique_pairs(items):
            obj={}
            for k,v in items:
                if k in obj:raise ValueError
                obj[k]=v
            return obj
        def reject_constant(_):raise ValueError
        mappings=json.loads(mappings_json,object_pairs_hook=unique_pairs,parse_constant=reject_constant)
    except (ValueError,RecursionError,UnicodeError) as exc:
        await baseline.close();await current.close()
        raise HTTPException(422,"Solicitud de vínculos inválida o excede límites.") from exc
    return await _call(baseline,current,confirm,scope_profile,confirm_common_coordinates,baseline_register_sha256,current_register_sha256,comparison_sha256,
                       candidate_report_sha256,declared_by,mappings)
