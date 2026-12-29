"""Local raw-body operator service; deliberately not mounted in main.py."""
import asyncio
from contextlib import asynccontextmanager
import hashlib
import hmac
import os
import re
import json
import time
import threading

from starlette.applications import Starlette
from starlette.concurrency import run_in_threadpool
from starlette.requests import Request, ClientDisconnect
from starlette.responses import JSONResponse, Response
from starlette.routing import Route

from app.core import large_ifc as core
from app.core.large_ifc_jobs import Jobs, TERMINAL
from app.core.ifc_product_delta import compare_registers
from app.core.plan_compiler import valid_name
from app.core.upload_admission import WeightedAdmission


class InputError(Exception):
    def __init__(self, status, message):
        self.status, self.message = status, message


def header(request, name):
    values = [v for k, v in request.scope["headers"] if k.lower() == name.encode("ascii")]
    if len(values) != 1:
        raise InputError(400, "Cabeceras de carga ausentes o ambiguas.")
    try:
        return values[0].decode("ascii")
    except UnicodeError:
        raise InputError(400, "Cabeceras de carga inválidas.") from None


def size(request, name, limit):
    value = header(request, name)
    if not value or len(value) > 12 or not value.isdecimal():
        raise InputError(400, "Tamaño de carga inválido.")
    count = int(value)
    if count > limit:
        raise InputError(413, "Carga excede límite IFC grande.")
    if count < 1:
        raise InputError(400, "IFC vacío.")
    return count


def filename(request, name):
    value = header(request, name)
    if not valid_name(value):
        raise InputError(400, "Nombre IFC inválido.")
    return value


class FramedBody:
    """Read and release one source at a time, no file staging or replay."""
    def __init__(self, request, deadline, total):
        self.iterator = request.stream().__aiter__()
        self.pending = memoryview(b"")
        self.deadline = deadline
        self.total = total
        self.received = 0

    async def next(self):
        remaining = self.deadline - time.monotonic()
        if remaining <= 0:
            raise InputError(408, "Tiempo de carga IFC excedido.")
        try:
            part = await asyncio.wait_for(self.iterator.__anext__(), remaining)
            self.received += len(part)
            if self.received > self.total:
                raise InputError(400, "Carga contiene bytes adicionales.")
            return part
        except asyncio.TimeoutError:
            raise InputError(408, "Tiempo de carga IFC excedido.") from None
        except StopAsyncIteration:
            return None

    async def source(self, length):
        data = bytearray()
        while len(data) < length:
            if not self.pending:
                part = await self.next()
                if part is None:
                    raise InputError(400, "Carga incompleta.")
                self.pending = memoryview(part)
                if not self.pending:
                    continue
            take = min(length - len(data), len(self.pending))
            data.extend(self.pending[:take])
            self.pending = self.pending[take:] if take < len(self.pending) else memoryview(b"")
        return data

    async def finish(self):
        if self.pending:
            raise InputError(400, "Carga contiene bytes adicionales.")
        while True:
            part = await self.next()
            if part is None:
                return
            if part:
                raise InputError(400, "Carga contiene bytes adicionales.")


async def run_bounded_thread(fn, *args, cancel_event=None):
    """Keep request admission until the bounded native child has been reaped,
    including external ASGI task cancellation while its thread is working."""
    task = asyncio.create_task(run_in_threadpool(fn, *args))
    try:
        return await asyncio.shield(task)
    except asyncio.CancelledError:
        if cancel_event is not None:cancel_event.set()
        while not task.done():
            try:
                await asyncio.shield(task)
            except asyncio.CancelledError:
                continue
            except Exception:
                break
        # Retrieve any exception so it cannot leak as an unhandled task error.
        if not task.cancelled():
            task.exception()
        raise



def json_result(result):
    data = json.dumps(result, ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode()
    if len(data) > core.MAX_RESPONSE:
        raise InputError(422, "Resultado supera límite de respuesta IFC grande.")
    return Response(data, media_type="application/json", headers={"Cache-Control": "no-store"})


def failure(code, detail):
    headers = {"Cache-Control": "no-store"}
    if code == 429:
        headers["Retry-After"] = "10"
    return JSONResponse({"detail": detail}, status_code=code, headers=headers)


def job_headers(request, pair):
    if header(request, "content-type") != "application/octet-stream":
        raise InputError(415, "Use application/octet-stream con tamaños exactos.")
    if any(k.lower() in (b"transfer-encoding", b"content-encoding") for k, _ in request.scope["headers"]):
        raise InputError(400, "No se admite compresión ni carga sin longitud exacta.")
    total=size(request,"content-length",core.MAX_SOURCE*(2 if pair else 1))
    if pair:
        rows=[(filename(request,f"x-{side}-name"),size(request,f"x-{side}-length",core.MAX_SOURCE),
               header(request,f"x-{side}-sha256")) for side in ("baseline","current")]
        if sum(row[1] for row in rows)!=total:
            raise InputError(400,"Longitudes de versiones no coinciden con la carga.")
        coordinates=header(request,"x-confirm-common-coordinates")
        if coordinates not in ("true","false"):
            raise InputError(400,"Declare coordenadas comunes true o false.")
    else:
        rows=[(filename(request,"x-ifc-name"),total,header(request,"x-ifc-sha256"))]
        coordinates="false"
    if any(not core.SHA256.fullmatch(row[2]) for row in rows):
        raise InputError(400,"SHA-256 de fuente inválido.")
    return total,rows,coordinates=="true"


def verify_immutable_source(blob, claimed):
    if not hmac.compare_digest(hashlib.sha256(blob).hexdigest(),claimed):
        raise InputError(422,"SHA-256 de fuente no coincide.")
    return bytes(blob)


class BoundedResultResponse(Response):
    def __init__(self, data, gate, *, media_type="application/json", headers=None):
        super().__init__(data,media_type=media_type,headers={"Cache-Control":"no-store",**(headers or {})})
        self.gate=gate

    async def __call__(self,scope,receive,send):
        try:
            await asyncio.wait_for(super().__call__(scope,receive,send),timeout=30)
        finally:
            self.gate.release(1)


def create_app(digest=None, *, recheck_capacity=False, enable_jobs=False, enable_specialty=False):
    gate = WeightedAdmission(1)
    jobs=Jobs(gate,run_bounded_thread,lambda result:json_result(result).body,
              (lambda:core.capacity_check()) if recheck_capacity else None) if enable_jobs else None

    def guard(request):
        if digest is None:
            return failure(404, "Servicio IFC grande deshabilitado.")
        if ("/large-ifc/jobs/" in request.url.path or "/large-ifc/specialty/" in request.url.path) and (len(request.scope["headers"])>64 or sum(len(k)+len(v) for k,v in request.scope["headers"])>16*1024):
            return failure(431,"Cabeceras IFC grandes exceden límites.")
        if not core.authorized(request.scope, digest):
            return failure(403, "Acceso local no autorizado.")
        if "/large-ifc/jobs/" in request.url.path and request.method in ("GET","HEAD","DELETE"):
            hs=request.scope["headers"]
            lengths=[v for k,v in hs if k.lower()==b"content-length"]
            if any(k.lower() in (b"transfer-encoding",b"content-encoding") for k,_ in hs) or lengths not in ([],[b"0"]):
                return failure(400,"Estado, descarga y cancelación IFC no admiten cuerpo.")
        if recheck_capacity and not core.capacity_check():
            if jobs is not None and (active_job := jobs.get()) is not None:
                jobs.cancel(active_job,"failed")
            return failure(503, "Capacidad dedicada IFC no verificada; servicio no disponible.")
        return None

    async def handle(request: Request):
        denied=guard(request)
        if denied is not None:
            return denied
        pair = request.url.path.endswith("delta-preview")
        try:
            if header(request, "content-type") != "application/octet-stream":
                raise InputError(415, "Use application/octet-stream con tamaños exactos.")
            if any(k.lower() in (b"transfer-encoding", b"content-encoding") for k, _ in request.scope["headers"]):
                raise InputError(400, "No se admite compresión ni carga sin longitud exacta.")
            total = size(request, "content-length", core.MAX_SOURCE * (2 if pair else 1))
            if pair:
                aname, bname = filename(request, "x-baseline-name"), filename(request, "x-current-name")
                alen, blen = size(request, "x-baseline-length", core.MAX_SOURCE), size(request, "x-current-length", core.MAX_SOURCE)
                if total != alen + blen:
                    raise InputError(400, "Longitudes de versiones no coinciden con la carga.")
                coordinates = header(request, "x-confirm-common-coordinates")
                if coordinates not in ("true", "false"):
                    raise InputError(400, "Declare coordenadas comunes true o false.")
            else:
                aname = filename(request, "x-ifc-name")
        except InputError as exc:
            return failure(exc.status, exc.message)
        if not gate.try_acquire(1):
            return failure(429, "Motor IFC grande ocupado; intente más tarde.")
        transferred=False
        try:
            stream = FramedBody(request, time.monotonic() + core.UPLOAD_WALL, total)
            if not pair:
                a = await stream.source(total)
                await stream.finish()
                result = await run_bounded_thread(core.inspect_source, aname, a)
                del a
            else:
                a = await stream.source(alen)
                baseline = await run_bounded_thread(core.inspect_source, aname, a)
                del a
                b = await stream.source(blen)
                await stream.finish()
                current = await run_bounded_thread(core.inspect_source, bname, b)
                del b
                result = await run_bounded_thread(compare_registers, baseline, current, coordinates == "true")
                del baseline, current
            serialized=await run_bounded_thread(json_result, result)
            response=BoundedResultResponse(serialized.body,gate)
            transferred=True
            return response
        except InputError as exc:
            return failure(exc.status, exc.message)
        except ClientDisconnect:
            return failure(400, "Carga interrumpida.")
        except ValueError as exc:
            return failure(422, str(exc))
        except Exception:
            return failure(422, "No se pudo verificar IFC grande.")
        finally:
            if not transferred:gate.release(1)

    async def submit(request: Request):
        denied=guard(request)
        if denied is not None:
            return denied
        if jobs.closed:return failure(503,"Servicio IFC grande en cierre.")
        pair=request.url.path.endswith("delta-preview")
        try:
            total,rows,coordinates=job_headers(request,pair)
        except InputError as exc:
            return failure(exc.status,exc.message)
        if not gate.try_acquire(1):
            return failure(429,"Motor IFC grande ocupado; intente más tarde.")
        sources=[]
        accepted=False
        try:
            stream=FramedBody(request,time.monotonic()+core.UPLOAD_WALL,total)
            for name,length,expected in rows:
                blob=await stream.source(length)
                data=await run_bounded_thread(verify_immutable_source,blob,expected)
                del blob
                sources.append((name,data))
                del data
            await stream.finish()
            if recheck_capacity and not core.capacity_check():
                return failure(503,"Capacidad dedicada IFC no verificada; servicio no disponible.")
            metadata=[{"name":name,"bytes":length,"sha256":expected} for name,length,expected in rows]
            job=jobs.start(sources,metadata,coordinates)
            accepted=True
            # The task owns the only permit from now on, independently of
            # HTTP disconnect or cancellation while returning this receipt.
            return JSONResponse(job.public(),status_code=202,headers={
                "Cache-Control":"no-store","Location":f"/api/v1/large-ifc/jobs/{job.id}","Retry-After":"2"})
        except InputError as exc:
            return failure(exc.status,exc.message)
        except ClientDisconnect:
            return failure(400,"Carga interrumpida.")
        except Exception:
            return failure(422,"No se pudo admitir IFC grande.")
        finally:
            if not accepted:
                sources.clear()
                gate.release(1)

    def lookup(request):
        job_id=request.path_params.get("job_id")
        if job_id is not None and not re.fullmatch(r"[A-Za-z0-9_-]{32}",job_id):
            return None
        return jobs.get(job_id)

    async def status(request: Request):
        denied=guard(request)
        if denied is not None:
            return denied
        job=lookup(request)
        if job is None:
            return failure(404,"Trabajo IFC no disponible.")
        return JSONResponse(job.public(),headers={"Cache-Control":"no-store"})

    async def result(request: Request):
        denied=guard(request)
        if denied is not None:
            return denied
        job=lookup(request)
        if job is None:
            return failure(404,"Trabajo IFC no disponible.")
        if job.state!="succeeded" or job.result is None:
            return failure(409,"Resultado IFC no disponible.")
        # An in-flight result owns the same dedicated permit as execution and
        # upload. A TTL/delete can drop the receipt, but cannot admit a new
        # job while this response still holds its old immutable bytes.
        if not gate.try_acquire(1):
            return failure(429,"Motor o descarga IFC ocupado; intente más tarde.")
        try:return BoundedResultResponse(job.result,gate)
        except BaseException:
            gate.release(1);raise

    async def cancel(request: Request):
        denied=guard(request)
        if denied is not None:
            return denied
        job=lookup(request)
        if job is None:
            return failure(404,"Trabajo IFC no disponible.")
        if job.state in TERMINAL:
            jobs.forget(job)
            return Response(status_code=204,headers={"Cache-Control":"no-store"})
        jobs.cancel(job)
        return JSONResponse(job.public(),status_code=202,headers={"Cache-Control":"no-store","Retry-After":"2"})

    async def specialty(request: Request):
        from app.core import large_specialty as draft
        denied=guard(request)
        if denied is not None:return denied
        try:
            total,rows,_=job_headers(request,False)
            name,_,expected=rows[0]
            config=None
            space_catalog=request.url.path.endswith("/storeys-with-spaces")
            if space_catalog and header(request,"x-confirm-space-ancestry")!="true":raise InputError(400,"Confirma consulta explícita de ascendencia de espacios IFC.")
            if request.url.path.endswith("/generate"):
                def unique(pairs):
                    out={}
                    for k,v in pairs:
                        if k in out:raise ValueError("Clave duplicada.")
                        out[k]=v
                    return out
                def invalid(_):raise ValueError("Constante inválida.")
                raw=header(request,"x-draft-config")
                if len(raw)>draft.MAX_CONFIG:raise InputError(413,"Configuración demasiado extensa.")
                config=json.loads(raw,object_pairs_hook=unique,parse_constant=invalid)
                draft.validate_request(config)
        except InputError as exc:return failure(exc.status,exc.message)
        except (ValueError,TypeError,RecursionError):return failure(400,"Configuración de borrador IFC dedicada inválida.")
        if not gate.try_acquire(1):return failure(429,"Motor IFC grande ocupado; intente más tarde.")
        event=threading.Event();watch=None;transferred=False;blob=None
        try:
            stream=FramedBody(request,time.monotonic()+core.UPLOAD_WALL,total)
            blob=await stream.source(total);await stream.finish()
            if recheck_capacity and not core.capacity_check():return failure(503,"Capacidad dedicada IFC no verificada.")
            async def watchdog():
                try:
                    while not event.is_set():
                        await asyncio.sleep(draft.CAPACITY_POLL)
                        if recheck_capacity and not core.capacity_check():
                            event.set();return
                        if await request.is_disconnected():
                            event.set();return
                except asyncio.CancelledError:raise
                except Exception:event.set()
            watch=asyncio.create_task(watchdog())
            if space_catalog:
                def scoped_catalog():return draft.run(name,blob,expected,None,event,space_catalog=True)
                output=await run_bounded_thread(scoped_catalog,cancel_event=event)
            else:output=await run_bounded_thread(draft.run,name,blob,expected,config,event,cancel_event=event)
            blob=None
            if event.is_set() or (recheck_capacity and not core.capacity_check()):
                return failure(503,"Borrador IFC interrumpido o capacidad no verificada.")
            if config is None:
                serialized=await run_bounded_thread(json_result,output)
                response=BoundedResultResponse(serialized.body,gate)
            else:
                response=BoundedResultResponse(output,gate,media_type="application/zip",
                    headers={"Content-Disposition":'attachment; filename="specialty-draft.zip"'})
            if event.is_set() or (recheck_capacity and not core.capacity_check()):
                return failure(503,"Borrador IFC interrumpido o capacidad no verificada.")
            transferred=True
            return response
        except InputError as exc:return failure(exc.status,exc.message)
        except ClientDisconnect:return failure(400,"Carga interrumpida.")
        except ValueError as exc:
            return failure(503,"Borrador IFC interrumpido o capacidad no verificada.") if event.is_set() else failure(422,str(exc))
        except Exception:return failure(422,"No se pudo producir borrador IFC dedicado verificable.")
        finally:
            blob=None
            if watch is not None:watch.cancel()
            if not transferred:gate.release(1)


    routes=[
        Route("/api/v1/large-ifc/inspect", handle, methods=["POST"]),
        Route("/api/v1/large-ifc/delta-preview", handle, methods=["POST"]),
    ]
    if enable_specialty:
        base="/api/v1/large-ifc/specialty"
        routes.extend([Route(base+"/storeys",specialty,methods=["POST"]),Route(base+"/storeys-with-spaces",specialty,methods=["POST"]),Route(base+"/generate",specialty,methods=["POST"])])
    if jobs is not None:
        base="/api/v1/large-ifc/jobs"
        routes.extend([
            Route(base+"/inspect",submit,methods=["POST"]),
            Route(base+"/delta-preview",submit,methods=["POST"]),
            Route(base+"/current",status,methods=["GET"]),
            Route(base+"/{job_id}",status,methods=["GET"]),
            Route(base+"/{job_id}/result",result,methods=["GET"]),
            Route(base+"/{job_id}",cancel,methods=["DELETE"]),
        ])

    @asynccontextmanager
    async def lifespan(_):
        try:
            yield
        finally:
            if jobs is not None:
                await jobs.close()

    return Starlette(routes=routes,lifespan=lifespan)


app = create_app(core.load_token_digest(), recheck_capacity=True,
                 enable_jobs=os.environ.get("ARCHITECT_LARGE_IFC_ASYNC_JOBS")=="true",
                 enable_specialty=os.environ.get("ARCHITECT_LARGE_IFC_SPECIALTY_DRAFT")=="true")
