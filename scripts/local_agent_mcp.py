#!/usr/bin/env python3
"""Optional official MCP Python SDK stdio adapter (read-only declarations)."""
import logging
from pathlib import Path
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from app.core.local_agent_jsonrpc import MAX_CALLS, MAX_WIRE, MAX_REPLY, canonical, decode, _valid_id, dispatch, capabilities


class BoundedInput:
    """SDK's injected stdin, with byte/depth/duplicate bounds before SDK JSON parsing."""
    def __init__(self, stream, sdk_types, anyio):
        self.stream, self.types, self.anyio = stream, sdk_types, anyio
        self.count = 0

    def __aiter__(self):
        return self

    async def __anext__(self):
        if self.count >= MAX_CALLS:
            raise StopAsyncIteration
        line = await self.anyio.to_thread.run_sync(self.stream.readline, MAX_WIRE + 2)
        self.count += 1
        if not line or not line.endswith(b"\n") or len(line) - 1 > MAX_WIRE:
            raise StopAsyncIteration
        try:
            # Strict parse before SDK validation/coercion. No malformed input
            # or SDK exception text is printed, logged or reflected.
            value = decode(line[:-1], MAX_WIRE)
            if not isinstance(value, dict) or ("id" in value and not _valid_id(value["id"])):
                raise ValueError
            self.types.JSONRPCMessage.model_validate_json(line)
        except (ValueError, UnicodeError, OverflowError, RecursionError):
            raise StopAsyncIteration from None
        return line.decode("utf-8")


class BoundedOutput:
    """SDK's injected stdout; reject a response exceeding the transport bound."""
    def __init__(self, stream, anyio):
        self.stream, self.anyio = stream, anyio

    async def write(self, text):
        raw = text.encode("utf-8", "strict")
        if len(raw) > MAX_REPLY + 1 or not raw.endswith(b"\n"):
            raise self.anyio.ClosedResourceError
        return await self.anyio.to_thread.run_sync(self.stream.write, raw)

    async def flush(self):
        await self.anyio.to_thread.run_sync(self.stream.flush)


async def main():
    # Import optional official dependencies only in this explicitly launched process.
    from importlib.metadata import version
    if version("mcp") != "1.26.0":
        raise RuntimeError("Unsupported optional SDK version.")
    import anyio
    import mcp.types as types
    from mcp.server import Server
    from mcp.server.stdio import stdio_server

    logging.disable(logging.CRITICAL)  # SDK diagnostics may quote caller content.
    server = Server("edivetra-local-preview", version="1", instructions=(
        "Read-only deterministic declarations. No original source files, network, plan execution, "
        "derivative writes, professional approval, or submission. Inspect the exact tool result limitations. "
        "Maximum 64 inbound messages per local process; malformed/oversize frames close the session."
    ))

    @server.list_tools()
    async def list_tools():
        return [types.Tool(name=t["name"], description=t["description"], inputSchema=t["input_schema"],
                           annotations=types.ToolAnnotations(readOnlyHint=True, destructiveHint=False,
                                                             idempotentHint=True, openWorldHint=False))
                for t in capabilities()["tools"]]

    @server.call_tool(validate_input=False)
    async def call_tool(name, arguments):
        # Reuse the existing exact bounded validation and sanitized errors; the
        # SDK's generic JSONSchema error text may echo private caller values.
        try:
            request = canonical({"jsonrpc":"2.0","id":1,"method":"edivetra/tools/call",
                                 "params":{"name":name,"arguments":arguments}})
            reply, _ = dispatch(request, True)
            envelope = decode(reply, MAX_REPLY)
            error = "error" in envelope
            text = canonical(envelope["error" if error else "result"]).decode("utf-8")
        except (ValueError, UnicodeError, OverflowError, RecursionError):
            error, text = True, "Invalid or oversized local declaration."
        result = types.CallToolResult(content=[types.TextContent(type="text", text=text)], isError=error)
        # Text contains the same canonical result envelope as the standalone
        # adapter. Reserve bounded headroom for the SDK JSON-RPC wrapper/ID.
        if len(result.model_dump_json(by_alias=True, exclude_none=True).encode()) > MAX_REPLY - 1024:
            return types.CallToolResult(content=[types.TextContent(type="text", text="Response exceeds local limit.")], isError=True)
        return result

    async with stdio_server(stdin=BoundedInput(sys.stdin.buffer, types, anyio),
                            stdout=BoundedOutput(sys.stdout.buffer, anyio)) as (read, write):
        await server.run(read, write, server.create_initialization_options())


if __name__ == "__main__":
    if len(sys.argv) != 1:
        sys.exit("This adapter accepts only local MCP stdio requests.")
    try:
        import anyio
        anyio.run(main)
    except ImportError:
        sys.exit("Install the optional isolated MCP environment; main runtime is not supported.")
    except Exception:
        # No traceback or arbitrary caller values on stderr.
        sys.exit("Local MCP session closed.")
