"""Source readiness on the existing opt-in loopback portal, never shared API."""
import hmac
from starlette.requests import ClientDisconnect
from starlette.routing import Route
from app.core import documentary_work_order as op, office_source_readiness as readiness

READINESS_HEADERS=("x-readiness-manifest-length","x-readiness-pins-length")

def routes(guard,gate):
    from app.local_work_order_portal import (InputError,fail,values,header,length,FramedBody,bounded_thread,AdmittedResponse)
    from app.local_mixed_portal import MIXED_HEADERS
    from app.local_mixed_composer_portal import HEADERS as MIXED_COMPOSE_HEADERS
    async def readiness_route(request):
        denied=guard(request,True)
        if denied is not None:return denied
        try:
            if any(values(request,k) for k in ("x-order-length","x-plan-length","x-confirmation-sha256","x-closure-config-length",
                    "x-gate-config-length","x-selection-length","x-pins-length","x-drawing-spec-length",
                    "x-drawing-inventory-length","x-drawing-choices-length",*MIXED_HEADERS,*MIXED_COMPOSE_HEADERS)):
                raise InputError(400,"Sólo encuadre de diagnóstico explícito.")
            if header(request,"content-type")!="application/octet-stream":raise InputError(415,"Carga binaria de longitud exacta requerida.")
            if any(k.lower() in (b"transfer-encoding",b"content-encoding") for k,v in request.scope["headers"]):raise InputError(400,"No se admite compresión ni carga sin longitud.")
            total=length(request,"content-length",readiness.MAX_TOTAL+readiness.MAX_MANIFEST+16*1024)
            ml=length(request,READINESS_HEADERS[0],readiness.MAX_MANIFEST)
            pl=length(request,READINESS_HEADERS[1],16*1024)
            if ml+pl>total:raise InputError(400,"Longitudes contradictorias.")
        except InputError as e:return fail(e.status,e.message)
        if not gate.acquire(False):return fail(429,"Operador local ocupado.")
        transferred=False
        try:
            body=FramedBody(request,total);raw=await body.take(ml);pins_raw=await body.take(pl)
            _,pins=await bounded_thread(readiness.transport_pins,raw,pins_raw,op)
            if ml+pl+sum(p["bytes"] for p in pins)!=total:raise InputError(400,"Longitudes de fuentes no coinciden.")
            files={}
            for p in pins:
                b=await body.take(p["bytes"])
                if not hmac.compare_digest(await bounded_thread(op.raw_sha,b),p["sha256"]):raise InputError(422,"Fuente exacta no coincide con SHA declarado.")
                files[p["name"]]=b
            await body.finish()
            data=await bounded_thread(readiness.browser_report,raw,pins_raw,files,op)
            if not isinstance(data,bytes) or not 0<len(data)<=readiness.MAX_REPORT:raise ValueError("Informe fuera de límites.")
            response=AdmittedResponse(data,gate,"application/json");transferred=True;return response
        except InputError as e:return fail(e.status,e.message)
        except ClientDisconnect:return fail(400,"Carga interrumpida.")
        except (ValueError,TypeError,KeyError,AttributeError,UnicodeError,RecursionError,OverflowError):return fail(422,"Diagnóstico no verificable; revisa declaraciones y límites.")
        except Exception:return fail(422,"No se pudo completar el diagnóstico local.")
        finally:
            if not transferred:gate.release()
    return [Route("/source-readiness",readiness_route,methods=["POST"])]
