"""Shared projects over HTTP. Keeps nothing and answers 'off' unless a folder is configured.

Every person has a personal key, sent as a bearer token and stored only as a
hash. The service accepts this computer, or HTTPS from its own site.
"""
import hmac
import json
import os
import threading
from functools import lru_cache
from urllib.parse import urlsplit

from fastapi import APIRouter, File, Form, Request, UploadFile
from fastapi.responses import JSONResponse, Response
from fastapi.routing import APIRoute
from starlette.concurrency import run_in_threadpool

from app.core import model_versions, office_report_pdf
from app.core.drawing_set import slug
from app.core.local_browser_origin import loopback_request_allowed
from app.core.office_words import history_csv
from app.core.shared_documents import MAX_DOCUMENTS
from app.core.shared_memory import MemoryOffice
from app.core.shared_office import MAX_MODEL, OfficeError, key_hash

FOLDER = 'ARCHITECT_SHARED_OFFICE_DIR'
SETUP = 'ARCHITECT_SHARED_OFFICE_SETUP_SHA256'
PRIVATE = {'Cache-Control': 'no-store', 'Vary': 'Authorization', 'X-Content-Type-Options': 'nosniff'}
MAX_BODY = 64 * 1024


@lru_cache(maxsize=1)
def office():
    return MemoryOffice(os.environ[FOLDER])


def forwarded(request):
    return any(h in request.headers for h in ('forwarded', 'x-forwarded-for', 'x-forwarded-host', 'x-real-ip'))


def local(request):
    return loopback_request_allowed(request.scope) and not forwarded(request)


def allowed(request):
    if loopback_request_allowed(request.scope):
        return True
    hosts, origins = request.headers.getlist('host'), request.headers.getlist('origin')
    if request.url.scheme != 'https' or len(hosts) != 1:
        return False
    if origins:
        site = urlsplit(origins[0])
        return len(origins) == 1 and site.scheme == 'https' and site.netloc.lower().removesuffix(':443') == hosts[0].lower().removesuffix(':443')
    return request.headers.get('sec-fetch-site', 'same-origin') in ('same-origin', 'none')


def refusal(status, detail, **extra):
    return JSONResponse({'detail': detail, **extra}, status_code=status, headers=PRIVATE)


class PrivateRoute(APIRoute):
    def get_route_handler(self):
        handle = super().get_route_handler()

        async def guarded(request):
            if not allowed(request):
                return refusal(403, 'Abre los proyectos compartidos por HTTPS, desde su propia dirección.')
            try:
                return await handle(request)
            except OfficeError as exc:
                return refusal(exc.status, str(exc), **exc.extra)
            except model_versions.ModelError as exc:
                return refusal(422, str(exc))
            except model_versions.Busy:
                return refusal(503, 'El motor está ocupado con otro modelo. Vuelve a intentar en un minuto.')
        return guarded


router = APIRouter(route_class=PrivateRoute)
run = run_in_threadpool


def answer(value):
    return JSONResponse(value, headers=PRIVATE)


def download(name, data, kind):
    return Response(data, media_type=kind, headers={**PRIVATE, 'Content-Disposition': f'attachment; filename="{name}"'})


async def body(request, limit=MAX_BODY):
    raw = bytearray()
    async for part in request.stream():
        raw += part
        if len(raw) > limit:
            raise OfficeError('La solicitud es demasiado grande.', 413)
    try:
        value = json.loads(raw)
    except (ValueError, RecursionError):
        value = None
    if not isinstance(value, dict):
        raise OfficeError('La solicitud no es válida.', 400)
    return value


def bearer(request):
    parts = request.headers.get('authorization', '').split(' ')
    return parts[1] if len(parts) == 2 and parts[0].lower() == 'bearer' else ''


async def person(request):
    me = await run(office().who, bearer(request))
    if not me:
        raise OfficeError('Tu acceso a esta oficina terminó. Pide un enlace nuevo.', 401)
    return me


@router.post('/offices')
async def create_office(request: Request):
    value = await body(request)
    expected = os.getenv(SETUP, '')
    if expected:
        given = value.get('setup')
        if not isinstance(given, str) or not hmac.compare_digest(key_hash(given), expected.lower()):
            raise OfficeError('La clave para crear oficinas no es correcta.', 403)
    elif not local(request):
        raise OfficeError('Este servidor no permite crear oficinas desde fuera. Quien lo administra debe definir una clave.', 403)
    return answer({'key': await run(office().create, value.get('name'), value.get('person'), value.get('role'))})


@router.post('/join')
async def join(request: Request):
    return answer({'key': await run(office().join, (await body(request)).get('invite'))})


@router.post('/leave')
async def leave(request: Request):
    await person(request)
    await run(office().leave, bearer(request))
    return answer({})


@router.get('/state')
async def state(request: Request, rev: int = 0):
    me = await person(request)
    if rev and rev == await run(office().rev, me):
        return Response(status_code=204, headers=PRIVATE)
    wake()
    return answer(await run(office().state, me))


@router.post('/members')
async def invite(request: Request):
    me, value = await person(request), await body(request)
    return answer({'invite': await run(office().invite, me, value.get('name'), value.get('role'))})


@router.post('/members/{member}/link')
async def link(request: Request, member: str):
    return answer({'invite': await run(office().link, await person(request), member)})


@router.patch('/members/{member}')
async def change_member(request: Request, member: str):
    me, value = await person(request), await body(request)
    await run(office().change_member, me, member, value.get('role'), value.get('active'))
    return answer({})


@router.get('/memory')
async def memory(request: Request):
    return answer(await run(office().memory, await person(request)))


@router.post('/memory')
async def remember(request: Request):
    me, value = await person(request), await body(request, 4 * MAX_BODY)
    return answer({'id': await run(office().remember, me, value)})


@router.delete('/memory/{item}')
async def forget(request: Request, item: str):
    await run(office().forget, await person(request), item)
    return answer({})


@router.post('/memory/seen')
async def saw(request: Request):
    me, value = await person(request), await body(request, 4 * MAX_BODY)
    return answer({'suggestions': await run(office().saw, me, value.get('work'), value.get('style'))})


@router.post('/memory/decline')
async def decline(request: Request):
    me, value = await person(request), await body(request)
    await run(office().decline, me, value.get('key'), value.get('value'))
    return answer({})


@router.get('/memory.json')
async def memory_file(request: Request):
    found = await run(office().memory_file, await person(request))
    return download('memoria-de-la-oficina.json', json.dumps(found, ensure_ascii=False, indent=2).encode(), 'application/octet-stream')  # a file to keep, not an answer to read


@router.post('/projects')
async def create_project(request: Request):
    me, value = await person(request), await body(request)
    return answer({'id': await run(office().create_project, me, value)})


@router.get('/projects/{project}')
async def project(request: Request, project: str):
    return answer(await run(office().project, await person(request), project))


@router.patch('/projects/{project}')
async def change_project(request: Request, project: str):
    me, value = await person(request), await body(request)
    await run(office().change_project, me, project, value)
    return answer({})


@router.get('/projects/{project}/documents')
async def documents(request: Request, project: str):
    return answer(await run(office().documents, await person(request), project))


@router.put('/projects/{project}/documents')
async def save_documents(request: Request, project: str):
    me, value = await person(request), await body(request, MAX_DOCUMENTS + MAX_BODY)
    return answer({'rev': await run(office().save_documents, me, project, value.get('rev'), value.get('body'))})


@router.post('/documents')
async def move_documents(request: Request):
    """A project kept in somebody's browser joins the office."""
    me, value = await person(request), await body(request, MAX_DOCUMENTS + MAX_BODY)
    project = value.get('project')
    if project is not None and not isinstance(project, str):
        raise OfficeError('Ese proyecto no existe.', 404)
    return answer({'id': await run(office().move_documents, me, value.get('body'), project or None, value.get('name'))})


@router.get('/projects/{project}/compare')
async def compare(request: Request, project: str, before: int, after: int):
    return answer(await run(office().compare, await person(request), project, before, after))


@router.get('/projects/{project}/plan')
async def plan(request: Request, project: str, before: int, after: int):
    return answer(await run(office().plan, await person(request), project, before, after))


@router.get('/proposals/{proposal}/plan')
async def proposal_plan(request: Request, proposal: str):
    return answer(await run(office().proposal_plan, await person(request), proposal))


@router.get('/projects/{project}/versions/{number}')
async def version(request: Request, project: str, number: int):
    name, data = await run(office().version_file, await person(request), project, number)
    return download(f'{slug(name)}-v{number}.ifc', data, 'application/x-step')


@router.post('/projects/{project}/restore')
async def restore(request: Request, project: str):
    me, value = await person(request), await body(request)
    number = await run(office().restore, me, project, whole(value.get('number')), whole(value.get('version')), value.get('note'))
    wake()
    return answer({'version': number})


def whole(value):
    if type(value) is not int or not 0 <= value < 10**6:
        raise OfficeError('La versión no es válida.')
    return value


@router.post('/models/{project}')
async def propose(request: Request, project: str, file: UploadFile = File(...), base: int = Form(...), title: str = Form(...), reason: str = Form(...),
                  asked_by: str = Form(''), cost: int | None = Form(None), delay: int | None = Form(None)):
    me = await person(request)
    blob = await file.read(MAX_MODEL + 1)
    proposal = await run(office().propose, me, project, base, title, reason, blob, asked_by, cost, delay)
    wake()
    return answer({'id': proposal})


@router.get('/proposals/{proposal}/file')
async def proposal_file(request: Request, proposal: str, updated: bool = False):
    me = await person(request)
    name, data = await run(office().updated_file if updated else office().proposal_file, me, proposal)
    return download(f'{slug(name)}-propuesta.ifc', data, 'application/x-step')


@router.post('/proposals/{proposal}/preview')
async def preview(request: Request, proposal: str):
    return answer(await run(office().preview, await person(request), proposal))


@router.post('/proposals/{proposal}/approve')
async def approve(request: Request, proposal: str):
    me, value = await person(request), await body(request)
    number = await run(office().approve, me, proposal, whole(value.get('version')), value.get('choices', {}), value.get('note'))
    wake()
    return answer({'version': number})


@router.post('/proposals/{proposal}/reject')
async def reject(request: Request, proposal: str):
    me, value = await person(request), await body(request)
    await run(office().close, me, proposal, value.get('note'))
    return answer({})


@router.post('/proposals/{proposal}/withdraw')
async def withdraw(request: Request, proposal: str):
    await run(office().close, await person(request), proposal, '', True)
    return answer({})


@router.post('/projects/{project}/observations')
async def observe(request: Request, project: str):
    me, value = await person(request), await body(request)
    return answer({'id': await run(office().observe, me, project, value)})


@router.post('/observations/{observation}')
async def reply(request: Request, observation: str):
    me, value = await person(request), await body(request)
    await run(office().reply, me, observation, value.get('kind'), value.get('text'))
    return answer({})


@router.get('/history')
async def history(request: Request, project: str | None = None, before: int | None = None):
    return answer(await run(office().history, await person(request), project, before))


@router.get('/history.csv')
async def history_file(request: Request, project: str | None = None):
    found = await run(office().history, await person(request), project, None, 10**9)
    return download('historial.csv', history_csv(found['events']).encode(), 'text/csv; charset=utf-8')


@router.get('/report')
async def report(request: Request, days: int = 7):
    found = await run(office().report, await person(request), days)
    return answer({**found, 'events': found['events'][:200]})


@router.get('/report.pdf')
async def report_file(request: Request, days: int = 7):
    found = await run(office().report, await person(request), days)
    return download(f"resumen-{found['today']}.pdf", await run(office_report_pdf.build, found), 'application/pdf')


# One thread draws the sheets of new models, so nobody waits for them.
_drawing = threading.Lock()


def _draw():
    try:
        while job := office().undrawn():
            group, sha, blob = job
            try:
                sheets = model_versions.sheets(blob)
            except Exception:
                sheets = {'error': 'No se pudieron dibujar las láminas.'}
            office().drawn(group, sha, sheets)
        while job := office().unmeasured():
            kind, group, key, blob = job
            try:
                value = {'elements': model_versions.quantities(blob)} if kind == 'measure' else model_versions.compare(*blob)
                value.pop('touched', None)
            except model_versions.Busy:
                continue  # Each attempt already waits.
            except Exception as exc:
                value = {'error': str(exc) if isinstance(exc, model_versions.ModelError) else 'No se pudo leer el modelo.'}
            office().measured(kind, group, key, value)
    finally:
        _drawing.release()
    if office().undrawn() or office().unmeasured():  # Arrived between the last look and the release.
        wake()


def wake():
    if _drawing.acquire(blocking=False):
        try:
            threading.Thread(target=_draw, name='shared-office-sheets', daemon=True).start()
        except RuntimeError:
            _drawing.release()


def mount(app):
    enabled = bool(os.getenv(FOLDER))

    @app.get('/api/v1/shared-office', include_in_schema=False)
    async def status():
        return JSONResponse({'enabled': enabled, 'setup': bool(os.getenv(SETUP))}, headers=PRIVATE)
    if enabled:
        from app.api.shared_client import router as client_router
        from app.api.shared_builder import router as builder_router
        from app.api.shared_review import engineer_router, inspector_router
        for part in (router, client_router, builder_router, engineer_router, inspector_router):
            app.include_router(part, prefix='/api/v1/shared-office', tags=['shared-office'])
    return enabled
