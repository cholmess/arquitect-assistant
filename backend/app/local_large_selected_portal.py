"""Separate opt-in private portal; no ordinary routes, no main app mount."""
import asyncio
import hashlib
import hmac
from pathlib import Path
import threading

from starlette.applications import Starlette
from starlette.concurrency import run_in_threadpool
from starlette.requests import ClientDisconnect
from starlette.responses import Response,JSONResponse
from starlette.routing import Route

from app.core import large_selected_portal_transport as tr
from app.core.large_selected_worker_errors import SelectedOperationFailure
from app.local_work_order_portal import (HEADERS,HASH,TOKEN,InputError,fail,values,header,length,
                                        FramedBody,bounded_thread,AdmittedResponse)
from app.local_mixed_revision_portal import _wait_reap

ASSETS=Path(__file__).with_name("local_large_selected_portal_assets")
STATIC={"/":("index.html","text/html"),"/app.js":("app.js","application/javascript"),"/style.css":("style.css","text/css")}


async def _operation(request,mode,meta,parts):
    cancelled=threading.Event()
    task=asyncio.create_task(run_in_threadpool(tr.run,mode,meta,parts,cancelled))
    async def watch():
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


def create_app(token_digest=None,*,port=8766):
    if type(port) is not int or not 1024<=port<=65535:raise ValueError("Puerto local inválido.")
    host=f"127.0.0.1:{port}";origin="http://"+host;gate=threading.BoundedSemaphore(1)

    def guard(request,post=False):
        if not isinstance(token_digest,str) or not HASH.fullmatch(token_digest):
            return fail(404,"Portal seleccionado local deshabilitado.")
        scope=request.scope;hs=scope.get("headers",[])
        if len(hs)>64 or sum(len(k)+len(v) for k,v in hs)>16*1024:return fail(431,"Cabeceras exceden límites.")
        try:
            if (scope.get("scheme")!="http" or scope.get("query_string") or tuple(scope.get("client") or ())[:1]!=("127.0.0.1",)
                    or tuple(scope.get("server") or ())!=("127.0.0.1",port) or header(request,"host")!=host):
                return fail(403,"Acceso exclusivamente local no autorizado.")
            if any(k.lower() in (b"forwarded",b"x-real-ip",b"via",b"cookie")
                   or k.lower().startswith(b"x-forwarded-") for k,v in hs):
                return fail(403,"No se admite proxy ni sesión ambiental.")
            origins=values(request,"origin")
            if origins and origins!=[origin.encode("ascii")]:return fail(403,"Origen no autorizado.")
            if post:
                if origins!=[origin.encode("ascii")]:return fail(403,"Origen local explícito requerido.")
                auth=header(request,"authorization")
                if not auth.startswith("Bearer ") or not TOKEN.fullmatch(auth[7:]) or not hmac.compare_digest(
                        hashlib.sha256(auth[7:].encode("ascii")).hexdigest(),token_digest):
                    return fail(403,"Acceso local no autorizado.")
                if any(k.lower().startswith(b"x-") and k.lower()!=tr.HEADER.encode("ascii") for k,v in hs):
                    return fail(400,"Encuadre ajeno no admitido.")
            elif (values(request,"content-length") not in ([],[b"0"]) or values(request,"authorization")
                    or values(request,tr.HEADER) or any(k.lower() in (b"transfer-encoding",b"content-encoding") for k,v in hs)):
                return fail(400,"Recurso local no admite carga ni credenciales.")
        except (InputError,TypeError,IndexError,ValueError):return fail(403,"Acceso local no autorizado.")
        return None

    async def static(request):
        denied=guard(request)
        if denied is not None:return denied
        filename,mime=STATIC[request.url.path]
        try:data=(ASSETS/filename).read_bytes()
        except OSError:return fail(404,"Interfaz local no instalada.")
        return Response(data,media_type=mime,headers=HEADERS)

    async def operate(request):
        denied=guard(request,True)
        if denied is not None:return denied
        mode=request.url.path[1:]
        try:
            if header(request,"content-type")!="application/octet-stream":
                raise InputError(415,"Carga binaria de longitud exacta requerida.")
            if any(k.lower() in (b"transfer-encoding",b"content-encoding") for k,v in request.scope["headers"]):
                raise InputError(400,"No se admite compresión ni carga sin longitud.")
            total=length(request,"content-length",tr.route_total(mode))
            ml=length(request,tr.HEADER,tr.MAX_META)
            if ml>=total:raise InputError(400,"Longitudes contradictorias.")
        except InputError as e:return fail(e.status,e.message)
        if not gate.acquire(False):return fail(429,"Operador local ocupado. Espera a que termine la operación anterior.")
        transferred=False
        try:
            body=FramedBody(request,total);meta=await body.take(ml)
            m,expected=await bounded_thread(tr.pins,mode,meta)
            if expected!=total:raise InputError(400,"Longitudes no coinciden con declaraciones exactas.")
            parts={}
            for k in tr.PARTS[mode]:
                pin=m["parts"][k];raw=await body.take(pin["bytes"])
                await bounded_thread(tr.check_data,raw,pin);parts[k]=raw
            await body.finish()
            data=await _operation(request,mode,meta,parts)
            response=AdmittedResponse(data,gate,"application/octet-stream" if mode=="execute" else "application/json")
            transferred=True;return response
        except InputError as e:return fail(e.status,e.message)
        except tr.SizeLimit:return fail(413,"Entradas superan límites locales seleccionados.")
        except ClientDisconnect:return fail(400,"Operación local interrumpida.")
        except SelectedOperationFailure as e:return JSONResponse(e.public(),status_code=422,headers=HEADERS)
        except Exception:return fail(422,"Originales, selección o salida no verificables dentro de los límites locales; revisa el plan o usa CLI.")
        finally:
            if not transferred:gate.release()

    async def unknown(request):
        return fail(404,"Recurso del portal seleccionado no disponible.")

    routes=[Route(k,static,methods=["GET"]) for k in STATIC]
    routes.extend(Route("/"+mode,operate,methods=["POST"]) for mode in tr.PARTS)
    routes.append(Route("/{rest:path}",unknown,methods=["GET","HEAD","POST","OPTIONS","PUT","PATCH","DELETE","TRACE","CONNECT"]))
    return Starlette(routes=routes)
