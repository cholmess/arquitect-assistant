"""The local browser smoke uses the emitted UTF-8 bytes, not decoded CDP text."""
import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
from smoke_exact_response import ExactResponseCapture


def test_exact_response_captures_chunked_asgi_bytes_even_when_devtools_reencodes():
    exact = '{"aviso":"revisión válida"}'.encode("utf-8")
    path = "/api/v1/issue-gate/verify"
    sent = []

    async def app(scope, receive, send):
        await send({"type": "http.response.start", "status": 200, "headers": []})
        await send({"type": "http.response.body", "body": exact[:19], "more_body": True})
        await send({"type": "http.response.body", "body": exact[19:]})

    async def send(message):
        sent.append(message)

    class Response:
        status = 200

        def finished(self):
            return None

        def body(self):
            return exact.decode("latin-1").encode("utf-8")

    capture = ExactResponseCapture(app, path)
    asyncio.run(capture({"type": "http", "path": path, "method": "POST"}, None, send))
    assert capture.take(path, Response()) == exact
    assert b"".join(m["body"] for m in sent if m["type"] == "http.response.body") == exact
