"""Explicit local-only two-plan comparison; shared guard/admission and hard worker bound."""
import asyncio
import threading
from starlette.concurrency import run_in_threadpool
from starlette.requests import ClientDisconnect
from starlette.routing import Route
from app.core import mixed_revision_transport as transport

ROUTE="/mixed-plan-revision"
HEADER="x-mixed-revision-meta-length"


async def _wait_reap(task):
    while not task.done():
        try:await asyncio.shield(task)
        except asyncio.CancelledError:continue
        except Exception:break
    if not task.cancelled():task.exception()


async def compare_thread(request,raw,pairing,parts):
    cancelled=threading.Event()
    task=asyncio.create_task(run_in_threadpool(transport.run,raw,pairing,parts,cancelled))
    async def watch():
        # Upload body was fully consumed; only watch the connection now.
        while True:
            msg=await request.receive()
            if msg.get("type")=="http.disconnect":return
            await asyncio.sleep(.01)
    disconnected=asyncio.create_task(watch())
    try:
        done,_=await asyncio.wait((task,disconnected),return_when=asyncio.FIRST_COMPLETED)
        if disconnected in done:
            cancelled.set();await _wait_reap(task);raise ClientDisconnect()
        return await asyncio.shield(task)
    except asyncio.CancelledError:
        cancelled.set();await _wait_reap(task);raise
    finally:
        disconnected.cancel()
        try:await disconnected
        except asyncio.CancelledError:pass


def routes(guard,gate):
    from app.local_work_order_portal import (InputError,fail,values,header,length,FramedBody,bounded_thread,AdmittedResponse)
    from app.local_mixed_portal import MIXED_HEADERS
    from app.local_readiness_portal import READINESS_HEADERS
    from app.local_mixed_composer_portal import HEADERS as MIXED_COMPOSE_HEADERS
    async def compare(request):
        denied=guard(request,True)
        if denied is not None:return denied
        try:
            if any(values(request,k) for k in ("x-order-length","x-plan-length","x-confirmation-sha256",
                    "x-closure-config-length","x-gate-config-length","x-selection-length","x-pins-length",
                    "x-drawing-spec-length","x-drawing-inventory-length","x-drawing-choices-length",
                    *MIXED_HEADERS,*READINESS_HEADERS,*MIXED_COMPOSE_HEADERS)):
                raise InputError(400,"Sólo encuadre de comparación de planes.")
            if header(request,"content-type")!="application/octet-stream":raise InputError(415,"Carga binaria exacta requerida.")
            if any(k.lower() in (b"transfer-encoding",b"content-encoding") for k,v in request.scope["headers"]):raise InputError(400,"No se admite compresión ni carga sin longitud.")
            total=length(request,"content-length",transport.MAX_TOTAL)
            ml=length(request,HEADER,transport.MAX_META)
            if ml>=total:raise InputError(400,"Longitudes contradictorias.")
        except InputError as e:return fail(e.status,e.message)
        if not gate.acquire(False):return fail(429,"Operador local ocupado. Espera a que termine la comparación anterior.")
        transferred=False
        try:
            body=FramedBody(request,total);meta=await body.take(ml)
            m,expected=await bounded_thread(transport.pins,meta)
            if expected!=total:raise InputError(400,"Longitudes no coinciden con declaraciones exactas.")
            pairing=await body.take(m["pairing_raw"]["bytes"])
            await bounded_thread(transport.pairing_check,pairing,m)
            parts=[]
            for s in transport.SIDES:
                for k in transport.KEYS:
                    p=m[s][k];b=await body.take(p["bytes"])
                    await bounded_thread(transport.check_data,b,p);parts.append(b)
            await body.finish()
            data=await compare_thread(request,meta,pairing,parts)
            response=AdmittedResponse(data,gate,"application/json");transferred=True;return response
        except InputError as e:return fail(e.status,e.message)
        except transport.AggregateLimit:return fail(413,"Entradas agregadas superan 32 MiB del portal.")
        except ClientDisconnect:return fail(400,"Carga o comparación interrumpida.")
        except (ValueError,TypeError,KeyError,AttributeError,UnicodeError,RecursionError,OverflowError):
            return fail(422,"No se pudo comparar dentro de límites locales; revisa originales, pares y CLI.")
        except Exception:return fail(422,"Comparación local no verificable.")
        finally:
            if not transferred:gate.release()
    return [Route(ROUTE,compare,methods=["POST"])]
