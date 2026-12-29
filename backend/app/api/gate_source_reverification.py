"""Explicit isolated gate source replay; no source persistence or ledger mutation."""
from fastapi import APIRouter,File,HTTPException,UploadFile
from fastapi.responses import JSONResponse
from starlette.concurrency import run_in_threadpool
from app.core import gate_source_reverification as proof,issue_gate as gate
from app.core.cad_execution import run as execute

router=APIRouter()

@router.post('/reverify')
async def reverify(receipt:UploadFile=File(...),register:UploadFile=File(...),files:list[UploadFile]=File(...)):
    try:
        if not 1<=len(files)<=12:raise HTTPException(413,'Máximo 12 PDF/DXF originales.')
        raw=await receipt.read(proof.MAX_RECEIPT+1);r=await register.read(gate.MAX_CSV+1)
        if len(raw)>proof.MAX_RECEIPT or len(r)>gate.MAX_CSV:raise HTTPException(413,'Recibo máximo 8 MB y registro 256 KB.')
        names=[];blobs=[raw,r];total=len(raw)+len(r)
        for f in files:
            data=await f.read(gate.MAX_FILE+1);total+=len(data)
            if len(data)>gate.MAX_FILE or total>proof.MAX_TOTAL:raise HTTPException(413,'Máximo 15 MB por archivo y 50 MB incluyendo recibo y registro.')
            names.append(f.filename or '');blobs.append(data)
        if not proof.valid_sizes([len(b) for b in blobs]):raise HTTPException(422,'No se admiten archivos vacíos.')
        result=await run_in_threadpool(execute,'issue_gate_reverify',{'names':names},blobs)
        return JSONResponse(result,headers={'Cache-Control':'no-store'})
    except HTTPException:raise
    except ValueError as exc:raise HTTPException(422,str(exc)) from exc
    except Exception as exc:raise HTTPException(422,'No se pudo reproducir el control estricto con sus fuentes.') from exc
    finally:
        for f in (receipt,register,*files):await f.close()
