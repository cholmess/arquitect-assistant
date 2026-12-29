"""Score paired release pilots. Synthetic machine results never establish labor ROI."""
import argparse
import hashlib
import json
import math
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = ROOT / "examples" / "pilot-acceptance"
STAGES = ("setup", "mapping", "qa", "rework", "issues", "release", "reporting")
MODES = ("baseline", "assisted")
LABELS = ("finding", "clear")
OUTCOMES = ("finding", "clear", "deferred")


def require(condition, message):
    if not condition:
        raise ValueError(message)


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def ratio(a, b):
    return a / b if b else None


def unique_index(rows, field):
    result = {}
    for row in rows:
        key = row[field]
        require(isinstance(key, str) and bool(key) and key not in result, f"Duplicate/invalid {field}: {key}")
        result[key] = row
    return result


def quality(truth, observations):
    """Independently labeled checks; absence of an observation is a silent miss,
    while explicitly deferred is a visible gap, not a successful finding."""
    gt = unique_index(truth, "check")
    obs = unique_index(observations, "check")
    for row in truth:
        require(row["expected"] in LABELS and type(row["eligible"]) is bool
                and type(row["critical"]) is bool and bool(row["reference"]), "Invalid truth row")
    for row in observations:
        require(row["outcome"] in OUTCOMES and bool(row["reference"]), "Invalid observation")
    tp = fp = fn = tn = covered = 0
    silent, critical_unresolved, excluded, unexpected = [], [], [], []
    for key, row in gt.items():
        observed = obs.get(key, {}).get("outcome")
        exact_finding = observed == "finding" and (not row.get("finding_type") or row["finding_type"] == obs[key].get("finding_type"))
        if not row["eligible"]:
            excluded.append(key)
        elif observed in ("finding", "clear"):
            covered += 1
        if row["expected"] == "finding" and row["critical"] and not exact_finding:
            critical_unresolved.append(key)
            if observed != "deferred":
                silent.append(key)
        if not row["eligible"]:
            continue
        if row["expected"] == "finding":
            if exact_finding:
                tp += 1
            else:
                fn += 1
                if observed == "finding":
                    fp += 1
        elif observed == "finding":
            fp += 1
        elif observed == "clear":
            tn += 1
    for key, row in obs.items():
        if key not in gt:
            unexpected.append(key)
            if row["outcome"] == "finding":
                fp += 1  # Conservative penalty: out-of-catalog findings require adjudication.
    eligible = sum(x["eligible"] for x in truth)
    return {"checks": len(truth), "eligible": eligible, "eligible_coverage": ratio(covered, eligible),
            "eligibility_share": ratio(eligible, len(truth)), "tp": tp, "fp": fp, "fn": fn, "tn": tn,
            "precision": ratio(tp, tp + fp), "recall": ratio(tp, tp + fn),
            "critical_silent_errors": silent, "critical_unresolved": critical_unresolved,
            "outside_automated_scope": excluded, "unexpected_observations": unexpected,
            "quality_gate_pass": bool(eligible and not silent and not unexpected and fp == 0 and fn == 0
                                      and ratio(covered, eligible) >= .8)}


def machine_observations(directory):
    result = []
    def add(check, outcome, file, detail, finding_type=None):
        result.append({"check": check, "outcome": outcome, "reference": file + ":" + detail, "finding_type": finding_type})
    for scenario, name in (("normal", "closure-preview.json"), ("conflict", "negative-conflicting-boq.json")):
        data = load(directory / name)
        for row in data["proposals"] + data["blockers"]:
            key = f"{scenario}:tabular:{row.get('role','unknown')}"
            add(key, "finding", name, row.get("proposal_id", row.get("reason", "unknown")), "update_required" if "proposal_id" in row else row.get("reason"))
    for scenario, name in (("normal", "metadata-gate.json"), ("bad_metadata", "negative-metadata-gate.json")):
        data = load(directory / name)
        for sheet in data["sheets"]:
            code = sheet["expected"]["sheet_id"]
            for fmt in ("pdf", "dxf"):
                issues = [i["reason"] for i in sheet["issues"] if i["format"] == fmt]
                outcome = "finding" if issues else ("clear" if sheet["evidence"][fmt]["status"] == "observed_fields" else "deferred")
                add(f"{scenario}:metadata:{code}:{fmt}", outcome, name, ",".join(issues) or sheet["evidence"][fmt]["status"], ",".join(sorted(issues)) if issues else None)
    name = "negative-stale-link.json"
    data = load(directory / name)
    for row in data["blockers"]:
        add(f"stale_mapping:{row.get('sheet_id','unknown')}", "finding", name, row["reason"], row["reason"])
    name = "release-ledger.json"
    data = load(directory / name)
    for case in data["cases"]:
        for row in case["sheet_links"]:
            if row["drawing_content_status"] == "not_reviewed":
                add(f"normal:drawing:{row['sheet_id']}", "deferred", name, row["drawing_content_status"])
    require(data["professional_approval"] is False and data["status"] == "human_drawing_review_required",
            "Synthetic fixture must not claim professional approval or drawing completion")
    return result


def effort(doc):
    """Aggregate actual person-seconds, not server runtime or wall-clock time.
    Same-person overlapping intervals are rejected; different roles may parallelize."""
    require(doc["schema"] == "release-pilot-effort/v1" and doc["kind"] in ("synthetic_simulation", "observed_human"), "Invalid effort schema")
    projects = unique_index(doc["projects"], "project")
    require(bool(projects), "No projects")
    result = []
    for project, pair in projects.items():
        require(pair["scope_ref"] and pair["ground_truth_ref"] and pair["baseline_method"], "Project scope/reference/best baseline required")
        totals = {}
        for mode in MODES:
            arm = pair[mode]
            require(type(arm["completed"]) is bool and arm["deliverable_ref"] and arm["observations_ref"], "Missing paired result evidence")
            stages = {stage: 0.0 for stage in STAGES}
            seen = set()
            intervals = {}
            costs = 0.0
            for event in arm["events"]:
                stage, actor, start, end = (event[k] for k in ("stage", "actor", "start_s", "end_s"))
                require(stage in stages and isinstance(actor, str) and actor and type(start) in (int,float)
                        and type(end) in (int,float) and math.isfinite(start) and math.isfinite(end) and 0 <= start <= end
                        and bool(event["reference"]), "Invalid timing event")
                seen.add(stage)
                intervals.setdefault(actor, []).append((start,end))
                stages[stage] += end - start
                hourly = event.get("labor_cost_per_hour")
                if hourly is not None:
                    require(type(hourly) in (int,float) and math.isfinite(hourly) and hourly >= 0, "Invalid hourly rate")
                    if costs is not None:
                        costs += (end-start)*hourly/3600
                else:
                    costs = None
            require(seen == set(STAGES), "Every stage must be explicitly timed, even if zero")
            for actor, entries in intervals.items():
                ordered = sorted(entries)
                require(all(a[1] <= b[0] for a,b in zip(ordered,ordered[1:])), f"Overlapping labor intervals: {actor}")
            recurring = arm.get("allocated_recurring_cost")
            if recurring is not None:
                require(type(recurring) in (int,float) and math.isfinite(recurring) and recurring>=0, "Invalid allocated recurring cost")
            totals[mode] = {"stage_person_seconds": stages, "person_seconds": sum(stages.values()),
                            "labor_cost": costs, "allocated_recurring_cost": recurring,
                            "completed": arm["completed"]}
        b,a = (totals[k] for k in MODES)
        saved = b["person_seconds"]-a["person_seconds"]
        both_complete = b["completed"] and a["completed"]
        costs_available = all(t[k] is not None for t in (a,b) for k in ("labor_cost","allocated_recurring_cost"))
        net_value = (b["labor_cost"]+b["allocated_recurring_cost"]-a["labor_cost"]-a["allocated_recurring_cost"]) if both_complete and costs_available else None
        result.append({"project": project, "baseline_method": pair["baseline_method"], **totals,
                       "person_seconds_saved": saved if both_complete else None,
                       "effort_reduction": ratio(saved,b["person_seconds"]) if both_complete else None,
                       "net_value_after_allocated_recurring_cost": net_value})
    complete = [r for r in result if r["person_seconds_saved"] is not None]
    bsum = sum(r["baseline"]["person_seconds"] for r in complete)
    return {"kind": doc["kind"], "human_results": doc["kind"] == "observed_human",
            "currency": doc.get("currency"), "projects": result, "complete_pairs": len(complete),
            "total_pairs": len(result), "paired_effort_reduction": ratio(sum(r["person_seconds_saved"] for r in complete),bsum),
            "all_pairs_complete": len(complete)==len(result),
            "warning": "Synthetic times are invented only to test arithmetic; never evidence of savings." if doc["kind"]=="synthetic_simulation" else "Human timing is supplied, not independently authenticated; adjudicate same deliverable quality before using savings."}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--demo-output",type=Path,help="Existing output of synthetic retail demo")
    p.add_argument("--run-demo",type=Path,help="Run actual synthetic demo into empty directory")
    p.add_argument("--truth",type=Path,default=EXAMPLES/"synthetic-truth.json")
    p.add_argument("--observations",type=Path,help="Manual observations JSON instead of automatic demo adapter")
    p.add_argument("--effort",type=Path,required=True)
    p.add_argument("--output",type=Path,required=True)
    args=p.parse_args()
    require(sum(x is not None for x in (args.demo_output,args.run_demo,args.observations))==1,"Select one observation source")
    if args.run_demo:
        subprocess.run([sys.executable,str(ROOT/"scripts"/"demo_retail_mep_release.py"),"--output",str(args.run_demo)],check=True)
    folder=args.demo_output or args.run_demo
    truth=load(args.truth)
    timings=load(args.effort)
    if folder:
        require(truth["kind"]=="synthetic" and timings["kind"]=="synthetic_simulation","Synthetic machine demo cannot produce human pilot results")
        observations=machine_observations(folder)
        metrics=quality(truth["checks"],observations)
        paired_quality=None
        observation_sha256=None
    else:
        require(truth["kind"]=="real_independently_labeled" and timings["kind"]=="observed_human",
                "Manual paired capture requires declared independent truth and human effort")
        capture=load(args.observations)
        observations=capture["projects"]
        observation_sha256=digest(args.observations)
        truth_projects=unique_index(truth["projects"],"project")
        capture_projects=unique_index(observations,"project")
        effort_projects=unique_index(timings["projects"],"project")
        require(set(truth_projects)==set(capture_projects)==set(effort_projects),"Truth, arms and effort must cover identical projects")
        paired_quality=[]
        for key,row in truth_projects.items():
            require(row["independent_reviewer_ref"] and row["frozen_scope_ref"]==effort_projects[key]["scope_ref"],"Missing independent reviewer or frozen scope mismatch")
            arms=capture_projects[key]
            # Compare both arms against the identical opportunity catalog.
            baseline=quality(row["checks"],arms["baseline"])
            assisted=quality(row["checks"],arms["assisted"])
            paired_quality.append({"project":key,"baseline":baseline,"assisted":assisted,
                "both_no_critical_unresolved":not baseline["critical_unresolved"] and not assisted["critical_unresolved"]})
        metrics=None
    timing=effort(timings)
    quality_and_timing_gate=bool(paired_quality and timing["all_pairs_complete"] and len(paired_quality)>=2
        and all(x["both_no_critical_unresolved"] and x["baseline"]["quality_gate_pass"] and x["assisted"]["quality_gate_pass"] for x in paired_quality)
        and timing["paired_effort_reduction"] is not None and timing["paired_effort_reduction"]>=.5)
    report={"schema":"release-pilot-assessment/v1","truth_kind":truth["kind"],"truth_sha256":digest(args.truth),
            "effort_sha256":digest(args.effort),"observations_sha256":observation_sha256,"observations":observations,
            "quality":metrics,"paired_quality":paired_quality,"effort":timing,"provisional_quality_and_timing_gate":quality_and_timing_gate,
            "commercial_validation":False,
            "note":"No automatic professional approval, paid-pilot or commercial conclusion. Independently inspect outputs and judge recurrence and willingness to pay."}
    with args.output.open("x",encoding="utf-8") as f:
        json.dump(report,f,ensure_ascii=False,indent=2);f.write("\n")
    print(json.dumps({"quality":metrics,"effort_kind":timing["kind"],"paired_effort_reduction":timing["paired_effort_reduction"],"commercial_validation":False},indent=2))

if __name__=="__main__":
    main()
