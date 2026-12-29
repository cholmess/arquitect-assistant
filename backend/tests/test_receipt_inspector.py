import io
import json
import zipfile
import pytest
from fastapi.testclient import TestClient

from app.core import receipt_inspector as inspector, release_ledger as ledger, release_closure as closure
from tests.test_release_ledger import native_fixture, fixture, rehash_json


def blobs():
    c,g,reg,m=native_fixture()
    with zipfile.ZipFile(io.BytesIO(c)) as z:
        receipt=z.read("closure-evidence.json")
    manifest=ledger.build(c,g,reg,m)["manifest_json"].encode()
    return g,receipt,manifest

@pytest.mark.parametrize("n,kind",[(0,"external_sheet_gate"),(1,"tabular_closure"),(2,"release_ledger")])
def test_actual_generated_receipts_are_inspected_not_approved(n,kind):
    b=blobs()[n];r=inspector.inspect(b)
    assert r["kind"]==kind and r["file_sha256"]==closure.sha(b) and r["bytes"]==len(b)
    assert r["receipt_integrity"]=="self_digest_and_declared_structure_consistent"
    assert r["embedded_digest"]["sha256"]==json.loads(b)[r["embedded_digest"]["field"]]
    assert not r["source_artifact_bytes_reread"] and not r["professional_approval"] and not r["authorship_authenticated"]

def test_rehashed_gate_and_ledger_incoherent_states_fail():
    g,c,l=blobs()
    forged=rehash_json(g,"report_sha256",lambda x:x["counts"].update(metadata_verified=0))
    with pytest.raises(ValueError):inspector.inspect(forged)
    forged=rehash_json(l,"manifest_sha256",lambda x:x["cases"][0]["sheet_links"][0].update(drawing_content_status="reviewed"))
    with pytest.raises(ValueError):inspector.inspect(forged)
    forged=rehash_json(l,"manifest_sha256",lambda x:x["counts"].update(role_checks=99))
    with pytest.raises(ValueError):inspector.inspect(forged)

def test_rehashed_closure_falsely_current_receipt_rejected():
    g,c,l=blobs()
    def change(r):
        v=r["verification"];v["coverage"][0]["observed"]="STALE"
        v.pop("preview_sha256");v["preview_sha256"]=ledger.digest(v)
    forged=rehash_json(c,"receipt_sha256",change)
    with pytest.raises(ValueError,match="Cobertura tabular"):inspector.inspect(forged)

@pytest.mark.parametrize("raw",[b"{}",b'{"schema":"unknown"}',b'{"schema":"release-case-ledger/v1","schema":"release-case-ledger/v1"}',b"not json",b"[]"])
def test_unknown_or_malformed_receipt_fails_closed(raw):
    with pytest.raises(ValueError):inspector.inspect(raw)

def test_worker_route_uses_actual_bytes_and_not_web_parser(monkeypatch):
    from main import app
    g,_,_=blobs()
    expected=inspector.inspect(g)
    def forbidden(*args,**kwargs):pytest.fail("receipt parser unexpectedly ran in web process")
    monkeypatch.setattr(inspector,"inspect",forbidden)
    client=TestClient(app)
    r=client.post("/api/v1/receipt-inspect/inspect",files={"file":("gate.json",g,"application/json")})
    assert r.status_code==200,r.text
    assert r.json()==expected
    r=client.post("/api/v1/receipt-inspect/inspect",files={"file":("bad.json",b"{}","application/json")})
    assert r.status_code==422


def test_actual_ifc_delta_and_unapproved_draft_receipts():
    from test_ifc_product_closure import versions,map_row
    from app.core.ifc_product_delta import compare
    from app.core.ifc_product_closure import draft
    a,b=versions()
    delta=compare("A.ifc",a,"B.ifc",b,True)
    envelope=draft("A.ifc",a,"B.ifc",b,True,delta["confirmation_sha256"],[map_row(delta,"tag",unit="texto")])
    raw=json.dumps(delta,ensure_ascii=False).encode()
    r=inspector.inspect(raw)
    assert r["kind"]=="ifc_product_delta" and not r["source_artifact_bytes_reread"]
    raw=json.dumps(envelope,ensure_ascii=False).encode()
    r=inspector.inspect(raw)
    assert r["kind"]=="ifc_closure_draft" and r["declared_status"]=="ifc_draft_not_approved"
    forged=rehash_json(raw,"evidence_sha256",lambda x:x["contract"].update(approved=True,approved_by="X",approval_ref="A"))
    with pytest.raises(ValueError):inspector.inspect(forged)
    forged=rehash_json(raw,"evidence_sha256",lambda x:x["evidence"]["selected_changes"][0]["contract_change"].update(new="MISMATCH"))
    with pytest.raises(ValueError):inspector.inspect(forged)


def test_actual_internal_review_handoff_and_rehashed_blocker_note():
    from test_anchor_drafting import room_source,LEVELS
    from app.core.plan_compiler import compile_plans
    from app.core.project_review import build,export
    model=room_source()
    blob=compile_plans([("a.ifc",model)],{**LEVELS,"scale":100,"paper":"A3","disciplines":{"a.ifc":"arquitectura"},"confirm_common_coordinates":True})
    queue=build(blob)
    handoff=export(blob,queue["queue_sha256"],"Revisor declarado",{})
    with zipfile.ZipFile(io.BytesIO(handoff)) as z:
        raw=z.read("revision-documental.json")
    r=inspector.inspect(raw)
    assert r["kind"]=="internal_review_handoff"
    assert r["declared_status"]=="pending_documentary_actions"
    forged=rehash_json(raw,"handoff_sha256",lambda x:x["entries"][0]["evidence"].append({"fake":True}))
    with pytest.raises(ValueError):inspector.inspect(forged)


def mixed_blobs(native_only=False):
    from tests.test_release_dxf import mixed_inputs
    files,c,m=mixed_inputs()
    if native_only:
        files=[(n,b) for n,b in files if n.endswith(".dxf")]
        m={n:v for n,v in m.items() if n.endswith(".dxf")}
        c["changes"][0]["required_roles"]=["native_dxf"]
    z=closure.export(files,c,m,{"preview_sha256":(p:=closure.preview(files,c,m))["preview_sha256"],
                                "approved_proposal_ids":[q["proposal_id"] for q in p["proposals"]]})
    with zipfile.ZipFile(io.BytesIO(z)) as archive:raw=archive.read("closure-evidence.json")
    _,g,r,links=fixture()
    l=ledger.build(z,g,r,links)["manifest_json"].encode()
    return raw,l


@pytest.mark.parametrize("native_only",[False,True])
def test_actual_mixed_and_native_only_closure_receipts(native_only):
    raw,l=mixed_blobs(native_only)
    c=inspector.inspect(raw);r=inspector.inspect(l)
    assert c["kind"]=="mixed_native_closure" and c["declared_status"]=="verified_declared_mixed_closure"
    assert r["kind"]=="release_ledger" and "DXF nativo" in r["label"]
    metrics={m["label"]:m["value"] for m in c["metrics"]}
    assert metrics["Atributos DXF declarados actuales"]==1 and metrics["Fuentes DXF declaradas en ZIP (no cargadas)"]==1
    assert metrics["Dependencias tabulares que el recibo declara actuales"]==(0 if native_only else 3)
    assert not c["source_artifact_bytes_reread"] and not r["source_artifact_bytes_reread"] and not r["professional_approval"]
    assert "no se recibió el ZIP" in c["scope"] and "ni se prueba contenido" in r["scope"]


def test_rehashed_mixed_source_and_native_attribute_contradictions_rejected():
    raw,l=mixed_blobs()
    def bad_source(r):r["native_dxf_sources"]["equipment.dxf"]["sha256"]="f"*64
    with pytest.raises(ValueError,match="Fuente DXF"):inspector.inspect(rehash_json(raw,"receipt_sha256",bad_source))
    def bad_path(r):r["native_dxf_sources"]["equipment.dxf"]["path"]="copies/equipment.dxf"
    with pytest.raises(ValueError,match="Fuente DXF"):inspector.inspect(rehash_json(raw,"receipt_sha256",bad_path))
    def bad_attrib(r):
        v=r["verification"];p=next(x for x in v["coverage"] if x["role"]=="native_dxf")
        p["attribute_handle"]=p["id_attribute_handle"]
        v.pop("preview_sha256");v["preview_sha256"]=ledger.digest(v)
    with pytest.raises(ValueError,match="Evidencia DXF"):inspector.inspect(rehash_json(raw,"receipt_sha256",bad_attrib))
    with pytest.raises(ValueError,match="Alcance de relectura"):inspector.inspect(rehash_json(l,"manifest_sha256",lambda r:r["verification_boundaries"].update(native_dxf_source_output_bytes_rechecked=False)))
    with pytest.raises(ValueError,match="Estado de dependencias"):inspector.inspect(rehash_json(l,"manifest_sha256",lambda r:r["cases"][0].update(native_dxf_attribute_status="approved")))
    with pytest.raises(ValueError,match="Vínculo"):inspector.inspect(rehash_json(l,"manifest_sha256",lambda r:r["cases"][0]["sheet_links"][0].update(drawing_content_status="reviewed")))


def test_actual_operational_ifc_reverification_packet_when_adapter_available():
    verify=pytest.importorskip("app.core.ifc_closure_verification")
    import copy
    import ifcopenshell as ifc
    from test_ifc_products import fixture as ifc_fixture,g
    from test_release_docx import inputs,confirmation
    from app.core.ifc_product_delta import compare
    from app.core.ifc_product_closure import draft
    model=ifc.file.from_string(ifc_fixture().decode());model.by_guid(g(6)).Tag="MX-A"
    a=model.to_string().encode();model.by_guid(g(6)).Tag="MX-B";b=model.to_string().encode()
    delta=compare("A.ifc",a,"B.ifc",b)
    row=next(p for p in delta["products"] if p["guid"]==g(6));idx=next(i for i,c in enumerate(row["changes"]) if c["field"]=="tag")
    mapping={"guid":g(6),"change_index":idx,"id":"FX-01","field":"model","unit":"texto","required_roles":["schedule","boq","spec_register"],"confirm_mapping":True}
    env=draft("A.ifc",a,"B.ifc",b,False,delta["confirmation_sha256"],[mapping])
    files,_,maps=inputs()
    contract={**copy.deepcopy(env["contract"]),"approved":True,"approved_by":"Profesional DEMO","approval_ref":"DEMO-RECEIPT"}
    blob=closure.export(files,contract,maps,confirmation(closure.preview(files,contract,maps)))
    packet=verify.verify("A.ifc",a,"B.ifc",b,json.dumps(env).encode(),blob)
    raw=json.dumps(packet,ensure_ascii=False).encode()
    r=inspector.inspect(raw)
    assert r["kind"]=="ifc_closure_reverification" and r["declared_status"]=="all_exact_mappings_match"
    assert not r["source_artifact_bytes_reread"] and not r["authorship_authenticated"] and not r["professional_approval"]
    if "native_dxf_original_reread" in packet:
        legacy=rehash_json(raw,"evidence_packet_sha256",lambda x:x.pop("native_dxf_original_reread"))
        assert inspector.inspect(legacy)["kind"]=="ifc_closure_reverification"
    tampered=rehash_json(raw,"evidence_packet_sha256",lambda x:x["coverage"].update(output_roles_rechecked=9))
    with pytest.raises(ValueError,match="Conteos"):inspector.inspect(tampered)
    tampered=rehash_json(raw,"evidence_packet_sha256",lambda x:x["mapped_changes"][0]["closure_output_proof"][0].update(observed_value="FAKE"))
    with pytest.raises(ValueError,match="Prueba de fila"):inspector.inspect(tampered)


def test_mixed_ledger_rehashed_formula_or_duplicate_native_physical_target_rejected():
    raw,l=mixed_blobs()
    def formula(r):
        c=r["cases"][0];c["new"]="%<FIELD>%"
        for row in c["roles"]:row["new"]=row["observed"]="%<FIELD>%"
    with pytest.raises(ValueError):inspector.inspect(rehash_json(l,"manifest_sha256",formula))
    def duplicate(r):
        from copy import deepcopy
        c=deepcopy(r["cases"][0]);c["canonical_id"]="P-99"
        for row in c["roles"]:row["canonical_id"]="P-99"
        r["cases"].append(c);r["counts"]["changes"]+=1;r["counts"]["role_checks"]+=len(c["roles"])
        r["counts"]["sheet_links"]+=len(c["sheet_links"]);r["counts"]["metadata_matched_links"]+=len(c["sheet_links"])
    with pytest.raises(ValueError,match="físico duplicado"):inspector.inspect(rehash_json(l,"manifest_sha256",duplicate))


def test_actual_operational_ifc_mixed_native_extension_when_adapter_available():
    verify=pytest.importorskip("app.core.ifc_closure_verification")
    import copy
    import ifcopenshell as ifc
    from test_ifc_products import fixture as ifc_fixture,g
    from test_release_docx import inputs,confirmation
    from test_release_dxf import dxf_fixture
    from app.core.ifc_product_delta import compare
    from app.core.ifc_product_closure import draft,ROLES
    if "native_dxf" not in ROLES:pytest.skip("Operational native DXF extension not installed")
    model=ifc.file.from_string(ifc_fixture().decode());model.by_guid(g(6)).Tag="MX-A"
    a=model.to_string().encode();model.by_guid(g(6)).Tag="MX-B";b=model.to_string().encode()
    delta=compare("A.ifc",a,"B.ifc",b)
    row=next(p for p in delta["products"] if p["guid"]==g(6));idx=next(i for i,c in enumerate(row["changes"]) if c["field"]=="tag")
    mapping={"guid":g(6),"change_index":idx,"id":"FX-01","field":"model","unit":"texto","required_roles":["schedule","boq","spec_register","native_dxf"],"confirm_mapping":True}
    env=draft("A.ifc",a,"B.ifc",b,False,delta["confirmation_sha256"],[mapping])
    files,_,maps=inputs()
    def equip(d,p,block,insert):
        insert.attribs[0].dxf.text="FX-01";insert.attribs[1].dxf.text="MX-A"
    files.append(("equipment.dxf",dxf_fixture(equip,other=False)))
    maps["equipment.dxf"]={"role":"native_dxf","layout":"Model","block":"EQUIP","id_tag":"ID","aliases":{},"fields":{"model":{"attribute_tag":"MAT","unit_tag":"UNIT"}}}
    contract={**copy.deepcopy(env["contract"]),"approved":True,"approved_by":"Profesional DEMO","approval_ref":"DEMO-RECEIPT"}
    blob=closure.export(files,contract,maps,confirmation(closure.preview(files,contract,maps)))
    packet=verify.verify("A.ifc",a,"B.ifc",b,json.dumps(env).encode(),blob)
    assert packet["native_dxf_original_reread"] is True
    raw=json.dumps(packet,ensure_ascii=False).encode()
    r=inspector.inspect(raw)
    assert r["kind"]=="ifc_closure_reverification" and not r["source_artifact_bytes_reread"]
    assert {x["label"]:x["value"] for x in r["metrics"]}["Atributos DXF con fuente declarada releída"]==1
    with pytest.raises(ValueError,match="fuente DXF"):inspector.inspect(rehash_json(raw,"evidence_packet_sha256",lambda x:x.update(native_dxf_original_reread=False)))
    def clear_native(r):
        row=next(x for x in r["mapped_changes"][0]["closure_output_proof"] if x["format"]=="dxf");row["original_document_reread"]=False
    with pytest.raises(ValueError,match="Prueba de fila"):inspector.inspect(rehash_json(raw,"evidence_packet_sha256",clear_native))
