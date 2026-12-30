# Edivetra local agent interface — experimental, read-only

This is an opt-in **local stdio JSON-RPC 2.0 request/reply subset**, protocol
`edivetra-local-agent-jsonrpc/v1`. It is **not MCP**, not a model, not a
network service, not a subprocess execution tool and not a background agent.
This standalone adapter requires no extra dependency. The separate optional
[official MCP SDK stdio adapter](LOCAL_AGENT_MCP.md) now wraps these same six
bounded functions in its own isolated environment; this custom protocol
remains independent and is not itself MCP.

Run from the repository with the existing backend Python environment:

```sh
python -B scripts/local_agent_jsonrpc.py
```

Send exactly one UTF-8 JSON request per newline on stdin. Receive one JSON
reply per line on stdout. Close stdin or stop the process when done. There is
no server, socket, endpoint, auto-start, state store or source directory.
The client must initialize each process before listing or calling tools.

```json
{"jsonrpc":"2.0","id":1,"method":"edivetra/initialize","params":{"protocol":"edivetra-local-agent-jsonrpc/v1"}}
{"jsonrpc":"2.0","id":2,"method":"edivetra/tools/list","params":{}}
{"jsonrpc":"2.0","id":3,"method":"edivetra/tools/call","params":{"name":"parse_controlled_change","arguments":{"commands":"MOVE ELE-001 DX 0.25 DY 0.5"}}}
```

Discovery returns an exact tool manifest with JSON Schema-shaped argument
contracts, input limits, the response schema identifier and read-only
limitations. The six allowed tools are:

| Tool | What existing code it invokes | What it does **not** do |
| --- | --- | --- |
| `parse_controlled_change` | `change_order.parse_controlled_language` | Interpret prose, locate IDs or approve changes |
| `preview_draft_contract` | `draft_contract.preview_spec` | Read a CAD/BIM source, emit drawings, design |
| `prepare_controlled_change` | `change_order.make_controlled_order` and `apply_order` | Execute the order or generate a derivative |
| `preview_declared_change_order` | `change_order.apply_order` | Execute, export, approve or submit |
| `validate_documentary_order` | `documentary_work_order.order_inputs` | Validate native contents, actual hashes, CSV links, gate/closure plans |
| `validate_native_drawing_order` | `drawing_production_work_order.order_inputs` | Read IFC/DXF, confirm storeys, stationery or generate geometry |

For example, `prepare_controlled_change` accepts exactly
`baseline_json` (the literal standalone draft contract JSON **text**, not a
filename), `revision`, `source_ref`, and `commands`. For
`preview_declared_change_order`, send `baseline_json` and `order_json` as
literal JSON strings. The validated proposed contract exists only in memory
and the local reply. The existing confirmation digest is a reproducible
integrity reference, **not** permission from the caller, operator or author.
Review it in the separate authorized workflow before any derivative action.

Declaration validation accepts an already explicit work order JSON text
instead of original files. It checks existing schemas and declared pins; no
original bytes, paths, payloads, native source entries or worker operations
are accepted by the adapter. A passing status
`declaration_schema_valid_sources_not_read` is not a verified source match,
a prepared execution plan or proof of closure. An existing `approved` field
remains a human declaration, not authentication by this tool. For actual
documentary composition, use the existing exact-source local composer with
explicit original selection and independent review rather than this
metadata-only interface.

## Bounds and transport boundary

- Maximum one request frame 1 MiB, one reply 1 MiB, 64 request frames per
  process, JSON depth 32. Literal contract 256 KiB, order 512 KiB, controlled
  commands 20,000 UTF-8 bytes, plus existing core geometry and operation caps.
  The outer escaped frame cap may limit combinations sooner. Oversize
  unterminated input ends the process; oversize output fails without partial
  results. These are local computational limits, not performance commitments.
- Exact method and argument keys only. No batch, notifications, arbitrary
  paths, path resolution, file upload, external URLs, credentials, arbitrary
  function imports, remote API, shell, plan execution or writes. Integer/string
  IDs are bounded. Duplicate keys, nonfinite numbers, numeric underflow,
  malformed UTF-8 and unknown methods/tools fail closed.
- The full input SHA/size (exact literal bytes) and self-digest of the result
  are returned for correlation, not a signature or authority. Source references
  stay literal strings; the process does not follow them. Only bounded
  caller-supplied declaration data and its deterministic preview go back to
  the same local client, not arbitrary data from a computer or service.
- Tool parameters are local declarations still requiring trustworthy human
  review; the adapter is not an authorization/security sandbox for hostile
  clients. Run only in a trusted local environment and do not expose its stdio
  over a network. No new service, background process or production feature
  flags. Package imports and the existing preview geometry runtime use the
  already installed application dependencies.
- Errors return fixed descriptions or a controlled-language line number;
  filesystem paths, native exception details and tracebacks are not emitted
  through the protocol. No automatic retries or subsequent tool invocations.

## Verification

```sh
PYTHONPATH=backend:backend/tests python -m pytest -q backend/tests/test_local_agent_jsonrpc.py
```

Tests invoke an actual subprocess from an empty temporary directory; perform
handshake, discover tools and prepare a synthetic change against the existing
code; verify declared source pins without files or worker calls; challenge
duplicate/deep/oversized/malformed requests, stale hashes, unsupported commands,
arbitrary path/write tools and zero/overflow/underflow values. No native artifact
or source approval is produced.
