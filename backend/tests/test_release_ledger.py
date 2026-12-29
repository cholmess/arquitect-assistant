import csv
import io
import json
import zipfile

import pytest
from fastapi.testclient import TestClient

from app.core import release_ledger as ledger, release_closure as closure, issue_gate
from tests.test_release_closure import inputs, confirm
from tests.test_issue_gate import reg, BIND, CFG, pdf, dxf


MAP=b"canonical_id,field,sheet_id,sheet_revision\nP-01,material,A101,B\n"


def fixture(extra=False):
    files, contract, mappings = inputs()
    blob = closure.export(files, contract, mappings, confirm(closure.preview(files, contract, mappings)))
    register = reg()
    artifacts = [("a.pdf", pdf(extra=extra)), ("a.dxf",dxf())]
    report = issue_gate.verify(register, BIND, artifacts, CFG)
    return blob, json.dumps(report).encode(), register, MAP


def update_zip(blob, fn):
    with zipfile.ZipFile(io.BytesIO(blob)) as z:
        items = {n:z.read(n) for n in z.namelist()}
    fn(items)
    out = io.BytesIO()
    with zipfile.ZipFile(out,"w",zipfile.ZIP_DEFLATED) as z:
        for n,b in items.items():z.writestr(n,b)
    return out.getvalue()


def rehash_json(raw, key, change):
    obj=json.loads(raw);change(obj);obj.pop(key);obj[key]=ledger.digest(obj)
    return json.dumps(obj).encode()


def test_actual_receipts_join_but_never_approve_drawing_content():
    result=ledger.build(*fixture())
    m=result["manifest"]
    assert m["status"]=="human_drawing_review_required"
    assert m["professional_approval"] is False
    assert m["counts"]=={"changes":1,"role_checks":3,"sheet_links":1,"metadata_matched_links":1,"drawing_content_reviewed":0,"blockers":0}
    assert m["cases"][0]["sheet_links"][0]["drawing_content_status"]=="not_reviewed"
    assert all(r["status"]=="already_current" for r in m["cases"][0]["roles"])
    ledger.checked_hash(m,"manifest_sha256")
    row=next(csv.DictReader(io.StringIO(result["checklist_csv"])))
    assert row["manifest_sha256"]==m["manifest_sha256"]
    assert row["human_decision"]==row["human_evidence_ref"]==""
    assert row["pdf_sha256"] and row["dxf_sha256"]
    assert ledger.build(*fixture())["manifest"]["status"]==m["status"]


def test_mapping_template_and_missing_or_stale_links():
    c,g,r,m=fixture()
    t=ledger.template(c)
    assert t["changes"]==1
    assert t["closure_archive_sha256"]==closure.sha(c)
    assert t["change_rows"]==[{"canonical_id":"P-01","field":"material","old":"PVC","new":'HDPE "A"',"unit":"texto"}]
    result=ledger.build(c,g,r,t["mapping_template_csv"].encode())["manifest"]
    assert result["status"]=="blocked"
    assert {"reason":"missing_sheet_mapping","canonical_id":"P-01","field":"material"} in result["blockers"]
    stale=ledger.build(c,g,r,m.replace(b"A101,B",b"A101,A"))["manifest"]
    assert stale["blockers"][0]["reason"]=="stale_or_conflicting_sheet_revision"
    missing=ledger.build(c,g,r,m.replace(b"A101,B",b"X101,B"))["manifest"]
    assert missing["blockers"][0]["reason"]=="missing_current_sheet"
    with pytest.raises(ValueError,match="duplicado"):
        ledger.build(c,g,r,m+b"P-01,material,A101,A\n")


def test_valid_but_incomplete_gate_blocks_whole_package_even_if_mapped_sheet_matched():
    result=ledger.build(*fixture(extra=True))["manifest"]
    assert result["status"]=="blocked"
    assert result["counts"]["metadata_matched_links"]==1
    assert result["blockers"][0]["reason"]=="gate_package_review_required"


def test_tampered_copy_and_gate_and_stale_register_rejected():
    c,g,r,m=fixture()
    changed=update_zip(c,lambda parts:parts.update({"copies/schedule.csv":parts["copies/schedule.csv"].replace(b"HDPE",b"ABS")}))
    with pytest.raises(ValueError,match="Copias emitidas"):
        ledger.build(changed,g,r,m)
    fake=json.loads(g);fake["status"]="document_metadata_review_required"
    with pytest.raises(ValueError,match="Hash"):
        ledger.build(c,json.dumps(fake).encode(),r,m)
    with pytest.raises(ValueError,match="registro actual"):
        ledger.build(c,g,r.replace(b",B",b",C"),m)


def test_rehashed_inconsistent_gate_and_closure_receipts_rejected():
    c,g,r,m=fixture()
    fake=rehash_json(g,"report_sha256",lambda x:x["sheets"][0]["evidence"]["pdf"]["revision"].update(value="A",text="REV A"))
    with pytest.raises(ValueError,match="Estado de lámina"):
        ledger.build(c,fake,r,m)
    fake=rehash_json(g,"report_sha256",lambda x:x["sheets"][0]["evidence"]["pdf"].update(file_sha256="0"*64))
    with pytest.raises(ValueError,match="archivo/vínculo"):
        ledger.build(c,fake,r,m)
    def change_receipt(parts):
        parts["closure-evidence.json"]=rehash_json(parts["closure-evidence.json"],"receipt_sha256",lambda x:x["confirmation"].update(approved_proposal_ids=[]))
    with pytest.raises(ValueError,match="Confirmación"):
        ledger.build(update_zip(c,change_receipt),g,r,m)
    def inject_extra(parts):parts["copies/extra.csv"]=b"A,B\nC,D"
    with pytest.raises(ValueError,match="Copias emitidas"):
        ledger.build(update_zip(c,inject_extra),g,r,m)


def test_api_accepts_actual_artifacts_and_reports_bad_inputs_as_422():
    from main import app
    c,g,r,m=fixture()
    client=TestClient(app)
    files={"closure":("closure.zip",c),"gate":("control.json",g),"register":("register.csv",r),"mapping":("links.csv",m)}
    a=client.post("/api/v1/release-ledger/build",files=files)
    assert a.status_code==200,a.text
    assert a.json()["manifest"]["status"]=="human_drawing_review_required"
    a=client.post("/api/v1/release-ledger/template",files={"closure":files["closure"]})
    assert a.status_code==200,a.text
    files["gate"]=("bad.json",b"{}")
    assert client.post("/api/v1/release-ledger/build",files=files).status_code==422


def test_many_to_many_mapping_and_review_count_are_explicit():
    import fitz,ezdxf
    files,contract,mappings=inputs()
    contract["changes"].append({"id":"P-02","field":"material","old":"PVC","new":"HDPE","unit":"texto","required_roles":["schedule"]})
    c=closure.export(files,contract,mappings,confirm(closure.preview(files,contract,mappings)))
    register=b"sheet_id,discipline,sheet_revision\nA101,arquitectura,B\nA102,electricidad,C\n"
    binding=b"sheet_id,pdf_file,pdf_page,dxf_file,dxf_layout\nA101,a.pdf,1,a.dxf,SHEET1\nA102,a.pdf,2,a.dxf,SHEET2\n"
    p=fitz.open()
    d=ezdxf.new("R2018");title=d.blocks.new("TITLE");title.add_attdef("SHEET",(0,0),height=3);title.add_attdef("REV",(0,5),height=3)
    for num,code,rev in [(1,"A101","B"),(2,"A102","C")]:
        q=fitz.open(stream=pdf(code=code,rev=rev),filetype="pdf");p.insert_pdf(q);q.close()
        d.layouts.new("SHEET"+str(num)).add_blockref("TITLE",(0,0)).add_auto_attribs({"SHEET":code,"REV":rev})
    out=io.StringIO();d.write(out);a=p.tobytes();p.close()
    report=issue_gate.verify(register,binding,[("a.pdf",a),("a.dxf",out.getvalue().encode())],CFG)
    assert report["status"]=="document_metadata_verified"
    mapping=MAP+b"P-01,material,A102,C\nP-02,material,A101,B\n"
    result=ledger.build(c,json.dumps(report).encode(),register,mapping)
    assert result["manifest"]["counts"]=={"changes":2,"role_checks":4,"sheet_links":3,"metadata_matched_links":3,"drawing_content_reviewed":0,"blockers":0}
    assert len(list(csv.DictReader(io.StringIO(result["checklist_csv"]))))==3


def test_pre_visibility_gate_receipt_is_not_accepted_even_if_rehashed():
    c,g,r,m=fixture()
    fake=rehash_json(g,"report_sha256",lambda x:x["sheets"][0]["evidence"]["pdf"]["code"].pop("visibility"))
    with pytest.raises(ValueError,match="control de visibilidad"):
        ledger.build(c,fake,r,m)


def test_csv_checklist_neutralizes_formula_like_names_without_changing_json():
    assert ledger.csv_text(["name"],[{"name":"＝SUM(A1:A2)"},{"name":"\ufeff=1"}]).splitlines()[1:]==["'＝SUM(A1:A2)","'\ufeff=1"]


def test_gate_browser_json_roundtrip_preserves_original_evidence_hash():
    c,g,r,m=fixture()
    def js_numbers(obj):
        if isinstance(obj,float) and obj.is_integer():return int(obj)
        if isinstance(obj,list):return [js_numbers(v) for v in obj]
        if isinstance(obj,dict):return {k:js_numbers(v) for k,v in obj.items()}
        return obj
    browser=json.dumps(js_numbers(json.loads(g))).encode()
    assert browser!=g
    result=ledger.build(c,browser,r,m)
    assert result["manifest"]["source_bindings"]["gate_report_sha256"]==json.loads(g)["report_sha256"]
    assert result["manifest"]["source_bindings"]["gate_json_sha256"]==closure.sha(browser)
    ledger.checked_hash(json.loads(result["manifest_json"]),"manifest_sha256")
    tampered=json.loads(browser);tampered["sheets"][0]["evidence"]["pdf"]["page_width_pt"]=401
    with pytest.raises(ValueError,match="Hash"):
        ledger.build(c,json.dumps(tampered).encode(),r,m)


def native_fixture():
    from openpyxl import Workbook
    from docx import Document
    book=Workbook();ws=book.active;ws.title="Equipos"
    ws.append(["Cuadro de equipos"]);ws.append(["ID","Modelo","Unidad"]);ws.append(["P-01","MX-A","texto"]);ws.append(["P-02","MX-C","texto"])
    x=io.BytesIO();book.save(x)
    doc=Document();doc.add_heading("Especificaciones",1)
    table=doc.add_table(rows=3,cols=3)
    for i,row in enumerate([["ID","Modelo","Unidad"],["P-01","MX-A","texto"],["P-02","MX-C","texto"]]):
        for j,value in enumerate(row):table.cell(i,j).text=value
    w=io.BytesIO();doc.save(w)
    files=[("equipos.xlsx",x.getvalue()),("eett.docx",w.getvalue()),("boq.csv",b"ID,Modelo,Unidad\nP-01,MX-A,texto\n")]
    contract={"approved":True,"approved_by":"Profesional","approval_ref":"CO-NATIVE",
              "changes":[{"id":"P-01","field":"model","old":"MX-A","new":"MX-B","unit":"texto","required_roles":["schedule","boq","spec_register"]}]}
    mappings={
      "equipos.xlsx":{"role":"schedule","worksheet":"Equipos","header_row":2,"id_column":"ID","aliases":{},
                      "fields":{"model":{"value_column":"Modelo","unit_column":"Unidad"}}},
      "eett.docx":{"role":"spec_register","table_index":1,"header_row":1,"id_column":"ID","aliases":{},
                   "fields":{"model":{"value_column":"Modelo","unit_column":"Unidad"}}},
      "boq.csv":{"role":"boq","delimiter":",","id_column":"ID","aliases":{},
                  "fields":{"model":{"value_column":"Modelo","unit_column":"Unidad"}}}
    }
    report=closure.preview(files,contract,mappings)
    assert not report["blockers"],report
    c=closure.export(files,contract,mappings,confirm(report))
    _,g,r,_=fixture()
    return c,g,r,MAP.replace(b"material",b"model")


def test_mixed_xlsx_docx_csv_reopens_native_bytes_and_exposes_cell_coordinates():
    result=ledger.build(*native_fixture())
    m=result["manifest"]
    assert m["status"]=="human_drawing_review_required" and not m["professional_approval"]
    roles={r["role"]:r for r in m["cases"][0]["roles"]}
    assert roles["schedule"]["worksheet"]=="Equipos" and roles["schedule"]["cell_reference"]=="B3"
    assert roles["spec_register"]["table_index"]==1 and roles["spec_register"]["table_row"]==2 and roles["spec_register"]["cell_column"]==2
    assert all(r["observed"]=="MX-B" and r["observed_unit"]=="texto" for r in roles.values())
    row=next(csv.DictReader(io.StringIO(result["checklist_csv"])))
    assert "Equipos!B3" in row["role_cell_refs"] and "tabla 1, fila 2, columna 2" in row["role_cell_refs"]
    assert row["drawing_content_status"]=="not_reviewed"


def forged_native_output(parts, filename, transform):
    """Rehash attacker-modified output and receipt, while retaining false claim of closure."""
    name="copies/"+filename
    parts[name]=transform(parts[name])
    receipt=json.loads(parts["closure-evidence.json"])
    new_sha=closure.sha(parts[name])
    receipt["outputs"][filename]={"sha256":new_sha,"bytes":len(parts[name])}
    verification=receipt["verification"]
    verification["sources"][filename]["sha256"]=new_sha
    for row in verification["coverage"]:
        if row["file"]==filename:row["sha256"]=new_sha
    verification.pop("preview_sha256")
    verification["preview_sha256"]=ledger.digest(verification)
    receipt.pop("receipt_sha256");receipt["receipt_sha256"]=ledger.digest(receipt)
    parts["closure-evidence.json"]=json.dumps(receipt).encode()


@pytest.mark.parametrize("filename,change",[
    ("equipos.xlsx","stale_value"),
    ("eett.docx","stale_value"),
    ("equipos.xlsx","wrong_unit"),
    ("eett.docx","wrong_unit"),
    ("equipos.xlsx","wrong_coordinate"),
])
def test_native_stale_values_units_and_coordinates_reject_even_if_receipt_rehashed(filename,change):
    c,g,r,m=native_fixture()
    def transform(blob):
        if filename.endswith(".xlsx"):
            book=closure.Workbook(blob,"Equipos",2)
            if change=="wrong_coordinate":
                # Swap the two data rows using valid scalar edits. Desired value and
                # unit still appear, but no longer at the reviewed physical record.
                return book.patch([(1,0,"P-02"),(1,1,"MX-C"),(2,0,"P-01"),(2,1,"MX-B")])
            return book.patch([(1,1,"MX-A")] if change=="stale_value" else [(1,2,"kg")])
        table=closure.DocxTable(blob,1,1)
        return table.patch([(1,1,"MX-A")] if change=="stale_value" else [(1,2,"kg")])
    changed=update_zip(c,lambda parts:forged_native_output(parts,filename,transform))
    with pytest.raises(ValueError,match="relectura de copias"):
        ledger.build(changed,g,r,m)


def test_native_zip_hash_and_outer_package_ambiguity_fail_closed():
    c,g,r,m=native_fixture()
    changed=update_zip(c,lambda parts:parts.update({"copies/equipos.xlsx":parts["copies/equipos.xlsx"]+b"tampered"}))
    with pytest.raises(ValueError,match="Copias emitidas"):
        ledger.build(changed,g,r,m)
    with pytest.raises(ValueError,match="Directorio"):
        ledger.build(c+b"trailing payload",g,r,m)
    out=io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(c)) as src,zipfile.ZipFile(out,"w") as dst:
        for n in src.namelist():dst.writestr(n,src.read(n))
        dst.writestr("copies/EQUIPOS.xlsx",src.read("copies/equipos.xlsx"))
    with pytest.raises(ValueError,match="Inventario"):
        ledger.build(out.getvalue(),g,r,m)


def test_old_csv_receipt_limitation_prose_does_not_break_evidence():
    c,g,r,m=fixture()
    def old(parts):
        receipt=json.loads(parts["closure-evidence.json"])
        for k in ["preview","verification"]:
            report=receipt[k];report["limitations"]=["Older CSV-only description."]
            report.pop("preview_sha256");report["preview_sha256"]=ledger.digest(report)
        receipt["confirmation"]["preview_sha256"]=receipt["preview"]["preview_sha256"]
        receipt.pop("receipt_sha256");receipt["receipt_sha256"]=ledger.digest(receipt)
        parts["closure-evidence.json"]=json.dumps(receipt).encode()
    assert ledger.build(update_zip(c,old),g,r,m)["manifest"]["status"]=="human_drawing_review_required"


def test_native_receipt_fails_actionably_without_adapters(monkeypatch):
    c,g,r,m=native_fixture()
    monkeypatch.delattr(closure,"Workbook")
    with pytest.raises(ValueError,match="adaptadores nativos"):
        ledger.build(c,g,r,m)


@pytest.mark.parametrize("case",["unmapped_page","unsupported_file","binding_hash","binding_reroute","bbox_outside","display_box","duplicate_handle","missing_inventory"])
def test_gate_self_rehashed_inconsistency_is_rejected(case):
    c,g,r,m=fixture(extra=case=="unmapped_page")
    if case=="unsupported_file":
        report=issue_gate.verify(r,BIND,[("a.pdf",pdf()),("a.dxf",dxf()),("extra.pdf",b"bad")],CFG)
        g=json.dumps(report).encode()
    def alter(report):
        if case=="unmapped_page":
            report["unmapped"]=[];report["counts"]["unmapped_pages_layouts"]=0;report["status"]="document_metadata_verified"
        elif case=="unsupported_file":
            report["unsupported"]=[];report["counts"]["unsupported_files"]=0;report["status"]="document_metadata_verified"
        elif case=="binding_hash":
            report["bindings_sha256"]="0"*64
        elif case=="binding_reroute":
            report["sheets"][0]["binding"]["pdf_page"]=2
            report["sheets"][0]["evidence"]["pdf"]["page"]=2
        elif case=="bbox_outside":
            report["sheets"][0]["evidence"]["pdf"]["code"]["bbox_pt"]=[5000,5000,5001,5001]
        elif case=="display_box":
            report["sheets"][0]["evidence"]["pdf"]["code"]["text_bbox_display_pt"]=[10,10,11,11]
        elif case=="duplicate_handle":
            ev=report["sheets"][0]["evidence"]["dxf"]
            ev["revision"]["attribute_handle"]=ev["code"]["attribute_handle"]
        else:
            report.pop("artifact_inventory")
    changed=rehash_json(g,"report_sha256",alter)
    with pytest.raises(ValueError):
        ledger.build(c,changed,r,m)


def _rehash_closure_history(parts, changed_hashes):
    receipt=json.loads(parts["closure-evidence.json"])
    p=receipt["preview"];old2new={}
    for name,value in changed_hashes.items():
        p["sources"][name]["sha256"]=value
    for q in p["proposals"]:
        old=q.pop("proposal_id")
        if q["file"] in changed_hashes:q["sha256"]=changed_hashes[q["file"]]
        q["proposal_id"]=ledger.digest(q);old2new[old]=q["proposal_id"]
    for row in p["coverage"]:
        if row["file"] in changed_hashes:row["sha256"]=changed_hashes[row["file"]]
        if "proposal_id" in row:row["proposal_id"]=old2new[row["proposal_id"]]
    p.pop("preview_sha256");p["preview_sha256"]=ledger.digest(p)
    receipt["confirmation"]["preview_sha256"]=p["preview_sha256"]
    receipt["confirmation"]["approved_proposal_ids"]=[q["proposal_id"] for q in p["proposals"]]
    receipt.pop("receipt_sha256");receipt["receipt_sha256"]=ledger.digest(receipt)
    parts["closure-evidence.json"]=json.dumps(receipt).encode()


def test_rehashed_closure_prior_independence_and_change_hash_semantics():
    c,g,r,m=native_fixture()
    def identical(parts):
        receipt=json.loads(parts["closure-evidence.json"])
        _rehash_closure_history(parts,{n:"0"*64 for n in receipt["preview"]["sources"]})
    with pytest.raises(ValueError,match="fuentes idénticas"):
        ledger.build(update_zip(c,identical),g,r,m)
    def unchanged_changed_file(parts):
        receipt=json.loads(parts["closure-evidence.json"])
        _rehash_closure_history(parts,{"equipos.xlsx":receipt["outputs"]["equipos.xlsx"]["sha256"]})
    with pytest.raises(ValueError,match="origen/destino"):
        ledger.build(update_zip(c,unchanged_changed_file),g,r,m)


def test_rotated_cropped_gate_evidence_transforms_through_ledger():
    import fitz
    c,_,r,m=fixture()
    d=fitz.open(stream=pdf(),filetype="pdf");p=d[0];p.set_cropbox(fitz.Rect(20,30,380,300));p.set_rotation(90)
    def normalized(x0,y0,x1,y1):
        q=fitz.Rect(x0,y0,x1,y1)*p.rotation_matrix
        return [q.x0/p.rect.width,q.y0/p.rect.height,q.x1/p.rect.width,q.y1/p.rect.height]
    cfg={**CFG,"pdf_code_box":normalized(250,213,350,238),"pdf_revision_box":normalized(250,239,350,260)}
    report=issue_gate.verify(r,BIND,[("a.pdf",d.tobytes()),("a.dxf",dxf())],cfg);d.close()
    assert report["status"]=="document_metadata_verified"
    assert ledger.build(c,json.dumps(report).encode(),r,m)["manifest"]["status"]=="human_drawing_review_required"


def test_fully_reforged_inventory_is_not_authenticity_positive_control():
    # The ledger does not receive actual drawings. An attacker who changes
    # *all* correlated gate claims can omit a real page; the result must
    # explicitly stay unapproved with drawing content not reviewed.
    c,g,r,m=fixture(extra=True)
    def forge(report):
        report["unmapped"]=[];report["counts"]["unmapped_pages_layouts"]=0;report["status"]="document_metadata_verified"
        next(f for f in report["artifact_inventory"] if f["format"]=="pdf")["page_count"]=1
    fake=rehash_json(g,"report_sha256",forge)
    result=ledger.build(c,fake,r,m)["manifest"]
    assert result["status"]=="human_drawing_review_required"
    assert result["professional_approval"] is False
    assert result["approval"]["identity_verified"] is False
    assert result["counts"]["drawing_content_reviewed"]==0
    assert "not supplied" in result["scope"]["drawing_metadata"]


@pytest.mark.parametrize("case",["omitted","duplicated"])
def test_rehashed_preview_coverage_cannot_omit_or_duplicate_roles(case):
    c,g,r,m=native_fixture()
    def alter(parts):
        receipt=json.loads(parts["closure-evidence.json"])
        p=receipt["preview"]
        if case=="omitted":p["coverage"].pop()
        else:p["coverage"].append(p["coverage"][0])
        p.pop("preview_sha256");p["preview_sha256"]=ledger.digest(p)
        receipt["confirmation"]["preview_sha256"]=p["preview_sha256"]
        receipt.pop("receipt_sha256");receipt["receipt_sha256"]=ledger.digest(receipt)
        parts["closure-evidence.json"]=json.dumps(receipt).encode()
    with pytest.raises(ValueError,match="Cobertura"):
        ledger.build(update_zip(c,alter),g,r,m)


@pytest.mark.parametrize("filename",["equipos.xlsx","eett.docx"])
def test_rehashed_native_output_hidden_dependencies_cannot_pass(filename):
    c,g,r,m=native_fixture()
    def transform(blob):
        out=io.BytesIO()
        if filename.endswith(".xlsx"):
            from openpyxl import load_workbook
            book=load_workbook(io.BytesIO(blob))
            book.create_sheet("hidden dependency")["A1"]="=Equipos!B3"
            book["hidden dependency"].sheet_state="hidden"
            book.save(out)
        else:
            from docx import Document
            doc=Document(io.BytesIO(blob))
            doc.tables[0].cell(1,1).paragraphs[0].runs[0].font.hidden=True
            doc.save(out)
        return out.getvalue()
    forged=update_zip(c,lambda parts:forged_native_output(parts,filename,transform))
    with pytest.raises(ValueError,match="relectura de copias"):
        ledger.build(forged,g,r,m)


def test_legacy_gate_is_historical_only_and_cannot_build_current_ledger():
    from app.core import receipt_inspector
    c,g,r,m=fixture()
    def legacy(report):
        report.pop("pdf_identity_policy")
        for s in report["sheets"]:
            for field in ("code","revision"):
                s["evidence"]["pdf"][field]["visibility"]=issue_gate.LEGACY_PDF_VISIBILITY
    old=rehash_json(g,"report_sha256",legacy)
    historical=receipt_inspector.inspect(old)
    assert historical["declared_status"]=="historical_pdf_identity_policy_review_required"
    assert historical["professional_approval"] is False
    with pytest.raises(ValueError,match="política estricta de identidad"):
        ledger.build(c,old,r,m)
    fake=rehash_json(old,"report_sha256",lambda x:x.update(pdf_identity_policy=issue_gate.PDF_IDENTITY_POLICY))
    with pytest.raises(ValueError,match="control de visibilidad"):
        ledger.build(c,fake,r,m)


def test_legacy_ledger_inspection_is_historical_not_upgraded():
    from app.core import receipt_inspector
    result=ledger.build(*fixture())
    current=result["manifest"]
    assert current["gate_pdf_identity_policy"]==issue_gate.PDF_IDENTITY_POLICY
    def historical(obj):
        obj.pop("gate_pdf_identity_policy")
        for case in obj["cases"]:
            for link in case["sheet_links"]:
                for field in ("code","revision"):
                    link["evidence"]["pdf"][field]["visibility"]=issue_gate.LEGACY_PDF_VISIBILITY
    old=rehash_json(json.dumps(current).encode(),"manifest_sha256",historical)
    inspected=receipt_inspector.inspect(old)
    assert inspected["declared_status"]=="historical_pdf_identity_policy_review_required"
    assert inspected["professional_approval"] is False
    assert receipt_inspector.inspect(result["manifest_json"].encode())["declared_status"]==current["status"]
