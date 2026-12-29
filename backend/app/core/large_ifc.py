"""Dedicated local-only large IFC service runtime, independent of normal app."""
import hashlib
import hmac
import ipaddress
import json
import os
import re
import sys
from pathlib import Path

from app.core.ifc_runtime import IFCWorkerError, _capture_worker, kernel_slot
from app.core.ifc_products import report_from_worker
from app.core.plan_compiler import valid_name

MIB = 1024**2
MAX_SOURCE = 96 * MIB
MAX_RESPONSE = 64 * MIB
MAX_WORKER_OUTPUT = 40 * MIB
WORKER_WALL = 45
UPLOAD_WALL = 120
TOKEN = re.compile(r"[A-Za-z0-9_-]{42}[AEIMQUYcgkosw048]\Z")
HOST = re.compile(r"(?:localhost|127\.0\.0\.1|\[::1\])(?::([0-9]{1,5}))?\Z", re.I)
SHA256 = re.compile(r"[0-9a-f]{64}\Z")


def _read(path):
    try:
        return Path(path).read_text().strip()
    except FileNotFoundError:
        return None


def _unescape_mount(value):
    return re.sub(r"\\([0-7]{3})", lambda m: chr(int(m.group(1), 8)), value)


def _visible_cgroup_paths():
    """Inspect visible controller mount root and all ancestors of our own group.

    An attestation still covers hidden ancestors or completely inaccessible mounts.
    Do not silently ignore malformed visible controller/membership metadata.
    """
    paths = {"memory": {Path("/sys/fs/cgroup"), Path("/sys/fs/cgroup/memory")},
             "cpu": {Path("/sys/fs/cgroup"), Path("/sys/fs/cgroup/cpu")}}
    groups = {}
    membership = Path("/proc/self/cgroup").read_text()
    for line in membership.splitlines():
        _, controllers, location = line.split(":", 2)
        for controller in controllers.split(","):
            groups[controller] = Path(location)
    for line in Path("/proc/self/mountinfo").read_text().splitlines():
        left, right = line.split(" - ", 1)
        fields, tail = left.split(), right.split()
        if tail[0] not in ("cgroup", "cgroup2"):
            continue
        root, mount = Path(_unescape_mount(fields[3])), Path(_unescape_mount(fields[4]))
        for controller in ("memory", "cpu"):
            member = groups.get("") if tail[0] == "cgroup2" else groups.get(controller)
            if tail[0] == "cgroup" and controller not in tail[2].split(","):
                continue
            if member is None:
                # Visible mount for a different membership is not our controller.
                continue
            try:
                relative = member.relative_to(root)
            except ValueError:
                # Namespace-root membership '/' may correspond to a deeper mount root.
                if member == Path("/"):
                    relative = Path(".")
                else:
                    raise
            if ".." in relative.parts or not mount.is_absolute():
                raise ValueError("Invalid cgroup membership")
            current = mount / relative
            if not current.is_dir():
                raise ValueError("Visible cgroup membership unavailable")
            while True:
                paths[controller].add(current)
                if current == mount:
                    break
                current = current.parent
    return paths


def capacity_check():
    """Host and visible cgroup minima; missing container metadata is not proof."""
    if os.name != "posix" or not sys.platform.startswith("linux"):
        return False
    try:
        memory = int(next(x.split()[1] for x in Path("/proc/meminfo").read_text().splitlines() if x.startswith("MemTotal:"))) * 1024
        cpus = len(os.sched_getaffinity(0))
        paths = _visible_cgroup_paths()
        for directory in paths["memory"]:
            for name in ("memory.max", "memory.limit_in_bytes"):
                value = _read(directory / name)
                if value is not None and value != "max":
                    memory = min(memory, int(value))
        for directory in paths["cpu"]:
            value = _read(directory / "cpu.max")
            if value is not None:
                quota, period = value.split()
                if int(period) <= 0:
                    return False
                if quota != "max":
                    cpus = min(cpus, int(quota) / int(period))
            quota, period = _read(directory / "cpu.cfs_quota_us"), _read(directory / "cpu.cfs_period_us")
            if quota is not None or period is not None:
                if quota is None or period is None or int(period) <= 0:
                    return False
                if int(quota) >= 0:
                    cpus = min(cpus, int(quota) / int(period))
                elif int(quota) != -1:
                    return False
    except (OSError, ValueError, AttributeError, IndexError, StopIteration, ZeroDivisionError):
        return False
    return memory >= 8 * 1024**3 and cpus >= 2


def load_token_digest():
    # An explicit operational attestation is required even on a detectable host:
    # the service cannot infer unseen container limits or number of replicas.
    if os.environ.get("ARCHITECT_LARGE_IFC_DEDICATED_HOST") != "8GiB-2CPU-single-worker":
        return None
    digest = os.environ.get("ARCHITECT_LARGE_IFC_TOKEN_SHA256", "")
    if not SHA256.fullmatch(digest) or not capacity_check():
        return None
    return digest


def authorized(scope, digest):
    if not isinstance(digest, str) or not SHA256.fullmatch(digest):
        return False
    try:
        peer = scope.get("client")
        if not peer or not ipaddress.ip_address(peer[0]).is_loopback:
            return False
        server = scope.get("server")
        if not server or (server[0].lower() != "localhost" and not ipaddress.ip_address(server[0]).is_loopback):
            return False
        headers = scope.get("headers", [])
        # Never treat forwarding headers as trusted identity, even when another
        # server has improperly rewritten scope.client from those headers.
        if scope.get("query_string") or any(k.lower() in (b"origin", b"forwarded", b"x-real-ip", b"via")
                or k.lower().startswith(b"x-forwarded-") for k, _ in headers):
            return False
        hosts = [v.decode("ascii") for k,v in headers if k.lower() == b"host"]
        if len(hosts) != 1 or not (match := HOST.fullmatch(hosts[0])):
            return False
        if match.group(1) and not 1 <= int(match.group(1)) <= 65535:
            return False
        values = [v for k, v in headers if k.lower() == b"authorization"]
        if len(values) != 1 or not values[0].startswith(b"Bearer "):
            return False
        token = values[0][7:].decode("ascii")
    except (ValueError, TypeError, AttributeError, IndexError, UnicodeError):
        return False
    return bool(TOKEN.fullmatch(token)) and hmac.compare_digest(hashlib.sha256(token.encode()).hexdigest(), digest)


def inspect_source(name, blob, cancel_event=None):
    if not valid_name(name) or not blob or len(blob) > MAX_SOURCE:
        raise ValueError("IFC STEP con nombre válido y hasta 96 MiB.")
    command = [sys.executable, "-E", "-s", "-B", str(Path(__file__).with_name("large_ifc_worker.py")),str(os.getpid())]
    try:
        with kernel_slot():
            raw = _capture_worker(command, blob, WORKER_WALL, MAX_WORKER_OUTPUT) if cancel_event is None else _capture_worker(command, blob, WORKER_WALL, MAX_WORKER_OUTPUT, cancel_event=cancel_event)
        payload = json.loads(raw)
        if not isinstance(payload, dict):
            raise IFCWorkerError("Invalid response")
    except (IFCWorkerError, UnicodeError, ValueError, RecursionError) as exc:
        raise ValueError("No se pudo extraer registro dentro de límites IFC grandes.") from exc
    return report_from_worker(name, blob, payload)
