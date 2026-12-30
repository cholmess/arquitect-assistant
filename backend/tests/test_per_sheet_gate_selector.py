"""Explicit literal per-sheet selectors, generated native DXF and exact replay."""
import base64,copy,io,json
import ezdxf
import pytest
from app.core import issue_gate as gate,gate_binding_candidates as candidates,gate_source_reverification as replay,release_ledger as ledger,receipt_inspector
from tests.test_issue_gate import CFG,pdf,dxf,reg,BIND

CONFIG={k:v for k,v in CFG.items() if k!="dxf_block"}
CONFIG["dxf_selector_policy"]="per-sheet-exact/v1"
HEADER="sheet_id,pdf_file,pdf_page,dxf_file,dxf_layout,dxf_block\n"
NAMES=["OFFICE_3a41c599","OFFICE_785b0041","OFFICE_9cced28a","OFFICE_f7484812"]


def drawing(code,block,*,duplicate=False,hidden=False,other_model=False,model_selected=False,duplicate_tag=False,multi=False):
    doc=ezdxf.new("R2018")
    model=doc.modelspace()
    model.add_line((0,0),(12,8))  # ordinary auxiliary model geometry
    tb=doc.blocks.new(block)
    tb.add_attdef("SHEET",(0,0),height=3);tb.add_attdef("REV",(0,5),height=3)
    layout=model if model_selected else doc.layouts.new("SHEET")
    ref=layout.add_blockref(block,(0,0)).add_auto_attribs({"SHEET":code,"REV":"B"})
    if duplicate:layout.add_blockref(block,(100,0)).add_auto_attribs({"SHEET":code,"REV":"B"})
    if hidden:ref.dxf.invisible=1
    if duplicate_tag:ref.add_attrib("SHEET",code,(5,5))
    if multi:ref.dxf.row_count=2;ref.dxf.row_spacing=20
    if other_model:
        extra=doc.blocks.new("NOT_SELECTED")
        extra.add_attdef("REV",(0,0),height=3)
        model.add_blockref("NOT_SELECTED",(20,0)).add_auto_attribs({"REV":"Z"})
    out=io.StringIO();doc.write(out);return out.getvalue().encode(doc.output_encoding)


def fixture(*,with_pdf=False,replace_first=None):
    register="sheet_id,discipline,sheet_revision\n"
    rows=HEADER
    docs=[]
    for i,name in enumerate(NAMES,1):
        sid=f"A10{i}";register+=f"{sid},arquitectura,B\n"
        pf=f"a{i}.pdf" if with_pdf else ""
        rows+=f"{sid},{pf},{1 if with_pdf else ''},a{i}.dxf,SHEET,{name}\n"
        if with_pdf:docs.append((pf,pdf(code=sid)))
        docs.append((f"a{i}.dxf",replace_first if i==1 and replace_first is not None else drawing(sid,name)))
    return register.encode(),rows.encode(),docs


def raw(report):
    return json.dumps(report,ensure_ascii=False).encode()


def rehash(report):
    report.pop("report_sha256",None);report["report_sha256"]=ledger.digest(report)
    return raw(report)


def test_four_distinct_exact_native_selectors_are_observed_cad_only_not_complete():
    register,bindings,files=fixture()
    report=gate.verify(register,bindings,files,CONFIG)
    assert report["pdf_identity_policy"]=="strict-native-literal/v2"
    assert report["status"]=="document_metadata_review_required"
    assert report["counts"]=={"expected":4,"metadata_verified":0,"review_required":4,"unsupported_files":0,"unmapped_pages_layouts":0}
    assert [s["evidence"]["dxf"]["block"] for s in report["sheets"]]==NAMES
    assert all(s["evidence"]["dxf"]["code"]["status"]=="observed" and s["evidence"]["dxf"]["revision"]["status"]=="observed" and s["issues"]==[{"format":"pdf","reason":"missing_binding"}] for s in report["sheets"])
    v=replay.reverify(raw(report),register,list(reversed(files)))
    assert v["gate_status"]=="document_metadata_review_required" and v["professional_approval"] is False
    assert v["source_bindings"]["gate_report_sha256"]==report["report_sha256"]


def test_independent_clean_pdf_and_cad_get_only_metadata_then_exact_source_replay():
    register,bindings,files=fixture(with_pdf=True)
    report=gate.verify(register,bindings,files,CONFIG)
    assert report["counts"]["metadata_verified"]==4
    assert report["status"]=="document_metadata_verified"
    assert ledger.gate_report_contents(report,gate.expected_register(register))[0]==report
    proof=replay.reverify(raw(report),register,list(reversed(files)))
    assert proof["gate_status"]==report["status"] and proof["professional_approval"] is False
    assert proof["source_bindings"]["config_sha256"]==ledger.digest(CONFIG)
    details=receipt_inspector.gate_receipt(report)
    assert details["professional_approval"] is False and details["source_artifact_bytes_reread"] is False


@pytest.mark.parametrize("change,reason",[
    ({"duplicate":True},"ambiguous_titleblock"),
    ({"hidden":True},"hidden_titleblock"),
    ({"duplicate_tag":True},"code_ambiguous"),
    ({"multi":True},"ambiguous_titleblock"),
])
def test_existing_cad_abstention_unchanged(change,reason):
    register,bindings,files=fixture(replace_first=drawing("A101",NAMES[0],**change))
    report=gate.verify(register,bindings,files,CONFIG)
    assert {"format":"dxf","reason":reason} in report["sheets"][0]["issues"]
    assert report["status"]=="document_metadata_review_required"


def test_wrong_literal_selector_abstains_from_actual_other_block_and_inventory_is_conservative():
    register,bindings,files=fixture(with_pdf=True)
    report=gate.verify(register,bindings.replace(NAMES[0].encode(),b"OFFICE_WRONG"),files,CONFIG)
    assert report["sheets"][0]["evidence"]["dxf"]["status"]=="missing_titleblock"
    register,bindings,files=fixture(with_pdf=True,replace_first=drawing("A101",NAMES[0],other_model=True))
    report=gate.verify(register,bindings,files,CONFIG)
    assert report["counts"]["metadata_verified"]==4
    assert report["status"]=="document_metadata_review_required"
    assert report["unmapped"]==[{"filename":"a1.dxf","layout":"Model"}]
    # The other model title is not selected or inferred, just inventoried.
    assert report["sheets"][0]["evidence"]["dxf"]["block"]==NAMES[0]


@pytest.mark.parametrize("invalid",[b"",b"*",b"OFFICE_*",b"OFFICE_?",b"[OFFICE]",b" OFFICE",b"OFFICE ",b"=OFFICE"])
def test_missing_unsafe_or_pattern_selector_refused(invalid):
    register,bindings,files=fixture()
    with pytest.raises(ValueError):gate.verify(register,bindings.replace(NAMES[0].encode(),invalid),files,CONFIG)


def test_explicit_mode_no_mixing_fallback_or_layout_reuse():
    register,bindings,files=fixture()
    index=gate.expected_register(register)
    for config in ({**CONFIG,"dxf_block":"TITLE"},{**CONFIG,"dxf_selector_policy":"unknown"},{**CFG,"dxf_selector_policy":None}):
        with pytest.raises(ValueError):gate.verify(register,bindings,files,config)
    with pytest.raises(ValueError):gate.verify(register,bindings,files,CFG) # no CSV inference
    with pytest.raises(ValueError):gate.verify(reg(),BIND,[("a.dxf",dxf())],CONFIG)
    with pytest.raises(ValueError):gate.bindings(bindings.replace(b"a1.dxf,SHEET,",b",,"),index,selector_policy=gate.PER_SHEET_DXF_SELECTOR)
    with pytest.raises(ValueError):gate.bindings(bindings.replace(b"a2.dxf,SHEET",b"A1.DXF,sheet"),index,selector_policy=gate.PER_SHEET_DXF_SELECTOR)
    with pytest.raises(ValueError,match="candidatos"):candidates.discover(register,files,CONFIG)
    with pytest.raises(ValueError):gate.dxf_block_for(CONFIG)


def test_receipt_binding_and_observed_block_tampering_rehashed_and_source_replay():
    register,bindings,files=fixture(with_pdf=True)
    report=gate.verify(register,bindings,files,CONFIG)
    forged=copy.deepcopy(report);forged["sheets"][0]["binding"]["dxf_block"]="OTHER"
    rehash(forged)
    with pytest.raises(ValueError,match="Vínculo"):receipt_inspector.gate_receipt(forged)
    forged=copy.deepcopy(report);forged["sheets"][0]["evidence"]["dxf"]["block"]="OTHER"
    rehash(forged)
    with pytest.raises(ValueError,match="bloque declarado"):receipt_inspector.gate_receipt(forged)
    # Claim a coherent different selector, with updated original binding bytes,
    # selector evidence and digest. JSON-only consistency is not authentication.
    forged=copy.deepcopy(report)
    changed=bindings.replace(NAMES[0].encode(),b"OTHER")
    forged["bindings_source_base64"]=base64.b64encode(changed).decode()
    forged["bindings_sha256"]=gate.sha(changed)
    forged["sheets"][0]["binding"]["dxf_block"]="OTHER"
    forged["sheets"][0]["evidence"]["dxf"]["block"]="OTHER"
    fake_raw=rehash(forged)
    assert receipt_inspector.gate_receipt(forged)["source_artifact_bytes_reread"] is False
    with pytest.raises(ValueError,match="no reproduce"):replay.reverify(fake_raw,register,files)
    # New selector declarations are not interpretable on pre-v2 legacy reports.
    forged=copy.deepcopy(report);forged.pop("pdf_identity_policy");rehash(forged)
    with pytest.raises(ValueError,match="política PDF estricta"):receipt_inspector.gate_receipt(forged)


def test_original_global_default_exact_replay():
    register=reg();files=[("a.pdf",pdf()),("a.dxf",dxf())]
    report=gate.verify(register,BIND,files,CFG)
    assert report["status"]=="document_metadata_verified"
    assert report["config"]==CFG and "dxf_block" not in report["sheets"][0]["binding"]
    proof=replay.reverify(raw(report),register,files)
    assert proof["source_bindings"]["replayed_report_sha256"]==report["report_sha256"]


def test_api_existing_worker_manual_verification_and_replay():
    from fastapi.testclient import TestClient
    from main import app
    register,bindings,files=fixture(with_pdf=True)
    client=TestClient(app)
    response=client.post('/api/v1/issue-gate/verify',data={'config':json.dumps(CONFIG)},files=[
        ('register',('register.csv',register)),('bindings',('bindings.csv',bindings)),
        *[('files',(n,b)) for n,b in files]])
    assert response.status_code==200,response.text
    report=response.json()
    assert report['counts']['metadata_verified']==4
    result=client.post('/api/v1/issue-gate/reverify',files=[
        ('receipt',('receipt.json',response.content)),('register',('register.csv',register)),
        *[('files',(n,b)) for n,b in reversed(files)]])
    assert result.status_code==200,result.text
    assert result.json()['professional_approval'] is False


def test_documentary_order_respects_explicit_per_sheet_binding_mode():
    from tests.test_documentary_work_order import lumen,op
    order_raw,files=lumen()
    order=json.loads(order_raw)
    block=order["gate_config"].pop("dxf_block")
    order["gate_config"]["dxf_selector_policy"]=gate.PER_SHEET_DXF_SELECTOR
    name=order["sources"]["bindings"]["name"]
    header,*rows=files[name].decode().splitlines()
    files[name]=("\n".join([header+",dxf_block",*[row+","+block for row in rows]])+"\n").encode()
    order["sources"]["bindings"].update(op.ident(files[name]))
    plan=json.loads(op.plan(op.canonical(order),files))
    assert plan["status"]=="ready_for_exact_derivative_confirmation"
    report=plan["steps"]["drawing_metadata"]["report"]
    assert report["counts"]["metadata_verified"]==2
    assert report["config"]["dxf_selector_policy"]==gate.PER_SHEET_DXF_SELECTOR
    assert plan["steps"]["human_drawing_content_review"]["state"]=="manual_required"


def test_pinned_global_v2_fixture_digest_and_exact_replay_unchanged():
    from pathlib import Path
    demo=Path(__file__).resolve().parents[2]/'frontend/public/examples/retail-mep-pilot'
    register=(demo/'sheet-register.csv').read_bytes()
    files=[(n,(demo/n).read_bytes()) for n in ('local-017-planos.pdf','local-017-planos.dxf')]
    report=gate.verify(register,(demo/'sheet-bindings.csv').read_bytes(),files,json.loads((demo/'gate-config.json').read_bytes()))
    # Measured on unchanged source tree before adding the opt-in selector.
    digest='26ddf6efd78124feb148143ceeb5f68cb6e59c86734095dd92fbd20dc32d2c82'
    assert report['report_sha256']==digest
    assert report['counts']['metadata_verified']==2
    assert replay.reverify(raw(report),register,files)['source_bindings']['replayed_report_sha256']==digest
