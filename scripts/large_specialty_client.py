"""Dedicated localhost-only operator client. No remote URL/token argument."""
import argparse
import getpass
import hashlib
import http.client
import io
import json
import os
from pathlib import Path
import re
import stat
import sys
import zipfile

MAX_SOURCE=96*1024**2
MAX_PACKAGE=48*1024**2
MAX_CATALOG=2*1024**2
TOKEN=re.compile(r"[A-Za-z0-9_-]{42}[AEIMQUYcgkosw048]\Z")


def hash_file(f):
    h=hashlib.sha256()
    while True:
        b=f.read(1024**2)
        if not b:break
        h.update(b)
    f.seek(0);return h.hexdigest()


def validate_package(raw,source_sha,config):
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        infos=z.infolist()
        if {x.filename for x in infos}!={"manifest.json","specialty.pdf","specialty.dxf"} or len(infos)!=3 or sum(x.file_size for x in infos)>MAX_PACKAGE:
            raise ValueError("Unexpected draft archive.")
        m=json.loads(z.read("manifest.json"))
        if (m.get("schema")!=("large-specialty-space-documentary-draft/v1" if config.get("schema")=="large-specialty-storey-spaces-draft/v1" else "large-specialty-documentary-draft/v1") or m.get("status")!="documentary_draft_review_required"
            or m.get("professional_approval") is not False or m.get("whole_level_coverage_verified") is not False
            or m.get("source",{}).get("sha256")!=source_sha or m.get("config")!=config):
            raise ValueError("Draft package does not match exact source/declared scope.")
        digest=m.pop("manifest_sha256",None)
        canonical=json.dumps(m,ensure_ascii=False,sort_keys=True,separators=(",",":")).encode()
        if hashlib.sha256(canonical).hexdigest()!=digest:raise ValueError("Draft manifest digest mismatch.")
        if set(m["artifacts"])!={"specialty.pdf","specialty.dxf"} or any(hashlib.sha256(z.read(n)).hexdigest()!=h for n,h in m["artifacts"].items()):
            raise ValueError("Draft artifact digest mismatch.")


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source",type=Path)
    parser.add_argument("--config",type=Path,help="Explicit single-storey draft JSON; omit to read storey catalog.")
    parser.add_argument("--output",type=Path,help="New ZIP output, required with --config. Never overwrites.")
    parser.add_argument("--space-catalog",action="store_true",help="Explicit separate catalog of uniquely aggregated IfcSpace descendants.")
    args=parser.parse_args()
    if args.space_catalog and args.config:parser.error("--space-catalog is a separate read-only request")
    if bool(args.config)!=bool(args.output):parser.error("--config and --output must be supplied together")
    if args.output and args.output.exists():parser.error("output already exists")
    if not re.fullmatch(r"[A-Za-z0-9 .()_-]{1,120}\.ifc",args.source.name,re.I):parser.error("invalid ASCII IFC filename")
    config=None
    if args.config:
        with args.config.open("rb") as f:
            data=f.read(4097)
        if len(data)>4096:parser.error("config >4096 bytes")
        def unique(pairs):
            out={}
            for k,v in pairs:
                if k in out:raise ValueError("duplicate config key")
                out[k]=v
            return out
        config=json.loads(data,object_pairs_hook=unique)
        if not isinstance(config,dict) or config.get("confirm_explicit_storey_scope") is not True:parser.error("explicit storey scope required")
    token=getpass.getpass("Dedicated local IFC bearer: ")
    if not TOKEN.fullmatch(token):parser.error("invalid bearer format")
    conn=http.client.HTTPConnection("127.0.0.1",8091,timeout=250)
    try:
        with args.source.open("rb") as f:
            info=os.fstat(f.fileno())
            if not stat.S_ISREG(info.st_mode) or not 0<info.st_size<=MAX_SOURCE:parser.error("regular IFC file ≤96 MiB required")
            source_sha=hash_file(f)
            hs={"Authorization":"Bearer "+token,"Content-Type":"application/octet-stream","Content-Length":str(info.st_size),
                "X-IFC-Name":args.source.name,"X-IFC-SHA256":source_sha}
            if config is not None:hs["X-Draft-Config"]=json.dumps(config,ensure_ascii=True,allow_nan=False,separators=(",",":"))
            if args.space_catalog:hs["X-Confirm-Space-Ancestry"]="true"
            path="/api/v1/large-ifc/specialty/"+("generate" if config is not None else "storeys-with-spaces" if args.space_catalog else "storeys")
            conn.putrequest("POST",path)
            for k,v in hs.items():conn.putheader(k,v)
            conn.endheaders()
            left=info.st_size
            while left:
                data=f.read(min(1024**2,left))
                if not data:raise ValueError("source truncated during upload")
                conn.send(data);left-=len(data)
            if f.read(1):raise ValueError("source grew during upload")
            r=conn.getresponse();limit=MAX_PACKAGE if config is not None else MAX_CATALOG
            body=r.read(limit+1)
            if len(body)>limit:raise ValueError("operator response exceeds limit")
            if r.status!=200:
                print("HTTP "+str(r.status)+": "+json.loads(body).get("detail","Request failed"),file=sys.stderr);return 1
            if config is None:
                result=json.loads(body)
                if result.get("schema")!=("large-specialty-storey-spaces-catalog/v1" if args.space_catalog else "large-specialty-storey-catalog/v1") or result.get("source",{}).get("sha256")!=source_sha:
                    raise ValueError("catalog does not match source")
                sys.stdout.buffer.write(body+b"\n")
            else:
                validate_package(body,source_sha,config)
                # Operator deliberately requested this derived output. Never
                # create a source copy or overwrite existing artifact.
                with args.output.open("xb") as out:out.write(body)
                print("Documentary draft only: "+str(args.output))
    finally:conn.close()
    return 0


if __name__=="__main__":sys.exit(main())
