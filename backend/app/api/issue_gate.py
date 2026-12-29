import json
from pathlib import PurePath
from fastapi import APIRouter,File,Form,HTTPException,UploadFile
from starlette.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse
from app.core.cad_execution import run as execute
from app.core.issue_gate import MAX_CSV

router=APIRouter()

def unique_object(pairs):
    result={}
    for key,value in pairs:
        if key in result:raise ValueError('Clave JSON duplicada.')
        result[key]=value
    return result

class GateReceiptResponse(JSONResponse):
    # Declare the exact UTF-8 encoding to HTTP clients and DevTools readers.
    # FastAPI still uses its normal JSON serialization.
    media_type = 'application/json; charset=utf-8'

@router.post('/verify', response_class=GateReceiptResponse)
async def verify(register:UploadFile=File(...),bindings:UploadFile=File(...),files:list[UploadFile]=File(...),config:str=Form(...)):
    try:
        if not 1<=len(files)<=12 or len(config)>64*1024:raise HTTPException(413,'Máximo 12 archivos y configuración de 64 KB.')
        r=await register.read(MAX_CSV+1);b=await bindings.read(MAX_CSV+1)
        if len(r)>MAX_CSV or len(b)>MAX_CSV:raise HTTPException(413,'CSV máximo 256 KB.')
        names=[];blobs=[];total=0
        for f in files:
            name=PurePath(f.filename or '').name
            data=await f.read(15*1024*1024+1);total+=len(data)
            if len(data)>15*1024*1024 or total>50*1024*1024:raise HTTPException(413,'Máximo 15 MB por archivo y 50 MB en total.')
            names.append(name);blobs.append(data)
        return await run_in_threadpool(execute,'issue_gate',{'names':names,'config':json.loads(config,object_pairs_hook=unique_object)},[r,b,*blobs])
    except HTTPException:raise
    except ValueError as exc:raise HTTPException(422,str(exc)) from exc
    except Exception as exc:raise HTTPException(422,'No se pudo verificar el paquete de láminas externas.') from exc
    finally:
        for f in (register,bindings,*files):await f.close()

@router.post('/register')
async def register_preview(register:UploadFile=File(...)):
    from app.core.issue_gate import inspect_register
    try:return inspect_register(await register.read(MAX_CSV+1))
    except ValueError as exc:raise HTTPException(422,str(exc)) from exc
    finally:await register.close()

@router.post('/cad-inspect')
async def cad_inspect(file:UploadFile=File(...)):
    try:
        data=await file.read(15*1024*1024+1)
        if len(data)>15*1024*1024:raise HTTPException(413,'DXF máximo 15 MB.')
        return await run_in_threadpool(execute,'issue_cad_inspect',{'name':PurePath(file.filename or '').name},[data])
    except HTTPException:raise
    except ValueError as exc:raise HTTPException(422,str(exc)) from exc
    finally:await file.close()

@router.post('/pdf-preview')
async def pdf_preview(file:UploadFile=File(...),page:int=Form(...)):
    try:
        data=await file.read(15*1024*1024+1)
        if len(data)>15*1024*1024:raise HTTPException(413,'PDF máximo 15 MB.')
        return await run_in_threadpool(execute,'issue_pdf_preview',{'page':page},[data])
    except HTTPException:raise
    except ValueError as exc:raise HTTPException(422,str(exc)) from exc
    finally:await file.close()

# Separately scoped native content-field proof; existing metadata gate does
# not infer changed drawing content or alter its receipt semantics.
from app.api.pdf_change_proof import router as pdf_change_fields_router
router.include_router(pdf_change_fields_router,prefix="/change-fields")

# Explicit independent replay on exact original sources; no ledger promotion.
from app.api.gate_source_reverification import router as gate_reverification_router
router.include_router(gate_reverification_router)

# Optional literal candidate scan; never emits a gate report or approval.
from app.api.gate_binding_candidates import router as gate_binding_candidates_router
router.include_router(gate_binding_candidates_router)
