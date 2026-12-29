"""Bounded read-only release ledger endpoints."""
import csv
import zipfile
from fastapi import APIRouter, File, HTTPException, UploadFile
from starlette.concurrency import run_in_threadpool
from app.core import release_ledger as ledger, issue_gate
from app.core.cad_execution import run as execute

router = APIRouter()

async def read(f, limit):
    b = await f.read(limit + 1)
    if len(b) > limit:
        raise HTTPException(413, "Archivo excede el límite.")
    return b

@router.post("/template")
async def template(closure: UploadFile = File(...)):
    try:
        return await run_in_threadpool(execute, "release_ledger_template", {}, [await read(closure, ledger.MAX_ZIP)])
    except HTTPException:
        raise
    except (ValueError, TypeError, KeyError, AttributeError, UnicodeError, RecursionError, zipfile.BadZipFile, csv.Error) as exc:
        raise HTTPException(422, str(exc) or "Recibo de cierre no verificable.") from exc
    finally:
        await closure.close()

@router.post("/build")
async def build(closure: UploadFile = File(...), gate: UploadFile = File(...),
                register: UploadFile = File(...), mapping: UploadFile = File(...)):
    try:
        inputs = [await read(closure, ledger.MAX_ZIP), await read(gate, ledger.MAX_JSON),
                  await read(register, issue_gate.MAX_CSV), await read(mapping, ledger.MAX_MAPPING)]
        return await run_in_threadpool(execute, "release_ledger_build", {}, inputs)
    except HTTPException:
        raise
    except (ValueError, TypeError, KeyError, AttributeError, UnicodeError, RecursionError, zipfile.BadZipFile, csv.Error) as exc:
        raise HTTPException(422, str(exc) or "Evidencias no verificables.") from exc
    finally:
        for f in (closure, gate, register, mapping):
            await f.close()
