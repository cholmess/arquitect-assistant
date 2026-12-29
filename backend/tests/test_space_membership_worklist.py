import hashlib
from collections import Counter

import ifcopenshell
import pytest

from app.core.space_membership_worklist import read
from app.core.cad_revision import proposal_id
from test_large_specialty_spaces import specimens


def test_named_space_inventory_and_exact_unresolved_partition():
    raw, cfg, _, beam, children = specimens()
    sha = hashlib.sha256(raw).hexdigest()
    result = read("spaces.ifc", raw, sha)
    assert result == read("spaces.ifc", raw, sha)
    assert result["worklist_sha256"] == proposal_id({k:v for k,v in result.items() if k != "worklist_sha256"})
    spaces = {s["name"]:s for s in result["spaces"]}
    assert spaces["Immediate"]["direct_member_count"] == spaces["Nested"]["direct_member_count"] == 1
    assert len(spaces["Immediate"]["ancestry"]["aggregation_chain"]) == 1
    assert len(spaces["Nested"]["ancestry"]["aggregation_chain"]) == 2
    assert spaces["Immediate"]["ancestry"]["storey"]["guid"] == cfg["storey_guid"]
    assert {spaces[s]["source_direct_members"][0]["guid"] for s in ("Immediate", "Nested")} == set(children)
    target = next(s for s in result["storeys"] if s["guid"] == cfg["storey_guid"])
    assert [e["guid"] for e in target["direct_storey_members_unassigned_to_space"]] == [beam]
    accounted = [m["step_id"] for s in result["spaces"] for m in s["source_direct_members"]]
    accounted += [m["step_id"] for s in result["storeys"] for m in s["direct_storey_members_unassigned_to_space"]]
    accounted += [m["step_id"] for m in result["unresolved_elements"]]
    assert len(set(accounted)) == len(accounted) == result["counts"]["accounted_elements"]
    reasons = Counter(x["reason"] for x in result["unresolved_elements"])
    for reason in ("ambiguous_space_aggregation", "space_ancestry_cycle", "missing_space_aggregation",
                   "unsupported_spatial_parent_type", "aggregation_relationship_guid_unverified",
                   "competing_space_containment_or_nesting", "space_or_storey_guid_unverified"):
        assert reasons[reason] >= 1
    assert all(not result[k] for k in ("geometry_evaluated", "room_assignment_inferred",
                                     "whole_level_coverage_verified", "professional_approval"))


def test_duplicate_name_not_identity_duplicate_id_and_missing_representation():
    raw, cfg, _, beam, _ = specimens()
    m = ifcopenshell.file.from_string(raw.decode())
    first = next(s for s in m.by_type("IfcSpace") if s.Name == "Immediate")
    second = next(s for s in m.by_type("IfcSpace") if s.Name == "Nested")
    second.Name = first.Name
    e = m.create_entity("IfcBeam", GlobalId=ifcopenshell.guid.new(), Name="No geometry")
    m.create_entity("IfcRelContainedInSpatialStructure", GlobalId=ifcopenshell.guid.new(),
                    RelatingStructure=second, RelatedElements=[e])
    duplicate = m.create_entity("IfcBeam", GlobalId=beam, Name="Duplicate GUID")
    m.create_entity("IfcRelContainedInSpatialStructure", GlobalId=ifcopenshell.guid.new(),
                    RelatingStructure=second, RelatedElements=[duplicate])
    raw = m.to_string().encode()
    r = read("spaces.ifc", raw, hashlib.sha256(raw).hexdigest())
    same = [s for s in r["spaces"] if s["name"] == first.Name]
    assert len(same) == 2 and same[0]["guid"] != same[1]["guid"]
    assert next(x for s in same for x in s["source_direct_members"] if x["step_id"] == e.id())["representation_declared"] is False
    assert sum(x["reason"] == "element_guid_unverified" for x in r["unresolved_elements"]) == 2


@pytest.mark.parametrize("mutation", ["hash", "duplicate_step"])
def test_bad_source_abstains(mutation):
    raw, *_ = specimens()
    digest = hashlib.sha256(raw).hexdigest()
    if mutation == "duplicate_step":
        import re
        line = re.search(rb"(?m)^#[0-9]+=.*;$", raw).group()
        raw = raw.replace(line, line+b"\n"+line, 1)
        digest = hashlib.sha256(raw).hexdigest()
    else:
        digest = "0"*64
    with pytest.raises(ValueError):
        read("spaces.ifc", raw, digest)


def test_duplicate_and_missing_target_counted_without_guessing():
    raw,*_=specimens()
    model=ifcopenshell.file.from_string(raw.decode())
    rel=next(r for r in model.by_type("IfcRelContainedInSpatialStructure") if r.RelatingStructure.is_a("IfcSpace"))
    element=rel.RelatedElements[0]
    rel.RelatedElements=[element,element]
    bad=model.create_entity("IfcRelContainedInSpatialStructure",GlobalId=ifcopenshell.guid.new(),
                            RelatingStructure=rel.RelatingStructure,RelatedElements=[element])
    other=model.create_entity("IfcBeam",GlobalId=ifcopenshell.guid.new())
    missing=model.create_entity("IfcRelContainedInSpatialStructure",GlobalId=ifcopenshell.guid.new(),
                                RelatingStructure=rel.RelatingStructure,RelatedElements=[other])
    text=model.to_string()
    for r in (bad,missing):
        line=next(s for s in text.splitlines() if s.startswith(f"#{r.id()}="))
        text=text.replace(line,line.rsplit(",",1)[0]+",$);")
    raw=text.encode()
    result=read("spaces.ifc",raw,hashlib.sha256(raw).hexdigest())
    unresolved={r["step_id"]:r for r in result["unresolved_elements"]}
    row=unresolved[element.id()]
    assert row["reason"]=="ambiguous_direct_containment"
    assert sum(d["relationship"]["step_id"]==rel.id() for d in row["containment_declarations"])==2
    assert sum(d["target"] is None for d in row["containment_declarations"])==1
    assert unresolved[other.id()]["reason"]=="missing_containment_target"
    assert result["model_scope"]["ambiguous_containment"]==1
    assert result["model_scope"]["missing_containment_target"]==1
    assert result["model_scope"]["uncontained"]==result["counts"]["element_outcomes"]["missing_direct_containment"]


def test_cli_private_exclusive_files_and_fifo_refused(tmp_path):
    import os,stat,subprocess,sys,json
    from pathlib import Path
    raw,*_=specimens()
    root=Path(__file__).resolve().parents[2]
    source=tmp_path/"source.ifc";source.write_bytes(raw)
    output=tmp_path/"output.json"
    digest=hashlib.sha256(raw).hexdigest()
    def run(src,dst,timeout=12):
        return subprocess.run([sys.executable,str(root/"scripts/space_membership_worklist.py"),str(src),
            "--source-sha256",digest,"--output",str(dst)],timeout=timeout,capture_output=True,umask=0)
    fifo=tmp_path/"fifo.ifc";os.mkfifo(fifo)
    assert run(fifo,output).returncode!=0 and not output.exists()
    link=tmp_path/"link.ifc";link.symlink_to(source)
    assert run(link,output).returncode!=0 and not output.exists()
    assert run(source,output).returncode==0
    original=output.read_bytes()
    assert stat.S_IMODE(output.stat().st_mode)==0o600 and json.loads(original)["source"]["sha256"]==digest
    assert run(source,output).returncode!=0 and output.read_bytes()==original
    dangling=tmp_path/"dangling.json";target=tmp_path/"unexpected.json";dangling.symlink_to(target)
    assert run(source,dangling).returncode!=0 and not target.exists()


def test_partial_populations_never_return_and_geometry_not_called(monkeypatch):
    from app.core import space_membership_worker as worker
    from app.core import large_specialty_worker as dedicated
    import ifcopenshell.geom
    raw,*_=specimens()
    model=ifcopenshell.file.from_string(raw.decode())
    source={"filename":"spaces.ifc","sha256":hashlib.sha256(raw).hexdigest()}
    n=len(dedicated.declared_step_ids(raw.decode()))
    monkeypatch.setattr(ifcopenshell.geom,"create_shape",lambda *_a,**_k:pytest.fail("Geometry not requested"))
    report=worker.worklist(model,source,n)
    assert report["geometry_evaluated"] is False
    monkeypatch.setattr(worker,"MAX_SPACES",1)
    with pytest.raises(ValueError,match="Space population exceeds"):worker.worklist(model,source,n)
    monkeypatch.setattr(worker,"MAX_SPACES",2000)
    monkeypatch.setattr(worker,"MAX_REPORTED_EDGES",0)
    with pytest.raises(ValueError,match="Unresolved evidence exceeds"):worker.worklist(model,source,n)
