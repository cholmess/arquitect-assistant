import copy,json,io,zipfile
import ifcopenshell,ifcopenshell.guid
import pytest
from app.core import specialty_candidate_bridge as bridge,ifc_cross_guid as cross,large_specialty as draft,large_specialty_compare as specialty
from app.core.ifc_product_delta import compare_registers
from app.core.cad_revision import proposal_id
from test_large_specialty import fixture,sha

def report(a,b):
    aa,ia=cross._read("A.ifc",a,"authored_elements");bb,ib=cross._read("B.ifc",b,"authored_elements")
    return cross._candidate_report(aa,bb,ia,ib,compare_registers(aa,bb,False,"authored_elements"),"authored_elements")
@pytest.fixture(scope="module")
def pair():
    raw,cfg,g=fixture();m=ifcopenshell.file.from_string(raw.decode());m.by_guid(g).Tag="EXACT-TAG-1"
    old=m.to_string().encode();n=ifcopenshell.file.from_string(old.decode());n.by_guid(g).GlobalId=ifcopenshell.guid.new();new=n.to_string().encode()
    a=draft.run("A.ifc",old,sha(old),cfg);b=draft.run("B.ifc",new,sha(new),cfg)
    r=report(old,new)
    assert len(r["candidates"])==1
    return old,new,a,b,r,cfg

def invoke(pair,declared=None):
    a,b,ap,bp,r,_=pair
    return bridge.bridge("A.ifc",a,"B.ifc",b,ap,bp,specialty.canonical(declared or r),confirm_common_project_coordinates=True)

def test_source_and_package_exact_candidate_only(pair):
    r=invoke(pair)
    assert r["counts"]=={"source_candidates":1,"eligible_emitted_candidates":1,"excluded_candidates":0}
    assert not any(r[k] for k in ("automatic_identity_mapping","cross_guid_geometry_comparison_performed","previous_output_carried_forward","professional_approval","source_geometry_replayed"))
    assert r["worklist_sha256"]==proposal_id({k:v for k,v in r.items() if k!="worklist_sha256"})

def test_resealed_candidate_report_fails_independent_reproduction(pair):
    forged=copy.deepcopy(pair[4]);forged["candidates"][0]["tag"]="FORGED";forged["candidates"][0].pop("candidate_sha256");forged["candidates"][0]["candidate_sha256"]=proposal_id(forged["candidates"][0])
    forged.pop("candidate_report_sha256");forged["candidate_report_sha256"]=proposal_id(forged)
    with pytest.raises(ValueError,match="does not reproduce"):invoke(pair,forged)

def test_wrong_source_package_binding(pair):
    a,b,ap,bp,r,_=pair
    with pytest.raises(ValueError,match="source reference"):bridge.bridge("A.ifc",a,"B.ifc",b,bp,ap,specialty.canonical(r),confirm_common_project_coordinates=True)

def test_scope_mismatch_refused(pair):
    a,b,ap,bp,r,cfg=pair
    different=draft.run("B.ifc",b,sha(b),{**cfg,"scale":75})
    with pytest.raises(ValueError,match="Unequal declared draft scope"):bridge.bridge("A.ifc",a,"B.ifc",b,ap,different,specialty.canonical(r),confirm_common_project_coordinates=True)

def test_source_membership_guard_abstains_wrong_declared_relationship_and_storey(pair):
    a,_,ap,_,r,_=pair
    register,_=cross._read("A.ifc",a,"authored_elements")
    candidate=r["candidates"][0]["before"]
    source=next(p for p in register["products"] if p["guid"]==candidate["guid"])
    m=bridge.manifest(ap);row=next(x for x in m["included"] if x["guid"]==candidate["guid"])
    assert bridge.spatial_matches(source,row,m)
    assert not bridge.spatial_matches(source,{**row,"containment_relation_step_id":row["containment_relation_step_id"]+1},m)
    altered=copy.deepcopy(m);altered["config"]["storey_guid"]="0"*22
    assert not bridge.spatial_matches(source,row,altered)

def test_invalid_shape_and_unconfirmed_frame_fail_closed(pair):
    a,b,ap,bp,r,_=pair
    for raw in (b'{"schema":"ifc-cross-guid-candidates/v1","schema":"ifc-cross-guid-candidates/v1"}',b'x'*(cross.MAX_REPORT+1)):
        with pytest.raises(ValueError):bridge.bridge("A.ifc",a,"B.ifc",b,ap,bp,raw,confirm_common_project_coordinates=True)
    with pytest.raises(ValueError,match="coordinates"):
        bridge.bridge("A.ifc",a,"B.ifc",b,ap,bp,specialty.canonical(r))

@pytest.fixture(scope="module")
def expanded_pair():
    raw,cfg,g=fixture();m=ifcopenshell.file.from_string(raw.decode());beam=m.by_guid(g);beam.Tag="EXACT-TAG-EXP"
    storey=m.by_id(cfg["storey_step_id"])
    space=m.create_entity("IfcSpace",GlobalId=ifcopenshell.guid.new(),Name="Synthetic space",CompositionType="ELEMENT")
    building=m.create_entity("IfcBuilding",GlobalId=ifcopenshell.guid.new(),Name="Synthetic building",CompositionType="ELEMENT")
    m.create_entity("IfcRelAggregates",GlobalId=ifcopenshell.guid.new(),RelatingObject=building,RelatedObjects=[storey])
    m.create_entity("IfcRelAggregates",GlobalId=ifcopenshell.guid.new(),RelatingObject=storey,RelatedObjects=[space])
    rel=next(r for r in m.by_type("IfcRelContainedInSpatialStructure") if beam in r.RelatedElements)
    rel.RelatingStructure=space
    old=m.to_string().encode();n=ifcopenshell.file.from_string(old.decode());n.by_guid(g).GlobalId=ifcopenshell.guid.new();new=n.to_string().encode()
    cfg={**cfg,"schema":draft.SPACE_SCHEMA,"confirm_explicit_space_ancestry":True}
    return old,new,draft.run("A.ifc",old,sha(old),cfg),draft.run("B.ifc",new,sha(new),cfg),report(old,new),cfg


def test_expanded_actual_worker_replays_exact_original_membership(expanded_pair):
    assert invoke(expanded_pair)["counts"]=={"source_candidates":1,"eligible_emitted_candidates":1,"excluded_candidates":0}


@pytest.mark.parametrize("alter",["containment_guid","aggregation_guid","space_guid","terminal_guard","unselected_identity"])
def test_coherently_resealed_package_claims_not_original_source(expanded_pair,alter):
    from test_large_specialty_compare import read,seal
    a,b,ap,bp,r,_=expanded_pair
    def mutate(m):
        row=m["included"][0];g=ifcopenshell.guid.new()
        if alter=="containment_guid":row["containment_relationship"]["guid"]=g
        elif alter=="aggregation_guid":row["aggregation_chain"][0]["aggregation_relationship"]["guid"]=g
        elif alter=="space_guid":
            row["containment_target"]["guid"]=g;row["aggregation_chain"][0]["child"]["guid"]=g
        elif alter=="terminal_guard":m["storey"]["terminal_storey_guard"]["aggregation_chain"]=[]
        else:m["unselected"][0]["guid"]=g
    bad=seal(read(ap),mutate)
    # The offline comparator rightly checks INTERNAL consistency only.
    assert specialty.compare(bad,bp,confirm_common_project_coordinates=True)["original_ifc_bytes_reread"] is False
    # With actual original IFC supplied, the source-bound bridge must abstain.
    with pytest.raises(ValueError,match="exact source"):
        bridge.bridge("A.ifc",a,"B.ifc",b,bad,bp,specialty.canonical(r),confirm_common_project_coordinates=True)


@pytest.mark.parametrize("alter",["units","source_step_count"])
def test_two_resealed_matching_package_scopes_cannot_fake_source_metadata(pair,alter):
    from test_large_specialty_compare import read,seal
    a,b,ap,bp,r,_=pair
    def mutate(m):
        if alter=="units":
            u=m["unit_evidence"];u.update(prefix="MILLI" if u["prefix"] is None else None,
                                         metres_per_unit=.001 if u["prefix"] is None else 1.)
        else:m["source_step_entities"]+=1
    aa=seal(read(ap),mutate);bb=seal(read(bp),mutate)
    assert not specialty.compare(aa,bb,confirm_common_project_coordinates=True)["original_ifc_bytes_reread"]
    with pytest.raises(ValueError,match="exact source"):
        bridge.bridge("A.ifc",a,"B.ifc",b,aa,bb,specialty.canonical(r),confirm_common_project_coordinates=True)


def test_source_worker_refuses_duplicate_lexical_step_even_if_hash_resealed(pair):
    import re
    a,_,ap,_,_,_=pair
    duplicate=re.search(rb"#[0-9]+=.*?;\n",a).group()
    malformed=a.replace(b"ENDSEC;\nEND-ISO-10303-21;",duplicate+b"ENDSEC;\nEND-ISO-10303-21;")
    assert malformed!=a
    manifest=bridge.manifest(ap);manifest["source"]["sha256"]=sha(malformed)
    with pytest.raises(ValueError,match="STEP duplicada"):
        bridge.replay_source_membership(malformed,manifest)


@pytest.mark.parametrize("duplicate_tag",[False,True])
def test_candidate_omitted_on_one_side_or_global_duplicate_abstains(duplicate_tag):
    raw,cfg,g=fixture();m=ifcopenshell.file.from_string(raw.decode());beam=m.by_guid(g);beam.Tag="SYNTH-TAG"
    target=m.by_id(cfg["storey_step_id"]);rel=next(x for x in m.by_type("IfcRelContainedInSpatialStructure") if x.RelatingStructure==target)
    stable=m.create_entity("IfcBeam",GlobalId=ifcopenshell.guid.new(),ObjectPlacement=beam.ObjectPlacement,Representation=beam.Representation)
    rel.RelatedElements=list(rel.RelatedElements)+[stable]
    if duplicate_tag:
        # Duplicate Tag outside the selected storey still disqualifies.
        m.create_entity("IfcBeam",GlobalId=ifcopenshell.guid.new(),Tag="SYNTH-TAG")
    a=m.to_string().encode();n=ifcopenshell.file.from_string(a.decode());changed=n.by_guid(g);changed.GlobalId=ifcopenshell.guid.new();changed.Representation=None
    b=n.to_string().encode();r=report(a,b)
    pair=(a,b,draft.run("A.ifc",a,sha(a),cfg),draft.run("B.ifc",b,sha(b),cfg),r,cfg)
    out=invoke(pair)
    assert out["counts"]=={"source_candidates":0 if duplicate_tag else 1,"eligible_emitted_candidates":0,"excluded_candidates":0 if duplicate_tag else 1}
    if not duplicate_tag:assert out["excluded"][0]["reason"]=="not_emitted_in_both_declared_packages"


def test_actual_cli_exclusive_output_and_fifo_rejected(pair,tmp_path):
    import os,sys,subprocess
    from pathlib import Path
    a,b,ap,bp,r,_=pair
    names=["A.ifc","B.ifc","A.zip","B.zip","candidate.json"]
    paths=[tmp_path/n for n in names]
    for p,blob in zip(paths,(a,b,ap,bp,specialty.canonical(r))):p.write_bytes(blob)
    original=[p.read_bytes() for p in paths]
    cli=Path(__file__).resolve().parents[2]/"scripts/specialty_candidate_bridge.py";output=tmp_path/"worklist.json"
    args=[sys.executable,str(cli),*map(str,paths),"--confirm-common-project-coordinates","--output",str(output)]
    result=subprocess.run(args,capture_output=True,timeout=50);assert result.returncode==0,result.stderr
    assert output.read_bytes()==specialty.canonical(invoke(pair))
    assert [p.read_bytes() for p in paths]==original
    replay=subprocess.run(args,capture_output=True,timeout=10);assert replay.returncode!=0
    fifo=tmp_path/"fifo.ifc";os.mkfifo(fifo);args[2]=str(fifo);args[-1]=str(tmp_path/"blocked.json")
    result=subprocess.run(args,capture_output=True,timeout=5)
    assert result.returncode!=0 and b"Bounded regular file required" in result.stderr and not Path(args[-1]).exists()

def test_source_metadata_replay_isolated_from_coordinator_parser(expanded_pair,monkeypatch):
    monkeypatch.setattr(ifcopenshell.file,"from_string",lambda *_:pytest.fail("Native IFC parsed in bridge coordinator"))
    out=invoke(expanded_pair)
    assert out["counts"]["eligible_emitted_candidates"]==1
    assert out["source_candidate_membership_rechecked"] and out["source_geometry_replayed"] is False
