"""Package only the explicitly reviewed original fictional Patio Norte witness.

No arbitrary input publication or native execution; exact pinned source,
archive, receipt and QA evidence. Full-page PNG visualizations are generated
directly from the archived PDF bytes. Reproduction of native geometry remains
the separate synthetic QA command in docs/OFFICE_FLOOR_SYNTHETIC_DEMO.md.
"""
import argparse,hashlib,io,json,sys,zipfile
from pathlib import Path
import fitz

ROOT=Path(__file__).resolve().parents[1]
DEST=ROOT/"frontend/public/demo/assets/patio"
# Frozen reviewed inputs from the one original synthetic generator/QA run.
PINS={
 "demo-patio-floor.ifc":"afef4f36f2af9d78bf2959652eafef0b2e8c1da5cc66178ed64c6829807a256b",
 "demo-patio-paper.dxf":"5318fb5284bd33ef55a9501cdc3b1c2be8b5c0f0e19812fa244c16860eb284b9",
 "SOURCE-INDEX.json":"54317aa465204182fcd47ae4a5675457ac923d7aca797d9f3c620ff2ca082aff",
 "LEEME.md":"8116a730b4d378ad8b47d40f525c2ec53d9552b5c96747d068999de89d6335a2",
 "native-demo.zip":"08df1c081494dd2d12d4782fdb39e155417137465057a48128ff2dc3dcac1bc6",
 "native-demo-receipt.json":"09a588a09c5d27fbd17d23cdf1dd6a3b61fb3ba13c081705283f4b6c7709c19a",
 "qa-aggregate.json":"e7345bbd818ea7a2ed356b588c1a5915a6e413fb52321ad8ba7a3be4082da0ce"}
VIEWS=(("AR","A-101",96,0,[]),("EL","E-101",120,6,["AR"]),("EQ","Q-101",120,6,["AR"]))
CAP=2*1024*1024
MANIFEST_PIN="cc3fe47689d7af13a26c01ea6b19f08748113d1091ef2c99ffa17dfe75014abd"
def sha(b):return hashlib.sha256(b).hexdigest()
def ident(b):return {"bytes":len(b),"sha256":sha(b)}
def canonical(v):return json.dumps(v,ensure_ascii=False,sort_keys=True,separators=(",",":"),allow_nan=False).encode()
def require(ok,message):
    if not ok:raise ValueError(message)

def core(files,render=True):
    require(all(sha(files[k])==v and len(files[k])<=CAP for k,v in PINS.items()),"Not the exact reviewed synthetic witness")
    r=json.loads(files["native-demo-receipt.json"]);idx=json.loads(files["SOURCE-INDEX.json"]);qa=json.loads(files["qa-aggregate.json"])
    require(idx["schema"]=="synthetic-office-floor-demo-index/v1" and idx["synthetic"] is True and idx["professional_approval"] is False,"Unexpected source index")
    for key,name in (("source","demo-patio-floor.ifc"),("native_template","demo-patio-paper.dxf")):
        require(r[key]=={"name":name,**ident(files[name])} and idx["source" if key=="source" else "template"]==r[key],"Source identity mismatch")
    require(r["schema"]=="declared-ifc-native-literal-tags-receipt/v1" and r["status"]=="received_documentary_review_required" and r["receipt_sha256"]==sha(canonical({k:v for k,v in r.items() if k!="receipt_sha256"})),"Receipt exact structure/digest")
    require(all(r[k] is False for k in ("professional_approval","authorship_authenticated","design_inferred","alignment_verified","submission_performed")) and all(r[k] is True for k in ("source_plan_reproduced","source_tagged_endpoints_rechecked","native_artifacts_semantically_rechecked","literal_tags_rechecked")),"Receipt scope mismatch")
    require(r["archive"]==ident(files["native-demo.zip"]) and r["counts"]=={"verified_sheets":3,"verified_artifacts":6,"source_tagged_segments":336,"verified_literal_tag_labels":12},"Archive identity/count mismatch")
    require(qa["synthetic_only"] is True and qa["professional_approval"] is False and qa["independent_receipt_equal"] is True and qa["source_unchanged"] is True and qa["template_unchanged"] is True,"Reviewed QA scope mismatch")
    rows=[]
    with zipfile.ZipFile(io.BytesIO(files["native-demo.zip"])) as z:
        names=["manifest.json"]+[f"views/{vid}/{sid}.{suffix}" for vid,sid,*_ in VIEWS for suffix in ("dxf","pdf")]
        require(len(z.namelist())==len(names) and set(z.namelist())==set(names),"Archive member inventory differs")
        raw_manifest=z.read("manifest.json");m=json.loads(raw_manifest)
        require(sha(raw_manifest)==r["manifest_sha256"] and m["professional_approval"] is False and m["paper"]=="A3" and m["scale"]==50,"Archive manifest mismatch")
        require(len(r["sheets"])==3 and len(qa["sheets"])==3,"Sheet inventory differs")
        for vid,sid,segments,tags,context in VIEWS:
            s=next(s for s in r["sheets"] if s["view_id"]==vid);q=next(s for s in qa["sheets"] if s["view"]==vid)
            require(s["sheet_id"]==sid and s["segments"]==segments and len(s["literal_tag_labels"])==tags and s["context_view_ids"]==context and q["native_line_count"]==segments and q["literal_tags"]==tags,"Reviewed per-sheet count differs")
            member=f"views/{vid}/{sid}.pdf";pdf=z.read(member);dxf=z.read(f"views/{vid}/{sid}.dxf")
            require(s["files"]=={member:sha(pdf),f"views/{vid}/{sid}.dxf":sha(dxf)},"Exact PDF/DXF member identity mismatch")
            with fitz.open(stream=pdf,filetype="pdf") as doc:
                require(len(doc)==1,"Expected one PDF page")
                text=doc[0].get_text()
                require(all(v in text for v in (sid,"FICTICIO / NO CONSTRUIR","BORRADOR DOCUMENTAL","1:50")),"Mandatory warnings missing")
                if render:
                    pix=doc[0].get_pixmap(matrix=fitz.Matrix(1.4,1.4),alpha=False)
                    png=pix.tobytes("png");width,height=pix.width,pix.height
                else:
                    png=(DEST/(sid+"-preview.png")).read_bytes()
                    require(png[:8]==b"\x89PNG\r\n\x1a\n" and png[12:16]==b"IHDR","Invalid pinned PNG envelope")
                    width,height=int.from_bytes(png[16:20],"big"),int.from_bytes(png[20:24],"big")
            rows.append({"view":vid,"sheet_id":sid,"line_count":segments,"literal_tags":tags,"context_view_ids":context,"pdf_member":member,"pdf":ident(pdf),"dxf":ident(dxf),"visualization":{"file":sid+"-preview.png","native_artifact":False,"full_page":True,"width_px":width,"height_px":height,**ident(png)}})
            files[sid+"-preview.png"]=png
    return {"schema":"edivetra-static-patio-exhibit/v1","synthetic":True,"precomputed":True,"live_execution":False,"professional_approval":False,"source_extent_m":[16,9],"paper":"A3","scale":50,"independent_receipt_equal_declared_by_reviewed_qa":True,"receipt_status":r["status"],"counts":r["counts"],"sheets":rows,"files":{n:ident(b) for n,b in sorted(files.items())},"limitations":["Fictional local authored solids and decorative markers only; no real project, equipment placement, circuit, installation, code compliance, engineering or professional approval.","PNG raster is a visualization of the exact archived PDF, not native geometry or print proof. Static page does not execute or independently replay original geometry."]}

def package(source):
    files={n:(source/n).read_bytes() for n in PINS}
    manifest=core(files)
    require(sum(map(len,files.values()))<CAP,"Static exhibit too large")
    DEST.mkdir(parents=True,exist_ok=True)
    raw_manifest=canonical(manifest)
    require(sha(raw_manifest)==MANIFEST_PIN,"Rendered packaging differs from pinned reviewed output; do not overwrite")
    for n,b in files.items():(DEST/n).write_bytes(b)
    (DEST/"manifest.json").write_bytes(raw_manifest)

def verify_static():
    files={n:(DEST/n).read_bytes() for n in PINS}
    raw_manifest=(DEST/"manifest.json").read_bytes()
    require(sha(raw_manifest)==MANIFEST_PIN,"Static exhibit manifest differs from reviewed pin")
    actual=core(files,render=False);published=json.loads(raw_manifest)
    require(actual==published,"Static manifest and archived witness differ")
    require(set(x.name for x in DEST.iterdir())==set(files)|{"manifest.json"},"Unexpected static exhibit member")
    for n,b in files.items():require((DEST/n).read_bytes()==b,"Static exhibit file differs: "+n)
    return actual

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--input",type=Path);a=p.parse_args()
    if a.input:package(a.input)
    print("PASS: exact pinned fictional Patio evidence and full-page PDF-derived PNGs",verify_static()["counts"])
