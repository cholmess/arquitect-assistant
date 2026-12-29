"""Local, metadata-only source evidence before a specialty draft; no room inference."""
import hashlib
import json
import os
from pathlib import Path
import sys

from app.core import large_specialty as specialty, large_ifc
from app.core.cad_revision import proposal_id
from app.core.ifc_runtime import IFCWorkerError, _capture_worker, kernel_slot

MAX_REPORT = 2 * large_ifc.MIB
SCHEMA = "ifc-space-membership-worklist/v1"


def read(name, blob, claimed_sha):
    if (not large_ifc.valid_name(name) or not isinstance(blob, bytes)
            or not 0 < len(blob) <= specialty.MAX_SOURCE
            or not isinstance(claimed_sha, str) or hashlib.sha256(blob).hexdigest() != claimed_sha):
        raise ValueError("Exact bounded IFC source and SHA-256 required.")
    options = json.dumps({"filename": name, "sha256": claimed_sha}, ensure_ascii=True)
    cmd = [sys.executable, "-E", "-s", "-B", str(Path(__file__).with_name("space_membership_worker.py")),
           str(os.getpid()), options]
    try:
        with kernel_slot():
            result = _capture_worker(cmd, blob, 50, MAX_REPORT + 1)
        data = json.loads(result[1:])
        if result[:1] == b"E" and isinstance(data, dict) and isinstance(data.get("error"), str):
            raise ValueError(data["error"])
        if (result[:1] != b"J" or data.get("schema") != SCHEMA
                or data.get("source") != {"filename": name, "sha256": claimed_sha}
                or data.get("worklist_sha256") != proposal_id({k:v for k,v in data.items() if k != "worklist_sha256"})):
            raise ValueError("Unexpected worklist output.")
        return data
    except (IFCWorkerError, UnicodeError, RecursionError, json.JSONDecodeError, AttributeError) as exc:
        raise ValueError("Bounded source worklist unavailable.") from exc
