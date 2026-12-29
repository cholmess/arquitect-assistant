import csv,io,json,zipfile
import ifcopenshell as ifc
import httpx,pytest
from app.core.ifc_product_delta import compare,export,encoded_cell
from test_ifc_products import fixture,g
from main import app

def edit(blob,change_placement=True,ambiguous_dimension=False):
    f=ifc.file.from_string(blob.decode());door=f.by_guid(g(6))
    door.Name="Revised D001";door.OverallWidth=1000.
    rel=next(r for r in f.by_type("IfcRelContainedInSpatialStructure") if door in r.RelatedElements)
    rel.RelatingStructure=f.by_guid(g(4))
    if change_placement:door.ObjectPlacement.RelativePlacement.Location.Coordinates=(150.,0.,0.)
    if ambiguous_dimension:
        item=f.create_entity("IfcPropertySingleValue",Name="Depth",NominalValue=f.create_entity("IfcLengthMeasure",77.))
        pset=f.create_entity("IfcPropertySet",GlobalId=g(50),Name="Pset_Custom",HasProperties=[item])
        f.create_entity("IfcRelDefinesByProperties",GlobalId=g(51),RelatedObjects=[door],RelatingPropertyDefinition=pset)
    return f.to_string().encode()

def door_row(result):
    return next(p for p in result["products"] if p["guid"]==g(6))
def test_delta_exact_guid_changes_and_coordinate_gate():
    before=fixture();after=edit(before)
    d=compare("A.ifc",before,"B.ifc",after,True)
    row=door_row(d);assert row["status"]=="matched_changed"
    mapped={c["field"]:c for c in row["changes"]}
    assert mapped["name"]["after"]=="Revised D001"
    assert mapped["occurrence/attribute//OverallWidth"]["delta_m"]==pytest.approx(.1)
    assert mapped["room"]["before"]["target"]["guid"]==g(3) and mapped["room"]["after"]["target"]["guid"]==g(4)
    assert mapped["origin_m"]["delta_xyz_m"]==pytest.approx([0.,.05,0.])
    assert d["coverage"]=={"matched_changed":1,"matched_no_detected_changes":1}
    assert d==compare("A.ifc",before,"B.ifc",after,True)
    q=compare("A.ifc",before,"B.ifc",after,False);assert not any(c["field"]=="origin_m" for c in door_row(q)["changes"])
    assert any(u["reason"]=="common_coordinate_frame_not_confirmed" for u in door_row(q)["unresolved"])
    with zipfile.ZipFile(io.BytesIO(export("A.ifc",before,"B.ifc",after,True,d["confirmation_sha256"]))) as z:
        rows=list(csv.DictReader(io.StringIO(z.read("change-ledger.csv").decode("utf-8-sig"))));assert len(rows)==4
        assert json.loads(z.read("product-revision-review.json"))==d
    with pytest.raises(ValueError,match="cambió"):export("A.ifc",before,"B.ifc",after,False,d["confirmation_sha256"])

def test_ambiguity_no_dedup_or_false_deletion():
    before=fixture();after=fixture(duplicate=True)
    r=compare("A.ifc",before,"B.ifc",after)
    assert door_row(r)["status"]=="identity_blocked"
    assert not door_row(r)["changes"] and all(p["status"]!="observed_only_before" for p in r["products"])
    r=compare("A.ifc",before,"B.ifc",edit(before,ambiguous_dimension=True),True)
    assert any(u["reason"]=="unnamed_or_nonunique_dimension_fact" and "Depth" in u["field"] for u in door_row(r)["unresolved"])
    assert not any("Depth" in c["field"] for c in door_row(r)["changes"])
    f=ifc.file.from_string(before.decode());f.by_guid(g(6)).GlobalId=g(60)
    r=compare("A.ifc",before,"B.ifc",f.to_string().encode())
    assert door_row(r)["status"]=="observed_only_before"
    assert "not_deletion_or_creation_proof" in door_row(r)["unresolved"][0]["reason"]
    assert next(p for p in r["products"] if p["guid"]==g(60))["status"]=="observed_only_after"

def test_unit_availability_and_same_schema_gate():
    r=compare("A.ifc",fixture(),"B.ifc",fixture(units=False),True)
    c=next(c for c in door_row(r)["changes"] if c["field"]=="occurrence/attribute//OverallWidth")
    assert c["status"]=="raw_or_unit_evidence_changed_unresolved" and "delta_m" not in c
    with pytest.raises(ValueError,match="mismo esquema"):compare("A.ifc",fixture(),"B.ifc",ifc.file(schema="IFC2X3").to_string().encode())

@pytest.mark.asyncio
async def test_api_revision_compare_and_revalidate():
    before=fixture();after=edit(before)
    files={"baseline":("A.ifc",before),"current":("B.ifc",after)}
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url="http://test") as c:
        p=await c.post("/api/v1/ifc-product-delta/preview",files=files,data={"confirm_common_coordinates":"true"})
        assert p.status_code==200,p.text
        z=await c.post("/api/v1/ifc-product-delta/export",files=files,data={"confirm_common_coordinates":"true","confirmation_sha256":p.json()["confirmation_sha256"]})
        assert z.status_code==200 and zipfile.is_zipfile(io.BytesIO(z.content))


def test_long_evidence_cell_uses_explicit_json_reference():
    payload={"values":["x"*1000 for _ in range(35)]}
    result=json.loads(encoded_cell(payload))
    assert result["status"]=="read_full_evidence_in_json" and len(result["evidence_sha256"])==64
    assert result["characters"]>30000


def test_signed_non_dimension_typed_length_delta():
    before=fixture(extra_lengths=True);model=ifc.file.from_string(before.decode())
    prop=next(p for p in model.by_type("IfcPropertySingleValue") if p.Name=="Drop From Ceiling")
    prop.NominalValue=model.create_entity("IfcLengthMeasure",-200.)
    result=compare("A.ifc",before,"B.ifc",model.to_string().encode(),True)
    delta=door_row(result)["changes"]
    assert len(delta)==1 and delta[0]["status"]=="explicit_other_typed_length_changed"
    assert delta[0]["delta_m"]==pytest.approx(-.05)
