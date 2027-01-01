"""Reject untrusted browser requests before parsing local document bodies.

CORS alone controls whether a page can read a response, not whether a simple
cross-origin POST reaches the endpoint. CLI/worker clients without browser
Origin or cross-site Fetch Metadata remain supported. This policy is not
network authentication; keep the local API bound to loopback.
"""
import re
from urllib.parse import urlsplit

from starlette.responses import JSONResponse

DEV_ORIGINS = ("http://localhost:3000", "http://127.0.0.1:3000")
_LOCAL_HOST = re.compile(r"(?:localhost|127\.0\.0\.1|\[::1\])(?::[1-9][0-9]{0,4})?\Z", re.ASCII)
_WORKSPACE_PREFIXES = ("/api/v1/server-workspaces", "/api/v2/server-workspaces", "/api/v1/shared-office")


def _loopback_origin(scope, hosts):
    if len(hosts) != 1:
        return None
    try:
        host = hosts[0].decode("ascii")
        scheme = scope.get("scheme")
        if scheme not in ("http", "https") or not _LOCAL_HOST.fullmatch(host):
            return None
        expected = urlsplit(f"{scheme}://{host}")
        if expected.port is not None and not 1 <= expected.port <= 65535:
            return None
        # Browser origins omit default ports, even if the Host explicitly has one.
        if expected.port == (80 if scheme == "http" else 443):
            host = host.rsplit(":", 1)[0]
        return f"{scheme}://{host}"
    except (UnicodeError, ValueError):
        return None


def loopback_request_allowed(scope):
    """Same rule as below, for a router that also accepts its own HTTPS site."""
    headers = scope.get("headers", [])
    values = lambda name: [v for k, v in headers if k.lower() == name]
    expected, origins = _loopback_origin(scope, values(b"host")), values(b"origin")
    if expected is None:
        return False
    if origins:
        return len(origins) == 1 and origins[0].decode("latin-1") in (*DEV_ORIGINS, expected)
    return not any(v.lower() == b"cross-site" for v in values(b"sec-fetch-site"))


class LocalBrowserOriginMiddleware:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope.get("type") != "http":
            return await self.app(scope, receive, send)
        path = scope.get("path", "")
        root = scope.get("root_path", "")
        if root and path.startswith(root + "/"):
            path = path[len(root):]
        # The opt-in remote workspace APIs enforce their own strict HTTPS,
        # same-origin and bearer checks. Do not change their remote contract.
        if any(path == p or path.startswith(p + "/") for p in _WORKSPACE_PREFIXES):
            return await self.app(scope, receive, send)
        headers = scope.get("headers", [])
        origins = [v for k, v in headers if k.lower() == b"origin"]
        hosts = [v for k, v in headers if k.lower() == b"host"]
        fetch_sites = [v for k, v in headers if k.lower() == b"sec-fetch-site"]
        allowed = not origins and not any(v.lower() == b"cross-site" for v in fetch_sites)
        if len(origins) == 1:
            try:
                origin = origins[0].decode("ascii")
                expected = _loopback_origin(scope, hosts)
                allowed = expected is not None and (origin in DEV_ORIGINS or origin == expected)
            except UnicodeError:
                allowed = False
        # A browser request with a rebinding Host must not turn a foreign
        # origin into a locally trusted one. Nonbrowser ASGI/CLI callers
        # without these browser headers retain the existing contract.
        if fetch_sites and _loopback_origin(scope, hosts) is None:
            allowed = False
        if not allowed:
            response = JSONResponse({"detail": "Origen no autorizado para la API local."}, status_code=403,
                                    headers={"Cache-Control": "no-store"})
            return await response(scope, receive, send)
        return await self.app(scope, receive, send)
