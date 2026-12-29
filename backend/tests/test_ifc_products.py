import csv,io,json,zipfile
import ifcopenshell as ifc
import ifcopenshell.guid
import httpx,pytest
from app.core.ifc_products import inspect,package,propose_overlay,export_overlay,_csv
from app.core.cad_revision import sha
from main import app

def g(i):return ifc.guid.compress(f"{i:032x}")

def fixture(units=True,ambiguous=False,duplicate=False,cycle=False,extra_lengths=False):
    f=ifc.file(schema="IFC4")
    mm=f.create_entity("IfcSIUnit",UnitType="LENGTHUNIT",Prefix="MILLI",Name="METRE")
    metre=f.create_entity("IfcSIUnit",UnitType="LENGTHUNIT",Name="METRE")
    if units:f.create_entity("IfcProject",GlobalId=g(1),UnitsInContext=f.create_entity("IfcUnitAssignment",Units=[mm]))
    level=f.create_entity("IfcBuildingStorey",GlobalId=g(2),Name="Nivel 01")
    room=f.create_entity("IfcSpace",GlobalId=g(3),Name="R101")
    other=f.create_entity("IfcSpace",GlobalId=g(4),Name="R102")
    f.create_entity("IfcRelAggregates",GlobalId=g(5),RelatingObject=level,RelatedObjects=[room,other])
    point=lambda *c:f.create_entity("IfcCartesianPoint",Coordinates=c)
    direction=lambda *x:f.create_entity("IfcDirection",DirectionRatios=x)
    axis=lambda loc,ref=None,z=None:f.create_entity("IfcAxis2Placement3D",Location=loc,RefDirection=ref,Axis=z)
    parent=f.create_entity("IfcLocalPlacement",RelativePlacement=axis(point(1000.,2000.,3000.),direction(0.,1.,0.)))
    local=f.create_entity("IfcLocalPlacement",PlacementRelTo=parent,RelativePlacement=axis(point(100.,0.,0.)))
    door=f.create_entity("IfcDoor",GlobalId=g(6),Name="=FORMULA",Tag="D001",OverallWidth=900.,OverallHeight=2100.,ObjectPlacement=local)
    f.create_entity("IfcRelContainedInSpatialStructure",GlobalId=g(7),RelatingStructure=room,RelatedElements=[door])
    if ambiguous:f.create_entity("IfcRelContainedInSpatialStructure",GlobalId=g(70),RelatingStructure=other,RelatedElements=[door])
    f.create_entity("IfcRelSpaceBoundary",GlobalId=g(8),RelatingSpace=other,RelatedBuildingElement=door,PhysicalOrVirtualBoundary="PHYSICAL",InternalOrExternalBoundary="INTERNAL")
    width=f.create_entity("IfcQuantityLength",Name="Width",LengthValue=1000.0)
    qto=f.create_entity("IfcElementQuantity",GlobalId=g(9),Name="Qto_DoorBaseQuantities",Quantities=[width])
    typ=f.create_entity("IfcDoorType",GlobalId=g(10),Name="Type X",HasPropertySets=[qto],
                        PredefinedType="DOOR",OperationType="SINGLE_SWING_LEFT",ParameterTakesPrecedence=False)
    f.create_entity("IfcRelDefinesByType",GlobalId=g(11),RelatingType=typ,RelatedObjects=[door])
    explicit=f.create_entity("IfcPropertySingleValue",Name="Depth",NominalValue=f.create_entity("IfcLengthMeasure",0.15),Unit=metre)
    not_length=f.create_entity("IfcPropertySingleValue",Name="Width",NominalValue=f.create_entity("IfcReal",100.0))
    additional=[f.create_entity("IfcPropertySingleValue",Name=name,NominalValue=f.create_entity("IfcLengthMeasure",value)) for name,value in [("Drop From Ceiling",-150.),("Light Casing Length",400.),("Elevation",0.)]] if extra_lengths else []
    pset=f.create_entity("IfcPropertySet",GlobalId=g(12),Name="Pset_Custom",HasProperties=[explicit,not_length,*additional])
    f.create_entity("IfcRelDefinesByProperties",GlobalId=g(13),RelatedObjects=[door],RelatingPropertyDefinition=pset)
    down=f.create_entity("IfcLocalPlacement",RelativePlacement=axis(point(300.,400.,500.),direction(1.,0.,0.),direction(0.,0.,-1.)))
    fi=f.create_entity("IfcLightFixture",GlobalId=g(14),Name="Fixture",ObjectPlacement=down)
    f.create_entity("IfcRelContainedInSpatialStructure",GlobalId=g(15),RelatingStructure=level,RelatedElements=[fi])
    proxy=f.create_entity("IfcBuildingElementProxy",GlobalId=g(16),Name="Unknown proxy")
    if duplicate:f.create_entity("IfcWindow",GlobalId=g(6),Name="Duplicate GUID")
    if cycle:local.PlacementRelTo=local
    return f.to_string().encode()

def get_door(report):return next(p for p in report["products"] if p["ifc_class"]=="IfcDoor")

def request(report,items):
    return {"schema":"ifc-product-overlay/v1","register_sha256":report["register_sha256"],"project":"Demo","revision":"A","paper":"A3","scale":100,
            "symbols":{"DEMO":[{"kind":"circle","center":[0.,0.],"radius":.05}]},"storey_levels":{g(2):"N1"},"confirm_common_coordinates":True,"placements":items}

def pick(guid,**extra):return {"guid":guid,"symbol":"DEMO","discipline":"electricidad",**extra}

def test_explicit_facts_units_relationships_and_native_origins():
    b=fixture();r=inspect("model.ifc",b)
    assert r["source_sha256"]==sha(b)
    assert r["coverage"]["products"]==2 and r["coverage"]["explicit_type_assignments"]==1
    door=get_door(r)
    assert door["identity_status"]=="unique"
    assert door["spatial"]["room"]["guid"]==g(3) and door["spatial"]["storey"]["guid"]==g(2)
    assert door["spatial"]["space_boundaries"][0]["target"]["guid"]==g(4)
    assert door["type_assignments"][0]["target"]["guid"]==g(10)
    assert door["type_assignments"][0]["target"]["operation_type"]=="SINGLE_SWING_LEFT"
    facts={(d["scope"],d["name"],d["kind"]):d for d in door["dimensions"]}
    assert facts[("occurrence","OverallWidth","attribute")]["value_m"]==pytest.approx(.9)
    assert facts[("type","Width","quantity_length")]["value_m"]==pytest.approx(1.)
    assert facts[("occurrence","Depth","property_length")]["value_m"]==pytest.approx(.15)
    assert len(facts)==4 # IfcReal Width is NOT an explicit length
    assert door["placement"]["origin_m"]==pytest.approx([1.,2.1,3.])
    assert door["placement"]["rotation_deg"]==pytest.approx(90)
    assert next(p for p in r["products"] if p["ifc_class"]=="IfcLightFixture")["placement"]["upright_xy"] is False
    assert r==inspect("model.ifc",b)
    with zipfile.ZipFile(io.BytesIO(package("model.ifc",b,r["register_sha256"]))) as z:
        rows=list(csv.DictReader(io.StringIO(z.read("products.csv").decode("utf-8-sig"))))
        assert rows[0]["name"]=="'=FORMULA"
        assert rows[0]["room_guid"]==g(3)
        assert rows[0]["type_identity_status"]=="unique" and rows[0]["storey_identity_status"]=="unique" and rows[0]["room_identity_status"]=="unique"
        assert rows[0]["upright_xy"]=="True" and rows[0]["placement_chain_count"]=="2"
        assert rows[0]["space_boundary_candidate_count"]=="1" and rows[0]["source_length_unit_status"]=="explicit"
        assert "tipo Texto" in z.read("README.txt").decode("utf-8-sig")
        count=list(csv.DictReader(io.StringIO(z.read("type-groups.csv").decode("utf-8-sig"))))
        assert len(count)==1 and count[0]["existing_instance_count"]=="1"
        assert json.loads(z.read("product-register.json"))["register_sha256"]==r["register_sha256"]
    with pytest.raises(ValueError,match="cambió"):package("model.ifc",b+b"\n",r["register_sha256"])

def test_fail_closed_ambiguous_spatial_duplicate_guid_no_unit_and_cycles():
    r=inspect("model.ifc",fixture(ambiguous=True,duplicate=True))
    door=get_door(r)
    assert door["identity_status"]=="invalid_or_ambiguous"
    assert door["spatial"]["room"] is None and door["spatial"]["storey"] is None and door["spatial"]["status"]=="ambiguous_containment"
    r=inspect("model.ifc",fixture(units=False))
    door=get_door(r)
    assert door["placement"]["status"]=="unit_unresolved"
    assert next(d for d in door["dimensions"] if d["name"]=="OverallWidth")["value_m"] is None
    assert next(d for d in door["dimensions"] if d["name"]=="Depth")["value_m"]==pytest.approx(.15)
    r=inspect("model.ifc",fixture(cycle=True))
    assert get_door(r)["placement"]["status"]=="unsupported_or_invalid_placement"
    with pytest.raises(ValueError):inspect("model.ifc",b"bad")

def test_source_bound_overlay_with_author_orientation_and_blockers():
    b=fixture();r=inspect("model.ifc",b)
    p=propose_overlay("model.ifc",b,request(r,[pick(g(6)),pick(g(14))]))
    assert p["proposed"]==1 and p["blocked"]==[{"guid":g(14),"reason":"missing_or_nonplanar_local_placement"}]
    with pytest.raises(ValueError,match="parcial"):export_overlay("model.ifc",b,p["request"],p["confirmation_sha256"])
    q=request(r,[pick(g(6)),pick(g(14),absolute_rotation_deg=180,rotation_source_ref="Approved document marker")])
    p=propose_overlay("model.ifc",b,q)
    assert p["proposed"]==2 and not p["blocked"]
    assert p["overlay_contract"]["source_bindings"]=={"model.ifc":sha(b)}
    assert p["overlay_contract"]["operations"][0]["at"]==pytest.approx([1.,2.1])
    assert p["overlay_contract"]["operations"][1]["rotation_deg"]==180
    assert p["provenance"][1]["rotation_evidence"]["mode"]=="author_absolute"
    assert p["provenance"][1]["type_evidence"]["status"]=="missing_or_ambiguous"
    assert p["provenance"][1]["type_evidence"]["selection_mode"]=="author_selected_occurrence_symbol_not_type_mapping"
    with zipfile.ZipFile(io.BytesIO(export_overlay("model.ifc",b,q,p["confirmation_sha256"]))) as z:
        spec=json.loads(z.read("overlay-contract.json"))
        assert spec==p["overlay_contract"]
    with pytest.raises(ValueError,match="obsoleto"):propose_overlay("model.ifc",b+b"\n",q)
    with pytest.raises(ValueError,match="comunes"):propose_overlay("model.ifc",b,{**q,"confirm_common_coordinates":False})

@pytest.mark.asyncio
async def test_api_product_inspect_register_and_overlay():
    b=fixture();files={"file":("model.ifc",b,"application/octet-stream")}
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url="http://test") as c:
        a=await c.post("/api/v1/ifc-products/inspect",files=files)
        assert a.status_code==200,a.text
        r=a.json()
        z=await c.post("/api/v1/ifc-products/export",files=files,data={"confirmation_sha256":r["register_sha256"]})
        assert z.status_code==200 and zipfile.is_zipfile(io.BytesIO(z.content))
        q=request(r,[pick(g(6))])
        p=await c.post("/api/v1/ifc-products/overlay/preview",files=files,data={"request":json.dumps(q)})
        assert p.status_code==200,p.text
        z=await c.post("/api/v1/ifc-products/overlay/export",files=files,data={"request":json.dumps(q),"confirmation_sha256":p.json()["confirmation_sha256"]})
        assert z.status_code==200 and zipfile.is_zipfile(io.BytesIO(z.content))


def test_csv_formula_neutralization_unicode_prefixes_and_no_numeric_corruption():
    originals=["=1+1","＋1","－123","＠SUM(1)","＝1","\u200b=1","\ufeff+1","\tSAFE","  -1","−1","normal",g(6),-1]
    rows=list(csv.DictReader(io.StringIO(_csv(["value"],[{"value":v} for v in originals]).decode("utf-8-sig"))))
    assert [r["value"] for r in rows[:10]]==["'"+v for v in originals[:10]]
    assert [r["value"] for r in rows[10:]]==["normal",g(6),"-1"]


def test_other_typed_lengths_keep_exact_semantics_and_evidence():
    b=fixture(extra_lengths=True);r=inspect("model.ifc",b)
    cov=r["coverage"]
    assert cov["named_dimension_facts"]==4 and cov["other_typed_length_facts"]==3
    assert cov["products_with_named_dimensions"]==cov["products_with_other_typed_lengths"]==1
    door=get_door(r); facts={d["name"]:d for d in door["dimensions"]}
    f=ifc.file.from_string(b.decode())
    for name,raw,metres in [("Drop From Ceiling",-150.,-.15),("Light Casing Length",400.,.4),("Elevation",0.,0.)]:
        d=facts[name]
        assert d["semantic_status"]=="other_typed_length" and d["value_status"]=="typed_finite_value"
        assert d["value_ifc_type"]=="IfcLengthMeasure" and d["raw_value"]==raw and d["value_m"]==pytest.approx(metres)
        assert f.by_id(d["value_step_id"]).Name==name and f.by_id(d["set_step_id"]).Name=="Pset_Custom"
        assert f.by_id(d["owner_step_id"]).GlobalId==g(6)
    with zipfile.ZipFile(io.BytesIO(package("model.ifc",b,r["register_sha256"]))) as z:
        rows=list(csv.DictReader(io.StringIO(z.read("dimensions.csv").decode("utf-8-sig"))))
        assert next(d for d in rows if d["name"]=="Elevation")["semantic_status"]=="other_typed_length"
        assert next(d for d in rows if d["name"]=="Drop From Ceiling")["raw_value"]=="-150.0"


def test_products_uses_shared_runtime_bounds_and_generic_transport_error(monkeypatch):
    from app.core import ifc_runtime as rt
    from app.core import ifc_products as products
    seen={}
    def fail(command,payload,wall,max_output):
        seen.update(command=command,payload=payload,wall=wall,max_output=max_output)
        raise rt.IFCWorkerError("private transport detail")
    monkeypatch.setattr(rt,"_capture_worker",fail)
    with pytest.raises(ValueError,match="dentro de límites IFC") as exc:
        products.inspect("model.ifc",b"untrusted")
    assert "private transport detail" not in str(exc.value)
    assert seen["wall"]==40 and seen["max_output"]==40*1024**2
    assert seen["command"][-1].endswith("ifc_products_worker.py")
    assert seen["command"][1:4]==["-E","-s","-B"]
    assert seen["payload"]==b"untrusted"
    with rt.kernel_slot():pass


def test_invalid_utf8_returns_generic_worker_error():
    with pytest.raises(ValueError,match="IFC STEP inválido") as exc:
        inspect("model.ifc",b"ISO-10303-21;\xffEND-ISO-10303-21;")
    assert "codec" not in str(exc.value)
