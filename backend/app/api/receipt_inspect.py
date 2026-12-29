"""Explicit receipt inspection, no persistent upload or document byte retention."""
from fastapi import APIRouter, File, HTTPException, UploadFile
from starlette.concurrency import run_in_threadpool
from app.core.cad_execution import run as execute
from app.core.receipt_inspector import MAX_JSON

router=APIRouter()

@router.post("/inspect")
async def inspect(file: UploadFile=File(...)):
    try:
        blob=await file.read(MAX_JSON+1)
        if len(blob)>MAX_JSON:raise HTTPException(413,"Recibo JSON supera 8 MB.")
        return await run_in_threadpool(execute,"receipt_inspect",{},[blob])
    except HTTPException:
        raise
    except (ValueError,TypeError,KeyError,AttributeError,UnicodeError,RecursionError) as exc:
        raise HTTPException(422,str(exc) or "Recibo no verificable.") from exc
    finally:
        await file.close()
