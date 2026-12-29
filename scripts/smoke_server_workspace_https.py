"""Local-only real HTTPS Chromium smoke. Build frontend with
REACT_APP_ENABLE_SERVER_WORKSPACE=true before running. Fake generated credentials
are never printed. No network call except loopback, no production deployment.
"""
import contextlib
import hashlib
import json
import os
from pathlib import Path
import secrets
import socket
import ssl
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request

from playwright.sync_api import sync_playwright, expect

ROOT = Path(__file__).resolve().parents[1]
BUILD = ROOT / "frontend/build"
API = "/api/v1/server-workspaces/smoke-local"
LOCAL_KEY = "arquitect-assistant:project-workspace:v1"


def serve():
    # Genuine main app and middleware; test-only same-origin static serving.
    sys.path.insert(0, str(ROOT / "backend"))
    from main import app
    from fastapi.responses import FileResponse
    from fastapi.staticfiles import StaticFiles
    import uvicorn

    app.mount("/static", StaticFiles(directory=BUILD / "static"), name="static-spa")
    @app.get("/proyectos", include_in_schema=False)
    def spa():
        return FileResponse(BUILD / "index.html")

    uvicorn.run(app, host="127.0.0.1", port=int(os.environ["SMOKE_PORT"]),
                ssl_keyfile=os.environ["SMOKE_KEY"], ssl_certfile=os.environ["SMOKE_CERT"],
                proxy_headers=False, access_log=True)


def get(base, path, token=None, ssl_context=None):
    request = urllib.request.Request(base + path, headers={"Authorization": "Bearer " + token} if token else {})
    try:
        with urllib.request.urlopen(request, context=ssl_context, timeout=3) as result:
            return result.status, result.read()
    except urllib.error.HTTPError as error:
        return error.code, error.read()


@contextlib.contextmanager
def server(directory, enabled, ssl_context):
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    path = directory / ("enabled.log" if enabled else "disabled.log")
    env = {k: v for k, v in os.environ.items() if not k.startswith("ARCHITECT_WORKSPACE_")}
    env.update(SMOKE_PORT=str(port), SMOKE_KEY=str(directory / "key.pem"), SMOKE_CERT=str(directory / "cert.pem"),
               ARCHITECT_WORKSPACE_CREDENTIALS_FILE=str(directory / "credentials.json"),
               ARCHITECT_WORKSPACE_DB_PATH=str(directory / "workspace.sqlite"))
    if enabled:
        env["ARCHITECT_WORKSPACE_SERVER_ENABLED"] = "true"
    with path.open("wb") as log:
        process = subprocess.Popen([sys.executable, str(Path(__file__).resolve()), "--serve"],
                                   cwd=ROOT / "backend", env=env, stdout=log, stderr=log)
        base = "https://127.0.0.1:" + str(port)
        try:
            for _ in range(100):
                if process.poll() is not None:
                    raise RuntimeError("Test server exited (inspect local test environment dependencies).")
                try:
                    if get(base, "/health", ssl_context=ssl_context)[0] == 200:
                        break
                except OSError:
                    time.sleep(.15)
            else:
                raise RuntimeError("Test server did not start.")
            yield base
        finally:
            process.terminate()
            try:
                process.wait(timeout=8)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()


def local(page):
    return page.evaluate("(key) => localStorage.getItem(key)", LOCAL_KEY)


def new_project(page, name):
    page.get_by_role("button", name="Crear primer proyecto").click()
    dialog = page.get_by_role("dialog")
    dialog.get_by_label("Nombre del proyecto").fill(name)
    dialog.get_by_label("Código del proyecto").fill("SYNTHETIC")
    dialog.get_by_role("button", name="Crear proyecto", exact=True).click()
    page.get_by_role("heading", name=name).wait_for()
    page.get_by_role("button", name="Volver a cartera").click()
    page.get_by_role("region", name=name).wait_for()


def connect(page, token, expected):
    panel = page.get_by_role("region", name="Copia remota opcional")
    panel.get_by_label("Identificador de espacio remoto").fill("smoke-local")
    panel.get_by_label("Credencial de espacio").fill(token)
    expect(panel.get_by_role("button", name="Conectar y consultar copia remota")).to_be_disabled()
    panel.get_by_role("checkbox").check()
    with page.expect_response(lambda r: r.url.endswith(API) and r.request.method == "GET") as response:
        panel.get_by_role("button", name="Conectar y consultar copia remota").click()
    assert response.value.status == expected
    if expected == 200:
        panel.get_by_text("Copia remota consultada y verificada. Tu cartera local no cambió.").wait_for()
    else:
        panel.get_by_text("No hay copia accesible", exact=True).wait_for()
    return panel


def save(page, panel, *, create=False, expected_version, status):
    button = panel.get_by_role("button", name="Solicitar creación de copia remota" if create else "Guardar copia local en servidor")
    button.click()
    dialog = page.get_by_role("dialog")
    expect(dialog.get_by_text(f"Espacio: smoke-local · versión esperada {expected_version}")).to_be_visible()
    with page.expect_response(lambda r: r.url.endswith(API) and r.request.method == "PUT") as response:
        dialog.get_by_role("button", name="Confirmar guardado").click()
    assert response.value.status == status
    if status == 200:
        panel.get_by_text(f"Copia remota guardada en versión {expected_version + 1}. No se modificó la cartera local.").wait_for()
    elif status == 409:
        panel.get_by_text("La versión remota cambió. Tu cartera local se conserva; vuelve a consultar antes de guardar.").wait_for()
        expect(panel.get_by_role("button", name="Guardar copia local en servidor")).to_be_disabled()
    elif status == 403:
        panel.get_by_text("La credencial no permite guardar esta cartera remota.").wait_for()


def run():
    assert (BUILD / "index.html").is_file(), "Build opted-in production SPA first"
    with tempfile.TemporaryDirectory(prefix="workspace-https-smoke-") as td:
        directory = Path(td)
        write, read = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
        cfg = {"version": 1, "workspaces": {"smoke-local": {
            "write_sha256": hashlib.sha256(write.encode()).hexdigest(),
            "read_sha256": hashlib.sha256(read.encode()).hexdigest()}}}
        credentials = directory / "credentials.json"
        credentials.write_text(json.dumps(cfg))
        credentials.chmod(0o600)
        subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "1",
                        "-subj", "/CN=127.0.0.1", "-addext", "subjectAltName=IP:127.0.0.1",
                        "-keyout", str(directory / "key.pem"), "-out", str(directory / "cert.pem")],
                       check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        # Trust only the generated local cert for the Python checks.
        ssl_context = ssl.create_default_context(cafile=str(directory / "cert.pem"))
        with server(directory, False, ssl_context) as base:
            assert get(base, API, write, ssl_context)[0] == 404
            paths = json.loads(get(base, "/openapi.json", ssl_context=ssl_context)[1])["paths"]
            assert not any("server-workspaces" in path for path in paths)
            assert not (directory / "workspace.sqlite").exists()
        print("PASS: backend default unmounted; no DB created", flush=True)
        with server(directory, True, ssl_context) as base, sync_playwright() as playwright:
            opts = {"headless": True}
            if os.environ.get("CHROMIUM_PATH"):
                opts["executable_path"] = os.environ["CHROMIUM_PATH"]
            browser = playwright.chromium.launch(**opts)
            console_leak = []
            external_requests = []
            api_requests = []
            def page():
                context = browser.new_context(ignore_https_errors=True, viewport={"width": 1360, "height": 980})
                p = context.new_page()
                p.on("console", lambda msg: console_leak.append(True) if write in msg.text or read in msg.text else None)
                p.on("pageerror", lambda error: console_leak.append(True) if write in str(error) or read in str(error) else None)
                # Deny any external resource instead of relying on network settings.
                def route(r):
                    if not r.request.url.startswith(base + "/"):
                        external_requests.append(True)
                        r.abort()
                    else:
                        r.continue_()
                p.route("**/*", route)
                p.on("request", lambda r: api_requests.append(r.method) if r.url.endswith(API) else None)
                p.goto(base + "/proyectos")
                p.get_by_role("region", name="Copia remota opcional").wait_for(timeout=20000)
                assert p.evaluate("window.isSecureContext && Boolean(crypto.subtle)")
                return p
            a = page()
            new_project(a, "Proyecto sintético A")
            assert not api_requests, "Remote network request before explicit connect"
            a_before = local(a)
            pa = connect(a, write, 404)
            save(a, pa, create=True, expected_version=0, status=200)
            assert local(a) == a_before
            print("PASS: explicit CAS0 create from actual production SPA and unchanged local", flush=True)
            b = page()
            assert local(b) is None
            pb = connect(b, read, 200)
            assert local(b) is None
            pb.get_by_role("button", name="Aplicar copia remota a local").click()
            dialog = b.get_by_role("dialog")
            expect(dialog.get_by_text("Espacio: smoke-local · versión esperada 1")).to_be_visible()
            assert local(b) is None
            dialog.get_by_role("button", name="Confirmar reemplazo local").click()
            b.get_by_role("region", name="Proyecto sintético A").wait_for()
            assert json.loads(local(b)) == json.loads(a_before)
            # Read-only credential cannot write even when a valid snapshot was loaded.
            save(b, pb, expected_version=1, status=403)
            assert json.loads(local(b)) == json.loads(a_before)
            print("PASS: isolated read-only browser; explicit local replacement; write denied", flush=True)
            c = page()
            new_project(c, "Proyecto local C (conservar)")
            c_before = local(c)
            pc = connect(c, write, 200)
            save(a, pa, expected_version=1, status=200)
            save(c, pc, expected_version=1, status=409)
            assert local(c) == c_before
            c.get_by_role("region", name="Proyecto local C (conservar)").wait_for()
            remote_code, remote = get(base, API, write, ssl_context)
            assert remote_code == 200 and json.loads(remote)["version"] == 2
            assert json.loads(remote)["snapshot"] == json.loads(a_before)
            print("PASS: real stale PUT 409, local C and remote version 2 preserved", flush=True)
            for p in (a, b, c):
                storage = p.evaluate("JSON.stringify({local:{...localStorage},session:{...sessionStorage},cookies:document.cookie})")
                assert write not in storage and read not in storage
                assert p.get_by_label("Credencial de espacio").count() == 0
                assert write not in p.url and read not in p.url
            pa.get_by_role("button", name="Desconectar").click()
            expect(pa.get_by_label("Credencial de espacio")).to_have_value("")
            a.reload()
            expect(a.get_by_label("Credencial de espacio")).to_have_value("")
            assert not console_leak and not external_requests
            browser.close()
        for log in directory.glob("*.log"):
            data = log.read_bytes()
            assert write.encode() not in data and read.encode() not in data
        assert write.encode() not in credentials.read_bytes() and read.encode() not in credentials.read_bytes()
        db = directory / "workspace.sqlite"
        assert db.is_file() and (db.stat().st_mode & 0o077) == 0
        assert write.encode() not in db.read_bytes() and read.encode() not in db.read_bytes()
        print("PASS: fake tokens absent from browser storage, console, URLs, access/server logs, SQLite and config; loopback only; private temp removed", flush=True)


if __name__ == "__main__":
    if "--serve" in sys.argv:
        serve()
    else:
        run()
