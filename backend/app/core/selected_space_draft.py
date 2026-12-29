"""Explicitly selected authored-space documentary draft, local operator only."""
import hashlib
import json
import os
from pathlib import Path
import re
import sys

from app.core import large_specialty as draft, large_ifc
from app.core.ifc_runtime import IFCWorkerError, _capture_worker, kernel_slot

SCHEMA = "selected-space-draft-request/v1"
SHA = re.compile(r"[0-9a-f]{64}\Z")


def validate(config):
    if (not isinstance(config,dict) or set(config)!={"schema","worklist_sha256","spaces","geometry_config","confirm_partial_space_scope"}
        or config["schema"]!=SCHEMA or config["confirm_partial_space_scope"] is not True
        or not isinstance(config["worklist_sha256"],str) or not SHA.fullmatch(config["worklist_sha256"])):
        raise ValueError("Explicit partial space confirmation and exact worklist SHA required.")
    g=draft.validate_request(config["geometry_config"])
    if g["schema"]!=draft.SPACE_SCHEMA:
        raise ValueError("Explicit unique storey-space ancestry required.")
    rows=config["spaces"]
    if not isinstance(rows,list) or not 1<=len(rows)<=4:
        raise ValueError("Select 1–4 exact authored spaces.")
    for r in rows:
        if (not isinstance(r,dict) or set(r)!={"step_id","guid"} or type(r["step_id"]) is not int
                or not 0<r["step_id"]<=2147483647 or not isinstance(r["guid"],str) or not draft.GUID.fullmatch(r["guid"])):
            raise ValueError("Exact source space GUID/STEP required.")
    if len({r["guid"] for r in rows})!=len(rows) or len({r["step_id"] for r in rows})!=len(rows):
        raise ValueError("Duplicate selected space.")
    return config


def run(name, blob, claimed_sha, config, cancel_event=None):
    validate(config)
    if (not large_ifc.valid_name(name) or not isinstance(blob,bytes) or not 0<len(blob)<=draft.MAX_SOURCE
        or not isinstance(claimed_sha,str) or hashlib.sha256(blob).hexdigest()!=claimed_sha):
        raise ValueError("Exact bounded IFC source and SHA required.")
    options=json.dumps({"filename":name,"sha256":claimed_sha,"request":config},ensure_ascii=True,allow_nan=False,separators=(",",":"))
    if len(options)>draft.MAX_CONFIG:
        raise ValueError("Request exceeds bound.")
    cmd=[sys.executable,"-E","-s","-B",str(Path(__file__).with_name("selected_space_draft_worker.py")),str(os.getpid()),options]
    try:
        with kernel_slot():
            raw=_capture_worker(cmd,blob,draft.WORKER_WALL,draft.MAX_PACKAGE+1,cancel_event=cancel_event)
        # Dedicated writer returns a nonempty ordinary, uncommented ZIP.
        # Refuse truncated/invalid success framing without reparsing or
        # retaining an additional unpacked package in the operator process.
        if raw[:1]==b"Z" and len(raw)>23 and raw[1:5]==b"PK\x03\x04" and raw[-22:-18]==b"PK\x05\x06":
            return raw[1:]
        if raw[:1]==b"E":
            error=json.loads(raw[1:])
            if isinstance(error,dict) and isinstance(error.get("error"),str):
                raise ValueError(error["error"])
        raise IFCWorkerError("Unexpected selected-space worker result.")
    except (IFCWorkerError,UnicodeError,RecursionError,json.JSONDecodeError) as exc:
        raise ValueError("Bounded selected-space draft unavailable.") from exc
