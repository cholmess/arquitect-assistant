"""Optional independent holdout: fixed, manually inspected title fields.

Supply the exact publicly released source PDFs (URLs in docs), not customer
files. The closure is a synthetic test contract, *not* project approval.
No source file is redistributed, modified or fetched by this script.
"""
import argparse
import json
from pathlib import Path
import sys

import fitz

ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'backend'))
from app.core import pdf_change_proof as native,pdf_field_ocr as ocr,release_closure,release_ledger

SAMPLES={
    "arc-sheet.pdf":{"sha256":"745b2741afd6a7e64c1051f7178f42079629f08a21435a80815c2cdc922c5a53",
                    "fields":[(1,"drawing_id","EXA-CIV-SEC-001",(960,668,1110,698))]},
    "public-standard-details.pdf":{"sha256":"0248bdb7d10aae5b6065f10a1cd9da38208977e6146f6b481b069c41f8263b42",
                                   "fields":[(i,"sheet_id",f"T-{9+i}",(1155,744,1194,773)) for i in range(1,4)]
                                   +[(i,"project_id","CIP-3097",(820,751,873,774)) for i in range(1,4)]}
}

def benchmark(paths):
    files=[];changes=[];bindings=[];lines=["ID,Valor"]
    for name,path in paths.items():
        data=path.read_bytes();sample=SAMPLES[name]
        if release_closure.sha(data)!=sample["sha256"]:raise ValueError("Holdout source SHA changed: "+name)
        files.append((name,data))
        with fitz.open(stream=data,filetype="pdf") as doc:
            for page,field,value,rect in sample["fields"]:
                identifier=("ARC" if name=="arc-sheet.pdf" else "CIV")+f"-P{page}-{field}"
                changes.append({"id":identifier,"field":"literal","old":"SYNTHETIC-OLD","new":value,"unit":"texto","required_roles":["schedule"]})
                lines.append(identifier+",SYNTHETIC-OLD")
                r=doc[page-1].rect
                x1,y1,x2,y2=rect
                bindings.append({"canonical_id":identifier,"field":"literal","pdf_file":name,"pdf_sha256":sample["sha256"],"page":page,
                                 "box":[x1/r.width,y1/r.height,x2/r.width,y2/r.height],"prefix":"","unit_suffix":""})
    c={"approved":True,"approved_by":"Synthetic benchmark only","approval_ref":"HOLDOUT-NOT-REAL-APPROVAL","changes":changes}
    m={"fixture.csv":{"role":"schedule","delimiter":",","id_column":"ID","aliases":{},"fields":{"literal":{"value_column":"Valor","fixed_unit":"texto"}}}}
    source=[("fixture.csv",("\n".join(lines)+"\n").encode())]
    p=release_closure.preview(source,c,m);assert not p["blockers"]
    z=release_closure.export(source,c,m,{"preview_sha256":p["preview_sha256"],"approved_proposal_ids":[q["proposal_id"] for q in p["proposals"]]})
    receipt,_=release_ledger.closure_contents(z)
    req={"schema":native.SCHEMA,"closure_receipt_sha256":receipt["receipt_sha256"],"bindings":bindings}
    n=native.verify(z,files,req)
    r=ocr.verify(z,files,{"schema":ocr.SCHEMA,"opt_in_local_ocr":True,"language":"eng","native_proof_sha256":n["proof_sha256"],
                          "native_request":req,"binding_sha256s":[row["binding"]["binding_sha256"] for row in n["fields"]]})
    result={"synthetic_contract":True,"actual_documents":len(files),"selected_fields":len(bindings),
            "engine":r["engine"],"native_counts":n["counts"],"ocr_counts":r["counts"],"fields":[]}
    for f in r["fields"]:
        x=f["ocr"]
        result["fields"].append({"pdf":f["binding"]["pdf_file"],"page":f["binding"]["page"],"expected":f["expected"]["new"],
            "native_status":f["native_status"],"observed_native":f["native_observed_text"],"ocr_status":x["status"],"ocr_text":x.get("text"),
            "min_conf":x.get("minimum_confidence"),"ink_coverage":x.get("ink_in_word_boxes_fraction"),"result":f["status"]})
    return result


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--arc-pdf",required=True,type=Path)
    parser.add_argument("--public-pdf",required=True,type=Path)
    a=parser.parse_args()
    print(json.dumps(benchmark({"arc-sheet.pdf":a.arc_pdf,"public-standard-details.pdf":a.public_pdf}),ensure_ascii=False,indent=2))
