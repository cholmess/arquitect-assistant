"""Test-only bounded capture of exact ASGI response bytes for one local smoke.

DevTools/Playwright response.body() can decode/re-encode textual responses in
different browser builds. The emitted ASGI body is the byte-identity oracle.
Nothing is added to the production API or persisted; only explicitly selected
synthetic fixture responses are captured.
"""
import threading


class ExactResponseCapture:
    def __init__(self, app, *paths, max_bytes=32 * 1024 * 1024):
        self.app = app
        self.paths = frozenset(paths)
        self.max_bytes = max_bytes
        self._responses = {}
        self._condition = threading.Condition()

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
                    with self._condition:
                        self._responses[path] = (status, bytes(body))
                        self._condition.notify_all()
            await send(message)

        await self.app(scope, receive, capture)

    def take(self, path, response, *, expected_status=200):
        assert response.status == expected_status
        # expect_response fires on headers. Wait for the independent server
        # capture without calling the unreliable DevTools response.body().
        # The smoke must still prove actual browser download/retention equals
        # these emitted bytes; an empty or absent capture is a hard failure.
        with self._condition:
            assert self._condition.wait_for(lambda: path in self._responses, timeout=30), (
                f"Timed out waiting for emitted ASGI response at {path}")
            status, exact = self._responses.pop(path)
        assert status == expected_status and exact
        return exact
