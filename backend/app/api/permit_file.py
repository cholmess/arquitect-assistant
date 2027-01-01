import base64
import json
from pathlib import PurePath

from fastapi import APIRouter, Body, File, Form, HTTPException, UploadFile
from fastapi.responses import JSONResponse, Response
from starlette.concurrency import run_in_threadpool

from app.core import permit_acta, permit_file, permit_norms
from app.core.drawing_set import MAX_FILE

router = APIRouter()


async def guarded(work, failure):
    try:
        return await run_in_threadpool(work)
    except HTTPException:
        raise
    except (KeyError, TypeError, IndexError, AttributeError, RecursionError) as exc:
        raise HTTPException(422, 'Los datos del expediente no son válidos.') from exc
    except ValueError as exc:  # a parser's own message is not written for a person
        raise HTTPException(422, str(exc) if type(exc) is ValueError else 'Los datos del expediente no son válidos.') from exc
    except Exception as exc:
        raise HTTPException(422, failure) from exc


async def taken(upload, limit, message):
    if upload is None:
        return None, ''
    try:
        blob = await upload.read(limit + 1)
    finally:
        await upload.close()
    if len(blob) > limit:
        raise HTTPException(413, message)
    return blob, PurePath(upload.filename or '').name[:120]


def answer(data):
    return JSONResponse(data, headers={'Cache-Control': 'no-store'})


@router.post('/norms')
async def norms(file: UploadFile | None = File(None), address: str = Form('', max_length=300), comuna: str = Form('', max_length=80)):
    """Commune, region and, when there is a certificate, its figures with their literal line."""
    blob, name = await taken(file, permit_norms.MAX_FILE, 'El certificado supera 10 MB.')
    return answer(await guarded(lambda: permit_norms.norms(comuna, address, blob, name), 'No se pudo leer el certificado.'))


@router.post('/build')
async def build(file: UploadFile = File(...), options: str = Form('{}', max_length=131072)):
    blob, name = await taken(file, MAX_FILE, 'El IFC supera 16 MB. Exporta sólo arquitectura, con menos detalle.')
    made = await guarded(lambda: permit_file.build(name or 'modelo.ifc', blob, json.loads(options)), 'No se pudo armar el expediente.')
    return Response(made, media_type='application/zip', headers={'Content-Disposition': 'attachment; filename="expediente.zip"', 'Cache-Control': 'no-store'})


@router.post('/listing')
async def listing(data: dict = Body(...)):
    made = await guarded(lambda: permit_file.listing(data), 'No se pudo preparar el listado de planos.')
    return Response(made, media_type='application/vnd.openxmlformats-officedocument.wordprocessingml.document', headers={'Cache-Control': 'no-store'})


@router.post('/correct')
async def correct(file: UploadFile = File(...), edits: str = Form(..., max_length=32768)):
    blob, _ = await taken(file, MAX_FILE, 'El IFC supera 16 MB.')
    return answer(await guarded(lambda: permit_file.correct(blob, json.loads(edits)), 'No se pudo corregir el modelo.'))


@router.post('/acta')
async def acta(file: UploadFile | None = File(None), text: str = Form('', max_length=permit_acta.MAX_TEXT)):
    blob, name = await taken(file, permit_acta.MAX_FILE, 'El acta supera 10 MB.')
    return answer(await guarded(lambda: permit_acta.read_acta(blob, name, text), 'No se pudo leer el acta.'))


@router.post('/plan')
async def plan(data: dict = Body(...)):
    """Proposed action for each observation, over the current sheets."""
    def work():
        if len(data['observations']) > permit_acta.MAX_ITEMS or any(len(o['text']) > permit_acta.MAX_ITEM for o in data['observations']):
            raise ValueError('El acta tiene demasiadas observaciones.')
        return {'items': permit_acta.plan(data['observations'], data['manifest'], data['review'])}
    return answer(await guarded(work, 'No se pudo relacionar el acta con el proyecto.'))


@router.post('/response')
async def response(data: dict = Body(...)):
    def work():
        made = permit_file.respond(data)
        return {**made, 'docx': base64.b64encode(made['docx']).decode()}
    return answer(await guarded(work, 'No se pudo redactar la respuesta.'))
