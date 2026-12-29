import json
import ifcopenshell as ifc
import pytest,httpx
from fastapi import FastAPI
from app.core.ifc_product_delta import compare
from app.core.ifc_product_scope import DEFAULT_PROFILE,AUTHORED_PROFILE
from app.core.ifc_cross_guid import candidates,confirm
from app.api.ifc_cross_guid import router
from test_ifc_products import fixture,g


def pair(collision=None):
    f=ifc.file.from_string(fixture().decode());before=f.to_string().encode()
    door=f.by_guid(g(6));door.GlobalId=g(60);door.Name="Revised";door.OverallWidth=1000.
    if collision=="proxy":f.create_entity("IfcBuildingElementProxy",GlobalId=g(70),Name="Excluded proxy",Tag="D001")
    elif collision=="generic_proxy":f.create_entity("IfcProxy",GlobalId=g(70),Name="Generic product proxy",ProxyType="PRODUCT",Tag="D001")
    elif collision=="duplicate":f.create_entity("IfcDoor",GlobalId=g(70),Name="Other",Tag="D001")
    elif collision=="class":
        f.remove(door);f.create_entity("IfcWindow",GlobalId=g(70),Name="Window",Tag="D001")
    elif collision=="whitespace":door.Tag=" D001 "
    elif collision=="missing":door.Tag=None
    elif collision=="type_and_measure":
        f.by_guid(g(10)).GlobalId=g(80)
        prop=next(p for p in f.by_type("IfcPropertySingleValue") if p.Name=="Depth")
        prop.NominalValue=f.create_entity("IfcPositiveLengthMeasure",.2)
    return before,f.to_string().encode()


def reviewed(a,b,scope=DEFAULT_PROFILE):
    r=compare("A.ifc",a,"B.ifc",b,False,scope)
    args=("A.ifc",a,"B.ifc",b,scope,False,r["baseline"]["register_sha256"],r["current"]["register_sha256"],r["confirmation_sha256"])
    return r,args


def mapping(c,note="Revisión manual de referencias"):
    return {"candidate_sha256":c["candidate_sha256"],"before_guid":c["before"]["guid"],"after_guid":c["after"]["guid"],"confirm_mapping":True,"note":note}


def test_exact_unique_tag_candidate_and_separate_human_declared_comparison():
    a,b=pair();r,args=reviewed(a,b)
    assert r["coverage"]=={"matched_no_detected_changes":1,"observed_only_after":1,"observed_only_before":1}
    q=candidates(*args)
    assert q["coverage"]["candidate_pairs"]==1 and q["coverage"]["unpaired_before"]==q["coverage"]["unpaired_after"]==0
    c=q["candidates"][0]
    assert c["tag"]=="D001" and c["before"]["guid"]==g(6) and c["after"]["guid"]==g(60)
    assert c["global_tag_before"]["count"]==c["global_tag_after"]["count"]==1
    result=confirm(*args,q["candidate_report_sha256"],"Profesional DEMO",[mapping(c)])
    assert result["coverage"]["declared_pairs"]==1
    assert not result["identity_authenticated"] and not result["original_guid_ledger_modified"] and not result["closure_contract_generated"]
    row=result["declared_pairs"][0]
    assert row["status"]=="human_declared_cross_guid_not_authenticated"
    assert {x["field"] for x in row["metadata_and_length_changes"]}=={"name","occurrence/attribute//OverallWidth"}
    assert r==compare("A.ifc",a,"B.ifc",b)
    assert result==confirm(*args,q["candidate_report_sha256"],"Profesional DEMO",[mapping(c)])


@pytest.mark.parametrize("reason,expected",[("proxy","tag_not_globally_unique"),("generic_proxy","tag_not_globally_unique"),("duplicate","tag_not_globally_unique"),("class","exact_tag_different_ifc_class"),("whitespace","missing_or_unsupported_exact_tag"),("missing","missing_or_unsupported_exact_tag")])
def test_fail_closed_tag_collisions_and_unsupported_labels(reason,expected):
    a,b=pair(reason);_,args=reviewed(a,b)
    q=candidates(*args)
    assert not q["candidates"] and expected in q["coverage"]["unpaired_reasons"]
    if reason in ("proxy","generic_proxy"):
        row=next(x for x in q["unpaired"] if x["side"]=="before")
        assert row["global_tag_after"]["count"]==2
        assert any(not e["in_scope"] for e in row["global_tag_after"]["examples"])


def test_human_mapping_rejects_stale_hash_wrong_pair_duplicate_missing_confirmation():
    a,b=pair();_,args=reviewed(a,b);q=candidates(*args);c=q["candidates"][0];m=mapping(c)
    with pytest.raises(ValueError,match="registros fuente"):candidates(*args[:-3],"0"*64,*args[-2:])
    with pytest.raises(ValueError,match="comparación cambió"):candidates(*args[:-1],"0"*64)
    with pytest.raises(ValueError,match="candidatos cambió"):confirm(*args,"0"*64,"PM",[m])
    for maps in ([m,m],[{**m,"after_guid":g(14)}],[{**m,"before_guid":g(60),"after_guid":g(6)}],
                 [{**m,"confirm_mapping":False}],[{**m,"note":""}],[{**m,"candidate_sha256":"0"*64}]):
        with pytest.raises(ValueError):confirm(*args,q["candidate_report_sha256"],"PM",maps)


def test_type_and_measure_ambiguity_abstain_and_authored_profile_supported():
    a,b=pair("type_and_measure");_,args=reviewed(a,b,AUTHORED_PROFILE);q=candidates(*args)
    assert q["scope_profile"]==AUTHORED_PROFILE and len(q["candidates"])==1
    r=confirm(*args,q["candidate_report_sha256"],"PM",[mapping(q["candidates"][0])])
    row=r["declared_pairs"][0]
    assert {u["reason"] for u in row["unresolved_evidence"]}=={"type_identity_not_same_unique_guid","typed_length_semantics_incompatible"}
    assert not any("Depth" in c["field"] for c in row["metadata_and_length_changes"])


@pytest.mark.asyncio
async def test_api_separate_candidate_and_declaration():
    a,b=pair();r,args=reviewed(a,b)
    app=FastAPI();app.include_router(router,prefix="/api/v1/ifc-cross-guid")
    files={"baseline":("A.ifc",a),"current":("B.ifc",b)}
    fields={"scope_profile":DEFAULT_PROFILE,"baseline_register_sha256":args[-3],"current_register_sha256":args[-2],"comparison_sha256":args[-1]}
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url="http://test") as c:
        q=await c.post("/api/v1/ifc-cross-guid/candidates",files=files,data=fields)
        assert q.status_code==200,q.text
        report=q.json()
        d=await c.post("/api/v1/ifc-cross-guid/declare",files=files,data={**fields,"candidate_report_sha256":report["candidate_report_sha256"],
          "declared_by":"PM","mappings_json":json.dumps([mapping(report["candidates"][0])])})
        assert d.status_code==200,d.text
        assert d.json()["schema"]=="ifc-cross-guid-declared-review/v1"
