"""Read-only cross-source check of explicitly declared authored room membership.

Uses the guarded metadata-only worklist on each exact source. It does not
infer room identity, physical location, design, change proposals, or approval.
"""
import re
from collections import Counter

from app.core import drawing_production_work_order as work, large_ifc, space_membership_worklist
from app.core.cad_revision import proposal_id
from app.core.large_specialty_spaces import GUID

DECLARATION = "cross-source-authored-room-check/v1"
REPORT = "cross-source-authored-room-witness/v1"
MAX_SOURCE = 16 * 1024**2
MAX_DECLARATION = 256 * 1024
MAX_REPORT = 2 * 1024**2
MAX_ROWS = 100
ROLES = ("architecture", "specialty")
IDENTITY = ("step_id", "guid", "type")
ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,79}\Z", re.ASCII)
IFC_CLASS = re.compile(r"Ifc[A-Za-z0-9]{1,80}\Z", re.ASCII)
LIMITATIONS = [
    "Only operator-declared exact source-local IfcSpace pairs and selected specialty occurrences are compared. Names, proximity, geometry, coordinate frames and system classifications are not used.",
    "A match or difference concerns the unique direct authored IfcRelContainedInSpatialStructure target in the exact specialty source versus the declared target. It does not prove physical location, completeness, coordination, design or compliance.",
    "Direct storey membership is evidence of a non-room authored target only. Missing, ambiguous, unsupported or incomplete evidence is abstention, never a guessed room, removal or change proposal.",
    "The architecture/specialty source roles and room pairing are declarations, not authentication of author, current revision or engineering authority. No source mutation, automatic correction, submission or professional approval."
]

require = work.require


def _identifier(v):
    return isinstance(v, str) and bool(ID.fullmatch(v))


def _identity(v, cls=None):
    return (work.exact(v, IDENTITY) and type(v["step_id"]) is int and v["step_id"] > 0
            and isinstance(v["guid"], str) and bool(GUID.fullmatch(v["guid"]))
            and isinstance(v["type"], str) and bool(IFC_CLASS.fullmatch(v["type"]))
            and (cls is None or v["type"] == cls))


def _ident(row):
    return {k: row[k] for k in IDENTITY}


def _source(v):
    return (work.exact(v, ("name", "bytes", "sha256", "worklist_sha256"))
            and isinstance(v["name"], str) and work.token(v["name"]) and large_ifc.valid_name(v["name"])
            and type(v["bytes"]) is int and 0 < v["bytes"] <= MAX_SOURCE
            and work.digest(v["sha256"]) and work.digest(v["worklist_sha256"]))


def decode_declaration(raw):
    """Validate only bounded, exact declaration shape; no source read here."""
    d = work.decode(raw, MAX_DECLARATION)
    require(work.exact(d, ("schema", "sources", "room_pairs", "requirements"))
            and d["schema"] == DECLARATION and work.exact(d["sources"], ROLES)
            and all(_source(s) for s in d["sources"].values()),
            "Exact two-source authored-room declaration required.")
    src = list(d["sources"].values())
    require(src[0]["name"].casefold() != src[1]["name"].casefold()
            and src[0]["sha256"] != src[1]["sha256"], "Distinct exact IFC sources required.")
    pairs, requirements = d["room_pairs"], d["requirements"]
    require(isinstance(pairs, list) and 1 <= len(pairs) <= MAX_ROWS
            and isinstance(requirements, list) and 1 <= len(requirements) <= MAX_ROWS,
            "Declare 1–100 exact room pairs and selected occurrences.")
    pair_ids = set()
    room_steps = {r: set() for r in ROLES}
    room_guids = {r: set() for r in ROLES}
    for p in pairs:
        require(work.exact(p, ("pair_id", "architecture_room", "specialty_room"))
                and _identifier(p["pair_id"]) and p["pair_id"].casefold() not in pair_ids,
                "Invalid or duplicate declared room pair.")
        pair_ids.add(p["pair_id"].casefold())
        for role in ROLES:
            room = p[role + "_room"]
            require(_identity(room, "IfcSpace") and room["step_id"] not in room_steps[role]
                    and room["guid"] not in room_guids[role], "Room pairs must be exact and one-to-one per source.")
            room_steps[role].add(room["step_id"]); room_guids[role].add(room["guid"])
    exact_pair_ids = {p["pair_id"] for p in pairs}
    ids, steps, guids = set(), set(), set()
    for row in requirements:
        require(work.exact(row, ("requirement_id", "specialty_occurrence", "expected_pair_id"))
                and _identifier(row["requirement_id"]) and row["requirement_id"].casefold() not in ids
                and isinstance(row["expected_pair_id"], str) and row["expected_pair_id"] in exact_pair_ids
                and _identity(row["specialty_occurrence"]), "Invalid or undeclared selected occurrence requirement.")
        occurrence = row["specialty_occurrence"]
        require(occurrence["step_id"] not in steps and occurrence["guid"] not in guids,
                "Selected occurrences must be unique; no duplicate requirements.")
        ids.add(row["requirement_id"].casefold()); steps.add(occurrence["step_id"]); guids.add(occurrence["guid"])
    return d


def _read_exact(source, blob):
    require(isinstance(blob, bytes) and len(blob)==source["bytes"]
            and work.ident(blob) == {k: source[k] for k in ("bytes", "sha256")},
            "Exact declared source bytes and SHA-256 do not match.")
    r = space_membership_worklist.read(source["name"], blob, source["sha256"])
    require(r["schema"] == space_membership_worklist.SCHEMA
            and r["source"] == {"filename": source["name"], "sha256": source["sha256"]}
            and r["worklist_sha256"] == source["worklist_sha256"] == proposal_id(
                {k:v for k,v in r.items() if k != "worklist_sha256"})
            and r["source_step_identity_inventory_verified"] is True
            and all(r[k] is False for k in ("geometry_evaluated", "room_assignment_inferred",
                                             "whole_level_coverage_verified", "professional_approval")),
            "Exact bounded source worklist was not reproduced.")
    rooms, members = {}, {}
    def add(row, partition, target=None):
        step = row["step_id"]
        require(type(step) is int and step > 0 and step not in members
                and type(row["identity_unique"]) is bool, "Incomplete or duplicate source occurrence partition.")
        # Check positive evidence shape independently; never promote an unresolved row.
        if partition != "unresolved":
            require(row["identity_unique"] is True and _identity(_ident(row))
                    and _identity(row["containment_relationship"], "IfcRelContainedInSpatialStructure"),
                    "Authored containment evidence does not identify exact source occurrence and relationship.")
        members[step] = (row, partition, target)
    for room in r["spaces"]:
        step = room["step_id"]
        require(type(step) is int and step > 0 and step not in rooms
                and type(room["identity_unique"]) is bool, "Duplicate or invalid space STEP identity.")
        rooms[step] = room
        if room["source_direct_members"]:
            require(room["identity_unique"] is True and _identity(_ident(room), "IfcSpace")
                    and room["ancestry"]["status"] == "unique_explicit_storey_ancestor",
                    "Positive room membership lacks unique authored space ancestry.")
        for row in room["source_direct_members"]:
            add(row, "space", room)
    for storey in r["storeys"]:
        if storey["direct_storey_members_unassigned_to_space"]:
            node = {"step_id": storey["step_id"], "guid": storey["guid"], "type": "IfcBuildingStorey"}
            require(storey["guid_unique"] is True and _identity(node, "IfcBuildingStorey")
                    and storey["terminal_storey_guard"]["status"] == "unique_terminal_storey_boundary",
                    "Positive storey membership lacks unique explicit target.")
        for row in storey["direct_storey_members_unassigned_to_space"]:
            add(row, "storey", storey)
    for row in r["unresolved_elements"]:
        add(row, "unresolved")
    counts = r["counts"]
    require(len(rooms) == counts["spaces"]
            and len(members) == counts["accounted_elements"] == r["model_scope"]["model_elements"]
            and sum(counts["element_outcomes"].values()) == len(members),
            "Source worklist does not account for the complete reported membership partition.")
    return rooms, members


def _room(rooms, identity):
    row = rooms.get(identity["step_id"])
    require(row is not None and _ident(row) == identity and row["identity_unique"] is True
            and row["ancestry"]["status"] == "unique_explicit_storey_ancestor",
            "Declared room pair has stale, ambiguous or unresolved exact source room ancestry.")
    return {"identity": identity, "explicit_ancestry": row["ancestry"]}


def check(declaration_raw, files):
    """Return a deterministic metadata-only witness for two exact IFC sources.

    files: mapping of the two exact declaration filenames to original bytes.
    No supplied/forged worklist accepted; each original is reread in the
    existing bounded worker and compared to the declared digest.
    """
    d = decode_declaration(declaration_raw)
    declared = d["sources"]
    require(isinstance(files, dict) and set(files) == {s["name"] for s in declared.values()},
            "Supply only the two declared exact IFC sources.")
    # Refuse both bad byte identities before any worker allocation.
    require(all(isinstance(files[s["name"]], bytes) and len(files[s["name"]])==s["bytes"]
                and work.ident(files[s["name"]]) == {k:s[k] for k in ("bytes", "sha256")}
                for s in declared.values()), "Exact declared source bytes and SHA-256 do not match.")
    indices = {role:_read_exact(declared[role], files[declared[role]["name"]]) for role in ROLES}
    pairs = {}
    by_specialty = {}
    for p in d["room_pairs"]:
        record = {"pair_id": p["pair_id"],
                  **{role + "_room": _room(indices[role][0], p[role + "_room"]) for role in ROLES}}
        pairs[p["pair_id"]] = record
        by_specialty[p["specialty_room"]["step_id"]] = p["pair_id"]
    results = []
    members = indices["specialty"][1]
    for requirement in d["requirements"]:
        expected = pairs[requirement["expected_pair_id"]]
        selected = requirement["specialty_occurrence"]
        hit = members.get(selected["step_id"])
        item = {"requirement": requirement, "expected_pair_id": expected["pair_id"],
                "observed_specialty_room": None, "observed_mapped_pair_id": None,
                "authored_containment_relationship": None, "observed_direct_storey": None,
                "unresolved_containment_declarations": [], "reason": None}
        if hit is None or _ident(hit[0]) != selected:
            item.update(status="occurrence_identity_unverified", reason="selected_exact_occurrence_not_found")
        else:
            row, partition, target = hit
            if row["identity_unique"] is not True:
                item.update(status="occurrence_identity_unverified", reason="selected_occurrence_guid_not_unique",
                            unresolved_containment_declarations=row.get("containment_declarations", []))
            elif partition == "unresolved":
                item.update(status="authored_membership_unverified", reason=row["reason"],
                            unresolved_containment_declarations=row["containment_declarations"])
            elif partition == "storey":
                item.update(status="no_direct_room_observed", reason="unique_authored_direct_storey_target",
                            observed_direct_storey={"step_id": target["step_id"], "guid":target["guid"], "type":"IfcBuildingStorey"},
                            authored_containment_relationship=row["containment_relationship"])
            else:
                observed = _ident(target)
                mapped = by_specialty.get(observed["step_id"])
                # Exact source-local identity comparison; mapped counterpart
                # only if the operator explicitly supplied that exact pair.
                match = observed == expected["specialty_room"]["identity"]
                item.update(status="authored_room_matches_declared_pair" if match else "authored_room_differs_from_declared_pair",
                            reason="unique_explicit_authored_room_target",
                            observed_specialty_room={"identity": observed, "explicit_ancestry":target["ancestry"]},
                            observed_mapped_pair_id=mapped,
                            authored_containment_relationship=row["containment_relationship"])
        results.append(item)
    report = {"schema": REPORT, "status": "human_documentary_review_required",
              "declaration_sha256": work.ident(declaration_raw)["sha256"],
              "declared_room_pairs_sha256": proposal_id(d["room_pairs"]),
              "declared_requirements_sha256": proposal_id(d["requirements"]),
              "sources": declared, "room_pairs": list(pairs.values()), "results": results,
              "counts": {"room_pairs":len(pairs), "requirements":len(results),
                         "outcomes":dict(sorted(Counter(r["status"] for r in results).items()))},
              "source_artifact_bytes_reread": True, "source_worklists_exactly_reproduced": True,
              "geometry_evaluated": False, "room_assignment_inferred": False,
              "physical_location_verified": False, "engineering_verified": False,
              "whole_model_coverage_verified": False, "source_modified": False,
              "automatic_change_proposals_created": False, "professional_approval": False,
              "limitations": LIMITATIONS}
    report["report_sha256"] = proposal_id(report)
    require(len(work.canonical(report)) <= MAX_REPORT, "Authored room result exceeds bounded report size.")
    return report
