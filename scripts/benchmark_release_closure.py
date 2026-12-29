"""Synthetic holdout: independent, differently ordered registers and planted failures."""
import csv
import io
import json
import pathlib
import random
import sys
import time
import zipfile

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "backend"))
from app.core.release_closure import preview, export


def render(headers, rows, delimiter=","):
    f = io.StringIO(newline="")
    writer = csv.writer(f, delimiter=delimiter, lineterminator="\r\n")
    writer.writerow(headers)
    writer.writerows(rows)
    return f.getvalue().encode("utf-8")


def run():
    rng = random.Random(20261229)
    ids = [f"FX-{i:03d}" for i in range(250)]
    selected = rng.sample(ids, 30)
    old = "MODEL-A"
    new = "MODEL-B"
    contract = {"approved": True, "approved_by": "Synthetic fixture benchmark", "approval_ref": "HOLDOUT-001",
                "changes": [{"id": k, "field": "model", "old": old, "new": new,
                             "unit": "text", "required_roles": ["schedule", "boq", "spec_register"]}
                            for k in selected]}
    roles = ["schedule", "boq", "spec_register"]
    files, mappings, expected, planted = [], {}, {}, set()
    for r, role in enumerate(roles):
        name = role + ".csv"
        order = rng.sample(ids, len(ids))
        mapping = {k: f"L{r}-{k[3:]}" for k in ids}
        delimiter = ";" if r == 1 else ","
        mappings[name] = {"role": role, "delimiter": delimiter, "id_column": "ID",
                          "aliases": mapping, "fields": {"model": {"value_column": "Model", "unit_column": "Unit"}}}
        rows, post = [], []
        for k in order:
            original = new if k in selected and rng.random() < 0.25 else old
            rows.append([mapping[k], original, "text", f"Keep quoted, comment for {k}"])
            post.append([mapping[k], new if k in selected else original, "text", f"Keep quoted, comment for {k}"])
            if k in selected and original == old:
                planted.add((name, k))
        headers = ["ID", "Model", "Unit", "Unrelated note"]
        files.append((name, render(headers, rows, delimiter)))
        expected[name] = render(headers, post, delimiter)
    start = time.perf_counter()
    report = preview(files, contract, mappings)
    assert not report["blockers"]
    seen = {(p["file"], p["canonical_id"]) for p in report["proposals"]}
    assert seen == planted
    conf = {"preview_sha256": report["preview_sha256"], "approved_proposal_ids": [p["proposal_id"] for p in report["proposals"]]}
    blob = export(files, contract, mappings, conf)
    with zipfile.ZipFile(io.BytesIO(blob)) as z:
        assert all(z.read("copies/" + n) == b for n, b in expected.items())
    clean_ms = (time.perf_counter() - start) * 1000

    # Adversarial changes in independently authored BOQ. Each malformed issue
    # must block the whole export, not just omit an inconvenient row.
    bad_target = mappings["boq.csv"]["aliases"][selected[0]]
    raw = dict(files)["boq.csv"]
    bad_cases = {
        "missing_id": raw.replace(bad_target.encode() + b";", b"MISSING-ID;"),
        "duplicate_id": raw + bad_target.encode() + b";MODEL-A;text;duplicate\r\n",
        "conflicting_value": raw.replace(bad_target.encode() + b";MODEL-A;", bad_target.encode() + b";UNAPPROVED;")
                                 .replace(bad_target.encode() + b";MODEL-B;", bad_target.encode() + b";UNAPPROVED;"),
        "unit_mismatch": raw.replace(bad_target.encode() + b";MODEL-A;text;", bad_target.encode() + b";MODEL-A;kg;")
                            .replace(bad_target.encode() + b";MODEL-B;text;", bad_target.encode() + b";MODEL-B;kg;"),
        "invalid_csv_or_schema": raw + b'BAD;"unterminated',
    }
    blocked = []
    for reason, data in bad_cases.items():
        corrupted = [(n, data if n == "boq.csv" else b) for n, b in files]
        bad = preview(corrupted, contract, mappings)
        assert reason in {b["reason"] for b in bad["blockers"]}, reason
        try:
            export(corrupted, contract, mappings, {"preview_sha256": bad["preview_sha256"], "approved_proposal_ids": [p["proposal_id"] for p in bad["proposals"]]})
        except ValueError:
            blocked.append(reason)
        else:
            raise AssertionError("Export must fail closed")
    result = {"synthetic": True, "rows": len(ids) * len(roles), "required_dependencies": len(selected) * len(roles),
              "planted_stale_cells": len(planted), "true_positive": len(seen & planted),
              "false_positive": len(seen - planted), "false_negative": len(planted - seen),
              "already_current": len(report["coverage"]) - len(seen), "exact_output_copies": len(expected),
              "blocked_adversarial_cases": blocked, "preview_export_elapsed_ms": round(clean_ms, 1)}
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    run()
