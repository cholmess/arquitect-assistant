import json
import ifcopenshell as ifc
import httpx,pytest
from app.core.ifc_product_delta import compare
from app.core.ifc_product_closure import draft
from test_ifc_products import fixture,g
from main import app

def versions():
    a=fixture(extra_lengths=True)
    m=ifc.file.from_string(a.decode());door=m.by_guid(g(6))
    door.Tag="D002";door.OverallWidth=1000.
    door.ObjectPlacement.RelativePlacement.Location.Coordinates=(150.,0.,0.)
    prop=next(p for p in m.by_type("IfcPropertySingleValue") if p.Name=="Drop From Ceiling")
    prop.NominalValue=m.create_entity("IfcLengthMeasure",-200.)
    return a,m.to_string().encode()
def map_row(r,field,**kwargs):
    row=next(p for p in r["products"] if p["guid"]==g(6))
    index=next(i for i,c in enumerate(row["changes"]) if c["field"]==field)
    return {"guid":g(6),"change_index":index,"id":"EQ-001","field":"document-field","unit":"mm",
            "required_roles":["schedule","boq","spec_register"],"confirm_mapping":True,**kwargs}
def test_contract_exact_mappings_and_source_evidence():
    a,b=versions();r=compare("A.ifc",a,"B.ifc",b,True)
    maps=[
        map_row(r,"occurrence/attribute//OverallWidth"),map_row(r,"tag",unit="texto"),
        map_row(r,"occurrence/property_length/Pset_Custom/Drop From Ceiling",unit="cm")]
    maps[1]["field"]="tag";maps[2]["field"]="offset"
    result=draft("A.ifc",a,"B.ifc",b,True,r["confirmation_sha256"],maps)
    c=result["contract"]
    assert c["approved"] is False and not c["approved_by"] and not c["approval_ref"] and result["mappings"]=={}
    assert [(x["old"],x["new"],x["unit"]) for x in c["changes"]]==[("900","1000","mm"),("D001","D002","texto"),("-15","-20","cm")]
    assert result["evidence"]["baseline"]["source_sha256"]==r["baseline"]["source_sha256"]
    assert result["evidence"]["current"]["source_sha256"]==r["current"]["source_sha256"]
    change=result["evidence"]["selected_changes"][0]["ifc_change"]
    assert change["before"]["value_step_id"] and change["after"]["value_step_id"]
    assert result==draft("A.ifc",a,"B.ifc",b,True,r["confirmation_sha256"],maps)
    assert len(result["evidence_sha256"])==64

def test_abstains_stale_identity_collision_invalid_unit_geometry():
    a,b=versions();r=compare("A.ifc",a,"B.ifc",b,True);h=r["confirmation_sha256"]
    width=map_row(r,"occurrence/attribute//OverallWidth")
    for maps in ([{**width,"unit":"kg"}],[{**width,"confirm_mapping":False}],[width,width],
                 [map_row(r,"origin_m")],[{**width,"guid":"missing"}]):
        with pytest.raises(ValueError):draft("A.ifc",a,"B.ifc",b,True,h,maps)
    with pytest.raises(ValueError,match="cambió"):draft("A.ifc",a,"B.ifc",b+b"\n",True,h,[width])
    duplicate=fixture(duplicate=True);blocked=compare("A.ifc",a,"B.ifc",duplicate)
    with pytest.raises(ValueError,match="unívoco"):draft("A.ifc",a,"B.ifc",duplicate,False,blocked["confirmation_sha256"],[width])

def test_different_resolved_source_units_per_fact_and_unresolved_units():
    a=fixture();m=ifc.file.from_string(a.decode())
    prop=next(p for p in m.by_type("IfcPropertySingleValue") if p.Name=="Depth")
    prop.Unit=m.create_entity("IfcSIUnit",UnitType="LENGTHUNIT",Prefix="MILLI",Name="METRE")
    prop.NominalValue=m.create_entity("IfcLengthMeasure",200.)
    b=m.to_string().encode()
    r=compare("A.ifc",a,"B.ifc",b)
    mapping=map_row(r,"occurrence/property_length/Pset_Custom/Depth")
    c=draft("A.ifc",a,"B.ifc",b,False,r["confirmation_sha256"],[mapping])
    assert c["contract"]["changes"][0]["old"]=="150" and c["contract"]["changes"][0]["new"]=="200"
    b=fixture(units=False);r=compare("A.ifc",a,"B.ifc",b)
    with pytest.raises(ValueError,match="no apto"):draft("A.ifc",a,"B.ifc",b,False,r["confirmation_sha256"],[map_row(r,"occurrence/attribute//OverallWidth")])

@pytest.mark.asyncio
async def test_draft_api():
    a,b=versions();r=compare("A.ifc",a,"B.ifc",b)
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url="http://test") as c:
        data={"confirmation_sha256":r["confirmation_sha256"],"mappings_json":json.dumps([map_row(r,"tag",unit="texto")])}
        result=await c.post("/api/v1/ifc-product-delta/closure-draft",files={"baseline":("A.ifc",a),"current":("B.ifc",b)},data=data)
        assert result.status_code==200,result.text
        assert result.json()["contract"]["approved"] is False


def test_provenance_contract_exact_changed_missing_unlinked_and_stale_hash():
    from copy import deepcopy
    from app.core.ifc_product_closure import verify_draft
    from app.core.cad_revision import proposal_id
    a,b=versions();r=compare("A.ifc",a,"B.ifc",b,True)
    envelope=draft("A.ifc",a,"B.ifc",b,True,r["confirmation_sha256"],[map_row(r,"occurrence/attribute//OverallWidth")])
    h=envelope["evidence_sha256"]
    contract={**deepcopy(envelope["contract"]),"approved":True,"approved_by":"Profesional DEMO","approval_ref":"DEMO"}
    exact=verify_draft(envelope,contract,expected_evidence_sha256=h)
    assert exact["all_draft_changes_match"] and exact["all_approved_changes_linked"]
    assert exact["ifc_sources_reread"] is False and exact["identity_authenticated"] is False
    assert exact["mapped_changes"][0]["source_evidence"]["before_identity"]["guid"]==g(6)
    assert exact["ifc_provenance"]["comparison_sha256"]==r["confirmation_sha256"]
    for field,value in [("new","1001"),("old","901"),("unit","cm"),("required_roles",["boq"])]:
        edited=deepcopy(contract);edited["changes"][0][field]=value
        q=verify_draft(envelope,edited)
        assert q["status"]=="mapping_mismatch" and q["mapped_changes"][0]["differing_fields"]==[field]
    for field,value in [("id","OTHER"),("field","other")]:
        edited=deepcopy(contract);edited["changes"][0][field]=value
        q=verify_draft(envelope,edited)
        assert q["mapped_changes"][0]["status"]=="missing_in_approved_contract" and q["unlinked_approved_changes"]==edited["changes"]
    new=deepcopy(contract);new["changes"].append({**contract["changes"][0],"id":"UNRELATED"})
    q=verify_draft(envelope,new)
    assert q["status"]=="matched_with_unlinked_changes" and q["all_draft_changes_match"] and not q["all_approved_changes_linked"]
    edited=deepcopy(envelope);edited["limitations"].append("altered")
    with pytest.raises(ValueError,match="Hash"):verify_draft(edited,contract)
    edited["evidence_sha256"]=proposal_id({k:v for k,v in edited.items() if k!="evidence_sha256"})
    with pytest.raises(ValueError,match="Hash"):verify_draft(edited,contract,expected_evidence_sha256=h)
    q=verify_draft(edited,contract)
    assert not q["expected_draft_hash_supplied"] and not q["identity_authenticated"]


def test_provenance_receipt_content_binding_and_inconsistent_selected_mapping():
    from copy import deepcopy
    from app.core.ifc_product_closure import verify_draft
    from app.core.cad_revision import proposal_id
    a,b=versions();r=compare("A.ifc",a,"B.ifc",b,True)
    envelope=draft("A.ifc",a,"B.ifc",b,True,r["confirmation_sha256"],[map_row(r,"tag",unit="texto")])
    contract={**deepcopy(envelope["contract"]),"approved":True,"approved_by":"Profesional DEMO","approval_ref":"DEMO"}
    report={"status":"review_required","contract_sha256":proposal_id(contract),"blockers":[],"proposals":[]}
    report["preview_sha256"]=proposal_id(report)
    receipt={"status":"verified_declared_tabular_closure","contract":contract,"preview":report,"verification":report}
    receipt["receipt_sha256"]=proposal_id(receipt)
    verified=verify_draft(envelope,contract,receipt)
    assert verified["closure_receipt_sha256"]==receipt["receipt_sha256"] and verified["receipt_output_files_reread"] is False
    edited=deepcopy(receipt);edited["contract"]["changes"][0]["new"]="changed"
    with pytest.raises(ValueError):verify_draft(envelope,contract,edited)
    edited=deepcopy(envelope);edited["evidence"]["selected_changes"][0]["mapping"]["unit"]="m"
    edited["evidence_sha256"]=proposal_id({k:v for k,v in edited.items() if k!="evidence_sha256"})
    with pytest.raises(ValueError,match="mapeo"):verify_draft(edited,contract)


def test_decimal_source_conversion_and_explicit_document_format_without_rounding():
    from app.core.ifc_product_closure import verify_draft
    a=ifc.file.from_string(fixture().decode());a.by_guid(g(6)).OverallWidth=123.4
    before=a.to_string().encode();a.by_guid(g(6)).OverallWidth=124.5;after=a.to_string().encode()
    r=compare("A.ifc",before,"B.ifc",after)
    mapping=map_row(r,"occurrence/attribute//OverallWidth")
    e=draft("A.ifc",before,"B.ifc",after,False,r["confirmation_sha256"],[mapping])
    c=e["contract"]["changes"][0]
    assert c["old"]=="123.4" and c["new"]=="124.5"
    f=e["evidence"]["selected_changes"][0]["ifc_change"]["before"]
    assert f["raw_numeric_repr"]=="123.4" and f["metres_per_unit_decimal"]=="0.001"
    mapping.update(formatted_old="123,400",formatted_new="0124.50")
    e=draft("A.ifc",before,"B.ifc",after,False,r["confirmation_sha256"],[mapping])
    assert e["contract"]["changes"][0]["old"]=="123,400"
    assert e["contract"]["changes"][0]["new"]=="0124.50"
    approved={**e["contract"],"approved":True,"approved_by":"Profesional DEMO","approval_ref":"DEMO"}
    assert verify_draft(e,approved)["all_draft_changes_match"]
    for invalid in ("123.41","123","1e2","=123.4"):
        with pytest.raises(ValueError):draft("A.ifc",before,"B.ifc",after,False,r["confirmation_sha256"],[{**mapping,"formatted_old":invalid}])


def test_conversion_based_unit_exact_parsed_factor():
    a=ifc.file.from_string(fixture().decode())
    metre=next(u for u in a.by_type("IfcSIUnit") if not u.Prefix)
    dim=a.create_entity("IfcDimensionalExponents",1,0,0,0,0,0,0)
    factor=a.create_entity("IfcMeasureWithUnit",ValueComponent=a.create_entity("IfcLengthMeasure",0.3048),UnitComponent=metre)
    foot=a.create_entity("IfcConversionBasedUnit",Dimensions=dim,UnitType="LENGTHUNIT",Name="FOOT",ConversionFactor=factor)
    prop=next(p for p in a.by_type("IfcPropertySingleValue") if p.Name=="Depth")
    prop.Unit=foot;prop.NominalValue=a.create_entity("IfcLengthMeasure",1.23)
    before=a.to_string().encode();prop.NominalValue=a.create_entity("IfcLengthMeasure",1.24);after=a.to_string().encode()
    r=compare("A.ifc",before,"B.ifc",after)
    mapping=map_row(r,"occurrence/property_length/Pset_Custom/Depth")
    e=draft("A.ifc",before,"B.ifc",after,False,r["confirmation_sha256"],[mapping])
    c=e["contract"]["changes"][0]
    assert c["old"]=="374.904" and c["new"]=="377.952"
    assert e["evidence"]["selected_changes"][0]["ifc_change"]["before"]["metres_per_unit_decimal"]=="0.30480"
