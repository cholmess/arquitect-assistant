"""True selected native source replays; no native artifacts or reissue."""
import copy
import json

import ifcopenshell
import ifcopenshell.api
import numpy as np
import pytest

from app.core import large_selected_ifc_native_revision as op, large_selected_ifc_native as native
from app.core.cad_revision import proposal_id
from test_large_selected_ifc_native import inputs

work=op.work


def bundle(args):
    name,source,inv,decl,template,recipe=args
    return {"source_name":name,"source":source,"inventory":inv,"declaration":decl,
            "template":template,"template_name":json.loads(recipe)["native_template"]["name"],
            "recipe":recipe,"plan":native.plan(*args)}


def pair(a,b,**changes):
    da,db=(json.loads(x["declaration"]) for x in (a,b))
    return work.canonical({"schema":op.PAIRING,"prior_plan":work.ident(a["plan"]),
        "current_plan":work.ident(b["plan"]),"prior_view_id":da["view"]["view_id"],"current_view_id":db["view"]["view_id"],
        "common_frame_reference":da["frame_declaration"]["reference"],"confirm_same_project_frame_no_transform":True,**changes})


def rebuild(a,raw,*,view_update=None,selection=None,frame=None,revision=None):
    name=a["source_name"]
    inv=native.views.inventory(name,raw);i=json.loads(inv);d=json.loads(a["declaration"]);r=json.loads(a["recipe"])
    d.update(source=i["source"],inventory_sha256=i["inventory_sha256"])
    if view_update:d["view"].update(view_update)
    if selection is not None:d["view"]["selected_occurrences"]=selection
    if frame is not None:d["frame_declaration"]["reference"]=frame
    decl=work.canonical(d);r.update(source=i["source"],inventory_raw=work.ident(inv),declaration_raw=work.ident(decl))
    r["view_id"]=d["view"]["view_id"];r["sheet_profile"]["sheets"][0]["discipline"]=d["view"]["palette_role"]
    if revision:r["sheet_profile"]["sheets"][0]["revision"]=revision
    return bundle((name,raw,inv,decl,a["template"],work.canonical(r)))


def get_rows(r):return {x["guid"]:x for x in r["selected_rows"]}


def move(m,e,xyz):
    mat=np.eye(4);mat[:3,3]=xyz
    ifcopenshell.api.run("geometry.edit_object_placement",m,product=e,matrix=mat,is_si=True)


@pytest.fixture(scope="module")
def base():
    args,*_=inputs()
    name,raw,inv,d,template,recipe=args
    i=json.loads(inv);c=json.loads(d)
    wall=next(x for x in i["nonopening_elements"] if x["type"]=="IfcWall")
    gear=next(x for x in i["nonopening_elements"] if x["type"]=="IfcSanitaryTerminal")
    high=next(x for x in i["nonopening_elements"] if x["type"]=="IfcFurniture" and x["storey"]==c["view"]["storey"])
    upstairs=next(x for x in i["nonopening_elements"] if x["type"]=="IfcFurniture" and x["storey"]!=c["view"]["storey"])
    a=bundle(args)
    return a,wall,gear,high,upstairs


def selection(*refs):
    return [{k:r[k] for k in ("step_id","guid","type","membership")} for r in refs]


def test_actual_two_oversized_original_revisions_selected_change_omission_and_nonselected(base,monkeypatch):
    a,wall,gear,high,upstairs=base
    m=ifcopenshell.file.from_string(a["source"].decode())
    s=m.by_id(json.loads(a["declaration"])["view"]["storey"]["step_id"])
    no_rep=ifcopenshell.api.run("root.create_entity",m,ifc_class="IfcFurniture",name="No representation")
    ifcopenshell.api.run("spatial.assign_container",m,products=[no_rep],relating_structure=s)
    ref={"step_id":no_rep.id(),"guid":no_rep.GlobalId,"type":no_rep.is_a(),"membership":"unique_direct_storey"}
    chosen=selection(wall,gear,high,ref)
    pad=b" "*(17*1024**2)
    prior=rebuild(a,m.to_string().encode()+pad,view_update={"mode":"projection","plane_z":1.2,"band_top":1.2},selection=chosen)
    move(m,m.by_id(wall["step_id"]),(.6,0,0))
    move(m,m.by_id(high["step_id"]),(2,1,.2))
    move(m,m.by_id(upstairs["step_id"]),(3.4,1,3.1))
    current=rebuild(prior,m.to_string().encode()+pad,revision="R2")
    assert len(prior["source"])>native.compiler.MAX_FILE and len(current["source"])>native.compiler.MAX_FILE
    def forbidden(*_a,**_k):pytest.fail("Read-only revision invoked native drawing operation")
    for attr in ("execute","execute_with_receipt","_render","verify_isolated","verify"):
        monkeypatch.setattr(native,attr,forbidden)
    r=json.loads(op.compare(prior,current,pair(prior,current)));rows=get_rows(r)
    assert r["scope_status"]=="explicit_scope_comparable_for_selected_endpoints"
    assert rows[wall["guid"]]["status"]=="changed_observed_selected_endpoints"
    assert rows[gear["guid"]]["status"]=="same_observed_selected_endpoints"
    assert rows[high["guid"]]["status"]=="omission_to_emitted" and not rows[high["guid"]]["endpoint_comparison_performed"]
    assert rows[ref["guid"]]["status"]=="both_omitted_same_reason" and not rows[ref["guid"]]["endpoint_comparison_performed"]
    assert r["selected_endpoint_comparison_count"]==2
    assert upstairs["guid"] not in rows and r["prior_nonselected"]["count"]==r["current_nonselected"]["count"]==1
    assert not r["prior_nonselected"]["geometry_compared"] and not r["geometry_outside_selection_compared"]
    assert r["prior"]["exact_plan_reproduced"] and r["current"]["exact_plan_reproduced"]
    assert r["prior"]["placement_witness_sha256"] and r["current"]["placement_witness_sha256"]
    assert r["presentation"]["prior"]["sheet_metadata"]["revision"]=="R1"
    assert r["presentation"]["current"]["sheet_metadata"]["revision"]=="R2"
    assert r["report_sha256"]==proposal_id({k:v for k,v in r.items() if k!="report_sha256"})
    assert all(r[k] is False for k in ("drawing_written","archive_reissue_supported","alignment_verified",
               "model_unchanged_verified","sheet_bytes_unchanged_verified","professional_approval","submission_performed"))


@pytest.mark.parametrize("tilt",[False,True])
def test_actual_storey_placement_rotation_or_tilt_abstains_even_if_world_endpoints_same(base,tilt):
    a,wall,*_=base
    m=ifcopenshell.file.from_string(a["source"].decode());st=json.loads(a["declaration"])["view"]["storey"]
    mat=np.eye(4)
    if tilt:mat[1:3,1:3]=[[0,-1],[1,0]]
    else:mat[:2,:2]=[[0,-1],[1,0]]
    ifcopenshell.api.run("geometry.edit_object_placement",m,product=m.by_id(st["step_id"]),matrix=mat,is_si=True,
                        should_transform_children=False)
    b=rebuild(a,m.to_string().encode())
    pa,pb=[json.loads(x["plan"])["geometry_proof"] for x in (a,b)]
    wa,wb=[next(x for x in p["selected"] if x["guid"]==wall["guid"]) for p in (pa,pb)]
    assert wa["endpoint_multiset_sha256"]==wb["endpoint_multiset_sha256"]
    r=json.loads(op.compare(a,b,pair(a,b)))
    assert r["scope_status"]=="comparison_abstained_scope" and r["selected_rows"]==[]
    assert ("storey_orientation_unverified" if tilt else "different_observed_storey_orientation") in r["scope_abstention_reasons"]
    assert not r["selected_comparison_performed"]


def test_actual_frame_and_typed_role_differences_abstain(base):
    a,*_=base
    b=rebuild(a,a["source"],frame="Different declared frame",view_update={"palette_role":"otra","declared_role":"other"})
    r=json.loads(op.compare(a,b,pair(a,b)))
    assert r["scope_status"]=="comparison_abstained_scope" and r["selected_rows"]==[]
    assert {"different_explicit_frame_declaration","different_palette_role","different_declared_role",
            "declared_pair_frame_reference_mismatch"}<=set(r["scope_abstention_reasons"])


def test_exact_blocked_source_plan_reproduced_but_no_endpoints_compared(base):
    a,wall,gear,high,upstairs=base
    b=rebuild(a,a["source"],selection=selection(high))
    assert json.loads(b["plan"])["status"]=="blocked"
    r=json.loads(op.compare(a,b,pair(a,b)))
    assert "current_native_plan_blocked" in r["scope_abstention_reasons"]
    assert r["current"]["exact_plan_reproduced"] and r["selected_rows"]==[]


def test_same_guid_class_changed_and_one_sided_scope_never_endpoint_match(base):
    a,wall,gear,high,upstairs=base
    prior=rebuild(a,a["source"],selection=selection(wall,gear),view_update={"mode":"projection","plane_z":1.2,"band_top":1.2})
    m=ifcopenshell.file.from_string(a["source"].decode())
    changed=ifcopenshell.api.run("root.reassign_class",m,product=m.by_id(gear["step_id"]),ifc_class="IfcFurniture")
    assert changed.GlobalId==gear["guid"]
    ref={**gear,"step_id":changed.id(),"type":changed.is_a()}
    b=rebuild(prior,m.to_string().encode(),selection=selection(ref,high))
    r=json.loads(op.compare(prior,b,pair(prior,b)));rows=get_rows(r)
    assert rows[gear["guid"]]["status"]=="guid_class_changed_no_endpoint_comparison"
    assert rows[wall["guid"]]["status"]=="prior_selection_only"
    assert rows[wall["guid"]]["other_inventory"]["status"]=="unique_same_class_not_selected"
    assert rows[high["guid"]]["status"]=="current_selection_only"
    assert not any(x["endpoint_comparison_performed"] for x in rows.values())


def test_authored_membership_change_abstains_without_guessing_room_equivalence(base):
    a,wall,gear,*_=base
    prior=rebuild(a,a["source"],selection=selection(wall,gear),view_update={"mode":"projection","plane_z":1.2,"band_top":1.2})
    m=ifcopenshell.file.from_string(a["source"].decode());st=json.loads(a["declaration"])["view"]["storey"]
    room=ifcopenshell.api.run("root.create_entity",m,ifc_class="IfcSpace",name="Declared room")
    ifcopenshell.api.run("aggregate.assign_object",m,products=[room],relating_object=m.by_id(st["step_id"]))
    ifcopenshell.api.run("spatial.assign_container",m,products=[m.by_id(gear["step_id"])],relating_structure=room)
    ref={**gear,"membership":"unique_explicit_space_descendant"}
    b=rebuild(prior,m.to_string().encode(),selection=selection(wall,ref))
    rows=get_rows(json.loads(op.compare(prior,b,pair(prior,b))))
    assert rows[gear["guid"]]["status"]=="authored_membership_scope_changed_no_endpoint_comparison"
    assert rows[gear["guid"]]["prior"]["endpoint_multiset_sha256"]==rows[gear["guid"]]["current"]["endpoint_multiset_sha256"]
    assert not rows[gear["guid"]]["endpoint_comparison_performed"]


@pytest.mark.parametrize("change",["wrong_plan","wrong_view","unconfirmed","stale_source"])
def test_stale_pair_or_source_refused_before_replay(base,monkeypatch,change):
    a,*_=base;b=copy.copy(a);raw=pair(a,b)
    if change=="wrong_plan":raw=pair(a,b,current_plan={"sha256":"a"*64,"bytes":1})
    if change=="wrong_view":raw=pair(a,b,current_view_id="OTHER")
    if change=="unconfirmed":raw=pair(a,b,confirm_same_project_frame_no_transform=False)
    if change=="stale_source":b["source"]+=b" "
    monkeypatch.setattr(op,"_replay",lambda *_:pytest.fail("stale explicit pair reached original replay"))
    with pytest.raises(ValueError):op.compare(a,b,raw)


def test_coherently_resealed_wrong_placement_origin_abstains(base,monkeypatch):
    a,*_=base
    real=op._capture_worker
    def altered(*args,**kwargs):
        raw=real(*args,**kwargs);assert raw[:1]==b"J"
        r=json.loads(raw[1:]);r["placement"]["origin_m"][0]+=1
        r["witness_sha256"]=proposal_id({k:v for k,v in r.items() if k!="witness_sha256"})
        return b"J"+work.canonical(r)
    monkeypatch.setattr(op,"_capture_worker",altered)
    r=json.loads(op.compare(a,a,pair(a,a)))
    assert r["scope_status"]=="comparison_abstained_scope" and "storey_orientation_unverified" in r["scope_abstention_reasons"]
    assert r["selected_rows"]==[] and r["prior"]["placement_witness_sha256"] is None


def test_actual_unit_semantics_and_cut_band_changes_abstain(base):
    from ifcopenshell.util.unit import convert_file_length_units
    a,*_=base
    model=ifcopenshell.file.from_string(a["source"].decode())
    converted=convert_file_length_units(model,"METER")
    b=rebuild(a,converted.to_string().encode())
    r=json.loads(op.compare(a,b,pair(a,b)))
    assert "different_unit_semantics_sha256" in r["scope_abstention_reasons"] and r["selected_rows"]==[]
    b=rebuild(a,a["source"],view_update={"plane_z":1.3,"band_top":3.1})
    r=json.loads(op.compare(a,b,pair(a,b)))
    assert {"different_plane_z","different_band_top"}<=set(r["scope_abstention_reasons"])
    assert r["selected_rows"]==[]


def test_actual_step_renumber_is_not_cross_source_identity_or_geometry_change(base):
    import re
    a,wall,gear,high,upstairs=base
    raw=re.sub(rb"#([0-9]+)",lambda m:b"#"+str(int(m[1])+1000).encode(),a["source"])
    v=json.loads(a["declaration"])["view"];st={**v["storey"],"step_id":v["storey"]["step_id"]+1000}
    rows=[{**r,"step_id":r["step_id"]+1000} for r in v["selected_occurrences"]]
    b=rebuild(a,raw,view_update={"storey":st},selection=rows)
    r=json.loads(op.compare(a,b,pair(a,b)))
    assert r["scope_status"]=="explicit_scope_comparable_for_selected_endpoints"
    row=get_rows(r)[wall["guid"]]
    assert row["status"]=="same_observed_selected_endpoints"
    assert row["current"]["step_id"]==row["prior"]["step_id"]+1000
    assert r["prior_scope"]["unit_evidence_sha256"]!=r["current_scope"]["unit_evidence_sha256"]
    assert r["prior_scope"]["unit_semantics_sha256"]==r["current_scope"]["unit_semantics_sha256"]


def test_nonselected_only_source_change_does_not_become_model_equality(base):
    a,wall,gear,high,upstairs=base
    m=ifcopenshell.file.from_string(a["source"].decode())
    move(m,m.by_id(upstairs["step_id"]),(3.5,1,3.1))
    b=rebuild(a,m.to_string().encode())
    r=json.loads(op.compare(a,b,pair(a,b)));rows=get_rows(r)
    assert r["prior"]["source"]["sha256"]!=r["current"]["source"]["sha256"]
    assert rows[wall["guid"]]["status"]=="same_observed_selected_endpoints"
    assert upstairs["guid"] not in rows and not r["geometry_outside_selection_compared"]
    assert not r["model_unchanged_verified"] and not r["sheet_bytes_unchanged_verified"]
