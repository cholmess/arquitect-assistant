"""Explicit dimension/ratio conversion factors; no inference from names."""
from decimal import Decimal
import ifcopenshell as ifc
import pytest
from app.core.ifc_products_worker import unit_factor,exact_unit_factor,project_unit,MAX_UNIT_CHAIN
from app.core.ifc_products import inspect
from app.core.ifc_product_delta import compare
from app.core.ifc_product_closure import draft
from test_ifc_products import fixture,get_door,g


def base():
    f=ifc.file.from_string(fixture().decode())
    metre=next(u for u in f.by_type("IfcSIUnit") if u.Name=="METRE" and not u.Prefix)
    return f,metre


def conversion(f,component,value=.3048,kind="IfcRatioMeasure",exponents=(1,0,0,0,0,0,0),name="NO_SCALE_INFERENCE",offset=False):
    dimensions=f.create_entity("IfcDimensionalExponents",*exponents)
    measure=f.create_entity("IfcMeasureWithUnit",ValueComponent=f.create_entity(kind,value),UnitComponent=component)
    args={"Dimensions":dimensions,"UnitType":"LENGTHUNIT","Name":name,"ConversionFactor":measure}
    if offset:args["ConversionOffset"]=0.
    return f.create_entity("IfcConversionBasedUnitWithOffset" if offset else "IfcConversionBasedUnit",**args)


def install_project(f,unit):
    f.by_type("IfcProject")[0].UnitsInContext.Units=[unit]


def test_ratio_length_unit_reaches_attributes_and_local_origin_with_evidence():
    f,metre=base();foot=conversion(f,metre,name="any custom unit")
    install_project(f,foot)
    report=inspect("ratio.ifc",f.to_string().encode());door=get_door(report)
    assert report["length_unit"]["metres_per_unit"]==pytest.approx(.3048)
    chain=report["length_unit"]["conversion_chain"]
    assert chain[0]["factor_ifc_type"]=="IfcRatioMeasure" and chain[0]["dimension_exponents"]==[1,0,0,0,0,0,0]
    assert chain[0]["dimensions_step_id"]==foot.Dimensions.id() and chain[0]["conversion_factor_step_id"]==foot.ConversionFactor.id()
    assert chain[0]["component_unit_step_id"]==metre.id() and chain[1]["name"]=="METRE"
    width=next(d for d in door["dimensions"] if d["name"]=="OverallWidth")
    assert width["raw_numeric_repr"]=="900.0" and Decimal(width["metres_per_unit_decimal"])==Decimal(".3048")
    assert width["value_m"]==pytest.approx(274.32) and width["unit_conversion_chain"]==chain
    assert door["placement"]["status"]=="explicit_local_chain"
    assert door["placement"]["origin_m"]==pytest.approx([304.8,640.08,914.4])
    assert door["placement"]["rotation_deg"]==pytest.approx(90)
    explicit=next(d for d in door["dimensions"] if d["name"]=="Depth")
    assert explicit["value_m"]==pytest.approx(.15) and "unit_conversion_chain" not in explicit


def test_explicit_property_nested_ratio_and_decimal_closure_value():
    f,metre=base();foot=conversion(f,metre);half=conversion(f,foot,.5,name="not named feet")
    item=next(p for p in f.by_type("IfcPropertySingleValue") if p.Name=="Depth")
    item.Unit=half;item.NominalValue=f.create_entity("IfcLengthMeasure",1.23)
    old=f.to_string().encode();item.NominalValue=f.create_entity("IfcLengthMeasure",1.24);new=f.to_string().encode()
    r=compare("A.ifc",old,"B.ifc",new)
    p=next(p for p in r["products"] if p["guid"]==g(6))
    idx=next(i for i,c in enumerate(p["changes"]) if c["field"]=="occurrence/property_length/Pset_Custom/Depth")
    evidence=p["changes"][idx]["before"]
    assert Decimal(evidence["metres_per_unit_decimal"])==Decimal(".1524")
    assert len(evidence["unit_conversion_chain"])==3
    e=draft("A.ifc",old,"B.ifc",new,False,r["confirmation_sha256"],[
        {"guid":g(6),"change_index":idx,"id":"D-01","field":"depth","unit":"mm","required_roles":["schedule"],"confirm_mapping":True}])
    assert e["contract"]["changes"][0]["old"]=="187.452" and e["contract"]["changes"][0]["new"]=="188.976"


@pytest.mark.parametrize("case",["bad_dimensions","bad_component","wrong_select","raw_real","zero","negative","extreme","offset","cycle","too_deep"])
def test_invalid_conversion_declines_without_name_fallback(case):
    f,metre=base()
    if case=="bad_dimensions":u=conversion(f,metre,exponents=(0,1,0,0,0,0,0),name="FOOT")
    elif case=="bad_component":
        area=f.create_entity("IfcSIUnit",UnitType="AREAUNIT",Name="SQUARE_METRE")
        u=conversion(f,area,name="FOOT")
    elif case=="wrong_select":u=conversion(f,metre,kind="IfcAreaMeasure",name="FOOT")
    elif case=="raw_real":u=conversion(f,metre,kind="IfcReal",name="FOOT")
    elif case=="zero":u=conversion(f,metre,value=0.,name="FOOT")
    elif case=="negative":u=conversion(f,metre,value=-.3048,name="FOOT")
    elif case=="extreme":u=conversion(f,metre,value=1e100,name="FOOT")
    elif case=="offset":u=conversion(f,metre,offset=True,name="FOOT")
    elif case=="cycle":
        u=conversion(f,metre,name="FOOT");u.ConversionFactor.UnitComponent=u
    else:
        u=metre
        for _ in range(MAX_UNIT_CHAIN):u=conversion(f,u,value=1.,name="FOOT")
    assert unit_factor(u) is None and exact_unit_factor(u) is None
    install_project(f,u)
    _,report=project_unit(f)
    assert report["status"]=="unsupported_length_unit" and report["metres_per_unit"] is None
    assert "conversion_chain" not in report


def test_invalid_explicit_property_unit_no_fallback_and_ambiguous_project_units():
    f,metre=base()
    p=next(p for p in f.by_type("IfcPropertySingleValue") if p.Name=="Depth")
    p.Unit=conversion(f,metre,exponents=(0,1,0,0,0,0,0),name="FOOT")
    r=inspect("bad-property.ifc",f.to_string().encode());door=get_door(r)
    assert next(d for d in door["dimensions"] if d["name"]=="Depth")["value_m"] is None
    assert next(d for d in door["dimensions"] if d["name"]=="OverallWidth")["value_m"]==pytest.approx(.9)
    # Explicit valid per-fact length unit survives ambiguous project units;
    # the placement and other project-unit facts must still abstain.
    p.Unit=conversion(f,metre)
    f.by_type("IfcProject")[0].UnitsInContext.Units=[metre,p.Unit]
    r=inspect("ambiguous.ifc",f.to_string().encode());door=get_door(r)
    assert r["length_unit"]["status"]=="missing_or_ambiguous_length_unit"
    assert door["placement"]["status"]=="unit_unresolved"
    assert next(d for d in door["dimensions"] if d["name"]=="OverallWidth")["value_m"] is None
    assert next(d for d in door["dimensions"] if d["name"]=="Depth")["value_m"]==pytest.approx(.15*.3048)
