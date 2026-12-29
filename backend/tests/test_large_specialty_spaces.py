import io,json,zipfile
from collections import Counter

import ezdxf
import fitz
import ifcopenshell
import ifcopenshell.guid
import pytest

from app.core import large_specialty as draft
from app.core.large_specialty_spaces import SpaceAncestry
from large_ifc_main import create_app
from test_large_ifc import client,DIGEST
from test_large_specialty import fixture,head,sha,BASE


def specimens():
    raw,cfg,beam_guid=fixture()
    m=ifcopenshell.file.from_string(raw.decode())
    first=m.by_guid(beam_guid);storey=m.by_id(cfg["storey_step_id"])
    other=next(s for s in m.by_type("IfcBuildingStorey") if s.id()!=storey.id())
    def space(name):
        return m.create_entity("IfcSpace",GlobalId=ifcopenshell.guid.new(),Name=name,CompositionType="ELEMENT")
    def agg(parent,child,guid=None):
        return m.create_entity("IfcRelAggregates",GlobalId=guid or ifcopenshell.guid.new(),RelatingObject=parent,RelatedObjects=[child])
    def contained(target,name):
        e=m.create_entity("IfcBeam",GlobalId=ifcopenshell.guid.new(),Name=name,
                          ObjectPlacement=first.ObjectPlacement,Representation=first.Representation)
        m.create_entity("IfcRelContainedInSpatialStructure",GlobalId=ifcopenshell.guid.new(),RelatingStructure=target,RelatedElements=[e])
        return e
    immediate=space("Immediate");nested=space("Nested")
    agg(storey,immediate);agg(immediate,nested)
    one=contained(immediate,"Direct space child");two=contained(nested,"Nested space child")
    elsewhere=space("Other floor");agg(other,elsewhere);contained(elsewhere,"Other child")
    ambiguous=space("Ambiguous");agg(storey,ambiguous);agg(other,ambiguous);contained(ambiguous,"Ambiguous child")
    cycle_a,cycle_b=space("CycleA"),space("CycleB");agg(cycle_a,cycle_b);agg(cycle_b,cycle_a);contained(cycle_a,"Cycle")
    missing=space("Missing");contained(missing,"Missing")
    building=m.create_entity("IfcBuilding",GlobalId=ifcopenshell.guid.new(),Name="Building",CompositionType="ELEMENT")
    no_storey=space("Building not storey");agg(building,no_storey);contained(no_storey,"Unsupported ancestry")
    duplicate_rel=space("Duplicate relation GUID");dup=ifcopenshell.guid.new();agg(storey,duplicate_rel,dup)
    third=space("Other duplicated relation GUID");agg(storey,third,dup);contained(duplicate_rel,"Duplicate relation")
    competing=space("Competing");agg(storey,competing)
    m.create_entity("IfcRelContainedInSpatialStructure",GlobalId=ifcopenshell.guid.new(),RelatingStructure=other,RelatedElements=[competing])
    contained(competing,"Competing")
    nest=space("Nested competing");agg(storey,nest)
    m.create_entity("IfcRelNests",GlobalId=ifcopenshell.guid.new(),RelatingObject=other,RelatedObjects=[nest])
    contained(nest,"Nesting competitor")
    duplicate_space=space("Duplicate space GUID");agg(storey,duplicate_space)
    another=space("Duplicate space GUID elsewhere");another.GlobalId=duplicate_space.GlobalId
    contained(duplicate_space,"Duplicate space")
    cfg2={**cfg,"schema":draft.SPACE_SCHEMA,"confirm_explicit_space_ancestry":True}
    return m.to_string().encode(),cfg,cfg2,beam_guid,{one.GlobalId:1,two.GlobalId:2}


def unzip(z):
    with zipfile.ZipFile(io.BytesIO(z)) as f:return json.loads(f.read("manifest.json")),f.read("specialty.dxf"),f.read("specialty.pdf")


def test_catalog_and_direct_stay_separate_and_expanded_provenance():
    raw,cfg,cfg2,beam,spaces=specimens();digest=sha(raw)
    plain=draft.run("A.ifc",raw,digest)
    assert plain["schema"]=="large-specialty-storey-catalog/v1"
    assert all("explicit_unique_space_descendant_elements" not in s for s in plain["storeys"])
    catalog=draft.run("A.ifc",raw,digest,space_catalog=True)
    assert catalog["schema"]=="large-specialty-storey-spaces-catalog/v1"
    target=next(s for s in catalog["storeys"] if s["guid"]==cfg["storey_guid"])
    assert target["explicit_direct_elements"]==1 and target["explicit_unique_space_descendant_elements"]==2
    direct,_,_=unzip(draft.run("A.ifc",raw,digest,cfg))
    assert direct["schema"]=="large-specialty-documentary-draft/v1" and direct["coverage"]["included_elements"]==1
    assert "space_ancestry_inventory" not in direct and direct["included"][0]["guid"]==beam
    expanded,d,p=unzip(draft.run("A.ifc",raw,digest,cfg2))
    assert expanded["schema"]=="large-specialty-space-documentary-draft/v1"
    c=expanded["coverage"]
    assert c["direct_selected_elements"]==c["direct_included_elements"]==1
    assert c["space_descendant_selected_elements"]==c["space_descendant_included_elements"]==2
    assert c["included_elements"]==3 and c["segments"]==12
    assert not expanded["professional_approval"] and not expanded["whole_level_coverage_verified"]
    for item in expanded["included"]:
        if item["guid"]==beam:assert item["selection_scope"]=="direct_storey" and item["aggregation_chain"]==[]
        else:
            assert item["selection_scope"]=="explicit_space_descendant" and len(item["aggregation_chain"])==spaces[item["guid"]]
            chain=item["aggregation_chain"]
            assert chain[0]["child"]==item["containment_target"]
            assert chain[-1]["parent"]["guid"]==cfg["storey_guid"] and chain[-1]["parent"]["step_id"]==cfg["storey_step_id"]
    reasons=Counter(x["reason"] for x in expanded["unselected"])
    for reason in ("space_ancestor_other_storey","ambiguous_space_aggregation","space_ancestry_cycle","missing_space_aggregation",
                   "unsupported_spatial_parent_type","aggregation_relationship_guid_unverified","competing_space_containment_or_nesting","space_or_storey_guid_unverified"):
        assert reasons[reason]>=1,(reason,reasons)
    doc=ezdxf.read(io.StringIO(d.decode()));assert len(doc.modelspace())==12
    assert {e.get_xdata("ARQUITECT")[1].value for e in doc.modelspace()}=={beam,*spaces}
    with fitz.open(stream=p,filetype="pdf") as pdf:assert "DIRECT + EXPLICIT SPACES" in pdf[0].get_text()


def test_explicit_scope_and_combined_ancestry_edge_cap():
    raw,cfg,cfg2,_,_=specimens()
    with pytest.raises(ValueError,match="ascendencia"):draft.validate_request({**cfg2,"confirm_explicit_space_ancestry":False})
    with pytest.raises(ValueError):draft.validate_request({**cfg,"confirm_explicit_space_ancestry":True})
    m=ifcopenshell.file.from_string(raw.decode());guids=Counter(r.GlobalId for r in m.by_type("IfcRoot"))
    with pytest.raises(ValueError,match="Límite"):SpaceAncestry(m,guids,0,0)


@pytest.mark.asyncio
async def test_actual_space_catalog_api_explicit_confirm_and_package():
    raw,cfg,cfg2,beam,spaces=specimens()
    async with client(create_app(DIGEST,enable_specialty=True)) as c:
        r=await c.post(BASE+"/storeys-with-spaces",content=raw,headers=head(raw));assert r.status_code==400
        r=await c.post(BASE+"/storeys-with-spaces",content=raw,headers=head(raw,**{"X-Confirm-Space-Ancestry":"true"}))
        assert r.status_code==200,r.text
        assert r.json()["schema"]=="large-specialty-storey-spaces-catalog/v1"
        r=await c.post(BASE+"/generate",content=raw,headers=head(raw,cfg2))
        assert r.status_code==200,r.text
        m,_,_=unzip(r.content);assert m["coverage"]["space_descendant_included_elements"]==2
