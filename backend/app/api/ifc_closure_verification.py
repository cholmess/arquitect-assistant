"""Standalone operational IFC-to-closure verification router."""
from pathlib import PurePath
from fastapi import APIRouter,File,Form,HTTPException,UploadFile
from fastapi.responses import JSONResponse
from starlette.concurrency import run_in_threadpool
from app.core.ifc_closure_verification import verify,MAX_IFC,MAX_DRAFT,MAX_CLOSURE

router=APIRouter()

async def _read(file,limit):
    data=await file.read(limit+1)
    if len(data)>limit:raise HTTPException(413,"Archivo excede el límite de verificación.")
    return data

@router.post("/verify")
async def verify_provenance(baseline:UploadFile=File(...),current:UploadFile=File(...),
                            draft:UploadFile=File(...),closure:UploadFile=File(...),
                            expected_draft_sha256:str=Form(""),expected_contract_sha256:str=Form("")):
    try:
        args=[PurePath(baseline.filename or "").name,await _read(baseline,MAX_IFC),
              PurePath(current.filename or "").name,await _read(current,MAX_IFC),
              await _read(draft,MAX_DRAFT),await _read(closure,MAX_CLOSURE),
              expected_draft_sha256,expected_contract_sha256]
        result=await run_in_threadpool(verify,*args)
        return JSONResponse(result,headers={"Cache-Control":"no-store"})
    except HTTPException:raise
    except ValueError as exc:raise HTTPException(422,str(exc) or "Procedencia IFC no reproducible.") from exc
    except Exception as exc:raise HTTPException(422,"No se pudo verificar procedencia IFC y copias documentales.") from exc
    finally:
        for f in (baseline,current,draft,closure):await f.close()
