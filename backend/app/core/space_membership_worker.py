"""Isolated read-only IFC space membership census; native geometry never called."""
import ctypes
import hashlib
import json
import os
from pathlib import Path
import resource
import signal
import sys
from collections import Counter, defaultdict


def require(ok, msg):
    if not ok:
        raise ValueError(msg)


if __name__ == "__main__":
    try:
        require(sys.platform.startswith("linux") and len(sys.argv) == 3 and sys.argv[1].isdigit(), "Invalid worker parent.")
        pid = int(sys.argv[1])
        require(pid > 1 and pid == os.getppid(), "Worker parent changed.")
        require(ctypes.CDLL(None, use_errno=True).prctl(1, signal.SIGKILL, 0, 0, 0) == 0
                and pid == os.getppid(), "Worker parent guard unavailable.")
        resource.setrlimit(resource.RLIMIT_CPU, (45, 45))
        resource.setrlimit(resource.RLIMIT_AS, (3*1024**3, 3*1024**3))
    except Exception:
        sys.exit(70)

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from app.core import large_specialty_worker as dedicated
from app.core import space_membership_worklist as api
from app.core.large_specialty_spaces import SpaceAncestry, identity, unique_guid
from app.core.cad_revision import proposal_id

MAX_SPACES = 2000
MAX_REPORTED_EDGES = 20000


def worklist(model, source, step_count):
    elems, _, storeys, counts, unit, guids = dedicated.inventory(model)
    spaces = model.by_type("IfcSpace")
    require(len(spaces) <= MAX_SPACES, "Space population exceeds worklist limit.")
    ancestry = SpaceAncestry(model, guids, counts["relation_edges"], dedicated.MAX_REL_EDGES)
    # The inherited geometry catalog omits null-target declarations in its
    # summary. This worklist promises complete authored containment evidence:
    # count every declaration, even malformed/duplicate memberships.
    membership_rows = [ancestry.containments.get(step, []) for step in elems]
    counts.update(uncontained=sum(not refs for refs in membership_rows),
                  ambiguous_containment=sum(len(refs)>1 for refs in membership_rows),
                  missing_containment_target=sum(len(refs)==1 and refs[0][1] is None for refs in membership_rows),
                  direct_other_spatial_target=sum(len(refs)==1 and refs[0][1] is not None
                      and not refs[0][1].is_a("IfcBuildingStorey") for refs in membership_rows))
    # Register every actual authored space, including unattached or empty ones.
    rows = {}
    for s in sorted(spaces, key=lambda x: x.id()):
        resolved = ancestry.resolve(s)
        rows[s.id()] = {**identity(s), "name": dedicated.literal(s.Name),
                       "long_name": dedicated.literal(s.LongName),
                       "identity_unique": unique_guid(s, guids),
                       "ancestry": resolved,
                       "source_direct_members": []}
    floors = {s["step_id"]: {**{k:s[k] for k in ("step_id", "guid", "name", "guid_unique", "raw_elevation", "placement_origin_m")},
                             "terminal_storey_guard": ancestry.storey_guard(model.by_id(s["step_id"])),
                             "unique_space_step_ids": [], "unique_space_members": 0,
                             "direct_storey_members_unassigned_to_space": []} for s in storeys}
    unresolved = []
    status_counts = Counter()
    edge_count = 0
    for step, element in sorted(elems.items()):
        status, rel, target = ancestry.containment(step)
        ref = {**identity(element), "identity_unique": unique_guid(element, guids),
               "representation_declared": getattr(element, "Representation", None) is not None}
        if status == "unique_containment":
            if target.is_a("IfcSpace"):
                resolution = rows[target.id()]["ancestry"]
                status = resolution["status"]
                if status == "unique_explicit_storey_ancestor" and ref["identity_unique"]:
                    rows[target.id()]["source_direct_members"].append({**ref, "containment_relationship": identity(rel)})
                    status_counts["unique_space_member"] += 1
                    continue
            elif target.is_a("IfcBuildingStorey"):
                status = floors[target.id()]["terminal_storey_guard"]["status"]
                if status == "unique_terminal_storey_boundary" and ref["identity_unique"]:
                    floors[target.id()]["direct_storey_members_unassigned_to_space"].append({**ref, "containment_relationship": identity(rel)})
                    status_counts["unique_direct_storey_member"] += 1
                    continue
            else:
                status = "unsupported_containment_target"
            if status in ("unique_explicit_storey_ancestor", "unique_terminal_storey_boundary"):
                status = "element_guid_unverified"
        refs = ancestry.containments.get(step, [])
        edge_count += len(refs)
        require(edge_count <= MAX_REPORTED_EDGES, "Unresolved evidence exceeds relationship cap.")
        unresolved.append({**ref, "reason": status,
                           "containment_declarations": [{"relationship": identity(r),
                                                         "target": identity(t) if t is not None else None}
                                                        for r,t in refs]})
        status_counts[status] += 1
    require(sum(status_counts.values()) == len(elems), "Model population not accounted.")
    # Storey direct members are never allocated to a room. Nested spaces have
    # their own direct membership; a parent does not silently include children.
    for row in rows.values():
        row["direct_member_count"] = len(row["source_direct_members"])
        row["direct_member_classes"] = dict(sorted(Counter(x["type"] for x in row["source_direct_members"]).items()))
        if row["ancestry"]["status"] == "unique_explicit_storey_ancestor":
            floor = floors[row["ancestry"]["storey"]["step_id"]]
            floor["unique_space_step_ids"].append(row["step_id"])
            floor["unique_space_members"] += row["direct_member_count"]
    for floor in floors.values():
        floor["direct_storey_member_count"] = len(floor["direct_storey_members_unassigned_to_space"])
    report = {"schema": api.SCHEMA, "status": "authored_scope_review_required",
              "source": source, "ifc_schema": model.schema, "source_step_entities": step_count,
              "unit_evidence": unit, "model_scope": counts, "storeys": list(floors.values()),
              "spaces": list(rows.values()), "unresolved_elements": unresolved,
              "counts": {"spaces": len(rows), "spaces_with_unique_storey_ancestor": sum(
                  r["ancestry"]["status"] == "unique_explicit_storey_ancestor" for r in rows.values()),
                  "accounted_elements": len(elems), "element_outcomes": dict(sorted(status_counts.items()))},
              "source_step_identity_inventory_verified": True, "geometry_evaluated": False,
              "room_assignment_inferred": False, "whole_level_coverage_verified": False,
              "professional_approval": False,
              "limitations": ["Only unique explicit containment and IfcSpace aggregate ancestry. Direct storey membership is not room membership.",
                              "Declared Representation presence does not prove geometry, visibility or suitability for a draft.",
                              "No name matching, spatial inference, system assignment, source authority, engineering or automatic selection."]}
    report["worklist_sha256"] = proposal_id(report)
    return report


def main():
    source = json.loads(sys.argv[2])
    require(set(source) == {"filename", "sha256"}, "Invalid source binding.")
    raw = sys.stdin.buffer.read(api.specialty.MAX_SOURCE+1)
    require(0 < len(raw) <= api.specialty.MAX_SOURCE and hashlib.sha256(raw).hexdigest() == source["sha256"],
            "Source SHA does not match.")
    require(b"\x00" not in raw and raw.count(b"#") <= dedicated.MAX_MARKERS, "Source STEP markers exceed bound.")
    text = raw.decode("utf-8-sig")
    del raw
    require(text.lstrip().startswith("ISO-10303-21;") and text.rstrip().endswith("END-ISO-10303-21;"), "Only text STEP admitted.")
    declared = dedicated.declared_step_ids(text)
    import ifcopenshell
    model = ifcopenshell.file.from_string(text)
    del text
    parsed = model.wrapped_data.entity_names()
    require(len(parsed) == len(declared) and set(parsed) == declared, "Parsed STEP inventory differs.")
    count = len(declared)
    del declared, parsed
    report = worklist(model, source, count)
    result = json.dumps(report, ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode()
    require(len(result) <= api.MAX_REPORT, "Worklist exceeds report cap.")
    sys.stdout.buffer.write(b"J" + result)


if __name__ == "__main__":
    try:
        main()
    except ValueError as e:
        sys.stdout.buffer.write(b"E" + json.dumps({"error": str(e)[:220]}).encode())
    except Exception:
        sys.stdout.buffer.write(b"E" + b'{"error":"Bounded source worklist unavailable."}')
