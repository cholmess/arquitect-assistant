import json
from pathlib import PurePath

from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from fastapi.responses import Response
from starlette.concurrency import run_in_threadpool

from app.core.drawing_set import MAX_FILE, compile_set

router = APIRouter()


@router.post('/generate')
async def generate(file: UploadFile = File(...), options: str = Form('{}')):
    try:
        blob = await file.read(MAX_FILE + 1)
        if len(blob) > MAX_FILE:
            raise HTTPException(413, 'El IFC supera 16 MB. Exporta sólo arquitectura, con menos detalle.')
        if len(options) > 131072:
            raise ValueError('Opciones del juego no válidas.')
        try:
            chosen = json.loads(options)
        except (ValueError, RecursionError) as exc:
            raise ValueError('Opciones del juego no válidas.') from exc
        result = await run_in_threadpool(compile_set, PurePath(file.filename or 'modelo.ifc').name, blob, chosen)
        return Response(result, media_type='application/zip', headers={'Content-Disposition': 'attachment; filename="juego-de-planos.zip"', 'Cache-Control': 'no-store'})
    except HTTPException:
        raise
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    except Exception as exc:
        raise HTTPException(422, 'No se pudo dibujar el juego de planos.') from exc
    finally:
        await file.close()
