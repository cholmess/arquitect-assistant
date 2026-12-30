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

## Synthetic client walkthrough: explicit change → replay → manual handoff

The optional environment includes a reproducible client demonstration, not an
LLM or autonomous operator. Its only baseline is a public fictional wall `A-1`
and polyline `E-1`. Supply your explicit controlled example command:

```sh
"$HOME/.venvs/edivetra-local-mcp/bin/python" -B scripts/demo_local_agent_mcp.py \
  --commands 'MOVE E-1 DX 0.25 DY 0.5' --revision B
```

The client discovers the exact six MCP tools, parses the explicit command,
previews the literal synthetic baseline, and obtains the existing proposed
change order. It then launches a **second fresh local SDK server** to validate
the exact baseline and order JSON again using the existing deterministic
validator. This is independent process replay, not an independent engineering
validation or model-generated design. It compares the exact result, source
input hashes, false authority flags and self-digests. It neither creates nor
exports drawings and takes no arbitrary file input. Invalid commands produce
no stdout handoff. The successful stdout object contains the proposed review,
exact `handoff.baseline_json` and `handoff.order_json` strings, byte/SHA pins,
and `manual_review_required: true`. No files are written automatically.

For a separate, expressly chosen manual review you can redirect the **synthetic
stdout** to a new file, inspect it, and save the two exact JSON strings as
`baseline.json` and `order.json` (not JSON-quoted strings, and no added newline).
For example after your explicit decision to retain the demonstration:

```sh
# User chooses the destination/current directory; these refuse overwrite.
set -o noclobber
"$HOME/.venvs/edivetra-local-mcp/bin/python" -B scripts/demo_local_agent_mcp.py \
  --commands 'MOVE E-1 DX 0.25 DY 0.5' --revision B > demo-handoff.json
python -c 'import json,sys; p=json.load(open(sys.argv[1])); sys.stdout.write(p["handoff"]["baseline_json"])' demo-handoff.json > baseline.json
python -c 'import json,sys; p=json.load(open(sys.argv[1])); sys.stdout.write(p["handoff"]["order_json"])' demo-handoff.json > order.json
```

In the existing browser **Orden de cambio documental**, select the current
`baseline.json` through **Contrato base JSON**, then choose **Importar orden JSON
(solo revisión)** and select `order.json`. The explicit read checkbox and **Revisar
orden JSON exacta** action are required. Optionally paste the exact SHA-256 values
from the handoff's `baseline_raw` and `order_raw` records before clicking.
The browser reads raw UTF-8 bytes, checks these optional pins, then sends both
selected originals with their computed hashes to the separate
`/api/v1/plan-compiler/order/import-preview` route. The route strictly checks
both raw JSON records, including duplicate keys and bounds, and reapplies the
controlled structured order to the current semantic baseline. It returns an
exact raw pair-bound review; the browser rejects stale or changed selections
and wrong result pins. The initial imported review offers no automatic export or confirmation. A
separate explicit choice **Elegir generación de copia nativa revisada** then
reveals an unchecked human confirmation, followed by **Generar delta nativo
verificado**. This second operation re-reads the exact raw pair, reproduces the
exact raw preview digest and semantic confirmation SHA, and independently
replays the changed-sheet native output inside the bounded CAD worker. Only
changed/new sheets are provided, not an assembled or complete issue; retained
sheets remain declarations, removed sheets need review and are not deleted.
The result is a bounded stored ZIP with an exact independent receipt; the
browser checks source/preview bindings, scope, ZIP members/CRC and byte hashes
before separate user-chosen downloads of the ZIP and receipt. Neither action
asserts professional approval, source authorship, technical design or submission.
The existing controlled-instruction workflow remains separate. The generated exact receipt JSON is supported by the project's
**Inspeccionar recibo JSON** workflow. Keep the receipt, ZIP, baseline, order and
preview in the authorized local folder. Return to the intended project, choose
the correct requirement and revision, inspect the receipt and explicitly select
**Declaro que este recibo corresponde al proyecto, requisito y revisión elegidos**
for that exact destination, then **Adjuntar como recibido**. The receipt does not embed a project revision or
prove this association; the project retains only file metadata and raw SHA.
No ZIP or source is reread by the receipt inspector, and no applicability,
review, approval or submission is recorded automatically.
The source reference and hash do not authenticate a professional or confer approval.

For an explicit manual API review instead, the existing trusted local application
supports the same strict raw-file preview route:

```sh
curl --fail-with-body --form 'baseline=@baseline.json;type=application/json' \
  --form 'order_file=@order.json;type=application/json' \
  --form "baseline_sha256=$(sha256sum baseline.json | cut -d' ' -f1)" \
  --form "order_sha256=$(sha256sum order.json | cut -d' ' -f1)" \
  http://127.0.0.1:8000/api/v1/plan-compiler/order/import-preview
```

Use your actual local application port; never send private data to another
host. The API computes a fresh proposed review and does not export a drawing.
Compare its nested `review.confirmation_sha256`, baseline, evidence and proposed contract to
the handoff. This client never calls that API, writes a derivative,
or transfers approval. The demonstration is deliberately not a production
source-ingestion or agent execution service.
