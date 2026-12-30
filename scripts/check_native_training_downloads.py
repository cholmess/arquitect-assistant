"""Exact public synthetic ordinary/mixed input ZIPs; no native workers on check.

Regeneration uses only the public default source generators, on a separate new
directory. ZIP bytes have fixed metadata, member ordering and no compression.
"""
import argparse
import hashlib
import io
import json
import os
from pathlib import Path
import stat
import sys
import zipfile

ROOT=Path(__file__).resolve().parents[1]
RELATIVE=Path("examples/native-training")
ORDINARY="aurora-ordinario-fuentes.zip"
MIXED="vistas-mixtas-fuentes.zip"
MAX_ZIP=128*1024
NAMES={
    ORDINARY:("ENCARGO.md","arq-aurora.ifc","papel-aurora.dxf","san-aurora.ifc"),
    MIXED:("LEEME.md","SOURCE-INDEX.json","training-mixed.ifc","training-paper.dxf"),
}
# Pins from exact public synthetic default generator output; no private sources.
PINS={
    "aurora-ordinario-fuentes.zip": {
        "bytes": 26894,
        "sha256": "ae3566cd3898b22af257a0ead30957bedcd99aa65aa00df438332ff09c919ed6",
        "members": {
            "ENCARGO.md": {
                "bytes": 3726,
                "sha256": "a4952fc6d1168a813b7fb557e1e452ad1ee766fd09a79f0bfcd605cc0598c90f"
            },
            "arq-aurora.ifc": {
                "bytes": 1876,
                "sha256": "4e2d1dc89dcc71c93e0b34175dc932cbe27cf6b4d8951154c40c5ea166f445a4"
            },
            "papel-aurora.dxf": {
                "bytes": 18966,
                "sha256": "f9da2f9d193eb58141a4d5711b56c0ce2574e8cf7ecfc9bf08c56aaedf43e5f9"
            },
            "san-aurora.ifc": {
                "bytes": 1892,
                "sha256": "d4dd12c386831ba21cd94c236b7ca0a544c1cfabd73b49a764c52b9b2e8dd1fb"
            }
        }
    },
    "vistas-mixtas-fuentes.zip": {
        "bytes": 29084,
        "sha256": "af898451e4e869a28ec4a8a5d5cf772808e58057c2ca47968e24faef8210dd9c",
        "members": {
            "LEEME.md": {
                "bytes": 2024,
                "sha256": "7bf78e0a5272472747c37a0398bd4e6e47385716853291f25010adcfd9a80530"
            },
            "SOURCE-INDEX.json": {
                "bytes": 1658,
                "sha256": "87bebe7b6dc3abf49cbb9125d2b000ac23852f2bad1119b5256a54e7a239922a"
            },
            "training-mixed.ifc": {
                "bytes": 4197,
                "sha256": "50e77bd89cca8428ee51c6d4a9e4f96d78e364fd9855144ea0b6e732ddfde0d6"
            },
            "training-paper.dxf": {
                "bytes": 20757,
                "sha256": "42130c3f72f93022677c84eedd066bfff8e9801116a01fe32720d4d1e8b7fde3"
            }
        }
    }
}


def sha(raw):return hashlib.sha256(raw).hexdigest()


def require(ok,msg):
    if not ok:raise ValueError(msg)


def deterministic_zip(files):
    result=io.BytesIO()
    with zipfile.ZipFile(result,"w",compression=zipfile.ZIP_STORED,allowZip64=False) as z:
        for name in sorted(files):
            i=zipfile.ZipInfo(name,date_time=(1980,1,1,0,0,0));i.create_system=3
            i.external_attr=0o100600<<16;i.compress_type=zipfile.ZIP_STORED
            z.writestr(i,files[name])
    return result.getvalue()


def inspect_source_index(files):
    index=json.loads(files["SOURCE-INDEX.json"])
    require(index["schema"]=="synthetic-mixed-training-source-index/v1" and index["synthetic"] is True
            and index["professional_approval"] is False,"Mixed example is not neutral synthetic source index.")
    for k,name in (("source","training-mixed.ifc"),("template","training-paper.dxf")):
        require(index[k]=={"name":name,"bytes":len(files[name]),"sha256":sha(files[name])},"Mixed index identity changed.")
    request=index["template_request_choices"];placement=index["placement_choices"]
    require(all(request[k] is False for k in ("confirm_blank_stationery","confirm_paper_mm","confirm_standard_font_substitution","confirm_discard_xdata"))
            and placement["confirm_reserved_area"] is False and all(set(f)=={"tag","role"} for f in request["fields"]),
            "Source index contains a preconfirmed selection or field value.")
    require(set(index)=={"schema","synthetic","professional_approval","source","template","storey","wall","equipment","paper_layout","paper_layers",
                         "template_request_choices","placement_choices"},"Unexpected mixed source-index fields.")


def verify(name,raw):
    require(name in NAMES and isinstance(raw,bytes) and 0<len(raw)<=MAX_ZIP,"Unknown/oversized training archive.")
    pin=PINS[name]
    require(pin["bytes"]==len(raw) and pin["sha256"]==sha(raw),"Training archive raw bytes differ from reviewed pin.")
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        require(tuple(z.namelist())==NAMES[name],"Training archive members differ.")
        entries=z.infolist()
        require(all(i.file_size<=MAX_ZIP and i.compress_type==zipfile.ZIP_STORED and i.flag_bits==0
                    and i.date_time==(1980,1,1,0,0,0) and i.create_system==3 and i.external_attr==0o100600<<16
                    for i in entries),"Training archive metadata differs.")
        require(z.testzip() is None,"Training archive CRC differs.")
        files={n:z.read(n) for n in NAMES[name]}
    require(pin["members"]=={n:{"bytes":len(b),"sha256":sha(b)} for n,b in files.items()} and deterministic_zip(files)==raw,
            "Training member hashes or deterministic ZIP differ.")
    if name==MIXED:inspect_source_index(files)
    return files


def verify_directory(public):
    directory=public/RELATIVE
    require(directory.is_dir() and not directory.is_symlink() and set(p.name for p in directory.iterdir())==set(NAMES),
            "Only two public source-only ZIP assets admitted in native-training directory.")
    report={}
    for n in NAMES:
        p=directory/n;st=p.lstat()
        require(stat.S_ISREG(st.st_mode) and st.st_nlink==1 and 0<st.st_size<=MAX_ZIP,"Training download not an ordinary bounded file.")
        raw=p.read_bytes();members=verify(n,raw)
        report[n]={"bytes":len(raw),"sha256":sha(raw),"members":len(members)}
    return report


def generate():
    # Deferred imports: packaging verification works with the standard library
    # before Python native dependencies have been installed.
    sys.path[:0]=[str(ROOT/"scripts"),str(ROOT/"backend")]
    from generate_ordinary_native_training import files as ordinary
    from generate_mixed_native_training import files as mixed
    archives={}
    for name,files in ((ORDINARY,ordinary()),(MIXED,mixed(False))):
        require(set(files)==set(NAMES[name]),"Default generator output includes unexpected assets.")
        if name==MIXED:inspect_source_index(files)
        archives[name]=deterministic_zip(files)
    return archives


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--generate",type=Path,help="Generate reviewed ZIPs in a NEW private local directory");p.add_argument("--check-build",action="store_true")
    a=p.parse_args()
    try:
        if a.generate is not None:
            sys.path.insert(0,str(ROOT/"scripts"))
            from drawing_production_work_order import destination
            from generate_mixed_native_training import write_new_private_dir
            fd=destination(a.generate,require);os.close(fd)
            archives=generate()
            for n,raw in archives.items():verify(n,raw)
            write_new_private_dir(a.generate,archives)
        report=verify_directory(ROOT/"frontend/public")
        if a.check_build:require(verify_directory(ROOT/"frontend/build")==report,"Built training downloads differ.")
        print(json.dumps(report,indent=2))
        return 0
    except (ValueError,KeyError,TypeError,OSError,zipfile.BadZipFile) as e:p.exit(1,"Native training verification failed: "+str(e)[:200]+"\n")
if __name__=="__main__":sys.exit(main())
