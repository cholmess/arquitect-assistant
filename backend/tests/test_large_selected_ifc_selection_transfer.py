import copy
import json
import re

import ifcopenshell
import ifcopenshell.api
import pytest

from app.core import large_selected_ifc_selection_transfer as transfer
from app.core import large_selected_ifc_views as op
from test_declared_ifc_views import fixture
from test_large_selected_ifc_views import choice

canonical=op.work.canonical


def request(a,d,b,storey):
    return canonical({"schema":transfer.REQUEST,"prior_inventory":op.work.ident(a),"prior_declaration":op.work.ident(d),
                      "current_inventory":op.work.ident(b),"current_storey":storey,"confirm_candidate_review_only":True})


def execute(a,d,b,storey):
    return json.loads(transfer.transfer(a,d,b,request(a,d,b,storey)))


def renumber(raw):
    # Neutral synthetic fixture contains no '#' in string values.
    return re.sub(rb"#(\d+)",lambda m:b"#"+str(int(m[1])+1000).encode(),raw)


def ref(e):return {"step_id":e.id(),"guid":e.GlobalId,"type":e.is_a()}


@pytest.fixture(scope="module")
def pair():
    raw,f,w,g,h,u=fixture()
    a=op.inventory("prior.ifc",raw);d=canonical(choice(json.loads(a),f,[w,g,h]))
    m=ifcopenshell.file.from_string(raw.decode())
    m.remove(m.by_id(h["step_id"]))
    ifcopenshell.api.run("root.reassign_class",m,product=m.by_id(g["step_id"]),ifc_class="IfcFurniture")
    current=renumber(m.to_string().encode());b=op.inventory("current.ifc",current)
    return a,d,b,{"step_id":f["step_id"]+1000,"guid":f["guid"]},w,g,h


def test_real_distinct_source_step_renumber_class_and_missing(pair):
    a,d,b,f,w,g,h=pair
    r=execute(a,d,b,f); rows={x["prior_occurrence"]["guid"]:x for x in r["rows"]}
    assert rows[w["guid"]]["current_candidate"]["step_id"]==w["step_id"]+1000
    assert rows[g["guid"]]["status"]=="class_changed"
    assert rows[h["guid"]]["status"]=="guid_not_observed"
    assert r["counts"]=={"candidate_requires_individual_review":1,"class_changed":1,"guid_not_observed":1}
    assert all(r[k] is False for k in ("original_sources_reread","selection_created","geometry_compared","alignment_verified","professional_approval"))
    assert all(x["individual_confirmation_required"] for x in r["rows"])
    assert not any(x in r for x in ("view","frame_declaration","selected_occurrences"))
    assert r["report_sha256"]==op.proposal_id({k:v for k,v in r.items() if k!="report_sha256"})


def test_real_duplicate_guid_and_changed_membership():
    raw,f,w,g,h,u=fixture()
    m=ifcopenshell.file.from_string(raw.decode())
    s=ifcopenshell.api.run("root.create_entity",m,ifc_class="IfcSpace")
    ifcopenshell.api.run("aggregate.assign_object",m,products=[s],relating_object=m.by_id(f["step_id"]))
    ifcopenshell.api.run("spatial.assign_container",m,products=[m.by_id(g["step_id"])],relating_structure=s)
    a=op.inventory("prior.ifc",m.to_string().encode())
    dec=choice(json.loads(a),f,[w,g]);dec["view"]["selected_occurrences"][1]["membership"]=op.MEMBERSHIP[1]
    d=canonical(dec)
    b=op.inventory("renumbered.ifc",renumber(m.to_string().encode()))
    r=execute(a,d,b,{**f,"step_id":f["step_id"]+1000})
    assert r["counts"]=={"candidate_requires_individual_review":2}
    # Actual changed source: another element shares wall GUID; gear moved direct.
    m.by_id(h["step_id"]).GlobalId=w["guid"]
    ifcopenshell.api.run("spatial.assign_container",m,products=[m.by_id(g["step_id"])],relating_structure=m.by_id(f["step_id"]))
    b=op.inventory("changed.ifc",m.to_string().encode())
    r=execute(a,d,b,f)
    assert r["counts"]=={"ambiguous_guid":1,"authored_membership_scope_changed":1}
    assert all(x["current_candidate"] is None for x in r["rows"])


def test_actual_100_selected_rows_exact_and_bounded():
    raw,f,w,*_=fixture();m=ifcopenshell.file.from_string(raw.decode())
    rows=[]
    for _ in range(100):
        e=ifcopenshell.api.run("root.create_entity",m,ifc_class="IfcFurniture")
        rows.append(ref(e))
    ifcopenshell.api.run("spatial.assign_container",m,products=[m.by_id(r["step_id"]) for r in rows],relating_structure=m.by_id(f["step_id"]))
    raw=m.to_string().encode();a=op.inventory("prior.ifc",raw);d=canonical(choice(json.loads(a),f,rows))
    b=op.inventory("next.ifc",renumber(raw))
    r=execute(a,d,b,{**f,"step_id":f["step_id"]+1000})
    assert r["counts"]=={"candidate_requires_individual_review":100}
    assert {x["current_candidate"]["guid"] for x in r["rows"]}=={e["guid"] for e in rows}
    assert len(canonical(r))<transfer.MAX_REPORT


@pytest.mark.parametrize("change",["stale","permission","extra","bool_size","duplicate","forged_membership","count","bad_storey"])
def test_exact_request_and_structural_inventory_reject(pair,change):
    a,d,b,f,w,g,h=pair
    req=json.loads(request(a,d,b,f))
    if change=="stale":req["prior_declaration"]["sha256"]="0"*64
    if change=="permission":req["confirm_candidate_review_only"]=False
    if change=="extra":req["role"]="copied"
    if change=="bool_size":req["current_inventory"]["bytes"]=True
    if change=="bad_storey":req["current_storey"]["step_id"]=True
    if change in ("duplicate","forged_membership","count"):
        i=json.loads(b);row=i["nonopening_elements"][0]
        if change=="duplicate":i["nonopening_elements"].append(copy.deepcopy(row))
        if change=="forged_membership":row["space"]={"guid":w["guid"],"step_id":w["step_id"],"type":"IfcSpace"}
        if change=="count":i["counts"]["nonopening_elements"]+=1
        i["inventory_sha256"]=op.proposal_id({k:v for k,v in i.items() if k!="inventory_sha256"})
        b=canonical(i);req=json.loads(request(a,d,b,f))
    with pytest.raises(ValueError):transfer.transfer(a,d,b,canonical(req))


def test_other_explicit_storey_never_silently_changes_scope(pair):
    a,d,b,f,*_=pair;other=next(x for x in json.loads(b)["storeys"] if x["guid"]!=f["guid"])
    r=execute(a,d,b,op._storey_ref(other))
    assert r["counts"]=={"chosen_storey_guid_differs":3}


def test_actual_same_class_space_to_different_space():
    raw,f,w,g,*_=fixture();m=ifcopenshell.file.from_string(raw.decode());floor=m.by_id(f["step_id"])
    spaces=[ifcopenshell.api.run("root.create_entity",m,ifc_class="IfcSpace") for _ in range(2)]
    ifcopenshell.api.run("aggregate.assign_object",m,products=spaces,relating_object=floor)
    ifcopenshell.api.run("spatial.assign_container",m,products=[m.by_id(g["step_id"])],relating_structure=spaces[0])
    a=op.inventory("prior.ifc",m.to_string().encode());dec=choice(json.loads(a),f,[g])
    dec["view"]["selected_occurrences"][0]["membership"]=op.MEMBERSHIP[1]
    d=canonical(dec)
    ifcopenshell.api.run("spatial.assign_container",m,products=[m.by_id(g["step_id"])],relating_structure=spaces[1])
    b=op.inventory("current.ifc",m.to_string().encode())
    assert execute(a,d,b,f)["counts"]=={"authored_membership_scope_changed":1}
    # Rehashed row that claims a mismatched ancestry witness does not transfer.
    i=json.loads(b);r=next(r for r in i["nonopening_elements"] if r["guid"]==g["guid"])
    r["space"]["ancestry_sha256"]="0"*64
    i["inventory_sha256"]=op.proposal_id({k:v for k,v in i.items() if k!="inventory_sha256"})
    with pytest.raises(ValueError,match="space witness"):execute(a,d,canonical(i),f)


@pytest.mark.parametrize("tamper",["nonspatial_parent","relation_two_parents","truncated_terminal"])
def test_resealed_unrelated_storey_cannot_contradict_authored_ancestry(pair,tamper):
    a,d,b,f,w,*_=pair;i=json.loads(b)
    selected=next(s for s in i["storeys"] if s["guid"]==f["guid"])
    other=next(s for s in i["storeys"] if s["guid"]!=f["guid"])
    hop=other["terminal_storey_guard"]["aggregation_chain"][0]
    assert hop["aggregation_relationship"]==selected["terminal_storey_guard"]["aggregation_chain"][0]["aggregation_relationship"]
    if tamper=="nonspatial_parent":hop["parent"]=op.ident(next(r for r in i["nonopening_elements"] if r["guid"]==w["guid"]))
    elif tamper=="relation_two_parents":
        hop["parent"]={"step_id":999999,"guid":"0"*22,"type":"IfcBuilding"}
    else:
        # The same project parent is declared terminal by the chosen floor,
        # but another chain says it has an additional parent.
        other["terminal_storey_guard"]["aggregation_chain"].append({"child":copy.deepcopy(hop["parent"]),
            "aggregation_relationship":{"step_id":999998,"guid":"1"*22,"type":"IfcRelAggregates"},
            "parent":{"step_id":999999,"guid":"0"*22,"type":"IfcBuilding"}})
    i["inventory_sha256"]=op.proposal_id({k:v for k,v in i.items() if k!="inventory_sha256"})
    with pytest.raises(ValueError,match="ancestry|aggregation"):execute(a,d,canonical(i),f)
