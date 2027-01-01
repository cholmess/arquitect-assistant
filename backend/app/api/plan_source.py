import json
from pathlib import PurePath

from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from fastapi.responses import JSONResponse
from starlette.concurrency import run_in_threadpool

from app.core.plan_source import MAX_DRAFT, MAX_FILE, build_model, read_plan

router = APIRouter()


async def answer(upload, limit, too_big, work):
    try:
        blob = await upload.read(limit + 1)
        if len(blob) > limit:
            raise HTTPException(413, too_big)
        return JSONResponse(await run_in_threadpool(work, blob), headers={'Cache-Control': 'no-store'})
    except HTTPException:
        raise
    except (ValueError, RecursionError) as exc:
        raise HTTPException(422, str(exc) if type(exc) is ValueError else 'El archivo enviado no es válido.') from exc
    except Exception as exc:
        raise HTTPException(422, 'No se pudo procesar el plano.') from exc
    finally:
        await upload.close()


@router.post('/read')
async def read(file: UploadFile = File(...), options: str = Form('{}')):
    """Proposed walls, openings, rooms and stairs of a DWG or DXF."""
    def work(blob):
        if len(options) > 65536:
            raise ValueError('Opciones de lectura no válidas.')
        try:
            chosen = json.loads(options)
        except ValueError as exc:
            raise ValueError('Opciones de lectura no válidas.') from exc
        return {'file': PurePath(file.filename or 'plano').name[:120], **read_plan(blob, chosen)}
    return await answer(file, MAX_FILE, 'El plano supera 16 MB. Deja sólo las plantas de arquitectura y límpialo antes de guardarlo.', work)


@router.post('/model')
async def model(draft: UploadFile = File(...)):
    """IFC of a draft whose scale was confirmed, with the list of its assumptions."""
    def work(blob):
        ifc, report = build_model(json.loads(blob))
        return {'ifc': ifc.decode(), **report}
    return await answer(draft, MAX_DRAFT, 'El plano tiene demasiados elementos para construir el modelo.', work)
