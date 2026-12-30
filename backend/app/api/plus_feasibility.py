"""Explicit opt-in local Plus scenario evaluator, not connected to market data."""
import os
import re
from threading import Lock
from starlette.concurrency import run_in_threadpool
from fastapi import APIRouter, HTTPException, Request, Response
from starlette.requests import ClientDisconnect
from app.core.plus_feasibility import MAX_BODY,evaluate_raw,screen_raw,context_raw,transit_raw,retail_layout_raw,retail_concept_export_raw,polygon_scenario_raw,sha

router=APIRouter()
_HOST=re.compile(r"(?:127\.0\.0\.1|localhost|\[::1\])(?::[0-9]{1,5})?")
_EXPORT_LOCK=Lock()
_HEADERS={"cache-control":"no-store","referrer-policy":"no-referrer","x-content-type-options":"nosniff"}


def _local(request):
    # This experimental route is direct trusted loopback only, not a proxy or
    # Docker Desktop native operator, and does not infer peer from headers.
    headers=request.scope.get("headers",[])
    hosts=[v.decode("ascii","strict") for k,v in headers if k.lower()==b"host"]
    if (not request.client or request.client.host not in ("127.0.0.1","::1") or len(hosts)!=1
        or not _HOST.fullmatch(hosts[0]) or any(k.lower()==b"forwarded" or k.lower().startswith(b"x-forwarded-") for k,v in headers)):
        raise HTTPException(403,"Plus experimental admite sólo una sesión local directa.")
    if re.search(r":[0-9]+$",hosts[0]) and not 1<=int(hosts[0].rsplit(":",1)[1])<=65535:
        raise HTTPException(403,"Puerto local no admitido.")
    origins=[v.decode("ascii","strict") for k,v in headers if k.lower()==b"origin"]
    if len(origins)>1 or (origins and origins[0]!=request.url.scheme+"://"+hosts[0]):
        raise HTTPException(403,"Origen no autorizado para Plus experimental.")
    # Fetch Metadata is an additional browser boundary, not client authentication.
    # Direct local CLI/API clients need not emit it. An explicitly foreign
    # browser site must not be accepted merely because Origin was omitted.
    sites=[v for k,v in headers if k.lower()==b"sec-fetch-site"]
    if sites and sites!=[b"same-origin"]:
        raise HTTPException(403,"Sitio navegador no autorizado para Plus experimental.")
    if any(k.lower() in (b"content-encoding",b"transfer-encoding") for k,v in headers):
        raise HTTPException(400,"Encuadre experimental no admitido.")


async def _read(request:Request):
    try:_local(request)
    except UnicodeError:raise HTTPException(403,"Origen no admitido.")
    types=[v for k,v in request.scope.get("headers",[]) if k.lower()==b"content-type"]
    if len(types)>1:raise HTTPException(400,"Tipo de contenido ambiguo.")
    if len(types)!=1 or types[0].split(b";",1)[0].strip().lower()!=b"application/json":
        raise HTTPException(415,"Sólo JSON de escenario explícito.")
    lengths=[v for k,v in request.scope.get("headers",[]) if k.lower()==b"content-length"]
    if len(lengths)>1:raise HTTPException(400,"Longitud ambigua.")
    if lengths:
        if len(lengths[0])>8 or not lengths[0].isdigit():raise HTTPException(400,"Longitud no válida.")
        if int(lengths[0])>MAX_BODY:raise HTTPException(413,"Escenario supera 32 KiB.")
    data=bytearray()
    try:
        async for chunk in request.stream():
            if len(data)+len(chunk)>MAX_BODY:raise HTTPException(413,"Escenario supera 32 KiB.")
            data.extend(chunk)
    except ClientDisconnect:raise HTTPException(400,"Solicitud experimental interrumpida.")
    if lengths and len(data)!=int(lengths[0]):raise HTTPException(400,"Longitud no coincide.")
    return bytes(data)


def _response(raw):
    return Response(content=raw,media_type="application/json",headers={**_HEADERS,"X-Plus-Report-SHA256":sha(raw)})


async def _calculate(request,function):
    data=await _read(request)
    try:raw=function(data)
    except (ValueError,TypeError,KeyError,OverflowError,RecursionError,UnicodeError) as exc:
        # Never echo raw source text, prices, addresses or malformed JSON.
        raise HTTPException(422,"Revisa los campos exactos, supuestos explícitos y límites del escenario.")
    return _response(raw)


@router.post("/evaluate")
async def evaluate(request:Request):
    return await _calculate(request,evaluate_raw)


@router.post("/polygon-scenario")
async def polygon_scenario(request:Request):
    data=await _read(request)
    try:raw=await run_in_threadpool(polygon_scenario_raw,data)
    except (ValueError,TypeError,KeyError,OverflowError,RecursionError,UnicodeError):
        raise HTTPException(422,"Revisa los polígonos locales, supuestos explícitos y límites del escenario.")
    return _response(raw)


@router.post("/screen")
async def screen(request:Request):
    return await _calculate(request,screen_raw)


@router.post("/retail-layout")
async def retail_layout(request:Request):
    return await _calculate(request,retail_layout_raw)


def _concept_export_locked(data):
    if not _EXPORT_LOCK.acquire(blocking=False):
        raise HTTPException(429,"Ya se está generando un esquema conceptual local.")
    try:return retail_concept_export_raw(data)
    finally:_EXPORT_LOCK.release()


@router.post("/retail-concept-export")
async def retail_concept_export(request:Request):
    data=await _read(request)
    try:
        raw=await run_in_threadpool(_concept_export_locked,data)
    except (ValueError,TypeError,KeyError,OverflowError,RecursionError,UnicodeError):
        raise HTTPException(422,"No se pudo generar el esquema conceptual con los supuestos declarados.")
    if not isinstance(raw,bytes) or not 0<len(raw)<=2*1024*1024:
        raise HTTPException(500,"El esquema conceptual supera sus límites de salida.")
    return Response(content=raw,media_type="application/zip",headers={**_HEADERS,
        "X-Plus-Report-SHA256":sha(raw),"X-Plus-Request-SHA256":sha(data),
        "Content-Disposition":'attachment; filename="edivetra-plus-concepto.zip"'})


@router.post("/transit")
async def transit(request:Request):
    try:return await _calculate(request,transit_raw)
    except OSError:raise HTTPException(404,"Muestra pública de transporte no disponible.")


@router.get("/context")
async def context(request:Request):
    try:_local(request)
    except UnicodeError:raise HTTPException(403,"Origen no admitido.")
    try:return _response(context_raw())
    except (ValueError,KeyError,TypeError,OSError,UnicodeError):
        raise HTTPException(404,"Muestra pública territorial no disponible o no verificada.")


def mount_if_enabled(app,enabled=None):
    if enabled is None:enabled=os.environ.get("ARCHITECT_PLUS_ENABLED")=="true"
    if enabled is True:app.include_router(router,prefix="/api/v1/plus-feasibility",tags=["experimental-plus"])
