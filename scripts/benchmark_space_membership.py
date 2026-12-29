"""Private licensed-source run: aggregate-only independent inverse relationship oracle."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"backend"))
import ifcopenshell
from app.core.space_membership_worklist import read
from app.core.large_specialty_compare import canonical
from app.core.large_specialty import MAX_SOURCE
from space_membership_worklist import read_regular_source


def benchmark(path):
    raw = read_regular_source(path, MAX_SOURCE)
    sha = hashlib.sha256(raw).hexdigest()
    start = time.monotonic()
    report = read(path.name, raw, sha)
    elapsed = time.monotonic()-start
    model = ifcopenshell.file.from_string(raw.decode("utf-8-sig"))
    spaces = {s.id():s for s in model.by_type("IfcSpace")}
    roots = Counter(r.GlobalId for r in model.by_type("IfcRoot"))
    inventory = {e.id():e for e in model.by_type("IfcElement") if not e.is_a("IfcOpeningElement")}
    accounted = set()
    def verify_member(m, parent):
        e = inventory[m["step_id"]]
        assert e.id() not in accounted and (e.GlobalId, e.is_a()) == (m["guid"], m["type"])
        actual = [rel for rel in model.get_inverse(e)
                  if rel.is_a("IfcRelContainedInSpatialStructure")
                  for child in (rel.RelatedElements or ()) if child.id()==e.id()]
        assert len(actual)==1 and actual[0].RelatingStructure.id()==parent
        assert actual[0].id()==m["containment_relationship"]["step_id"]
        assert actual[0].GlobalId==m["containment_relationship"]["guid"]
        assert m["representation_declared"]==(e.Representation is not None)
        assert roots[e.GlobalId]==roots[actual[0].GlobalId]==1
        accounted.add(e.id())
    assert {s["step_id"] for s in report["spaces"]} == set(spaces)
    floor_groups = Counter()
    for row in report["spaces"]:
        s=spaces[row["step_id"]]
        assert row["name"]==s.Name and row["long_name"]==s.LongName
        assert row["guid"]==s.GlobalId
        if row["ancestry"]["status"]=="unique_explicit_storey_ancestor":
            current=s
            for h in row["ancestry"]["aggregation_chain"]:
                rels=[rel for rel in model.get_inverse(current)
                      if rel.is_a("IfcRelAggregates")
                      for child in (rel.RelatedObjects or ()) if child.id()==current.id()]
                assert len(rels)==1 and rels[0].id()==h["aggregation_relationship"]["step_id"]
                assert rels[0].GlobalId==h["aggregation_relationship"]["guid"]
                current=rels[0].RelatingObject
                assert current.id()==h["parent"]["step_id"] and current.GlobalId==h["parent"]["guid"]
            assert current.is_a("IfcBuildingStorey") and current.id()==row["ancestry"]["storey"]["step_id"]
            floor_groups[current.id()]+=row["direct_member_count"]
        for member in row["source_direct_members"]:
            verify_member(member,s.id())
    for floor in report["storeys"]:
        assert floor["unique_space_members"]==floor_groups[floor["step_id"]]
        assert floor["direct_storey_member_count"]==len(floor["direct_storey_members_unassigned_to_space"])
        for member in floor["direct_storey_members_unassigned_to_space"]:
            verify_member(member,floor["step_id"])
    unresolved = set()
    for row in report["unresolved_elements"]:
        e=inventory[row["step_id"]]
        assert e.id() not in accounted|unresolved and (e.GlobalId,e.is_a())==(row["guid"],row["type"])
        actual = sorted((rel.id(),rel.GlobalId,rel.RelatingStructure.id() if rel.RelatingStructure is not None else None)
                        for rel in model.get_inverse(e) if rel.is_a("IfcRelContainedInSpatialStructure")
                        for child in (rel.RelatedElements or ()) if child.id()==e.id())
        declared = sorted((r["relationship"]["step_id"],r["relationship"]["guid"],r["target"]["step_id"] if r["target"] else None)
                          for r in row["containment_declarations"])
        assert actual==declared
        unresolved.add(e.id())
    assert accounted | unresolved==set(inventory)
    nonempty = [s["direct_member_count"] for s in report["spaces"] if s["direct_member_count"]]
    return {"source_sha256":sha,"source_bytes":len(raw),"ifc_schema":model.schema,
            "counts":report["counts"],"independent_exact_member_relationships_verified":len(accounted),
            "independent_unresolved_containment_declarations_verified":len(unresolved),
            "spaces_with_nonzero_members":len(nonempty),"max_named_space_population":max(nonempty,default=0),
            "storey_counts":[{"direct_storey_members":len(s["direct_storey_members_unassigned_to_space"]),
                              "space_members":floor_groups[s["step_id"]]} for s in report["storeys"]],
            "report_bytes":len(canonical(report)),"worklist_seconds":elapsed,"geometry_evaluated":False}

if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sources",type=Path,nargs="+")
    args=parser.parse_args()
    print(json.dumps([benchmark(p) for p in args.sources],indent=2))
