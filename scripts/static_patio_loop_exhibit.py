"""Read back pinned actual fictional A/B/C trial files (no native execution)."""
import csv
import hashlib
import io
import json
import zipfile
from pathlib import Path
import re
import fitz
import ezdxf
from docx import Document
from openpyxl import load_workbook

ROOT=Path(__file__).resolve().parents[1]
DEST=ROOT/"frontend/public/demo/assets/patio-loop"
CAP=2*1024*1024
NATIVE=("native.zip","receipt.json","inventory.json","declaration.json","recipe.json","plan.json","E-101-body.png")
OFFICE=("cotizacion.csv","cuadro.xlsx","especificacion.docx","decision.txt","literal-verified.zip","comparison.json","pairing.json")
SOURCE={"A":"modelo-anterior.ifc","B":"modelo-vigente.ifc","C":"modelo-vigente.ifc"}
FILES={"papeleria.dxf"}|{f"{s}/{n}" for s in SOURCE for n in (*NATIVE,SOURCE[s])}|{f"{s}/{n}" for s in ("AB","BC") for n in OFFICE}
FILES|={f"BC-review/{n}" for n in ("request.json","plan.json","receipt.json","review.zip")}
FILES|={"BC/declared-link-request.json","BC/declared-link-witness.json"}
PIN="d0b990715f52a30c1a22e65992a67e52fe7085ac963a2907d4be2ebb7995c1db"
GUID="2yg3liqEDTXhMSKElGgx8X"
CLIP=[760,420,1000,540]
ZOOM=3
def sha(b):return hashlib.sha256(b).hexdigest()
def ident(b):return {"bytes":len(b),"sha256":sha(b)}
def canonical(v):return json.dumps(v,ensure_ascii=False,sort_keys=True,separators=(",",":"),allow_nan=False).encode()
def need(ok,msg="Fictional loop witness mismatch"):
    if not ok:raise ValueError(msg)
def self_digest(v,k):return v[k]==sha(canonical({x:y for x,y in v.items() if x!=k}))
def checked_zip(raw,names):
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        infos=z.infolist();need({i.filename for i in infos}==set(names) and len(infos)==len(names) and sum(i.file_size for i in infos)<CAP,"Unexpected ZIP inventory")
        return {n:z.read(n) for n in names}
def csv_values(b):return list(csv.reader(io.StringIO(b.decode("utf-8")),delimiter=";"))
def xlsx_values(b):
    w=load_workbook(io.BytesIO(b));s=w["Equipos"]
    return list(s.values),str(s.freeze_panes),w.sheetnames
def docx_values(b):
    d=Document(io.BytesIO(b))
    return [[[[c.text,tuple(r.bold for p in c.paragraphs for r in p.runs)] for c in row.cells] for row in t.rows] for t in d.tables],[p.text for p in d.paragraphs]
def native(files,s):
    at=lambda n:files[f"{s}/{n}"]
    source=at(SOURCE[s]);mark=f"DEMO-L03-{s}"
    need(re.search(rb"(?m)^#270=IFCLIGHTFIXTURE\('"+GUID.encode()+rb"'.*,'"+mark.encode()+rb"',\$\);$",source) is not None,"Exact authored occurrence absent")
    x=float(re.search(rb"(?m)^#282=IFCCARTESIANPOINT\(\(([0-9.]+),1.5,0.10000000000000001\)\);$",source).group(1))
    r=json.loads(at("receipt.json"));p=json.loads(at("plan.json"))
    need(r["schema"]=="declared-ifc-native-literal-tags-receipt/v1" and self_digest(r,"receipt_sha256"))
    need(r["source"]==p["source"]=={"name":SOURCE[s],**ident(source)} and r["native_template"]==p["native_template"]=={"name":"papeleria.dxf",**ident(files["papeleria.dxf"])})
    for n in ("plan","recipe","inventory","declaration"):need(r[n+"_raw"]==ident(at(n+".json")))
    need(p["confirmation_sha256"]==r["confirmation_sha256"] and r["archive"]==ident(at("native.zip")))
    need(all(r[k] is False for k in ("professional_approval","authorship_authenticated","design_inferred","alignment_verified","submission_performed","archive_bytes_reproduced")))
    need(all(r[k] is True for k in ("source_plan_reproduced","source_tagged_endpoints_rechecked","native_artifacts_semantically_rechecked","literal_tags_rechecked")))
    need(r["counts"]=={"verified_sheets":2,"verified_artifacts":4,"source_tagged_segments":216,"verified_literal_tag_labels":6})
    names=["manifest.json",*[f"views/{v}/{sid}.{ext}" for v,sid in (("AR","A-101"),("EL","E-101")) for ext in ("dxf","pdf")]]
    z=checked_zip(at("native.zip"),names);need(r["manifest_sha256"]==sha(z["manifest.json"]))
    rows={i["view_id"]:i for i in r["sheets"]};need(set(rows)=={"AR","EL"})
    controls={};result={"source":r["source"],"native_archive":ident(at("native.zip")),"receipt":ident(at("receipt.json")),"plan":ident(at("plan.json"))}
    for v,sid in (("AR","A-101"),("EL","E-101")):
        dx=f"views/{v}/{sid}.dxf";pdf=f"views/{v}/{sid}.pdf";need(rows[v]["files"]=={dx:sha(z[dx]),pdf:sha(z[pdf])})
        d=ezdxf.read(io.StringIO(z[dx].decode()));ins,=d.layouts.get("LAMINA").query("INSERT");attrs={a.dxf.tag:a.dxf.text for a in ins.attribs}
        rev="A" if v=="AR" else s;need(attrs["SHEET"]==sid and attrs["REV"]==rev and attrs["SCALE"]=="1:50")
        lines=list(d.modelspace().query("LINE"));need(len(lines)==(96 if v=="AR" else 120))
        grouped=[];target=[];label_controls=[];target_labels=[]
        for l in lines:
            tags=[t.value for t in l.get_xdata("ARQUITECT")];need(tags[0]==sha(source))
            coords=tuple(sorted((tuple(l.dxf.start),tuple(l.dxf.end))))
            if tags[1:]==[GUID,270]:target.append(coords)
            else:grouped.append((tuple(tags[1:]),l.dxf.layer,coords))
        for l in d.modelspace().query("TEXT"):
            if l.has_xdata("ARQUITECT"):
                tags=[t.value for t in l.get_xdata("ARQUITECT")];need(tags[0]==sha(source))
                if tags[1:]==[GUID,270]:target_labels.append(l)
                else:label_controls.append((tuple(tags[1:]),l.dxf.text,tuple(l.dxf.insert)))
        controls[v]=(sorted(grouped),sorted(label_controls))
        with fitz.open(stream=z[pdf],filetype="pdf") as pdfdoc:
            need(len(pdfdoc)==1);page=pdfdoc[0];text=page.get_text().splitlines()
            need(sid in text and rev in text and "BORRADOR DOCUMENTAL - REVISION PROFESIONAL" in text)
            if v=="EL":
                corners={(round(pt[0],6),round(pt[1],6)) for pair in target for pt in pair}
                need(len(target)==4 and corners=={(round(x+a,6),round(1.5+b,6)) for a in (0,.35) for b in (0,.35)})
                need(len(target_labels)==1 and target_labels[0].dxf.text==mark and len(label_controls)==5 and text.count(mark)==1 and all(f"DEMO-L03-{other}" not in text for other in SOURCE if other!=s))
                png=at("E-101-body.png");need(png[:8]==b"\x89PNG\r\n\x1a\n" and png[12:16]==b"IHDR" and (int.from_bytes(png[16:20],"big"),int.from_bytes(png[20:24],"big"))==(720,360))
                # Raster identity is pinned, not a promise of cross-version rendered equivalence.
                words=[w for w in page.get_text("words") if w[4]==mark];need(len(words)==1 and fitz.Rect(CLIP).contains(fitz.Rect(words[0][:4])))
                result["body"]={"literal_tag":mark,"model_corners_m":sorted(map(list,corners)),"tag_anchor_m":list(target_labels[0].dxf.insert)[:2],
                 "source_pdf_member":pdf,"source_pdf":ident(z[pdf]),"png":ident(png),"clip_pdf_pt":CLIP,"raster_scale":ZOOM,"pixel_width":720,"pixel_height":360,"native_artifact":False}
    return result,controls,r
def office(files,stage,natives):
    at=lambda n:files[f"{stage}/{n}"]
    old,new=(f"DEMO-L03-{s}" for s in stage)
    names=["closure-evidence.json",*[f"copies/{n}" for n in OFFICE[:3]]];z=checked_zip(at("literal-verified.zip"),names);r=json.loads(z["closure-evidence.json"])
    need(self_digest(r,"receipt_sha256") and r["status"]=="verified_declared_tabular_closure")
    for n in OFFICE[:3]:
        need(r["preview"]["sources"][n]["sha256"]==sha(at(n)) and r["outputs"][n]==ident(z["copies/"+n]))
    vals=csv_values(at("cotizacion.csv"));need(vals[3][1]==old);vals[3][1]=new;need(csv_values(z["copies/cotizacion.csv"])==vals)
    vals,freeze,sheets=xlsx_values(at("cuadro.xlsx"));need(vals[2][1]==old);vals[2]=tuple(new if i==1 else v for i,v in enumerate(vals[2]));need(xlsx_values(z["copies/cuadro.xlsx"])==(vals,freeze,sheets))
    vals,paras=docx_values(at("especificacion.docx"));need(vals[0][3][1][0]==old);vals[0][3][1][0]=new;need(docx_values(z["copies/especificacion.docx"])==(vals,paras))
    need(len(r["verification"]["coverage"])==3 and all(i["status"]=="already_current" and i["canonical_id"]==GUID and i["old"]==old and i["new"]==new for i in r["verification"]["coverage"]))
    q=json.loads(at("comparison.json"));pair=json.loads(at("pairing.json"))
    need(self_digest(q,"report_sha256") and q["pairing_raw"]==ident(at("pairing.json")) and pair["confirm_same_project_frame_no_transform"] is True)
    need(pair["view_pairs"]==[{"prior_view_id":v,"current_view_id":v} for v in ("AR","EL")])
    for side,s in zip(("prior","current"),stage):
        n=natives[s][2];i=q[side];need(i["source"]==n["source"] and i["template"]==n["native_template"] and i["exact_plan_reproduced"] is True and i["plan_confirmation_sha256"]==n["confirmation_sha256"] and i["geometry_proof_sha256"]==n["geometry_proof_sha256"])
        for field in ("plan","inventory","declaration","recipe"):need(i[field]==n[field+"_raw"]==ident(files[f"{s}/{field}.json"]))
        need(pair[side+"_plan"]==i["plan"])
    need(q["counts"]=={"comparable_selected_scope_pairs":2,"paired_views":2,"scope_abstained_pairs":0,"unpaired_current_views":0,"unpaired_prior_views":0})
    need(all(q[k] is False for k in ("alignment_verified","archive_reissue_supported","authorship_authenticated","drawing_written","geometry_outside_selection_compared","model_unchanged_verified","professional_approval","rendered_equivalence_verified","sheet_bytes_unchanged_verified","source_replaced","submission_performed")))
    ar,el=q["view_pairs"];need(ar["prior_view_id"]==ar["current_view_id"]=="AR" and el["prior_view_id"]==el["current_view_id"]=="EL")
    need(ar["selected_status_counts"]=={"same_observed_selected_endpoints":12} and el["selected_status_counts"]=={"same_observed_selected_endpoints":5,"changed_observed_selected_endpoints":1})
    changed,=[row for row in el["selected_rows"] if row["status"]=="changed_observed_selected_endpoints"]
    need(changed["guid"]==GUID)
    for side,s in zip(("prior","current"),stage):
        b=natives[s][0]["body"];l=changed["label_observation"][side]
        need(l["tag"]==b["literal_tag"] and l["anchor_m"]==b["tag_anchor_m"] and l["occurrence"]["step_id"]==270)
    return {"closure_archive":ident(at("literal-verified.zip")),"closure_receipt_member":ident(z["closure-evidence.json"]),"comparison":ident(at("comparison.json")),"pairing":ident(at("pairing.json")),"roles_already_current":3,"paired_views":2,"AR_selected_unchanged":12,"EL_selected_unchanged":5,"EL_selected_changed":1}
def advanced_review(files):
    at=lambda name:files["BC-review/"+name]
    request=json.loads(at("request.json"));plan=json.loads(at("plan.json"));r=json.loads(at("receipt.json"))
    need(request["schema"]=="mixed-native-historical-current-review-request/v1" and plan["schema"]=="mixed-native-historical-current-review-plan/v1" and r["schema"]=="mixed-native-historical-current-review-receipt/v1")
    need(self_digest(plan,"confirmation_sha256") and self_digest(r,"receipt_sha256"))
    need(plan["status"]=="ready_for_exact_review_package_confirmation" and r["status"]=="historical_current_documentary_review_reproduced")
    need(plan["request_raw"]==ident(at("request.json")) and r["plan_raw"]==ident(at("plan.json")) and r["archive_raw"]==ident(at("review.zip")))
    need(plan["pairing_raw"]==request["pairing_raw"]==ident(files["BC/pairing.json"]) and plan["comparison_raw"]==r["comparison_raw"]==ident(files["BC/comparison.json"]))
    need(plan["origin_bundles"]==r["origin_bundles"] and r["counts"]==plan["counts"]=={"blocked_historical_choices":0,"planned_members":4,"requested_current":1,"requested_historical":1,"view_pairs":2})
    flags=("alignment_verified","authorship_authenticated","current_issue","geometry_outside_selection_compared","native_reissue_supported","professional_approval","retirement_performed","source_replaced","submission_performed")
    need(all(v[k] is False for v in (plan,r) for k in flags) and r["historical_bytes_are_current_source"] is False)
    need(all(r[k] is True for k in ("both_original_bundles_reverified","selected_package_member_bytes_reverified","exact_review_archive_bytes_reproduced")))
    need([(d["prior_view_id"],d["current_view_id"],d["planned_origin"]) for d in plan["decisions"]]==[("AR","AR","HISTORICAL"),("EL","EL","CURRENT")])
    members=[m for d in plan["decisions"] for m in d["members"]];need(members==r["members"] and len(members)==4)
    names=["review-manifest.json"]+[m["name"] for m in members];z=checked_zip(at("review.zip"),names)
    manifest=json.loads(z["review-manifest.json"]);need(r["manifest_raw"]==ident(z["review-manifest.json"]) and self_digest(manifest,"manifest_sha256") and manifest["review_plan"]==plan)
    need(all(manifest[k] is False for k in ("historical_bytes_are_current_source","all_current_native_issue","professional_approval","submission_performed")))
    for origin,stage,view,sid in (("HISTORICAL","B","AR","A-101"),("CURRENT","C","EL","E-101")):
        prior="prior" if origin=="HISTORICAL" else "current"
        pins=plan["origin_bundles"][origin];native_receipt=json.loads(files[f"{stage}/receipt.json"])
        need(pins["source"]==native_receipt["source"] and pins["archive_raw"]==request[prior+"_archive_raw"]==ident(files[f"{stage}/native.zip"]) and pins["receipt_raw"]==request[prior+"_receipt_raw"]==ident(files[f"{stage}/receipt.json"]) and pins["plan_raw"]==ident(files[f"{stage}/plan.json"]))
        subset=[m for m in members if m["origin"]==origin];need(len(subset)==2 and {m["original_member_path"] for m in subset}=={f"views/{view}/{sid}.{ext}" for ext in ("dxf","pdf")})
        originals=checked_zip(files[f"{stage}/native.zip"],["manifest.json",*[f"views/{v}/{id}.{ext}" for v,id in (("AR","A-101"),("EL","E-101")) for ext in ("dxf","pdf")]])
        for m in subset:
            n=m["original_member_path"];need(m["name"]==origin.lower()+"/"+n and ident(z[m["name"]])=={"bytes":m["bytes"],"sha256":m["sha256"]} and z[m["name"]]==originals[n],"Origin member bytes differ")
            need(all(m[k]==pins[k] for k in ("source","archive_raw","receipt_raw","plan_raw","receipt_sha256")))
    return {"separate_advanced_cli":True,"not_part_of_ui_loop":True,"archive":ident(at("review.zip")),"receipt":ident(at("receipt.json")),"historical_B_exact_members":2,"current_C_exact_members":2,"full_current_issue":False,"professional_approval":False}
def declared_link(files):
    request_raw=files["BC/declared-link-request.json"];report_raw=files["BC/declared-link-witness.json"];req=json.loads(request_raw);r=json.loads(report_raw)
    closure=checked_zip(files["BC/literal-verified.zip"],["closure-evidence.json",*[f"copies/{n}" for n in OFFICE[:3]]])["closure-evidence.json"]
    need(req["schema"]=="cross-artifact-declared-link-request/v1" and r["schema"]=="cross-artifact-declared-link-witness/v1" and self_digest(r,"report_sha256") and r["request_raw"]==ident(request_raw))
    for key,raw in (("closure_receipt_raw",closure),("prior_receipt_raw",files["B/receipt.json"]),("current_receipt_raw",files["C/receipt.json"])):need(req[key]==r[key]==ident(raw))
    need(r["status"]=="receipt_declarations_consistent_human_review_required" and r["counts"]=={"contract_changes":1,"links":1,"prior_links":1,"required_role_literal_declarations":3,"unlinked_contract_changes":0})
    need(all(r[k] is False for k in ("archive_artifacts_reread","authorship_authenticated","current_project_revision_verified","drawing_content_reverified","identity_equivalence_verified","impact_scope_complete_verified","original_sources_reread","professional_approval","source_modified","submission_performed")))
    link,=req["links"];row,=r["rows"];need(link["field"]==row["change"]["field"]=="marca_documental" and link["canonical_id"]==row["change"]["id"]==GUID and link["unit"]=="texto")
    for side,stage in (("prior","B"),("current","C")):
        choice=link[side];need(choice["occurrence"]=={"guid":GUID,"step_id":270,"type":"IfcLightFixture"} and choice["view_id"]=="EL" and choice["sheet_id"]=="E-101" and choice["tag"]==f"DEMO-L03-{stage}")
        native=json.loads(files[f"{stage}/receipt.json"]);need(choice["source_sha256"]==native["source"]["sha256"])
        label,=[l for sh in native["sheets"] if sh["view_id"]=="EL" for l in sh["literal_tag_labels"] if l["occurrence"]==choice["occurrence"]]
        need(label["tag"]==choice["tag"]==row[side]["tag"] and row[side]["tag_utf8_sha256"]==sha(choice["tag"].encode()))
    need({x["role"] for x in row["required_roles"]}=={"boq","schedule","spec_register"} and all(x["current_observed_declared"]=="DEMO-L03-C" for x in row["required_roles"]))
    return {"request":ident(request_raw),"witness":ident(report_raw),"declared_links":1,"literal_role_declarations":3,"receipt_only":True,"original_sources_reread":False,"archive_artifacts_reread":False,"drawing_content_reverified":False,"professional_approval":False}
def observed_manifest(files):
    need(set(files)==FILES and sum(map(len,files.values()))<CAP)
    n={s:native(files,s) for s in SOURCE}
    need(n["A"][1]==n["B"][1]==n["C"][1],"Non-target native records changed")
    return {"schema":"edivetra-static-patio-closed-loop-witness/v1","synthetic":True,"precomputed":True,"live_execution":False,"professional_approval":False,
      "BC_declared_receipt_link":declared_link(files),"advanced_BC_review":advanced_review(files),"native":{s:n[s][0] for s in SOURCE},"transitions":{stage:office(files,stage,n) for stage in ("AB","BC")},
      "project_observation_from_prior_independent_readback":{"raw_dossier_included":False,"AB_received_evidence":3,"BC_historical_evidence":3,"BC_current_received_evidence":3,"reviewed":0,"submitted":0,"comparison_attachment_kind":"generic_received_only","verified_by_this_static_reader":False},
      "limitations":["Actual precomputed synthetic operator trial; no network/live processing, source regeneration, model or professional approval.","Crops only visualize archived PDF pixels at declared clip/scale; no whole-sheet rendered equivalence or print proof.","Explicit selected endpoint and literal value readback, not geometry outside selection or whole-format fidelity.","The static verifier checks exact preserved bytes and selected documentary evidence; it does not rerun source geometry, replay the project or certify a cross-artifact relation."],
      "files":{name:ident(raw) for name,raw in sorted(files.items())}}
def read_static():
    names={str(p.relative_to(DEST)) for p in DEST.rglob("*") if p.is_file()}
    need(names==FILES|{"manifest.json"},"Unexpected exhibit file inventory")
    files={};total=0
    for name in sorted(names):
        path=DEST/name;need(not path.is_symlink() and 0<path.stat().st_size<CAP)
        total+=path.stat().st_size;need(total<CAP,"Exhibit cap exceeded")
        files[name]=path.read_bytes()
    return files
def verify_static():
    f=read_static();raw=f.pop("manifest.json")
    need(sha(raw)==PIN,"Not the exact reviewed fictional manifest")
    m=json.loads(raw);need(m["files"]=={n:ident(b) for n,b in sorted(f.items())},"Exact raw file hash mismatch")
    need(canonical(observed_manifest(f))==raw,"Static observed evidence differs")
    return m
if __name__=="__main__":print("PASS pinned fictional A/B/C exact archived outputs and comparison:",verify_static()["transitions"])
