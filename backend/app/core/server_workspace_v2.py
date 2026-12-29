"""Private operator-controlled V2 snapshots; strictly separate from V1 storage."""
import hashlib
from pathlib import Path

from .server_workspace import (
    DDL, MAX_WORKSPACES, SnapshotStore, WorkspaceInputError, WorkspaceStorageError,
    canonical_json,
)
from .workspace_extensions_v2 import (
    MAX_V2_LOCAL_BYTES, validate_workspace_v2, assert_workspace_v2_forward_validated,
)

# Distinct both on SQLite schema version and table definition, so pointing a
# V1 service at this DB (or vice versa) cannot silently reinterpret its rows.
V2_SCHEMA_VERSION = 2
V2_DDL = DDL.replace(
    "snapshot_json BLOB NOT NULL,",
    f"snapshot_json BLOB NOT NULL CHECK(length(snapshot_json) BETWEEN 1 AND {MAX_V2_LOCAL_BYTES}),",
)
MAX_DB_BYTES = 512 * 1024 * 1024
MAX_JOURNAL_BYTES = 32 * 1024 * 1024


def validate_remote_v2(snapshot):
    # V2 portable backup includes the digest. Every accepted remote snapshot
    # must also fit the existing 4 MiB *local portable envelope* budget.
    body = canonical_json(snapshot)
    digest = hashlib.sha256(body).hexdigest()
    if not isinstance(snapshot, dict) or len(canonical_json({**snapshot, 'sha256': digest})) > MAX_V2_LOCAL_BYTES:
        raise WorkspaceInputError('Metadatos v2 exceden el límite de respaldo local.')
    validate_workspace_v2(snapshot)


class V2SnapshotStore(SnapshotStore):
    schema_version = V2_SCHEMA_VERSION
    schema_ddl = V2_DDL

    def __init__(self, path, *, read_only=False):
        super().__init__(path, validate_remote_v2, read_only=read_only)

    def _assert_storage(self):
        super()._assert_storage()
        if self.path.stat().st_size > MAX_DB_BYTES:
            raise WorkspaceStorageError('Almacenamiento v2 excede su límite.')
        journal = Path(str(self.path) + '-journal')
        try:
            if journal.stat().st_size > MAX_JOURNAL_BYTES:
                raise WorkspaceStorageError('Archivo auxiliar v2 excede su límite.')
        except FileNotFoundError:
            pass

    def _connection_policy(self, conn):
        page_size = conn.execute('PRAGMA page_size').fetchone()[0]
        if page_size not in (512, 1024, 2048, 4096, 8192, 16384, 32768, 65536):
            raise WorkspaceStorageError('Tamaño de página v2 no compatible.')
        cap = MAX_DB_BYTES // page_size
        # Audit reader must not change any SQLite setting stored in the DB.
        page_count=conn.execute('PRAGMA page_count' if self.read_only else f'PRAGMA max_page_count={cap}').fetchone()[0]
        if page_count > cap:
            raise WorkspaceStorageError('Almacenamiento v2 excede su límite.')

    def _before_write(self, conn, existing, snapshot):
        # Existing row and candidate were both replay-validated by _row and
        # _encoded; this exact prefix comparison runs *inside* BEGIN IMMEDIATE,
        # after CAS. No alternative replacement, rollback or remote deletion.
        if existing is not None:
            prior=existing['snapshot']
            assert_workspace_v2_forward_validated(prior, snapshot)
            # An already saved base cursor may not receive *new* retrospective
            # extension decisions anchored to an older cursor. Legacy inner
            # witnesses remain supported by validated replay. Client timestamps
            # are self-declared and never treated as server-authenticated time.
            cursors={(d['project']['id'],d['project']['createdAt']):len(d['history'])
                     for d in prior['workspace']['projects']}
            counts={(e['project']['id'],e['project']['createdAt']):len(e['events'])
                    for e in prior['extensions']}
            for entry in snapshot['extensions']:
                ref=(entry['project']['id'],entry['project']['createdAt'])
                if ref in cursors and any(event['dossierSeq'] < cursors[ref]
                                          for event in entry['events'][counts.get(ref,0):]):
                    raise WorkspaceInputError('Nuevas decisiones v2 no pueden retroceder el cursor remoto.')
        elif conn.execute('SELECT COUNT(*) FROM workspaces').fetchone()[0] >= MAX_WORKSPACES:
            raise WorkspaceStorageError('Capacidad de espacios v2 alcanzada; requiere revisión del operador.')
