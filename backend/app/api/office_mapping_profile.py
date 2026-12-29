"""Portable office mapping profile candidate and explicit reuse, no contract."""
import json
from fastapi import APIRouter,File,Form,HTTPException,UploadFile
from fastapi.responses import JSONResponse
from starlette.concurrency import run_in_threadpool
from app.core.cad_execution import run as execute
from app.core.office_mapping_profile import MAX_PROFILE,MAX_SELECTION,MAX_ROLES
from app.core.release_ledger import MAX_ZIP
from app.core.release_closure import MAX_BYTES

router=APIRouter()

async def _read(file,limit):
    data=await file.read(limit+1)
    if len(data)>limit:raise HTTPException(413,"Archivo supera límite del perfil de oficina.")
    return data

def _decode(raw):
    if len(raw.encode("utf-8"))>MAX_SELECTION:raise ValueError("Selección supera límite.")
    def pairs(values):
        obj={}
        for k,v in values:
            if k in obj:raise ValueError("Clave JSON duplicada.")
            obj[k]=v
        return obj
    def reject(_):raise ValueError("Constante JSON inválida.")
    return json.loads(raw,object_pairs_hook=pairs,parse_constant=reject)

@router.post("/candidate")
async def candidate(closure:UploadFile=File(...)):
    try:
        data=await _read(closure,MAX_ZIP)
        result=await run_in_threadpool(execute,"office_profile_candidate",{},[data])
        return JSONResponse(result,headers={"Cache-Control":"no-store"})
    except HTTPException:raise
    except ValueError as exc:raise HTTPException(422,str(exc) or "No se pudo verificar el cierre.") from exc
    except Exception as exc:raise HTTPException(422,"No se pudo verificar el perfil del cierre.") from exc
    finally:await closure.close()

@router.post("/apply")
async def apply(profile:UploadFile=File(...),files:list[UploadFile]=File(...),selection:str=Form(...)):
    try:
        if not 1<=len(files)<=MAX_ROLES:raise HTTPException(413,"Máximo cuatro roles de oficina.")
        data=await _read(profile,MAX_PROFILE);selected=_decode(selection)
        blobs=[data]+[await _read(f,MAX_BYTES) for f in files]
        result=await run_in_threadpool(execute,"office_profile_apply",{"names":[f.filename for f in files],"selection":selected},blobs)
        return JSONResponse(result,headers={"Cache-Control":"no-store"})
    except HTTPException:raise
    except ValueError as exc:raise HTTPException(422,str(exc) or "No se pudo verificar nuevo esquema.") from exc
    except Exception as exc:raise HTTPException(422,"No se pudo verificar reutilización estructural.") from exc
    finally:
        await profile.close()
        for f in files:await f.close()
