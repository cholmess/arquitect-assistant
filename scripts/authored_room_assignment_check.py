#!/usr/bin/env python3
"""Explicit local-only authored room witness. Prints JSON; writes no files."""
import argparse
import sys
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"backend"))
from app.core import authored_room_assignment_check as check, drawing_production_work_order as work


def bounded(path,cap):
    with path.open("rb") as f:
        raw=f.read(cap+1)
    if not 0<len(raw)<=cap:
        raise ValueError("Explicit input is empty or exceeds the bounded local limit.")
    return raw


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--declaration",type=Path,required=True)
    p.add_argument("--architecture",type=Path,required=True)
    p.add_argument("--specialty",type=Path,required=True)
    args=p.parse_args(argv)
    try:
        raw=bounded(args.declaration,check.MAX_DECLARATION)
        declared=check.decode_declaration(raw)["sources"]
        paths={role:getattr(args,role) for role in check.ROLES}
        if any(paths[r].name!=declared[r]["name"] for r in check.ROLES):
            raise ValueError("Explicit source basename must match declaration exactly.")
        files={paths[r].name:bounded(paths[r],declared[r]["bytes"]) for r in check.ROLES}
        report=check.check(raw,files)
        sys.stdout.buffer.write(work.canonical(report)+b"\n")
        return 0
    except (OSError,ValueError) as exc:
        print(str(exc),file=sys.stderr)
        return 1


if __name__=="__main__":
    raise SystemExit(main())
