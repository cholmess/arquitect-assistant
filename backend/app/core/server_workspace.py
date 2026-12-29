"""Opt-in private workspace metadata storage; no authentication or API by default.

A workspace is a configured authorization boundary, not an authenticated person.
The caller must provide current metadata and an exact compare-and-swap version.
This module deliberately provides no uploaded-document or binary storage.
"""
import base64
import hashlib
import hmac
import json
import math
import os
import re
import sqlite3
import stat
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from contextlib import contextmanager
from types import MappingProxyType

WORKSPACE_ID = re.compile(r'[a-z0-9][a-z0-9_-]{0,63}\Z')
TOKEN = re.compile(r'[A-Za-z0-9_-]{43}\Z')
HASH = re.compile(r'[0-9a-f]{64}\Z')
MAX_CONFIG_BYTES = 64 * 1024
MAX_WORKSPACES = 100
MAX_SNAPSHOT_BYTES = 4 * 1024 * 1024
MAX_VERSION = 2**53 - 1  # JavaScript integer exactness.
SCHEMA_VERSION = 1
DDL = """CREATE TABLE workspaces (
    workspace_id TEXT PRIMARY KEY NOT NULL,
    version INTEGER NOT NULL CHECK(version >= 1),
    snapshot_json BLOB NOT NULL,
    snapshot_sha256 TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    record_sha256 TEXT NOT NULL
)"""
_DUMMY_READ = hashlib.sha256(b'workspace-invalid-read').hexdigest()
_DUMMY_WRITE = hashlib.sha256(b'workspace-invalid-write').hexdigest()


class WorkspaceConfigError(Exception):
    """Invalid server-only configuration; never embeds its contents."""


class WorkspaceStorageError(Exception):
    """Storage unavailable or failed integrity checks (no filesystem detail)."""


class WorkspaceInputError(ValueError):
    """Invalid metadata or expected version."""


class WorkspaceConflict(Exception):
    def __init__(self,current_version):
        self.current_version=current_version
        super().__init__('La versión del espacio cambió; vuelve a cargar antes de guardar.')


def valid_id(value):
    return isinstance(value,str) and WORKSPACE_ID.fullmatch(value) is not None and value not in {'constructor','prototype','__proto__'}


def _unique(pairs):
    result={}
    for key,value in pairs:
        if key in result:raise ValueError('Clave JSON duplicada.')
        result[key]=value
    return result


def _no_nonfinite(_):
    raise ValueError('Número JSON no finito.')


def _finite_float(raw):
    value=float(raw)
    if not math.isfinite(value):raise ValueError('Número JSON no finito.')
    return value


def _bounded_depth(text):
    depth=0;quoted=False;escaped=False
    for c in text:
        if quoted:
            if escaped:escaped=False
            elif c=='\\':escaped=True
            elif c=='"':quoted=False
        elif c=='"':quoted=True
        elif c in '{[':
            depth+=1
            if depth>32:raise ValueError('JSON de espacio demasiado profundo.')
        elif c in '}]':
            depth-=1
            if depth<0:raise ValueError('JSON de espacio inválido.')
    if quoted or depth:raise ValueError('JSON de espacio inválido.')


def strict_json(raw):
    try:
        if not isinstance(raw,(bytes,bytearray)):raise ValueError
        text=raw.decode('utf-8')
        _bounded_depth(text)
        return json.loads(text,object_pairs_hook=_unique,parse_constant=_no_nonfinite,parse_float=_finite_float)
    except (UnicodeError,ValueError,RecursionError) as exc:
        raise WorkspaceInputError('JSON de espacio inválido.') from exc


def canonical_json(value):
    try:
        return json.dumps(value,ensure_ascii=False,allow_nan=False,sort_keys=True,separators=(',',':')).encode('utf-8')
    except (TypeError,ValueError,UnicodeError,RecursionError) as exc:
        raise WorkspaceInputError('Metadatos de espacio inválidos.') from exc


def _record_hash(workspace_id,version,snapshot_sha256,updated_at):
    return hashlib.sha256(canonical_json({'workspace_id':workspace_id,'version':version,'snapshot_sha256':snapshot_sha256,'updated_at':updated_at})).hexdigest()


def valid_bearer(token):
    if not isinstance(token,str) or not TOKEN.fullmatch(token):return False
    try:
        raw=base64.urlsafe_b64decode(token+'=')
        return len(raw)==32 and base64.urlsafe_b64encode(raw).decode().rstrip('=')==token
    except (ValueError,UnicodeError):return False


def bearer_sha256(token):
    """Credential provisioning helper. Raw tokens must never enter server config."""
    if not valid_bearer(token):raise WorkspaceConfigError('Formato de credencial no compatible.')
    return hashlib.sha256(token.encode('ascii')).hexdigest()


@dataclass(frozen=True)
class Credential:
    write_sha256: str
    read_sha256: str|None = None


def load_credentials(raw):
    """Strict server config: {"version":1,"workspaces":{"office-a":{...}}}."""
    try:
        if not isinstance(raw,bytes) or not 0<len(raw)<=MAX_CONFIG_BYTES:raise ValueError
        value=strict_json(raw)
        if not isinstance(value,dict) or set(value)!={'version','workspaces'} or type(value['version']) is not int or value['version']!=1:raise ValueError
        records=value['workspaces']
        if not isinstance(records,dict) or not 1<=len(records)<=MAX_WORKSPACES:raise ValueError
        result={};seen=set()
        for name,entry in records.items():
            if not valid_id(name) or not isinstance(entry,dict) or set(entry) not in ({'write_sha256'},{'write_sha256','read_sha256'}):raise ValueError
            for digest in entry.values():
                if not isinstance(digest,str) or not HASH.fullmatch(digest) or digest in seen:raise ValueError
                seen.add(digest)
            result[name]=Credential(entry['write_sha256'],entry.get('read_sha256'))
        return MappingProxyType(result)
    except (ValueError,TypeError,KeyError) as exc:
        raise WorkspaceConfigError('Configuración de credenciales inválida.') from exc


def authorization_role(credentials,workspace_id,token):
    """Read/write permission is bound to one configured workspace; compare both."""
    valid=valid_bearer(token)
    supplied=hashlib.sha256(token.encode('ascii')).hexdigest() if valid else _DUMMY_WRITE
    record=credentials.get(workspace_id) if valid_id(workspace_id) else None
    write=hmac.compare_digest(supplied,record.write_sha256 if record else _DUMMY_WRITE)
    read=hmac.compare_digest(supplied,record.read_sha256 if record and record.read_sha256 else _DUMMY_READ)
    if not valid or record is None:return None
    if write:return 'write'
    if read and record.read_sha256:return 'read'
    return None


def _private_path(path,*,directory=False):
    path=Path(path)
    if not path.is_absolute() or '..' in path.parts or os.name!='posix':raise WorkspaceConfigError('Ruta privada explícita y sistema POSIX requeridos.')
    try:
        info=path.lstat()
        if (directory and not stat.S_ISDIR(info.st_mode)) or (not directory and not stat.S_ISREG(info.st_mode)):
            raise WorkspaceConfigError('Ruta privada no compatible.')
        if info.st_uid!=os.getuid() or stat.S_IMODE(info.st_mode)&0o077 or (not directory and info.st_nlink!=1):
            raise WorkspaceConfigError('Ruta privada requiere propietario del servicio y permisos restrictivos.')
    except OSError as exc:
        raise WorkspaceConfigError('Ruta privada no disponible.') from exc
    return path


def _private_parent(path):
    """Do not trust a private leaf under a symlink or attacker-writable ancestor."""
    path=Path(path)
    if not path.is_absolute() or '..' in path.parts or os.name!='posix':raise WorkspaceConfigError('Ruta privada explícita requerida.')
    try:
        for ancestor in reversed(path.parents):
            info=ancestor.lstat()
            if not stat.S_ISDIR(info.st_mode) or info.st_uid not in (0,os.getuid()):
                raise WorkspaceConfigError('Antepasado de ruta privada no confiable.')
            # /tmp-style root/service-owned sticky directories are safe from
            # arbitrary other users renaming our owned child. Nonsticky
            # writable ancestors can swap even a 0700 private descendant.
            if stat.S_IMODE(info.st_mode)&0o022 and not info.st_mode&stat.S_ISVTX:
                raise WorkspaceConfigError('Antepasado de ruta privada escribible.')
        _private_path(path.parent,directory=True)
    except OSError as exc:
        raise WorkspaceConfigError('Ruta privada no disponible.') from exc


def _sidecars(path):
    # SQLite may recover a valid private rollback journal after a crash. It
    # must never follow a preexisting journal symlink or accept WAL sidecars
    # when this storage boundary promises DELETE journal mode.
    for suffix in ('-journal','-wal','-shm'):
        candidate=Path(str(path)+suffix)
        try:info=candidate.lstat()
        except FileNotFoundError:continue
        if (suffix!='-journal' or not stat.S_ISREG(info.st_mode) or info.st_uid!=os.getuid()
                or stat.S_IMODE(info.st_mode)&0o077 or info.st_nlink!=1):
            raise WorkspaceStorageError('Archivo auxiliar de almacenamiento no compatible.')


def credentials_from_file(path, loader=load_credentials):
    path=_private_path(path)
    _private_parent(path)
    try:
        # Do not follow a symlink swapped into the configured path.
        fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW)
        with os.fdopen(fd,'rb') as stream:
            info=os.fstat(stream.fileno())
            if not stat.S_ISREG(info.st_mode) or info.st_uid!=os.getuid() or stat.S_IMODE(info.st_mode)&0o077 or info.st_nlink!=1:
                raise WorkspaceConfigError('Archivo de credenciales no privado.')
            return loader(stream.read(MAX_CONFIG_BYTES+1))
    except OSError as exc:
        raise WorkspaceConfigError('Archivo de credenciales no disponible.') from exc


class SnapshotStore:
    """Transactionally stores the latest private JSON snapshot for one workspace."""
    schema_version=SCHEMA_VERSION
    schema_ddl=DDL

    def __init__(self,path,validator,*,read_only=False):
        self.path=Path(path)
        if type(read_only) is not bool:raise WorkspaceConfigError('Modo de almacenamiento inválido.')
        self.read_only=read_only
        self.validator=validator
        self._ready=False
        if not self.path.is_absolute():raise WorkspaceConfigError('Ruta de base de datos explícita requerida.')
        _private_parent(self.path)
        try:
            # Restrictive file creation, no accidental overwrite or symlink follow.
            if not self.read_only:
                try:
                    fd=os.open(self.path,os.O_CREAT|os.O_EXCL|os.O_WRONLY|os.O_NOFOLLOW,0o600)
                    os.close(fd)
                except FileExistsError:pass
            _private_path(self.path)
            identity=self.path.lstat()
            self._identity=(identity.st_dev,identity.st_ino)
            if self.read_only:
                # Existing-only inspection. Exact schema is checked by the
                # normal connection guard before any read, never initialized.
                self._ready=True
                with self._connection() as conn:
                    conn.execute('BEGIN')
                    if conn.execute('PRAGMA quick_check(1)').fetchone()!=('ok',):
                        raise WorkspaceStorageError('Integridad del almacenamiento no verificable.')
                    conn.commit()
            else:
                self._initialize()
                self._ready=True
        except OSError as exc:
            raise WorkspaceStorageError('Almacenamiento de espacios no disponible.') from exc

    def _assert_storage(self):
        _private_parent(self.path)
        _private_path(self.path)
        info=self.path.lstat()
        if (info.st_dev,info.st_ino)!=self._identity:
            raise WorkspaceStorageError('El archivo de almacenamiento cambió; reinicio/revisión requerida.')
        _sidecars(self.path)

    @contextmanager
    def _connection(self):
        conn=None
        try:
            self._assert_storage()
            # Neither rw nor ro creates a disappeared DB. Explicit audit
            # readers use SQLite read-only mode (including no hot-journal recovery).
            mode='ro' if self.read_only else 'rw'
            conn=sqlite3.connect(self.path.as_uri()+'?mode='+mode,uri=True,timeout=2.0,isolation_level=None)
            self._assert_storage()
            conn.execute('PRAGMA trusted_schema=OFF')
            conn.execute('PRAGMA busy_timeout=2000')
            if conn.execute('PRAGMA journal_mode').fetchone()!=('delete',):
                raise WorkspaceStorageError('Modo de almacenamiento no compatible.')
            if self.read_only:conn.execute('PRAGMA query_only=ON')
            else:conn.execute('PRAGMA synchronous=FULL')
            if self._ready:
                version=conn.execute('PRAGMA user_version').fetchone()[0]
                objects=self._schema_objects(conn)
                if version!=self.schema_version or objects!=self._expected_schema_objects():
                    raise WorkspaceStorageError('Esquema de almacenamiento no compatible.')
            self._connection_policy(conn)
            yield conn
        except (sqlite3.Error,WorkspaceConfigError,OSError) as exc:
            raise WorkspaceStorageError('Almacenamiento de espacios no disponible o inválido.') from exc
        finally:
            if conn is not None:
                try:conn.close()  # Uncommitted transactions roll back on failure.
                except sqlite3.Error as exc:raise WorkspaceStorageError('Almacenamiento de espacios no disponible.') from exc

    def _schema_statements(self):
        return (self.schema_ddl,)

    def _expected_schema_objects(self):
        return [('table','workspaces',self.schema_ddl)]

    @staticmethod
    def _schema_objects(conn):
        return conn.execute("SELECT type,name,sql FROM sqlite_master WHERE name NOT LIKE 'sqlite_%' ORDER BY type,name").fetchall()

    def _initialize(self):
        with self._connection() as conn:
            conn.execute('BEGIN IMMEDIATE')
            version=conn.execute('PRAGMA user_version').fetchone()[0]
            objects=self._schema_objects(conn)
            if version==0 and not objects:
                for statement in self._schema_statements():conn.execute(statement)
                conn.execute(f'PRAGMA user_version={self.schema_version}')
            elif version!=self.schema_version or objects!=self._expected_schema_objects():
                raise WorkspaceStorageError('Esquema de almacenamiento no compatible.')
            if conn.execute('PRAGMA quick_check(1)').fetchone()!=('ok',):
                raise WorkspaceStorageError('Integridad del almacenamiento no verificable.')
            conn.commit()

    def _connection_policy(self,conn):
        pass

    def _before_write(self,conn,existing,snapshot):
        pass

    def _encoded(self,snapshot):
        self.validator(snapshot)
        raw=canonical_json(snapshot)
        if len(raw)>MAX_SNAPSHOT_BYTES:raise WorkspaceInputError('Metadatos de espacio demasiado extensos.')
        return raw,hashlib.sha256(raw).hexdigest()

    def _row(self,workspace_id,row):
        if row is None:return None
        try:
            version,raw,stored_hash,updated_at,record_hash=row
            if (type(version) is not int or not 1<=version<=MAX_VERSION or not isinstance(raw,bytes)
                or not 0<len(raw)<=MAX_SNAPSHOT_BYTES or not isinstance(stored_hash,str) or not HASH.fullmatch(stored_hash)
                or not isinstance(updated_at,str) or not re.fullmatch(r'\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{3}Z',updated_at)
                or not isinstance(record_hash,str) or not HASH.fullmatch(record_hash)):raise ValueError
            datetime.fromisoformat(updated_at.replace('Z','+00:00'))
            if not hmac.compare_digest(_record_hash(workspace_id,version,stored_hash,updated_at),record_hash):raise ValueError
            if not hmac.compare_digest(hashlib.sha256(raw).hexdigest(),stored_hash):raise ValueError
            snapshot=strict_json(raw)
            self.validator(snapshot)
            if canonical_json(snapshot)!=raw:raise ValueError
            return {'workspace_id':workspace_id,'version':version,'snapshot_sha256':stored_hash,'updated_at':updated_at,'snapshot':snapshot}
        except (ValueError,TypeError,RecursionError) as exc:
            raise WorkspaceStorageError('Integridad de instantánea no verificable.') from exc

    @staticmethod
    def _select(conn,workspace_id):
        # Avoid materializing an unexpectedly enormous/corrupt BLOB in the web
        # process. A null projected blob still fails `_row` integrity checks.
        return conn.execute('''SELECT version,CASE WHEN length(snapshot_json)<=? THEN snapshot_json END,
                                CASE WHEN length(snapshot_sha256)=64 THEN snapshot_sha256 END,
                                CASE WHEN length(updated_at)<=40 THEN updated_at END,
                                CASE WHEN length(record_sha256)=64 THEN record_sha256 END FROM workspaces WHERE workspace_id=?''',
                            (MAX_SNAPSHOT_BYTES,workspace_id)).fetchone()

    def get(self,workspace_id):
        if not valid_id(workspace_id):raise WorkspaceInputError('Identificador de espacio inválido.')
        with self._connection() as conn:return self._row(workspace_id,self._select(conn,workspace_id))

    def put(self,workspace_id,expected_version,snapshot):
        return self._put(workspace_id,expected_version,snapshot)

    def _before_commit(self,conn,existing,stored,context):
        if context is not None:raise WorkspaceStorageError('Contexto de escritura no compatible.')

    def _put(self,workspace_id,expected_version,snapshot,context=None):
        if self.read_only:raise WorkspaceStorageError('Almacenamiento de solo lectura.')
        if not valid_id(workspace_id) or type(expected_version) is not int or not 0<=expected_version<MAX_VERSION:
            raise WorkspaceInputError('Identificador o versión de espacio inválidos.')
        raw,digest=self._encoded(snapshot)
        with self._connection() as conn:
            conn.execute('BEGIN IMMEDIATE')
            existing=self._row(workspace_id,self._select(conn,workspace_id))
            current=existing['version'] if existing else 0
            if current!=expected_version:raise WorkspaceConflict(current)
            self._before_write(conn,existing,snapshot)
            version=current+1
            updated=datetime.now(timezone.utc).isoformat(timespec='milliseconds').replace('+00:00','Z')
            record_hash=_record_hash(workspace_id,version,digest,updated)
            if current:
                result=conn.execute('''UPDATE workspaces SET version=?,snapshot_json=?,snapshot_sha256=?,updated_at=?,record_sha256=?
                                       WHERE workspace_id=? AND version=?''',(version,raw,digest,updated,record_hash,workspace_id,current))
                if result.rowcount!=1:raise WorkspaceStorageError('No se pudo verificar escritura atómica.')
            else:
                conn.execute('INSERT INTO workspaces VALUES (?,?,?,?,?,?)',(workspace_id,version,raw,digest,updated,record_hash))
            stored=self._row(workspace_id,self._select(conn,workspace_id))
            if stored is None or stored['version']!=version or stored['snapshot_sha256']!=digest or stored['updated_at']!=updated:
                raise WorkspaceStorageError('No se pudo verificar escritura atómica.')
            self._before_commit(conn,existing,stored,context)
            conn.commit()
            return stored
