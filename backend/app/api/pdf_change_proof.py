"""Bounded API for explicit native PDF change-field boxes; no ledger mutations."""
import json
from fastapi import APIRouter,File,Form,HTTPException,UploadFile
from fastapi.responses import JSONResponse
from starlette.concurrency import run_in_threadpool

from app.core import pdf_change_proof as proof,release_ledger
from app.core.cad_execution import run as execute

router=APIRouter()


def unique(pairs):
    out={}
    for k,v in pairs:
        if k in out:raise ValueError("Clave JSON duplicada.")
        out[k]=v
    return out


def invalid_constant(v):
    raise ValueError("Constante JSON no admitida.")


@router.post("/verify")
async def verify_fields(closure:UploadFile=File(...),files:list[UploadFile]=File(...),bindings:str=Form(...)):
    try:
        if not 1<=len(files)<=proof.MAX_FILES or len(bindings.encode("utf-8"))>proof.MAX_CONFIG:
            raise HTTPException(413,"Máximo 12 PDF y 256 KB de vínculos.")
        closure_zip=await closure.read(release_ledger.MAX_ZIP+1)
        if len(closure_zip)>release_ledger.MAX_ZIP:raise HTTPException(413,"ZIP de cierre máximo 16 MB.")
        names=[];blobs=[closure_zip];total=len(closure_zip)
        for f in files:
            blob=await f.read(proof.MAX_FILE+1);total+=len(blob)
            if len(blob)>proof.MAX_FILE or total>proof.MAX_TOTAL:
                raise HTTPException(413,"Máximo 15 MB por PDF y 50 MB total incluido cierre.")
            names.append(f.filename or "");blobs.append(blob)
        request=json.loads(bindings,object_pairs_hook=unique,parse_constant=invalid_constant)
        result=await run_in_threadpool(execute,"pdf_change_field_verify",{"names":names,"request":request},blobs)
        return JSONResponse(result,headers={"Cache-Control":"no-store"})
    except HTTPException:raise
    except (ValueError,TypeError,UnicodeError,RecursionError) as exc:raise HTTPException(422,str(exc)) from exc
    except Exception as exc:raise HTTPException(422,"No se pudo verificar texto nativo PDF.") from exc
    finally:
        for f in (closure,*files):await f.close()


@router.post("/inspect")
async def inspect_fields(closure:UploadFile=File(...)):
    try:
        closure_zip=await closure.read(release_ledger.MAX_ZIP+1)
        if len(closure_zip)>release_ledger.MAX_ZIP:raise HTTPException(413,"ZIP de cierre máximo 16 MB.")
        result=await run_in_threadpool(execute,"pdf_change_field_inspect",{},[closure_zip])
        return JSONResponse(result,headers={"Cache-Control":"no-store"})
    except HTTPException:raise
    except ValueError as exc:raise HTTPException(422,str(exc)) from exc
    finally:await closure.close()


@router.post("/ocr-corroborate")
async def corroborate_fields(closure:UploadFile=File(...),files:list[UploadFile]=File(...),corroboration:str=Form(...)):
    """Explicit opt-in; native field verification remains the authoritative policy."""
    try:
        if not 1<=len(files)<=proof.MAX_FILES or len(corroboration.encode("utf-8"))>proof.MAX_CONFIG:
            raise HTTPException(413,"Máximo 12 PDF y 256 KB de solicitud OCR.")
        closure_zip=await closure.read(release_ledger.MAX_ZIP+1)
        if len(closure_zip)>release_ledger.MAX_ZIP:raise HTTPException(413,"ZIP de cierre máximo 16 MB.")
        names=[];blobs=[closure_zip];total=len(closure_zip)
        for f in files:
            blob=await f.read(proof.MAX_FILE+1);total+=len(blob)
            if len(blob)>proof.MAX_FILE or total>proof.MAX_TOTAL:
                raise HTTPException(413,"Máximo 15 MB por PDF y 50 MB total incluido cierre.")
            names.append(f.filename or "");blobs.append(blob)
        request=json.loads(corroboration,object_pairs_hook=unique,parse_constant=invalid_constant)
        result=await run_in_threadpool(execute,"pdf_change_field_corroborate",{"names":names,"request":request},blobs)
        return JSONResponse(result,headers={"Cache-Control":"no-store"})
    except HTTPException:raise
    except (ValueError,TypeError,UnicodeError,RecursionError) as exc:raise HTTPException(422,str(exc)) from exc
    except Exception as exc:raise HTTPException(422,"No se pudo corroborar caja PDF con OCR local.") from exc
    finally:
        for f in (closure,*files):await f.close()
