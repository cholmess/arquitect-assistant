"""Actual fictional IFC authored membership; never geometry or physical location."""
import copy
import hashlib
import json
from pathlib import Path
import sys
import uuid

import ifcopenshell
import ifcopenshell.api
import pytest

from app.core import authored_room_assignment_check as c, space_membership_worklist as w, drawing_production_work_order as work
from app.core.cad_revision import proposal_id

sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"scripts"))
from generate_ordinary_native_training import make_ifc


def identity(e):
    return {"step_id":e.id(),"guid":e.GlobalId,"type":e.is_a()}


def synthetic_guid(label):
    return ifcopenshell.guid.compress(uuid.uuid5(uuid.NAMESPACE_URL,"authored-room-fictional/v1:"+label).hex)


def make_model(name,cls):
    m=ifcopenshell.file.from_string(make_ifc(name,cls,(0.,0.,0.),1.,.2,2.).decode())
    storey=m.by_type("IfcBuildingStorey")[0]
    rooms=[]
    for i in range(2):
        room=ifcopenshell.api.run("root.create_entity",m,ifc_class="IfcSpace",name="Fictional room")
        ifcopenshell.api.run("aggregate.assign_object",m,products=[room],relating_object=storey)
        rooms.append(room)
    return m,storey,rooms


def stable_guids(model,label):
    for e in model.by_type("IfcRoot"):
        e.GlobalId=synthetic_guid(f"{label}:{e.is_a()}:{e.id()}")


def pin(name,blob):
    sha=hashlib.sha256(blob).hexdigest()
    report=w.read(name,blob,sha)
    return {"name":name,"bytes":len(blob),"sha256":sha,"worklist_sha256":report["worklist_sha256"]},report


@pytest.fixture(scope="module")
def specimen():
    ar,_,ar_rooms=make_model("arch.ifc","IfcWall")
    el,el_storey,el_rooms=make_model("elec.ifc","IfcLightFixture")
    fixtures=[el.by_type("IfcLightFixture")[0]]
    fixtures += [ifcopenshell.api.run("root.create_entity",el,ifc_class="IfcLightFixture",name="Fictional fixture") for _ in range(5)]
    for i,e in enumerate(fixtures,1):e.Tag=f"SYN-FX-{i}"
    for i,target in enumerate((el_rooms[0],el_rooms[1],el_storey,el_rooms[1])):
        ifcopenshell.api.run("spatial.assign_container",el,products=[fixtures[i]],relating_structure=target)
    # FX5 has no relationship. FX6 has conflicting direct authored statements.
    ifcopenshell.api.run("spatial.assign_container",el,products=[fixtures[5]],relating_structure=el_rooms[0])
    el.create_entity("IfcRelContainedInSpatialStructure",GlobalId=synthetic_guid("competing"),RelatedElements=[fixtures[5]],RelatingStructure=el_rooms[1])
    duplicate=ifcopenshell.api.run("root.create_entity",el,ifc_class="IfcLightFixture",name="Fictional duplicate")
    ifcopenshell.api.run("spatial.assign_container",el,products=[duplicate],relating_structure=el_rooms[0])
    stable_guids(ar,"ar");stable_guids(el,"el")
    duplicate.GlobalId=fixtures[3].GlobalId
    files={"arch.ifc":ar.to_string().encode(),"elec.ifc":el.to_string().encode()}
    ar_pin,ar_work=pin("arch.ifc",files["arch.ifc"]);el_pin,el_work=pin("elec.ifc",files["elec.ifc"])
    p=[{"pair_id":f"ROOM-{i+1}","architecture_room":identity(ar_rooms[i]),"specialty_room":identity(el_rooms[i])} for i in range(2)]
    requirements=[{"requirement_id":f"REQ-{i+1}","specialty_occurrence":identity(e),"expected_pair_id":"ROOM-1"} for i,e in enumerate(fixtures)]
    declaration={"schema":c.DECLARATION,"sources":{"architecture":ar_pin,"specialty":el_pin},"room_pairs":p,"requirements":requirements[:4]}
    return declaration,files,requirements,ar_work,el_work


def check(d,files):
    return c.check(work.canonical(d),files)


def statuses(r):
    return [x["status"] for x in r["results"]]


def test_actual_exact_four_fictional_authored_outcomes_and_deterministic_replay(specimen,monkeypatch):
    d,files,_,ar_work,el_work=specimen
    assert len({r["name"] for r in ar_work["spaces"]})==1
    assert len({r["name"] for r in el_work["spaces"]})==1
    copied=files.copy();calls=[];original=w.read
    def spy(name,blob,claimed):
        calls.append((name,hashlib.sha256(blob).hexdigest(),claimed))
        return original(name,blob,claimed)
    monkeypatch.setattr(w,"read",spy)
    raw=work.canonical(d);r=c.check(raw,files)
    assert calls==[(d["sources"][role]["name"],d["sources"][role]["sha256"],d["sources"][role]["sha256"]) for role in c.ROLES]
    assert statuses(r)==["authored_room_matches_declared_pair","authored_room_differs_from_declared_pair",
                         "no_direct_room_observed","occurrence_identity_unverified"]
    assert r["results"][0]["observed_mapped_pair_id"]=="ROOM-1"
    assert r["results"][1]["observed_mapped_pair_id"]=="ROOM-2"
    assert r["results"][1]["observed_specialty_room"]["identity"]==d["room_pairs"][1]["specialty_room"]
    assert r["results"][1]["authored_containment_relationship"]["type"]=="IfcRelContainedInSpatialStructure"
    actual_room=next(x for x in el_work["spaces"] if x["step_id"]==d["room_pairs"][1]["specialty_room"]["step_id"])
    actual_member=next(x for x in actual_room["source_direct_members"] if x["step_id"]==d["requirements"][1]["specialty_occurrence"]["step_id"])
    assert r["results"][1]["authored_containment_relationship"]==actual_member["containment_relationship"]
    assert r["results"][2]["observed_direct_storey"]["type"]=="IfcBuildingStorey"
    assert r["results"][2]["observed_specialty_room"] is None
    assert r["results"][3]["observed_specialty_room"] is None and r["results"][3]["reason"]=="selected_occurrence_guid_not_unique"
    assert r["status"]=="human_documentary_review_required" and r["source_worklists_exactly_reproduced"] is True
    assert r["declaration_sha256"]==hashlib.sha256(raw).hexdigest()
    assert r["declared_room_pairs_sha256"]==proposal_id(d["room_pairs"])
    assert r["report_sha256"]==proposal_id({k:v for k,v in r.items() if k!="report_sha256"})
    assert all(r[k] is False for k in ("geometry_evaluated","room_assignment_inferred","physical_location_verified",
          "engineering_verified","whole_model_coverage_verified","source_modified","automatic_change_proposals_created","professional_approval"))
    assert files==copied and c.check(raw,files)==r


def test_different_observed_unmapped_room_does_not_infer_architecture_counterpart(specimen):
    d,files,*_=specimen;d=copy.deepcopy(d);d["room_pairs"]=d["room_pairs"][:1]
    r=check(d,files);x=r["results"][1]
    assert x["status"]=="authored_room_differs_from_declared_pair"
    assert x["observed_specialty_room"] is not None and x["observed_mapped_pair_id"] is None


def test_operator_pair_declaration_not_same_room_name_or_alignment(specimen):
    d,files,*_=specimen;d=copy.deepcopy(d)
    d["room_pairs"][0]["specialty_room"],d["room_pairs"][1]["specialty_room"]=d["room_pairs"][1]["specialty_room"],d["room_pairs"][0]["specialty_room"]
    assert statuses(check(d,files))[:2]==["authored_room_differs_from_declared_pair","authored_room_matches_declared_pair"]


def test_missing_and_ambiguous_containment_abstain_not_no_room(specimen):
    d,files,requirements,*_=specimen;d=copy.deepcopy(d);d["requirements"]=requirements[4:]
    r=check(d,files)
    assert statuses(r)==["authored_membership_unverified","authored_membership_unverified"]
    assert r["results"][0]["reason"]=="missing_direct_containment"
    assert r["results"][0]["unresolved_containment_declarations"]==[]
    assert r["results"][1]["reason"]=="ambiguous_direct_containment"
    assert len(r["results"][1]["unresolved_containment_declarations"])==2
    assert all(x["observed_specialty_room"] is None and x["observed_direct_storey"] is None for x in r["results"])


def test_selected_step_guid_class_must_be_literal_no_name_guess(specimen):
    d,files,*_=specimen;d=copy.deepcopy(d)
    d["requirements"][0]["specialty_occurrence"]["type"]="IfcFlowTerminal"
    r=check(d,files);x=r["results"][0]
    assert x["status"]=="occurrence_identity_unverified" and x["reason"]=="selected_exact_occurrence_not_found"
    assert x["observed_specialty_room"] is None and x["authored_containment_relationship"] is None


@pytest.mark.parametrize("mutate",[
    lambda d:d["room_pairs"].append(copy.deepcopy(d["room_pairs"][0])),
    lambda d:d["room_pairs"][1].update(specialty_room=d["room_pairs"][0]["specialty_room"]),
    lambda d:d["requirements"].append(copy.deepcopy(d["requirements"][0])),
    lambda d:d["requirements"][1].update(specialty_occurrence=d["requirements"][0]["specialty_occurrence"]),
    lambda d:d["requirements"][0].update(expected_pair_id="room-1"),
    lambda d:d["requirements"][0]["specialty_occurrence"].update(name="Fictional fixture"),
    lambda d:d["sources"]["specialty"].update(sha256=d["sources"]["architecture"]["sha256"]),
    lambda d:d["sources"]["specialty"].update(name="ARCH.IFC"),
    lambda d:d["requirements"].extend(copy.deepcopy(d["requirements"])*25),
    lambda d:d.update(professional_approval=True),
])
def test_structurally_invalid_declarations_rejected_before_worker(specimen,mutate,monkeypatch):
    d,files,*_=specimen;d=copy.deepcopy(d);mutate(d)
    def forbidden(*args,**kwargs):pytest.fail("bad declaration allocated native worker")
    monkeypatch.setattr(w,"read",forbidden)
    with pytest.raises(ValueError):check(d,files)


def test_source_bytes_and_worklist_digest_pinned(specimen,monkeypatch):
    d,files,*_=specimen;changed=files.copy();changed["arch.ifc"]+=b"\n"
    with monkeypatch.context() as m:
        m.setattr(w,"read",lambda *args:pytest.fail("bad source allocated worker"))
        with pytest.raises(ValueError,match="bytes and SHA"):check(d,changed)
        with pytest.raises(ValueError,match="only the two"):check(d,{**files,"extra.ifc":files["arch.ifc"]})
    d=copy.deepcopy(d);d["sources"]["specialty"]["worklist_sha256"]="0"*64
    with pytest.raises(ValueError,match="worklist was not reproduced"):check(d,files)


@pytest.mark.parametrize("mutation",["stale_identity","multi_parent","cycle","duplicate_guid"])
def test_declared_pairs_with_unverified_ancestry_or_identity_refused(specimen,mutation):
    d,files,*_=specimen;d=copy.deepcopy(d);files=files.copy()
    expected=d["room_pairs"][0]["architecture_room"]
    if mutation=="stale_identity":
        expected["guid"]=synthetic_guid("stale")
    else:
        model=ifcopenshell.file.from_string(files["arch.ifc"].decode());room=model.by_id(expected["step_id"]);other=model.by_type("IfcSpace")[1]
        if mutation=="duplicate_guid":other.GlobalId=room.GlobalId
        elif mutation=="multi_parent":
            model.create_entity("IfcRelAggregates",GlobalId=synthetic_guid("multi"),RelatingObject=other,RelatedObjects=[room])
        else:
            # Remove existing storey parents and create two-way space cycle,
            # rather than leaving a competing multi-parent path.
            for rel in list(model.by_type("IfcRelAggregates")):
                children=[x for x in rel.RelatedObjects if x not in (room,other)]
                if not children:model.remove(rel)
                else:rel.RelatedObjects=children
            model.create_entity("IfcRelAggregates",GlobalId=synthetic_guid("cycle-a"),RelatingObject=room,RelatedObjects=[other])
            model.create_entity("IfcRelAggregates",GlobalId=synthetic_guid("cycle-b"),RelatingObject=other,RelatedObjects=[room])
        files["arch.ifc"]=model.to_string().encode();d["sources"]["architecture"],_=pin("arch.ifc",files["arch.ifc"])
    with pytest.raises(ValueError,match="stale, ambiguous or unresolved"):check(d,files)


def test_partial_rehashed_worklist_never_claims_no_room(specimen,monkeypatch):
    d,files,_,ar_work,el_work=specimen;d=copy.deepcopy(d);partial=copy.deepcopy(el_work)
    # Remove the direct-storey member while preserving full claimed counts.
    for s in partial["storeys"]:
        s["direct_storey_members_unassigned_to_space"]=[]
    partial.pop("worklist_sha256");partial["worklist_sha256"]=proposal_id(partial)
    d["sources"]["specialty"]["worklist_sha256"]=partial["worklist_sha256"]
    monkeypatch.setattr(w,"read",lambda name,*_:ar_work if name=="arch.ifc" else partial)
    with pytest.raises(ValueError,match="complete reported membership partition"):check(d,files)


def test_raw_declaration_bytes_are_hashed_without_rewriting(specimen):
    d,files,*_=specimen
    raw1=work.canonical(d);raw2=json.dumps(d,indent=2).encode()
    r1=c.check(raw1,files);r2=c.check(raw2,files)
    assert r1["results"]==r2["results"] and r1["declared_room_pairs_sha256"]==r2["declared_room_pairs_sha256"]
    assert r1["report_sha256"]!=r2["report_sha256"] and r1["declaration_sha256"]!=r2["declaration_sha256"]


def test_local_cli_exact_report_and_refusal_no_original_write(specimen,tmp_path):
    import subprocess
    d,files,*_=specimen
    declaration=tmp_path/"check.json";raw=work.canonical(d);declaration.write_bytes(raw)
    for name,blob in files.items():(tmp_path/name).write_bytes(blob)
    command=[sys.executable,str(Path(__file__).resolve().parents[2]/"scripts/authored_room_assignment_check.py"),
             "--declaration",str(declaration),"--architecture",str(tmp_path/"arch.ifc"),"--specialty",str(tmp_path/"elec.ifc")]
    result=subprocess.run(command,capture_output=True,timeout=120)
    assert result.returncode==0,result.stderr
    assert json.loads(result.stdout)==c.check(raw,files)
    assert declaration.read_bytes()==raw and all((tmp_path/name).read_bytes()==blob for name,blob in files.items())
    bad=tmp_path/"other.ifc";bad.write_bytes(files["elec.ifc"])
    refused=subprocess.run([*command[:-1],str(bad)],capture_output=True,timeout=10)
    assert refused.returncode==1 and refused.stdout==b"" and b"basename" in refused.stderr


def test_actual_author_corrected_direct_containment_reread_requires_fresh_declaration(specimen):
    """Simulation of author-issued revision, not an edit proposed or performed by checker."""
    before_decl,original_files,*_=specimen
    original_snapshot=original_files.copy()
    before_raw=work.canonical(before_decl)
    before=c.check(before_raw,original_files)
    assert before==c.check(before_raw,original_files)
    assert statuses(before)==["authored_room_matches_declared_pair","authored_room_differs_from_declared_pair",
                              "no_direct_room_observed","occurrence_identity_unverified"]
    selected=before_decl["requirements"][1]["specialty_occurrence"]
    expected_room=before_decl["room_pairs"][0]["specialty_room"]
    # This fixture author explicitly corrects one authored containment. Use
    # exact relation identity from the original independently reread witness,
    # not room names or any coordinate/geometry/proximity assertion.
    wrong_relation=before["results"][1]["authored_containment_relationship"]
    intended_relation=before["results"][0]["authored_containment_relationship"]
    model=ifcopenshell.file.from_string(original_files["elec.ifc"].decode())
    occurrence=model.by_id(selected["step_id"])
    old_rel=model.by_id(wrong_relation["step_id"])
    new_rel=model.by_id(intended_relation["step_id"])
    assert identity(occurrence)==selected
    assert identity(old_rel)==wrong_relation and identity(new_rel)==intended_relation
    assert identity(old_rel.RelatingStructure)==before_decl["room_pairs"][1]["specialty_room"]
    assert identity(new_rel.RelatingStructure)==expected_room
    assert occurrence in old_rel.RelatedElements and occurrence not in new_rel.RelatedElements
    before_entities={entity.id():str(entity) for entity in model}
    before_old=[e.id() for e in old_rel.RelatedElements]
    before_new=[e.id() for e in new_rel.RelatedElements]
    old_rel.RelatedElements=tuple(e for e in old_rel.RelatedElements if e.id()!=occurrence.id())
    new_rel.RelatedElements=(*new_rel.RelatedElements,occurrence)
    # Cardinality is preserved; the author neither creates/deletes an IFC
    # entity nor invokes any geometry/placement API. Both relation identities
    # remain intact. Only these two authored membership lists change.
    assert old_rel.RelatedElements and new_rel.RelatedElements
    assert [e.id() for e in old_rel.RelatedElements]==[i for i in before_old if i!=occurrence.id()]
    assert [e.id() for e in new_rel.RelatedElements]==[*before_new,occurrence.id()]
    revised_bytes=model.to_string().encode()
    revised_model=ifcopenshell.file.from_string(revised_bytes.decode())
    after_entities={entity.id():str(entity) for entity in revised_model}
    assert set(before_entities)==set(after_entities)
    assert {i for i in after_entities if after_entities[i]!=before_entities[i]}=={old_rel.id(),new_rel.id()}
    assert identity(revised_model.by_id(occurrence.id()))==selected
    assert identity(revised_model.by_id(old_rel.id()))==wrong_relation
    assert identity(revised_model.by_id(new_rel.id()))==intended_relation
    revised_files={**original_files,"elec.ifc":revised_bytes}
    assert original_files==original_snapshot and revised_bytes!=original_files["elec.ifc"]
    with pytest.raises(ValueError,match="bytes and SHA"):
        c.check(before_raw,revised_files)
    # Fresh declaration explicitly reconfirms the same exact pair/occurrence
    # identities against the new actual source worklist and pins. No pairing
    # created by the checker, no old receipt updated, no geometry involved.
    revised_decl=copy.deepcopy(before_decl)
    revised_decl["sources"]["specialty"],revised_worklist=pin("elec.ifc",revised_bytes)
    assert revised_decl["sources"]["specialty"]["sha256"]!=before_decl["sources"]["specialty"]["sha256"]
    assert revised_decl["sources"]["specialty"]["worklist_sha256"]!=before_decl["sources"]["specialty"]["worklist_sha256"]
    exact_room=next(x for x in revised_worklist["spaces"] if x["step_id"]==expected_room["step_id"])
    fresh_member=next(x for x in exact_room["source_direct_members"] if x["step_id"]==selected["step_id"])
    assert {k:exact_room[k] for k in ("step_id","guid","type")}==expected_room and exact_room["identity_unique"] is True
    assert {k:fresh_member[k] for k in ("step_id","guid","type")}==selected and fresh_member["identity_unique"] is True
    assert fresh_member["containment_relationship"]==intended_relation
    revised_raw=work.canonical(revised_decl)
    after=c.check(revised_raw,revised_files)
    assert after==c.check(revised_raw,revised_files)
    assert statuses(after)==["authored_room_matches_declared_pair","authored_room_matches_declared_pair",
                             "no_direct_room_observed","occurrence_identity_unverified"]
    assert after["results"][1]["observed_specialty_room"]["identity"]==expected_room
    assert after["results"][1]["observed_mapped_pair_id"]=="ROOM-1"
    assert after["results"][1]["authored_containment_relationship"]==intended_relation
    # No unrelated selected result changes. The duplicate GUID abstention
    # remains exactly unresolved; neither direct-storey nor ambiguity is a room.
    for i in (0,2,3):
        assert after["results"][i]==before["results"][i]
    assert before["declared_room_pairs_sha256"]==after["declared_room_pairs_sha256"]
    assert before["declared_requirements_sha256"]==after["declared_requirements_sha256"]
    assert before["declaration_sha256"]!=after["declaration_sha256"]
    assert before["report_sha256"]!=after["report_sha256"]
    assert before["sources"]["architecture"]==after["sources"]["architecture"]
    assert original_files==original_snapshot and before==c.check(before_raw,original_files)
    assert before["status"]==after["status"]=="human_documentary_review_required"
    assert all(before[k] is after[k] is False for k in ("source_modified","geometry_evaluated","room_assignment_inferred",
          "physical_location_verified","automatic_change_proposals_created","professional_approval"))
