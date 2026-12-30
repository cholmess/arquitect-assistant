"""Test-only bounded capture of exact ASGI response bytes for one local smoke.

DevTools/Playwright response.body() can decode/re-encode textual responses in
different browser builds. The emitted ASGI body is the byte-identity oracle.
Nothing is added to the production API or persisted; only explicitly selected
synthetic fixture responses are captured.
"""
import threading
import json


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


class ControlledResponse:
    """One-shot test-only mutation or hold of a REAL successful ASGI POST.

    Unlike route.fetch(), this preserves the browser's original multipart bytes.
    No fabricated transport success: a real status 200 and nonempty bounded
    original body are prerequisites for forwarding any altered response.
    """
    def __init__(self, app, path, *, max_bytes=32 * 1024 * 1024):
        self.app = app
        self.path = path
        self.max_bytes = max_bytes
        self._lock = threading.Lock()
        self._armed = None

    def arm(self, transform=None, *, hold=False):
        with self._lock:
            assert self._armed is None, "Previous controlled response not consumed"
            ticket = ControlledResponseTicket(transform, hold)
            self._armed = ticket
            return ticket

    async def __call__(self, scope, receive, send):
        import asyncio
        ticket = None
        if scope["type"] == "http" and scope.get("method") == "POST" and scope.get("path") == self.path:
            with self._lock:
                ticket, self._armed = self._armed, None
        if ticket is None:
            return await self.app(scope, receive, send)
        start = None
        body = bytearray()

        async def intercept(message):
            nonlocal start
            if message["type"] == "http.response.start":
                assert start is None
                start = message
            elif message["type"] == "http.response.body":
                body.extend(message.get("body", b""))
                assert len(body) <= self.max_bytes
                if message.get("more_body", False):
                    return
                assert start is not None and start["status"] == 200 and body, "Real controlled POST did not succeed"
                ticket.original = bytes(body)
                headers = dict(start["headers"])
                output = ticket.original
                if ticket.transform:
                    output, headers = ticket.transform(output, headers)
                    assert isinstance(output, bytes) and 0 < len(output) <= self.max_bytes
                    headers[b"content-length"] = str(len(output)).encode()
                # Send real response headers before holding the final body.
                # A scope change may abort fetch; the browser must still have
                # observed a genuine status 200 rather than a mocked request.
                await send({**start, "headers": list(headers.items())})
                ticket.ready.set()
                if ticket.hold:
                    assert await asyncio.to_thread(ticket.release.wait, 30), "Timed out holding actual response"
                await send({"type": "http.response.body", "body": output})
            else:
                await send(message)

        await self.app(scope, receive, intercept)


class ControlledResponseTicket:
    def __init__(self, transform, hold):
        self.transform = transform
        self.hold = hold
        self.original = None
        self.ready = threading.Event()
        self.release = threading.Event()

    def exact(self):
        assert self.ready.wait(30) and self.original, "No actual successful controlled response"
        return self.original

def advisory_review_bytes(raw):
    """Extract exact inner bytes from a real opt-in closure preview.

    The advisory is not part of the exact report. Validate linkage before
    checking the original canonical review in the smoke.
    """
    wrapper=json.loads(raw)
    assert set(wrapper)=={'review_json','residual_literal_scan'}
    assert isinstance(wrapper['review_json'],str)
    inner=wrapper['review_json'].encode('utf-8')
    preview=json.loads(inner)
    assert wrapper['residual_literal_scan']['preview_sha256']==preview['preview_sha256']
    return inner
