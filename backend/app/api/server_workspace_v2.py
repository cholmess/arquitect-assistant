"""V2 private metadata snapshot routes, disabled and unmounted by default.

Separate configuration, credential boundary, SQLite schema and URL namespace.
No source uploads, auto migration, identity provisioning or deployment.
"""
import asyncio
import anyio
import functools
import os
from pathlib import Path
from threading import Lock
from starlette.concurrency import run_in_threadpool

from .server_workspace import (WorkspaceService, create_router as common_router,
                               service_from_env as v1_service_from_env)
from app.core.server_workspace import WorkspaceConfigError, credentials_from_file
from app.core.server_workspace_v2 import V2SnapshotStore
from app.core.server_workspace_v2_principal import PrincipalSnapshotStore, load_principals, principal_hashes, authorize_principal

PREFIX = '/api/v2/server-workspaces'
ENABLED = 'ARCHITECT_WORKSPACE_V2_SERVER_ENABLED'
CREDENTIALS = 'ARCHITECT_WORKSPACE_V2_CREDENTIALS_FILE'
DATABASE = 'ARCHITECT_WORKSPACE_V2_DB_PATH'
PRINCIPAL_MODE = 'ARCHITECT_WORKSPACE_V2_PRINCIPAL_MODE'
V1_ENABLED = 'ARCHITECT_WORKSPACE_SERVER_ENABLED'
V1_CREDENTIALS = 'ARCHITECT_WORKSPACE_CREDENTIALS_FILE'
V1_DATABASE = 'ARCHITECT_WORKSPACE_DB_PATH'


def _check_distinct_paths(v2_paths, v1_paths):
    # Compare resolved names and inode aliases including cross-role collision,
    # even if the V1 route is disabled but its paths remain configured.
    try:
        def same(a, b):
            if Path(a).resolve() == Path(b).resolve():
                return True
            try:
                return os.path.samefile(a, b)
            except FileNotFoundError:
                return False

        a, b = v2_paths
        if same(a, b) or any(same(v2, v1) for v2 in v2_paths for v1 in v1_paths if v1):
            raise WorkspaceConfigError('V2 requiere archivos privados separados de V1.')
    except (OSError, RuntimeError, ValueError) as exc:
        raise WorkspaceConfigError('Rutas privadas v2 no compatibles.') from exc


def _hashes(credentials):
    return {digest for record in credentials.values()
            for digest in (record.write_sha256, record.read_sha256) if digest is not None}


@functools.lru_cache(maxsize=1)
def service_from_env():
    if os.getenv(ENABLED) != 'true':
        return None
    creds_path, db_path = os.getenv(CREDENTIALS), os.getenv(DATABASE)
    if not creds_path or not db_path:
        raise WorkspaceConfigError('Configuración privada v2 incompleta.')
    v1_creds, v1_db = os.getenv(V1_CREDENTIALS), os.getenv(V1_DATABASE)
    _check_distinct_paths((creds_path, db_path), (v1_creds, v1_db))
    mode=os.getenv(PRINCIPAL_MODE,"false")
    if mode not in ("true","false"):
        raise WorkspaceConfigError("Modo de principales técnicos inválido.")
    principal_mode=mode=="true"
    credentials=credentials_from_file(creds_path,load_principals) if principal_mode else credentials_from_file(creds_path)
    # Separate files alone are insufficient if the same bearer digest is
    # provisioned across both namespaces. When V1 is enabled, fail closed
    # if its operator config is incomplete or shares any token digest.
    if os.getenv(V1_ENABLED) == 'true':
        if not v1_creds or not v1_db:
            raise WorkspaceConfigError('Configuración privada V1/V2 incompleta.')
        # Compare both current disk config and the actual cached credential
        # service that might still authorize an older token after file rotation.
        # Calling the V1 provider only reads/caches credentials; it never opens DB.
        live_v1=v1_service_from_env()
        if live_v1 is None:
            raise WorkspaceConfigError('Reinicia la configuración privada V1/V2.')
        v1_hashes=_hashes(credentials_from_file(v1_creds)) | _hashes(live_v1.credentials)
        if (principal_hashes(credentials) if principal_mode else _hashes(credentials)) & v1_hashes:
            raise WorkspaceConfigError('V1 y V2 requieren credenciales independientes.')
    lock = Lock()
    store = None

    def open_store():
        nonlocal store
        with lock:
            if store is None:
                store = PrincipalSnapshotStore(db_path) if principal_mode else V2SnapshotStore(db_path)
            return store

    return WorkspaceService(credentials, open_store,
        functools.partial(authorize_principal,credentials) if principal_mode else None)


async def _finish_thread(fn,*args):
    # Direct ASGI task cancellation must not release V2 admission while the
    # synchronous parser/SQLite thread still holds resources or can commit.
    # Cancellation is re-raised after the single task has actually finished.
    cancelled=False
    with anyio.CancelScope(shield=True):
        task=asyncio.create_task(run_in_threadpool(fn,*args))
        while not task.done():
            try:await asyncio.shield(task)
            except asyncio.CancelledError:cancelled=True
            except Exception:break
    if cancelled:
        try:task.result()
        except (Exception,asyncio.CancelledError):pass
        raise asyncio.CancelledError
    return task.result()


def create_router(provider=service_from_env):
    # Admission one authorized V2 request per process; no waiting queue.
    # The underlying SQLite transaction still enforces true cross-process CAS.
    return common_router(provider, prefix=PREFIX, tag='optional-server-workspaces-v2',
                         export_body=lambda snapshot: snapshot, slots=1, canonical_export=True,
                         hold_response=True,thread_runner=_finish_thread)


router = create_router()


def mount_if_enabled(app):
    if os.getenv(ENABLED) != 'true':
        return False
    app.include_router(router)
    return True
