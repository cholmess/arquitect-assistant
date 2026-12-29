"""Export received-only, exact-source IFC space membership JSON locally."""
import argparse
import hashlib
import os
from pathlib import Path
import stat
import sys

ROOT = Path(__file__).resolve().parents[1]

def read_regular_source(path, max_bytes):
    # Opening an untrusted FIFO normally blocks before fstat can reject it.
    # No source symlink following; exact SHA checked by the caller and worker.
    fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW)
    with os.fdopen(fd, "rb") as f:
        info = os.fstat(f.fileno())
        if not stat.S_ISREG(info.st_mode) or not 0 < info.st_size <= max_bytes:
            raise ValueError("Bounded regular source required.")
        blob = f.read(max_bytes+1)
        if len(blob) != info.st_size:
            raise ValueError("Exact source size differs.")
        return blob


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("--source-sha256", required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if not sys.platform.startswith("linux"):
        parser.error("Local Linux worker limits required.")
    sys.path.insert(0, str(ROOT/"backend"))
    from app.core.space_membership_worklist import read
    from app.core.large_specialty import MAX_SOURCE
    from app.core.large_specialty_compare import canonical
    try:
        blob = read_regular_source(args.source, MAX_SOURCE)
        if hashlib.sha256(blob).hexdigest() != args.source_sha256:
            raise ValueError("Exact source SHA differs.")
        report = read(args.source.name, blob, args.source_sha256)
        payload = canonical(report)
        fd = os.open(args.output, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
        with os.fdopen(fd, "wb") as f:
            f.write(payload)
            f.flush()
            os.fsync(f.fileno())
    except (ValueError, OSError) as exc:
        parser.exit(1, "Worklist refused: "+str(exc)[:220]+"\n")
    print("Authored membership metadata, not room assignment, geometry or approval.")
    return 0

if __name__ == "__main__":
    sys.exit(main())
