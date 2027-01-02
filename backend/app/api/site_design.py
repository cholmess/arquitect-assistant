import json
from pathlib import PurePath

from fastapi import APIRouter, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import JSONResponse
from starlette.concurrency import run_in_threadpool

from app.core import site_assistant, site_brief, site_design, site_kml, site_relief, site_types
from app.core.ifc_runtime import IFCWorkerError, run_json_worker
from app.api.plan_source import answer

router = APIRouter()
MAX_FILE, MAX_JSON = 16 * 1024 * 1024, 2 * 1024 * 1024


async def reply(request, work):
    """JSON in, JSON out, with the reason in words when it cannot be done."""
    try:
        blob = await request.body()
        if len(blob) > MAX_JSON:
            raise HTTPException(413, 'El pedido es demasiado grande.')
        raw = json.loads(blob)
        if not isinstance(raw, dict):
            raise ValueError('El pedido no es válido.')
        return JSONResponse(await run_in_threadpool(work, raw), headers={'Cache-Control': 'no-store'})
    except HTTPException:
        raise
    except IFCWorkerError as exc:
        raise HTTPException(422, 'El modelo tarda demasiado. Prueba con un edificio más corto.') from exc
    except (ValueError, RecursionError) as exc:
        raise HTTPException(422, str(exc) if type(exc) is ValueError else 'El pedido no es válido.') from exc
    except Exception as exc:
        raise HTTPException(422, 'No se pudo calcular la propuesta.') from exc


@router.get('/assistant')
async def assistant():
    return {'ai': site_assistant.enabled(), 'style': site_types.catalog()}


@router.post('/read')
async def read(file: UploadFile = File(...), unit: str = Form('')):
    """The lot of a DWG or DXF, or the text of a PDF or plain file."""
    def work(blob):
        name = PurePath(file.filename or 'archivo').name[:120]
        if not blob:
            raise ValueError('El archivo está vacío.')
        if blob[:2] == b'AC' or name.lower().endswith(('.dxf', '.dwg')):
            if unit not in ('', 'mm', 'cm', 'm', 'in', 'ft'):
                raise ValueError('Unidad no disponible.')
            try:
                result = run_json_worker('site_lot', json.dumps({'unit': unit or None}).encode() + b'\n' + blob)
            except IFCWorkerError as exc:
                raise ValueError('El plano tarda demasiado. Deja sólo el terreno, sus calles y sus curvas de nivel.') from exc
            if 'error' in result:
                raise ValueError(result['error'])
            lots = []
            for o in result['lots']:
                points, away = site_brief.site_lot.settle(o['points'])
                lots.append({**o, 'points': points, 'away': away, **({'relief': [[round(x - away[0], 3), round(y - away[1], 3), z] for x, y, z in o['relief']]} if o.get('relief') else {})})
            return {'kind': 'lot', 'name': name, **result, 'lots': lots}
        if name.lower().endswith(('.kml', '.kmz')) or b'<kml' in blob[:2000]:
            return {'kind': 'lot', 'name': name, **site_kml.read(blob)}
        return {'kind': 'text', 'name': name, 'text': site_brief.document(blob, name)}
    return await answer(file, MAX_FILE, 'El archivo supera 16 MB.', work)


@router.post('/chat')
async def chat(request: Request):
    return await reply(request, site_assistant.answer)


@router.post('/options')
async def options(request: Request):
    return await reply(request, lambda raw: site_assistant.search(raw.get('brief') or {}))


@router.post('/evaluate')
async def evaluate(request: Request):
    return await reply(request, lambda raw: site_design.evaluate(site_brief.clean(raw.get('brief') or {}), raw.get('buildings')))


@router.post('/model')
async def model(request: Request):
    """IFC of one building of the proposal, and the site options of its drawings."""
    return await reply(request, lambda raw: site_design.model(site_brief.clean(raw.get('brief') or {}), raw.get('buildings'), raw.get('chosen', 0), raw.get('project') or 'Proyecto sobre el terreno'))


@router.post('/relief')
async def relief(request: Request):
    """Contour lines and slope of the lot of a brief."""
    def work(raw):
        brief = site_design.validate({k: v for k, v in site_brief.clean(raw.get('brief') or {}).items() if k not in ('programme', 'style')})
        site = brief['site']
        if site['ground'] != 'vertices':
            raise ValueError('El terreno no tiene niveles.')
        return site_relief.describe([p[:2] for p in site['lot']], [p[2] for p in site['lot']], site.get('relief'))
    return await reply(request, work)


@router.post('/elevation')
async def elevation(request: Request):
    """Levels for a lot: an even slope told by the person or, when they ask for it, public data. Only then its place leaves the engine."""
    def work(raw):
        brief = site_design.validate({k: v for k, v in site_brief.clean(raw.get('brief') or {}).items() if k not in ('programme', 'style', 'relief', 'relief_kind')})
        if raw.get('slope_pct') is not None:
            return {'lot': site_relief.plane(brief['site']['lot'], raw['slope_pct'], raw.get('toward'), brief['north_deg']), 'relief': [], 'relief_kind': 'declarado'}
        found = site_relief.estimate(brief['site']['lot'], raw.get('latitude'), raw.get('longitude'), raw.get('zone'), brief['north_deg'], away=raw.get('away') or (0, 0))
        return {**found, 'relief_kind': 'estimado', 'note': site_relief.ESTIMATED}
    return await reply(request, work)
