"""Pinned wholly fictional historical/current review exhibit; no native replay."""
import argparse,hashlib,io,json,zipfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
ASSETS=ROOT/"frontend/public/demo/assets";DEST=ASSETS/"patio-review"
PINS={
 "plan.json":"97174c85d27a583d3e32a20f3f94fe944154641f92a5731c00e10e7efa742668",
 "blocked-plan.json":"89f438dbe7aa305083bb354abd2476bd259faa4559e6ac4c080bf7168e5f4834",
 "review.zip":"e85c4ebc3507775d4cfddef3fc9b13832c2a6146b21b5893d9a48f4df4c0aaec",
 "review-receipt.json":"80bce755c8bdc649bf4f249e0355c4e837d8329b7fa4cfe976b18b8f42f7c55b"}
CAP=512*1024
def sha(b):return hashlib.sha256(b).hexdigest()
def ident(b):return {"bytes":len(b),"sha256":sha(b)}
def canonical(v):return json.dumps(v,ensure_ascii=False,sort_keys=True,separators=(",",":"),allow_nan=False).encode()
def need(ok,msg="Fictional review witness mismatch"):
    if not ok:raise ValueError(msg)
def self_digest(v,k):return v[k]==sha(canonical({x:y for x,y in v.items() if x!=k}))

def checked(files):
    need(set(files)==set(PINS) and sum(map(len,files.values()))<CAP and all(sha(files[k])==v for k,v in PINS.items()),"Not the exact reviewed fictional package")
    p=json.loads(files["plan.json"]);blocked=json.loads(files["blocked-plan.json"]);r=json.loads(files["review-receipt.json"])
    x=json.loads((ASSETS/"patio-revision/revision-exhibit.json").read_bytes())
    count={"view_pairs":3,"requested_current":1,"requested_historical":2,"blocked_historical_choices":0,"planned_members":6}
    flags=("current_issue","native_reissue_supported","professional_approval","authorship_authenticated","alignment_verified","geometry_outside_selection_compared","source_replaced","retirement_performed","submission_performed")
    for v in (p,blocked,r):need(all(v[k] is False for k in flags))
    need(p["schema"]==blocked["schema"]=="mixed-native-historical-current-review-plan/v1" and self_digest(p,"confirmation_sha256") and self_digest(blocked,"confirmation_sha256"))
    need(p["status"]=="ready_for_exact_review_package_confirmation" and p["counts"]==count)
    need(blocked["status"]=="blocked" and blocked["counts"]=={**count,"requested_current":0,"requested_historical":3,"blocked_historical_choices":1,"planned_members":0} and all(d["planned_origin"] is None and not d["members"] for d in blocked["decisions"]))
    need(blocked["decisions"][1]["prior_view_id"]=="EL" and blocked["decisions"][1]["historical_abstention_reasons"]==["selected_endpoints_not_all_emitted_and_equal","literal_label_evidence_not_equal","presentation_or_sheet_metadata_not_equal"])
    need(r["schema"]=="mixed-native-historical-current-review-receipt/v1" and r["status"]=="historical_current_documentary_review_reproduced" and self_digest(r,"receipt_sha256") and r["counts"]==count)
    need(r["historical_bytes_are_current_source"] is False and all(r[k] is True for k in ("both_original_bundles_reverified","selected_package_member_bytes_reverified","exact_review_archive_bytes_reproduced")))
    need(r["archive_raw"]==ident(files["review.zip"]) and r["plan_raw"]==ident(files["plan.json"]) and r["origin_bundles"]==p["origin_bundles"]==blocked["origin_bundles"])
    need(p["pairing_raw"]==x["pairing"] and p["comparison_raw"]==r["comparison_raw"]==x["read_only_revision_register"])
    origins={"HISTORICAL":ASSETS/"patio","CURRENT":ASSETS/"patio-revision/current"}
    original={}
    for origin,folder in origins.items():
        raw=(folder/"native-demo.zip").read_bytes();receipt=(folder/"native-demo-receipt.json").read_bytes();pins=p["origin_bundles"][origin];side=x["sides"]["prior" if origin=="HISTORICAL" else "current"]
        need(pins["source"]==side["source"] and pins["plan_raw"]==side["plan"] and pins["archive_raw"]==ident(raw)==side["archive"] and pins["receipt_raw"]==ident(receipt)==side["receipt"])
        with zipfile.ZipFile(io.BytesIO(raw)) as z:original[origin]={n:z.read(n) for n in z.namelist()}
    need([(d["prior_view_id"],d["current_view_id"],d["origin"],d["planned_origin"]) for d in p["decisions"]]==[("AR","AR","HISTORICAL","HISTORICAL"),("EL","EL","CURRENT","CURRENT"),("EQ","EQ","HISTORICAL","HISTORICAL")])
    members=[m for d in p["decisions"] for m in d["members"]];need(members==r["members"] and len(members)==6 and len({m["name"] for m in members})==6)
    with zipfile.ZipFile(io.BytesIO(files["review.zip"])) as z:
        need(z.namelist()==["review-manifest.json"]+[m["name"] for m in members] and all(info.compress_type==zipfile.ZIP_STORED for info in z.infolist()))
        manifest=z.read("review-manifest.json");m=json.loads(manifest)
        need(r["manifest_raw"]==ident(manifest) and m["schema"]=="mixed-native-historical-current-review-package/v1" and self_digest(m,"manifest_sha256") and m["review_plan"]==p and m["plan_raw"]==r["plan_raw"])
        need(all(m[k] is False for k in ("historical_bytes_are_current_source","all_current_native_issue","professional_approval","submission_performed")))
        for item in members:
            raw=z.read(item["name"]);origin=item["origin"];path=item["original_member_path"];pins=p["origin_bundles"][origin]
            need(item["name"]==origin.lower()+"/"+path and ident(raw)=={k:item[k] for k in ("bytes","sha256")} and raw==original[origin][path],"Origin artifact bytes changed")
            need(all(item[k]==pins[k] for k in ("source","plan_raw","archive_raw","receipt_raw","receipt_sha256")))
    return manifest,r

def verify_static():
    need({n.name for n in DEST.iterdir()}==set(PINS)|{"review-manifest.json"})
    manifest,r=checked({n:(DEST/n).read_bytes() for n in PINS})
    need((DEST/"review-manifest.json").read_bytes()==manifest)
    return r
if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--input",type=Path);a=p.parse_args()
    if a.input:
        files={n:(a.input/n).read_bytes() for n in PINS};manifest,_=checked(files)
        DEST.mkdir(parents=True,exist_ok=True)
        for n,b in files.items():(DEST/n).write_bytes(b)
        (DEST/"review-manifest.json").write_bytes(manifest)
    r=verify_static();print("PASS: pinned original fictional review ZIP, 4 historical +2 current artifact copies, blocked historical EL, exact origin manifest/receipt",r["counts"])
