"""Distinct, explicitly chosen historical/current review package.

Not a current native archive or reissue. Exact original typed bundles,
original archive bytes and their independent receipts are required each run.
"""
import io
import stat
import struct
import zipfile
import collections

from app.core import mixed_plan_revision as revision, declared_ifc_native as native
from app.core import drawing_production_work_order as work, release_ledger
from app.core.declared_ifc_native_verify_worker import archive_members
from app.core.issue_assembly import MAX_CENTRAL_DIRECTORY

REQUEST="mixed-native-historical-current-review-request/v1"
PLAN="mixed-native-historical-current-review-plan/v1"
PACKAGE="mixed-native-historical-current-review-package/v1"
RECEIPT="mixed-native-historical-current-review-receipt/v1"
MAX_REQUEST=32*1024
MAX_PLAN=512*1024
MAX_MANIFEST=768*1024
MAX_PACKAGE=native.MAX_ARCHIVE
MAX_INPUT=revision.MAX_TOTAL+2*(native.MAX_ARCHIVE+native.MAX_RECEIPT)+MAX_REQUEST
MANIFEST="review-manifest.json"
ORIGINS=("CURRENT","HISTORICAL")
LIMITATIONS=[
    "Distinct selected-artifact review package, not current typed native archive, direct IFC reissue, current issue, delivery or submission.",
    "Both original typed source bundles and archives independently verified; supplied receipts must match exactly. Explicit complete view pairing and origin choice for each pair; no automatic reuse, change scope, retirement or omission.",
    "Historical reference only for strict comparable selected emitted endpoint, literal label, presentation and complete ordered context evidence. This is not full sheet/model, excluded geometry, pixel/plot or engineering equivalence.",
    "Each archived DXF/PDF pair is copied byte-for-byte from its separately verified archive and labeled CURRENT or HISTORICAL with its actual source, plan, archive and receipt pins. Historical bytes are not current-source bytes and are never relabeled.",
    "No source bytes are included in this review package. Exact supplied originals are required for independent replay. Self-digests do not authenticate a signer, project, source truth or current legal status.",
    "No approval, inferred geometry, alignment, source substitution, professional issue or technical safety determination. Human documentary review required.",
]
require=work.require
proof_id=native.proposal_id


def _bundle(b):
    fields=(*revision.CAPS,"source_name","template_name","archive","receipt")
    require(work.exact(b,fields) and all(isinstance(b[k],bytes) and 0<len(b[k])<=cap for k,cap in
              {**revision.CAPS,"archive":native.MAX_ARCHIVE,"receipt":native.MAX_RECEIPT}.items()),
            "Exact typed bundle, archive and original receipt required within bounds.")
    return {k:b[k] for k in (*revision.CAPS,"source_name","template_name")}


def _inputs(prior,current,pairing_raw,request_raw):
    a,b=_bundle(prior),_bundle(current)
    require(isinstance(pairing_raw,bytes) and 0<len(pairing_raw)<=revision.MAX_PAIRING
            and isinstance(request_raw,bytes) and 0<len(request_raw)<=MAX_REQUEST
            and sum(len(x[k]) for x in (prior,current) for k in (*revision.CAPS,"archive","receipt"))+len(pairing_raw)+len(request_raw)<=MAX_INPUT
            and sum(len(x[k]) for x in (a,b) for k in revision.CAPS)+len(pairing_raw)<=revision.MAX_TOTAL,
            "Combined review inputs outside bounds.")
    req=work.decode(request_raw,MAX_REQUEST)
    pins={"pairing_raw":work.ident(pairing_raw),"prior_archive_raw":work.ident(prior["archive"]),
          "prior_receipt_raw":work.ident(prior["receipt"]),"current_archive_raw":work.ident(current["archive"]),
          "current_receipt_raw":work.ident(current["receipt"])}
    require(work.exact(req,("schema",*pins,"decisions")) and req["schema"]==REQUEST
            and all(work.canonical(req[k])==work.canonical(v) for k,v in pins.items()),
            "Review choices not bound to exact pairing, both archives and receipts.")
    pairing=revision.pairing_inputs(pairing_raw)
    p,q=revision.bundle_inputs(a),revision.bundle_inputs(b)
    require(pairing["prior_plan"]==work.ident(a["plan"]) and pairing["current_plan"]==work.ident(b["plan"]),
            "Pairing does not bind exact native plans.")
    pairs=pairing["view_pairs"];decisions=req["decisions"]
    require(isinstance(decisions,list) and len(decisions)==len(pairs)
            and {v["prior_view_id"] for v in pairs}=={s["view_id"] for s in p["sheets"]}
            and {v["current_view_id"] for v in pairs}=={s["view_id"] for s in q["sheets"]},
            "All prior/current views must have an explicit one-to-one pairing and origin choice; no implicit retirement or omission.")
    for d,v in zip(decisions,pairs):
        require(work.exact(d,("prior_view_id","current_view_id","origin")) and d["origin"] in ORIGINS
                and d["prior_view_id"]==v["prior_view_id"] and d["current_view_id"]==v["current_view_id"],
                "Every ordered pair requires an explicit CURRENT or HISTORICAL choice.")
    return a,b,p,q,req


def _verify_bundle(b,p):
    raw=native.verify(b["source_name"],b["source"],b["inventory"],b["declaration"],b["template"],b["recipe"],
                      b["plan"],p["confirmation_sha256"],b["archive"])
    require(raw==b["receipt"],"Supplied native receipt does not reproduce exact source and actual archive.")
    receipt=work.decode(raw,native.MAX_RECEIPT)
    require(receipt["source_plan_reproduced"] is True and receipt["source_tagged_endpoints_rechecked"] is True
            and receipt["native_artifacts_semantically_rechecked"] is True
            and receipt["professional_approval"] is False and receipt["submission_performed"] is False,
            "Native receipt does not reproduce bounded documentary evidence.")
    pins={"source":p["source"],"plan_raw":work.ident(b["plan"]),"archive_raw":work.ident(b["archive"]),
          "receipt_raw":work.ident(raw),"receipt_sha256":receipt["receipt_sha256"],
          "inventory_raw":work.ident(b["inventory"]),"declaration_raw":work.ident(b["declaration"]),
          "recipe_raw":work.ident(b["recipe"]),"native_template":p["native_template"],
          "manifest_sha256":receipt["manifest_sha256"],"source_plan_and_native_artifacts_reverified":True}
    return receipt,pins


def _primary_reasons(row):
    reasons=[]
    if row["scope_status"]!="explicit_scope_comparable_for_selected_endpoints" or row["selected_comparison_performed"] is not True:
        reasons.append("selected_scope_not_comparable")
    selected=row["selected_rows"]
    if not selected or any(r["status"]!="same_observed_selected_endpoints"
                           or r["endpoint_comparison_performed"] is not True
                           or r.get("prior",{}).get("result")!="emitted"
                           or r.get("current",{}).get("result")!="emitted" for r in selected):
        reasons.append("selected_endpoints_not_all_emitted_and_equal")
    label_rows=[r["label_observation"] for r in selected if "label_observation" in r]
    if len(label_rows)!=row["prior_label_count"] or len(label_rows)!=row["current_label_count"] or any(
            l["status"]!="same_observed_label_evidence" for l in label_rows):
        reasons.append("literal_label_evidence_not_equal")
    if row["presentation"]["changed_components"] or row["presentation"]["sheet_metadata_changed_fields"] or row["presentation"]["native_component_changed_fields"]:
        reasons.append("presentation_or_sheet_metadata_not_equal")
    ctx=row["context_comparison"]
    if (ctx["status"]!="same_declared_context_pairing_order" or ctx["prior_unpaired_context_view_ids"]
            or ctx["current_unpaired_context_view_ids"] or ctx["any_paired_context_scope_abstained"]):
        reasons.append("ordered_context_pairing_not_equal")
    return reasons


def _historical_reasons(row,by_prior):
    reasons=_primary_reasons(row)
    # Conservative recursive context closure; no hidden graph traversal of
    # source geometry. Cycle or missing/unequal context is never eligible.
    def check_context(node,ancestors):
        for child in node["prior_context_view_ids"]:
            if child in ancestors:return "context_cycle_not_supported"
            other=by_prior.get(child)
            if other is None or _primary_reasons(other):return "context_dependency_not_equal"
            inner=check_context(other,ancestors|{child})
            if inner:return inner
        return None
    ctx=check_context(row,{row["prior_view_id"]})
    if ctx:reasons.append(ctx)
    return reasons


def _copy_members(bundle,p,receipt,pins,decisions,origin):
    """Strict readback of already independently verified source archive."""
    chosen=[d for d in decisions if d["planned_origin"]==origin]
    if not chosen:return {}
    view_key="current_view_id" if origin=="CURRENT" else "prior_view_id"
    sheet_by_id={s["view_id"]:s for s in p["sheets"]}
    receipt_by_id={s["view_id"]:s for s in receipt["sheets"]}
    files=archive_members(bundle["archive"],p)
    extracted={}
    for d in chosen:
        v=d[view_key];sheet=sheet_by_id[v];r=receipt_by_id[v]
        require(set(sheet["paths"])==set(r["files"]) and len(sheet["paths"])==2 and len(r["files"])==2,
                "Native sheet/receipt member inventory changed.")
        for path in sheet["paths"]:
            name=origin.lower()+"/"+path
            raw=files[path];require(sha(raw)==r["files"][path] and name not in extracted,"Native member provenance changed.")
            item={"name":name,"origin":origin,"original_member_path":path,**work.ident(raw),
                  "source":pins["source"],"plan_raw":pins["plan_raw"],"receipt_raw":pins["receipt_raw"],
                  "receipt_sha256":pins["receipt_sha256"],"archive_raw":pins["archive_raw"]}
            d["members"].append(item);extracted[name]=raw
        d["sheet_id"]=sheet["sheet_metadata"]["sheet_id"]
        d["sheet_revision"]=sheet["sheet_metadata"]["revision"]
    return extracted


def sha(raw):
    return native.sha(raw)


def _prepare(prior,current,pairing_raw,request_raw):
    a,b,p,q,req=_inputs(prior,current,pairing_raw,request_raw)
    # Reproduce both supplied independent receipts, not merely their hashes.
    ar,ap=_verify_bundle(prior,p);br,bp=_verify_bundle(current,q)
    comparison_raw=revision.compare(a,b,pairing_raw);comparison=work.decode(comparison_raw,revision.MAX_REPORT)
    require(comparison["counts"]["unpaired_prior_views"]==comparison["counts"]["unpaired_current_views"]==0,
            "Review pairing must cover both complete view registers.")
    by_prior={row["prior_view_id"]:row for row in comparison["view_pairs"]}
    rows=[]
    for choice in req["decisions"]:
        row=by_prior[choice["prior_view_id"]];reasons=_historical_reasons(row,by_prior)
        allowed=choice["origin"]=="CURRENT" or not reasons
        rows.append({**choice,"choice_compatible":allowed,"planned_origin":choice["origin"] if allowed else None,
                     "historical_reference_eligible":not reasons,"historical_abstention_reasons":reasons,
                     "scope_status":row["scope_status"],"scope_abstention_reasons":row["scope_abstention_reasons"],
                     "selected_status_counts":row["selected_status_counts"],
                     "presentation_changed_components":row["presentation"]["changed_components"],
                     "prior_context_view_ids":row["prior_context_view_ids"],"current_context_view_ids":row["current_context_view_ids"],
                     "context_pairing_status":row["context_comparison"]["status"],
                     "members":[],"sheet_id":None,"sheet_revision":None})
    blocked=any(not x["choice_compatible"] for x in rows)
    # Reject the entire requested package on any incompatible historical choice.
    # A blocked preview may explain eligibility, but returns no copy set.
    members={}
    if blocked:
        for row in rows:row["planned_origin"]=None
    else:
        members.update(_copy_members(prior,p,ar,ap,rows,"HISTORICAL"))
        members.update(_copy_members(current,q,br,bp,rows,"CURRENT"))
        require(len(members)==2*len(rows) and sum(map(len,members.values()))<MAX_PACKAGE,"Review pair copy set exceeds total stored archive cap.")
    counts={"view_pairs":len(rows),"requested_current":sum(r["origin"]=="CURRENT" for r in rows),
            "requested_historical":sum(r["origin"]=="HISTORICAL" for r in rows),
            "blocked_historical_choices":sum(not r["choice_compatible"] for r in rows),
            "planned_members":len(members)}
    plan={"schema":PLAN,"status":"blocked" if blocked else "ready_for_exact_review_package_confirmation",
          "request_raw":work.ident(request_raw),"pairing_raw":work.ident(pairing_raw),
          "comparison_raw":work.ident(comparison_raw),"comparison_report_sha256":comparison["report_sha256"],
          "origin_bundles":{"HISTORICAL":ap,"CURRENT":bp},"decisions":rows,"counts":counts,
          "current_issue":False,"native_reissue_supported":False,"professional_approval":False,
          "authorship_authenticated":False,"alignment_verified":False,"geometry_outside_selection_compared":False,
          "source_replaced":False,"retirement_performed":False,"submission_performed":False,"limitations":LIMITATIONS}
    plan["confirmation_sha256"]=proof_id(plan)
    raw=work.canonical(plan);require(len(raw)<=MAX_PLAN,"Review plan outside cap.")
    return raw,plan,members


def plan(prior,current,pairing_raw,request_raw):
    """Read-only exact review choices; never generates archive or drawings."""
    return _prepare(prior,current,pairing_raw,request_raw)[0]


def _confirmed(prior,current,pairing_raw,request_raw,plan_raw,confirmation):
    p=work.decode(plan_raw,MAX_PLAN)
    require(isinstance(p,dict) and p.get("schema")==PLAN and p.get("status")=="ready_for_exact_review_package_confirmation"
            and work.digest(confirmation) and p.get("confirmation_sha256")==confirmation
            and confirmation==proof_id({k:v for k,v in p.items() if k!="confirmation_sha256"})
            and work.canonical(p)==plan_raw,"Exact unblocked review plan and explicit confirmation required.")
    reproduced,expected,members=_prepare(prior,current,pairing_raw,request_raw)
    require(plan_raw==reproduced,"Confirmed review plan no longer matches exact original inputs and decisions.")
    return expected,members


def _manifest(p,plan_raw):
    m={"schema":PACKAGE,"status":"historical_current_documentary_review_required","plan_raw":work.ident(plan_raw),
       "review_plan":p,"historical_bytes_are_current_source":False,"all_current_native_issue":False,
       "professional_approval":False,"submission_performed":False,"limitations":LIMITATIONS}
    m["manifest_sha256"]=proof_id(m)
    raw=work.canonical(m);require(len(raw)<=MAX_MANIFEST,"Review manifest outside cap.")
    return raw


def _expected_parts(p,plan_raw,members):
    ordered={MANIFEST:_manifest(p,plan_raw)}
    for row in p["decisions"]:
        for member in row["members"]:
            name=member["name"];raw=members[name]
            require(name not in ordered and work.ident(raw)=={"bytes":member["bytes"],"sha256":member["sha256"]},
                    "Original selected member pin changed.")
            ordered[name]=raw
    require(set(ordered)=={MANIFEST,*members} and sum(map(len,ordered.values()))<MAX_PACKAGE,"Review package exceeds cap.")
    return ordered


def _read_exact(raw,expected):
    """Strict bounded stored ZIP with contiguous original local records."""
    require(isinstance(raw,bytes) and 22<len(raw)<=MAX_PACKAGE and raw[:4]==b"PK\x03\x04","Review ZIP outside cap.")
    end=len(raw)-22
    require(raw[end:end+4]==b"PK\x05\x06","Review ZIP framing invalid.")
    disk,first,n,total,size,offset,comment=struct.unpack_from("<4H2LH",raw,end+4)
    require(disk==first==comment==0 and n==total==len(expected) and 3<=n<=2*native.views.MAX_VIEWS+1
            and 0<size<=MAX_CENTRAL_DIRECTORY and offset+size==end,"Review ZIP directory invalid.")
    try:
        with zipfile.ZipFile(io.BytesIO(raw)) as z:
            infos=z.infolist()
            require(tuple(x.filename for x in infos)==tuple(expected) and sum(x.file_size for x in infos)<MAX_PACKAGE,"Review ZIP member inventory differs.")
            cursor=0
            for x in infos:
                require(x.filename==x.orig_filename and x.flag_bits==0 and not x.extra and not x.comment
                        and not x.is_dir() and stat.S_IFMT(x.external_attr>>16)==stat.S_IFREG
                        and x.compress_type==zipfile.ZIP_STORED and 0<len(expected[x.filename])==x.file_size==x.compress_size,
                        "Review ZIP member framing invalid.")
                value,cursor=release_ledger._exact_closure_member(raw,x,cursor,offset)
                require(value==expected[x.filename],"Review member does not match exact verified original bytes.")
            require(cursor==offset,"Review ZIP contains hidden or absent local records.")
    except (zipfile.BadZipFile,RuntimeError,UnicodeError,OverflowError,struct.error) as exc:
        raise ValueError("Malformed historical/current review ZIP.") from exc


def _pack(expected):
    out=io.BytesIO()
    with zipfile.ZipFile(out,"w",compression=zipfile.ZIP_STORED,allowZip64=False) as z:
        for name,raw in expected.items():
            i=zipfile.ZipInfo(name,date_time=(1980,1,1,0,0,0))
            i.compress_type=zipfile.ZIP_STORED;i.external_attr=0o100600<<16
            z.writestr(i,raw)
    raw=out.getvalue();require(len(raw)<=MAX_PACKAGE,"Review ZIP exceeds cap.")
    return raw


def export(prior,current,pairing_raw,request_raw,plan_raw,confirmation):
    """Copy exact original verified pairs only after explicit plan confirmation."""
    p,members=_confirmed(prior,current,pairing_raw,request_raw,plan_raw,confirmation)
    expected=_expected_parts(p,plan_raw,members)
    raw=_pack(expected);_read_exact(raw,expected)
    return raw


def verify_review(prior,current,pairing_raw,request_raw,plan_raw,confirmation,archive):
    """Independent source/receipt/comparison replay and actual chosen ZIP readback."""
    require(isinstance(archive,bytes) and 22<len(archive)<=MAX_PACKAGE,"Review ZIP outside cap.")
    p,members=_confirmed(prior,current,pairing_raw,request_raw,plan_raw,confirmation)
    expected=_expected_parts(p,plan_raw,members);_read_exact(archive,expected)
    require(archive==_pack(expected),"Review ZIP envelope does not reproduce the exact deterministic writer.")
    report={"schema":RECEIPT,"status":"historical_current_documentary_review_reproduced",
            "archive_raw":work.ident(archive),"plan_raw":work.ident(plan_raw),
            "manifest_raw":work.ident(expected[MANIFEST]),"comparison_raw":p["comparison_raw"],
            "origin_bundles":p["origin_bundles"],"counts":p["counts"],"both_original_bundles_reverified":True,
            "selected_package_member_bytes_reverified":True,"exact_review_archive_bytes_reproduced":True,
            "members":[m for d in p["decisions"] for m in d["members"]],
            "historical_bytes_are_current_source":False,"current_issue":False,"native_reissue_supported":False,
            "professional_approval":False,"authorship_authenticated":False,"alignment_verified":False,
            "geometry_outside_selection_compared":False,"source_replaced":False,"retirement_performed":False,
            "submission_performed":False,"limitations":LIMITATIONS}
    report["receipt_sha256"]=proof_id(report)
    raw=work.canonical(report);require(len(raw)<=MAX_PLAN,"Review verification receipt outside cap.")
    return raw
