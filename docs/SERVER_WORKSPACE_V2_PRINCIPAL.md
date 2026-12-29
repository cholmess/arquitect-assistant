# Optional V2 technical token principals and bounded CAS attribution

This is a **local/private operator prototype**, not enterprise identity, SSO,
OIDC, verified human authorship, legal audit compliance or production rollout.
Existing V2 shared workspace bearer mode and V1 remain unchanged. Both V2 modes
are unmounted by default. Only the explicit operator configuration below enables
this additional mode; the existing UI does not negotiate or infer which mode is
active. No identity or credential provisioning route is introduced.

## Configuration (private operator only)

The existing V2 TLS, private network/Host, request/body/no-log and storage
requirements in `SERVER_WORKSPACE_V2.md` remain mandatory. Explicitly set:

- `ARCHITECT_WORKSPACE_V2_SERVER_ENABLED=true`
- `ARCHITECT_WORKSPACE_V2_PRINCIPAL_MODE=true` (unset or `false` retains shared
  mode; other values are refused)
- `ARCHITECT_WORKSPACE_V2_CREDENTIALS_FILE` = separate private absolute path
  (service-owned 0600 under trusted 0700 directory)
- `ARCHITECT_WORKSPACE_V2_DB_PATH` = **new independent** private database path;
  audited schema v3 must not reuse or migrate a shared V2 schema v2 or V1 schema v1.

Principal configuration has an explicitly different version and grammar:

```json
{
  "version": 2,
  "principals": {
    "coordinator-a": {
      "credential_id": "coordinator-key-1",
      "token_sha256": "<64 lowercase hex digest of random 32-byte bearer>",
      "workspaces": {"project-a": "write", "project-b": "read"}
    },
    "review-terminal": {
      "credential_id": "review-key-1",
      "token_sha256": "<different 64 lowercase hex digest>",
      "workspaces": {"project-a": "read"}
    }
  }
}
```

Generate a separate high-entropy token per principal (e.g. cryptographic
`secrets.token_urlsafe(32)`, hash via existing `bearer_sha256`). Only put its
digest in configuration. Never transmit the raw token through logs, URLs, shared
notes or process arguments. Distribute each bearer privately through an
authorized channel. Principal and credential IDs are nonsecret stable operator
labels, not personal identity proof. Use a fresh nonsecret credential ID when
rotating a token for a principal. The service reads config once at first use;
restart **all** participating service processes after revocation/rotation.
Old running processes may continue to accept old credentials until restarted.
Never run mixed credential configurations or reuse V1 credentials. Cross V1
live and disk token-digest overlap remains refused.

One bearer may explicitly have different read/write grants on different
workspaces. No grant means unavailable (404), a read-only PUT returns 403.
Wrong token/workspace, HTTP, invalid Origin/path or unauthorized mode are
refused. A token digest is compared with every configured principal (bounded
100 principals / 100 workspaces / 1,000 explicit grants); no early-exit secret
comparison. The client cannot provide an audit principal through JSON: only the
operator-configured token grant determines the technical principal. If a token
is shared, copied or stolen, the server cannot establish the actual person
using it. The dossier actor, reviewer names and historic declarations remain
self-declared and unverified.

## Atomic attribution

The ordinary V2 GET/PUT/export response and exact CAS/history-prefix rules
are unchanged. A successful PUT appends exactly one audit event **in the same
SQLite transaction** as the snapshot update, after its exact readback and
before commit. Failed authentication, reads, rejected/stale CAS (409), invalid
or retrospective history, and rolled-back failures do not append. A lost
connection after commit can leave a valid committed write/event; the operator
must re-read the authoritative snapshot/version instead of blindly retrying.

Audit event fields contain only workspace ID, prior/new CAS version,
prior/new exact snapshot digest, technical principal ID, nonsecret credential
generation ID, server clock timestamp, prior event digest and own canonical
digest. No snapshot content, actor names, tokens/token digests, uploaded
documents or binary values. Existing metadata fields can still contain
sensitive free-text if the operator enters it; never paste credentials or
contents of source documents into workspace notes. The audit is not a read
or failed-attempt access log.

Before returning a snapshot or committing another write, validate its
workspace's complete audit chain and latest snapshot binding in one SQLite
transaction. Global cap 20,000 events, per-workspace cap 2,000 events; capacity
refusal rolls back the write, no silent pruning or wrap. Existing 512 MiB DB,
32 MiB journal, 100 workspace row and 4 MiB canonical portable V2 bounds still
apply. No automatic rollback, merge, deletion, migration or audit retention
policy. Reserve separate private backup and restore planning before real use.
Schema separation prevents accidental fallback from the audited DB to shared
mode; an authorized filesystem operator can still replace a DB, restore an old
self-consistent backup or rehash the entire chain. This is **not tamper-proof or
externally timestamped**. Server clock labels are operational, not legal time.

A local service operator can obtain a verified chain for a specific workspace,
without a remote audit endpoint, using its existing private DB and a new output:

```sh
python scripts/inspect_workspace_v2_principal_audit.py \
  --db /absolute/private/principal.sqlite --workspace project-a \
  --output /absolute/private/audit.json
```

Output is exclusive, 0600 and contains only event metadata. Protect it as private. The audit reader opens only the existing exact principal schema in SQLite read-only mode, never initializes empty/missing/other-format files or performs rollback-journal recovery writes. If a crashed writer has left an unrecovered hot journal, use the verified service recovery process before audit extraction; do not bypass read-only validation.
No live credentials or provisioning endpoint are required to run the local
operator export; filesystem owner access is the trust boundary.

## Verification

Synthetic backend tests cover independent scoped read/write principals, token
rotation with restart, stale CAS and forward-history refusal, atomic rollback
including post-append failure, cap refusal, concurrent CAS, corrupt chain and
mode separation. Local real HTTPS browser experiment uses generated random
tokens and a temporary self-signed certificate, same actual main application
and V2 UI, two distinct write principals and one read-only principal. It does
not deploy anything or measure human identity.
