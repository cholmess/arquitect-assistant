"""Local operator client (no URLs or credentials accepted via command line)."""
import argparse
import getpass
import hashlib
import http.client
import json
import os
import re
import stat
import sys
from contextlib import ExitStack
from pathlib import Path

MAX_SOURCE = 96 * 1024**2
MAX_RESPONSE = 64 * 1024**2


def emit_response(response, expected):
    body=response.read(MAX_RESPONSE+1)
    if len(body)>MAX_RESPONSE:
        raise RuntimeError("Response exceeded limit")
    if response.status not in expected:
        try:
            detail=json.loads(body).get("detail","Request failed")
        except (ValueError,AttributeError):
            detail="Request failed"
        print(f"HTTP {response.status}: {detail}",file=sys.stderr)
        return 1
    if body:
        # Explicit caller-directed output; no local receipt automatically stored.
        sys.stdout.buffer.write(body+b"\n")
    return 0


def main():
    parser = argparse.ArgumentParser(description="Inspect one IFC or compare two IFCs on dedicated localhost port 8091.")
    parser.add_argument("sources", nargs="*", type=Path)
    modes=parser.add_mutually_exclusive_group()
    modes.add_argument("--submit-job",action="store_true",help="Return accepted in-memory job receipt, do not poll.")
    modes.add_argument("--job-status",metavar="ID_OR_CURRENT")
    modes.add_argument("--job-result",metavar="ID")
    modes.add_argument("--cancel-job",metavar="ID")
    parser.add_argument("--confirm-common-coordinates", action="store_true")
    args = parser.parse_args()
    lookup=args.job_status or args.job_result or args.cancel_job
    if lookup:
        if args.sources or args.confirm_common_coordinates:
            parser.error("job status/result/cancel does not accept source paths")
        if not re.fullmatch(r"[A-Za-z0-9_-]{32}",lookup) and not (args.job_status=="current"):
            parser.error("invalid job ID")
    elif len(args.sources) not in (1, 2):
        parser.error("provide one or two IFC paths")
    if len(args.sources) == 1 and args.confirm_common_coordinates:
        parser.error("coordinate confirmation requires two sources")
    token = getpass.getpass("Local large IFC bearer credential: ")
    if not re.fullmatch(r"[A-Za-z0-9_-]{42}[AEIMQUYcgkosw048]", token):
        parser.error("invalid credential format")
    conn = http.client.HTTPConnection("127.0.0.1", 8091, timeout=220)
    try:
        if lookup:
            route="/api/v1/large-ifc/jobs/"+lookup+("/result" if args.job_result else "")
            conn.request("DELETE" if args.cancel_job else "GET",route,headers={"Authorization":"Bearer "+token})
            return emit_response(conn.getresponse(),(200,202,204))
        with ExitStack() as stack:
            files, sizes = [], []
            for path in args.sources:
                if not re.fullmatch(r"[A-Za-z0-9 .()_-]{1,120}\.ifc", path.name, re.I):
                    parser.error("invalid ASCII IFC file name")
                f = stack.enter_context(path.open("rb"))
                info = os.fstat(f.fileno())
                if not stat.S_ISREG(info.st_mode) or not 1 <= info.st_size <= MAX_SOURCE:
                    parser.error("each source must be regular and <=96 MiB")
                files.append(f);sizes.append(info.st_size)
            headers={"Authorization":"Bearer "+token,"Content-Type":"application/octet-stream","Content-Length":str(sum(sizes))}
            if len(files)==1:
                route="/api/v1/large-ifc/inspect"
                headers["X-IFC-Name"]=args.sources[0].name
            else:
                route="/api/v1/large-ifc/delta-preview"
                headers.update({"X-Baseline-Name":args.sources[0].name,"X-Current-Name":args.sources[1].name,
                                "X-Baseline-Length":str(sizes[0]),"X-Current-Length":str(sizes[1]),
                                "X-Confirm-Common-Coordinates":str(args.confirm_common_coordinates).lower()})
            if args.submit_job:
                route=route.replace("/large-ifc/","/large-ifc/jobs/")
                hashes=[]
                for f,length in zip(files,sizes):
                    h=hashlib.sha256()
                    remaining=length
                    while remaining:
                        chunk=f.read(min(1024**2,remaining))
                        if not chunk:
                            raise RuntimeError("Source truncated during hashing")
                        h.update(chunk);remaining-=len(chunk)
                    if f.read(1):
                        raise RuntimeError("Source grew during hashing")
                    f.seek(0)
                    hashes.append(h.hexdigest())
                if len(hashes)==1:
                    headers["X-IFC-SHA256"]=hashes[0]
                else:
                    headers["X-Baseline-SHA256"],headers["X-Current-SHA256"]=hashes
            conn.putrequest("POST",route)
            for k,v in headers.items():
                conn.putheader(k,v)
            conn.endheaders()
            for file,length in zip(files,sizes):
                remaining=length
                while remaining:
                    chunk=file.read(min(1024**2,remaining))
                    if not chunk:
                        raise RuntimeError("Source changed or truncated during upload")
                    conn.send(chunk);remaining-=len(chunk)
                if file.read(1):
                    raise RuntimeError("Source grew during upload")
            return emit_response(conn.getresponse(),(202,) if args.submit_job else (200,))
    finally:
        conn.close()


if __name__=="__main__":
    sys.exit(main())
