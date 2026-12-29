"""Dedicated opt-in STEP product metadata worker. Not geometry or public API."""
import json
import ctypes
import os
import signal
import resource
import sys

from ifc_products_worker import ProductInputError, extract

MAX_BYTES = 96 * 1024**2
MAX_OUTPUT = 40 * 1024**2
# Conservative upper bound on all '#' characters (definitions and references,
# including text). This is not a STEP parser or exact entity count.
MAX_REFERENCE_MARKERS = 12_000_000


def require_live_parent():
    # Linux dedicated service only: the parser must not continue after its
    # supervising process/thread dies. Check the parent again after prctl to
    # close the fork/exec race. This supplements, not replaces, normal reap.
    if not sys.platform.startswith("linux") or len(sys.argv)!=2 or not sys.argv[1].isdigit():
        raise RuntimeError("Missing dedicated worker parent identity")
    expected=int(sys.argv[1])
    if expected<=1 or os.getppid()!=expected:
        raise RuntimeError("Worker parent changed")
    libc=ctypes.CDLL(None,use_errno=True)
    if libc.prctl(1,signal.SIGKILL,0,0,0)!=0 or os.getppid()!=expected:
        raise RuntimeError("Worker parent death guard unavailable")


def main():
    resource.setrlimit(resource.RLIMIT_CPU, (30, 30))
    resource.setrlimit(resource.RLIMIT_AS, (3 * 1024**3, 3 * 1024**3))
    import ifcopenshell
    raw = sys.stdin.buffer.read(MAX_BYTES + 1)
    if not raw or len(raw) > MAX_BYTES:
        raise ProductInputError("IFC vacío o supera 96 MiB.")
    if raw.count(b'#') > MAX_REFERENCE_MARKERS or b'\x00' in raw:
        raise ProductInputError("IFC excede el límite preliminar de referencias o contiene NUL.")
    source = raw.decode("utf-8-sig")
    if not source.lstrip().startswith("ISO-10303-21;") or not source.rstrip().endswith("END-ISO-10303-21;"):
        raise ProductInputError("Solo IFC STEP de texto.")
    del raw
    result = extract(ifcopenshell.file.from_string(source))
    payload = json.dumps(result, ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode()
    if len(payload) > MAX_OUTPUT:
        raise ProductInputError("Registro de productos supera el límite de salida.")
    sys.stdout.buffer.write(payload)


if __name__ == "__main__":
    try:
        require_live_parent()
    except Exception:
        # No untrusted bytes parsed without the dedicated Linux guard.
        sys.exit(70)
    try:
        main()
    except ProductInputError as exc:
        print(json.dumps({"error": str(exc)}, ensure_ascii=False))
    except Exception:
        print(json.dumps({"error": "IFC STEP inválido o extracción de productos no compatible."}))
