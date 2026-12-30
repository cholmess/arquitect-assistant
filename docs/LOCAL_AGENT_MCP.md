# Optional local agent interface (official MCP stdio)

An explicit local host may launch `scripts/local_agent_mcp.py` to discover and
call the same six deterministic, bounded declaration-only tools as the
[standalone JSON-RPC adapter](LOCAL_AGENT_JSONRPC.md). This is a separate
**Model Context Protocol stdio server using the official Python SDK**, not a
renaming of the earlier custom protocol. No web listener, main app mount,
background process, source file reader, network connector, arbitrary command,
resources, prompts, model calls, approval, or native generation are exposed.

## Optional installation (tested Linux, Python 3.12)

Do not install this into the regular backend virtual environment: official
MCP v1.26.0 needs newer Pydantic, HTTPX, AnyIO and other dependencies than the
main application's intentionally unchanged pins. Create a new environment and
use your approved Python package index. The optional requirements file pins the
resolved Linux/Python 3.12 environment used for the interoperability test.

```sh
python3.12 -m venv "$HOME/.venvs/edivetra-local-mcp"
"$HOME/.venvs/edivetra-local-mcp/bin/python" -m pip download --no-deps --only-binary=:all: \
  --dest /tmp/edivetra-mcp-sdk mcp==1.26.0
printf '%s  %s\n' \
  904a21c33c25aa98ddbeb47273033c435e595bbacfdb177f4bd87f6dceebe1ca \
  /tmp/edivetra-mcp-sdk/mcp-1.26.0-py3-none-any.whl | sha256sum -c -
"$HOME/.venvs/edivetra-local-mcp/bin/python" -m pip install --only-binary=:all: \
  /tmp/edivetra-mcp-sdk/mcp-1.26.0-py3-none-any.whl \
  -r requirements-local-mcp.txt
"$HOME/.venvs/edivetra-local-mcp/bin/python" -m pip check
```

Stop on any failed verification or installation; do not use an unverified
mirror or change main dependencies. SDK wheel checksum and MIT license are
published on [PyPI for MCP 1.26.0](https://pypi.org/project/mcp/1.26.0/).
The SDK is pinned to the version actually installed and tested; this is not a
claim it is the latest release or that all dependencies have been independently
audited. The newer release queried was not available from the configured index.
References: [official Python SDK repository](https://github.com/modelcontextprotocol/python-sdk)
and the v1.26.0 PyPI project documentation, including low-level server and stdio client.

## Launch from an explicit MCP client

For a trusted local client, configure the command with **absolute** paths to the
optional environment Python and the repository script, without arguments to
select arbitrary files, modules, transports or URLs:

```json
{
  "mcpServers": {
    "edivetra-preview": {
      "command": "/absolute/path/to/edivetra-local-mcp/bin/python",
      "args": ["-B", "/absolute/repo/scripts/local_agent_mcp.py"]
    }
  }
}
```

This example is a generic local host configuration; individual hosts differ.
The tested integration is the official SDK `ClientSession` using `stdio_client`,
not every third-party host. A remote model host may itself transmit the explicit
input and tool results elsewhere: this adapter provides no isolation guarantee
for the caller, host, or OS. Use only inputs you are allowed to disclose to that
host. Do not put credentials or private source material in declarations.

The MCP tool list contains these six tools with the existing exact JSON Schema:

- `parse_controlled_change`
- `preview_draft_contract`
- `prepare_controlled_change`
- `preview_declared_change_order`
- `validate_documentary_order`
- `validate_native_drawing_order`

The response text content contains a canonical JSON
`edivetra-local-agent-tool-result/v1` object identical to the standalone adapter,
including input byte hashes, result SHA, and all explicit false authority/source/
execution flags. Tool errors set MCP `isError` and expose only sanitized existing
validation errors. A result is a proposal or schema validation, not permission
to execute, engineering review, source verification, technical design or issue.

The SDK receives strict prevalidated UTF-8 JSON lines through its injected stdin,
with 1 MiB raw frame, 32 nesting levels, no duplicate keys, nonfinite or
underflow numbers, and bounded message IDs. Invalid, unterminated or oversized
outer frames stop the session without reflecting input. Each process accepts at
most 64 incoming messages (including handshake/notifications), so reconnect for
another session. Tool argument byte limits remain those of the standalone
adapter. Output frames are limited to 1 MiB; a response close to the existing
result cap may require smaller input because MCP adds an escaped text wrapper.
Errors do not expose arbitrary values or SDK traceback. No server logging to
stdout except SDK protocol output. Host process isolation and resource policies
remain the host's responsibility.

## Actual compatibility check

Run the optional test in the separate environment:

```sh
PYTHONPATH=backend:backend/tests "$HOME/.venvs/edivetra-local-mcp/bin/python" -m pytest -q \
  scripts/tests_optional_mcp/test_local_agent_mcp.py
```

The actual subprocess handshake, tools list and all six calls compare each
canonical result exactly with the existing deterministic adapter. Test also
covers unknown read/execute, extra path arguments, bounded byte/Unicode input,
invalid literal commands, duplicate embedded JSON and malformed outer frames.
It uses only synthetic declarations in an empty temporary directory; no actual
native sources or derivatives are created. The dedicated test suite is outside the main backend collection; missing or wrong SDK is a hard failure in its separately triggered CI. The earlier JSON-RPC adapter remains unchanged.
