"""Local CSV operator companion to pilot_acceptance.py (no data upload or commercial claim)."""
import argparse
import csv
import hashlib
import io
import json
import math
import re
from pathlib import Path
from statistics import median

from pilot_acceptance import MODES, STAGES, quality, ratio, require

MAX_BYTES = 2 * 1024 * 1024
MAX_ROWS = 5000
HASH = re.compile(r"^[0-9a-f]{64}$")
ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.:-]{0,99}$")
TRUTH = ("episode", "check", "fact_id", "role_instance", "artifact_id", "artifact_role", "required", "eligible",
         "eligibility_reason", "expected", "finding_type", "critical", "source_sha256", "locator")
OBS = ("episode", "arm", "check", "final_outcome", "final_type", "final_ref", "automatic_outcome",
       "automatic_type", "automatic_ref")
TIME = ("episode", "arm", "actor", "worker_kind", "stage", "start_s", "end_s", "reference")
OUTCOMES = {"finding", "clear", "deferred"}
KINDS = {"office", "seller_support", "seller_customization"}


def boolean(s):
    require(s in ("true", "false"), "Use exactly true or false")
    return s == "true"


def identifier(s):
    require(isinstance(s, str) and ID.fullmatch(s), "Invalid pseudonymous identifier")
    return s


def hash_value(s):
    require(isinstance(s, str) and HASH.fullmatch(s), "Invalid SHA-256")
    return s


def text(s, empty=False):
    require(isinstance(s, str) and len(s) <= 1000 and (empty or bool(s.strip())) and s == s.strip()
            and not any(ord(c) < 32 or ord(c) == 127 for c in s) and not s.startswith(("=", "+", "-", "@")),
            "Invalid text; avoid formula-shaped, multiline or oversized cells")
    return s


def read_bounded(path):
    require(path.is_file() and 0 < path.stat().st_size <= MAX_BYTES, "Missing or oversized operator input")
    raw = path.read_bytes()
    require(0 < len(raw) <= MAX_BYTES, "Missing or oversized operator input")
    return raw


def load_csv(path, fields):
    raw = read_bounded(path)
    reader = csv.reader(io.StringIO(raw.decode("utf-8-sig"), newline=""), strict=True)
    require(tuple(next(reader, ())) == fields, "CSV headers must exactly match template")
    rows = []
    for cells in reader:
        require(len(rows) < MAX_ROWS and len(cells) == len(fields), "CSV row limit or invalid column count")
        rows.append(dict(zip(fields, (text(v, True) for v in cells))))
    require(bool(rows), "Empty CSV; fill the operator template")
    return rows, hashlib.sha256(raw).hexdigest()


def no_duplicate_keys(pairs):
    d = {}
    for k, v in pairs:
        require(k not in d, "Duplicate JSON key")
        d[k] = v
    return d


def manifest_load(path):
    raw = read_bounded(path)
    doc = json.loads(raw.decode("utf-8"), object_pairs_hook=no_duplicate_keys)
    require(isinstance(doc, dict) and set(doc) == {"schema", "kind", "authorization_ref", "truth_sha256", "frozen_scope_ref", "episodes"}
            and doc["schema"] == "release-pilot-operator/v1" and doc["kind"] in ("synthetic_exercise", "real_declared"),
            "Invalid manifest schema/kind")
    for k in ("authorization_ref", "frozen_scope_ref"):
        text(doc[k])
    hash_value(doc["truth_sha256"])
    require(isinstance(doc["episodes"], list) and 1 <= len(doc["episodes"]) <= 100, "Invalid episode count")
    episodes = {}
    for e in doc["episodes"]:
        require(isinstance(e, dict) and set(e) == {"episode", "project", "scope_sha256", "reviewer_ref", "baseline_method",
                                                   "repeat", "baseline_completed", "assisted_completed"},
                "Invalid episode metadata")
        eid = identifier(e["episode"])
        require(eid not in episodes, "Duplicate episode")
        identifier(e["project"])
        hash_value(e["scope_sha256"])
        text(e["reviewer_ref"])
        text(e["baseline_method"])
        for k in ("repeat", "baseline_completed", "assisted_completed"):
            require(type(e[k]) is bool, "Episode flags must be JSON booleans")
        episodes[eid] = e
    # No claimed repeat for a project never first represented in this manifest.
    seen = set()
    for e in episodes.values():
        require(e["repeat"] == (e["project"] in seen), "Mark first episode non-repeat, subsequent same-project episodes repeat")
        seen.add(e["project"])
    return doc, episodes, hashlib.sha256(raw).hexdigest()


def truth_rows(rows, episodes):
    results = {eid: {} for eid in episodes}
    for r in rows:
        require(r["episode"] in episodes, "Truth refers to unknown episode")
        for k in ("check", "fact_id", "role_instance", "artifact_id", "artifact_role"):
            identifier(r[k])
        require(r["check"] not in results[r["episode"]], "Duplicate check in episode")
        item = {**r, "required": boolean(r["required"]), "eligible": boolean(r["eligible"]), "critical": boolean(r["critical"])}
        require(r["expected"] in {"finding", "clear"} and (bool(r["finding_type"]) == (r["expected"] == "finding")),
                "Expected finding/clear needs exact category only when finding")
        require(bool(r["eligibility_reason"]), "Record eligibility rationale, not just flag")
        hash_value(r["source_sha256"])
        text(r["locator"])
        item["reference"] = r["source_sha256"] + ":" + r["locator"]
        results[r["episode"]][r["check"]] = item
    for eid, checks in results.items():
        require(bool(checks), "No truth for episode " + eid)
        groups = {}
        tuple_ids = {}
        role_ids = {}
        for r in checks.values():
            key = (r["fact_id"], r["artifact_id"], r["source_sha256"], r["locator"])
            require(key not in tuple_ids, "Duplicate physical opportunity in " + eid)
            tuple_ids[key] = r["check"]
            label = (r["fact_id"], r["artifact_id"], r["artifact_role"], r["required"])
            role_key = (r["fact_id"], r["artifact_id"])
            require(role_key not in role_ids or role_ids[role_key] == r["role_instance"], "Duplicate denominator identity for one fact/artifact")
            role_ids[role_key] = r["role_instance"]
            key = r["role_instance"]
            require(key not in groups or groups[key] == label, "Inconsistent role instance")
            groups[key] = label
        require(any(r["required"] for r in checks.values()), "Declare required role denominator per episode")
    return results


def outcome(r, prefix):
    kind = r[prefix + "_outcome"]
    category = r[prefix + "_type"]
    ref = r[prefix + "_ref"]
    require(kind in OUTCOMES and bool(ref) and bool(category) == (kind == "finding"), "Invalid outcome/category/reference")
    return {"check": r["check"], "outcome": kind, "finding_type": category or None, "reference": ref}


def observations(rows, catalog):
    seen = set()
    results = {eid: {arm: {} for arm in MODES} for eid in catalog}
    for r in rows:
        eid, arm, check = (r[k] for k in ("episode", "arm", "check"))
        require(eid in catalog and arm in MODES and check in catalog[eid], "Observation is outside frozen catalog")
        key = (eid, arm, check)
        require(key not in seen, "Duplicate observation")
        seen.add(key)
        final = outcome(r, "final")
        if arm == "assisted":
            auto = outcome(r, "automatic")
            # Ineligible opportunities must be explicitly deferred; a definitive
            # automatic claim outside the predeclared adapter scope is unsafe.
            require(catalog[eid][check]["eligible"] or auto["outcome"] == "deferred", "Automatic claim outside declared eligibility")
        else:
            require(not any(r[k] for k in ("automatic_outcome", "automatic_type", "automatic_ref")), "Leave automatic fields empty for baseline")
            auto = None
        results[eid][arm][check] = {"final": final, "automatic": auto}
    return results


def seconds(s):
    require(re.fullmatch(r"[0-9]+(?:\.[0-9]{1,3})?", s), "Timing must be nonnegative decimal seconds")
    n = float(s)
    require(math.isfinite(n) and n <= 31 * 86400, "Timing outside bound")
    return n


def time_rows(rows, episodes):
    result = {eid: {arm: {"office": {s: 0.0 for s in STAGES}, "seller_support": 0.0, "seller_customization": 0.0,
                         "office_stages": set(), "seller_seen": set(), "intervals": {}, "actor_classes": {}}
                    for arm in MODES} for eid in episodes}
    seen = set()
    for r in rows:
        eid, arm, actor, kind, stage = (r[k] for k in ("episode", "arm", "actor", "worker_kind", "stage"))
        require(eid in episodes and arm in MODES and kind in KINDS and stage in STAGES, "Unknown time episode/arm/kind/stage")
        identifier(actor)
        text(r["reference"])
        start, end = seconds(r["start_s"]), seconds(r["end_s"])
        require(start <= end, "Negative time interval")
        key = (eid, arm, actor, kind, stage, start, end)
        require(key not in seen, "Duplicate time interval")
        seen.add(key)
        cap = result[eid][arm]
        actor_class = "office" if kind == "office" else "seller"
        require(cap["actor_classes"].get(actor, actor_class) == actor_class, "Actor crosses office/seller classifications")
        cap["actor_classes"][actor] = actor_class
        cap["intervals"].setdefault(actor, []).append((start, end))
        if kind == "office":
            cap["office_stages"].add(stage)
            cap["office"][stage] += end - start
        else:
            cap["seller_seen"].add(kind)
            cap[kind] += end - start
    for eid, arms in result.items():
        for arm, cap in arms.items():
            require(cap["office_stages"] == set(STAGES), "Record all seven office time stages, explicit zero allowed: " + eid + "/" + arm)
            require(cap["seller_seen"] == {"seller_support", "seller_customization"}, "Record seller support AND customization even if zero: " + eid + "/" + arm)
            for actor, spans in cap["intervals"].items():
                # Zero-duration declarations do not consume an interval.
                spans = sorted((a, b) for a, b in spans if a != b)
                require(all(a[1] <= b[0] for a, b in zip(spans, spans[1:])), "Overlapping person time: " + actor)
            for key in ("office_stages", "seller_seen", "intervals", "actor_classes"):
                del cap[key]
            cap["office_person_seconds"] = sum(cap["office"].values())
            cap["seller_person_seconds"] = cap["seller_support"] + cap["seller_customization"]
    return result


def score(doc, episodes, catalog, seen, timings):
    rows = []
    fact_ids = set()
    numerator = denominator = 0
    for eid, e in episodes.items():
        gt = list(catalog[eid].values())
        auto = [v["automatic"] for v in seen[eid]["assisted"].values()]
        auto_metrics = quality(gt, auto)
        required_groups = {}
        for t in gt:
            if t["required"]:
                required_groups.setdefault(t["role_instance"], []).append(t)
                if t["expected"] == "finding":
                    fact_ids.add((e["project"], eid, t["fact_id"]))
        groups_covered = 0
        for group in required_groups.values():
            if all(t["eligible"] and seen[eid]["assisted"].get(t["check"], {}).get("automatic", {}).get("outcome") in {"clear", "finding"} for t in group):
                groups_covered += 1
        numerator += groups_covered
        denominator += len(required_groups)
        final = {}
        for arm in MODES:
            # Final delivered quality includes *all* truth, even automatic ineligible.
            final[arm] = quality([{**r, "eligible": True} for r in gt], [v["final"] for v in seen[eid][arm].values()])
        b, a = (timings[eid][arm] for arm in MODES)
        completed = e["baseline_completed"] and e["assisted_completed"]
        # All actual active office work including initial setup, no fictitious amortization.
        reduction = ratio(b["office_person_seconds"] - a["office_person_seconds"], b["office_person_seconds"]) if completed else None
        complete_catalog = all(len(seen[eid][arm]) == len(gt) for arm in MODES)
        auto_ok = auto_metrics["precision"] is not None and auto_metrics["recall"] is not None and auto_metrics["precision"] >= .95 and auto_metrics["recall"] >= .95 and not auto_metrics["critical_silent_errors"]
        critical_eligible_miss = any(t["eligible"] and t["critical"] and ((t["expected"] == "finding" and t["check"] in auto_metrics["critical_unresolved"]) or (t["expected"] == "clear" and seen[eid]["assisted"].get(t["check"], {}).get("automatic", {}).get("outcome") != "clear")) for t in gt)
        both_final_ok = all(v["fp"] == 0 and v["fn"] == 0 and not v["critical_unresolved"] and v["eligible_coverage"] == 1 for v in final.values())
        repeat_ok = not e["repeat"] or (a["office"]["mapping"] <= 600 and a["office"]["mapping"] <= .2*b["office_person_seconds"] and a["seller_customization"] == 0)
        rows.append({"episode": eid, "project": e["project"], "repeat": e["repeat"], "completed": completed,
                     "complete_catalog": complete_catalog, "automatic": auto_metrics, "final": final,
                     "required_roles": len(required_groups), "automatically_covered_roles": groups_covered,
                     "all_required_role_coverage": ratio(groups_covered, len(required_groups)),
                     "effort": timings[eid], "office_effort_reduction": reduction,
                     "automatic_gate": auto_ok and not critical_eligible_miss, "final_gate": both_final_ok, "repeat_gate": repeat_ok})
    effects = [r["office_effort_reduction"] for r in rows if r["office_effort_reduction"] is not None]
    projects = {r["project"] for r in rows}
    repeated_projects = {r["project"] for r in rows if r["repeat"] and r["completed"]}
    coverage = ratio(numerator, denominator)
    candidate = (len(rows) >= 4 and len(projects) >= 2 and len(repeated_projects) >= 2 and len(fact_ids) >= 20 and
                 coverage is not None and coverage >= .8 and len(effects) == len(rows) and median(effects) >= .5 and
                 all(r["completed"] and r["complete_catalog"] and r["automatic_gate"] and r["final_gate"] and r["repeat_gate"] and r["all_required_role_coverage"] >= .8 for r in rows))
    return {"schema": "release-pilot-operator-assessment/v1", "declared_kind": doc["kind"], "episodes": rows,
            "episode_count": len(rows), "project_count": len(projects), "repeat_project_count": len(repeated_projects),
            "required_changed_facts": len(fact_ids), "required_role_instances": denominator, "automatic_covered_required_role_instances": numerator,
            "all_required_role_coverage": coverage, "median_office_effort_reduction": median(effects) if effects else None,
            "seller_person_seconds": sum(r["effort"]["assisted"]["seller_person_seconds"] for r in rows),
            "proposed_thresholds_met_arithmetically": bool(candidate),
            "declared_real_provisional_gate": doc["kind"] == "real_declared" and bool(candidate),
            "independently_authenticated_human_results": False, "commercial_validation": False,
            "warning": "Declared records only; no proof of authorization, independence, human savings, payment, professional approval or deployment readiness."}


def run(manifest, truth, obs, effort_path, output):
    doc, episodes, manifest_sha = manifest_load(manifest)
    gt, truth_sha = load_csv(truth, TRUTH)
    require(truth_sha == doc["truth_sha256"], "Frozen truth SHA does not match manifest")
    catalog = truth_rows(gt, episodes)
    observed, obs_sha = load_csv(obs, OBS)
    seen = observations(observed, catalog)
    events, time_sha = load_csv(effort_path, TIME)
    timings = time_rows(events, episodes)
    report = score(doc, episodes, catalog, seen, timings)
    report["input_sha256"] = {"manifest": manifest_sha, "truth": truth_sha, "observations": obs_sha, "time": time_sha}
    # Never overwrite recordings or prior assessment.
    with output.open("x", encoding="utf-8") as fh:
        json.dump(report, fh, ensure_ascii=False, indent=2)
        fh.write("\n")
    return report


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for arg in ("manifest", "truth", "observations", "time", "output"):
        p.add_argument("--" + arg, type=Path, required=True)
    args = p.parse_args()
    report = run(args.manifest, args.truth, args.observations, args.time, args.output)
    print(json.dumps({k: v for k, v in report.items() if k not in ("episodes", "input_sha256")}, indent=2))


if __name__ == "__main__":
    main()
