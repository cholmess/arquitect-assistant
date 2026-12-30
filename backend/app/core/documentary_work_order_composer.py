"""Pure bounded exact work-order composition shared by local CLI/portal.

No filesystem, network, worker calls, native parsing or approval inference.
Caller supplies exact selected bytes; filesystem/transport guards remain
specific to callers.
"""
import re
from app.core import documentary_work_order as op

SELECTION_SCHEMA="documentary-work-order-selection/v1"
PREVIEW_SCHEMA="documentary-work-order-composition-preview/v1"
MAX_CLOSURE_CONFIG=op.MAX_ORDER
MAX_GATE_CONFIG=64*1024
MAX_SELECTION=64*1024


MAX_PREVIEW=1024*1024

def _entry(name,exts,cap):
    # Existing name/extension policy, validated before filesystem operations.
    e={"name":name,"bytes":1,"sha256":"0"*64}
    op._source(e,exts,cap)
    return name,cap


def _declarations(closure_raw,gate_raw,selection_raw):
    c=op.decode(closure_raw,MAX_CLOSURE_CONFIG)
    g=op.decode(gate_raw,MAX_GATE_CONFIG)
    s=op.decode(selection_raw,MAX_SELECTION)
    op.require(op.exact(c,("contract","mappings")),"Se requiere exportación exacta de contrato y mapeos, no un perfil, preview o recibo.")
    op.require(op.exact(s,("schema","work_order_id","purpose","current_authorization","sources","manual_obligations")) and s["schema"]==SELECTION_SCHEMA and op.closure.token(s["work_order_id"]),"Selección de fuentes inválida.")
    a=s["current_authorization"];contract=c["contract"]
    op.require(op.exact(a,("confirmed","approved_by","approval_ref")) and a["confirmed"] is True and isinstance(contract,dict) and contract.get("approved") is True and a["approved_by"]==contract.get("approved_by") and a["approval_ref"]==contract.get("approval_ref"),"Se requiere declaración actual explícita y coincidente del responsable y referencia; no se hereda aprobación del archivo.")
    op.require(s["purpose"] in ("current","synthetic") and isinstance(a["approval_ref"],str),"Declara propósito real actual o ejemplo sintético.")
    # Keep the explicit synthetic label in the actual work order ID. Refuse
    # recognizable demo declaration references in actual mode. This is not
    # a classifier or proof of current authorization/authorship.
    demo_id=s["work_order_id"].upper().startswith("DEMO-")
    demo_ref=a["approval_ref"].upper().startswith("DEMO-")
    demo_actor=isinstance(a["approved_by"],str) and bool(re.search(r"\bDEMO\b",a["approved_by"],re.I))
    op.require((s["purpose"]=="synthetic" and demo_id) or (s["purpose"]=="current" and not demo_id and not demo_ref and not demo_actor),"Separa el ejemplo DEMO de una orden real actual.")
    src=s["sources"]
    op.require(op.exact(src,("closure","sheets","register","bindings","change_sheet_mapping")) and isinstance(src["closure"],list) and 1<=len(src["closure"])<=op.closure.MAX_FILES and isinstance(src["sheets"],list) and 1<=len(src["sheets"])<=12,"Inventario explícito inválido.")
    items=[_entry(n,{"csv","xlsx","docx","dxf"},op.closure.MAX_BYTES) for n in src["closure"]]
    items += [_entry(n,{"pdf","dxf"},op.gate.MAX_FILE) for n in src["sheets"]]
    items += [_entry(src[k],{"csv"},cap) for k,cap in (("register",op.gate.MAX_CSV),("bindings",op.gate.MAX_CSV),("change_sheet_mapping",op.ledger.MAX_MAPPING))]
    manual=s["manual_obligations"]
    op.require(isinstance(manual,list) and len(manual)<=4 and all(op.exact(m,("role","source","declaration_reference","reason")) for m in manual),"Obligaciones nativas manuales inválidas.")
    items += [_entry(m["source"],{"xlsx","docx","dxf"},op.gate.MAX_FILE) for m in manual]
    op.require(len({n.casefold() for n,_ in items})==len(items),"Nombres de fuentes duplicados o ambiguos.")
    return c,g,s,items


def _order(c,g,s,pins):
    src=s["sources"]
    return {"schema":op.SCHEMA,"work_order_id":s["work_order_id"],"contract":c["contract"],"mappings":c["mappings"],"gate_config":g,
        "sources":{"closure":[pins[n] for n in src["closure"]],"sheets":[pins[n] for n in src["sheets"]],
          **{k:pins[src[k]] for k in ("register","bindings","change_sheet_mapping")}},
        "manual_obligations":[{**m,"source":pins[m["source"]]} for m in s["manual_obligations"]]}



def validate_source_sizes(closure_raw,gate_raw,selection_raw,sizes,*,max_total=op.MAX_SOURCE_TOTAL):
    """Preflight all declared sizes before reading original bytes."""
    c,g,s,items=_declarations(closure_raw,gate_raw,selection_raw)
    op.require(type(max_total) is int and 0<max_total<=op.MAX_SOURCE_TOTAL,"Límite agregado de composición inválido.")
    op.require(isinstance(sizes,dict) and set(sizes)=={n for n,_ in items},"Fuentes seleccionadas no coinciden exactamente con declaración.")
    op.require(all(type(sizes[n]) is int and 0<sizes[n]<=cap for n,cap in items) and sum(sizes.values())<=max_total,"Fuentes demasiado grandes o vacías para composición.")
    # Provisional distinct name digests are schema-validation only; never
    # returned in a candidate or accepted as final source pins.
    pins={n:{"name":n,"bytes":sizes[n],"sha256":op.raw_sha(n.encode("ascii"))} for n,_ in items}
    op.order_inputs(op.canonical(_order(c,g,s,pins)))
    return c,g,s,items


def compose_candidate_bytes(closure_raw,gate_raw,selection_raw,files,*,max_total=op.MAX_SOURCE_TOTAL):
    op.require(isinstance(files,dict) and all(isinstance(v,bytes) for v in files.values()),"Fuentes exactas en bytes requeridas.")
    c,g,s,items=validate_source_sizes(closure_raw,gate_raw,selection_raw,{n:len(v) for n,v in files.items()},max_total=max_total)
    pins={n:{"name":n,**op.ident(files[n])} for n,_ in items}
    order=_order(c,g,s,pins);raw=op.canonical(order)
    op.order_inputs(raw) # exact real digests, duplicate bytes, full schema
    # Only existing bounded CSV parsing; no native parsing or worker call.
    # Metadata not yet verified is expected; stale/unbound/missing declared
    # source identities or links are not an acceptable composition.
    links=op._match_links(order,files,None)
    op.require(all(b["reason"]=="sheet_metadata_not_verified" for b in links["blockers"]),"Registro, pares PDF/DXF o vínculos incompletos, duplicados o no coinciden con las fuentes/revisión exactas.")
    preview={"schema":PREVIEW_SCHEMA,"status":"requires_explicit_current_order_confirmation","purpose":s["purpose"],
             "declarations":{"closure_config":op.ident(closure_raw),"gate_config":op.ident(gate_raw),"selection":op.ident(selection_raw)},
             "order":order,"order_raw":op.ident(raw),"mapped_sheet_links":len(links["declared_links"]),
             "native_sources_parsed":False,"worker_executed":False,"professional_approval_verified":False,"derivative_written":False,
             "limitations":["Human-declared authorization and current scope; identity, currentness of external approval and technical completeness are not authenticated.",
                            "Selected bytes pinned only; no native content verification, drawing review, planned literal execution, issue or submission.",
                            "A separate exact runner plan and confirmation are still required. Manual obligations remain blocking."]}
    preview["confirmation_sha256"]=op.digest(preview)
    op.require(len(op.canonical(preview))<=MAX_PREVIEW,"Preview de composición fuera de límites.")
    return raw,preview



def confirm_candidate(preview,confirmation):
    op.require(isinstance(confirmation,str) and confirmation==preview["confirmation_sha256"],"Confirmación de composición ausente, obsoleta o distinta. Revisa de nuevo las declaraciones y fuentes exactas.")
