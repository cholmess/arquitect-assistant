# Optional server workspace: local HTTPS browser smoke

Independent integrated test on baseline `34f7f4d` (production-bundled React SPA, actual FastAPI main app, real Chromium and SQLite CAS). This does not deploy a server, use real project data or credentials, or imply that a production reverse proxy/TLS setup has been verified.

## Run

Install the project's normal frontend/backend dependencies, Playwright (see `scripts/requirements-smoke.txt`), Chromium, and OpenSSL. Build explicitly opted in:

```sh
cd frontend
REACT_APP_ENABLE_SERVER_WORKSPACE=true CI=true npm run build
cd ..
# Use backend venv with Playwright installed; override only if needed.
CHROMIUM_PATH=/path/to/chromium python scripts/smoke_server_workspace_https.py
```

The smoke starts child processes on loopback with ephemeral ports. It uses the actual `backend/main.py` app and a test-only static route for the built SPA. No remote requests are permitted from the test browser; it ignores HTTPS certificate validation only for this local test. Python health/API probes trust only the temporary generated cert. Configuration stores per-space SHA-256 hashes of generated throwaway credentials, in a mode-0600 file under a private temporary directory; no real credentials are used. The script ends both server processes and removes the certificates, credentials, DB and logs. It does not use a reverse proxy or modify normal frontend/backend entry points.

## Verified behavior

- With backend flag absent, actual main app OpenAPI has no optional workspace route, authenticated exact URL returns 404, and SQLite is not created.
- With explicit backend and frontend flags, actual production SPA makes no workspace API request prior to connecting and explicit consent. First authenticated read is 404. Separate save dialog confirms expected version 0; the server creates version 1. Local workspace bytes do not change.
- Independent clean Chromium context (no local project or cookie) uses generated read-only credential. The server snapshot does not alter local storage until explicit local replacement confirmation. Applied local metadata equals original snapshot exactly. An explicit attempted read-only PUT is rejected with 403.
- Independent third context has different local project metadata and reads version 1. First client commits expected version 1 (version 2). Third context submits stale expected version 1 and receives real 409; the local metadata remains byte-for-byte unchanged, further saves are disabled until re-read, and direct server read confirms version 2 still holds the first snapshot.
- No raw generated tokens appeared in local/session storage, browser cookies, URL, console/page errors, server/access logs, SQLite file or credentials config. Disconnect and reload leave the credential field empty.
- The test browser aborts and reports any attempted external request.

These steps passed against the stated baseline. This is not a guarantee against compromised frontend, malicious browser extensions, active XSS, operator/root compromise, production proxy/header/logging mistakes, or a proof of individual identity/signature. The optional storage feature remains off by default.
