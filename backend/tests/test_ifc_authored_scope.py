"""Opt-in classified-element metadata scope, legacy products untouched."""
import csv,io,json,zipfile
import ifcopenshell as ifc
import pytest,httpx
from app.core.ifc_product_scope import DEFAULT_PROFILE,AUTHORED_PROFILE
from app.core.ifc_products import inspect,package,propose_overlay
from app.core.ifc_product_delta import compare,export
from app.core.ifc_product_closure import draft
from app.core.ifc_products_worker import extract,MAX_PRODUCTS,ProductInputError
from test_ifc_products import fixture,g,request,pick
from main import app


def source(duplicate=False):
    f=ifc.file.from_string(fixture().decode())
    wall=f.create_entity("IfcWallStandardCase",GlobalId=g(100),Name="Wall A")
    member=f.create_entity("IfcMember",GlobalId=g(101),Name="Member A")
    length=f.create_entity("IfcQuantityLength",Name="Length",LengthValue=1000.)
    quantities=f.create_entity("IfcElementQuantity",GlobalId=g(110),Name="Qto_Wall",Quantities=[length])
    f.create_entity("IfcRelDefinesByProperties",GlobalId=g(111),RelatedObjects=[wall],RelatingPropertyDefinition=quantities)
    f.create_entity("IfcOpeningElement",GlobalId=g(102),Name="Opening")
    f.create_entity("IfcElementAssembly",GlobalId=g(103),Name="Assembly")
    f.create_entity("IfcBuildingElementProxy",GlobalId=g(100) if duplicate else g(104),Name="Unclassified")
    f.create_entity("IfcFlowFitting",GlobalId=g(105),Name="Fitting already included")
    return f


def test_profile_explicit_class_scope_and_default_hash_unchanged():
    data=source().to_string().encode()
    default=inspect("A.ifc",data);r=inspect("A.ifc",data,AUTHORED_PROFILE)
    assert default==inspect("A.ifc",data,DEFAULT_PROFILE)
    assert "scope_profile" not in default
    assert r["scope_profile"]==AUTHORED_PROFILE and r["register_sha256"]!=default["register_sha256"]
    assert r["coverage"]["products"]==default["coverage"]["products"]+2
    assert r["scope_coverage"]["included_occurrences"]==5 and r["scope_coverage"]["observed_ifc_elements"]==9
    assert r["scope_coverage"]["excluded_classes"]=={"IfcBuildingElementProxy":2,"IfcElementAssembly":1,"IfcOpeningElement":1}
    assert r["scope_coverage"]["placement_extraction_requested"] is False
    assert "groupable_existing_instances" not in r["coverage"]
    assert all(p["placement"]["status"]=="not_requested_metadata_scope" for p in r["products"])
    assert any(p["ifc_class"]=="IfcFlowFitting" for p in default["products"])
    wall=next(p for p in r["products"] if p["guid"]==g(100))
    assert wall["ifc_class"]=="IfcWallStandardCase" and wall["dimensions"][0]["value_m"]==pytest.approx(1.)
    with zipfile.ZipFile(io.BytesIO(package("A.ifc",data,r["register_sha256"],AUTHORED_PROFILE))) as z:
        assert "type-groups.csv" not in z.namelist()
        rows=list(csv.DictReader(io.StringIO(z.read("products.csv").decode("utf-8-sig"))))
        assert all(x["scope_profile"]==AUTHORED_PROFILE for x in rows)
        assert json.loads(z.read("product-register.json"))==r
    with pytest.raises(ValueError,match="Registro cambió"):package("A.ifc",data,r["register_sha256"])
    with pytest.raises(ValueError):propose_overlay("A.ifc",data,request(r,[pick(g(100))]))
    with pytest.raises(ValueError,match="Perfil IFC"):inspect("A.ifc",data,"IfcBuildingElementProxy")


def test_metadata_delta_scope_identity_and_no_geometry_or_closure():
    f=source();a=f.to_string().encode()
    f.by_guid(g(100)).Name="Wall B"
    f.by_type("IfcQuantityLength")[-1].LengthValue=1100.
    b=f.to_string().encode()
    legacy=compare("A.ifc",a,"B.ifc",b)
    assert legacy["changed_facts"]==0
    r=compare("A.ifc",a,"B.ifc",b,False,AUTHORED_PROFILE)
    wall=next(p for p in r["products"] if p["guid"]==g(100))
    assert {c["field"] for c in wall["changes"]}=={"name","occurrence/quantity_length/Qto_Wall/Length"}
    assert r["scope_profile"]==AUTHORED_PROFILE and r["baseline"]["scope_coverage"]["included_occurrences"]==5
    assert not any(u["reason"]=="common_coordinate_frame_not_confirmed" for p in r["products"] for u in p["unresolved"])
    with pytest.raises(ValueError,match="no compara coordenadas"):compare("A.ifc",a,"B.ifc",b,True,AUTHORED_PROFILE)
    with pytest.raises(ValueError,match="Comparación cambió"):export("A.ifc",a,"B.ifc",b,False,r["confirmation_sha256"])
    with pytest.raises(ValueError,match="Comparación IFC cambió"):draft("A.ifc",a,"B.ifc",b,False,r["confirmation_sha256"],[])
    with zipfile.ZipFile(io.BytesIO(export("A.ifc",a,"B.ifc",b,False,r["confirmation_sha256"],AUTHORED_PROFILE))) as z:
        rows=list(csv.DictReader(io.StringIO(z.read("change-ledger.csv").decode("utf-8-sig"))))
        assert len(rows)==2 and all(x["scope_profile"]==AUTHORED_PROFILE for x in rows)
    bad=source(duplicate=True).to_string().encode()
    conflict=compare("A.ifc",a,"B.ifc",bad,False,AUTHORED_PROFILE)
    assert next(p for p in conflict["products"] if p["guid"]==g(100))["status"]=="identity_blocked"


def test_bound_scope_overflow_and_report_size(monkeypatch):
    f=ifc.file(schema="IFC4")
    for i in range(MAX_PRODUCTS+1):
        f.create_entity("IfcMember",GlobalId=g(i+1))
    assert not extract(f)["products"]
    with pytest.raises(ProductInputError,match="Máximo 3000"):extract(f,AUTHORED_PROFILE)
    from app.core import ifc_product_delta as mod
    data=source().to_string().encode()
    monkeypatch.setattr(mod,"MAX_SCOPED_EXPORT",10)
    with pytest.raises(ValueError,match="32 MB"):compare("A.ifc",data,"B.ifc",data,False,AUTHORED_PROFILE)
    assert compare("A.ifc",data,"B.ifc",data)["changed_facts"]==0


@pytest.mark.asyncio
async def test_api_profile_selection_and_scope_bound_export():
    data=source().to_string().encode()
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url="http://test") as c:
        files={"file":("A.ifc",data)}
        r=await c.post("/api/v1/ifc-products/inspect",files=files,data={"scope_profile":AUTHORED_PROFILE})
        assert r.status_code==200,r.text
        h=r.json()["register_sha256"]
        assert (await c.post("/api/v1/ifc-products/export",files=files,data={"confirmation_sha256":h})).status_code==422
        assert (await c.post("/api/v1/ifc-products/export",files=files,data={"confirmation_sha256":h,"scope_profile":AUTHORED_PROFILE})).status_code==200
        assert (await c.post("/api/v1/ifc-products/inspect",files=files,data={"scope_profile":"proxy_all"})).status_code==422
        pair={"baseline":("A.ifc",data),"current":("B.ifc",data)}
        q=await c.post("/api/v1/ifc-product-delta/preview",files=pair,data={"scope_profile":AUTHORED_PROFILE})
        assert q.status_code==200,q.text
        assert q.json()["scope_profile"]==AUTHORED_PROFILE
