# Optional private workspace snapshots (prototype, OFF by default)

This increment is an optional storage boundary for the local-first `project-workspace/v1` metadata model. It does **not** change the default local browser workflow, mount a router in `main.py`, create a database on import, upload or store source drawings/files, establish identity for a reviewer, or implement enterprise authentication/SSO. Review before mounting. It is not a production deployment or a permission to expose customer metadata to the Internet.

## Explicit administrator opt-in

Only when a reviewed deployment is deliberately configured:

1. Provision a **dedicated private directory** owned by the service account, mode `0700`, on a local filesystem appropriate for SQLite locking and durable fsync. No shared network filesystem, world/group-accessible data directory, hardlinked file or symlink anywhere in the storage path. Ancestors must be trusted root/service-owned directories, not writable by other users (owned sticky temporary directories excepted). Credential file and DB are regular files owned by the service account, accessible only to it (credential file mode `0600`; DB created `0600`). File-system permissions do not encrypt data or defend against an administrator/service-account compromise. Protect/segment the service and backups separately.
2. For each allowed workspace generate independent cryptographically random **32-byte** credentials, canonical unpadded base64url (43 characters), with `secrets.token_urlsafe(32)`. Deliver the writer credential privately to the approved operator and optionally a distinct reader credential to a read-only operator. Do not put plaintext tokens into a repository, configuration file, shell history, URL query, access log or browser localStorage. The server config contains only `sha256(token.encode('ascii')).hexdigest()` (64 lower-case hex). A high-entropy token is mandatory; format validation alone cannot prove randomness, so the operator must use a CSPRNG. This is a limited shared bearer capability, **not an individual user identity**. Anyone with that credential has its rights until revoked.
3. In that private directory create a credential config file with this exact schema (replace placeholders with actual distinct hashes; never raw tokens):

```json
{
  "version": 1,
  "workspaces": {
    "office-a": {
      "write_sha256": "<64 lowercase hexadecimal characters>",
      "read_sha256": "<optional distinct 64-character hash>"
    },
    "office-b": {
      "write_sha256": "<another independent 64-character hash>"
    }
  }
}
```

Workspace identifiers are lowercase ASCII alphanumeric, `_` and `-` (1–64 chars, first char alphanumeric); credential hashes cannot be reused across workspaces or roles. At most 100 configured workspaces. Writer can read/write; optional reader can read/export only. Provision outside the API; there is no credential management endpoint or workspace listing. Change hashes and restart the service to rotate/revoke; config is cached per process and no runtime auto-reload is implied. Removing a config entry blocks API access but does not delete previously stored data.

4. Set explicit server-only environment values, for example:

```
ARCHITECT_WORKSPACE_SERVER_ENABLED=true
ARCHITECT_WORKSPACE_CREDENTIALS_FILE=/private/arquitect/credentials.json
ARCHITECT_WORKSPACE_DB_PATH=/private/arquitect/workspaces.sqlite
```

The exact `true` opt-in is required. No implicit database or credential defaults. Service initializes the DB only after successful bearer authorization; a guessed credential does not read or create the DB. Invalid config/storage fails closed; plain HTTP is rejected by the router. **HTTPS is mandatory**, with a correctly configured trusted TLS terminator / ASGI scheme and forwarded-header trust restricted to known proxies. Restrict proxy/host/CORS origins; never inherit the legacy permissive CORS policy into a public workspace deployment without review. The endpoint rejects foreign or malformed browser Origin headers, noncanonical encoded paths and query parameters; nonbrowser clients may omit Origin but still require bearer authorization. This is not a replacement for correctly configured trusted proxy/host allowlists. No ambient cookie authentication. Explicitly redact Authorization headers from proxy/APM/error/request logs and keep bearer credentials out of URL paths/query strings. The router never echoes or logs the credential. Credentials are compared using `hmac.compare_digest` on their SHA-256 hashes.

5. Only after review mount `app.api.server_workspace.router` (it already has `/api/v1/server-workspaces` prefix). Do not automatically mount in a demo/public server. No UI changes in this increment. A future UI must make remote storage a separate explicit choice, authenticate over TLS, keep tokens in memory only, show currently selected remote workspace, and surface 409 conflicts without discarding local edits. No background upload/sync of unrelated projects or files. Local-only workflow remains fully usable without these routes.

## API and concurrency

Use `Authorization: Bearer <token>` on every operation. Responses disable caching and vary by Authorization. Unknown/unconfigured workspaces, bad credentials, absent snapshot and disabled feature all produce generic 404. Valid read-only token attempting a write gets 403. No cross-workspace list or access through another workspace's credential. The target workspace is the configured path ID; no ID in the JSON can override this authorization boundary. A single workspace can hold multiple local projects; IDs inside the metadata snapshot are not independent authorization identities.

| Method/path | Behavior |
|---|---|
| `GET /api/v1/server-workspaces/{id}` | Latest `{workspace_id, version, snapshot_sha256, updated_at, snapshot}` or 404. |
| `PUT /api/v1/server-workspaces/{id}` | JSON body exactly `{expected_version, snapshot}`. Expected version `0` creates only if absent; existing snapshot requires its exact positive version. Returns next committed version and snapshot. Concurrent stale updates return HTTP 409 with current version; client must explicitly reload/reconcile, never blindly overwrite. |
| `GET /api/v1/server-workspaces/{id}/export` | Portable local `project-workspace/v1` JSON envelope `{schema, workspace, sha256}` downloadable as an attachment; `X-Workspace-Version` conveys the committed server version separately. Local importer does not need a new schema. |

Two authorized requests at a time per router instance (no queue; 429 with Retry-After 5 on saturation). Authenticate before reading the body; only JSON allowed for PUT. Content-Length and streaming aggregate size are capped (4 MiB canonical snapshot, 4 MiB + 64 KiB request wrapper), and authorized body streaming times out after 45 seconds; only UTF-8 JSON and identity content encoding are admitted; duplicate/malformed length, duplicate JSON keys, non-finite JSON, bad schema and unknown fields fail closed. Individual project/evidence/event counts align with the reviewed `dossierModel.js` model (30 projects, 200 items/project, 20 evidence records/item, 5,000 history records/project); server validates the current applicabilityDecision and history payload shapes. Each evidence record contains only name, size, MIME, revision, time and source SHA; no upload slots, Base64 file/body field, source fetch, file path access or generic arbitrary metadata blob. Free-text notes are bounded and controls, data URIs and long opaque encoded strings are rejected. As with any text metadata store, this cannot mathematically prove that a user has not pasted sensitive source text into a short note; don't do so. The server validates metadata shape, current bound decision fields and deterministic replay from reviewed template seeds and exact events, in parity with the frontend model. This prevents storing internally inconsistent snapshots that the browser cannot reopen. It does not certify historical truth, authorship, completeness, legal applicability, engineering review or a signature. A bearer holder can submit a different internally coherent snapshot; the history actors remain self-reported. There is no append-only audit log, issue lock, electronic signature or merge engine.

SQLite uses one row per configured workspace, parameterized SQL, file ownership/mode checks, `BEGIN IMMEDIATE`, atomic compare-and-swap on version and synchronous FULL / rollback journal. Every row verifies a canonical snapshot SHA-256 plus a second record checksum binding its workspace ID, version and timestamp to the snapshot digest. The checks detect accidental corrupt/swapped metadata, **not malicious rewriting by an actor with database access**. Storage errors return generic 503 without raw paths, SQL errors or token data. A disappearing or inode-replaced DB is not silently recreated/rebound by an existing service object; unexpected WAL/SHM or unsafe rollback journal paths, private ancestor/path/config/schema/quick-check and row integrity failures fail closed. Same-account/root compromise and deliberate operator backup restoration across service restarts remain outside these safeguards. Busy database waits are bounded at 2s. Only latest snapshot is kept; no automatic history, remote merge, cross-replica transaction scheduler, encryption at rest, or tenant-level rate/SLA is implied. Multiple ASGI workers multiply request gates; SQLite transactions still serialize writes on the same local DB. Do not deploy across independent DB replicas expecting CAS convergence.

## Backups and data lifecycle

Per-workspace `/export` is a portable metadata-only backup compatible with the local importer. The test fixture was generated with the reviewed JavaScript `dossierModel.js` at commit `1cc6dfb6780ef8a5faf948d83559083b2ad8e5ab`; Python canonical envelope hash matched exact frontend output. Restore by locally importing/reviewing the exported envelope and PUT its `workspace` metadata under explicit writer authorization with the current CAS version. Never treat an export checksum as an authentication signature. Original source documents stay in the user's existing file workflow and must be backed up separately.

For offline operator-wide backup, use SQLite's online backup API or cleanly stop the service and back up the database and server-only hashed credential configuration separately into protected/encrypted, access-controlled storage. Do not copy a live DB file during an active write. Verify backup integrity by opening with the same current schema, checking `PRAGMA quick_check` and reading expected workspaces. The API has no cross-workspace dump or arbitrary restore-path endpoint. Establish a retention/deletion procedure with the deployment owner; there is deliberately no public DELETE/reset endpoint in this increment (resetting versions would allow stale creation). Removing credentials disables access but does not erase disk/backup data. Before handling customer metadata, review consent, deletion, incident recovery, TLS configuration, identity/RBAC, tenant quotas, path permissions, infrastructure monitoring and secret distribution. One configured bearer is not enterprise IAM.

## Validation

```
cd backend && python -m pytest -q tests/test_server_workspace.py
```

Synthetic actual frontend-export fixture reproduction (after reviewing any future client schema changes):

```
node scripts/generate_workspace_schema_fixture.mjs frontend/src/components/dossierModel.js > backend/tests/fixtures/workspace_model_v1.json
node scripts/generate_workspace_templates.mjs frontend/src/components/dossierModel.js > backend/app/core/workspace_templates_v1.json
```

Tests cover default disabled/unmounted, explicit opt-in and HTTPS-only, private config/DB modes and symlinks, duplicate/cross-workspace credentials and read-only rights, no body reads or DB creation for unauthorized requests, exact local export SHA, concurrent CAS one winner/one conflict, simulated I/O failure before commit rollback, corrupted DB / tampered snapshot or version / swapped workspace binding / deleted DB, metadata-only schema and data-URI rejection, declared and streamed body limit, malformed JSON, request saturation and recovery. These are local fault tests, not production penetration testing or an assertion of regulatory compliance.

### Integración opt-in (sin activar un servicio)
El router se monta al arrancar **sólo** si `ARCHITECT_WORKSPACE_SERVER_ENABLED=true`; no abre la base antes de la primera operación autenticada. Si falta cualquier configuración privada, no ofrece almacenamiento. El frontend muestra el panel sólo si fue construido explícitamente con `REACT_APP_ENABLE_SERVER_WORKSPACE=true`, y el cliente exige HTTPS y mismo origen. Sin esas dos opciones, el producto sigue local por defecto. No configurar estas opciones en un despliegue público/demo. Queda pendiente revisión operativa, proxy TLS confiable, política de retención, copias, cuotas por tenant y gestión/rotación de credenciales; no SSO ni identidades personales.
