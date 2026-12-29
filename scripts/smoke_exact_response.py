"""Test-only bounded capture of exact ASGI response bytes for one local smoke.

DevTools/Playwright response.body() can decode/re-encode textual responses in
different browser builds. The emitted ASGI body is the byte-identity oracle.
Nothing is added to the production API or persisted; only explicitly selected
synthetic fixture responses are captured.
"""
import hashlib
import threading


class ExactResponseCapture:
    def __init__(self, app, *paths, max_bytes=32 * 1024 * 1024):
        self.app = app
        self.paths = frozenset(paths)
        self.max_bytes = max_bytes
        self._responses = {}
        self._lock = threading.Lock()

    async def __call__(self, scope, receive, send):
        path = scope.get("path")
        if scope["type"] != "http" or scope.get("method") != "POST" or path not in self.paths:
            return await self.app(scope, receive, send)
        body = bytearray()
        status = None

        async def capture(message):
            nonlocal status
            if message["type"] == "http.response.start":
                status = message["status"]
            elif message["type"] == "http.response.body":
                body.extend(message.get("body", b""))
                if len(body) > self.max_bytes:
                    raise AssertionError(f"Smoke response exceeds capture cap: {path}")
                if not message.get("more_body", False):
                    # Store before forwarding final frame, so the completed
                    # browser response implies capture already exists.
                    with self._lock:
                        self._responses[path] = (status, bytes(body))
            await send(message)

        await self.app(scope, receive, capture)

    def take(self, path, response):
        assert response.status == 200
        # expect_response fires on headers, not necessarily final body frame.
        devtools = response.body()  # Waits for final frame as well as returning diagnostic bytes.
        with self._lock:
            status, exact = self._responses.pop(path)
        assert status == 200 and exact
        if devtools != exact:
            fingerprint = lambda b: (len(b), hashlib.sha256(b).hexdigest())
            print(f"NOTE: DevTools decoded body differs from emitted ASGI bytes at {path}: "
                  f"devtools={fingerprint(devtools)}, emitted={fingerprint(exact)}")
        return exact
