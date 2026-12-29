"""Read-only bounded discovery; user's explicit title configuration and sources."""
import json
from pathlib import PurePath
from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from starlette.concurrency import run_in_threadpool
from app.core.cad_execution import run as execute
from app.core.issue_gate import MAX_CSV, MAX_FILE, MAX_PACKAGE
router = APIRouter()


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError('Clave JSON duplicada.')
        result[key] = value
    return result


@router.post('/binding-candidates')
async def binding_candidates(register: UploadFile = File(...), files: list[UploadFile] = File(...), config: str = Form(...)):
    try:
        if not 1 <= len(files) <= 12 or len(config) > 64 * 1024:
            raise HTTPException(413, 'Máximo 12 archivos y configuración de 64 KB.')
        raw = await register.read(MAX_CSV + 1)
        if not raw or len(raw) > MAX_CSV:
            raise HTTPException(413, 'Registro CSV máximo 256 KB.')
        names, blobs, total = [], [], 0
        for f in files:
            name = PurePath(f.filename or '').name
            data = await f.read(MAX_FILE + 1)
            total += len(data)
            if not data or len(data) > MAX_FILE or total > MAX_PACKAGE:
                raise HTTPException(413, 'Máximo 15 MB por archivo y 50 MB en total.')
            names.append(name)
            blobs.append(data)
        return await run_in_threadpool(execute, 'issue_gate_binding_candidates',
                                       {'names': names, 'config': json.loads(config, object_pairs_hook=unique_object)},
                                       [raw, *blobs])
    except HTTPException:
        raise
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    except Exception as exc:
        raise HTTPException(422, 'No se pudo analizar la identidad literal de las fuentes.') from exc
    finally:
        for f in (register, *files):
            await f.close()
