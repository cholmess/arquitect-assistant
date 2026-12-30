"""Local deterministic documentary orchestration, never design or approval.

All native parsing/writing/replay is dispatched to existing isolated workers.
The coordinator handles only bounded declarations, byte hashes and decisions.
"""
import csv, hashlib, io, json, math, re, stat, struct, zipfile, zlib
from collections import Counter
from app.core import cad_execution, release_closure as closure, issue_gate as gate, release_ledger as ledger, release_review_package as package

SCHEMA="documentary-work-order/v1"
PLAN="documentary-work-order-plan/v1"
RESULT="documentary-work-order-run/v1"
MAX_ORDER=512*1024
MAX_PLAN=16*1024*1024
MAX_SOURCE_TOTAL=64*1024*1024
NAME=re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,135}\Z",re.ASCII)
HASH=re.compile(r"[0-9a-f]{64}\Z")
LIMITATIONS=(
    "Only explicitly declared contract, source roles, mappings, title pairs and affected sheets are used. No mapping, impact completeness or technical design inferred.",
    "The plan re-reads the supplied exact originals using existing bounded documentary workers. Metadata agreement is not drawing-content review.",
    "A separate exact plan confirmation permits verified derivative copies for human documentary review only. No original mutation, professional approval, issue or submission.",
)

def require(ok,msg):
    if not ok:raise ValueError(msg)

def raw_sha(b):return hashlib.sha256(b).hexdigest()
def canonical(value):return json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(",",":"),allow_nan=False).encode()
def digest(value):return raw_sha(canonical(value))
def ident(raw):return {"bytes":len(raw),"sha256":raw_sha(raw)}
def exact(value,keys):return isinstance(value,dict) and set(value)==set(keys)

def decode(raw,cap):
    require(isinstance(raw,bytes) and 0<len(raw)<=cap,"JSON de orden/plan fuera de límites.")
    text=raw.decode("utf-8");depth=0;quoted=escaped=False
    for c in text:
        if quoted:
            if escaped:escaped=False
            elif c=="\\":escaped=True
            elif c=='"':quoted=False
        elif c=='"':quoted=True
        elif c in "[{":depth+=1;require(depth<=32,"JSON demasiado profundo.")
        elif c in "]}":depth-=1;require(depth>=0,"JSON inválido.")
    require(depth==0 and not quoted,"JSON inválido.")
    def finite(v):
        n=float(v);require(math.isfinite(n),"Número no finito.");return n
    def integer(v):
        require(len(v)<=16,"Entero fuera de límites.");return int(v)
    def reject(_):raise ValueError("Constante no finita.")
    value=json.loads(text,object_pairs_hook=ledger.pairs,parse_float=finite,parse_int=integer,parse_constant=reject)
    canonical(value) # rejects unpaired surrogate escapes before any worker
    return value

def _source(entry,exts,cap):
    require(exact(entry,("name","bytes","sha256")) and isinstance(entry["name"],str) and NAME.fullmatch(entry["name"])
            and "." in entry["name"] and entry["name"].rsplit(".",1)[1].lower() in exts
            and type(entry["bytes"]) is int and 0<entry["bytes"]<=cap and isinstance(entry["sha256"],str) and HASH.fullmatch(entry["sha256"]),
            "Identidad de archivo declarada inválida o fuera de límites.")
    return entry

def order_inputs(raw):
    order=decode(raw,MAX_ORDER)
    require(exact(order,("schema","work_order_id","contract","mappings","gate_config","sources","manual_obligations")) and order["schema"]==SCHEMA and closure.token(order["work_order_id"]),"Orden documental explícita inválida.")
    src=order["sources"]
    require(exact(src,("closure","sheets","register","bindings","change_sheet_mapping")) and isinstance(src["closure"],list) and 1<=len(src["closure"])<=closure.MAX_FILES
            and isinstance(src["sheets"],list) and 1<=len(src["sheets"])<=12,"Inventario de fuentes inválido.")
    a=[_source(x,{"csv","xlsx","docx","dxf"},closure.MAX_BYTES) for x in src["closure"]]
    b=[_source(x,{"pdf","dxf"},gate.MAX_FILE) for x in src["sheets"]]
    require(sum(x["bytes"] for x in b)<=gate.MAX_PACKAGE,"Paquete PDF/DXF excede límites.")
    misc=[_source(src[k],{"csv"},cap) for k,cap in (("register",gate.MAX_CSV),("bindings",gate.MAX_CSV),("change_sheet_mapping",ledger.MAX_MAPPING))]
    manual=order["manual_obligations"]
    require(isinstance(manual,list) and len(manual)<=4 and all(exact(m,("role","source","declaration_reference","reason")) and m["role"] in closure.ROLES and closure.safe_text(m["declaration_reference"]) and closure.safe_text(m["reason"]) for m in manual),"Obligación manual explícita inválida.")
    require(len({m["role"] for m in manual})==len(manual),"Obligaciones manuales duplicadas.")
    pending=[_source(m["source"],{"xlsx","docx","dxf"},gate.MAX_FILE) for m in manual]
    entries=a+b+misc+pending
    require(sum(x["bytes"] for x in entries)<=MAX_SOURCE_TOTAL and len({x["name"].casefold() for x in entries})==len(entries) and len({x["sha256"] for x in entries})==len(entries),"Fuentes duplicadas, ambiguas o demasiado grandes.")
    require(isinstance(order["mappings"],dict) and set(order["mappings"])=={x["name"] for x in a},"Cada fuente de cierre exige un mapeo exacto y distinto.")
    require(len(canonical(order["contract"]))<=256*1024 and len(canonical(order["mappings"]))<=256*1024 and len(canonical(order["gate_config"]))<=64*1024,"Declaración de herramientas fuera de límites.")
    # Validate exact existing contract/mapping schema without touching native
    # bytes. Do not let extra supplied roles/fields substitute required roles.
    byrole=closure.validate([(x["name"],b"x") for x in a],order["contract"],order["mappings"])
    required={r for c in order["contract"]["changes"] for r in c["required_roles"]}
    require(set(byrole)==required and all(m["role"] in required for m in manual),"El inventario debe contener exactamente los roles requeridos del contrato.")
    for role,name in byrole.items():
        fields={c["field"] for c in order["contract"]["changes"] if role in c["required_roles"]}
        ids={c["id"] for c in order["contract"]["changes"] if role in c["required_roles"]}
        require(set(order["mappings"][name]["fields"])==fields and set(order["mappings"][name]["aliases"])<=ids,"Campos o alias ajenos al rol declarado.")
    gate.validate(order["gate_config"])
    return order,entries

def _checked(raw,files):
    order,entries=order_inputs(raw)
    require(isinstance(files,dict) and set(files)=={x["name"] for x in entries},"Se requieren sólo las fuentes exactas de la orden.")
    for e in entries:
        b=files[e["name"]];require(isinstance(b,bytes) and ident(b)=={"bytes":e["bytes"],"sha256":e["sha256"]},"Cambió una fuente de la orden; no se ejecutó.")
    return order

def _tool(action,options,blobs):
    # The ordinary gate transport remains unchanged; the local runner needs
    # an actual bounded stream at its stricter receipt cap.
    if action=="issue_gate":return cad_execution.run(action,options,blobs,gate_output_limit=ledger.MAX_JSON)
    return cad_execution.run(action,options,blobs)

def _closure_inputs(order,files):
    names=[x["name"] for x in order["sources"]["closure"]]
    return {"names":names,"contract":order["contract"],"mappings":order["mappings"]},[files[n] for n in names]

def _gate_inputs(order,files):
    s=order["sources"];names=[x["name"] for x in s["sheets"]]
    return {"names":names,"config":order["gate_config"]},[files[s["register"]["name"]],files[s["bindings"]["name"]],*[files[n] for n in names]]

def _mapping_input(order,files):
    return files[order["sources"]["change_sheet_mapping"]["name"]]

def _match_links(order,files,gate_report):
    # The same mapping CSV parser used by the final ledger, independent from
    # preview. No inference of additional sheets or satisfaction by metadata.
    changes={(c["id"],c["field"]):c for c in order["contract"]["changes"]}
    register=files[order["sources"]["register"]["name"]]
    expected=gate.expected_register(register)
    rows=ledger.mapping_rows(_mapping_input(order,files),changes)
    blockers=[];counts=Counter((r["canonical_id"],r["field"]) for r in rows)
    for key in changes:
        if not counts[key]:blockers.append({"reason":"missing_sheet_mapping","canonical_id":key[0],"field":key[1]})
    checked={}
    if gate_report is not None:
        _,checked=ledger.gate_contents(canonical(gate_report),register)
    for row in rows:
        s=expected.get(row["sheet_id"].casefold())
        reason=None
        if not s or s["sheet_id"]!=row["sheet_id"]:reason="missing_current_sheet"
        elif s["revision"]!=row["sheet_revision"]:reason="stale_or_conflicting_sheet_revision"
        elif checked.get(row["sheet_id"],{}).get("status")!="metadata_verified":reason="sheet_metadata_not_verified"
        if reason:blockers.append({"reason":reason,**row})
    binding_index=gate.bindings(files[order["sources"]["bindings"]["name"]],expected,selector_policy=order["gate_config"].get(gate.DXF_SELECTOR_FIELD))
    pinned={x["name"]:x["sha256"] for x in order["sources"]["sheets"]};used=set()
    for key,s in expected.items():
        binding=binding_index.get(key,{})
        for fmt in ("pdf","dxf"):
            name=binding.get(fmt+"_file")
            if not name or name not in pinned:
                blockers.append({"reason":"missing_exact_title_source_binding","sheet_id":s["sheet_id"],"format":fmt})
            else:
                used.add(name)
                if s.get(fmt+"_sha256")!=pinned[name]:
                    blockers.append({"reason":"register_artifact_hash_not_exact","sheet_id":s["sheet_id"],"format":fmt})
    if used!=set(pinned):blockers.append({"reason":"unbound_declared_drawing_source"})
    # In this workflow, the declared register must itself pin both exact
    # drawing files for every row; optional register hashes are not inferred.
    for s in expected.values():
        if not s.get("pdf_sha256") or not s.get("dxf_sha256"):
            blockers.append({"reason":"missing_register_artifact_hash","sheet_id":s["sheet_id"]})
    return {"state":"blocked" if blockers else "ready_for_human_drawing_review","declared_links":rows,"blockers":blockers}

def plan(raw,files):
    order=_checked(raw,files);opts,blobs=_closure_inputs(order,files);gopts,gblobs=_gate_inputs(order,files)
    steps={}
    try:
        c=_tool("release_closure_preview",opts,blobs);ledger.checked_hash(c,"preview_sha256")
        require(canonical(c["approval"])==canonical({"declared_by":order["contract"]["approved_by"],"reference":order["contract"]["approval_ref"],"identity_verified":False}) and c["contract_sha256"]==closure.digest(order["contract"]) and set(c["sources"])==set(opts["names"]) and all(c["sources"][n]["sha256"]==raw_sha(files[n]) and c["sources"][n]["mapping_sha256"]==closure.digest(order["mappings"][n]) for n in opts["names"]),"Cierre no vinculado a fuentes.")
        steps["literal_closure"]={"state":"ready_for_exact_derivative_confirmation" if c["status"]=="review_required" and not c["blockers"] else "blocked","report":c}
    except (ValueError,TypeError,KeyError,AttributeError,UnicodeError,RecursionError):
        steps["literal_closure"]={"state":"blocked","report":None,"reason":"closure_worker_or_declaration_unverifiable"}
    try:
        g=_tool("issue_gate",gopts,gblobs)
        require(len(canonical(g))<=ledger.MAX_JSON,"Recibo de control fuera de límites.")
        ledger.gate_contents(canonical(g),gblobs[0])
        require(g["bindings_sha256"]==raw_sha(gblobs[1]) and g["config"]==gate.validate(order["gate_config"]) and {r["filename"]:r["sha256"] for r in g["input_files"]}=={n:raw_sha(files[n]) for n in gopts["names"]},"Control no vinculado a fuentes.")
        steps["drawing_metadata"]={"state":"metadata_ready_only" if g["status"]=="document_metadata_verified" else "blocked","report":g}
    except (ValueError,TypeError,KeyError,AttributeError,UnicodeError,RecursionError):
        g=None;steps["drawing_metadata"]={"state":"blocked","report":None,"reason":"metadata_worker_or_declaration_unverifiable"}
    try:steps["declared_sheet_links"]=_match_links(order,files,g)
    except (ValueError,TypeError,KeyError,AttributeError,UnicodeError,csv.Error,RecursionError):
        steps["declared_sheet_links"]={"state":"blocked","reason":"mapping_register_or_scope_unverifiable","declared_links":[],"blockers":[]}
    ok=all(steps[k]["state"]==v for k,v in (("literal_closure","ready_for_exact_derivative_confirmation"),("drawing_metadata","metadata_ready_only"),("declared_sheet_links","ready_for_human_drawing_review")))
    manual=order["manual_obligations"]
    steps["manual_native_obligations"]={"state":"blocked" if manual else "none_declared","obligations":manual,"original_bytes_pinned_only":True,"original_content_verified":False}
    ok=ok and not manual
    steps["human_drawing_content_review"]={"state":"manual_required","reason":"metadata_does_not_verify_drawing_content_or_design"}
    result={"schema":PLAN,"status":"ready_for_exact_derivative_confirmation" if ok else "blocked_manual_review_required","work_order_id":order["work_order_id"],"work_order_raw":ident(raw),
            "sources":order["sources"],"manual_obligations":order["manual_obligations"],"steps":steps,"derivative_written":False,"original_modified":False,"professional_approval":False,"drawing_content_reviewed":False,"submission_performed":False,"limitations":list(LIMITATIONS)}
    result["confirmation_sha256"]=digest(result)
    out=canonical(result);require(len(out)<=MAX_PLAN,"Plan excede límite; divide el alcance.");return out

def _confirmed_closure_receipt(blob,order,preview,confirmation):
    """Read only the bounded control JSON, not native files or derivative
    semantics. The ledger worker still independently opens the entire ZIP.
    An internally valid but misrouted/stale export must not be accepted just
    because it can build and replay its own ledger."""
    require(isinstance(blob,bytes) and 22<len(blob)<=ledger.MAX_ZIP,"Copia de cierre no verificable.")
    end=len(blob)-22
    require(blob[end:end+4]==b"PK\x05\x06" and blob.startswith(b"PK\x03\x04"),"Directorio de cierre no admitido.")
    disk,first,on_disk,total,size,offset,comment=struct.unpack_from("<4H2LH",blob,end+4)
    require(disk==first==comment==0 and on_disk==total and 2<=total<=closure.MAX_FILES+2 and 0<size<=ledger.MAX_CENTRAL_DIRECTORY and offset+size==end,"Directorio de cierre fuera de límites.")
    try:
        with zipfile.ZipFile(io.BytesIO(blob)) as z:
            infos=z.infolist();names=[i.filename for i in infos]
            require(len(infos)==total and len(set(names))==total and len({n.casefold() for n in names})==total and names.count("closure-evidence.json")==1,"Inventario de cierre ambiguo.")
            i=infos[names.index("closure-evidence.json")]
            require(i.orig_filename==i.filename and not i.is_dir() and i.flag_bits==0 and not i.extra and not i.comment and 0<=i.header_offset<offset and 0<i.file_size<=ledger.MAX_JSON and i.compress_type in (zipfile.ZIP_STORED,zipfile.ZIP_DEFLATED) and stat.S_IFMT(i.external_attr>>16) in (0,stat.S_IFREG),"Recibo de cierre fuera de límites.")
            raw,_=ledger._exact_closure_member(blob,i,i.header_offset,offset)
    except (zipfile.BadZipFile,RuntimeError,NotImplementedError,OSError,zlib.error,struct.error) as exc:
        raise ValueError("Recibo de cierre no verificable.") from exc
    receipt=decode(raw,ledger.MAX_JSON);ledger.checked_hash(receipt,"receipt_sha256")
    require(canonical(receipt.get("preview"))==canonical(preview) and canonical(receipt.get("contract"))==canonical(order["contract"]) and canonical(receipt.get("mappings"))==canonical(order["mappings"]) and canonical(receipt.get("confirmation"))==canonical(confirmation),"Copia de cierre no corresponde al preview, contrato, mapeos y confirmación exactos.")
    return receipt["receipt_sha256"]


def _check_ledger_handoff(manifest,order,gate_report,register,mapping,closed,receipt_sha,links):
    expected_bindings={"closure_archive_sha256":raw_sha(closed),"closure_receipt_sha256":receipt_sha,"gate_json_sha256":raw_sha(canonical(gate_report)),"gate_report_sha256":gate_report["report_sha256"],"current_register_sha256":raw_sha(register),"mapping_csv_sha256":raw_sha(mapping)}
    require(manifest["source_bindings"]==expected_bindings,"Expediente posterior no coincide con fuentes exactas del plan.")
    expected_approval={"declared_by":order["contract"]["approved_by"],"reference":order["contract"]["approval_ref"],"identity_verified":False}
    require(canonical(manifest["approval"])==canonical(expected_approval) and manifest["gate_pdf_identity_policy"]==gate_report["pdf_identity_policy"] and manifest["gate_package_status"]==gate_report["status"] and manifest["gate_counts"]==gate_report["counts"],"Expediente posterior no coincide con declaración y control exactos.")
    boundaries=manifest["verification_boundaries"]
    required_roles={r for c in order["contract"]["changes"] for r in c["required_roles"]}
    require(all(boundaries.get(k) is False for k in ("original_tabular_source_bytes_rechecked","drawing_artifact_bytes_rechecked","receipt_authorship_authenticated","impact_scope_completeness_verified"))
            and boundaries.get("gate_receipt_integrity_checked") is True and boundaries.get("tabular_output_bytes_rechecked") is bool(required_roles-{"native_dxf"})
            and (boundaries.get("native_dxf_source_output_bytes_rechecked") is True if "native_dxf" in required_roles else "native_dxf_source_output_bytes_rechecked" not in boundaries),"Expediente posterior atribuye verificación no realizada por el ledger.")
    changes={(c["id"],c["field"]):c for c in order["contract"]["changes"]};cases=manifest["cases"]
    require(isinstance(cases,list) and len(cases)==len(changes),"Inventario de cambios del expediente posterior distinto.")
    actual_links=[];seen=set()
    for case in cases:
        key=(case["canonical_id"],case["field"]);require(key in changes and key not in seen,"Cambio de expediente posterior distinto.");seen.add(key);c=changes[key]
        require(all(case[k]==c[k] for k in ("old","new","unit")) and sorted(r["role"] for r in case["roles"])==sorted(c["required_roles"]),"Valores o roles del expediente posterior distintos.")
        for link in case["sheet_links"]:
            require(link["drawing_content_status"]=="not_reviewed" and link["metadata_status"]=="metadata_receipt_matches_current_register","Expediente atribuye revisión no realizada.")
            actual_links.append({"canonical_id":key[0],"field":key[1],"sheet_id":link["sheet_id"],"sheet_revision":link["declared_revision"]})
    require(sorted(map(canonical,actual_links))==sorted(map(canonical,links)),"Vínculos del expediente posterior distintos.")
    counts={"changes":len(changes),"role_checks":sum(len(c["required_roles"]) for c in changes.values()),"sheet_links":len(links),"metadata_matched_links":len(links),"drawing_content_reviewed":0,"blockers":0}
    require(canonical(manifest["counts"])==canonical(counts),"Conteos de expediente posterior contradictorios.")


def execute(raw,files,plan_raw,confirmation):
    order=_checked(raw,files)
    require(isinstance(plan_raw,bytes) and 0<len(plan_raw)<=MAX_PLAN,"Plan fuera de límites.")
    p=decode(plan_raw,MAX_PLAN)
    require(isinstance(p,dict) and p.get("schema")==PLAN and p.get("work_order_raw")==ident(raw) and p.get("sources")==order["sources"] and p.get("manual_obligations")==order["manual_obligations"] and p.get("status")=="ready_for_exact_derivative_confirmation" and isinstance(confirmation,str) and confirmation==p.get("confirmation_sha256") and confirmation==digest({k:v for k,v in p.items() if k!="confirmation_sha256"}),"Plan obsoleto, bloqueado o falta confirmación exacta; no se crearon copias.")
    # Fresh exact preview, not a self-hashed claim or editable plan.
    expected=plan(raw,files);require(expected==plan_raw,"Plan obsoleto o alterado; vuelve a preparar y revisar.")
    c=p["steps"]["literal_closure"]["report"];g=p["steps"]["drawing_metadata"]["report"]
    opts,blobs=_closure_inputs(order,files)
    opts["confirmation"]={"preview_sha256":c["preview_sha256"],"approved_proposal_ids":[x["proposal_id"] for x in c["proposals"]]}
    closed=_tool("release_closure_export",opts,blobs)
    receipt_sha=_confirmed_closure_receipt(closed,order,c,opts["confirmation"])
    register=files[order["sources"]["register"]["name"]];mapping=_mapping_input(order,files)
    inputs=[closed,canonical(g),register,mapping]
    joined=_tool("release_ledger_build",{},inputs);m=joined["manifest"]
    ledger.checked_hash(m,"manifest_sha256")
    require(m["schema"]=="release-case-ledger/v1" and m["status"]=="human_drawing_review_required" and m["blockers"]==[] and m["professional_approval"] is False and m["counts"]["blockers"]==0 and m["counts"]["drawing_content_reviewed"]==0,"Expediente posterior bloqueado; no se publicó paquete parcial.")
    _check_ledger_handoff(m,order,g,register,mapping,closed,receipt_sha,p["steps"]["declared_sheet_links"]["declared_links"])
    ledger_raw=joined["manifest_json"].encode("utf-8")
    require(canonical(decode(ledger_raw,ledger.MAX_JSON))==canonical(m),"JSON de expediente distinto del expediente confirmado.")
    package_inputs=[*inputs,ledger_raw]
    package_raw=_tool("release_ledger_review_package",{},package_inputs)
    require(isinstance(package_raw,bytes) and 0<len(package_raw)<=package.MAX_PACKAGE,"Paquete de revisión no verificable.")
    replay=_tool("release_review_archive_replay",{},[package_raw]);ledger.checked_hash(replay,"replay_sha256")
    require(replay["schema"]=="release-review-archive-replay/v1" and replay["status"]=="review_archive_reproduced_pending" and replay["archive_sha256"]==raw_sha(package_raw) and replay["exact_archive_bytes_reproduced"] is True and replay["ledger_manifest_sha256"]==m["manifest_sha256"] and replay["professional_approval"] is False,"Paquete no reproduce alcance pendiente.")
    require(replay["archive_bytes"]==len(package_raw) and canonical(replay["counts"])==canonical(m["counts"]) and all(replay.get(k) is False for k in ("gate_originals_reread","current_project_revision_verified","authorship_authenticated","submission_performed")),"Reproducción de paquete atribuye alcance no efectuado.")
    expected_members=[{"name":n,**ident(b)} for n,b in zip(package.INPUT_MEMBERS,package_inputs)]
    require(isinstance(replay["members"],list) and [v.get("name") for v in replay["members"]]==list(package.ALL_MEMBERS) and replay["members"][:len(expected_members)]==expected_members,"Paquete posterior no preserva los cinco archivos confirmados.")
    report={"schema":RESULT,"status":"human_drawing_review_required","work_order_id":order["work_order_id"],"work_order_raw":ident(raw),"plan_file":ident(plan_raw),"confirmation_sha256":confirmation,
            "package":ident(package_raw),"ledger_manifest_sha256":m["manifest_sha256"],"archive_replay_sha256":replay["replay_sha256"],"counts":m["counts"],"original_modified":False,"professional_approval":False,"drawing_content_reviewed":False,"submission_performed":False,"limitations":list(LIMITATIONS)}
    report["run_sha256"]=digest(report)
    return package_raw,report
