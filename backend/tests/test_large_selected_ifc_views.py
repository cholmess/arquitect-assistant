"""Actual selected-occurrence dedicated mesh proof, no native drawing claim."""
import copy
import json

import ifcopenshell
import ifcopenshell.api
import pytest

from app.core import large_selected_ifc_views as op
from app.core import declared_ifc_views as ordinary
from app.core.plan_compiler import MAX_FILE
from app.core.cad_revision import proposal_id
from test_declared_ifc_views import fixture


def setup(pad=False):
    raw,floor,wall,gear,high,upstairs=fixture()
    if pad:raw+=b" "*(17*1024**2)
    inv=op.inventory("Source selections.ifc",raw);i=json.loads(inv)
    return raw,inv,i,floor,wall,gear,high,upstairs


def choice(i,floor,rows,mode="section",plane=1.2):
    return {"schema":op.DECLARATION,"source":i["source"],"inventory_sha256":i["inventory_sha256"],
            "frame_declaration":{"reference":"Synthetic declared SI, no transform","confirm_project_si_coordinates_no_transform":True},
            "view":{"view_id":"AR","declared_role":"Selected-authored","palette_role":"arquitectura","storey":floor,
                    "mode":mode,"plane_z":plane,"band_bottom":0,"band_top":3 if mode=="section" else plane,
                    "selected_occurrences":[{**r,"membership":"unique_direct_storey"} for r in rows]}}


def test_actual_oversized_unchanged_source_selected_only_geometry_complete_ledger():
    raw,inv,i,floor,wall,gear,high,upstairs=setup(True)
    assert len(raw)>MAX_FILE and i["source"]==op.source("Source selections.ifc",raw)
    with pytest.raises(ValueError):ordinary.inventory("A.ifc",raw)
    c=choice(i,floor,[wall,high]);decl=op.work.canonical(c)
    plan,geometry=op.prepare("Source selections.ifc",raw,inv,decl);r=json.loads(plan)
    assert r["status"]=="ready_for_selected_native_preparation"
    assert r["source"]==i["source"] and r["proof_sha256"]==proposal_id({k:v for k,v in r.items() if k!="proof_sha256"})
    assert r["counts"]["selected"]==2 and r["counts"]["selected_iterator_count"]==2
    assert r["counts"]["emitted"]==r["counts"]["selected_omitted"]==1
    assert r["counts"]["unselected"]==2 and len(geometry)==1
    assert geometry[0]["guid"]==wall["guid"] and geometry[0]["source_sha256"]==i["source"]["sha256"]
    assert geometry[0]["discipline"]=="arquitectura" and len(geometry[0]["segments"])==8
    byguid={x["guid"]:x for x in r["selected"]};assert byguid[high["guid"]]["reason"]=="outside_declared_cut_or_band"
    assert byguid[wall["guid"]]["endpoint_multiset_sha256"]==proposal_id(geometry[0]["segments"])
    assert {x["guid"]:x["reason"] for x in r["unselected"]}=={
        gear["guid"]:"not_explicitly_selected",upstairs["guid"]:"other_authored_storey"}
    assert r["source_inventory_reproduced"] and r["geometry_requested_only_selected"]
    assert r["drawing_written"] is r["professional_approval"] is r["design_inferred"] is r["alignment_verified"] is False
    assert op.plan("Source selections.ifc",raw,inv,decl)==plan
    assert op.source("Source selections.ifc",raw)==i["source"]


@pytest.fixture(scope="module")
def small():
    return setup()


def test_projection_only_explicit_one_and_empty_selected_cut_abstains(small):
    raw,inv,i,floor,wall,gear,high,upstairs=small
    c=choice(i,floor,[gear],mode="projection",plane=1.2)
    c["view"]["palette_role"]="otra"
    r,g=op.prepare("Source selections.ifc",raw,inv,op.work.canonical(c));p=json.loads(r)
    assert p["counts"]["selected_iterator_count"]==1 and len(g)==1 and g[0]["guid"]==gear["guid"]
    assert p["counts"]["segments"]==4 and p["counts"]["unselected"]==3
    c=choice(i,floor,[gear])
    r,g=op.prepare("Source selections.ifc",raw,inv,op.work.canonical(c));p=json.loads(r)
    assert p["status"]=="blocked" and g==[] and p["counts"]["selected_omitted"]==1


def test_actual_unique_explicit_space_member_can_be_selected_not_adjacent_members():
    raw,floor,wall,gear,high,upstairs=fixture()
    model=ifcopenshell.file.from_string(raw.decode())
    s=model.by_id(floor["step_id"])
    space=ifcopenshell.api.run("root.create_entity",model,ifc_class="IfcSpace",name="Authored room")
    ifcopenshell.api.run("aggregate.assign_object",model,products=[space],relating_object=s)
    for ref in (gear,high):
        ifcopenshell.api.run("spatial.assign_container",model,products=[model.by_id(ref["step_id"])],relating_structure=space)
    raw=model.to_string().encode()
    inv=op.inventory("Source selections.ifc",raw);i=json.loads(inv)
    c=choice(i,floor,[gear],mode="projection",plane=1.2)
    c["view"]["selected_occurrences"][0]["membership"]="unique_explicit_space_descendant"
    p,g=op.prepare("Source selections.ifc",raw,inv,op.work.canonical(c));r=json.loads(p)
    assert r["counts"]["selected"]==r["counts"]["emitted"]==1 and len(g)==1
    assert r["selected"][0]["space"]["guid"]==space.GlobalId
    witness,=r["selected_space_ancestry"]
    assert witness["aggregation_chain"] and witness["storey"]==floor
    assert proposal_id(witness)==r["selected"][0]["space"]["ancestry_sha256"]
    assert {x["guid"]:x["reason"] for x in r["unselected"]}[high["guid"]]=="not_explicitly_selected"


@pytest.mark.parametrize("mutation",["wrong_guid","wrong_step","wrong_class","wrong_storey","duplicate","wrong_membership","unconfirmed","bad_plane","bool_step","cross_storey","bad_role"])
def test_invalid_exact_selection_refuses_before_geometry_worker(monkeypatch,small,mutation):
    raw,inv,i,floor,wall,gear,high,upstairs=small
    c=choice(i,floor,[wall]);v=c["view"];r=v["selected_occurrences"][0]
    if mutation=="wrong_guid":r["guid"]=gear["guid"]
    if mutation=="wrong_step":r["step_id"]=gear["step_id"]
    if mutation=="wrong_class":r["type"]="IfcPipeSegment"
    if mutation=="wrong_storey":v["storey"]={"step_id":floor["step_id"],"guid":gear["guid"]}
    if mutation=="duplicate":v["selected_occurrences"].append(copy.deepcopy(r))
    if mutation=="wrong_membership":r["membership"]="unique_explicit_space_descendant"
    if mutation=="unconfirmed":c["frame_declaration"]["confirm_project_si_coordinates_no_transform"]=False
    if mutation=="bad_plane":v["plane_z"]=4
    if mutation=="bool_step":r["step_id"]=True
    if mutation=="cross_storey":v["selected_occurrences"]=[{**upstairs,"membership":"unique_direct_storey"}]
    if mutation=="bad_role":v["palette_role"]="inferred_approved"
    monkeypatch.setattr(op,"_capture_worker",lambda *_:pytest.fail("invalid selection reached worker"))
    with pytest.raises(ValueError):op.prepare("Source selections.ifc",raw,inv,op.work.canonical(c))


def test_resealed_fabricated_inventory_requires_real_original_replay(small):
    raw,inv,i,floor,wall,gear,high,upstairs=small
    altered=copy.deepcopy(i)
    row=next(r for r in altered["nonopening_elements"] if r["step_id"]==wall["step_id"])
    row["representation_declared"]=False
    altered["inventory_sha256"]=proposal_id({k:v for k,v in altered.items() if k!="inventory_sha256"})
    decl=op.work.canonical(choice(altered,floor,[wall]))
    with pytest.raises(ValueError,match="inventory changed"):
        op.prepare("Source selections.ifc",raw,op.work.canonical(altered),decl)


def test_exact_source_mismatch_cannot_reuse_prior_inventory(small):
    raw,inv,i,floor,wall,*_=small
    with pytest.raises(ValueError):
        op.prepare("Source selections.ifc",raw+b" ",inv,op.work.canonical(choice(i,floor,[wall])))


def test_worker_result_unbound_geometry_or_omission_refused(monkeypatch,small):
    raw,inv,i,floor,wall,gear,high,upstairs=small
    c=choice(i,floor,[wall])
    actual=op._capture_worker
    def forged(*args,**kwargs):
        reply=actual(*args,**kwargs);assert reply[:1]==b"J"
        r=json.loads(reply[1:]);r["elements"][0].update(gear)
        r["result_sha256"]=proposal_id({k:v for k,v in r.items() if k!="result_sha256"})
        return b"J"+op.work.canonical(r)
    monkeypatch.setattr(op,"_capture_worker",forged)
    with pytest.raises(ValueError,match="Unexpected selected geometry"):
        op.prepare("Source selections.ifc",raw,inv,op.work.canonical(c))


def test_unpadded_ordinary_reference_and_dedicated_selected_endpoints_match(small):
    raw,inv,i,floor,wall,gear,high,upstairs=small
    ordinary_raw=ordinary.inventory("A.ifc",raw);oi=json.loads(ordinary_raw)
    ordinary_d={"schema":ordinary.DECLARATION,"source":oi["source"],"inventory_sha256":oi["inventory_sha256"],
                "frame_declaration":{"reference":"Same synthetic local frame","confirm_project_si_coordinates_no_transform":True},
                "views":[{"view_id":"AR","declared_role":"selected-wall","storey":floor,"mode":"section",
                          "plane_z":1.2,"band_bottom":0,"band_top":3,"selected_occurrences":[wall]}]}
    _,geom=ordinary.prepare("A.ifc",raw,ordinary_raw,op.work.canonical(ordinary_d))
    _,large=op.prepare("Source selections.ifc",raw,inv,op.work.canonical(choice(i,floor,[wall])))
    def lines(rows):return sorted(tuple(sorted(map(tuple,s))) for r in rows for s in r["segments"])
    assert lines(geom["AR"])==lines(large)
    allpoints=[p for s in lines(large) for p in s]
    assert (min(x for x,y in allpoints),max(x for x,y in allpoints),
            min(y for x,y in allpoints),max(y for x,y in allpoints))==(0,5,0,.2)


def test_authored_no_representation_is_omitted_not_sent_to_iterator(small):
    raw,_,_,floor,*_=small
    m=ifcopenshell.file.from_string(raw.decode())
    e=ifcopenshell.api.run("root.create_entity",m,ifc_class="IfcFurniture",name="No representation")
    ifcopenshell.api.run("spatial.assign_container",m,products=[e],relating_structure=m.by_id(floor["step_id"]))
    raw=m.to_string().encode()
    inv=op.inventory("Source selections.ifc",raw);i=json.loads(inv)
    c=choice(i,floor,[{"step_id":e.id(),"guid":e.GlobalId,"type":e.is_a()}])
    p,g=op.prepare("Source selections.ifc",raw,inv,op.work.canonical(c));r=json.loads(p)
    assert r["status"]=="blocked" and g==[] and r["counts"]["selected_iterator_count"]==0
    assert r["selected"][0]["reason"]=="no_representation" and r["counts"]["triangles"]==0


def test_actual_duplicate_guid_not_admitted_even_with_exact_step(small):
    raw,_,_,floor,wall,gear,high,_=small
    m=ifcopenshell.file.from_string(raw.decode())
    m.by_id(high["step_id"]).GlobalId=wall["guid"]
    raw=m.to_string().encode()
    inv=op.inventory("Source selections.ifc",raw);i=json.loads(inv)
    c=choice(i,floor,[wall])
    w=next(x for x in i["nonopening_elements"] if x["step_id"]==wall["step_id"])
    assert w["identity_unique"] is False and w["membership"]=="unresolved"
    with pytest.raises(ValueError,match="unique GUID/STEP/class"):op.prepare("Source selections.ifc",raw,inv,op.work.canonical(c))


def test_selected_worker_response_cannot_invent_counts_or_extra_segments(monkeypatch,small):
    raw,inv,i,floor,wall,gear,high,upstairs=small
    c=choice(i,floor,[wall,gear]);decl=op.work.canonical(c)
    actual=op._capture_worker
    captured=[]
    def capture(*args,**kwargs):
        reply=actual(*args,**kwargs);captured.append(reply);return reply
    monkeypatch.setattr(op,"_capture_worker",capture)
    op.prepare("Source selections.ifc",raw,inv,decl)
    old=json.loads(captured[0][1:])
    mutations=[
        lambda r:r["elements"][0]["segments"].append(copy.deepcopy(r["elements"][0]["segments"][0])),
        lambda r:r.update(selected_iterator_count=1),
        lambda r:r.update(triangles=True),
        lambda r:r["omitted"].clear(),
        lambda r:r["elements"][0]["segments"][0].__setitem__(0,[True,0]),
        lambda r:r["omitted"][0].update(reason="no_representation"),
        lambda r:r.update(declaration_raw={"bytes":len(decl),"sha256":"0"*64}),
    ]
    for mutate in mutations:
        changed=copy.deepcopy(old);mutate(changed)
        changed["result_sha256"]=proposal_id({k:v for k,v in changed.items() if k!="result_sha256"})
        monkeypatch.setattr(op,"_capture_worker",lambda *_:b"J"+op.work.canonical(changed))
        with pytest.raises(ValueError):
            op.prepare("Source selections.ifc",raw,inv,decl)
