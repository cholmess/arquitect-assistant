"""Read-only, bounded literal checks outside declared CSV target cells.

This is an advisory view, intentionally NOT part of the closure report/hash,
confirmation, ZIP receipt or verification. No cell is edited or inferred.
"""
import json
import re

from app.core import release_closure as closure

MAX_CELL_CHECKS = 100_000
MAX_CHARACTERS_CHECKED = 4 * 1024 * 1024
MAX_EXAMPLES = 24


def _pattern(old):
    # Unicode word boundaries PLUS connected ID/decimal boundaries. Exact
    # spelling only: no number parsing, decimal normalization or unit conversion.
    # A numeric prefix/suffix can also occur in a multi-token literal ("10 kW").
    numeric_start = re.match(r"-?\d", old) is not None
    numeric_end = re.search(r"\d$", old) is not None
    before = r"(?<![\w.,+\-/])" if numeric_start else r"(?<!\w)(?<!\w[./:\-])"
    after = r"(?!\w|[.,]\d|[+\-/])" if numeric_end else r"(?!\w|[./:\-]\w)"
    return re.compile(before + re.escape(old) + after)


def inspect(report, tables):
    """Inspect remaining cells of CSV files with a resolved declared target.

    Same-record cells are searched first to make the small evidence budget
    useful. Other records can be entirely unrelated; every match is a possible
    mention only. Results identify a cell and change, never expose its content.
    """
    csv_entries = [r for r in report["coverage"] if r.get("file", "").lower().endswith(".csv")]
    eligible = [r for r in csv_entries if r["status"] in ("proposed", "already_current")]
    # Every explicitly located target cell is already covered by the exact
    # closure review, even when blocked; don't double-count it as a residual.
    targets = {(r["file"], r["record"], r["column"]) for r in csv_entries
               if "record" in r and "column" in r}
    patterns = {r["old"]: _pattern(r["old"]) for r in eligible}
    examples = []
    cells = characters = observed = 0
    budget_exhausted = False
    for same_record in (True, False):
        if budget_exhausted:
            break
        for entry in eligible:
            name = entry["file"]
            rows = tables[name][1]
            target_record = entry["record"]
            old = entry["old"]
            indices = (target_record - 1,) if same_record else range(1, len(rows))
            for i in indices:
                if not same_record and i + 1 == target_record:
                    continue
                for j, value in enumerate(rows[i]):
                    column = rows[0][j]
                    if (name, i + 1, column) in targets:
                        continue
                    if cells >= MAX_CELL_CHECKS or characters + len(value) > MAX_CHARACTERS_CHECKED:
                        budget_exhausted = True
                        break
                    cells += 1
                    characters += len(value)
                    exact = value == old
                    if exact or patterns[old].search(value) is not None:
                        observed += 1
                        if len(examples) < MAX_EXAMPLES:
                            examples.append({
                                "file": name, "canonical_id": entry["canonical_id"], "field": entry["field"],
                                "old": old, "record": i + 1, "column": column, "column_index": j + 1,
                                "same_record": same_record, "match_type": "whole_cell" if exact else "bounded_text",
                            })
                if budget_exhausted:
                    break
            if budget_exhausted:
                break
    eligible_count = len(eligible)
    skipped_csv = len(csv_entries) - eligible_count
    status = ("partial" if budget_exhausted or skipped_csv else
              "complete" if eligible_count else "not_applicable")
    return {
        "schema": "csv-residual-literal-advisory/v1",
        "preview_sha256": report["preview_sha256"],
        "status": status,
        "eligible_csv_targets": eligible_count,
        "unresolved_csv_targets": skipped_csv,
        "other_or_missing_format_targets": len(report["coverage"]) - len(csv_entries),
        "cell_change_pairs_checked": cells,
        "characters_checked": characters,
        "budget_exhausted": budget_exhausted,
        "matching_cell_change_pairs_observed": observed,
        "examples_truncated": observed > len(examples),
        "examples": examples,
    }


def preview_with_advisory(files, contract, mappings):
    # Reuse the exact validated parse; no second parse and no changes to scan().
    report, tables = closure.scan(files, contract, mappings)
    # The JSON string is the exact report consumed by the approval/config flow.
    # In particular, keep float lexical representations (including DXF values).
    return {"review_json": json.dumps(report, ensure_ascii=False, allow_nan=False, separators=(",", ":")),
            "residual_literal_scan": inspect(report, tables)}
