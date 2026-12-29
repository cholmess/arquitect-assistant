"""Optional technical token-principal V2 mode, not human identity or SSO.

Separate private DB format. Audit records attribute successful CAS writes to
operator-configured token labels, not to self-declared dossier actors. No
bearer/digest, snapshot content, or human review claims enter the audit table.
"""
from dataclasses import dataclass
from types import MappingProxyType
from datetime import datetime
import hashlib
import hmac
import re

from .server_workspace import (
    MAX_CONFIG_BYTES, MAX_WORKSPACES, HASH, MAX_VERSION, WorkspaceConfigError,
    WorkspaceStorageError, WorkspaceInputError, canonical_json, strict_json,
    valid_id, valid_bearer,
)
from .server_workspace_v2 import V2SnapshotStore, V2_DDL

MAX_PRINCIPALS = 100
MAX_GRANTS = 1000
MAX_AUDIT_PER_WORKSPACE = 2000
MAX_AUDIT_EVENTS = 20000
PRINCIPAL_SCHEMA_VERSION = 3
AUDIT_SCHEMA = "workspace-token-principal-audit/v1"
AUDIT_DDL = """CREATE TABLE audit_events (
    workspace_id TEXT NOT NULL CHECK(length(workspace_id) BETWEEN 1 AND 64),
    version INTEGER NOT NULL CHECK(version BETWEEN 1 AND 9007199254740991),
    prior_version INTEGER NOT NULL CHECK(prior_version >= 0),
    prior_snapshot_sha256 TEXT CHECK(prior_snapshot_sha256 IS NULL OR length(prior_snapshot_sha256)=64),
    snapshot_sha256 TEXT NOT NULL CHECK(length(snapshot_sha256)=64),
    principal_id TEXT NOT NULL CHECK(length(principal_id) BETWEEN 1 AND 64),
    credential_id TEXT NOT NULL CHECK(length(credential_id) BETWEEN 1 AND 64),
    recorded_at TEXT NOT NULL CHECK(length(recorded_at)=24),
    prior_event_sha256 TEXT CHECK(prior_event_sha256 IS NULL OR length(prior_event_sha256)=64),
    event_sha256 TEXT NOT NULL CHECK(length(event_sha256)=64),
    PRIMARY KEY(workspace_id,version)
)"""
_DUMMY = hashlib.sha256(b'workspace-principal-invalid-credential').hexdigest()
_TIME = re.compile(r'\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{3}Z')


@dataclass(frozen=True, repr=False)
class PrincipalCredential:
    principal_id: str
    credential_id: str
    token_sha256: str
    workspaces: object


@dataclass(frozen=True)
class PrincipalGrant:
    principal_id: str
    credential_id: str
    workspace_id: str
    role: str


def load_principals(raw):
    """Operator-only config, one random digest per technical principal."""
    try:
        if not isinstance(raw, bytes) or not 0 < len(raw) <= MAX_CONFIG_BYTES:
            raise ValueError
        value = strict_json(raw)
        if (not isinstance(value, dict) or set(value) != {'version','principals'}
                or type(value['version']) is not int or value['version'] != 2):
            raise ValueError
        records = value['principals']
        if not isinstance(records, dict) or not 1 <= len(records) <= MAX_PRINCIPALS:
            raise ValueError
        out = {}; digests = set(); credential_ids = set(); workspaces = set(); grants = 0
        for principal, entry in records.items():
            if not valid_id(principal) or not isinstance(entry, dict) or set(entry) != {'credential_id','token_sha256','workspaces'}:
                raise ValueError
            credential_id, digest, scopes = entry['credential_id'], entry['token_sha256'], entry['workspaces']
            if (not valid_id(credential_id) or credential_id in credential_ids or not isinstance(digest,str)
                    or not HASH.fullmatch(digest) or digest in digests or not isinstance(scopes,dict)
                    or not 1 <= len(scopes) <= MAX_WORKSPACES):
                raise ValueError
            for workspace, role in scopes.items():
                if not valid_id(workspace) or role not in ('read','write'):
                    raise ValueError
                workspaces.add(workspace)
                grants += 1
            credential_ids.add(credential_id); digests.add(digest)
            if len(workspaces) > MAX_WORKSPACES or grants > MAX_GRANTS:
                raise ValueError
            out[principal] = PrincipalCredential(principal,credential_id,digest,MappingProxyType(dict(scopes)))
        return MappingProxyType(out)
    except (ValueError, TypeError, KeyError) as exc:
        raise WorkspaceConfigError('Configuración de principales técnicos inválida.') from exc


def principal_hashes(credentials):
    return {record.token_sha256 for record in credentials.values()}


def authorize_principal(credentials, workspace_id, token):
    """All provisioned digests compared, never early-exit on a match."""
    valid = valid_bearer(token)
    supplied = hashlib.sha256(token.encode('ascii')).hexdigest() if valid else _DUMMY
    matched = None
    for credential in credentials.values():
        if hmac.compare_digest(supplied, credential.token_sha256):
            matched = credential
    if not valid or matched is None or not valid_id(workspace_id):
        return None
    role = matched.workspaces.get(workspace_id)
    if role is None:
        return None
    return PrincipalGrant(matched.principal_id, matched.credential_id, workspace_id, role)


def _digest(event):
    return hashlib.sha256(canonical_json(event)).hexdigest()


def _valid_hash(value):
    return isinstance(value,str) and HASH.fullmatch(value) is not None


def _audit_error():
    return WorkspaceStorageError('Integridad de auditoría de principales no verificable.')


class PrincipalSnapshotStore(V2SnapshotStore):
    """Only for explicit V2 principal mode; never a shared V2 DB."""
    schema_version = PRINCIPAL_SCHEMA_VERSION

    def _schema_statements(self):
        return (V2_DDL,AUDIT_DDL)

    def _expected_schema_objects(self):
        return [('table','audit_events',AUDIT_DDL),('table','workspaces',V2_DDL)]

    @staticmethod
    def _audit_capacity(conn):
        n = conn.execute('SELECT COUNT(*) FROM (SELECT 1 FROM audit_events LIMIT ?)',(MAX_AUDIT_EVENTS+1,)).fetchone()[0]
        if n > MAX_AUDIT_EVENTS:
            raise _audit_error()
        if conn.execute('SELECT 1 FROM audit_events a LEFT JOIN workspaces w ON a.workspace_id=w.workspace_id WHERE w.workspace_id IS NULL LIMIT 1').fetchone():
            raise _audit_error()
        return n

    def _audit_chain(self,conn,workspace_id,snapshot):
        # Limit projected fields before materializing a corrupt oversized row.
        rows = conn.execute("""SELECT version,prior_version,
            CASE WHEN length(prior_snapshot_sha256)=64 THEN prior_snapshot_sha256 END,
            CASE WHEN length(snapshot_sha256)=64 THEN snapshot_sha256 END,
            CASE WHEN length(principal_id)<=64 THEN principal_id END,
            CASE WHEN length(credential_id)<=64 THEN credential_id END,
            CASE WHEN length(recorded_at)=24 THEN recorded_at END,
            CASE WHEN length(prior_event_sha256)=64 THEN prior_event_sha256 END,
            CASE WHEN length(event_sha256)=64 THEN event_sha256 END,
            prior_snapshot_sha256 IS NULL, prior_event_sha256 IS NULL
            FROM audit_events WHERE workspace_id=? ORDER BY version LIMIT ?""",
            (workspace_id,MAX_AUDIT_PER_WORKSPACE+1)).fetchall()
        expected_version = snapshot['version'] if snapshot else 0
        if len(rows) != expected_version or len(rows)>MAX_AUDIT_PER_WORKSPACE:
            raise _audit_error()
        out=[]; previous_sha=None; previous_event=None
        try:
            for i,row in enumerate(rows,1):
                v,prior,old,new,principal,credential,at,prior_event,digest,old_null,event_null = row
                if (type(v) is not int or v!=i or type(prior) is not int or prior!=i-1
                        or not valid_id(principal) or not valid_id(credential) or not _valid_hash(new)
                        or not _valid_hash(digest) or not isinstance(at,str) or not _TIME.fullmatch(at)
                        or old!=previous_sha or prior_event!=previous_event
                        or (i==1 and (not old_null or not event_null))):
                    raise ValueError
                datetime.fromisoformat(at.replace('Z','+00:00'))
                event={'schema':AUDIT_SCHEMA,'workspace_id':workspace_id,'version':v,'prior_version':prior,
                       'prior_snapshot_sha256':old,'snapshot_sha256':new,'principal_id':principal,
                       'credential_id':credential,'recorded_at':at,'prior_event_sha256':prior_event}
                if not hmac.compare_digest(_digest(event),digest):
                    raise ValueError
                out.append({**event,'event_sha256':digest});previous_sha=new;previous_event=digest
            if snapshot and (previous_sha!=snapshot['snapshot_sha256'] or out[-1]['recorded_at']!=snapshot['updated_at']):
                raise ValueError
        except (TypeError,ValueError,IndexError) as exc:
            raise _audit_error() from exc
        return out

    def _read_principal(self,workspace_id,want_audit=False):
        if not valid_id(workspace_id):
            raise WorkspaceInputError('Identificador de espacio inválido.')
        with self._connection() as conn:
            # Snapshot and audit head must be from the same SQLite read view.
            conn.execute('BEGIN')
            snapshot=self._row(workspace_id,self._select(conn,workspace_id))
            self._audit_capacity(conn)
            chain=self._audit_chain(conn,workspace_id,snapshot)
            conn.commit()
            return chain if want_audit else snapshot

    def get(self,workspace_id):
        return self._read_principal(workspace_id)

    def audit_events(self,workspace_id):
        """Local operator only, no HTTP audit endpoint."""
        return self._read_principal(workspace_id,True)

    def put(self,workspace_id,expected_version,snapshot,context=None):
        if (not isinstance(context,PrincipalGrant) or context.workspace_id!=workspace_id or context.role!='write'
                or not valid_id(context.principal_id) or not valid_id(context.credential_id)):
            raise WorkspaceStorageError('Escritura de principal técnico no autorizada.')
        return self._put(workspace_id,expected_version,snapshot,context)

    def _before_commit(self,conn,existing,stored,context):
        total=self._audit_capacity(conn)
        prior=self._audit_chain(conn,stored['workspace_id'],existing)
        if total>=MAX_AUDIT_EVENTS or len(prior)>=MAX_AUDIT_PER_WORKSPACE:
            raise WorkspaceStorageError('Capacidad de auditoría alcanzada; revisión del operador requerida.')
        event={'schema':AUDIT_SCHEMA,'workspace_id':stored['workspace_id'],'version':stored['version'],
               'prior_version':existing['version'] if existing else 0,
               'prior_snapshot_sha256':existing['snapshot_sha256'] if existing else None,
               'snapshot_sha256':stored['snapshot_sha256'],'principal_id':context.principal_id,
               'credential_id':context.credential_id,'recorded_at':stored['updated_at'],
               'prior_event_sha256':prior[-1]['event_sha256'] if prior else None}
        digest=_digest(event)
        conn.execute("INSERT INTO audit_events VALUES (?,?,?,?,?,?,?,?,?,?)",
                     tuple(event[k] for k in ('workspace_id','version','prior_version','prior_snapshot_sha256','snapshot_sha256',
                                             'principal_id','credential_id','recorded_at','prior_event_sha256'))+(digest,))
        chain=self._audit_chain(conn,stored['workspace_id'],stored)
        if chain[-1]!={**event,'event_sha256':digest}:
            raise _audit_error()
