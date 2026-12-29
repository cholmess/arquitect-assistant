"""Bounded metadata-only original IFC membership replay for the local bridge."""
import ctypes
import hashlib
import json
import os
from pathlib import Path
import resource
import signal
import struct
import sys


def require(ok, message):
    if not ok:
        raise ValueError(message)


if __name__ == "__main__":
    try:
        require(sys.platform.startswith("linux") and len(sys.argv) == 2 and sys.argv[1].isdigit(),
                "Unverified membership worker parent.")
        pid = int(sys.argv[1])
        require(pid > 1 and os.getppid() == pid, "Membership parent changed.")
        require(ctypes.CDLL(None, use_errno=True).prctl(1, signal.SIGKILL, 0, 0, 0) == 0
                and os.getppid() == pid, "Membership parent death guard unavailable.")
        resource.setrlimit(resource.RLIMIT_CPU, (45, 45))
        resource.setrlimit(resource.RLIMIT_AS, (3 * 1024**3, 3 * 1024**3))
    except Exception:
        sys.exit(70)

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from app.core import large_specialty_compare as specialty
from app.core import large_specialty_worker as dedicated
from app.core.large_specialty_spaces import SpaceAncestry, identity
from app.core.ifc_products import MAX_BYTES


def exact(a, b):
    return specialty.canonical(a) == specialty.canonical(b)


def recheck(raw, m):
    """Replay exact original source identities/catalog and scoped containment,
    never construct meshes, render, infer alignment or compare cross-GUID paths.
    """
    import ifcopenshell
    require(0 < len(raw) <= MAX_BYTES and hashlib.sha256(raw).hexdigest() == m["source"]["sha256"],
            "Source metadata replay does not match package source SHA.")
    require(b"\x00" not in raw and raw.count(b"#") <= dedicated.MAX_MARKERS,
            "Source STEP markers exceed bound.")
    text = raw.decode("utf-8-sig")
    require(text.lstrip().startswith("ISO-10303-21;") and text.rstrip().endswith("END-ISO-10303-21;"),
            "Only text IFC STEP is admitted.")
    declared = dedicated.declared_step_ids(text)
    model = ifcopenshell.file.from_string(text)
    del text
    parsed = model.wrapped_data.entity_names()
    require(len(parsed) == len(declared) and set(parsed) == declared,
            "Parsed source STEP inventory contradicts lexical declarations.")
    require(m["source_step_entities"] == len(declared) and m["ifc_schema"] == model.schema,
            "Package STEP population or IFC schema differs from exact source.")
    del declared, parsed
    elems, rels, storeys, counts, unit, guids = dedicated.inventory(model)
    require(exact(counts, m["model_scope"]) and exact(unit, m["unit_evidence"]),
            "Package model population or unit evidence differs from exact source.")
    storey = next((s for s in storeys if s["step_id"] == m["config"]["storey_step_id"]
                   and s["guid"] == m["config"]["storey_guid"] and s["guid_unique"]), None)
    require(storey is not None, "Package storey is not the exact unique source storey.")
    sid = storey["step_id"]
    expanded = m["schema"] == specialty.EXPANDED
    ancestry = None
    if expanded:
        ancestry = SpaceAncestry(model, guids, counts["relation_edges"], dedicated.MAX_REL_EDGES)
        outcomes, descendants, classes, containment, direct = ancestry.census(elems)
        expected = {"aggregation_and_nesting_edges": ancestry.aggregation_and_nesting_edges,
                    "outcomes": dict(sorted(outcomes.items())),
                    "containment_outcomes": dict(sorted(containment.items())),
                    "policy": "unique_ifcspace_aggregation_to_storey_only"}
        require(exact(expected, m["space_ancestry_inventory"]),
                "Package ancestry census differs from exact source.")
        guard = ancestry.storey_guard(model.by_id(sid))
        require(guard["status"] == "unique_terminal_storey_boundary",
                "Source terminal storey boundary is not uniquely supported.")
        storey.update(explicit_unique_space_descendant_elements=descendants[sid],
                      explicit_unique_direct_elements=direct[sid],
                      terminal_storey_guard=guard,
                      space_descendant_classes=dict(sorted(classes[sid].items())))
    require(exact(storey, m["storey"]), "Package storey metadata or terminal ancestry differs from exact source.")
    # Verify every accounted physical identity, without replaying geometric
    # reasons why a selected element was omitted from the drawing.
    accounted = {}
    for group in ("included", "selected_omitted", "unselected"):
        for row in m[group]:
            step = row["step_id"]
            require(step in elems and step not in accounted
                    and exact(dedicated.element_info(elems[step]), {k: row[k] for k in ("step_id", "guid", "type")}),
                    "Package accounted element identity differs from exact source.")
            accounted[step] = (group, row)
    require(set(accounted) == set(elems), "Package accounted element population is not the exact source inventory.")
    # Direct writer's historic relation index omits null targets. For this
    # source-bound bridge, retain every actual containment declaration so a
    # competing malformed target cannot masquerade as unique direct evidence.
    raw_direct = {}
    if not expanded:
        from collections import defaultdict
        raw_direct = defaultdict(list)
        for rel in model.by_type("IfcRelContainedInSpatialStructure"):
            for child in rel.RelatedElements or ():
                if child.id() in elems:
                    raw_direct[child.id()].append((rel, rel.RelatingStructure))
    for step, (group, row) in accounted.items():
        selected = group != "unselected"
        source_scope = None
        chain = []
        if expanded:
            status, rel, target = ancestry.containment(step)
            if status == "unique_containment":
                if target.id() == sid:
                    source_scope = "direct_storey"
                elif target.is_a("IfcSpace"):
                    resolved = ancestry.resolve(target)
                    if resolved["status"] == "unique_explicit_storey_ancestor" and resolved["storey"]["step_id"] == sid:
                        source_scope = "explicit_space_descendant"
                        chain = resolved["aggregation_chain"]
            if selected and source_scope is not None:
                require(row["selection_scope"] == source_scope
                        and row["containment_relation_step_id"] == rel.id()
                        and exact(row["containment_relationship"], identity(rel))
                        and exact(row["containment_target"], identity(target))
                        and exact(row["aggregation_chain"], chain),
                        "Package expanded source membership GUID/STEP/class chain differs from exact source.")
        else:
            actual = raw_direct[step]
            if len(actual) == 1:
                rel, target = actual[0]
                if target is not None and target.id() == sid:
                    source_scope = "direct_storey"
                    if selected:
                        require(row["containment_relation_step_id"] == rel.id()
                                and target.GlobalId == storey["guid"],
                                "Package direct containment STEP differs from exact source.")
        require(selected == (source_scope is not None), "Package selected element scope differs from exact source containment.")
    return {"status": "source_membership_exact"}


def main():
    prefix = sys.stdin.buffer.read(4)
    require(len(prefix) == 4, "Invalid membership worker frame.")
    n = struct.unpack("!I", prefix)[0]
    require(0 < n <= specialty.MAX_PACKAGE, "Membership manifest exceeds bounds.")
    body = sys.stdin.buffer.read(n)
    require(len(body) == n, "Incomplete membership worker manifest.")
    m = json.loads(body, object_pairs_hook=specialty.unique,
                   parse_constant=lambda _: (_ for _ in ()).throw(ValueError("Nonfinite JSON.")))
    raw = sys.stdin.buffer.read(MAX_BYTES + 1)
    result = recheck(raw, m)
    sys.stdout.buffer.write(b"J" + specialty.canonical(result))


if __name__ == "__main__":
    try:
        main()
    except ValueError as exc:
        sys.stdout.buffer.write(b"E" + specialty.canonical({"error": str(exc)[:220]}))
    except Exception:
        sys.stdout.buffer.write(b"E" + specialty.canonical({"error": "Source membership could not be verified within bounds."}))
