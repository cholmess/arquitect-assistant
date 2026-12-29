import copy,io,json,zipfile
import ifcopenshell as ifc
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from app.api.ifc_closure_verification import router
from app.core import ifc_closure_verification as verify,release_closure as closure,release_ledger as ledger
from app.core.ifc_product_closure import draft
from app.core.ifc_product_delta import compare
from app.core.cad_revision import proposal_id
from test_ifc_products import fixture,g
from test_release_docx import inputs,confirmation


def prepare(change_to="MX-B",unlinked=False,mixed=False):
    f=ifc.file.from_string(fixture().decode());f.by_guid(g(6)).Tag="MX-A"
    a=f.to_string().encode();f.by_guid(g(6)).Tag="MX-B";b=f.to_string().encode()
    r=compare("A.ifc",a,"B.ifc",b)
    row=next(p for p in r["products"] if p["guid"]==g(6));idx=next(i for i,c in enumerate(row["changes"]) if c["field"]=="tag")
    mapping={"guid":g(6),"change_index":idx,"id":"FX-01","field":"model","unit":"texto",
             "required_roles":["schedule","boq","spec_register"],"confirm_mapping":True}
    if mixed:mapping["required_roles"].append("native_dxf")
    env=draft("A.ifc",a,"B.ifc",b,False,r["confirmation_sha256"],[mapping])
    files,_,mappings=inputs()
    if mixed:
        from test_release_dxf import dxf_fixture
        def equip(d,p,block,insert):
            insert.attribs[0].dxf.text="FX-01"
            insert.attribs[1].dxf.text="MX-A"
        native=dxf_fixture(equip,other=False)
        files.append(("equipment.dxf",native))
        mappings["equipment.dxf"]={"role":"native_dxf","layout":"Model","block":"EQUIP","id_tag":"ID","aliases":{},
                                   "fields":{"model":{"attribute_tag":"MAT","unit_tag":"UNIT"}}}
    contract={**copy.deepcopy(env["contract"]),"approved":True,"approved_by":"Profesional DEMO","approval_ref":"DEMO-RECEIPT"}
    contract["changes"][0]["new"]=change_to
    if unlinked:
        contract["changes"].append({"id":"FX-02","field":"model","old":"MX-A","new":"MX-X","unit":"texto","required_roles":["schedule"]})
    report=closure.preview(files,contract,mappings)
    assert not report["blockers"]
    blob=closure.export(files,contract,mappings,confirmation(report))
    return a,b,env,blob,contract


@pytest.fixture(scope="module")
def sources():
    return prepare()


def test_actual_ifc_and_three_native_roles_reread_in_isolation(sources,monkeypatch):
    a,b,env,blob,contract=sources
    # Child process must do the actual Office read, not this web process.
    def unexpected(*a,**k):raise AssertionError("native closure reread executed in parent")
    monkeypatch.setattr(ledger,"closure_contents",unexpected)
    result=verify.verify("A-renamed.ifc",a,"B.ifc",b,json.dumps(env).encode(),blob,env["evidence_sha256"],proposal_id(contract))
    assert result["status"]=="all_exact_mappings_match"
    assert result["ifc_sources_reread"] and result["closure_output_files_reread"]
    assert not result["original_office_inputs_reread"] and not result["identity_authenticated"] and not result["professional_approval_verified"]
    assert result["sources"][0]["filename_matches"] is False
    assert result["coverage"]=={"draft_changes":1,"exact_mapping_matches":1,"changed_or_missing_mappings":0,
              "unlinked_approved_changes":0,"closure_contract_changes":1,"output_roles_rechecked":3}
    row=result["mapped_changes"][0]
    assert row["source_row_sha256"]==row["recomputed_row_sha256"] and row["output_proof_for_exact_ifc_mapping"]
    roles=row["closure_output_proof"]
    assert {r["role"] for r in roles}=={"schedule","boq","spec_register"}
    assert {r["format"] for r in roles}=={"csv","xlsx","docx"}
    assert all(r["observed_value"]=="MX-B" and r["observed_unit"]=="texto" and not r["original_document_reread"] for r in roles)
    assert result["evidence_packet_sha256"]==proposal_id({k:v for k,v in result.items() if k!="evidence_packet_sha256"})


def test_stale_sources_and_rehashed_false_step_rejected(sources):
    a,b,env,blob,_=sources
    with pytest.raises(ValueError,match="bytes del IFC anterior"):verify.verify("A.ifc",a+b"\n","B.ifc",b,json.dumps(env).encode(),blob)
    forged=copy.deepcopy(env)
    forged["evidence"]["selected_changes"][0]["before_identity"]["step_id"]+=1
    forged["evidence_sha256"]=proposal_id({k:v for k,v in forged.items() if k!="evidence_sha256"})
    with pytest.raises(ValueError,match="hechos/STEP"):verify.verify("A.ifc",a,"B.ifc",b,json.dumps(forged).encode(),blob)
    with pytest.raises(ValueError,match="Hash"):verify.verify("A.ifc",a,"B.ifc",b,json.dumps(env).encode(),blob,"f"*64)
    with pytest.raises(ValueError,match="contrato aprobado"):verify.verify("A.ifc",a,"B.ifc",b,json.dumps(env).encode(),blob,None,"f"*64)
    with pytest.raises(ValueError,match="ambig"):verify.verify("A.ifc",a,"B.ifc",b,b'{"x":1,"x":2}',blob)


def test_tampered_native_copy_rejected_even_with_rehashed_receipt(sources):
    a,b,env,blob,_=sources
    with zipfile.ZipFile(io.BytesIO(blob)) as z:parts={n:z.read(n) for n in z.namelist()}
    name="boq.csv";modified=parts["copies/"+name].replace(b"MX-B",b"MX-Z")
    parts["copies/"+name]=modified
    receipt=json.loads(parts["closure-evidence.json"])
    receipt["outputs"][name]={"sha256":closure.sha(modified),"bytes":len(modified)}
    receipt["receipt_sha256"]=proposal_id({k:v for k,v in receipt.items() if k!="receipt_sha256"})
    parts["closure-evidence.json"]=json.dumps(receipt).encode()
    out=io.BytesIO()
    with zipfile.ZipFile(out,"w",zipfile.ZIP_DEFLATED) as z:
        for n,p in parts.items():z.writestr(n,p)
    with pytest.raises(ValueError):verify.verify("A.ifc",a,"B.ifc",b,json.dumps(env).encode(),out.getvalue())


def test_changed_contract_and_unlinked_outputs_are_not_attributed_to_ifc():
    a,b,env,blob,_=prepare(change_to="MX-C",unlinked=True)
    r=verify.verify("A.ifc",a,"B.ifc",b,json.dumps(env).encode(),blob)
    assert r["status"]=="mapping_mismatch" and r["closure_output_files_reread"]
    row=r["mapped_changes"][0]
    assert row["status"]=="mapping_changed" and row["differing_fields"]==["new"]
    assert not row["output_proof_for_exact_ifc_mapping"]
    assert all(p["observed_value"]=="MX-C" for p in row["closure_output_proof"])
    assert r["unlinked_approved_changes"][0]["approved"]["id"]=="FX-02"
    assert r["unlinked_approved_changes"][0]["closure_output_proof"][0]["observed_value"]=="MX-X"


def test_standalone_api_operational_and_stale_source(sources):
    a,b,env,blob,_=sources
    app=FastAPI();app.include_router(router,prefix="/api/v1/ifc-closure-verification")
    client=TestClient(app)
    files={"baseline":("A.ifc",a),"current":("B.ifc",b),"draft":("draft.json",json.dumps(env).encode()),"closure":("closure.zip",blob)}
    r=client.post("/api/v1/ifc-closure-verification/verify",files=files)
    assert r.status_code==200,r.text
    assert r.headers["cache-control"]=="no-store" and r.json()["ifc_sources_reread"]
    files["current"]=("B.ifc",b+b"\n")
    r=client.post("/api/v1/ifc-closure-verification/verify",files=files)
    assert r.status_code==422


def test_actual_ifc_mixed_native_dxf_source_and_copy_rechecked():
    a,b,env,blob,contract=prepare(mixed=True)
    packet=verify.verify("A.ifc",a,"B.ifc",b,json.dumps(env).encode(),blob,env["evidence_sha256"],proposal_id(contract))
    assert packet["status"]=="all_exact_mappings_match" and packet["coverage"]["output_roles_rechecked"]==4
    assert packet["native_dxf_original_reread"] and not packet["original_office_inputs_reread"]
    roles=packet["mapped_changes"][0]["closure_output_proof"]
    native=next(r for r in roles if r["format"]=="dxf")
    assert native["original_document_reread"] and native["observed_value"]=="MX-B" and "ATTRIB MAT" in native["native_reference"]
    assert all(not r["original_document_reread"] for r in roles if r["format"]!="dxf")
    assert packet["evidence_packet_sha256"]==proposal_id({k:v for k,v in packet.items() if k!="evidence_packet_sha256"})
