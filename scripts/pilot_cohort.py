"""Local, prospective cohort companion to pilot_operator: declarations, not ROI."""
import argparse
from collections import Counter
import hashlib
import json
import math
import os
from pathlib import Path
import stat
from statistics import median
from types import SimpleNamespace

import pilot_operator as op

MODALITIES = ("D", "E", "M", "P")
KINDS = ("real_declared", "synthetic_exercise")
MAX_EPISODES = 100
GOAL = .25


def require(ok, message):
    if not ok:
        raise ValueError(message)


def exact(row, keys, message):
    require(type(row) is dict and set(row) == set(keys.split()), message)


def nullable_ref(value):
    if value is not None:
        op.text(value)
    return value


def tri(value):
    require(value is None or type(value) is bool, "Use true, false or null for a declaration")
    return value


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


class Snapshot:
    """Immutable bounded byte snapshot; reuse existing operator path-read API."""
    def __init__(self, raw):
        require(type(raw) is bytes and 0 < len(raw) <= op.MAX_BYTES, "Missing or oversized input")
        self.raw = raw

    def is_file(self):
        return True

    def stat(self):
        return SimpleNamespace(st_size=len(self.raw))

    def read_bytes(self):
        return self.raw


def read(path):
    # Explicit files only. Nonblocking open prevents named pipes from hanging;
    # refuse links at leaf, and verify stable regular-file metadata after read.
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    try:
        before = os.fstat(fd)
        require(stat.S_ISREG(before.st_mode) and 0 < before.st_size <= op.MAX_BYTES, "Missing or oversized regular input")
        with os.fdopen(fd, "rb", closefd=False) as f:
            raw = f.read(op.MAX_BYTES + 1)
        after = os.fstat(fd)
        signature = lambda s: (s.st_dev, s.st_ino, s.st_size, s.st_mtime_ns, s.st_ctime_ns)
        require(signature(before) == signature(after) and before.st_size == len(raw), "Input changed while reading")
        return Snapshot(raw)
    finally:
        os.close(fd)


def decode(snapshot):
    def bad_constant(_):
        raise ValueError("Nonfinite JSON constant")
    return json.loads(snapshot.raw.decode("utf-8"), object_pairs_hook=op.no_duplicate_keys, parse_constant=bad_constant)


def enrollment(snapshot):
    d = decode(snapshot)
    exact(d, "schema kind enrollment_ref all_consecutive_episodes_declared episodes", "Invalid cohort enrollment")
    require(d["schema"] == "release-pilot-cohort-enrollment/v1" and d["kind"] in KINDS, "Invalid enrollment schema/kind")
    op.text(d["enrollment_ref"]); tri(d["all_consecutive_episodes_declared"])
    require(type(d["episodes"]) is list and 1 <= len(d["episodes"]) <= MAX_EPISODES, "Invalid enrollment count")
    ids, offices, projects, scopes = set(), {}, {}, set()
    for seq, e in enumerate(d["episodes"], 1):
        exact(e, "episode sequence office project authorization_status authorization_ref scope_sha256 baseline_method", "Invalid enrolled episode")
        require(type(e["sequence"]) is int and e["sequence"] == seq, "Sequence must be consecutive and in frozen order")
        eid, office, project = (op.identifier(e[k]) for k in ("episode", "office", "project"))
        require(eid.casefold() not in ids, "Duplicate episode identifier")
        ids.add(eid.casefold())
        require(offices.setdefault(office.casefold(), office) == office, "Ambiguous office identifier")
        require(projects.setdefault(project.casefold(), (project, office)) == (project, office), "Project assigned to inconsistent office or identifier")
        require(e["authorization_status"] in ("declared_authorized", "pending", "denied"), "Invalid authorization status")
        for k in ("authorization_ref", "baseline_method"):
            nullable_ref(e[k])
        if e["scope_sha256"] is not None:
            op.hash_value(e["scope_sha256"])
            require(e["scope_sha256"] not in scopes, "Duplicate frozen episode scope SHA; do not count a replay as another episode")
            scopes.add(e["scope_sha256"])
        if e["authorization_status"] == "declared_authorized":
            require(all(e[k] for k in ("authorization_ref", "scope_sha256", "baseline_method")), "Authorized enrollment requires exact scope and declared baseline/reference")
    return d


def capture(enrolled, follow, snapshots):
    require(set(snapshots) == {"manifest", "truth", "observations", "time"}, "Use all four operator captures together")
    doc, episodes, manifest_sha = op.manifest_load(snapshots["manifest"])
    require(doc["kind"] == enrolled["kind"], "Synthetic and declared-real cohorts cannot be mixed")
    recorded = [e for e, r in zip(enrolled["episodes"], follow["episodes"]) if r["status"] == "recorded"]
    require(list(episodes) == [e["episode"] for e in recorded], "Operator episode inventory/order differs from recorded enrollment")
    for e in recorded:
        c = episodes[e["episode"]]
        require(e["authorization_status"] == "declared_authorized" and all(c[k] == e[k] for k in ("project", "scope_sha256", "baseline_method")), "Operator scope or authorization differs from frozen enrollment")
    gt, truth_sha = op.load_csv(snapshots["truth"], op.TRUTH)
    require(truth_sha == doc["truth_sha256"], "Frozen truth SHA differs from operator manifest")
    catalog = op.truth_rows(gt, episodes)
    obs, obs_sha = op.load_csv(snapshots["observations"], op.OBS); seen = op.observations(obs, catalog)
    times, time_sha = op.load_csv(snapshots["time"], op.TIME); timings = op.time_rows(times, episodes)
    pins = {"manifest": manifest_sha, "truth": truth_sha, "observations": obs_sha, "time": time_sha}
    require(follow["operator_input_sha256"] == pins, "Operator capture hashes differ from follow-up")
    # Re-run the unmodified independent-truth scorer; never consume a claimed report.
    score = op.score(doc, episodes, catalog, seen, timings)
    return {r["episode"]: r for r in score["episodes"]}, catalog, seen, times, pins


def follow_up(snapshot, enrolled, enrollment_sha):
    d = decode(snapshot)
    exact(d, "schema enrollment_sha256 operator_input_sha256 episodes", "Invalid cohort follow-up")
    require(d["schema"] == "release-pilot-cohort-follow-up/v1" and d["enrollment_sha256"] == enrollment_sha, "Follow-up does not bind exact enrollment")
    require(type(d["episodes"]) is list and len(d["episodes"]) == len(enrolled["episodes"]), "Every enrolled episode needs a follow-up row")
    for e, r in zip(enrolled["episodes"], d["episodes"]):
        require(type(r) is dict and r.get("episode") == e["episode"], "Follow-up episode/order mismatch")
        status = r.get("status")
        if status in ("pending", "abandoned"):
            exact(r, "episode status reason_ref", "Pending or abandoned episode must declare reason, not guessed metrics")
            op.text(r["reason_ref"])
        else:
            exact(r, "episode status comparable_scope_declared best_incumbent_declared independent_review_declared full_active_capture_declared permissions_current_declared review_ref artifacts modality", "Invalid recorded follow-up")
            require(status == "recorded" and e["authorization_status"] == "declared_authorized", "Unauthorized/pending episode cannot be recorded")
            for k in ("comparable_scope_declared", "best_incumbent_declared", "independent_review_declared", "full_active_capture_declared", "permissions_current_declared"):
                tri(r[k])
            nullable_ref(r["review_ref"])
            exact(r["artifacts"], "baseline assisted", "Missing paired artifact/timing declaration")
            for a in r["artifacts"].values():
                exact(a, "required_artifacts_reviewed elapsed_wall_seconds machine_wall_seconds", "Invalid artifact/timing declaration")
                count = a["required_artifacts_reviewed"]
                require(count is None or (type(count) is int and 0 <= count <= op.MAX_ROWS), "Invalid artifact count")
                for k in ("elapsed_wall_seconds", "machine_wall_seconds"):
                    n = a[k]
                    require(n is None or (type(n) in (int, float) and 0 <= n <= 31 * 86400 and math.isfinite(n)), "Invalid wall seconds")
                if a["elapsed_wall_seconds"] is not None and a["machine_wall_seconds"] is not None:
                    require(a["machine_wall_seconds"] <= a["elapsed_wall_seconds"], "Machine wall time exceeds episode elapsed wall time")
            require(type(r["modality"]) is list and len(r["modality"]) <= op.MAX_ROWS, "Invalid modality census")
            roles = set()
            for m in r["modality"]:
                exact(m, "role_instance code evidence_ref", "Invalid source-modality row")
                op.identifier(m["role_instance"]); op.text(m["evidence_ref"])
                require(m["role_instance"] not in roles and m["code"] in MODALITIES, "Duplicate role or invalid modality")
                roles.add(m["role_instance"])
    pins = d["operator_input_sha256"]
    if any(r["status"] == "recorded" for r in d["episodes"]):
        exact(pins, "manifest truth observations time", "Missing exact operator input hashes")
        for h in pins.values(): op.hash_value(h)
    else:
        require(pins is None, "No operator capture expected when nothing was recorded")
    return d


def round_time(v):
    return round(v, 3)


def episode_row(e, f, scored, catalog, seen, times):
    row = {"episode": e["episode"], "office": e["office"], "project": e["project"], "sequence": e["sequence"], "status": f["status"], "declared_authorization_status":e["authorization_status"], "authorization_ref":e["authorization_ref"], "scope_sha256":e["scope_sha256"], "baseline_method":e["baseline_method"], "blockers": []}
    if f["status"] != "recorded":
        row.update(blockers=[f["status"]], reason_ref=f["reason_ref"], eligible_for_cohort_aggregate=False,
                   required_role_modalities=None, active_human_seconds=None, wall_seconds=None, quality=None)
        return row
    eid = e["episode"]; s = scored[eid]; gt = catalog[eid]; obs = seen[eid]
    blockers = row["blockers"]
    for key in ("comparable_scope_declared", "best_incumbent_declared", "independent_review_declared", "full_active_capture_declared", "permissions_current_declared"):
        if f[key] is not True: blockers.append(key + "_not_confirmed")
    if not f["review_ref"]: blockers.append("missing_independent_review_ref")
    required = {}
    for t in gt.values():
        if t["required"]: required.setdefault(t["role_instance"], []).append(t)
    actual = {m["role_instance"]: m["code"] for m in f["modality"]}
    require(set(actual) == set(required), "Modality census must cover exactly every frozen required role instance")
    for key, code in actual.items():
        eligible = [x["eligible"] for x in required[key]]
        require(code not in ("D", "E") or all(eligible), "D/E role includes frozen ineligible checks")
        require(code != "P" or not any(eligible), "Permission/original pending cannot be automatically eligible")
    counts = {k: sum(v == k for v in actual.values()) for k in MODALITIES}
    if counts["P"]: blockers.append("required_permission_or_original_pending")
    expected_artifacts = len({t["artifact_id"] for t in gt.values() if t["required"]})
    quality = {"both_final_exact": s["final_gate"], "complete_frozen_catalog": s["complete_catalog"],
               "automatic_false_green_count": 0, "critical_automatic_errors": 0,
               "automatic_deferred_count": 0, "final": s["final"]}
    for check, t in gt.items():
        a = obs["assisted"].get(check, {}).get("automatic")
        if a and a["outcome"] == "deferred":
            quality["automatic_deferred_count"] += 1; continue
        correct = a and a["outcome"] == t["expected"] and (t["expected"] == "clear" or a["finding_type"] == t["finding_type"])
        if not correct:
            if t["expected"] == "finding": quality["automatic_false_green_count"] += 1
            if t["critical"]: quality["critical_automatic_errors"] += 1
    if not s["completed"]: blockers.append("paired_final_deliverables_incomplete")
    if not s["final_gate"] or not s["complete_catalog"]: blockers.append("independent_final_quality_not_exact")
    if quality["automatic_false_green_count"] or quality["critical_automatic_errors"]: blockers.append("automatic_false_green_or_critical_error")
    active, walls = {}, {}
    for arm in op.MODES:
        a = f["artifacts"][arm]
        timing = s["effort"][arm]
        max_end = max(op.seconds(t["end_s"]) for t in times if t["episode"] == eid and t["arm"] == arm)
        if a["required_artifacts_reviewed"] != expected_artifacts: blockers.append(arm + "_required_artifact_count_not_exact")
        if a["elapsed_wall_seconds"] is None or a["machine_wall_seconds"] is None: blockers.append(arm + "_wall_time_unknown")
        if a["elapsed_wall_seconds"] is not None and max_end > a["elapsed_wall_seconds"]: blockers.append(arm + "_elapsed_wall_below_timing_interval")
        active[arm] = {"office_stages": {k: round_time(v) for k, v in timing["office"].items()},
                       "office_total": round_time(timing["office_person_seconds"]),
                       "seller_support": round_time(timing["seller_support"]),
                       "seller_customization": round_time(timing["seller_customization"]),
                       "seller_total": round_time(timing["seller_person_seconds"])}
        walls[arm] = a.copy()
    if active["baseline"]["office_total"] <= 0: blockers.append("baseline_active_time_zero")
    if active["assisted"]["office_total"] <= 0: blockers.append("assisted_active_time_zero_requires_review")
    # Nonzero office/reviewer effort is required, since independent human review
    # is an explicit requirement; zero durations are allowed for individual phases.
    if any(active[a]["office_stages"]["qa"] <= 0 for a in op.MODES): blockers.append("human_review_time_zero_requires_review")
    row.update(required_role_modalities=counts, required_artifacts=expected_artifacts, active_human_seconds=active,
               wall_seconds=walls, quality=quality, declarations={k:f[k] for k in ("comparable_scope_declared", "best_incumbent_declared", "independent_review_declared", "full_active_capture_declared", "permissions_current_declared", "review_ref")}, eligible_for_cohort_aggregate=not blockers)
    return row


def evaluate(enrollment_raw, followup_raw, operator_raw=None):
    """Pure byte-shaped input; no filesystem/network or professional authority claim."""
    e_snap,f_snap=Snapshot(enrollment_raw),Snapshot(followup_raw)
    e=enrollment(e_snap); f=follow_up(f_snap,e,digest(enrollment_raw))
    if f["operator_input_sha256"] is None:
        require(operator_raw is None, "Unexpected capture bytes")
        scored,catalog,seen,times,pins={}, {}, {}, [], None
    else:
        require(type(operator_raw) is dict, "Exact operator capture bytes required")
        scored,catalog,seen,times,pins=capture(e,f,{k:Snapshot(v) for k,v in operator_raw.items()})
    rows=[episode_row(a,b,scored,catalog,seen,times) for a,b in zip(e["episodes"],f["episodes"])]
    blockers=[]
    if e["kind"] != "real_declared": blockers.append("synthetic_excluded_from_real_aggregate")
    if e["all_consecutive_episodes_declared"] is not True: blockers.append("consecutive_enrollment_not_declared")
    if len(rows)<4: blockers.append("fewer_than_four_consecutive_episodes")
    offices=Counter(r["office"] for r in rows)
    if len(offices)<2: blockers.append("fewer_than_two_offices")
    if not all(r["eligible_for_cohort_aggregate"] for r in rows): blockers.append("one_or_more_enrolled_episodes_blocked_or_pending")
    aggregate=None
    if not blockers:
        active=[r["active_human_seconds"] for r in rows]
        # Existing scorer accepts millisecond timestamps. Sum integer ms to avoid
        # floating roundoff deciding the exact 25% arithmetic gate.
        ms=lambda value:round(value*1000)
        b=[ms(a["baseline"]["office_total"]) for a in active]; a=[ms(a["assisted"]["office_total"]) for a in active]
        total_b,total_a=sum(b),sum(a)
        combined_b=total_b+sum(ms(x["baseline"]["seller_total"]) for x in active); combined_a=total_a+sum(ms(x["assisted"]["seller_total"]) for x in active)
        reductions=[(x-y)/x for x,y in zip(b,a)]
        aggregate={"baseline_office_person_seconds":total_b/1000,"assisted_office_person_seconds":total_a/1000,
                   "total_office_person_seconds_saved":(total_b-total_a)/1000,"total_office_effort_reduction_ratio":(total_b-total_a)/total_b,
                   "median_episode_office_person_seconds_saved":median([x-y for x,y in zip(b,a)])/1000,
                   "median_episode_office_effort_reduction_ratio":median(reductions),
                   "per_episode_office_effort_reduction_ratio":dict(zip((r["episode"] for r in rows),reductions)),
                   "baseline_office_plus_seller_person_seconds":combined_b/1000,"assisted_office_plus_seller_person_seconds":combined_a/1000,
                   "office_plus_seller_effort_reduction_ratio":(combined_b-combined_a)/combined_b,
                   "total_elapsed_wall_seconds":{arm:sum(r["wall_seconds"][arm]["elapsed_wall_seconds"] for r in rows) for arm in op.MODES},
                   "total_machine_wall_seconds":{arm:sum(r["wall_seconds"][arm]["machine_wall_seconds"] for r in rows) for arm in op.MODES},
                   "initial_total_effort_goal_ratio":GOAL,"initial_total_office_effort_goal_met_arithmetically":4*(total_b-total_a)>=total_b}
    return {"schema":"release-pilot-cohort-assessment/v1","declared_kind":e["kind"],"status":"aggregate_declared_records_only" if aggregate else "aggregate_withheld",
            "episode_count":len(rows),"office_count":len(offices),"episodes_per_office":dict(offices),"episodes":rows,
            "recorded_modality_totals":{k:sum(r["required_role_modalities"][k] for r in rows if r["required_role_modalities"] is not None) for k in MODALITIES},
            "episodes_without_modality_census":sum(r["required_role_modalities"] is None for r in rows),
            "aggregate":aggregate,"blockers":blockers,"input_sha256":{"enrollment":digest(enrollment_raw),"follow_up":digest(followup_raw),"operator":pins},
            "authorization_authenticated":False,"human_timing_authenticated":False,"commercial_validation":False,"professional_approval":False,
            "limitations":["All authorization, consecutiveness, references, timing, office identity and independent review are operator declarations, not authenticated facts.",
                           "Existing operator scorer independently compares declared frozen truth and final/automatic observations; original source bytes and professional content are not reread here.",
                           "D=native admitted; E=authorized ordinary literal export; M=manual/nonverifiable; P=permission/original pending. These are source modalities, not timing phases.",
                           "Office person-time includes all seven existing stages. Seller support/customization and wall/machine times remain separate; overlapping different people can contribute more than elapsed time.",
                           "All enrolled episodes remain visible. Synthetic, missing, noncomparable or failed-quality cohorts never receive a real aggregate. A measured reduction is not ROI, payment, willingness to pay, renewal, or deployment readiness."]}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for arg in ("enrollment","follow-up","output"): p.add_argument("--"+arg,type=Path,required=True)
    for arg in ("manifest","truth","observations","time"): p.add_argument("--"+arg,type=Path)
    a=p.parse_args(); keys=("manifest","truth","observations","time"); paths={k:getattr(a,k) for k in keys if getattr(a,k) is not None}
    require(not paths or len(paths)==4,"Supply all four operator files or none")
    report=evaluate(read(a.enrollment).raw,read(a.follow_up).raw,{k:read(v).raw for k,v in paths.items()} if paths else None)
    raw=(json.dumps(report,ensure_ascii=False,indent=2,allow_nan=False)+"\n").encode("utf-8")
    # Exclusive private output only; no overwrite or source alteration.
    fd=os.open(a.output,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
    with os.fdopen(fd,"wb") as f: f.write(raw)
    print(json.dumps({"status":report["status"],"episode_count":report["episode_count"],"office_count":report["office_count"],"blockers":report["blockers"],"commercial_validation":False}))


if __name__=="__main__": main()
