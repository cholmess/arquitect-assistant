import asyncio
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from main import app
from app.core.config import Settings
from app.core.local_browser_origin import LocalBrowserOriginMiddleware


@pytest.mark.parametrize("origin,host,scheme", [
    ("http://localhost:3000", "127.0.0.1:8000", "http"),
    ("http://127.0.0.1:3000", "localhost:8000", "http"),
    ("http://localhost:39241", "localhost:39241", "http"),
    ("http://127.0.0.1:8080", "127.0.0.1:8080", "http"),
    ("https://127.0.0.1:39241", "127.0.0.1:39241", "https"),
    ("http://[::1]:39241", "[::1]:39241", "http"),
    ("http://localhost", "localhost:80", "http"),
])
def test_local_browsers_work_with_real_app(origin, host, scheme):
    client = TestClient(app, base_url=f"{scheme}://{host}")
    response = client.get("/health", headers={"Origin": origin, "Sec-Fetch-Site": "same-origin"})
    assert response.status_code == 200
    if origin.endswith(":3000"):
        assert response.headers["access-control-allow-origin"] == origin
        assert "access-control-allow-credentials" not in response.headers


@pytest.mark.parametrize("origin,host", [
    ("https://outside.invalid", "localhost:8000"),
    ("null", "localhost:8000"),
    ("http://localhost:3000.evil.invalid", "localhost:8000"),
    ("http://localhost:3001", "localhost:8000"),
    ("http://outside.invalid", "outside.invalid"),
    ("http://localhost:3000", "outside.invalid"),
    ("http://localhost:3000/", "localhost:8000"),
    ("http://localhost:99999", "localhost:99999"),
])
def test_untrusted_origin_is_rejected_not_merely_hidden_by_cors(origin, host):
    client = TestClient(app, base_url="http://localhost:8000")
    for method in ("GET", "POST", "OPTIONS"):
        headers = {"Origin": origin, "Host": host, "Sec-Fetch-Site": "cross-site"}
        if method == "OPTIONS":
            headers["Access-Control-Request-Method"] = "POST"
        response = client.request(method, "/api/v1/upload/cip", headers=headers)
        assert response.status_code == 403
        assert "access-control-allow-origin" not in response.headers
        assert response.headers["cache-control"] == "no-store"


def test_exact_preflight_and_nonbrowser_cli():
    client = TestClient(app, base_url="http://localhost:8000")
    r = client.options("/api/v1/upload/cip", headers={"Origin": "http://localhost:3000", "Access-Control-Request-Method": "POST"})
    assert r.status_code == 200
    assert r.headers["access-control-allow-origin"] == "http://localhost:3000"
    assert client.get("/health").status_code == 200
    assert client.get("/health", headers={"Sec-Fetch-Site": "cross-site"}).status_code == 403
    assert client.get("/health", headers={"Host": "outside.invalid", "Sec-Fetch-Site": "same-origin"}).status_code == 403
    assert client.get("/health", headers=[("Origin", "http://localhost:3000"), ("Origin", "http://localhost:3000")]).status_code == 403


def test_origin_guard_runs_before_receive():
    calls = []
    async def inside(scope, receive, send):
        calls.append("inside")
    async def receive():
        calls.append("receive")
        raise AssertionError("untrusted body must not be read")
    async def send(message):
        calls.append(message)
    scope = {"type": "http", "method": "POST", "path": "/api/v1/upload/cip", "scheme": "http",
             "headers": [(b"host", b"localhost:8000"), (b"origin", b"https://outside.invalid")]}
    asyncio.run(LocalBrowserOriginMiddleware(inside)(scope, receive, send))
    assert all(isinstance(call, dict) for call in calls)
    assert calls[0]["status"] == 403


def test_example_environment_is_complete_and_loadable():
    sample = Path(__file__).resolve().parents[1] / ".env.example"
    parsed = Settings(_env_file=sample)
    assert parsed.allowed_extensions == [".pdf", ".jpg", ".jpeg", ".png"]
    assert parsed.max_file_size == 10485760
    assert parsed.debug is True


@pytest.mark.parametrize("route", ["preview", "export"])
def test_only_native_reissue_retains_declared_two_mib_form_limit(route):
    client = TestClient(app, base_url="http://localhost:8000")
    native = f"/api/v1/plan-compiler/native-reissue/{route}"
    ordinary = "/api/v1/plan-compiler/generate"
    def data(size):
        return {"manifest": (None, "x" * size)}
    # Native form reaches argument validation; missing required files, not parser cap.
    response = client.post(native, files=data(1024 * 1024 + 1))
    assert response.status_code == 422, response.text[:1000]
    assert any(error.get("loc", []) == ["body", "previous"] for error in response.json()["detail"])
    # All other routes retain upstream's 1 MiB bound; native still has a hard bound.
    assert client.post(ordinary, files=data(1024 * 1024 + 1)).status_code == 400
    assert client.post(native, files=data(2 * 1024 * 1024 + 1)).status_code == 400
