"""Original synthetic cross-company foodservice substitution benchmark.

No restaurant plan, manufacturer model, engineering input, customer or procurement
data is reproduced. All identifiers and values are invented documentation tokens.
"""
import argparse
import copy
import csv
import io
import json
from pathlib import Path
import sys
import time
import zipfile

import ezdxf
import fitz
from docx import Document
from openpyxl import Workbook, load_workbook

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
from app.core import issue_gate, pdf_change_proof, release_closure, release_ledger
from demo_retail_mep_release import csv_bytes, fresh_dir, json_bytes, confirm
from pilot_acceptance import quality

# Entirely invented labels, not codes or models from a real project.
A, B = "SYNTH-FS-A", "SYNTH-FS-B"
OLD_A, NEW_A = "DEMO-MINT-ONE", "DEMO-MINT-TWO"
OLD_B, NEW_B = "DEMO-SAND-ONE", "DEMO-SAND-TWO"
QUOTE, SCHEDULE, SPEC = "dealer-quote-export.csv", "consultant-equipment.xlsx", "specifier-table.docx"
PDF, DXF = "issue-note-pages.pdf", "issue-note-layouts.dxf"
SHEETS = [("SYN-ISSUE-A", "R2", "NOTES_A"), ("SYN-ISSUE-B", "R1", "NOTES_B")]
ROLES = ["schedule", "boq", "spec_register"]
CFG = {"pdf_code_box": [.62,.79,.99,.9], "pdf_revision_box": [.62,.9,.99,.99],
       "pdf_code_prefix": "SHEET", "pdf_revision_prefix": "REV", "dxf_block": "ISSUE_TITLE",
       "dxf_code_tag": "SHEET", "dxf_revision_tag": "REV"}
FIELD_BOX = [25/420,115/300,260/420,150/300]


def config():
    return {"contract": {"approved": True, "approved_by": "RESPONSIBLE-SYNTHETIC-ACTOR",
                         "approval_ref": "SYNTH-CHANGE-ONLY-FOR-TEST",
                         "changes": [
                            {"id": A, "field": "model_token", "old": OLD_A, "new": NEW_A, "unit": "text", "required_roles": ROLES},
                            {"id": B, "field": "model_token", "old": OLD_B, "new": NEW_B, "unit": "text", "required_roles": ROLES}]},
            "mappings": {
              QUOTE: {"role": "boq", "delimiter": ";", "id_column": "Vendor position",
                      "aliases": {A:"Q-OLD-7",B:"Q-OLD-9"},
                      "fields": {"model_token":{"value_column":"Offer model","fixed_unit":"text"}}},
              SCHEDULE: {"role": "schedule", "worksheet": "Equipment", "header_row": 2, "id_column": "Schedule mark",
                         "aliases": {A:"SC-N14", B:"SC-N22"},
                         "fields": {"model_token":{"value_column":"Listed model","fixed_unit":"text"}}},
              SPEC: {"role": "spec_register", "table_index": 1, "header_row": 1, "id_column": "Spec label",
                     "aliases": {A:"SP-REF-M", B:"SP-REF-N"},
                     "fields": {"model_token":{"value_column":"Specified token","fixed_unit":"text"}}}}}


def pdf_bytes(correct_a=False, stale_title=False, note="unchanged note"):
    """Two sparse documentary note pages only, no geometry/rough-in values."""
    with fitz.open() as d:
        for i,(sheet,rev,layout) in enumerate(SHEETS):
            p=d.new_page(width=420,height=300)
            p.insert_text((25,30),"SYNTHETIC FOODSERVICE ISSUE ONLY",fontsize=12)
            p.insert_text((25,50),"No design, geometry, scale or utility calculations",fontsize=9)
            # Explicitly mapped literal, visually standalone; one originally stale despite current title.
            p.insert_text((33,135),("NOTE-A " + (NEW_A if correct_a else OLD_A)) if i==0 else "NOTE-B " + NEW_B,fontsize=12)
            p.insert_text((25,195),note,fontsize=9)
            p.insert_text((267,260),"SHEET " + sheet,fontsize=9)
            p.insert_text((267,282),"REV " + ("R0" if stale_title and i==0 else rev),fontsize=9)
        return d.tobytes(garbage=4,deflate=True)


def dxf_bytes():
    doc=ezdxf.new("R2018")
    block=doc.blocks.new("ISSUE_TITLE")
    block.add_attdef("SHEET",(0,0),height=3)
    block.add_attdef("REV",(0,5),height=3)
    for i,(sheet,rev,label) in enumerate(SHEETS):
        layout=doc.layouts.new(label)
        layout.add_blockref("ISSUE_TITLE",(50,10)).add_auto_attribs({"SHEET":sheet,"REV":rev})
        layout.add_text("SYNTHETIC DOCUMENT NOTE ONLY",dxfattribs={"height":3,"insert":(10,50)})
        # Not interpreted by metadata gate or ledger; no engineering/coordinates claimed.
        layout.add_text(("NOTE-A "+OLD_A) if i==0 else ("NOTE-B "+NEW_B),dxfattribs={"height":3,"insert":(10,30)})
    stream=io.StringIO()
    doc.write(stream)
    return stream.getvalue().encode(doc.output_encoding)


def register_bytes(pdf,dxf):
    return csv_bytes(["sheet_id","discipline","sheet_revision","pdf_sha256","dxf_sha256"],
                     [[sheet,"arquitectura",rev,release_closure.sha(pdf),release_closure.sha(dxf)] for sheet,rev,_ in SHEETS])


def generate_inputs(path):
    fresh_dir(path)
    # Independent authoring order/local identifiers; not three exports from one data table.
    (path/QUOTE).write_bytes(csv_bytes(["Vendor position","Offer model","Quantity","Quote note"],
        [["Q-OLD-9",OLD_B,1,"existing terms"],["Q-CONTROL",OLD_A,6,"unrelated control"],
         ["Q-OLD-7",OLD_A,2,"approved replacement only; price not calculated"]],";"))
    wb=Workbook();ws=wb.active;ws.title="Equipment"
    ws.append(["SYNTHETIC EQUIPMENT SCHEDULE — NOT A REAL JOB"])
    ws.append(["Schedule mark","Listed model","Count","Owner note"])
    ws.append(["SC-N14",OLD_A,2,"keep count and note"]);ws.append(["SC-N22",NEW_B,1,"already independently current"])
    ws.append(["SC-CONTROL",OLD_A,8,"unrelated"]);ws.freeze_panes="B3"
    wb.save(path/SCHEDULE)
    doc=Document();doc.add_heading("Synthetic spec register",1)
    doc.add_paragraph("Free-text not in scope; no technical characterization or professional approval.")
    table=doc.add_table(rows=4,cols=3)
    for i,row in enumerate([["Spec label","Specified token","Notes"],["SP-REF-N",OLD_B,"keep formatting"],
                            ["SP-CONTROL",OLD_A,"unrelated"],["SP-REF-M",OLD_A,"literal tokens only"]]):
        for j,v in enumerate(row):table.cell(i,j).text=v
    table.cell(1,1).paragraphs[0].runs[0].bold=True
    doc.save(path/SPEC)
    (path/"closure-config.json").write_bytes(json_bytes(config()))
    pdf,dxf=pdf_bytes(),dxf_bytes()
    (path/PDF).write_bytes(pdf);(path/DXF).write_bytes(dxf)
    (path/"sheet-register.csv").write_bytes(register_bytes(pdf,dxf))
    (path/"sheet-bindings.csv").write_bytes(csv_bytes(["sheet_id","pdf_file","pdf_page","dxf_file","dxf_layout"],
        [[sheet,PDF,i,DXF,layout] for i,(sheet,_,layout) in enumerate(SHEETS,1)]))
    (path/"change-links.csv").write_bytes(csv_bytes(["canonical_id","field","sheet_id","sheet_revision"],
        [[A,"model_token",SHEETS[0][0],SHEETS[0][1]],[B,"model_token",SHEETS[1][0],SHEETS[1][1]]]))
    (path/"gate-config.json").write_bytes(json_bytes(CFG))


def fail_export(files,contract,maps,confirmation):
    try:release_closure.export(files,contract,maps,confirmation)
    except ValueError:return
    raise AssertionError("Unexpected export despite blocker/stale confirmation")


def check_copies(blob):
    with zipfile.ZipFile(io.BytesIO(blob)) as z:
        quote=list(csv.DictReader(io.StringIO(z.read("copies/"+QUOTE).decode()),delimiter=";"))
        assert [(x["Vendor position"],x["Offer model"],x["Quantity"]) for x in quote]==[
            ("Q-OLD-9",NEW_B,"1"),("Q-CONTROL",OLD_A,"6"),("Q-OLD-7",NEW_A,"2")]
        book=load_workbook(io.BytesIO(z.read("copies/"+SCHEDULE)));s=book["Equipment"]
        assert (s["B3"].value,s["B4"].value,s["B5"].value,s["C3"].value,s.freeze_panes)==(NEW_A,NEW_B,OLD_A,2,"B3")
        doc=Document(io.BytesIO(z.read("copies/"+SPEC)));t=doc.tables[0]
        assert (t.cell(1,1).text,t.cell(2,1).text,t.cell(3,1).text)==(NEW_B,OLD_A,NEW_A)
        assert t.cell(1,1).paragraphs[0].runs[0].bold
        assert "Free-text not in scope" in doc.paragraphs[1].text
    receipt, _ = release_ledger.closure_contents(blob)
    return receipt


def proof_request(receipt,pdf):
    return {"schema":pdf_change_proof.SCHEMA,"closure_receipt_sha256":receipt["receipt_sha256"],
        "bindings":[{"canonical_id":cid,"field":"model_token","pdf_file":PDF,"pdf_sha256":release_closure.sha(pdf),
                     "page":i,"box":FIELD_BOX,"prefix":prefix,"unit_suffix":""}
                    for i,(cid,prefix) in enumerate([(A,"NOTE-A"),(B,"NOTE-B")],1)]}


def check_strict_gate(gate, ledger, register, bindings, pdf, dxf):
    """The gate reads originals; the ledger only rechecks receipt integrity."""
    assert gate["pdf_identity_policy"] == ledger["gate_pdf_identity_policy"] == "strict-native-literal/v2"
    assert gate["register_sha256"] == release_closure.sha(register)
    assert gate["bindings_sha256"] == release_closure.sha(bindings)
    expected = {PDF: release_closure.sha(pdf), DXF: release_closure.sha(dxf)}
    assert {f["filename"]: f["sha256"] for f in gate["input_files"]} == expected
    for sheet in gate["sheets"]:
        for evidence in sheet["evidence"].values():
            assert evidence["file_sha256"] == expected[evidence["filename"]]
    assert ledger["source_bindings"]["gate_json_sha256"] == release_closure.sha(json_bytes(gate))
    assert ledger["source_bindings"]["gate_report_sha256"] == gate["report_sha256"]
    boundaries = ledger["verification_boundaries"]
    assert boundaries["gate_receipt_integrity_checked"] and boundaries["tabular_output_bytes_rechecked"]
    assert not boundaries["drawing_artifact_bytes_rechecked"] and not boundaries["original_tabular_source_bytes_rechecked"]
    assert not boundaries["receipt_authorship_authenticated"] and not boundaries["impact_scope_completeness_verified"]


def run(inputs,out):
    fresh_dir(out)
    c=json.loads((inputs/"closure-config.json").read_bytes());contract,maps=c["contract"],c["mappings"]
    files=[(name,(inputs/name).read_bytes()) for name in maps]
    register=(inputs/"sheet-register.csv").read_bytes();bindings=(inputs/"sheet-bindings.csv").read_bytes()
    links=(inputs/"change-links.csv").read_bytes();cfg=json.loads((inputs/"gate-config.json").read_bytes())
    pdf,dxf=(inputs/PDF).read_bytes(),(inputs/DXF).read_bytes()
    timings={}
    start=time.perf_counter()
    review=release_closure.preview(files,contract,maps)
    assert len(review["proposals"])==5 and not review["blockers"],review
    assert len(review["coverage"])==6
    blob=release_closure.export(files,contract,maps,confirm(review))
    receipt=check_copies(blob)
    timings["closure_preview_export_recheck_ms"]=round((time.perf_counter()-start)*1000,1)
    start=time.perf_counter()
    gate=issue_gate.verify(register,bindings,[(PDF,pdf),(DXF,dxf)],cfg)
    assert gate["status"]=="document_metadata_verified" and gate["counts"]["metadata_verified"]==2,gate
    ledger=release_ledger.build(blob,json_bytes(gate),register,links)["manifest"]
    check_strict_gate(gate,ledger,register,bindings,pdf,dxf)
    assert ledger["status"]=="human_drawing_review_required" and not ledger["professional_approval"]
    assert ledger["counts"]["drawing_content_reviewed"]==0 and ledger["counts"]["role_checks"]==6
    timings["gate_ledger_ms"]=round((time.perf_counter()-start)*1000,1)
    start=time.perf_counter()
    fields=pdf_change_proof.verify(blob,[(PDF,pdf)],proof_request(receipt,pdf))
    assert [r["status"] for r in fields["fields"]]==["old_value_observed","new_value_observed"],fields
    assert fields["status"]=="pdf_fields_review_required" and not fields["whole_drawing_content_verified"]
    fresh_pdf=pdf_bytes(correct_a=True)
    fresh_fields=pdf_change_proof.verify(blob,[(PDF,fresh_pdf)],proof_request(receipt,fresh_pdf))
    assert fresh_fields["status"]=="declared_pdf_fields_current" and not fresh_fields["whole_drawing_content_verified"]
    fresh_register=register_bytes(fresh_pdf,dxf)
    fresh_gate=issue_gate.verify(fresh_register,bindings,[(PDF,fresh_pdf),(DXF,dxf)],cfg)
    assert fresh_gate["status"]=="document_metadata_verified"
    fresh_ledger=release_ledger.build(blob,json_bytes(fresh_gate),fresh_register,links)["manifest"]
    check_strict_gate(fresh_gate,fresh_ledger,fresh_register,bindings,fresh_pdf,dxf)
    assert fresh_ledger["status"]=="human_drawing_review_required" and not fresh_ledger["professional_approval"]
    assert fresh_ledger["counts"]["drawing_content_reviewed"]==0
    timings["pdf_two_field_proofs_ms"]=round((time.perf_counter()-start)*1000,1)

    negative={}
    def check_block(name,f,m,reason):
        p=release_closure.preview(f,contract,m)
        assert reason in {x["reason"] for x in p["blockers"]},p
        fail_export(f,contract,m,confirm(p));negative[name]=p
    missing=[(n,b) for n,b in files if n!=SPEC]
    missing_maps={n:m for n,m in maps.items() if n!=SPEC}
    check_block("missing_required_spec",missing,missing_maps,"missing_artifact")
    collision=copy.deepcopy(maps);collision[QUOTE]["aliases"][B]="Q-OLD-7"
    check_block("aliased_two_canonical_ids",files,collision,"alias_collision")
    double_claim=[(n,b+(A+";"+OLD_A+";2;duplicate canonical alias claim\n").encode() if n==QUOTE else b) for n,b in files]
    check_block("canonical_and_alias_simultaneous",double_claim,maps,"alias_and_original_present")
    conflict=[(n,b.replace(b"DEMO-MINT-ONE;2;",b"DEMO-MINT-OTHER;2;") if n==QUOTE else b) for n,b in files]
    check_block("conflicting_quote_model",conflict,maps,"conflicting_value")
    # A supplier silently renames the file. Old mapping should be rejected,
    # explicit rebound mapping works (same source hash, new exact filename).
    renamed="renamed-dealer-issue.csv"
    rename_files=[(renamed if n==QUOTE else n,b) for n,b in files]
    try:release_closure.preview(rename_files,contract,maps)
    except ValueError:negative["renamed_unbound"]={"blocked":True}
    else:raise AssertionError("Stale filename mapping accepted")
    rename_maps={renamed if n==QUOTE else n:m for n,m in maps.items()}
    rebound=release_closure.preview(rename_files,contract,rename_maps)
    assert not rebound["blockers"] and len(rebound["proposals"])==5
    fail_export(rename_files,contract,rename_maps,confirm(review))
    rebound_blob=release_closure.export(rename_files,contract,rename_maps,confirm(rebound))
    release_ledger.closure_contents(rebound_blob)
    negative["renamed_explicit_rebind_requires_fresh_confirmation"]={"blocked_old_confirmation":True,"rebound_export_verified":True,"new_preview":rebound["preview_sha256"]}
    # A vendor renumbers the equipment line, not the canonical approved fact.
    # Old alias is missing; only explicitly remapped local ID may be used.
    renumbered=[(n,b.replace(b"Q-OLD-7;",b"Q-NEW-37;") if n==QUOTE else b) for n,b in files]
    check_block("renumbered_local_id_unmapped",renumbered,maps,"missing_id")
    new_alias=copy.deepcopy(maps);new_alias[QUOTE]["aliases"][A]="Q-NEW-37"
    renamed_preview=release_closure.preview(renumbered,contract,new_alias)
    assert not renamed_preview["blockers"] and len(renamed_preview["proposals"])==5
    fail_export(renumbered,contract,new_alias,confirm(review))
    release_ledger.closure_contents(release_closure.export(renumbered,contract,new_alias,confirm(renamed_preview)))
    negative["renumbered_local_id_unmapped"]["explicit_rebind_export_verified"]=True
    # Unrelated change alone also changes source identity and invalidates preview.
    changed=[(n,b.replace(b"existing terms",b"updated note") if n==QUOTE else b) for n,b in files]
    assert not release_closure.preview(changed,contract,maps)["blockers"]
    fail_export(changed,contract,maps,confirm(review))
    negative["source_bytes_changed_after_confirmation"]={"blocked":True}
    # Source-bound output archive must reject altered copies even if filenames fit.
    modified=io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(blob)) as original,zipfile.ZipFile(modified,"w",zipfile.ZIP_DEFLATED) as replacement:
        for name in original.namelist():
            content=original.read(name)
            if name=="copies/"+QUOTE:content=content.replace(NEW_A.encode(),OLD_A.encode())
            replacement.writestr(name,content)
    try:release_ledger.build(modified.getvalue(),json_bytes(gate),register,links)
    except ValueError:negative["altered_emitted_copy_after_receipt"]={"blocked":True}
    else:raise AssertionError("Ledger accepted mutated output archive")
    # Same title/equipment labels, different bytes: old register and proof must fail.
    different_pdf=pdf_bytes(note="another note")
    wrong_hash=issue_gate.verify(register,bindings,[(PDF,different_pdf),(DXF,dxf)],cfg)
    assert wrong_hash["status"]=="document_metadata_review_required"
    assert "file_hash_mismatch" in {x["reason"] for s in wrong_hash["sheets"] for x in s["issues"]}
    bad_manifest=release_ledger.build(blob,json_bytes(wrong_hash),register,links)["manifest"]
    assert bad_manifest["status"]=="blocked"
    negative["exact_sheet_hash_mismatch"]=wrong_hash
    wrong_proof=pdf_change_proof.verify(blob,[(PDF,different_pdf)],proof_request(receipt,pdf))
    assert all(x["status"]=="source_hash_mismatch" for x in wrong_proof["fields"])
    negative["exact_pdf_field_source_mismatch"]=wrong_proof
    stale_pdf=pdf_bytes(stale_title=True)
    stale_register=register_bytes(stale_pdf,dxf)
    stale_gate=issue_gate.verify(stale_register,bindings,[(PDF,stale_pdf),(DXF,dxf)],cfg)
    assert "revision_mismatch" in {x["reason"] for s in stale_gate["sheets"] for x in s["issues"]}
    assert release_ledger.build(blob,json_bytes(stale_gate),stale_register,links)["manifest"]["status"]=="blocked"
    negative["stale_title_fresh_hash"]=stale_gate
    stale_links=links.replace(b"SYN-ISSUE-A,R2",b"SYN-ISSUE-A,R0")
    assert release_ledger.build(blob,json_bytes(gate),register,stale_links)["manifest"]["status"]=="blocked"
    negative["stale_change_sheet_binding"]={"blocked":True}
    # Independently labeled literal-scope truth, not inferred from the output:
    # five stale native cells, one previously current cell; one stale PDF note,
    # one current PDF note; all whole drawing content remains unreviewed.
    gt=[];obs=[]
    for cid in (A,B):
        for role in ROLES:
            check=f"{cid}:{role}"
            expected="clear" if cid==B and role=="schedule" else "finding"
            gt.append({"check":check,"eligible":True,"critical":True,"expected":expected,
                       "finding_type":"update_required" if expected=="finding" else None,"reference":"independent fixture definition"})
    for r in review["coverage"]:
        status=r["status"];assert status in ("proposed","already_current")
        obs.append({"check":f'{r["canonical_id"]}:{r["role"]}',"outcome":"finding" if status=="proposed" else "clear",
                    "finding_type":"update_required" if status=="proposed" else None,"reference":r["file"]})
    for i,cid in enumerate((A,B)):
        gt.append({"check":cid+":pdf_note","eligible":True,"critical":True,"expected":"finding" if i==0 else "clear",
                   "finding_type":"old_value_observed" if i==0 else None,"reference":"original invented note truth"})
        rr=fields["fields"][i]
        obs.append({"check":cid+":pdf_note","outcome":"finding" if rr["status"]=="old_value_observed" else "clear",
                    "finding_type":"old_value_observed" if rr["status"]=="old_value_observed" else None,"reference":PDF})
        gt.append({"check":cid+":dxf_note","eligible":False,"critical":True,"expected":"finding" if i==0 else "clear",
                   "finding_type":"old_value_observed" if i==0 else None,"reference":"fixture independent DXF note truth; metadata gate does not read it"})
        obs.append({"check":cid+":dxf_note","outcome":"deferred","finding_type":None,"reference":"ledger human review pending"})
    scored=quality(gt,obs)
    assert scored["eligible"]==8 and scored["tp"]==6 and scored["tn"]==2 and scored["fp"]==0 and scored["fn"]==0
    assert len(scored["critical_unresolved"])==1 and not scored["critical_silent_errors"]
    for name,data in {"closure-preview.json":review,"metadata-gate.json":gate,"ledger.json":ledger,
                      "pdf-field-proof.json":fields,"pdf-field-proof-corrected.json":fresh_fields,"ledger-after-corrected-pdf.json":fresh_ledger,
                      "negative-cases.json":negative,"truth-and-observations.json":{"kind":"synthetic","truth":gt,"observations":obs}}.items():
        (out/name).write_bytes(json_bytes(data))
    (out/"closure.zip").write_bytes(blob)
    summary={"synthetic":True,"actual_customer_data":False,"approved_professional_identity":False,
              "changes":2,"role_instances":6,"closure_proposals":5,"already_current":1,"metadata_matched_links":2,
              "gate_pdf_identity_policy":gate["pdf_identity_policy"],"whole_drawing_reviews":0,"deferred_dxf_notes":2,"selected_pdf_notes":{"stale":1,"current":1},"negative_cases":sorted(negative),
              "quality":scored,"full_release_complete":False,"machine_timings_ms":timings,"commercial_validation":False,
              "limitations":"Invented literal tokens/input formats only. No geometry, utility engineering, equipment equivalence, safety, legal/technical approval, actual human time or willingness to pay."}
    (out/"benchmark.json").write_bytes(json_bytes(summary))
    return summary


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--inputs",type=Path,required=True);p.add_argument("--output",type=Path,required=True)
    p.add_argument("--generate-inputs",action="store_true")
    args=p.parse_args()
    if args.generate_inputs:generate_inputs(args.inputs)
    print(json.dumps(run(args.inputs,args.output),indent=2))


if __name__=="__main__":main()
