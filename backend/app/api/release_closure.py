"""Bounded multipart preview and verified-copy endpoints."""
import json

from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from fastapi.responses import JSONResponse, Response
from starlette.concurrency import run_in_threadpool

from app.core import release_closure
from app.core.cad_execution import run as execute

router = APIRouter()
MAX_CONFIG = 256 * 1024


def unique_dict(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Clave JSON duplicada.")
        result[key] = value
    return result


def decode(data):
    if len(data.encode("utf-8")) > MAX_CONFIG:
        raise ValueError("Configuración demasiado grande.")
    return json.loads(data, object_pairs_hook=unique_dict)


async def read_files(files):
    if not 1 <= len(files) <= release_closure.MAX_FILES:
        raise HTTPException(413, "Demasiados archivos.")
    result = []
    for f in files:
        blob = await f.read(release_closure.MAX_BYTES + 1)
        if len(blob) > release_closure.MAX_BYTES:
            raise HTTPException(413, "Máximo 1 MB por CSV, XLSX, DOCX o DXF.")
        result.append((f.filename, blob))
    return result


@router.post("/preview")
async def preview(files: list[UploadFile] = File(...), contract: str = Form(...), mappings: str = Form(...),
                  include_advisory: bool = Form(False)):
    try:
        docs = await read_files(files)
        options = {"names": [n for n, _ in docs], "contract": decode(contract), "mappings": decode(mappings)}
        action = "release_closure_advisory_preview" if include_advisory else "release_closure_preview"
        result = await run_in_threadpool(execute, action, options, [b for _, b in docs])
        return JSONResponse(result, headers={"Cache-Control": "no-store"}) if include_advisory else result
    except HTTPException:
        raise
    except (ValueError, TypeError, UnicodeError, RecursionError) as exc:
        raise HTTPException(422, str(exc)) from exc
    finally:
        for f in files:
            await f.close()


@router.post("/export")
async def export(files: list[UploadFile] = File(...), contract: str = Form(...), mappings: str = Form(...),
                 confirmation: str = Form(...)):
    try:
        docs = await read_files(files)
        options = {"names": [n for n, _ in docs], "contract": decode(contract), "mappings": decode(mappings),
                   "confirmation": decode(confirmation)}
        blob = await run_in_threadpool(execute, "release_closure_export", options, [b for _, b in docs])
        return Response(blob, media_type="application/zip", headers={
            "Content-Disposition": 'attachment; filename="cierre-documental.zip"', "Cache-Control": "no-store"})
    except HTTPException:
        raise
    except (ValueError, TypeError, UnicodeError, RecursionError) as exc:
        raise HTTPException(422, str(exc)) from exc
    finally:
        for f in files:
            await f.close()
