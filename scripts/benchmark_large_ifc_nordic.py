"""Read-only authorized public BIM4LCA holdout. No IFC or report bytes saved.

Requires network to the Nordic Innovation archive host and only one process.
Fetches and verifies two exact compressed ZIP members by Range, never the
whole 1.58 GB archive. Source: https://www.nordicsustainableconstruction.com/knowledge/2024/august/bim4lca-files
CC BY-SA 4.0; Nordic Innovation / original Huvila Oy-led team, VTT, Gravicon, Granlund.
"""
import asyncio
import hashlib
import json
import os
import secrets
import resource
import struct
import sys
import threading
import time
import urllib.request
import zlib
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
from large_ifc_main import create_app
from app.core import large_ifc, ifc_runtime

URL = "https://www.nordicsustainableconstruction.com/Media/638593249820446520/ARCH.zip"
ETAG = '"1dd634f5ecf660a"'
ARCHIVE = 1579459850
MEMBERS = [
    ("permit.ifc", 778084131, 18395242, 82294444, 0x6c1367d4, "bc3bd3366a3c413ce74840300a590f59102b740118ef37898e906253b6b7c08d"),
    ("as-built.ifc", 751881916, 18850874, 83761311, 0x36e8396f, "b2f530eba8b4424c4542b98e9a2c7bbcc726367f21b2740f3074e4a6ce917382"),
]


def get_range(start, size):
    end = start + size - 1
    req = urllib.request.Request(URL, headers={"Range": f"bytes={start}-{end}", "Accept-Encoding": "identity", "If-Match": ETAG})
    with urllib.request.urlopen(req, timeout=25) as response:
        if response.status != 206 or response.headers.get("Content-Range") != f"bytes {start}-{end}/{ARCHIVE}" or response.headers.get("ETag") != ETAG:
            raise RuntimeError("Expected exact authorized archive range and version")
        data = response.read(size + 1)
        if len(data) != size:
            raise RuntimeError("Truncated or oversized range")
        return data


def read_member(member):
    _, offset, compressed, expected, crc, digest = member
    local = get_range(offset, 30)
    if local[:4] != b"PK\x03\x04":
        raise RuntimeError("Wrong ZIP local header")
    nl, xl = struct.unpack_from("<2H", local, 26)
    stream = get_range(offset + 30 + nl + xl, compressed)
    decoder = zlib.decompressobj(-15)
    data = decoder.decompress(stream, expected + 1)
    if not decoder.eof or decoder.unused_data or decoder.unconsumed_tail or len(data) != expected or zlib.crc32(data) != crc or hashlib.sha256(data).hexdigest() != digest:
        raise RuntimeError("Source member integrity mismatch")
    return data


def children(pid):
    out = set()
    try:
        paths = list(Path(f"/proc/{pid}/task").glob("*/children"))
    except OSError:
        return out
    for p in paths:
        try:
            out.update(int(x) for x in p.read_text().split())
        except (OSError, ValueError):
            pass
    return out


def rss(pid):
    try:
        return int(next(x.split()[1] for x in Path(f"/proc/{pid}/status").read_text().splitlines() if x.startswith("VmRSS:")))
    except (OSError, ValueError, StopIteration):
        return 0


def descendants(pid):
    seen = set()
    todo = list(children(pid))
    while todo:
        p = todo.pop()
        if p not in seen:
            seen.add(p)
            todo.extend(children(p))
    return seen


async def main():
    if not large_ifc.capacity_check():
        raise RuntimeError("Host capacity check failed; do not run")
    token = secrets.token_urlsafe(32)
    digest = hashlib.sha256(token.encode()).hexdigest()
    app = create_app(digest)
    pid = os.getpid()
    stopped = threading.Event()
    peaks = {"api_rss_kib": 0, "children_rss_kib": 0, "combined_rss_kib": 0, "simultaneous_children": 0}
    seen = set()
    tracked = {}
    lock = threading.Lock()
    real_popen = ifc_runtime.subprocess.Popen
    # Some sandbox /proc mounts do not expose task children lists. Record only
    # the actual bounded worker Popen instances from this benchmark; process
    # enumeration remains an additional check, not our only measurement.
    def tracked_popen(*args, **kwargs):
        child = real_popen(*args, **kwargs)
        with lock:
            tracked[child.pid] = child
        return child
    ifc_runtime.subprocess.Popen = tracked_popen
    def monitor():
        while not stopped.is_set():
            with lock:
                kids = {p for p,child in tracked.items() if child.returncode is None}
            kids |= descendants(pid)
            seen.update(kids)
            parent, worker = rss(pid), sum(rss(p) for p in kids)
            for k, v in (("api_rss_kib", parent), ("children_rss_kib", worker), ("combined_rss_kib", parent+worker), ("simultaneous_children", len(kids))):
                peaks[k] = max(peaks[k], v)
            stopped.wait(.05)
    thread = threading.Thread(target=monitor, daemon=True)
    async def body():
        for member in MEMBERS:
            data = await asyncio.to_thread(read_member, member)
            for start in range(0, len(data), 1024**2):
                piece = data[start:start+1024**2]
                if start+len(piece) == len(data):
                    del data
                yield piece
    a,b=MEMBERS
    headers={"Authorization":"Bearer "+token,"Content-Type":"application/octet-stream",
             "Content-Length":str(a[3]+b[3]), "X-Baseline-Name":a[0], "X-Current-Name":b[0],
             "X-Baseline-Length":str(a[3]),"X-Current-Length":str(b[3]),"X-Confirm-Common-Coordinates":"false"}
    thread.start()
    start=time.monotonic()
    try:
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app,client=("127.0.0.1",1234)),base_url="http://localhost") as c:
            r=await c.post("/api/v1/large-ifc/delta-preview",headers=headers,content=body())
        elapsed=time.monotonic()-start
        if r.status_code!=200:
            raise RuntimeError(f"Service returned {r.status_code}: {r.json().get('detail','failure')}")
        data=r.json()
        if (data["baseline"]["source_sha256"],data["current"]["source_sha256"]) != (a[5],b[5]):
            raise RuntimeError("Response source hashes differ")
        if (data["baseline"]["coverage"]["products"],data["current"]["coverage"]["products"],
            data["baseline"]["coverage"]["length_facts"],data["current"]["coverage"]["length_facts"]) != (1002,1006,2205,2223):
            raise RuntimeError("Holdout coverage differs; review extraction before changing benchmark")
        if data["confirmation_sha256"] != "52161fb88ede0a3c868a5ec4f09e64d98554753f547d5fa738e592974d20ce54":
            raise RuntimeError("Exact holdout comparison receipt differs; review before updating benchmark")
        print(json.dumps({"http_status":r.status_code,"wall_seconds_network_and_api":round(elapsed,2),
                          "response_bytes":len(r.content),"baseline_source_sha256":data["baseline"]["source_sha256"],
                          "current_source_sha256":data["current"]["source_sha256"],
                          "baseline_products":data["baseline"]["coverage"]["products"],"current_products":data["current"]["coverage"]["products"],
                          "baseline_length_facts":data["baseline"]["coverage"]["length_facts"],"current_length_facts":data["current"]["coverage"]["length_facts"],
                          "coverage":data["coverage"],"changed_facts":data["changed_facts"],"unresolved_comparisons":data["unresolved_comparisons"],
                          "comparison_sha256":data["confirmation_sha256"],"peaks":peaks,"distinct_child_pids":len(seen),
                          "children_remaining":len(descendants(pid) | {p for p,child in tracked.items() if child.returncode is None}),
                          "child_ru_maxrss_kib":resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss},indent=2))
    finally:
        stopped.set()
        thread.join()
        ifc_runtime.subprocess.Popen = real_popen
    if descendants(pid) or any(child.returncode is None for child in tracked.values()):
        raise RuntimeError("Child process remained")


if __name__ == "__main__":
    asyncio.run(main())
