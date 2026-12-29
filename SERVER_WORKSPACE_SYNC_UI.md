# Optional remote workspace panel (standalone, OFF by default)

`frontend/src/components/ServerWorkspaceSync.js` and `serverWorkspaceClient.js` add a manual remote metadata workflow for the reviewed optional server workspace router. Neither component is mounted by this increment; default `enabled=false` renders a safe local-only notice and does not send requests. `ProjectWorkspace`, `App`, the local dossier model, and backend `main.py` are unchanged. This is not a production deployment, auto-sync, multiuser account, authentication of an individual reviewer, or proof of authorship. Read `SERVER_WORKSPACE.md` in the server increment before enabling the UI. The backend must be separately reviewed, explicitly opted in, and served over TLS with trusted proxy/origin restrictions.

## Behavior and security boundary

- A reviewed deployment can explicitly enable the panel. It is disabled on non-HTTPS or unsupported verification/stream environments; it does not provide HTTP/localhost exceptions or a user-entered server/base URL. The fetch path is fixed relative to the same origin: `/api/v1/server-workspaces/{id}`. `mode: same-origin`, `credentials: omit`, `redirect: error`, `cache: no-store`, `referrerPolicy: no-referrer`; no ambient cookies, query-token, redirects, or external endpoints. The browser controls genuine Origin/Host headers. The client rejects redirected/non-matching response URLs, validates media type, and bounds actual response bytes before JSON decode.
- The user explicitly enters the configured workspace ID and 43-character random bearer capability, checks the opt-in box and clicks **Conectar y consultar copia remota**. No network on mount, prop change, typing or opt-in checkbox alone. The password input is cleared on connect; the bearer is held only in a component ref during that connection, not in the local workspace, localStorage, sessionStorage, URLs, cookies, downloads or UI error messages. Do not persist component/session state or instrument Authorization headers. Disconnect/unmount clears the active ref, aborts outstanding requests and ignores late responses. JavaScript cannot guarantee physical memory zeroization; a request already sent may have committed before an abort, so query again after reconnecting. No automatic retry/write occurs.
- GET verifies the exact remote workspace ID, positive safe-integer server version, timestamp, bounded strict JSON (duplicate/prototype-sensitive keys rejected), canonical SHA-256 over the actual metadata snapshot, and the **real local model's `validateWorkspace` deterministic history replay**. A server response fabricated with its own recomputed hash but an invalid local lifecycle is rejected. Client comparison uses exact local and remote snapshot digests; it is not a signature. The existing local portable import/export model is untouched.
- A backend 404 intentionally does not reveal whether a workspace exists or a token is authorized. UI says **no accessible copy**, not "authenticated" or "empty remote workspace". A user may explicitly request an initial create using expected version 0; server authorization and CAS still decide whether it succeeds. No workspace listing, automatic creation, or credential creation exists in the client.
- Save requires a separate confirmation showing local count/digest and remote basis/version. The captured local snapshot is revalidated and compared against the current local basis before PUT. CAS uses the version read by the user, never a guessed/latest version. The returned committed version must be exactly expected+1 and its snapshot digest must equal the payload sent. On 409 (or an ambiguous failed write), the local workspace remains untouched, remote basis is invalidated, and save/load is blocked until **Volver a consultar**. No automatic refresh/merge/overwrite/retry. Read-only bearer save rejection also leaves the local workspace unchanged.
- Loading a remote snapshot into local requires a separate explicit overwrite confirmation. The local snapshot captured at the dialog must still match current local state when confirmed; otherwise cancel. The panel never writes browser storage; it calls the parent's local-basis-aware apply callback only after explicit confirmation. Local and remote JSON backups are explicit actions; remote backup is generated from the last verified snapshot using the existing portable `exportWorkspace` envelope and identifies its server version in the filename. No source file handles/bytes or credentials enter the backups. Do not paste confidential source contents into free-text metadata notes.

## Integration contract (review before mounting)

```jsx
<ServerWorkspaceSync
  enabled={reviewedServerWorkspaceFeatureEnabled /* false by default */}
  workspace={currentLocalWorkspace}
  onLoad={(nextWorkspace, expectedLocal, {workspaceId, version, digest}) => {
    // Compare against the actual CURRENT parent state again. If persistence
    // is enabled, perform the existing writeLocalWorkspace(next, storage,
    // savedRef.current) CAS-style check BEFORE mutating parent memory.
    // Reject on storage conflict; don't use a helper that overwrites memory
    // even after failing the storage CAS. Return false or throw without
    // replacing local state. If persistence is off, apply to memory only.
    return applyReviewedRemoteSnapshot(nextWorkspace, expectedLocal);
  }}
/>
```

`workspace` must be the actual current validated local model. `onLoad` is optional (without it, remote load is disabled); `false`/throw denotes the parent rejected the local apply and must leave current state untouched. Parent must also preserve its already-existing cross-tab stale-local handling and local opt-out. The component receives no storage object, writes no localStorage/sessionStorage, and passes a copy of the exact expected local basis to this callback. The optional `client`/`download` props are trusted dependency injection for tests, not user controls; normal integration uses the fixed default client and JSON download. Keep bearer/session state outside app/project persistence and don't pass it into analytics, logs, URL parameters, React devtools instrumentation or project metadata.

## Tests

```bash
cd frontend
CI=true npm test -- --watchAll=false --runInBand --runTestsByPath \
  src/components/serverWorkspaceClient.test.js \
  src/components/ServerWorkspaceSync.test.js \
  src/components/dossierModel.test.js \
  src/components/dossierAdversarial.test.js \
  src/components/ProjectWorkspace.test.js
```

Unit/component tests exercise real dossier replay with controlled mock fetch (no remote server or traffic), disabled/insecure UI, invalid path/credential/redirect, digest/workspace mismatch, forged state and malformed/oversize remote JSON, explicit consultation/create/backup/load/save, stale local confirmation, 409/403/ambiguous write failure, token not persisted and disconnect/unmount cancellation. A synthetic two-project fixture was also created by the actual Python SQLite SnapshotStore and its snapshot digest/replay verified with the JavaScript client. Backend authorization/CAS/fault/HTTPS/origin tests remain separate. This is not a live TLS/proxy end-to-end test or production security review.
