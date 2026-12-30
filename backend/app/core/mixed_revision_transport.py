"""Private bounded framing for the explicit local mixed plan comparison."""
import os
from pathlib import Path
import struct
import sys

from app.core import mixed_plan_revision as op, drawing_production_work_order as work
from app.core.ifc_runtime import _capture_worker, IFCWorkerError

KEYS=("source","inventory","declaration","template","recipe","plan")
SIDES=("prior","current")
MAX_META=16*1024
MAX_TOTAL=32*1024*1024  # entire body, not per revision or per original
WALL=240
SCHEMA="local-mixed-revision-inputs/v1"
FLAGS=("geometry_outside_selection_compared","model_unchanged_verified","sheet_bytes_unchanged_verified",
       "rendered_equivalence_verified","alignment_verified","source_replaced","drawing_written","archive_reissue_supported",
       "professional_approval","authorship_authenticated","submission_performed")
require=work.require

class AggregateLimit(ValueError):pass


def pins(raw):
    m=work.decode(raw,MAX_META)
    require(work.exact(m,("schema","prior","current","pairing_raw")) and m["schema"]==SCHEMA
            and work.canonical(m)==raw,"Encuadre de comparación no válido.")
    pairing=m["pairing_raw"]
    require(work.exact(pairing,("bytes","sha256")) and type(pairing["bytes"]) is int
            and 0<pairing["bytes"]<=op.MAX_PAIRING and work.digest(pairing["sha256"]),"Pares exactos requeridos.")
    total=len(raw)+pairing["bytes"]
    for side in SIDES:
        require(work.exact(m[side],KEYS),"Seis originales explícitos por revisión requeridos.")
        for k in KEYS:
            p=work.source_identity(m[side][k],".ifc" if k=="source" else ".dxf" if k=="template" else ".json",op.CAPS[k])
            total+=p["bytes"]
    if total>MAX_TOTAL:raise AggregateLimit("Entradas agregadas superan 32 MiB del portal.")
    return m,total


def check_data(raw,p):
    require(work.ident(raw)=={"bytes":p["bytes"],"sha256":p["sha256"]},"Bytes originales o declaración no coinciden con huella.")


def pairing_check(raw,m):
    check_data(raw,m["pairing_raw"])
    p=op.pairing_inputs(raw)
    require(all(p[k+"_plan"]=={"bytes":m[k]["plan"]["bytes"],"sha256":m[k]["plan"]["sha256"]} for k in SIDES),
            "Pares no vinculados a los dos planes exactos.")
    return p


def unpack(payload):
    require(isinstance(payload,bytes) and 4<len(payload)<=MAX_TOTAL+4,"Carga de comparación fuera de límites.")
    n=struct.unpack(">I",payload[:4])[0];require(0<n<=MAX_META and n+4<len(payload),"Encuadre de comparación inválido.")
    meta=payload[4:4+n];m,total=pins(meta)
    require(total+4==len(payload),"Longitudes de comparación contradictorias.")
    pos=4+n;q=m["pairing_raw"]["bytes"];pairing=payload[pos:pos+q];pos+=q
    pair=pairing_check(pairing,m);bundles=[]
    for side in SIDES:
        d={}
        for k in KEYS:
            p=m[side][k];b=payload[pos:pos+p["bytes"]];pos+=p["bytes"];check_data(b,p);d[k]=b
        d.update(source_name=m[side]["source"]["name"],template_name=m[side]["template"]["name"]);bundles.append(d)
    require(pos==len(payload),"Datos adicionales no admitidos.")
    return bundles,pairing


def _wire_placements(side,report,rows,views,inv):
    # Placement is source-worker evidence, not a new source reread. Exact
    # report structure, identity and complete explicit witness digest can
    # still be checked independently of the returned comparison rows.
    placements={};storeys={}
    for row in rows:
        v=views[row[side+"_view_id"]]["view"];storey=v["storey"];step=storey["step_id"]
        w=row[side+"_scope"]["storey_placement_witness"]
        if w is not None:
            require(work.exact(w,("status","origin_m","upright_xy","rotation_deg","chain")) and w["status"]=="explicit_local_chain"
                    and isinstance(w["origin_m"],list) and len(w["origin_m"])==3
                    and all(op._number(n) for n in w["origin_m"]) and w["origin_m"]==op._origin(inv,storey)
                    and type(w["upright_xy"]) is bool
                    and (op._number(w["rotation_deg"]) and abs(w["rotation_deg"])<=180 if w["upright_xy"] else w["rotation_deg"] is None)
                    and isinstance(w["chain"],list) and 1<=len(w["chain"])<=64
                    and all(work.exact(c,("local_placement_step_id","relative_placement_step_id","location_step_id","ref_direction_step_id","axis_step_id","ifc_default_axes"))
                            and all(type(c[k]) is int and c[k]>0 for k in ("local_placement_step_id","relative_placement_step_id","location_step_id"))
                            and all(c[k] is None or type(c[k]) is int and c[k]>0 for k in ("ref_direction_step_id","axis_step_id"))
                            and type(c["ifc_default_axes"]) is bool for c in w["chain"])
                    and len({c["local_placement_step_id"] for c in w["chain"]})==len(w["chain"]),
                    "Contradictory placement witness.")
        require(step not in placements or (work.canonical(placements[step])==work.canonical(w) and storeys[step]==storey),
                "Different placement evidence for the same source storey.")
        placements[step]=w;storeys[step]=storey
    digest=report[side]["storey_placement_witness_sha256"]
    require(digest is not None or all(w is None for w in placements.values()),"Explicit placement without witness digest.")
    if all(w is not None for w in placements.values()):
        witness={"schema":"mixed-native-storey-placement-witness/v1","source":inv["source"],"ifc_schema":inv["ifc_schema"],
                 "unit_evidence_sha256":op.native.proposal_id(inv["unit_evidence"]),"geometry_evaluated":False,"alignment_verified":False,
                 "storeys":[{**storeys[k],"placement":placements[k]} for k in sorted(placements)]}
        require(op.native.proposal_id(witness)==digest,"Complete explicit placement witness digest changed.")
    # A null placement is an explicit abstention. The underlying unavailable
    # worker status is not kept in this report; do not fabricate it or claim
    # complete witness digest reconstruction in mixed explicit/null cases.
    return placements


def verify_report(raw,m,pair,plans,inventories):
    r=work.decode(raw,op.MAX_REPORT)
    fields=("schema","status","pairing_raw","pairing_declared_same_project_frame_no_transform","prior","current","view_pairs",
            "unpaired_prior_view_ids","unpaired_current_view_ids","counts","current_draft_separate_generation_and_review_required",
            *FLAGS,"limitations","report_sha256")
    require(work.exact(r,fields) and work.canonical(r)==raw and r["schema"]==op.REPORT
            and r["status"]=="explicit_selected_revision_evidence_review_required"
            and r["pairing_raw"]==m["pairing_raw"] and r["pairing_declared_same_project_frame_no_transform"] is True
            and r["current_draft_separate_generation_and_review_required"] is True and all(r[k] is False for k in FLAGS)
            and r["limitations"]==op.LIMITATIONS
            and r["report_sha256"]==op.native.proposal_id({k:v for k,v in r.items() if k!="report_sha256"}),
            "Informe contradictorio con comparación exacta.")
    require(len(plans)==len(inventories)==2,"Both exact plan and inventory inputs required.")
    ids={};pv={};iv={};views={};sheets={}
    for side,plan,inventory in zip(SIDES,plans,inventories):
        check_data(plan,m[side]["plan"]);check_data(inventory,m[side]["inventory"])
        p=work.decode(plan,op.native.MAX_PLAN);entry=r[side]
        expected={k:(m[side][k] if k in ("source","template") else {"bytes":m[side][k]["bytes"],"sha256":m[side][k]["sha256"]}) for k in KEYS}
        expected.update(plan_schema=p["schema"],plan_confirmation_sha256=p["confirmation_sha256"],
                        geometry_proof_sha256=p["geometry_proof"]["proof_sha256"],exact_plan_reproduced=True)
        require(work.exact(entry,(*expected,"storey_placement_witness_sha256"))
                and work.canonical({k:entry[k] for k in expected})==work.canonical(expected)
                and (entry["storey_placement_witness_sha256"] is None or work.digest(entry["storey_placement_witness_sha256"])),
                "Informe no corresponde a originales exactos.")
        inv=work.decode(inventory,op.native.views.MAX_JSON)
        require(inv["schema"]==op.native.views.INVENTORY and work.canonical(inv)==inventory and inv["source"]==p["source"]
                and inv["inventory_sha256"]==op.native.proposal_id({k:v for k,v in inv.items() if k!="inventory_sha256"}),
                "Inventory does not match the independently replayed plan source.")
        pv[side]=p;iv[side]=inv
        views[side]={v["view"]["view_id"]:v for v in p["geometry_proof"]["views"]}
        sheets[side]={s["view_id"]:s for s in p["sheets"]}
        require(len(views[side])==len(p["geometry_proof"]["views"])==len(sheets[side])==len(p["sheets"])
                and set(views[side])==set(sheets[side]),"Ambiguous view keys in pinned plan.")
        ids[side]=set(sheets[side])
    rows=r["view_pairs"];pairs=pair["view_pairs"]
    require(isinstance(rows,list) and len(rows)==len(pairs) and all(
        {k:v[k] for k in ("prior_view_id","current_view_id")}==p and type(v["selected_comparison_performed"]) is bool
        and v["excluded_geometry_compared"] is False and v["context_comparison"]["context_sheet_content_equivalence_verified"] is False
        for p,v in zip(pairs,rows)),"Pares de vistas contradicen selección.")
    placement={side:_wire_placements(side,r,rows,views[side],iv[side]) for side in SIDES}
    pm={x["prior_view_id"]:x["current_view_id"] for x in pairs};reverse={v:k for k,v in pm.items()}
    p0,p1=pv["prior"],pv["current"];i0,i1=iv["prior"],iv["current"]
    idx0,idx1=op._index(i0),op._index(i1)
    expected_rows=[op._compare_pair(p0,p1,i0,i1,views["prior"][a],views["current"][b],sheets["prior"][a],sheets["current"][b],
                        idx0,idx1,placement["prior"],placement["current"]) for a,b in pm.items()]
    by={r["prior_view_id"]:r for r in expected_rows}
    for row in expected_rows:row["context_comparison"]=op._context(row,pm,reverse,by)
    require(work.canonical(rows)==work.canonical(expected_rows),"Compared rows contradict pinned selected plans, units or declarations.")
    for side in SIDES:
        unpaired=sorted(ids[side]-{p[side+"_view_id"] for p in pairs})
        require(r["unpaired_"+side+"_view_ids"]==unpaired,"Vistas sin par contradictorias.")
    n=sum(v["selected_comparison_performed"] for v in rows)
    counts={"paired_views":len(rows),"comparable_selected_scope_pairs":n,"scope_abstained_pairs":len(rows)-n,
            "unpaired_prior_views":len(r["unpaired_prior_view_ids"]),"unpaired_current_views":len(r["unpaired_current_view_ids"])}
    require(work.canonical(counts)==work.canonical(r["counts"]),"Conteos de comparación contradictorios.")
    return raw


def run(meta,pairing,parts,cancel_event,*,wall=WALL):
    require(0<wall<=WALL,"Plazo de comparación no admitido.")
    m,total=pins(meta);p=pairing_check(pairing,m)
    require(len(parts)==12 and total==len(meta)+len(pairing)+sum(map(len,parts)),"Encuadre de comparación contradictorio.")
    for b,pin in zip(parts,[m[s][k] for s in SIDES for k in KEYS]):check_data(b,pin)
    payload=b"".join((struct.pack(">I",len(meta)),meta,pairing,*parts))
    command=[sys.executable,"-E","-s","-B",str(Path(__file__).with_name("mixed_revision_portal_worker.py")),str(os.getpid())]
    try:reply=_capture_worker(command,payload,wall,op.MAX_REPORT+1,cancel_event=cancel_event,graceful_group=True)
    except IFCWorkerError as exc:raise ValueError("Comparación local excedió límites o se interrumpió; usa CLI revisada si corresponde.") from exc
    require(reply[:1]==b"J" and not cancel_event.is_set(),"Comparación local no verificable dentro de límites.")
    return verify_report(bytes(reply[1:]),m,p,[parts[5],parts[11]],[parts[1],parts[7]])
