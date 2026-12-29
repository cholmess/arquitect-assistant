"""Optional authenticated metadata snapshots. Not mounted by this increment.

Default disabled, no source uploads, no credential provisioning HTTP endpoint.
See SERVER_WORKSPACE.md for local operator configuration and limitations.
"""
import asyncio
import functools
import hashlib
import os
import re
from urllib.parse import urlsplit
from dataclasses import dataclass
from threading import BoundedSemaphore,Lock
from fastapi import APIRouter, HTTPException, Request
from fastapi.routing import APIRoute
from fastapi.responses import JSONResponse, Response
from starlette.concurrency import run_in_threadpool
from starlette.requests import ClientDisconnect

from app.core.server_workspace import (
    SnapshotStore, WorkspaceConfigError, WorkspaceConflict, WorkspaceInputError,
    WorkspaceStorageError, MAX_SNAPSHOT_BYTES, authorization_role,
    canonical_json, credentials_from_file, strict_json, valid_bearer, valid_id,
)
from app.core.workspace_snapshot_schema import validate_workspace_snapshot, WORKSPACE_SCHEMA

MAX_REQUEST_BYTES=MAX_SNAPSHOT_BYTES+64*1024
BODY_TIMEOUT_SECONDS=45
RESPONSE_TIMEOUT_SECONDS=45
PRIVATE_HEADERS={'Cache-Control':'no-store','Vary':'Authorization','X-Content-Type-Options':'nosniff'}


@dataclass(frozen=True)
class WorkspaceService:
    credentials: object
    store_factory: object
    principal_authorize: object = None


@functools.lru_cache(maxsize=1)
def service_from_env():
    # Configuration is intentionally read only at first use. Do not create any
    # path, DB or credential service by default even if the router is mounted.
    if os.getenv('ARCHITECT_WORKSPACE_SERVER_ENABLED')!='true':return None
    credentials_path=os.getenv('ARCHITECT_WORKSPACE_CREDENTIALS_FILE')
    db_path=os.getenv('ARCHITECT_WORKSPACE_DB_PATH')
    if not credentials_path or not db_path:raise WorkspaceConfigError('Configuración privada incompleta.')
    credentials=credentials_from_file(credentials_path)
    # A guessed credential must not initialize or inspect the SQLite store.
    # The first authenticated operation initializes it once under a lock.
    lock=Lock();store=None
    def open_store():
        nonlocal store
        with lock:
            if store is None:store=SnapshotStore(db_path,validate_workspace_snapshot)
            return store
    return WorkspaceService(credentials,open_store)


def _http(status,detail):return HTTPException(status,detail,headers=PRIVATE_HEADERS)

def _not_found():return _http(404,'Espacio no disponible.')


def _response(value,headers=None):
    return JSONResponse(value,headers={**PRIVATE_HEADERS,**(headers or {})})


def _https_origin(value):
    try:
        if not isinstance(value,str) or not value.isascii() or any(ord(c)<=32 or ord(c)==127 for c in value):return None
        u=urlsplit(value)
        if not re.fullmatch(r'(?:\[[0-9A-Fa-f:.]+\]|[A-Za-z0-9.-]+)(?::[0-9]{1,5})?',u.netloc):return None
        if u.scheme.lower()!='https'  or not u.hostname or u.username is not None or u.password is not None or u.path or u.query or u.fragment:return None
        port=u.port if u.port is not None else 443
        return (u.hostname.lower(),port) if 1<=port<=65535 else None
    except (ValueError,TypeError):return None


def _request_origin_allowed(request):
    # Header origin is meaningful only as a same-origin browser constraint,
    # not authentication. Nonbrowser clients may omit it and still need bearer.
    hosts=request.headers.getlist('host')
    if len(hosts)!=1 or not hosts[0] or any(c.isspace() for c in hosts[0]):return False
    authority=_https_origin('https://'+hosts[0])
    if authority is None:return False
    origins=request.headers.getlist('origin')
    return not origins or len(origins)==1 and _https_origin(origins[0])==authority


async def _authorized(request,workspace_id,provider,write=False,thread_runner=run_in_threadpool):
    # No header value is echoed or logged. Duplicate Authorization is rejected.
    # HTTPS must be established by trusted ASGI configuration; never infer it
    # from an untrusted forwarding header here.
    if request.scope.get('scheme')!='https' or not valid_id(workspace_id) or not _request_origin_allowed(request):raise _not_found()
    # Path IDs are canonical ASCII. Reject encoded aliases and query parameters
    # to avoid inconsistent proxy ACLs and accidental query-token handling.
    raw_path=request.scope.get('raw_path',b'')
    if b'%' in raw_path or b'\\' in raw_path or request.scope.get('query_string'):raise _not_found()
    authorization=request.headers.getlist('authorization')
    if len(authorization)!=1:raise _not_found()
    parts=authorization[0].split(' ')
    if len(parts)!=2 or parts[0].lower()!='bearer' or not valid_bearer(parts[1]):raise _not_found()
    try:service=await thread_runner(provider)
    except (WorkspaceConfigError,WorkspaceStorageError):raise _not_found()
    if service is None:raise _not_found()
    context=None
    if service.principal_authorize is None:
        role=authorization_role(service.credentials,workspace_id,parts[1])
    else:
        context=service.principal_authorize(workspace_id,parts[1])
        role=context.role if context is not None else None
    if role not in ('read','write'):raise _not_found()
    if write and role!='write':raise _http(403,'Credencial de solo lectura.')
    return service,context


async def _bounded_json(request,thread_runner=run_in_threadpool):
    # Auth has already succeeded. This endpoint accepts JSON only and reads
    # at most MAX_REQUEST_BYTES, including wrappers and version.
    content_types=request.headers.getlist('content-type')
    if len(content_types)!=1 or not re.fullmatch(r'application/json(?:\s*;\s*charset\s*=\s*(?:utf-8|"utf-8"))?\s*',content_types[0],re.I):
        raise _http(415,'Se requiere application/json.')
    encodings=request.headers.getlist('content-encoding')
    if encodings and (len(encodings)!=1 or encodings[0].lower()!='identity'):
        raise _http(415,'Codificación de contenido no admitida.')
    transfers=request.headers.getlist('transfer-encoding')
    if transfers and (len(transfers)!=1 or transfers[0].lower()!='chunked'):
        raise _http(400,'Transfer-Encoding no admitido.')
    values=request.headers.getlist('content-length')
    declared=None
    if values:
        if len(values)!=1 or not values[0].isascii() or not values[0].isdigit() or request.headers.getlist('transfer-encoding'):
            raise _http(400,'Content-Length inválido o ambiguo.')
        digits=values[0].lstrip('0') or '0';ceiling=str(MAX_REQUEST_BYTES)
        if len(digits)>len(ceiling) or (len(digits)==len(ceiling) and digits>ceiling):
            raise _http(413,'Instantánea de espacio demasiado extensa.')
        declared=int(digits)
    raw=bytearray()
    try:
        async with asyncio.timeout(BODY_TIMEOUT_SECONDS):
            async for chunk in request.stream():
                if len(raw)+len(chunk)>MAX_REQUEST_BYTES:raise _http(413,'Instantánea de espacio demasiado extensa.')
                raw.extend(chunk)
                if declared is not None and len(raw)>declared:raise _http(400,'Tamaño recibido no coincide con Content-Length.')
    except TimeoutError as exc:raise _http(408,'Tiempo de carga de metadatos excedido.') from exc
    except ClientDisconnect as exc:raise _http(400,'Carga de metadatos interrumpida.') from exc
    if declared is not None and len(raw)!=declared:raise _http(400,'Tamaño recibido no coincide con Content-Length.')
    try:result=await thread_runner(strict_json,raw)
    except WorkspaceInputError as exc:raise _http(400,str(exc)) from exc
    if not isinstance(result,dict) or set(result)!={'expected_version','snapshot'}:
        raise _http(422,'Se requiere expected_version e instantánea de metadatos.')
    return result


def _v1_export(snapshot):return {'schema':WORKSPACE_SCHEMA,'workspace':snapshot}


def create_router(provider=service_from_env,*,prefix='/api/v1/server-workspaces',
                  tag='optional-server-workspaces',export_body=_v1_export,slots=2,canonical_export=False,
                  hold_response=False,thread_runner=run_in_threadpool):
    # Bound authorized body reads / JSON parsing / SQLite operations even if
    # the general document middleware is not mounted with this optional router.
    gate=BoundedSemaphore(slots)
    admission_key='architect_private_workspace_admission'

    class BoundedResponseRoute(APIRoute):
        # V2 only. FastAPI wraps handler construction and send in handle().
        # Release even on client disconnect/timeout/exception, but not before
        # the body has finished transferring or a shielded thread has returned.
        async def handle(self,scope,receive,send):
            async def bounded_send(message):
                if scope.get(admission_key):
                    async with asyncio.timeout(RESPONSE_TIMEOUT_SECONDS):
                        await send(message)
                else:
                    await send(message)
            try:
                await super().handle(scope,receive,bounded_send)
            finally:
                if scope.pop(admission_key,False):gate.release()

    router=APIRouter(prefix=prefix,tags=[tag],route_class=BoundedResponseRoute if hold_response else APIRoute)

    def acquire(request):
        if not gate.acquire(blocking=False):
            raise HTTPException(429,'Almacenamiento ocupado; vuelve a intentar.',headers={**PRIVATE_HEADERS,'Retry-After':'5'})
        if hold_response:request.scope[admission_key]=True

    def release():
        if not hold_response:gate.release()

    async def get_snapshot(service,workspace_id):
        try:
            store=await thread_runner(service.store_factory)
            result=await thread_runner(store.get,workspace_id)
        except (WorkspaceConfigError,WorkspaceStorageError):raise _http(503,'Almacenamiento de espacios no disponible.')
        if result is None:raise _not_found()
        return result

    @router.get('/{workspace_id}')
    async def read(request:Request,workspace_id:str):
        service,_=await _authorized(request,workspace_id,provider,thread_runner=thread_runner)
        acquire(request)
        try:return _response(await get_snapshot(service,workspace_id))
        finally:release()

    @router.put('/{workspace_id}')
    async def write(request:Request,workspace_id:str):
        service,context=await _authorized(request,workspace_id,provider,write=True,thread_runner=thread_runner)
        acquire(request)
        try:
            value=await _bounded_json(request,thread_runner=thread_runner)
            try:
                store=await thread_runner(service.store_factory)
                args=(workspace_id,value['expected_version'],value['snapshot'])
                result=await thread_runner(store.put,*args) if context is None else await thread_runner(store.put,*args,context)
            except WorkspaceInputError as exc:raise _http(422,str(exc)) from exc
            except WorkspaceConflict as exc:raise _http(409,{'message':str(exc),'current_version':exc.current_version}) from exc
            except (WorkspaceConfigError,WorkspaceStorageError):raise _http(503,'Almacenamiento de espacios no disponible.')
            return _response(result)
        finally:release()

    @router.get('/{workspace_id}/export')
    async def export(request:Request,workspace_id:str):
        service,_=await _authorized(request,workspace_id,provider,thread_runner=thread_runner)
        acquire(request)
        try:
            result=await get_snapshot(service,workspace_id)
            # Exact portable local-workspace envelope: version is a server CAS
            # property, deliberately absent from the client importable JSON body.
            body=export_body(result['snapshot'])
            digest=hashlib.sha256(canonical_json(body)).hexdigest()
            envelope={**body,'sha256':digest}
            headers={
                'Content-Disposition':f'attachment; filename="workspace-{workspace_id}.json"',
                'X-Workspace-Version':str(result['version']),
            }
            if canonical_export:
                return Response(canonical_json(envelope),media_type='application/json; charset=utf-8',
                                headers={**PRIVATE_HEADERS,**headers})
            return _response(envelope,headers)
        finally:release()
    return router


router=create_router()


def mount_if_enabled(app):
    """Explicit process-start feature gate. No default route, no DB opened."""
    if os.getenv("ARCHITECT_WORKSPACE_SERVER_ENABLED")!="true":
        return False
    app.include_router(router)
    return True
