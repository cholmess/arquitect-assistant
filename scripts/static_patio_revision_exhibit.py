"""Verify/package one reviewed wholly fictional Patio revision exhibit, no execution."""
import argparse,hashlib,io,json,zipfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
ASSETS=ROOT/"frontend/public/demo/assets"
DEST=ASSETS/"patio-revision"
PIN="b8290792c5e7481a3bfe4188aa3fcfb74fb176541a78b609099ecdeefb92eeb8"
CAP=2*1024*1024
FILES=("revision-exhibit.json","revision-register.json","pairing.json","revision-aggregate.json","prior/E-101-preview.png","current/E-101-preview.png","current/native-demo.zip","current/native-demo-receipt.json")

def sha(b):return hashlib.sha256(b).hexdigest()
def ident(b):return {"bytes":len(b),"sha256":sha(b)}
def canonical(v):return json.dumps(v,ensure_ascii=False,sort_keys=True,separators=(",",":"),allow_nan=False).encode()
def need(ok,msg="Synthetic revision witness mismatch"):
    if not ok:raise ValueError(msg)
def checked(files):
    need(set(files)==set(FILES) and sum(map(len,files.values()))<CAP and sha(files["revision-exhibit.json"])==PIN,"Not the reviewed original fictional exhibit")
    x=json.loads(files["revision-exhibit.json"]);r=json.loads(files["revision-register.json"]);p=json.loads(files["pairing.json"]);a=json.loads(files["revision-aggregate.json"])
    need(x["schema"]=="synthetic-patio-revision-exhibit/v1" and x["synthetic_only"] is True and x["professional_approval"] is False and x["archive_reissue_supported"] is False and x["retained_prior_native_artifacts"]==0)
    for k,n in (("native_revision_aggregate","revision-aggregate.json"),("read_only_revision_register","revision-register.json"),("pairing","pairing.json")):need(x[k]==ident(files[n]))
    need(r["schema"]=="mixed-native-plan-revision-register/v1" and r["status"]=="explicit_selected_revision_evidence_review_required" and r["report_sha256"]==sha(canonical({k:v for k,v in r.items() if k!="report_sha256"})))
    need(all(r[k] is False for k in ("professional_approval","drawing_written","archive_reissue_supported","rendered_equivalence_verified","model_unchanged_verified","sheet_bytes_unchanged_verified","geometry_outside_selection_compared","submission_performed")))
    need(r["counts"]=={"paired_views":3,"comparable_selected_scope_pairs":3,"scope_abstained_pairs":0,"unpaired_current_views":0,"unpaired_prior_views":0} and r["pairing_raw"]==ident(files["pairing.json"]))
    need(p["view_pairs"]==[{"prior_view_id":v,"current_view_id":v} for v in ("AR","EL","EQ")] and p["confirm_same_project_frame_no_transform"] is True)
    need(a["synthetic_only"] is True and a["both_archives_independently_verified"] is True and a["current_generated_fresh"] is True and a["retained_prior_native_artifacts"]==0 and a["archive_reissue_supported"] is False and a["prior_archive_as_current_refused"] is True)
    expected={"AR":{"same_observed_selected_endpoints":12},"EL":{"same_observed_selected_endpoints":5,"changed_observed_selected_endpoints":1},"EQ":{"same_observed_selected_endpoints":6}}
    for pair in r["view_pairs"]:
        v=pair["prior_view_id"];need(pair["current_view_id"]==v and pair["scope_status"]=="explicit_scope_comparable_for_selected_endpoints" and pair["selected_status_counts"]==expected[v])
    for side in ("prior","current"):
        s=x["sides"][side];need(r[side]["source"]==s["source"] and r[side]["plan"]==s["plan"] and p[side+"_plan"]==s["plan"] and r[side]["exact_plan_reproduced"] is True)
        png=files[side+"/E-101-preview.png"];render=s["png_render"]
        need(ident(png)=={k:render[k] for k in ("bytes","sha256")} and render["path"]==side+"/E-101-preview.png")
        need(png[:8]==b"\x89PNG\r\n\x1a\n" and png[12:16]==b"IHDR" and int.from_bytes(png[16:20],"big")==render["width_px"] and int.from_bytes(png[20:24],"big")==render["height_px"])
        archive=files["current/native-demo.zip"] if side=="current" else (ASSETS/"patio/native-demo.zip").read_bytes()
        receipt=files["current/native-demo-receipt.json"] if side=="current" else (ASSETS/"patio/native-demo-receipt.json").read_bytes()
        need(ident(archive)==s["archive"] and ident(receipt)==s["receipt"])
        rr=json.loads(receipt);need(rr["archive"]==ident(archive) and rr["source"]==s["source"] and rr["plan_raw"]==s["plan"] and rr["professional_approval"] is False and rr["receipt_sha256"]==sha(canonical({k:v for k,v in rr.items() if k!="receipt_sha256"})))
        with zipfile.ZipFile(io.BytesIO(archive)) as z:
            need(sha(z.read("manifest.json"))==rr["manifest_sha256"])
            for row in a["sheets"]:
                v=row["view"];sid={"AR":"A-101","EL":"E-101","EQ":"Q-101"}[v]
                need(row["prior_current_dxf_bytes_equal_observed"] is False and row["prior_current_pdf_bytes_equal_observed"] is False)
                for suffix in ("dxf","pdf"):need(sha(z.read(f"views/{v}/{sid}.{suffix}"))==row[f"{side}_{suffix}_sha256"])
            for suffix in ("dxf","pdf"):
                m=s[suffix+"_member"];need(m["path"]==f"views/EL/E-101.{suffix}" and ident(z.read(m["path"]))=={k:m[k] for k in ("bytes","sha256")})
    need(x["literal_tag_observed"]=="DEMO-L03" and x["observed_dxf_anchor_delta_m"]==[1,0] and a["actual_source_entities_changed"]==1 and a["changed_decorative_marker"]=="DEMO-L03")
    need([(s["view"],s["changed_actual_model_endpoint_occurrences"],s["changed_actual_label_positions"]) for s in a["sheets"]]==[("AR",0,0),("EL",1,1),("EQ",0,0)])
    return x

def verify_static():
    need({str(p.relative_to(DEST)) for p in DEST.rglob("*") if p.is_file()}==set(FILES))
    return checked({n:(DEST/n).read_bytes() for n in FILES})

if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument("--input",type=Path);a=parser.parse_args()
    if a.input:
        files={n:(a.input/n).read_bytes() for n in FILES};checked(files)
        for n,b in files.items():
            path=DEST/n;path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(b)
    verify_static();print("PASS pinned fictional A/B revision report, images and actual archive/receipt member hashes")
