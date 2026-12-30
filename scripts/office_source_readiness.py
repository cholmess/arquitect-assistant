"""Local, explicit, read-only source packet readiness. No eligibility or approval claim."""
import argparse
import os
from pathlib import Path
import resource
import stat
import sys

from drawing_production_work_order import captured, destination, open_directory, publish, signature
from drawing_order_composer import read_file, FLAGS

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
from app.core.office_source_readiness import MAX_MANIFEST, MAX_TOTAL, cap, manifest, observe, assemble


def capture_sources(directory, entries, op):
    """Capture only authorized named regular files; reject packet races, links and aggregate overflow."""
    fd = open_directory(directory, op.require)
    observations, files, states = {}, {}, {}
    try:
        for e in entries:
            name = e["name"]
            if not e["permission_declared"]:
                states[name] = ("permission_pending", "Declara autorización del titular antes de leer la fuente.", None)
                continue
            try:
                st = os.stat(name, dir_fd=fd, follow_symlinks=False)
            except FileNotFoundError:
                states[name] = ("missing_source", "Solicita el original exacto declarado.", None)
                continue
            except PermissionError:
                states[name] = ("source_unreadable", "Acceso local no disponible.", None)
                continue
            if not stat.S_ISREG(st.st_mode) or st.st_nlink != 1:
                states[name] = ("source_unreadable", "Archivo regular único requerido; no se siguen enlaces.", None)
                continue
            if not 0 < st.st_size <= cap(e):
                states[name] = ("size_blocked", "Fuente vacía o fuera del límite actual de este alcance.", st.st_size)
                continue
            observations[name] = signature(st)
        op.require(sum(s[2] for s in observations.values()) <= MAX_TOTAL, "Paquete supera 32 MiB de lectura total.")
        op.require(len({s[:2] for s in observations.values()}) == len(observations), "Fuentes ambiguas por identidad local.")
        for name, sig in observations.items():
            try:
                source_fd = os.open(name, FLAGS, dir_fd=fd)
            except PermissionError:
                states[name] = ("source_unreadable", "Acceso local no disponible.", None)
                continue
            # Pin the already-reviewed inode and metadata before reading a
            # single byte. captured() independently verifies the open inode
            # throughout its read, but cannot know our earlier packet stat.
            try:
                opened = os.fstat(source_fd)
                op.require(stat.S_ISREG(opened.st_mode) and opened.st_nlink == 1
                           and signature(opened) == sig, "Fuente cambió antes de lectura.")
            except BaseException:
                os.close(source_fd)
                raise
            data, inode = captured(source_fd, lambda: os.stat(name, dir_fd=fd, follow_symlinks=False), sig[2], op.require)
            op.require(inode == sig[:2], "Fuente cambió durante lectura.")
            files[name] = data
        for name, sig in observations.items():
            op.require(signature(os.stat(name, dir_fd=fd, follow_symlinks=False)) == sig, "Fuente cambió durante lectura.")
        current = open_directory(directory, op.require)
        try:
            a, b = os.fstat(fd), os.fstat(current)
            op.require((a.st_dev, a.st_ino) == (b.st_dev, b.st_ino), "Directorio cambió durante lectura.")
        finally:
            os.close(current)
        return files, states
    finally:
        os.close(fd)


def report(raw, directory, op):
    m = manifest(raw, op)
    files, states = capture_sources(directory, m["sources"], op)
    return assemble(raw, m, files, states, op)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("manifest", type=Path)
    p.add_argument("source_dir", type=Path)
    p.add_argument("--output", required=True, type=Path)
    a = p.parse_args()
    if not sys.platform.startswith("linux"):
        p.error("Operador Linux local requerido.")
    resource.setrlimit(resource.RLIMIT_AS, (3 * 1024**3, 3 * 1024**3))
    resource.setrlimit(resource.RLIMIT_CPU, (90, 90))
    os.environ["OPENBLAS_NUM_THREADS"] = "1"
    os.environ["OMP_NUM_THREADS"] = "1"
    sys.path.insert(0, str(ROOT / "backend"))
    from app.core import documentary_work_order as op
    fd = None
    try:
        fd = destination(a.output, op.require)
        data = report(read_file(a.manifest, MAX_MANIFEST, op.require), a.source_dir, op)
        publish(a.output, fd, data, op.require)
        print("Diagnóstico de fuentes local; no determina elegibilidad ni aprobación.")
        return 0
    except (ValueError, TypeError, KeyError, AttributeError, UnicodeError, OSError, RecursionError):
        p.exit(1, "Manifiesto, paquete o salida rechazado; revisa límites y rutas locales.\n")
    finally:
        if fd is not None:
            os.close(fd)


if __name__ == "__main__":
    sys.exit(main())
