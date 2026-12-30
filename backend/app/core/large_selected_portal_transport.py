"""Private binary framing for one explicitly selected large native operation."""
import os
import math
from pathlib import Path
import struct
import sys

from app.core import large_selected_ifc_native as op, drawing_production_work_order as work
from app.core import large_selected_ifc_views as views, large_selected_ifc_selection_transfer as transfer
from app.core.ifc_runtime import IFCWorkerError, _capture_worker
from app.core.large_selected_worker_errors import SelectedOperationFailure, REASONS
from app.core.cad_revision import proposal_id

SCHEMA = "large-selected-local-inputs/v1"
HEADER = "x-large-selected-meta-length"
MAX_META = 16 * 1024
MAX_TOTAL = op.MAX_TOTAL_INPUT  # metadata included, never per file
MAX_TEMPLATE_REPORT = 2 * 1024**2
WALL = 240
BASE = ("source", "inventory", "declaration", "template", "recipe")
PARTS = {
    "inventory": ("source",),
    "selection-transfer": ("prior_inventory", "prior_declaration", "current_inventory", "request"),
    "template-inventory": ("template",),
    "template-preview": ("template", "request"),
    "plan": BASE,
    "execute": (*BASE, "plan"),
    "verify": (*BASE, "plan", "archive"),
}
CAPS = {
    "prior_inventory": (".json", op.MAX_INVENTORY), "current_inventory": (".json", op.MAX_INVENTORY),
    "prior_declaration": (".json", op.MAX_DECLARATION),
    "source": (".ifc", op.MAX_SOURCE), "inventory": (".json", op.MAX_INVENTORY),
    "declaration": (".json", op.MAX_DECLARATION), "template": (".dxf", op.MAX_DXF),
    "recipe": (".json", op.MAX_RECIPE), "plan": (".json", op.MAX_PLAN),
    "archive": (".zip", op.MAX_ARCHIVE), "request": (".json", op.MAX_RECIPE),
}
OUTPUTS = {
    "selection-transfer": transfer.MAX_REPORT, "inventory": op.MAX_INVENTORY, "template-inventory": MAX_TEMPLATE_REPORT,
    "template-preview": MAX_TEMPLATE_REPORT, "plan": op.MAX_PLAN,
    "execute": 4 + op.MAX_RECEIPT + op.MAX_ARCHIVE, "verify": op.MAX_RECEIPT,
}
require = work.require
TRANSFER_TOTAL = 2*op.MAX_INVENTORY + op.MAX_DECLARATION + transfer.MAX_REQUEST + MAX_META
TRANSFER_WALL = 30


def route_total(mode):
    return TRANSFER_TOTAL if mode == "selection-transfer" else MAX_TOTAL


class SizeLimit(ValueError):
    pass


def pins(mode, raw):
    require(mode in PARTS, "Operación local no admitida.")
    m = work.decode(raw, MAX_META)
    confirmation = mode in ("execute", "verify")
    keys = ("schema", "parts", "confirmation_sha256") if confirmation else ("schema", "parts")
    require(work.exact(m, keys) and work.canonical(m) == raw and m["schema"] == SCHEMA
            and work.exact(m["parts"], PARTS[mode]), "Encuadre local no válido.")
    if confirmation:
        require(work.digest(m["confirmation_sha256"]), "Confirmación de plan exacta requerida.")
    total = len(raw)
    for k in PARTS[mode]:
        p = m["parts"][k]
        ext, cap = CAPS[k]
        if mode == "selection-transfer" and k == "request": cap = transfer.MAX_REQUEST
        if isinstance(p, dict) and type(p.get("bytes")) is int and p["bytes"] > cap:
            raise SizeLimit("Parte excede el límite local.")
        if k=="source":
            require(work.exact(p,("name","bytes","sha256")) and op.compiler.valid_name(p["name"])
                    and type(p["bytes"]) is int and 0<p["bytes"]<=cap and work.digest(p["sha256"]),
                    "Identidad IFC local inválida.")
        else:work.source_identity(p, ext, cap)
        total += p["bytes"]
    if total > route_total(mode):
        raise SizeLimit("Entradas agregadas superan el límite local.")
    return m, total


def identity(p):
    return {"bytes": p["bytes"], "sha256": p["sha256"]}


def check_data(raw, p):
    require(isinstance(raw, bytes) and work.ident(raw) == identity(p),
            "Bytes originales no coinciden con huella declarada.")


def unpack(mode, payload):
    require(isinstance(payload, bytes) and 4 < len(payload) <= route_total(mode) + 4,
            "Carga local fuera de límite.")
    n = struct.unpack(">I", payload[:4])[0]
    require(0 < n <= MAX_META and 4+n < len(payload), "Encuadre local incompleto.")
    raw = payload[4:4+n]
    m, total = pins(mode, raw)
    require(total + 4 == len(payload), "Longitudes locales contradictorias.")
    parts = {}
    pos = 4+n
    for k in PARTS[mode]:
        p = m["parts"][k]
        part = payload[pos:pos+p["bytes"]]; pos += p["bytes"]
        check_data(part, p)
        parts[k] = part
    require(pos == len(payload), "Datos adicionales no admitidos.")
    return m, parts


def precheck(mode, m, parts):
    """Bind exact client-declared raw inputs before any geometry or CAD worker."""
    p = m["parts"]
    if mode == "selection-transfer":
        req = work.decode(parts["request"],transfer.MAX_REQUEST)
        require(work.exact(req,("schema","prior_inventory","prior_declaration","current_inventory",
                                "current_storey","confirm_candidate_review_only"))
                and req["schema"]==transfer.REQUEST and req["confirm_candidate_review_only"] is True
                and all(work.canonical(req[k])==work.canonical(identity(p[k])) for k in PARTS[mode][:-1]),
                "Revisión individual de candidatos y entradas exactas requeridas.")
        transfer._storey_ref(req["current_storey"])
    elif mode == "template-preview":
        request = work.decode(parts["request"], CAPS["request"][1])
        require(isinstance(request, dict) and request.get("source_sha256") == p["template"]["sha256"],
                "Vista previa no vinculada a la plantilla exacta.")
    elif mode in ("plan", "execute", "verify"):
        c, _ = op.recipe_inputs(p["source"]["name"], parts["source"], parts["inventory"],
                                parts["declaration"], parts["template"], parts["recipe"])
        require(c["native_template"] == p["template"], "Nombre o bytes de plantilla no coinciden.")
        inv = work.decode(parts["inventory"], op.MAX_INVENTORY)
        require(work.canonical(inv) == parts["inventory"] and inv.get("schema") == views.INVENTORY
                and inv.get("source") == p["source"]
                and inv.get("inventory_sha256") == proposal_id({k:v for k,v in inv.items() if k!="inventory_sha256"}),
                "Inventario no corresponde a la fuente exacta.")
        views.selection(inv, parts["declaration"])
        if mode in ("execute", "verify"):
            _check_plan(parts["plan"],m,parts)
            plan = work.decode(parts["plan"], op.MAX_PLAN)
            require(work.canonical(plan) == parts["plan"] and plan.get("schema") == op.PLAN
                    and plan.get("status") == "ready_for_exact_selected_native_confirmation"
                    and plan.get("source") == p["source"] and plan.get("native_template") == p["template"]
                    and all(plan.get(k+"_raw") == identity(p[k]) for k in ("inventory","declaration","recipe"))
                    and plan.get("confirmation_sha256") == m["confirmation_sha256"] == proposal_id(
                        {k:v for k,v in plan.items() if k!="confirmation_sha256"}),
                    "Plan exacto y confirmación no coinciden con los originales.")


def _split_execute(raw):
    require(4 < len(raw) <= OUTPUTS["execute"], "Salida local fuera de límite.")
    n = struct.unpack(">I", raw[:4])[0]
    require(0 < n <= op.MAX_RECEIPT and 22 < len(raw)-4-n <= op.MAX_ARCHIVE,
            "Recibo o ZIP fuera de límite.")
    return raw[4:4+n],raw[4+n:]


def _bound_receipt(raw, m, parts, archive):
    r = work.decode(raw, op.MAX_RECEIPT)
    p = m["parts"];plan = work.decode(parts["plan"], op.MAX_PLAN)
    header = op._receipt_header(plan, parts["plan"], archive)
    header["source_plan_reproduced"] = True
    require(work.canonical(r) == raw and work.exact(r, (*header,"manifest_sha256","sheet","counts","receipt_sha256"))
            and work.canonical({k:r[k] for k in header}) == work.canonical(header)
            and r["source"] == p["source"] and r["native_template"] == p["template"]
            and r["confirmation_sha256"] == m["confirmation_sha256"]
            and r["receipt_sha256"] == proposal_id({k:v for k,v in r.items() if k!="receipt_sha256"})
            and work.digest(r["manifest_sha256"]), "Recibo no corresponde a la entrada exacta.")
    sh=plan["sheets"][0]; checked=r["sheet"]
    from app.core.native_pdf_vectors import valid_marker
    require(work.exact(checked,("view_id","sheet_id","segments","source_tagged_endpoint_sha256","files","native_pdf_emission"))
            and checked["view_id"]==sh["view_id"] and checked["sheet_id"]==sh["sheet_metadata"]["sheet_id"]
            and type(checked["segments"]) is int and checked["segments"]==sh["segments"]
            and checked["source_tagged_endpoint_sha256"]==sh["source_tagged_endpoint_sha256"]
            and isinstance(checked["files"],dict) and set(checked["files"])==set(sh["paths"])
            and all(work.digest(x) for x in checked["files"].values())
            and valid_marker(checked["native_pdf_emission"],sh["segments"])
            and work.canonical(r["counts"])==work.canonical({"verified_sheets":1,"verified_artifacts":2,
                                                              "source_tagged_segments":sh["segments"]}),
            "Recibo no reproduce la lámina exacta.")
    return r


def _check_plan(raw,m,parts):
    obj=work.decode(raw,op.MAX_PLAN);p=m["parts"]
    recipe,meta=op.recipe_inputs(p["source"]["name"],parts["source"],parts["inventory"],
                                 parts["declaration"],parts["template"],parts["recipe"])
    inv=work.decode(parts["inventory"],op.MAX_INVENTORY)
    declaration,idx,wanted=views.selection(inv,parts["declaration"]);v=declaration["view"]
    keys=("schema","status","recipe_id","recipe_raw","source","inventory_raw","declaration_raw","native_template",
          "paper","scale","native_titleblock","geometry_proof","geometry_proof_raw","sheets","blockers",
          "professional_approval","design_inferred","alignment_verified","drawing_written","limitations","confirmation_sha256")
    require(work.exact(obj,keys) and work.canonical(obj)==raw and obj["schema"]==op.PLAN
            and obj["source"]==p["source"] and obj["native_template"]==p["template"]
            and all(obj[k+"_raw"]==identity(p[k]) for k in ("inventory","declaration","recipe"))
            and all(work.canonical(obj[k])==work.canonical(recipe[k]) for k in ("recipe_id","paper","scale","native_titleblock"))
            and all(obj[k] is False for k in ("professional_approval","design_inferred","alignment_verified","drawing_written"))
            and obj["limitations"]==op.LIMITATIONS and obj["confirmation_sha256"]==proposal_id(
                {k:v for k,v in obj.items() if k!="confirmation_sha256"}),"Plan no corresponde a originales exactos.")
    proof=obj["geometry_proof"]
    keys=("schema","status","source","inventory_raw","inventory_sha256","declaration_raw","frame_declaration","view",
          "source_step_entities","unit_evidence","worker_result_sha256","counts","selected","selected_space_ancestry",
          "unselected","source_inventory_reproduced","geometry_requested_only_selected","drawing_written","professional_approval",
          "design_inferred","alignment_verified","limitations","proof_sha256")
    require(work.exact(proof,keys) and proof["schema"]==views.PLAN and proof["source"]==p["source"]
            and proof["inventory_raw"]==identity(p["inventory"]) and proof["declaration_raw"]==identity(p["declaration"])
            and proof["inventory_sha256"]==inv["inventory_sha256"] and work.canonical(proof["view"])==work.canonical(v)
            and proof["frame_declaration"]==declaration["frame_declaration"]
            and work.canonical(proof["source_step_entities"])==work.canonical(inv["source_step_entities"])
            and work.canonical(proof["unit_evidence"])==work.canonical(inv["unit_evidence"])
            and work.digest(proof["worker_result_sha256"])
            and proof["source_inventory_reproduced"] is True and proof["geometry_requested_only_selected"] is True
            and all(proof[k] is False for k in ("drawing_written","professional_approval","design_inferred","alignment_verified"))
            and proof["limitations"]==views.LIMITATIONS
            and proof["proof_sha256"]==proposal_id({k:v for k,v in proof.items() if k!="proof_sha256"})
            and obj["geometry_proof_raw"]==work.ident(work.canonical(proof)),"Prueba de selección contradictoria.")
    # Independently bind returned ledger rows to inventory/declaration. This
    # checks transport consistency, not hostile-worker attestation or geometry
    # beyond the actual source-replayed isolated native proof.
    require(isinstance(proof["selected"],list) and len(proof["selected"])==len(wanted),"Selección incompleta.")
    seen=set();emitted=segments=triangles=0
    for r in proof["selected"]:
        step=r.get("step_id");m0=wanted.get(step)
        require(type(step) is int and m0 is not None and step not in seen
                and work.canonical({k:r[k] for k in m0 if k!="reason"})==work.canonical({k:m0[k] for k in m0 if k!="reason"})
                and type(r.get("mesh_triangles")) is int and 0<=r["mesh_triangles"]<=views.MAX_TRIANGLES,
                "Identidad seleccionada no coincide.")
        seen.add(step);triangles+=r["mesh_triangles"]
        if r.get("result")=="emitted":
            require(work.exact(r,(*m0,"result","segment_count","mesh_triangles","coplanar_faces_skipped","endpoint_multiset_sha256"))
                    and m0["representation_declared"] is True and r["reason"]==m0["reason"] and r["mesh_triangles"]>0
                    and type(r.get("segment_count")) is int and 0<r["segment_count"]<=views.MAX_SEGMENTS
                    and type(r["coplanar_faces_skipped"]) is int and 0<=r["coplanar_faces_skipped"]<=r["mesh_triangles"]
                    and (v["mode"]!="projection" or r["coplanar_faces_skipped"]==0)
                    and work.digest(r["endpoint_multiset_sha256"]),"Trayectorias seleccionadas contradictorias.")
            emitted+=1;segments+=r["segment_count"]
        else:
            require(work.exact(r,(*m0,"result","segment_count","mesh_triangles","reason"))
                    and r.get("result")=="omitted" and r.get("reason") in views.OMISSIONS
                    and type(r.get("segment_count")) is int and r["segment_count"]==0
                    and (r["reason"]=="no_representation")==(m0["representation_declared"] is False)
                    and (r["reason"] not in ("no_representation","kernel_no_output") or r["mesh_triangles"]==0)
                    and (v["mode"]!="projection" or r["reason"]!="coplanar_or_no_section"),"Omisión seleccionada contradictoria.")
    excluded=[{**views.ident(x),"membership":x["membership"],
               "reason":"not_explicitly_selected" if x["membership"] in views.MEMBERSHIP and x["storey"]==v["storey"]
               else "other_authored_storey" if x["membership"] in views.MEMBERSHIP else x["reason"]}
              for k,x in sorted(idx.items()) if k not in wanted]
    counts={"selected":len(wanted),"emitted":emitted,"selected_omitted":len(wanted)-emitted,"unselected":len(excluded),
            "triangles":triangles,"segments":segments,"selected_iterator_count":sum(x["representation_declared"] for x in wanted.values()),
            "opening_elements_excluded":inv["counts"]["opening_elements_excluded"]}
    chosen_spaces={x["space"]["step_id"] for x in wanted.values() if x["space"] is not None}
    require(seen==set(wanted) and work.canonical(proof["unselected"])==work.canonical(excluded)
            and work.canonical(proof["counts"])==work.canonical(counts)
            and work.canonical(proof["selected_space_ancestry"])==work.canonical([x for x in inv["spaces"] if x["step_id"] in chosen_spaces])
            and triangles<=views.MAX_TRIANGLES and segments<=views.MAX_SEGMENTS,"Población seleccionada/no seleccionada contradictoria.")
    if emitted:
        require(proof["status"]=="ready_for_selected_native_preparation" and obj["status"]=="ready_for_exact_selected_native_confirmation"
                and obj["blockers"]==[] and isinstance(obj["sheets"],list) and len(obj["sheets"])==1,"Estado de plan contradictorio.")
        sh=obj["sheets"][0]
        require(work.exact(sh,("view_id","palette_role","sheet_metadata","storey","primary_view","extent_m","segments",
                              "element_occurrences","native_component","native_model_sha256","source_tagged_endpoint_sha256","paths"))
                and sh["view_id"]==v["view_id"] and sh["palette_role"]==v["palette_role"]
                and work.canonical(sh["sheet_metadata"])==work.canonical(meta)
                and sh["storey"]==v["storey"] and work.canonical(sh["primary_view"])==work.canonical(v)
                and type(sh["segments"]) is int and sh["segments"]==segments
                and type(sh["element_occurrences"]) is int and sh["element_occurrences"]==emitted
                and sh["paths"]==op.native.sheet_paths(v["view_id"],meta["sheet_id"])
                and all(work.digest(sh[k]) for k in ("source_tagged_endpoint_sha256","native_model_sha256")),
                "Lámina seleccionada contradice plan/declaración.")
        ex=sh["extent_m"];component=sh["native_component"];spec=recipe["native_titleblock"];placement=spec["placement"]
        require(isinstance(ex,list) and len(ex)==4 and all(type(x) in (int,float) and math.isfinite(x) and abs(x)<=1e7 for x in ex)
                and ex[0]<=ex[2] and ex[1]<=ex[3] and (ex[0]<ex[2] or ex[1]<ex[3]),"Extensión de lámina incoherente.")
        extra=tuple(k for k in ("paper_reserved_rects_mm","draft_warning_insert_mm") if k in placement)
        roles={f["role"] for f in spec["request"]["fields"]}
        values={role:(f"1:{recipe['scale']}" if role=="scale" else recipe["paper"] if role=="paper" else meta[role]) for role in roles}
        def same_numeric_geometry(a,b):
            if isinstance(a,list) and isinstance(b,list):
                return len(a)==len(b) and all(same_numeric_geometry(x,y) for x,y in zip(a,b))
            return type(a) in (int,float) and type(b) in (int,float) and math.isfinite(a) and math.isfinite(b) and a==b
        require(work.exact(component,("schema","source_sha256","template_geometry_sha256","reserved_rect_mm","viewport_rect_mm",
                                     "scale","values","template_request_sha256","template_confirmation_sha256","view_center_m",*extra))
                and component["schema"]==placement["schema"] and component["source_sha256"]==p["template"]["sha256"]
                and work.digest(component["template_geometry_sha256"]) and type(component["scale"]) is int and component["scale"]==recipe["scale"]
                and work.canonical(component["values"])==work.canonical(values)
                and component["template_request_sha256"]==proposal_id(spec["request"])
                and component["template_confirmation_sha256"]==spec["confirmation_sha256"]
                and all(same_numeric_geometry(component[k],placement[k]) for k in ("reserved_rect_mm","viewport_rect_mm",*extra))
                and same_numeric_geometry(component["view_center_m"],[(ex[0]+ex[2])/2,(ex[1]+ex[3])/2]),"Componente de lámina contradice papelería declarada.")
        rect=component["viewport_rect_mm"]
        require((ex[2]-ex[0])*1000/recipe["scale"]<=rect[2]-rect[0]-1 and
                (ex[3]-ex[1])*1000/recipe["scale"]<=rect[3]-rect[1]-1,"Extensión no cabe en viewport declarado.")
    else:
        require(proof["status"]=="blocked" and obj["status"]=="blocked" and obj["sheets"]==[]
                and obj["blockers"]==[{"view_id":v["view_id"],"reason":"no_selected_geometry_emitted"}],
                "Bloqueo de plan contradictorio.")


def check_response(mode, raw, m, parts):
    """Bound and independently pin coordinator output against exact request."""
    require(isinstance(raw,bytes) and 0<len(raw)<=OUTPUTS[mode],"Salida local fuera de límite.")
    p=m["parts"]
    if mode=="execute":
        r,archive=_split_execute(raw);_bound_receipt(r,m,parts,archive);return
    if mode=="verify":
        _bound_receipt(raw,m,parts,parts["archive"]);return
    obj=work.decode(raw,OUTPUTS[mode])
    require(isinstance(obj,dict) and work.canonical(obj)==raw,"Salida JSON no canónica.")
    if mode=="selection-transfer":
        # Re-derive the deterministic record-only worklist from exact accepted
        # inputs, in the held coordinator thread. Both inventories are <=2MiB,
        # selection <=3500, ancestry bounded; no source reader/native call.
        # Native subprocess already applied full validation and wall/CPU caps.
        expected=transfer.transfer(*(parts[k] for k in PARTS[mode]))
        require(raw==expected,"Registro de candidatos no reproduce las entradas exactas.")
    elif mode=="inventory":
        require(obj.get("schema")==views.INVENTORY and obj.get("status")=="explicit_occurrence_selection_required"
                and obj.get("source")==p["source"] and obj.get("geometry_evaluated") is False
                and obj.get("professional_approval") is False and obj.get("selection_inferred") is False
                and obj.get("limitations")==views.LIMITATIONS
                and obj.get("inventory_sha256")==proposal_id({k:v for k,v in obj.items() if k!="inventory_sha256"}),
                "Inventario no corresponde a fuente exacta.")
    elif mode.startswith("template-"):
        from app.core.office_titleblock import LIMITATIONS,COMBINED_SCHEMA
        limitations=LIMITATIONS
        if mode=="template-preview" and work.decode(parts["request"],CAPS["request"][1]).get("schema")==COMBINED_SCHEMA:
            limitations=[*LIMITATIONS,"Modo combinado explícito: se reconstruye el bloque editable junto con las entidades de papel elegidas en coordenadas exactas del layout. No se trasladan viewports, guías no imprimibles, otros objetos o valores anteriores. Las entidades de papel seleccionadas quedan dentro del bloque editable de destino; fuente sin cambios."]
        require(obj.get("source_sha256")==p["template"]["sha256"] and obj.get("limitations")==limitations,
                "Catálogo/revisión de plantilla no corresponde a fuente.")
        if mode=="template-preview":
            require(obj.get("status")=="office_titleblock_review_required" and obj.get("confirmation_sha256")==proposal_id(
                    {k:v for k,v in obj.items() if k!="confirmation_sha256"}),
                    "Vista previa de plantilla no verificable.")
    else:_check_plan(raw,m,parts)


def run(mode, raw, parts, cancel_event):
    m,total=pins(mode,raw)
    require(set(parts)==set(PARTS[mode]),"Partes locales no coinciden.")
    for k in PARTS[mode]:check_data(parts[k],m["parts"][k])
    precheck(mode,m,parts)
    payload=b"".join([struct.pack(">I",len(raw)),raw,*(parts[k] for k in PARTS[mode])])
    require(len(payload)==total+4,"Longitudes locales contradictorias.")
    cmd=[sys.executable,"-E","-s","-B",str(Path(__file__).with_name("large_selected_portal_worker.py")),str(os.getpid()),mode]
    try:
        reply=_capture_worker(cmd,payload,TRANSFER_WALL if mode=="selection-transfer" else WALL,OUTPUTS[mode]+1,cancel_event=cancel_event,graceful_group=True)
    except IFCWorkerError as exc:
        raise SelectedOperationFailure(exc.reason_code,"portal_coordinator") from None
    if isinstance(reply,(bytes,bytearray)) and reply[:1]==b"E":
        if len(reply)==1:
            raise ValueError("Operación seleccionada local no verificable.")
        try:
            obj=work.decode(bytes(reply[1:]),512)
            require(work.exact(obj,("reason_code","stage")) and obj["stage"]=="selected_geometry"
                    and isinstance(obj["reason_code"],str) and obj["reason_code"] in REASONS
                    and mode in ("plan","execute","verify"),"Invalid selected failure frame.")
        except (ValueError,TypeError,KeyError,AttributeError,IndexError,OverflowError,RecursionError):
            raise SelectedOperationFailure("invalid_response","portal_coordinator") from None
        raise SelectedOperationFailure(obj["reason_code"],obj["stage"])
    if not isinstance(reply,(bytes,bytearray)) or len(reply)<=1 or reply[:1]!=b"J":
        raise SelectedOperationFailure("invalid_response","portal_coordinator")
    result=bytes(reply[1:])
    try:check_response(mode,result,m,parts)
    except (ValueError,TypeError,KeyError,AttributeError,IndexError,OverflowError,RecursionError):
        raise SelectedOperationFailure("invalid_response","portal_coordinator") from None
    return result
