"""Compare literal values in explicit, pinned receipt declarations only."""
from app.core import (declared_ifc_native as native, local_agent_jsonrpc as wire,
                      native_draft_receipt_inspection as native_inspect,
                      receipt_inspector, release_closure as closure, release_ledger as ledger)

REQUEST = "cross-artifact-declared-link-request/v1"
REPORT = "cross-artifact-declared-link-witness/v1"
MAX_REQUEST = 128 * 1024
MAX_REPORT = 512 * 1024
MAX_LINKS = 100
LIMITATIONS = (
    "Only exact receipt declarations are compared; neither IFC, Office, archive, model geometry, DXF nor PDF bytes were reopened in this operation.",
    "A raw SHA pin detects a replacement relative to the declared input, not authentication of its author or proof of an independently verified archive.",
    "Literal equality does not establish semantic identity, design intent, alignment, current project applicability, complete impact coverage or professional approval.",
    "Historical Tag, if supplied, is a separate explicit receipt observation; old Office values remain prior declarations, not newly reread originals. No automatic prior/current identity pairing.",
    "Sheet IDs and member hashes are declared by the native receipt; sheet revision is not independently verified. Human review remains required.",
)
FALSE_FLAGS = ("original_sources_reread", "archive_artifacts_reread",
               "drawing_content_reverified", "authorship_authenticated",
               "identity_equivalence_verified", "current_project_revision_verified",
               "impact_scope_complete_verified", "professional_approval",
               "submission_performed", "source_modified")


def require(ok, message):
    if not ok:
        raise ValueError(message)


def exact(obj, keys):
    return isinstance(obj, dict) and set(obj) == set(keys)


def _pin(obj, raw):
    return (exact(obj, ("bytes", "sha256")) and type(obj["bytes"]) is int
            and obj == wire.ident(raw))


def _native(raw):
    r = wire.decode(raw, native.MAX_RECEIPT)
    require(isinstance(r, dict) and r.get("schema") == native.TAG_RECEIPT,
            "Explicit native literal Tag receipt required.")
    native_inspect.inspect(r)
    return r


def _selected(r, choice):
    require(exact(choice, ("source_sha256", "view_id", "sheet_id", "occurrence", "tag"))
            and choice["source_sha256"] == r["source"]["sha256"]
            and isinstance(choice["view_id"], str) and isinstance(choice["sheet_id"], str)
            and native.tag_labels.literal(choice["tag"])
            and exact(choice["occurrence"], native.views.IDENTITY)
            and type(choice["occurrence"]["step_id"]) is int,
            "Explicit source-bound native occurrence, view, sheet and literal Tag required.")
    sheets = [s for s in r["sheets"] if (s["view_id"], s["sheet_id"]) ==
              (choice["view_id"], choice["sheet_id"])]
    require(len(sheets) == 1, "Selected view/sheet does not exist in exact native receipt.")
    s = sheets[0]
    labels = [label for label in s["literal_tag_labels"]
              if wire.canonical(label["occurrence"]) == wire.canonical(choice["occurrence"])
              and label["tag"] == choice["tag"] and label["source_sha256"] == choice["source_sha256"]]
    require(len(labels) == 1, "Exact selected literal Tag occurrence not declared in receipt.")
    return {**choice, "tag_utf8_sha256": labels[0]["tag_utf8_sha256"],
            "receipt_sha256": r["receipt_sha256"], "source": r["source"],
            "archive_declared": r["archive"], "plan_declared": r["plan_raw"],
            "native_member_sha256_declared": s["files"]}


def _key(choice):
    return (choice["source_sha256"], choice["view_id"], choice["sheet_id"],
            choice["occurrence"]["step_id"])


def compare(closure_raw, current_raw, request_raw, prior_raw=None):
    """Return deterministic canonical JSON bytes, never a new artifact verification."""
    try:
        req = wire.decode(request_raw, MAX_REQUEST)
        c = wire.decode(closure_raw, ledger.MAX_JSON)
        n = _native(current_raw)
        p = _native(prior_raw) if prior_raw is not None else None
        require(exact(req, ("schema", "closure_receipt_raw", "current_receipt_raw",
                            "prior_receipt_raw", "links")) and req["schema"] == REQUEST
                and _pin(req["closure_receipt_raw"], closure_raw)
                and _pin(req["current_receipt_raw"], current_raw)
                and ((prior_raw is None and req["prior_receipt_raw"] is None) or
                     (prior_raw is not None and _pin(req["prior_receipt_raw"], prior_raw))),
                "Request must pin exact raw closure/current/optional historical receipts.")
        require(not p or (wire.ident(prior_raw) != wire.ident(current_raw)
                          and p["source"]["sha256"] != n["source"]["sha256"]),
                "Prior native receipt must represent distinct exact IFC bytes.")
        require(isinstance(c, dict), "Closure receipt object required.")
        receipt_inspector.closure_receipt(c)
        changes = {(x["id"], x["field"]): x for x in c["contract"]["changes"]}
        before = {(x["canonical_id"], x["field"], x["role"]): x for x in c["preview"]["coverage"]}
        after = {(x["canonical_id"], x["field"], x["role"]): x for x in c["verification"]["coverage"]}
        links = req["links"]
        require(isinstance(links, list) and 1 <= len(links) <= MAX_LINKS,
                "Declare 1–100 exact cross-artifact links.")
        seen, selected, historical, rows = set(), set(), set(), []
        for link in links:
            require(exact(link, ("canonical_id", "field", "unit", "current", "prior", "declaration_reference"))
                    and closure.token(link["canonical_id"]) and closure.token(link["field"])
                    and link["unit"] == "texto"
                    and closure.safe_text(link["declaration_reference"], 250),
                    "Literal text contract key and explicit relationship declaration required.")
            key = link["canonical_id"], link["field"]
            change = changes.get(key)
            require(change and key not in seen and change["unit"] == "texto",
                    "Unknown, duplicate or non-text closure change.")
            selected_current = _selected(n, link["current"])
            require(_key(selected_current) not in selected and change["new"] == selected_current["tag"],
                    "Duplicate selected label or exact new literal differs from current Tag.")
            selected.add(_key(selected_current))
            selected_prior = None
            if link["prior"] is not None:
                require(p is not None, "Prior literal requires explicitly pinned historical receipt.")
                selected_prior = _selected(p, link["prior"])
                require(_key(selected_prior) not in historical and change["old"] == selected_prior["tag"],
                        "Duplicate prior label or exact old literal differs from historical Tag.")
                historical.add(_key(selected_prior))
            seen.add(key)
            roles = []
            for role in sorted(change["required_roles"]):
                a, b = before[(*key, role)], after[(*key, role)]
                require(b["observed"] == change["new"] and b["observed_unit"] == "texto"
                        and b["status"] == "already_current" and b["sha256"] == c["outputs"][b["file"]]["sha256"],
                        "Required role does not declare exact final literal and output SHA.")
                roles.append({"role": role, "file": b["file"], "output_declared": c["outputs"][b["file"]],
                              "native_reference_declared": ledger.role_reference(b),
                              "prior_observed_declared": a["observed"], "prior_status_declared": a["status"],
                              "prior_input_sha256_declared": a["sha256"], "current_observed_declared": b["observed"],
                              "unit": b["observed_unit"], "verification_row_sha256": closure.digest(b)})
            rows.append({"change": change, "declaration_reference": link["declaration_reference"],
                         "current": selected_current, "prior": selected_prior, "required_roles": roles,
                         "literal_status": "prior_and_current_receipt_literals_match" if selected_prior
                         else "current_receipt_literals_match_prior_not_compared"})
        require(p is None or bool(historical), "Historical receipt supplied but no explicit historical link.")
        report = {"schema": REPORT, "status": "receipt_declarations_consistent_human_review_required",
                  "request_raw": wire.ident(request_raw), "closure_receipt_raw": wire.ident(closure_raw),
                  "current_receipt_raw": wire.ident(current_raw), "prior_receipt_raw": req["prior_receipt_raw"],
                  "closure_receipt_sha256": c["receipt_sha256"], "contract_sha256": closure.digest(c["contract"]),
                  "rows": rows, "counts": {"links": len(rows), "contract_changes": len(changes),
                                           "unlinked_contract_changes": len(changes)-len(rows),
                                           "prior_links": len(historical),
                                           "required_role_literal_declarations": sum(len(x["required_roles"]) for x in rows)},
                  "limitations": list(LIMITATIONS), **{k: False for k in FALSE_FLAGS}}
        report["report_sha256"] = closure.digest(report)
        raw = wire.canonical(report)
        require(len(raw) <= MAX_REPORT, "Report exceeds local cap.")
        return raw
    except (TypeError, KeyError, AttributeError, IndexError, OverflowError, RecursionError, UnicodeError) as exc:
        raise ValueError("Invalid bounded receipt or link declaration.") from exc
