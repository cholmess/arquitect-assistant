"""Opt-in local, read-only Edivetra JSON-RPC stdio adapter (NOT MCP).

This module intentionally exposes no path, file, native source, network,
execution, approval or persistence method. It consumes only explicit bounded
declarations on stdin and returns deterministic review data on stdout.
"""
from __future__ import annotations

import hashlib
import json
import math
import re
from typing import BinaryIO

PROTOCOL = "edivetra-local-agent-jsonrpc/v1"
RESULT_SCHEMA = "edivetra-local-agent-tool-result/v1"
MAX_WIRE = 1024 * 1024
MAX_REPLY = 1024 * 1024
MAX_CONTRACT = 256 * 1024
MAX_ORDER = 512 * 1024
MAX_COMMANDS = 20_000
MAX_CALLS = 64
MAX_DEPTH = 32
ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,79}\Z", re.ASCII)
LINE = re.compile(r"^Línea ([1-9][0-9]{0,4}):")
FLAGS = {
    "source_files_read": False,
    "native_sources_verified": False,
    "derivatives_written": False,
    "professional_approval_verified": False,
    "execution_performed": False,
    "submission_performed": False,
}
LIMITS = [
    "Only caller-supplied literal JSON and controlled commands are processed.",
    "Source hashes, references, decisions and any approval fields are declarations, not authenticated authority or source verification.",
    "A review proposal or valid declaration is not a plan confirmation, permission to execute, engineering decision or approval.",
    "No source files, filesystem paths, network, workflow execution, derivative generation or persistence are exposed.",
]


class InvalidDeclaration(ValueError):
    """Safe adapter-defined validation error (no arbitrary input echo)."""


class ProtocolFailure(Exception):
    def __init__(self, code, message, detail=None):
        self.code, self.message, self.detail = code, message, detail
        super().__init__(message)


def _require(ok, message):
    if not ok:
        raise InvalidDeclaration(message)


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")


def ident(raw: bytes):
    return {"bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest()}


def _pairs(pairs):
    result = {}
    for k, v in pairs:
        _require(k not in result, "Duplicate JSON member.")
        result[k] = v
    return result


def _float(token):
    value = float(token)
    mantissa = token.lower().split("e")[0]
    _require(math.isfinite(value) and not (value == 0 and re.search("[1-9]", mantissa)), "Nonfinite or underflowing number.")
    return value


def _integer(token):
    _require(len(token) <= 16, "Integer outside transport bounds.")
    return int(token)


def _constant(_):
    raise InvalidDeclaration("Nonfinite JSON constant.")


def decode(raw: bytes, cap: int):
    _require(type(raw) is bytes and 0 < len(raw) <= cap, "JSON outside byte bounds.")
    text = raw.decode("utf-8", "strict")
    depth = 0
    quoted = escaped = False
    for ch in text:
        if quoted:
            if escaped:
                escaped = False
            elif ch == "\\":
                escaped = True
            elif ch == '"':
                quoted = False
        elif ch == '"':
            quoted = True
        elif ch in "[{":
            depth += 1
            _require(depth <= MAX_DEPTH, "JSON nesting exceeds limit.")
        elif ch in "]}":
            depth -= 1
            _require(depth >= 0, "Malformed JSON.")
    _require(depth == 0 and not quoted, "Malformed JSON.")
    value = json.loads(text, object_pairs_hook=_pairs, parse_float=_float, parse_int=_integer, parse_constant=_constant)
    canonical(value)  # Reject unpaired surrogate escapes, including keys.
    return value


def _exact(o, keys):
    return type(o) is dict and o.keys() == set(keys)


def _string(s, cap, field):
    _require(type(s) is str, f"{field}: expected text.")
    raw = s.encode("utf-8", "strict")
    _require(0 < len(raw) <= cap, f"{field}: exceeds byte bounds or is empty.")
    return raw


def _json_argument(args, field, limit):
    raw = _string(args[field], limit, field)
    return raw, decode(raw, limit)


def _schema(fields):
    return {
        "type": "object", "additionalProperties": False, "required": list(fields),
        "properties": {k: {"type": "string", "minLength": 1, "maxLength": cap} for k, cap in fields.items()},
    }


# Exact schema manifest and implementation dispatch are deliberately closed,
# with no dynamic method/module imports based on user-supplied strings.
_TOOLS = {
    "parse_controlled_change": (
        "Parse bounded explicit Spanish/English controlled drafting commands. Syntax only; no baseline, inferred action or permission.",
        {"commands": MAX_COMMANDS},
    ),
    "preview_draft_contract": (
        "Preview a supplied standalone draft-contract/v1 declaration via existing deterministic geometry/extent validation. No source or derivative file.",
        {"contract_json": MAX_CONTRACT},
    ),
    "prepare_controlled_change": (
        "Interpret explicit commands against an exact supplied draft baseline, create an existing draft-change-order/v1, and return its validated proposed-copy review. No export.",
        {"baseline_json": MAX_CONTRACT, "revision": 48, "source_ref": 480, "commands": MAX_COMMANDS},
    ),
    "preview_declared_change_order": (
        "Validate an exact supplied structured draft-change-order/v1 against its declared baseline and return existing proposed-copy review. No export.",
        {"baseline_json": MAX_CONTRACT, "order_json": MAX_ORDER},
    ),
    "validate_documentary_order": (
        "Validate a supplied documentary-work-order/v1 declaration and source pin/config schemas only. No source files or links are read; no plan or authorization.",
        {"order_json": MAX_ORDER},
    ),
    "validate_native_drawing_order": (
        "Validate a supplied drawing-production-work-order/v1 declaration, declared input pins, level and sheet schema only. No source, titleblock or geometry worker.",
        {"order_json": MAX_ORDER},
    ),
}


def capabilities():
    return {
        "protocol": PROTOCOL,
        "transport": "local_stdio_jsonrpc_2_0_request_reply_subset",
        "mcp": False,
        "max_request_bytes": MAX_WIRE,
        "max_response_bytes": MAX_REPLY,
        "max_requests_per_process": MAX_CALLS,
        "max_json_depth": MAX_DEPTH,
        "methods": ["edivetra/initialize", "edivetra/tools/list", "edivetra/tools/call"],
        "tools": [
            {"name": name, "description": description, "input_schema": _schema(fields), "read_only": True,
             "output_schema": RESULT_SCHEMA}
            for name, (description, fields) in _TOOLS.items()
        ],
        "limitations": list(LIMITS),
    }


def _commands(text):
    # Preserve physical commands and refuse control separators, ambiguous
    # spreadsheet/locale encodings and nonfinite numeric overflow. The actual
    # grammar is the existing deterministic controlled-language interpreter.
    from app.core import change_order, draft_contract

    raw = _string(text, MAX_COMMANDS, "commands")
    _require(not re.search(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f\u0085\u2028\u2029]", text)
             and "\r" not in text.replace("\r\n", ""), "Unsupported command line separator/control.")
    actions = change_order.parse_controlled_language(text)
    physical = text.splitlines()
    for row in actions:
        if row["action"] in ("translate", "set_rotation", "set_thickness", "replace_path"):
            # The existing grammar already proved token positions. Inspect
            # only its explicit numeric operands, never IDs or label text.
            operands = physical[row["line"] - 1].strip().split(maxsplit=2)[2]
            for token in re.findall(change_order.DEC, operands):
                _float(token)

        draft_contract.key(row["id"])
        if row["action"] == "translate":
            _require(all(draft_contract.number(row[k]) for k in ("dx", "dy"))
                     and (row["dx"] != 0 or row["dy"] != 0), "Invalid explicit translation.")
        elif row["action"] == "set_rotation":
            _require(draft_contract.number(row["rotation_deg"]) and abs(row["rotation_deg"]) <= 360, "Invalid explicit rotation.")
        elif row["action"] == "set_thickness":
            _require(draft_contract.number(row["thickness"]) and 0 < row["thickness"] <= 5, "Invalid explicit thickness.")
        elif row["action"] == "set_text":
            draft_contract.text(row["text"])
        elif row["action"] == "replace_path":
            draft_contract.points(row["points"])
        else:
            _require(row["action"] == "remove", "Unknown controlled action.")
    return raw, actions


def _tool(name, args):
    if name not in _TOOLS:
        raise ProtocolFailure(-32602, "Unknown tool.", {"code": "unknown_tool"})
    _, fields = _TOOLS[name]
    _require(_exact(args, fields), "Arguments must match the exact tool schema.")
    for k, cap in fields.items():
        _string(args[k], cap, k)

    identities = {}
    if name == "parse_controlled_change":
        raw, actions = _commands(args["commands"])
        identities["commands"] = ident(raw)
        data = {"status": "literal_commands_parsed_not_validated_against_baseline", "actions": actions}
    elif name == "preview_draft_contract":
        from app.core.draft_contract import preview_spec
        raw, draft = _json_argument(args, "contract_json", MAX_CONTRACT)
        identities["contract_json"] = ident(raw)
        data = preview_spec(draft)
    elif name in ("prepare_controlled_change", "preview_declared_change_order"):
        from app.core import change_order, draft_contract
        raw, baseline = _json_argument(args, "baseline_json", MAX_CONTRACT)
        identities["baseline_json"] = ident(raw)
        if name == "prepare_controlled_change":
            cmd_raw, _ = _commands(args["commands"])
            draft_contract.key(args["revision"])
            draft_contract.text(args["source_ref"])
            identities["commands"] = ident(cmd_raw)
            identities["revision"] = ident(args["revision"].encode("utf-8"))
            identities["source_ref"] = ident(args["source_ref"].encode("utf-8"))
            order = change_order.make_controlled_order(baseline, args["revision"], args["source_ref"], args["commands"])
        else:
            order_raw, order = _json_argument(args, "order_json", MAX_ORDER)
            identities["order_json"] = ident(order_raw)
        # Existing routine only constructs a proposed in-memory copy. The
        # returned confirmation digest is an integrity reference, no consent.
        data = change_order.apply_order(baseline, order)
    else:
        raw, _ = _json_argument(args, "order_json", MAX_ORDER)
        identities["order_json"] = ident(raw)
        if name == "validate_documentary_order":
            from app.core import documentary_work_order as work
            order, pins = work.order_inputs(raw)
            roles = sorted({r for change in order["contract"]["changes"] for r in change["required_roles"]})
            data = {"status": "declaration_schema_valid_sources_not_read",
                    "declared_source_count": len(pins),
                    "declared_source_bytes": sum(p["bytes"] for p in pins),
                    "declared_change_count": len(order["contract"]["changes"]),
                    "required_roles": roles,
                    "manual_obligation_count": len(order["manual_obligations"]),
                    "next_required_action": "separate_local_exact_source_plan_and_human_review"}
        else:
            from app.core import drawing_production_work_order as work
            order, pins = work.order_inputs(raw)
            data = {"status": "declaration_schema_valid_sources_not_read",
                    "declared_source_count": len(pins),
                    "declared_source_bytes": sum(p["bytes"] for p in pins),
                    "declared_ifc_count": len(order["sources"]),
                    "declared_level_count": len(order["compiler_manifest"]["levels"]),
                    "declared_sheet_count": len(order["compiler_manifest"]["sheet_profile"]["sheets"]),
                    "next_required_action": "separate_local_exact_source_plan_and_human_review"}
    result = {"schema": RESULT_SCHEMA, "tool": name, "inputs": identities, "data": data,
              **FLAGS, "limitations": list(LIMITS)}
    result["result_sha256"] = ident(canonical(result))["sha256"]
    return result


def _reply(request_id, *, result=None, failure=None):
    value = {"jsonrpc": "2.0", "id": request_id}
    if failure is None:
        value["result"] = result
    else:
        value["error"] = {"code": failure.code, "message": failure.message}
        if failure.detail is not None:
            value["error"]["data"] = failure.detail
    raw = canonical(value)
    if len(raw) > MAX_REPLY:
        return canonical({"jsonrpc": "2.0", "id": request_id, "error": {
            "code": -32001, "message": "Response exceeds local limit.",
            "data": {"code": "response_too_large"}}})
    return raw


def _valid_id(request_id):
    return (type(request_id) is int and 0 <= request_id <= 2_147_483_647
            or type(request_id) is str and ID.fullmatch(request_id) is not None)


def dispatch(raw: bytes, initialized: bool):
    """Single-call protocol subset. Returns (bounded reply bytes, handshake state)."""
    request_id = None
    try:
        try:
            req = decode(raw, MAX_WIRE)
        except (ValueError, UnicodeError, RecursionError, OverflowError):
            raise ProtocolFailure(-32700, "Malformed or out-of-bounds JSON.")
        if (_exact(req, ("jsonrpc", "id", "method", "params")) and req["jsonrpc"] == "2.0"
                and _valid_id(req["id"]) and type(req["method"]) is str):
            request_id = req["id"]
        else:
            raise ProtocolFailure(-32600, "Invalid request.")
        method, params = req["method"], req["params"]
        if method == "edivetra/initialize":
            if not _exact(params, ("protocol",)) or params["protocol"] != PROTOCOL:
                raise ProtocolFailure(-32602, "Unsupported protocol.")
            return _reply(request_id, result={"protocol": PROTOCOL, "mcp": False, "read_only": True}), True
        if method not in ("edivetra/tools/list", "edivetra/tools/call"):
            raise ProtocolFailure(-32601, "Method not available.")
        if not initialized:
            raise ProtocolFailure(-32000, "Initialize the local protocol first.")
        if method == "edivetra/tools/list":
            _require(_exact(params, ()), "Tool listing takes an empty object.")
            return _reply(request_id, result=capabilities()), initialized
        _require(_exact(params, ("name", "arguments")) and type(params["name"]) is str and type(params["arguments"]) is dict,
                 "Tool call requires name and arguments.")
        return _reply(request_id, result=_tool(params["name"], params["arguments"])), initialized
    except ProtocolFailure as exc:
        return _reply(request_id, failure=exc), initialized
    except InvalidDeclaration as exc:
        # Adapter-defined messages are fixed; never echo source values.
        return _reply(request_id, failure=ProtocolFailure(-32602, str(exc), {"code": "invalid_declaration"})), initialized
    except (ValueError, KeyError, TypeError, OverflowError, UnicodeError, RecursionError) as exc:
        # Existing core errors may contain caller text or native library detail.
        # Expose only a bounded controlled-language line number, never that text.
        detail = {"code": "existing_validation_rejected"}
        match = LINE.match(str(exc))
        if match:
            detail["line"] = int(match[1])
        return _reply(request_id, failure=ProtocolFailure(-32602, "Existing deterministic validator rejected the declaration.", detail)), initialized
    except Exception:
        return _reply(request_id, failure=ProtocolFailure(-32603, "Local tool unavailable or unexpected failure.")), initialized


def serve(stdin: BinaryIO, stdout: BinaryIO):
    """No listener/socket or background work. A bounded explicit stdio session."""
    initialized = False
    for _ in range(MAX_CALLS):
        line = stdin.readline(MAX_WIRE + 2)
        if not line:
            return
        if not line.endswith(b"\n") or len(line) - 1 > MAX_WIRE:
            # Do not drain a hostile endless/oversize line. End this process.
            stdout.write(_reply(None, failure=ProtocolFailure(-32700, "Oversize or unterminated request frame.")) + b"\n")
            stdout.flush()
            return
        reply, initialized = dispatch(line[:-1], initialized)
        stdout.write(reply + b"\n")
        stdout.flush()
