"""Explicit local receipt-only comparison; stdout JSON, no input writes."""
import argparse
import os
import stat
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
from app.core import declared_link_witness as op


def read(path, cap):
    flags = os.O_RDONLY | os.O_NONBLOCK | os.O_CLOEXEC | os.O_NOFOLLOW
    with os.fdopen(os.open(path, flags), "rb") as f:
        before = os.fstat(f.fileno())
        signature = lambda s: (s.st_dev, s.st_ino, s.st_size, s.st_mtime_ns, s.st_ctime_ns)
        op.require(stat.S_ISREG(before.st_mode) and 0 < before.st_size <= cap, "Bounded regular file required.")
        raw = f.read(cap + 1)
        op.require(len(raw) == before.st_size and signature(before) == signature(os.fstat(f.fileno()))
                   == signature(path.lstat()), "Input changed during reading.")
        return raw


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("closure_receipt", type=Path)
    p.add_argument("current_native_receipt", type=Path)
    p.add_argument("request", type=Path)
    p.add_argument("--prior-native-receipt", type=Path)
    a = p.parse_args()
    try:
        raw = op.compare(read(a.closure_receipt, op.ledger.MAX_JSON),
                         read(a.current_native_receipt, op.native.MAX_RECEIPT),
                         read(a.request, op.MAX_REQUEST),
                         read(a.prior_native_receipt, op.native.MAX_RECEIPT) if a.prior_native_receipt else None)
        sys.stdout.buffer.write(raw)
    except (ValueError, OSError) as exc:
        p.exit(1, "Rejected receipt comparison: " + str(exc)[:200] + "\n")


if __name__ == "__main__":
    main()
