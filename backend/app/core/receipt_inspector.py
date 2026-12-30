"""Receipt-only documentary inspection; never an authentication or source reread.

A supported JSON kind must pass its own canonical digest, strict top-level
format, and internal evidence/status/count consistency where available.
No file referenced by a receipt is opened, and no result implies approval.
"""
from collections import Counter
import re
import math

from app.core import issue_gate as gate, release_closure as closure, release_ledger as ledger
from app.core import ifc_product_closure as ifc_closure
from app.core.release_dxf import _literal

MAX_JSON = ledger.MAX_JSON
HEX = re.compile(r"[a-f0-9]{64}\Z")
def require(condition, message):
    if not condition:
        raise ValueError(message)

def exact(obj, fields):
    return isinstance(obj, dict) and set(obj) == set(fields)

def good(v):
    return isinstance(v, str) and HEX.fullmatch(v) is not None

def count(v):
    return type(v) is int and v >= 0

def hashcheck(obj, field):
    ledger.checked_hash(obj, field)
    return obj[field]

def metric(label, value):
    require(count(value), "Conteo de evidencia inválido.")
    return {"label": label, "value": value}

def ref(label, value):
    require(good(value), "Referencia SHA-256 inválida.")
    return {"label": label, "sha256": value}

def result(kind, label, r, hash_field, declared_status, metrics, refs, scope):
    return {"kind": kind, "label": label, "declared_status": declared_status,
            "embedded_digest": {"field": hash_field, "sha256": r[hash_field]},
            "metrics": metrics, "references": refs, "scope": scope,
            "receipt_integrity": "self_digest_and_declared_structure_consistent",
            "source_artifact_bytes_reread": False, "current_project_revision_verified": False,
            "authorship_authenticated": False, "professional_approval": False}

def gate_receipt(r):
    fields=("status","register_sha256","bindings_sha256","bindings_source_base64","config",
            "input_files","artifact_inventory","sheets","counts","unmapped","unsupported","limitations","report_sha256")
    legacy="pdf_identity_policy" not in r
    require(exact(r,fields if legacy else (*fields,"pdf_identity_policy")) and (legacy or r["pdf_identity_policy"] in gate.SUPPORTED_PDF_IDENTITY_POLICIES),
            "Formato de control externo no reconocido. Repite el control actualizado.")
    r = ledger.checked_gate_hash(r)
    expected = {}
    require(isinstance(r["sheets"], list) and 1 <= len(r["sheets"]) <= gate.MAX_ROWS,"Cantidad de láminas inválida.")
    for sheet in r["sheets"]:
        e=sheet["expected"]
        require(isinstance(e,dict) and {"sheet_id","discipline","revision"}<=set(e)<=
                {"sheet_id","discipline","revision","pdf_sha256","dxf_sha256"}, "Fila de registro declarado inválida.")
        require(gate.token(e["sheet_id"]) and gate.token(e["revision"]) and e["discipline"] in gate.DISCIPLINES
                and all(good(e[k]) for k in ("pdf_sha256","dxf_sha256") if k in e)
                and e["sheet_id"].casefold() not in expected,"Código/revisión o identidad de registro declarado inválidos.")
        expected[e["sheet_id"].casefold()]=e
    # Internal validation uses ONLY the rows claimed by the receipt; not a current register.
    r,_=ledger.gate_report_contents(r,expected,allow_legacy_history=True)
    c=r["counts"]
    if legacy:
        return result("external_sheet_gate","Control externo histórico (repetir)",r,"report_sha256","historical_pdf_identity_policy_review_required",
                      [metric("Láminas declaradas históricamente",c["expected"]),metric("Coincidencias históricas no revalidadas",c["metadata_verified"]),metric("Láminas por volver a verificar",c["expected"])],
                      [ref("Registro declarado",r["register_sha256"]),ref("Vínculos declarados",r["bindings_sha256"])],
                      "Recibo histórico de política anterior, estado original "+r["status"]+". No contiene política estricta de identidad PDF; no es utilizable para nuevo expediente. Repite control con fuentes originales. JSON histórico sin autenticar; no se releyeron PDF/DXF.")
    label="Control externo PDF/DXF · identidad estricta" if r["pdf_identity_policy"]==gate.PDF_IDENTITY_POLICY else "Control externo PDF/DXF · identidad literal v3 (contorno optativo)"
    return result("external_sheet_gate",label,r,"report_sha256",r["status"],
                  [metric("Láminas declaradas",c["expected"]),metric("Metadatos coincidentes",c["metadata_verified"]),
                   metric("Láminas pendientes",c["review_required"]),metric("Páginas/layouts sin vínculo",c["unmapped_pages_layouts"]),
                   metric("Archivos no verificables",c["unsupported_files"])],
                  [ref("Registro declarado",r["register_sha256"]),ref("Vínculos declarados",r["bindings_sha256"])],
                  "Coherencia interna del recibo de código/revisión, inventario y vínculos embebidos. No se releyeron PDF/DXF ni el registro autorizado vigente; no se comprobó contenido de planos.")

HANDLE=re.compile(r"[0-9A-Fa-f]{1,16}\Z")
def dxf_row(row, mapping=None, source=None):
    """Validate declared literal attribute identity/position, not DXF bytes."""
    handles=[row.get(k) for k in ("insert_handle","id_attribute_handle","attribute_handle")]
    unit_handle=row.get("unit_attribute_handle")
    if unit_handle is not None:handles.append(unit_handle)
    pos=row.get("position")
    require(row.get("format")=="dxf" and row.get("role")=="native_dxf" and row.get("value_kind")=="literal_attrib"
            and isinstance(row.get("layout"),str) and bool(row["layout"]) and isinstance(row.get("block"),str) and bool(row["block"])
            and all(isinstance(h,str) and HANDLE.fullmatch(h) for h in handles) and len({h.upper() for h in handles})==len(handles)
            and isinstance(row.get("attribute_tag"),str) and closure.dxf_tag(row["attribute_tag"])
            and row.get("record")==row["insert_handle"] and row.get("column")==row["attribute_tag"]
            and type(row.get("group_index")) is int and row["group_index"]>=0
            and isinstance(pos,list) and len(pos)==3 and all(type(x) in (int,float) and math.isfinite(x) for x in pos)
            and count(row.get("matching_blocks_outside_layout"))
            and all(_literal(row.get(k)) for k in ("local_id","observed","new","observed_unit"))
            and ((unit_handle is None and row.get("unit_source")=="declared_fixed_unit") or
                 (unit_handle is not None and closure.dxf_tag(row.get("unit_source")))),
            "Evidencia DXF declarada de atributo/identidad/coordenada inválida.")
    if mapping is not None:
        binding=mapping["fields"][row["field"]]
        require(mapping["role"]=="native_dxf" and row["layout"]==mapping["layout"] and row["block"].casefold()==mapping["block"].casefold()
                and row["attribute_tag"].casefold()==binding["attribute_tag"].casefold()
                and row["local_id"]==mapping["aliases"].get(row["canonical_id"],row["canonical_id"])
                and row["unit_source"]==binding.get("unit_tag","declared_fixed_unit")
                and (("unit_tag" in binding and unit_handle is not None) or ("fixed_unit" in binding and unit_handle is None and row["observed_unit"]==binding["fixed_unit"]))
                and source is not None and source["format"]=="dxf" and source["layout"]==row["layout"] and source["block"].casefold()==row["block"].casefold()
                and source["matching_blocks_outside_layout"]==row["matching_blocks_outside_layout"],
                "Atributo DXF declarado no coincide con mapeo y fuente.")


def distinct_dxf_targets(rows):
    targets=set();offsets=set();identities={};id_handles={};handle_owners={}
    for row in rows:
        if row.get("role")!="native_dxf":continue
        name=row["file"];insert=row["insert_handle"].upper();identity=row["id_attribute_handle"].upper()
        attr=row["attribute_handle"].upper();unit=row["unit_attribute_handle"]
        require((name,attr) not in targets and (name,row["group_index"]) not in offsets,
                "Atributo DXF físico duplicado entre cambios declarados.")
        targets.add((name,attr));offsets.add((name,row["group_index"]))
        key=(name,insert);owner=(row["local_id"],identity)
        require(key not in identities or identities[key]==owner,"INSERT declarado con identidades distintas.")
        identities[key]=owner
        ikey=(name,identity)
        require(ikey not in id_handles or id_handles[ikey]==insert,"ATTRIB de identidad compartido por INSERT distintos.")
        id_handles[ikey]=insert
        for typ,h in (("insert",insert),("identity",identity),("target",attr),("unit",unit.upper() if unit else None)):
            if h is None:continue
            k=(name,h);v=(insert,typ)
            require(k not in handle_owners or handle_owners[k]==v,"Handle DXF declarado con roles físicos contradictorios.")
            handle_owners[k]=v


def closure_receipt(r):
    fields={"status","preview","confirmation","contract","mappings","outputs","verification","receipt_sha256"}
    mixed=r.get("status")=="verified_declared_mixed_closure"
    require(exact(r,fields|({"native_dxf_sources"} if mixed else set()))
            and r["status"] in ("verified_declared_tabular_closure","verified_declared_mixed_closure"),"Formato de recibo de cierre no reconocido.")
    hashcheck(r,"receipt_sha256")
    contract,mappings,p,v=r["contract"],r["mappings"],r["preview"],r["verification"]
    outputs=r["outputs"]
    require(isinstance(outputs,dict) and 1<=len(outputs)<=closure.MAX_FILES and all(exact(o,("sha256","bytes")) and good(o["sha256"]) and type(o["bytes"]) is int and 0<o["bytes"]<=closure.MAX_BYTES for o in outputs.values()),"Inventario de copias declarado inválido.")
    closure.validate([(n,b"") for n in outputs],contract,mappings)
    native_names={n for n in outputs if n.lower().endswith(".dxf")}
    require(mixed==bool(native_names) and len(native_names)<=1,"Estado de cierre contradice inventario DXF.")
    if mixed:
        native=r["native_dxf_sources"]
        require(isinstance(native,dict) and set(native)==native_names,"Recibo mixto no declara la fuente DXF original.")
        for n,source in native.items():
            require(exact(source,("sha256","bytes","path")) and good(source["sha256"]) and type(source["bytes"]) is int
                    and 0<source["bytes"]<=closure.MAX_BYTES and source["path"]=="sources/"+n
                    and source["sha256"]==p["sources"][n]["sha256"],"Fuente DXF original declarada no coincide con recibo.")
    required={(c["id"],c["field"],role):c for c in contract["changes"] for role in c["required_roles"]}
    reports=[]
    for report in (p,v):
        require(exact(report,("status","contract_sha256","sources","proposals","blockers","coverage","warnings","approval","limitations","preview_sha256")),"Formato de verificación tabular inválido.")
        hashcheck(report,"preview_sha256")
        require(report["status"]=="review_required" and not report["blockers"] and report["contract_sha256"]==closure.digest(contract)
                and report["approval"]=={"declared_by":contract["approved_by"],"reference":contract["approval_ref"],"identity_verified":False}
                and set(report["sources"])==set(outputs),"Contrato, estado o inventario de recibo incoherente.")
        for name,source in report["sources"].items():
            require(good(source.get("sha256")) and source.get("mapping_sha256")==closure.digest(mappings[name])
                    and source.get("role")==mappings[name]["role"],"Rol o hash de fuente declarado inconsistente.")
        rows={}
        for row in report["coverage"]:
            key=(row["canonical_id"],row["field"],row["role"]);c=required.get(key)
            require(c is not None and key not in rows and row["file"] in outputs and row["role"]==mappings[row["file"]]["role"]
                    and row["sha256"]==report["sources"][row["file"]]["sha256"]
                    and all(row[k]==c[k] for k in ("old","new","unit")) and row["observed_unit"]==c["unit"]
                    and row["status"] in ("proposed","already_current")
                    and row["observed"]==c["old" if row["status"]=="proposed" else "new"],"Cobertura tabular declarada incoherente.")
            if row["role"]=="native_dxf":
                dxf_row(row, mappings[row["file"]], report["sources"][row["file"]])
            else:
                require(row.get("format")!="dxf","Rol tabular contradice formato DXF.")
            rows[key]=row
        require(set(rows)==set(required),"Faltan dependencias tabulares declaradas.")
        distinct_dxf_targets(rows.values())
        reports.append(rows)
    require(len({source["sha256"] for source in p["sources"].values()})==len(outputs)
            and all({k:x for k,x in p["sources"][n].items() if k!="sha256"}=={k:x for k,x in v["sources"][n].items() if k!="sha256"} for n in outputs),
            "Inventario previo de fuentes/roles no coincide con el final.")
    require(not v["proposals"] and all(x["status"]=="already_current" for x in reports[1].values())
            and all(v["sources"][n]["sha256"]==o["sha256"] for n,o in outputs.items()),"Verificación final no declara todas las celdas actuales.")
    require(exact(r["confirmation"],("preview_sha256","approved_proposal_ids")) and r["confirmation"]["preview_sha256"]==p["preview_sha256"],"Confirmación no corresponde a revisión previa.")
    proposals={}
    for q in p["proposals"]:
        qid=hashcheck(q,"proposal_id")
        require(qid not in proposals and q["contract_sha256"]==p["contract_sha256"],"Propuesta duplicada o contrato incoherente.")
        proposals[qid]=q
    used=set()
    for key,before in reports[0].items():
        after=reports[1][key]
        require(all(before.get(k)==after.get(k) for k in ("file","local_id","record","column","unit_source","format","worksheet","header_row","worksheet_row","table_index","table_row","cell_column","cell_reference","value_kind",
                                                       "layout","block","insert_handle","id_attribute_handle","attribute_handle","attribute_tag","unit_attribute_handle","position","group_index","matching_blocks_outside_layout")),"Coordenadas declaradas no coinciden antes/después.")
        if before["status"]=="proposed":
            pid=before.get("proposal_id");q=proposals.get(pid)
            require(q is not None and pid not in used and all(q.get(k)==x for k,x in before.items() if k not in ("status","proposal_id")),"Propuesta no corresponde a celda declarada.")
            used.add(pid)
    require(used==set(proposals) and sorted(r["confirmation"]["approved_proposal_ids"])==sorted(used),"Aprobación de propuestas incompleta.")
    changed={q["file"] for q in proposals.values()}
    for n,o in outputs.items():
        require((p["sources"][n]["sha256"]!=o["sha256"])==(n in changed),"Hashes declarados de copias contradicen cambios.")
    refs=[ref("Contrato declarado",p["contract_sha256"]),ref("Relectura declarada",v["preview_sha256"])]
    native_roles=sum(k[2]=="native_dxf" for k in required)
    metrics=[metric("Cambios declarados",len(contract["changes"])),metric("Dependencias tabulares que el recibo declara actuales",len(required)-native_roles),metric("Copias declaradas",len(outputs))]
    if mixed:
        metrics.extend([metric("Atributos DXF declarados actuales",native_roles),metric("Fuentes DXF declaradas en ZIP (no cargadas)",len(native_names))])
        for n in sorted(native_names):
            refs.append(ref("Fuente DXF declarada",r["native_dxf_sources"][n]["sha256"]))
            refs.append(ref("Copia DXF declarada",outputs[n]["sha256"]))
        return result("mixed_native_closure","Recibo de cierre mixto / DXF nativo",r,"receipt_sha256",r["status"],metrics,refs,
                      "Recibo declara valores tabulares y/o atributos DXF literales y la inclusión de fuente DXF original en su ZIP. Aquí sólo se leyó el JSON: no se recibió el ZIP, no se verificó inclusión real de fuente ni relectura/diferencia de bytes DXF, Office/CSV; no prueba contenido de planos ni coincidencia con el PDF.")
    return result("tabular_closure","Recibo de cierre tabular",r,"receipt_sha256",r["status"],metrics,refs,
                  "El recibo declara cierre de valores tabulares. Sin ZIP/copies no se releyeron Office/CSV originales o emitidos; no prueba que las copias estén vigentes ni que un plano refleje el cambio.")

def ledger_receipt(r):
    fields=("schema","status","professional_approval","verification_boundaries","source_bindings","scope","approval","gate_package_status","gate_counts","tabular_warnings","counts","cases","blockers","manifest_sha256")
    legacy="gate_pdf_identity_policy" not in r
    require(exact(r,fields if legacy else (*fields,"gate_pdf_identity_policy")) and (legacy or r["gate_pdf_identity_policy"] in gate.SUPPORTED_PDF_IDENTITY_POLICIES) and r["schema"]=="release-case-ledger/v1" and r["professional_approval"] is False,"Formato de expediente de cambio no reconocido. Repite la exportación actual.")
    hashcheck(r,"manifest_sha256")
    scope=r.get("scope")
    require(isinstance(scope,dict),"Alcance de expediente inválido.")
    scope=scope.get("drawing_metadata","")
    policy=r.get("gate_pdf_identity_policy")
    if policy==gate.OUTLINE_PDF_IDENTITY_POLICY or scope==ledger.drawing_metadata_scope(gate.OUTLINE_PDF_IDENTITY_POLICY):
        require(policy==gate.OUTLINE_PDF_IDENTITY_POLICY and scope==ledger.drawing_metadata_scope(policy),"Alcance de expediente PDF v3 contradictorio.")
    boundary={"tabular_output_bytes_rechecked":True,"original_tabular_source_bytes_rechecked":False,
              "gate_receipt_integrity_checked":True,"drawing_artifact_bytes_rechecked":False,
              "receipt_authorship_authenticated":False,"impact_scope_completeness_verified":False}
    require(r["approval"].get("identity_verified") is False,"Alcance de expediente contradictorio.")
    source_fields=("closure_archive_sha256","closure_receipt_sha256","gate_json_sha256","gate_report_sha256","current_register_sha256","mapping_csv_sha256")
    require(exact(r["source_bindings"],source_fields) and all(good(h) for h in r["source_bindings"].values()),"Fuentes del expediente inválidas.")
    gc=r["gate_counts"];require(exact(gc,("expected","metadata_verified","review_required","unmapped_pages_layouts","unsupported_files")) and all(count(n) for n in gc.values())
                               and gc["expected"]==gc["metadata_verified"]+gc["review_required"],"Conteos del control de entrega incoherentes.")
    gs="document_metadata_review_required" if gc["review_required"] or gc["unmapped_pages_layouts"] or gc["unsupported_files"] else "document_metadata_verified"
    require(r["gate_package_status"]==gs,"Estado de control contradictorio.")
    seen=set();role_count=native_roles=links=matches=0;expected_blocks=[];all_roles=[]
    if gs!="document_metadata_verified":expected_blocks.append(("gate_package_review_required",None,None,None))
    require(isinstance(r["cases"],list) and 1<=len(r["cases"])<=closure.MAX_CHANGES,"Cantidad de casos inválida.")
    for case in r["cases"]:
        key=(case["canonical_id"],case["field"])
        require(closure.token(key[0]) and closure.token(key[1]) and key not in seen and closure.safe_text(case["old"]) and closure.safe_text(case["new"]) and closure.safe_text(case["unit"]) and case["old"]!=case["new"],"Caso de cambio inválido.")
        seen.add(key);roles=set()
        for row in case["roles"]:
            require(row["role"] in closure.ROLES and row["role"] not in roles and (row["canonical_id"],row["field"])==key
                    and all(row[k]==case[k] for k in ("old","new","unit"))
                    and row["status"]=="already_current" and row["observed"]==case["new"] and row["observed_unit"]==case["unit"] and good(row["sha256"]),"Dependencia tabular incoherente en expediente.")
            if row["role"]=="native_dxf":
                dxf_row(row);native_roles+=1
            else:require(row.get("format")!="dxf","Rol tabular contradice formato DXF.")
            roles.add(row["role"]);role_count+=1;all_roles.append(row)
        require(roles,"Caso sin dependencias declaradas.")
        has_native="native_dxf" in roles
        has_tabular=bool(roles-{"native_dxf"})
        require(case["tabular_status"]==("output_values_independently_rechecked" if has_tabular else "not_declared")
                and (case.get("native_dxf_attribute_status")=="source_and_output_byte_diff_independently_rechecked" if has_native else "native_dxf_attribute_status" not in case),
                "Estado de dependencias tabulares/DXF del caso contradictorio.")
        sids=set()
        if not case["sheet_links"]:expected_blocks.append(("missing_sheet_mapping",*key,None))
        for link in case["sheet_links"]:
            sid=link["sheet_id"]
            require(gate.token(sid) and sid.casefold() not in sids and gate.token(link["declared_revision"]) and link["drawing_content_status"]=="not_reviewed","Vínculo duplicado, revisión inválida o contenido falsamente revisado.")
            sids.add(sid.casefold());links+=1;status=link["metadata_status"]
            if status=="metadata_receipt_matches_current_register":
                require(link["current_revision"]==link["declared_revision"] and isinstance(link["evidence"],dict),"Revisión de vínculo contradictoria.")
                for fmt in ("pdf","dxf"):
                    e=link["evidence"][fmt]
                    require(e["status"]=="observed_fields" and e["code"]["status"]=="observed" and e["revision"]["status"]=="observed"
                            and e["code"]["value"]==sid and e["revision"]["value"]==link["current_revision"] and good(e["file_sha256"]),"Metadatos de vínculo contradictorios.")
                    if fmt=="pdf":
                        policy=r.get("gate_pdf_identity_policy")
                        if policy==gate.OUTLINE_PDF_IDENTITY_POLICY:
                            for f in ("code","revision"):
                                ledger.pdf_visibility_fields(e[f],policy,e.get("page_width_pt"),e.get("page_height_pt"),e.get("page_rotation"))
                        else:
                            marker=gate.LEGACY_PDF_VISIBILITY if legacy else gate.STRICT_PDF_VISIBILITY
                            require(all(e[f].get("visibility")==marker and "outline_witness" not in e[f] for f in ("code","revision")),"Política histórica/estricta de identidad PDF contradictoria.")
                matches+=1
            else:
                require(status in ("missing_current_sheet","stale_or_conflicting_sheet_revision","sheet_metadata_review_required"),"Estado de vínculo no reconocido.")
                expected_blocks.append((status,*key,sid))
    distinct_dxf_targets(all_roles)
    actual_blocks=[(b["reason"],b.get("canonical_id"),b.get("field"),b.get("sheet_id")) for b in r["blockers"]]
    require(Counter(actual_blocks)==Counter(expected_blocks),"Bloqueos del expediente no concuerdan con los vínculos.")
    actual={"changes":len(seen),"role_checks":role_count,"sheet_links":links,"metadata_matched_links":matches,"drawing_content_reviewed":0,"blockers":len(expected_blocks)}
    require(r["counts"]==actual and r["status"]==("blocked" if expected_blocks else "human_drawing_review_required"),"Estado o conteos del expediente incoherentes.")
    if native_roles:boundary["native_dxf_source_output_bytes_rechecked"]=True
    boundary["tabular_output_bytes_rechecked"]=role_count>native_roles
    require(r["verification_boundaries"]==boundary and ("native_dxf_attributes" in r["scope"])==bool(native_roles),
            "Alcance de relectura declarado contradice roles nativos/tabulares.")
    metrics=[metric("Cambios declarados",actual["changes"]),metric("Dependencias tabulares declaradas",role_count-native_roles),
             metric("Vínculos de metadatos coincidentes",matches),metric("Contenido de planos revisado",0),metric("Bloqueos",actual["blockers"])]
    refs=[ref("Recibo de cierre",r["source_bindings"]["closure_receipt_sha256"]),ref("Control externo",r["source_bindings"]["gate_report_sha256"]),ref("Registro de láminas",r["source_bindings"]["current_register_sha256"])]
    if legacy:
        return result("release_ledger","Expediente histórico (repetir control PDF)",r,"manifest_sha256","historical_pdf_identity_policy_review_required",
                      [metric("Cambios históricos declarados",actual["changes"]),metric("Vínculos históricos no revalidados",matches),metric("Contenido de planos revisado",0)],refs,
                      "Expediente anterior a política estricta de identidad PDF, estado original "+r["status"]+". No se reabre ni actualiza evidencia histórica. Repite control con PDF/DXF originales y construye nuevo expediente; no se releyeron fuentes.")
    if native_roles:
        metrics.append(metric("Atributos DXF declarados actuales",native_roles))
        return result("release_ledger","Expediente exacto del cambio (incluye DXF nativo)",r,"manifest_sha256",r["status"],metrics,refs,
                      "Expediente declara relectura de fuente/copia DXF y sólo valores de ATTRIB aprobados, además de roles tabulares cuando existen. Aquí se comprobó sólo el JSON; no se recibieron ZIP, fuente/copia DXF ni PDF. No se vincula ese atributo al PDF ni se prueba contenido de planos; revisión humana pendiente.")
    return result("release_ledger","Expediente exacto del cambio",r,"manifest_sha256",r["status"],metrics,refs,
                  "El expediente declara relectura tabular y concordancia de metadatos; aquí sólo se revisó el JSON. No se reabrieron planos ni copias tabulares. Contenido real de planos pendiente de revisión humana.")

def ifc_source_refs(e):
    refs=[]
    for side,label in (("baseline","Anterior"),("current","Actual")):
        source=e[side]
        require(isinstance(source,dict) and good(source.get("source_sha256")) and good(source.get("register_sha256")),"Procedencia IFC incompleta.")
        refs.extend([ref("IFC "+label,source["source_sha256"]),ref("Registro IFC "+label,source["register_sha256"])])
    return refs

def ifc_delta(r):
    require(exact(r,("status","ifc_schema","baseline","current","common_coordinates_confirmed","coverage","changed_facts","unresolved_comparisons","products","limitations","confirmation_sha256"))
            and r["status"]=="ifc_product_revision_review_required" and type(r["common_coordinates_confirmed"]) is bool,"Formato de comparación IFC no reconocido.")
    hashcheck(r,"confirmation_sha256")
    refs=ifc_source_refs(r);coverage=Counter();changes=pending=0;seen=set()
    require(isinstance(r["products"],list) and len(r["products"])<=6000,"Inventario IFC excedido.")
    for p in r["products"]:
        require(exact(p,("guid","status","before","after","changes","unresolved")) and isinstance(p["changes"],list) and isinstance(p["unresolved"],list),"Fila IFC inválida.")
        status=p["status"];guid=p["guid"]
        require(status in ("matched_changed","matched_no_detected_changes","observed_only_before","observed_only_after","identity_blocked"),"Estado de instancia IFC inválido.")
        if guid is not None:
            require(isinstance(guid,str) and guid not in seen,"Identidad IFC repetida en comparación.");seen.add(guid)
        if status.startswith("matched_"):
            require(isinstance(p["before"],dict) and isinstance(p["after"],dict) and p["before"]["guid"]==p["after"]["guid"]==guid
                    and p["before"]["identity_status"]==p["after"]["identity_status"]=="unique" and p["before"]["ifc_class"]==p["after"]["ifc_class"]
                    and bool(p["changes"])==(status=="matched_changed"),"Coincidencia IFC contradice identidad o cambios.")
        else:
            require(not p["changes"] and p["unresolved"],"Ausencia/identidad irresuelta no puede declarar cambio probado.")
        coverage[status]+=1;changes+=len(p["changes"]);pending+=len(p["unresolved"])
    require(dict(coverage)==r["coverage"] and changes==r["changed_facts"] and pending==r["unresolved_comparisons"],"Conteos de comparación IFC incoherentes.")
    return result("ifc_product_delta","Comparación de productos IFC",r,"confirmation_sha256",r["status"],
                  [metric("Instancias comparadas/declaradas",len(r["products"])),metric("Hechos con diferencias",changes),metric("Comparaciones irresueltas",pending)],refs,
                  "Registro declarado de hechos IFC comparados por identidad explícita. No se releyeron IFC ni se verificó equivalencia geométrica, relaciones físicas o ingeniería.")

def ifc_draft(r):
    require(exact(r,("schema","contract","mappings","evidence","limitations","evidence_sha256")) and r["schema"]=="ifc-product-closure-draft/v1" and r["mappings"]=={},"Formato de borrador IFC no reconocido.")
    hashcheck(r,"evidence_sha256")
    changes=ifc_closure._checked_changes(r["contract"],False)
    e=r["evidence"];refs=ifc_source_refs(e);refs.append(ref("Comparación IFC declarada",e["comparison_sha256"]))
    require(type(e["comparison_common_coordinates"]) is bool and isinstance(e["selected_changes"],list) and len(e["selected_changes"])==len(changes),"Selección IFC incompleta.")
    seen=set()
    for selected in e["selected_changes"]:
        m=selected["mapping"];key=(m["id"],m["field"]);c=selected["contract_change"]
        require(key in changes and key not in seen and changes[key]==c and m["confirm_mapping"] is True and m["unit"]==c["unit"] and sorted(m["required_roles"])==sorted(c["required_roles"]),"Mapeo y contrato IFC incoherentes.")
        seen.add(key)
        before=selected["before_identity"];after=selected["after_identity"]
        require(before["guid"]==after["guid"]==m["guid"] and before["identity_status"]==after["identity_status"]=="unique"
                and before["ifc_class"]==after["ifc_class"] and type(before["step_id"]) is int and type(after["step_id"]) is int,"Identidad IFC seleccionada incoherente.")
        old,new=ifc_closure._values(selected["ifc_change"],m["unit"],m,allow_legacy=True)
        require((old,new)==(c["old"],c["new"]),"Valores del hecho IFC no coinciden con cambio declarado.")
    return result("ifc_closure_draft","Borrador de cambio desde IFC",r,"evidence_sha256","ifc_draft_not_approved",
                  [metric("Cambios mapeados (borrador)",len(changes))],refs,
                  "Mapeo documental explícito de hechos IFC a cambios propuestos. El contrato está sin aprobar; no se releyó el IFC ni se verificó cierre tabular o plano.")

def review_handoff(r):
    fields=("schema","archive_sha256","project","revision","package_type","source_file","source_sha256","sheets","item_count","evidence_count","priority_counts","limitations","queue_sha256","reviewer_self_reported","exported_at_utc","state_counts","entries","handoff_status","professional_approval","handoff_sha256")
    require(exact(r,fields) and r["schema"]=="internal-documentary-review/v1" and r["professional_approval"] is False and good(r["archive_sha256"]),"Formato de entrega de revisión interna no reconocido.")
    hashcheck(r,"handoff_sha256")
    items=[];states=Counter();priorities=Counter();seen=set();total=0
    for entry in r["entries"]:
        identity={key:entry[key] for key in ("category","level","discipline","source","source_sha256","reason","evidence_sha256")}
        state=entry["state"];priority=entry["priority"]
        require(state in ("pending","documentary_review_recorded","correction_requested","deferred") and priority in ("corregir","revisar","alcance")
                and entry["id"]==closure.digest(identity) and entry["id"] not in seen and isinstance(entry["evidence"],list)
                and len(entry["evidence"])==entry["count"] and closure.digest(entry["evidence"])==entry["evidence_sha256"],"Grupo o evidencia interna incoherente.")
        require(state!="documentary_review_recorded" or priority!="corregir","Bloqueo interno no se cierra por anotación.")
        require((state=="pending" and entry["note"]=="" and entry["assignee"]=="") or (state!="pending" and isinstance(entry["note"],str) and entry["note"].strip()
                 and (state=="documentary_review_recorded" or (isinstance(entry["assignee"],str) and entry["assignee"].strip()))),"Decisión interna sin nota o responsable.")
        seen.add(entry["id"]);states[state]+=1;priorities[priority]+=1;total+=entry["count"]
        items.append({k:v for k,v in entry.items() if k not in ("state","note","assignee","evidence")} | {"examples":entry["evidence"][:3]})
    pending=sum(v for k,v in states.items() if k!="documentary_review_recorded")
    require(r["state_counts"]==dict(states) and r["priority_counts"]==dict(priorities) and r["item_count"]==len(items) and r["evidence_count"]==total
            and r["handoff_status"]==("pending_documentary_actions" if pending else "documentary_notes_recorded"),"Conteos/estado de revisión interna incoherentes.")
    queue={k:v for k,v in r.items() if k not in ("reviewer_self_reported","exported_at_utc","state_counts","entries","handoff_status","professional_approval","handoff_sha256")} | {"items":items}
    hashcheck(queue,"queue_sha256")
    return result("internal_review_handoff","Revisión documental interna",r,"handoff_sha256",r["handoff_status"],
                  [metric("Grupos de evidencia",len(items)),metric("Registros",total),metric("Acciones pendientes",pending),metric("Notas registradas",states["documentary_review_recorded"])],
                  [ref("Emisión interna declarada",r["archive_sha256"]),ref("Cola documental",r["queue_sha256"])],
                  "Decisiones y notas declaradas por revisor, sin autenticación. Se comprobaron hashes de grupos y cola del recibo, no se reabrió la emisión interna ni se emitió aprobación.")

def verified_change_shape(c, allow_native=False):
    require(exact(c,("id","field","old","new","unit","required_roles"))
            and closure.token(c["id"]) and closure.token(c["field"])
            and all(closure.safe_text(c[k]) for k in ("old","new","unit")) and c["old"]!=c["new"]
            and isinstance(c["required_roles"],list) and c["required_roles"]
            and all(role in (closure.ROLES if allow_native else closure.ROLES-{"native_dxf"}) for role in c["required_roles"])
            and len(set(c["required_roles"]))==len(c["required_roles"]),
            "Cambio contractual del paquete de reverificación inválido.")

def packet_roles(proof, approved, outputs, allow_native=False):
    require(isinstance(proof,list),"Prueba de copias del paquete inválida.")
    if approved is None:
        require(not proof,"Cambio ausente en contrato no tiene copias atribuibles.")
        return 0,[]
    verified_change_shape(approved,allow_native)
    roles=set();native_rows=[]
    for row in proof:
        require(exact(row,("role","file","format","native_reference","output_sha256","output_bytes","observed_value","observed_unit","status",
                           "output_row_sha256","verified_output_row","prior_declared_observed","prior_declared_status","prior_input_sha256","original_document_reread")),
                "Formato de prueba de copia del paquete inválido.")
        role=row["role"];e=row["verified_output_row"]
        require(role in approved["required_roles"] and role not in roles and row["file"] in outputs
                and row["format"] in (("csv","xlsx","docx","dxf") if allow_native else ("csv","xlsx","docx")) and row["output_sha256"]==outputs[row["file"]]["sha256"]
                and row["output_bytes"]==outputs[row["file"]]["bytes"] and row["observed_value"]==approved["new"]
                and row["observed_unit"]==approved["unit"] and row["status"]=="already_current" and row["original_document_reread"] is (row["format"]=="dxf")
                and ((role=="native_dxf")== (row["format"]=="dxf"))
                and row["prior_declared_status"] in ("proposed","already_current") and row["prior_declared_observed"]==approved["old" if row["prior_declared_status"]=="proposed" else "new"]
                and good(row["prior_input_sha256"]) and good(row["output_row_sha256"]) and closure.digest(e)==row["output_row_sha256"]
                and (e["canonical_id"],e["field"],e["role"])==(approved["id"],approved["field"],role)
                and e["file"]==row["file"] and e.get("format","csv")==row["format"] and e["sha256"]==row["output_sha256"]
                and e["observed"]==row["observed_value"] and e["observed_unit"]==row["observed_unit"] and e["status"]==row["status"]
                and all(e[k]==approved[k] for k in ("old","new","unit"))
                and ledger.role_reference(e)==row["native_reference"],"Prueba de fila/copia no coincide con cambio y salida declarados.")
        if role=="native_dxf":dxf_row(e);native_rows.append(e)
        roles.add(role)
    require(roles==set(approved["required_roles"]),"Cobertura de copias declaradas incompleta.")
    return len(roles),native_rows

def ifc_reverification(r):
    fields=("schema","status","draft_evidence_sha256","recomputed_draft_sha256","comparison_sha256","sources",
            "closure_zip_sha256","closure_receipt_sha256","closure_contract_sha256","closure_outputs","draft_pin_supplied","contract_pin_supplied",
            "ifc_sources_reread","closure_output_files_reread","original_office_inputs_reread","identity_authenticated","professional_approval_verified",
            "all_draft_changes_match","all_approved_changes_linked","manual_declarations","coverage","mapped_changes","unlinked_approved_changes",
            "unsupported","limitations","evidence_packet_sha256")
    extended="native_dxf_original_reread" in r
    require(exact(r,set(fields)|({"native_dxf_original_reread"} if extended else set())) and r["schema"]=="ifc-closure-reverification/v1"
            and (not extended or type(r["native_dxf_original_reread"]) is bool),"Formato de reverificación IFC no reconocido.")
    allow_native=r.get("native_dxf_original_reread") is True
    hashcheck(r,"evidence_packet_sha256")
    require(all(good(r[k]) for k in ("draft_evidence_sha256","recomputed_draft_sha256","comparison_sha256","closure_zip_sha256","closure_receipt_sha256","closure_contract_sha256"))
            and r["draft_evidence_sha256"]==r["recomputed_draft_sha256"] and r["ifc_sources_reread"] is True
            and r["closure_output_files_reread"] is True and r["original_office_inputs_reread"] is False
            and r["identity_authenticated"] is False and r["professional_approval_verified"] is False
            and type(r["draft_pin_supplied"]) is bool and type(r["contract_pin_supplied"]) is bool,"Alcance o hashes declarados de reverificación incoherentes.")
    manual=r["manual_declarations"]
    require(exact(manual,("mapping_confirmed_in_draft","common_coordinates_declared","approval_declared_by","approval_reference","identity_authenticated"))
            and manual["mapping_confirmed_in_draft"] is True and type(manual["common_coordinates_declared"]) is bool
            and closure.safe_text(manual["approval_declared_by"]) and closure.safe_text(manual["approval_reference"]) and manual["identity_authenticated"] is False,
            "Declaraciones de mapeo/aprobación incoherentes.")
    require(isinstance(r["sources"],list) and len(r["sources"])==2,"Faltan las dos fuentes IFC declaradas.")
    sides=set();refs=[ref("Borrador IFC declarado",r["draft_evidence_sha256"]),ref("ZIP de cierre declarado",r["closure_zip_sha256"])]
    for source in r["sources"]:
        require(exact(source,("side","declared_filename","uploaded_filename","filename_matches","source_sha256","register_sha256","bytes"))
                and source["side"] in ("baseline","current") and source["side"] not in sides
                and isinstance(source["declared_filename"],str) and isinstance(source["uploaded_filename"],str)
                and source["filename_matches"] is (source["declared_filename"]==source["uploaded_filename"])
                and good(source["source_sha256"]) and good(source["register_sha256"]) and type(source["bytes"]) is int and 0<source["bytes"]<=16*1024*1024,
                "Inventario de fuentes IFC declarado inválido.")
        sides.add(source["side"]);refs.append(ref("IFC anterior declarado" if source["side"]=="baseline" else "IFC actual declarado",source["source_sha256"]))
    outputs=r["closure_outputs"]
    require(isinstance(outputs,dict) and 1<=len(outputs)<=closure.MAX_FILES and all(closure.FILE.fullmatch(n)
            and exact(v,("sha256","bytes")) and good(v["sha256"]) and type(v["bytes"]) is int and 0<v["bytes"]<=closure.MAX_BYTES for n,v in outputs.items()),
            "Inventario de copias de reverificación inválido.")
    native_names={n for n in outputs if n.lower().endswith(".dxf")}
    require(bool(native_names)==allow_native and len(native_names)<=1,"Declaración de fuente DXF original contradice inventario del paquete.")
    mapped=r["mapped_changes"];unlinked=r["unlinked_approved_changes"]
    require(isinstance(mapped,list) and 1<=len(mapped)<=closure.MAX_CHANGES and isinstance(unlinked,list) and len(unlinked)<=closure.MAX_CHANGES,"Cobertura de paquete excedida.")
    seen=set();approved_keys=set();matches=role_count=0;native_rows=[]
    for row in mapped:
        expected=row["expected"];approved=row["approved"];verified_change_shape(expected,allow_native)
        key=(expected["id"],expected["field"]);source=row["source_evidence"]
        require(key==(row["canonical_id"],row["field"]) and key not in seen and source["contract_change"]==expected
                and good(row["source_row_sha256"]) and row["source_row_sha256"]==row["recomputed_row_sha256"]==closure.digest(source)
                and row["ifc_fact_reproduced"] is True,"Fila de hecho IFC reproducido inconsistente.")
        seen.add(key);mapping=source["mapping"];before=source["before_identity"];after=source["after_identity"]
        require((mapping["id"],mapping["field"])==key and mapping["confirm_mapping"] is True and mapping["unit"]==expected["unit"]
                and sorted(mapping["required_roles"])==sorted(expected["required_roles"]) and before["guid"]==after["guid"]==mapping["guid"]
                and before["identity_status"]==after["identity_status"]=="unique" and before["ifc_class"]==after["ifc_class"]
                and type(before["step_id"]) is int and type(after["step_id"]) is int,"Mapeo de hecho IFC declarado contradictorio.")
        require(ifc_closure._values(source["ifc_change"],mapping["unit"],mapping,allow_legacy=True)==(expected["old"],expected["new"]),"Valor IFC declarado no coincide con mapeo.")
        if approved is None:
            status="missing_in_approved_contract";differing=[]
        else:
            verified_change_shape(approved,allow_native)
            require((approved["id"],approved["field"])==key,"Cambio aprobado no coincide con identidad mapeada.")
            approved_keys.add(key)
            differing=[k for k in ("old","new","unit","required_roles") if (sorted(expected[k])!=sorted(approved[k]) if k=="required_roles" else expected[k]!=approved[k])]
            status="mapping_changed" if differing else "exact_mapping_match"
        require(row["status"]==status and row["differing_fields"]==differing and row["output_proof_for_exact_ifc_mapping"] is (status=="exact_mapping_match"),"Estado de correspondencia del paquete contradictorio.")
        matches+=status=="exact_mapping_match";n,dxfs=packet_roles(row["closure_output_proof"],approved,outputs,allow_native);role_count+=n;native_rows.extend(dxfs)
    for row in unlinked:
        approved=row["approved"];verified_change_shape(approved,allow_native);key=(approved["id"],approved["field"])
        require(key not in seen and key not in approved_keys,"Cambio sin vínculo repetido o mapeado.")
        approved_keys.add(key);n,dxfs=packet_roles(row["closure_output_proof"],approved,outputs,allow_native);role_count+=n;native_rows.extend(dxfs)
    distinct_dxf_targets(native_rows)
    coverage={"draft_changes":len(mapped),"exact_mapping_matches":matches,"changed_or_missing_mappings":len(mapped)-matches,
              "unlinked_approved_changes":len(unlinked),"closure_contract_changes":len(approved_keys),"output_roles_rechecked":role_count}
    all_match=matches==len(mapped);all_linked=all_match and not unlinked
    status="all_exact_mappings_match" if all_linked else "matched_with_unlinked_changes" if all_match else "mapping_mismatch"
    require(r["coverage"]==coverage and r["all_draft_changes_match"] is all_match and r["all_approved_changes_linked"] is all_linked
            and r["status"]==status,"Conteos o estado de reverificación IFC contradictorios.")
    metrics=[metric("Mapeos IFC declarados",len(mapped)),metric("Correspondencias exactas declaradas",matches),metric("Mapeos cambiados o ausentes",len(mapped)-matches),
             metric("Cambios aprobados sin vínculo IFC",len(unlinked)),metric("Roles de salida que el paquete declara releídos",role_count)]
    scope="El paquete declara que se releyeron ambos IFC y las copias de salida; esta inspección sólo valida coherencia del JSON, hashes de filas, vínculos y conteos. No se recibieron IFC o ZIP, ni se autenticó autor, aprobación, evidencia vigente o plano."
    if allow_native:
        metrics.append(metric("Atributos DXF con fuente declarada releída",len(native_rows)))
        scope+=" El paquete declara relectura de fuente DXF original (no originales Office); aquí no se releyó ningún DXF."
    return result("ifc_closure_reverification","Paquete de reverificación IFC y cierre",r,"evidence_packet_sha256",status,metrics,refs,scope)


LITERAL_LIMITATIONS=[
    "Sólo celdas almacenadas del alcance explícito, no todo el documento, sin fórmula ni geometría.",
    "Identificadores y etiquetas de salida no autentican equivalencia profesional. El CSV separado requiere revisión/adopción expresa antes de usarse como registro de trabajo.",
    "No se copian fórmulas, estilos, encabezados combinados, contenidos fuera del rango ni valores visualmente formateados."
]
LITERAL_REVERIFY_LIMITATIONS=[
    "Se reproduce únicamente la selección declarada con los bytes de origen y CSV aportados, bajo los límites vigentes.",
    "El JSON se compara semánticamente de forma canónica; su archivo aportado se identifica también por SHA de bytes.",
    "No prueba autoría, autoridad del origen, completitud, equivalencia profesional, diseño ni aprobación; no adopta el derivado ni modifica archivos."
]
GATE_REVERIFY_LIMITATIONS=[
    "Reproduce exactamente el recibo estricto con los bytes suministrados, no autentica quién o cuándo lo generó.",
    "Coincidencia puede reproducir pendientes o archivos no verificables; no convierte un control con pendientes en estado conforme.",
    "El registro y vínculos/configuración siguen siendo declaraciones; no demuestra autoridad, alcance completo, visibilidad renderizada, equivalencia geométrica, diseño ni aprobación de emisión."
]


def literal_register_receipt(r):
    """Recognize producer proof shape; never replay original or inspect CSV."""
    from app.core import office_literal_reverify as lr
    counts=lr.validate_proof(r)
    hashcheck(r,"report_sha256")
    require(closure.digest(r["selection"])==r["selection_sha256"] and r["limitations"]==LITERAL_LIMITATIONS,
            "Alcance o hash de selección literal declarado contradictorio.")
    return result("office_literal_register","Procedencia declarada de CSV literal derivado",r,"report_sha256",
                  "literal_derivative_not_approved",
                  [metric("Filas seleccionadas declaradas",counts["selected_rows"]),metric("Columnas declaradas",counts["selected_columns"]),
                   metric("Celdas literales declaradas",counts["selected_cells"])],
                  [ref("Fuente original declarada",r["source_sha256"]),ref("Selección declarada",r["selection_sha256"]),
                   ref("CSV derivado declarado",r["derived_csv_sha256"])],
                  "Sólo se inspeccionó el JSON de procedencia. No se recibieron ni releyeron el original o CSV, ni se comprobaron sus valores. Etiquetas/alcance son declaraciones; un derivado parcial no es fuente autorizada ni aprobación y no se adopta al adjuntar.")


def literal_reverification_receipt(r):
    from app.core import office_literal_reverify as lr,office_literal_register as literal
    fields={"schema","status","uploaded_source_name","uploaded_derivative_name","uploaded_source_sha256","uploaded_source_bytes",
            "uploaded_derivative_sha256","uploaded_derivative_bytes","uploaded_proof_bytes_sha256","uploaded_proof_bytes",
            "reverified","failure","checks","declared_proof","reproduced_proof","verified_counts","source_modified",
            "source_authority_authenticated","professional_approval_inferred","derived_register_adopted","native_writeback_performed",
            "limitations","reverification_sha256"}
    require(exact(r,fields) and r["schema"]=="office-literal-reverification/v1","Formato de reverificación literal no reconocido.")
    hashcheck(r,"reverification_sha256")
    require(lr.valid_transport({"source_name":r["uploaded_source_name"],"derivative_name":r["uploaded_derivative_name"]},
                               [r["uploaded_source_bytes"],r["uploaded_derivative_bytes"],r["uploaded_proof_bytes"]])
            and all(good(r[k]) for k in ("uploaded_source_sha256","uploaded_derivative_sha256","uploaded_proof_bytes_sha256"))
            and all(r[k] is False for k in ("source_modified","source_authority_authenticated","professional_approval_inferred","derived_register_adopted","native_writeback_performed"))
            and r["limitations"]==LITERAL_REVERIFY_LIMITATIONS,
            "Límites, hashes o alcance declarado de reverificación literal incoherentes.")
    checks=r["checks"];declared=r["declared_proof"];reproduced=r["reproduced_proof"]
    require(exact(checks,lr.CHECKS) and all(type(v) is bool for v in checks.values()),"Controles de reverificación literal inválidos.")
    early=("proof_integrity","source_name_exact","source_bytes_match","derivative_declared_sha_match")
    late=("scope_reproduced","derivative_bytes_reproduced","semantic_provenance_reproduced")
    if declared is None:
        require(not any(checks.values()) and reproduced is None,"Procedencia ausente contradice controles declarados.")
        failure="proof_invalid_or_unsupported"
    else:
        require(exact(declared,("proof_report_sha256","selection_sha256")) and all(good(h) for h in declared.values()),"Huellas declaradas de procedencia inválidas.")
        failure=next((reason for key,reason in zip(early,("proof_integrity_mismatch","source_name_mismatch","source_bytes_mismatch","derivative_sha_mismatch")) if not checks[key]),None)
        if failure is not None:
            require(not any(checks[k] for k in late) and reproduced is None,"Verificación previa fallida contradice relectura declarada.")
        elif not checks["scope_reproduced"]:
            require(not checks["derivative_bytes_reproduced"] and not checks["semantic_provenance_reproduced"] and reproduced is None,
                    "Alcance bloqueado contradice reproducción declarada.")
            failure="source_scope_no_longer_admitted"
        else:
            require(exact(reproduced,("proof_report_sha256","derived_csv_sha256")) and all(good(h) for h in reproduced.values()),"Huellas de procedencia reproducida inválidas.")
            require(checks["derivative_bytes_reproduced"] is (reproduced["derived_csv_sha256"]==r["uploaded_derivative_sha256"])
                    and checks["semantic_provenance_reproduced"] is (reproduced["proof_report_sha256"]==declared["proof_report_sha256"])
                    and (not checks["semantic_provenance_reproduced"] or checks["derivative_bytes_reproduced"]),
                    "Hashes declarados de reproducción contradicen controles.")
            failure="rederived_csv_bytes_mismatch" if not checks["derivative_bytes_reproduced"] else "semantic_provenance_mismatch" if not checks["semantic_provenance_reproduced"] else None
    verified=failure is None
    require(r["reverified"] is verified and r["status"]==("literal_derivative_reverified" if verified else "literal_derivative_reverification_blocked")
            and r["failure"]==failure and verified==all(checks.values()),"Estado de reverificación literal contradictorio.")
    c=r["verified_counts"]
    metrics=[metric("Controles que el recibo declara coincidentes",sum(checks.values())),metric("Controles sin verificar declarados",len(checks)-sum(checks.values()))]
    if verified:
        require(exact(c,("selected_rows","selected_columns","selected_cells")) and all(count(v) for v in c.values())
                and 1<=c["selected_rows"]<=closure.MAX_ROWS+1 and 2<=c["selected_columns"]<=literal.MAX_FIELDS
                and c["selected_cells"]==c["selected_rows"]*c["selected_columns"]<=literal.MAX_SELECTED_CELLS,
                "Conteos declarados de celdas reproducidas contradictorios.")
        metrics.extend([metric("Filas que el recibo declara reproducidas",c["selected_rows"]),metric("Celdas que el recibo declara reproducidas",c["selected_cells"])])
    else:require(c is None,"Resultado bloqueado no declara conteos verificados.")
    refs=[ref("Fuente original aportada declarada",r["uploaded_source_sha256"]),
          ref("CSV derivado aportado declarado",r["uploaded_derivative_sha256"]),ref("Bytes de procedencia JSON declarados",r["uploaded_proof_bytes_sha256"])]
    if declared is not None:refs.append(ref("Procedencia interna declarada",declared["proof_report_sha256"]))
    if reproduced is not None:refs.append(ref("Procedencia reproducida declarada",reproduced["proof_report_sha256"]))
    return result("office_literal_reverification","Recibo de reverificación de CSV literal",r,"reverification_sha256",r["status"],metrics,refs,
                  "El recibo declara el resultado de una reproducción de alcance literal y CSV. Aquí sólo se comprobó el JSON y su coherencia; no se reabrió el original, CSV ni procedencia aportada, ni se autenticó autoridad o aprobación. Un resultado bloqueado sigue bloqueado. Adjuntar no adopta el derivado.")


def gate_source_reverification_receipt(r):
    from app.core import gate_source_reverification as replay
    fields={"schema","status","gate_status","pdf_identity_policy","source_artifact_bytes_reread","report_semantically_reproduced",
            "register_authority_authenticated","current_project_revision_verified","authorship_authenticated","professional_approval",
            "whole_drawing_content_verified","source_bindings","input_files","counts","limitations","proof_sha256"}
    require(exact(r,fields) and r["schema"]=="gate-source-reverification/v1" and r["status"]=="strict_gate_report_reproduced"
            and r["pdf_identity_policy"] in gate.SUPPORTED_PDF_IDENTITY_POLICIES and r["source_artifact_bytes_reread"] is True and r["report_semantically_reproduced"] is True
            and all(r[k] is False for k in ("register_authority_authenticated","current_project_revision_verified","authorship_authenticated","professional_approval","whole_drawing_content_verified"))
            and r["limitations"]==GATE_REVERIFY_LIMITATIONS,"Alcance declarado de replay de control no admitido.")
    hashcheck(r,"proof_sha256")
    b=r["source_bindings"]
    require(exact(b,("receipt_file_sha256","gate_report_sha256","replayed_report_sha256","register_sha256","bindings_sha256","config_sha256"))
            and all(good(h) for h in b.values()) and b["gate_report_sha256"]==b["replayed_report_sha256"],
            "Huellas declaradas de replay de control contradictorias.")
    files=r["input_files"]
    require(isinstance(files,list) and 1<=len(files)<=12,"Inventario original declarado fuera de límites.")
    names=set();total=0
    for f in files:
        require(exact(f,("filename","sha256","bytes")) and (gate.safe_name(f["filename"],".pdf") or gate.safe_name(f["filename"],".dxf"))
                and f["filename"].casefold() not in names and good(f["sha256"]) and type(f["bytes"]) is int and 0<f["bytes"]<=gate.MAX_FILE,
                "Inventario original declarado inválido.")
        names.add(f["filename"].casefold());total+=f["bytes"]
    require(total<replay.MAX_TOTAL,"Tamaño de originales declarados fuera de límites.")
    c=r["counts"]
    require(exact(c,("expected","metadata_verified","review_required","unmapped_pages_layouts","unsupported_files")) and all(count(v) for v in c.values())
            and 1<=c["expected"]<=gate.MAX_ROWS and c["expected"]==c["metadata_verified"]+c["review_required"] and c["unsupported_files"]<=len(files),
            "Conteos de replay de control incoherentes.")
    status="document_metadata_review_required" if c["review_required"] or c["unmapped_pages_layouts"] or c["unsupported_files"] else "document_metadata_verified"
    require(r["gate_status"]==status,"Estado de control reproducido contradictorio.")
    declared_status="strict_gate_replay_with_pending_declared" if status=="document_metadata_review_required" else "strict_gate_replay_metadata_match_declared"
    refs=[ref("Recibo de control declarado",b["receipt_file_sha256"]),ref("Informe reproducido declarado",b["replayed_report_sha256"]),
          ref("Registro declarado",b["register_sha256"]),ref("Vínculos declarados",b["bindings_sha256"]),ref("Configuración declarada",b["config_sha256"])]
    refs.extend(ref("Original declarado "+f["filename"],f["sha256"]) for f in files)
    return result("gate_source_reverification","Recibo de replay de fuentes originales PDF/DXF",r,"proof_sha256",declared_status,
                  [metric("Originales que el recibo declara releídos",len(files)),metric("Láminas declaradas",c["expected"]),
                   metric("Coincidencias de metadatos declaradas",c["metadata_verified"]),metric("Pendientes declarados",c["review_required"]),
                   metric("Páginas/layouts sin vínculo declarados",c["unmapped_pages_layouts"]),metric("Archivos no verificables declarados",c["unsupported_files"])],refs,
                  "El recibo declara replay exacto de un control estricto, que puede reproducir coincidencias o pendientes. Aquí sólo se leyó el JSON: no se recibieron PDF/DXF, registro, vínculos o recibo original; no se verificó su autoridad, vigencia, contenido del plano o aprobación. Un replay de pendientes no convierte los originales en conformes.")


def review_archive_replay_receipt(r):
    from app.core import release_review_archive as archive,release_review_package as package
    fields=("schema","status","archive_sha256","archive_bytes","package_manifest_sha256","ledger_manifest_sha256",
            "exact_archive_bytes_reproduced","counts","members","gate_originals_reread","current_project_revision_verified",
            "authorship_authenticated","professional_approval","submission_performed","limitations","replay_sha256")
    require(exact(r,fields) and r["schema"]=="release-review-archive-replay/v1","Formato de constancia de replay no reconocido.")
    hashcheck(r,"replay_sha256")
    require(all(good(r[k]) for k in ("archive_sha256","package_manifest_sha256","ledger_manifest_sha256"))
            and count(r["archive_bytes"]) and 0<r["archive_bytes"]<=archive.MAX_ARCHIVE
            and r["exact_archive_bytes_reproduced"] is True
            and all(r[k] is False for k in ("gate_originals_reread","current_project_revision_verified","authorship_authenticated","professional_approval","submission_performed")),
            "Alcance o huellas declaradas del replay incoherentes.")
    require(r["limitations"]==["Sólo se reprodujo el paquete aportado; no se autentica al emisor ni se verifica vigencia del proyecto.",
                             "No se aportan ni releen los PDF/DXF originales vinculados por el control. No se revisó contenido de planos.",
                             "El estado bloqueado o pendiente se conserva; no se adjunta, aprueba ni presenta automáticamente."],
            "Limitaciones de replay alteradas.")
    members=r["members"];bounds=(*package.LIMITS,package.MAX_CHECKLIST,archive.MAX_MANIFEST)
    require(isinstance(members,list) and len(members)==len(package.ALL_MEMBERS),"Inventario de replay incompleto.")
    for m,name,limit in zip(members,package.ALL_MEMBERS,bounds):
        require(exact(m,("name","bytes","sha256")) and m["name"]==name and good(m["sha256"])
                and count(m["bytes"]) and 0<m["bytes"]<=limit,"Miembro declarado del ZIP inválido.")
    # The canonical producer emits stored members with no extra/comment and
    # one central/local header per entry. This is declared shape, not replay.
    require(r["archive_bytes"]==22+sum(76+2*len(m["name"].encode("ascii"))+m["bytes"] for m in members),
            "Tamaño de ZIP declarado contradictorio.")
    c=r["counts"]
    require(exact(c,("changes","role_checks","sheet_links","metadata_matched_links","drawing_content_reviewed","blockers"))
            and all(count(v) for v in c.values()) and 1<=c["changes"]<=closure.MAX_CHANGES
            and c["changes"]<=c["role_checks"]<=4*c["changes"]
            and c["metadata_matched_links"]<=c["sheet_links"]<=ledger.MAX_EDGES
            and c["drawing_content_reviewed"]==0 and c["blockers"]<=1+c["changes"]+c["sheet_links"],
            "Conteos declarados de replay incoherentes.")
    # Every unmatched linked sheet emits exactly one blocker, every
    # change with no linked sheet emits one, and the gate contributes 0/1.
    # The JSON has no per-change links, so only the feasible interval can
    # be established here; never infer which change or gate was blocked.
    unmatched=c["sheet_links"]-c["metadata_matched_links"]
    missing_min=max(0,c["changes"]-c["sheet_links"])
    missing_max=c["changes"]-(1 if c["sheet_links"] else 0)
    require(unmatched+missing_min<=c["blockers"]<=unmatched+missing_max+1,
            "Bloqueos declarados de replay contradictorios.")
    expected="review_archive_reproduced_blocked" if c["blockers"] else "review_archive_reproduced_pending"
    require(r["status"]==expected and (c["blockers"]>0 or c["metadata_matched_links"]==c["sheet_links"]>=c["changes"]),
            "Estado de replay declarado contradictorio.")
    return result("review_archive_replay","Constancia de replay de paquete archivado",r,"replay_sha256",expected,
                  [metric("Cambios declarados",c["changes"]),metric("Vínculos declarados",c["sheet_links"]),
                   metric("Bloqueos declarados",c["blockers"]),metric("Contenido de planos revisado",0)],
                  [ref("ZIP declarado",r["archive_sha256"]),ref("Manifiesto de paquete declarado",r["package_manifest_sha256"]),
                   ref("Expediente declarado",r["ledger_manifest_sha256"]),*[ref(m["name"],m["sha256"]) for m in members]],
                  "El recibo declara reproducción previa del paquete archivado. Aquí sólo se inspeccionó el JSON y su estructura; no se recibió ni reabrió el ZIP, sus miembros ni los originales del control, no se autenticó origen, vigencia, firma o aprobación. Adjuntar conserva únicamente evidencia recibida.")



def document_review_declaration_receipt(r):
    from datetime import date
    from app.core import document_review_declarations as declarations,release_review_archive as archive,release_review_package as package
    fields=("schema","status","baseline","declaration_file_sha256","counts","rows","ledger_exactly_reproduced",
            "gate_original_source_bytes_reread","drawing_content_independently_verified","reviewer_identity_authenticated",
            "professional_approval","submission_performed","project_review_status_changed","impact_scope_complete_verified","limitations","receipt_sha256")
    require(exact(r,fields) and r["schema"]=="document-review-declaration-receipt/v1" and r["status"]=="received_only_human_declarations",
            "Formato de declaraciones humanas no reconocido.")
    hashcheck(r,"receipt_sha256")
    require(r["ledger_exactly_reproduced"] is True and good(r["declaration_file_sha256"]) and all(r[k] is False for k in (
        "gate_original_source_bytes_reread","drawing_content_independently_verified","reviewer_identity_authenticated","professional_approval",
        "submission_performed","project_review_status_changed","impact_scope_complete_verified")),"Alcance de declaraciones humanas contradictorio.")
    require(r["limitations"]==["Declaraciones humanas de contenido por lámina explícitamente afectada; no verificación independiente de notas ni referencias declaradas.",
                               "El expediente se reproduce con los cinco archivos exactos aportados; originales del control PDF/DXF no se reciben ni releen.",
                               "No implica aprobación profesional, autenticación, estado de proyecto revisado, emisión, entrega ni cobertura de impacto completa."],"Limitaciones de declaraciones alteradas.")
    baseline=r["baseline"];base_fields={"ledger_file_sha256","ledger_manifest_sha256","ledger_source_bindings"}
    require(isinstance(baseline,dict) and set(baseline) in (base_fields,base_fields|{"review_archive"}) and all(good(baseline[k]) for k in ("ledger_file_sha256","ledger_manifest_sha256")),"Expediente declarado inválido.")
    binds=baseline["ledger_source_bindings"]
    require(exact(binds,("closure_archive_sha256","closure_receipt_sha256","gate_json_sha256","gate_report_sha256","current_register_sha256","mapping_csv_sha256")) and all(good(v) for v in binds.values()),"Vínculos de fuentes declarados inválidos.")
    if "review_archive" in baseline:
        a=baseline["review_archive"]
        require(exact(a,("archive_sha256","archive_bytes","package_manifest_sha256")) and good(a["archive_sha256"]) and good(a["package_manifest_sha256"]) and type(a["archive_bytes"]) is int and 22+sum(77+2*len(n.encode("ascii")) for n in package.ALL_MEMBERS)<=a["archive_bytes"]<=archive.MAX_ARCHIVE,"ZIP declarado inválido.")
    rows=r["rows"];require(isinstance(rows,list) and 1<=len(rows)<=min(ledger.MAX_EDGES,gate.MAX_ROWS),"Inventario de declaraciones inválido.")
    ids=set();sheets=set();file_hashes={};locators=set();global_changes={};links=0
    row_fields=("row_id","sheet_id","revision","discipline","source_locators","affected_changes","reviewer_declared","date_declared","decision","note","evidence_ref_declared","evidence_locators_declared")
    sheet_fields=("sheet_id","revision","discipline","source_locators","affected_changes")
    for row in rows:
        require(exact(row,row_fields) and good(row["row_id"]) and row["row_id"] not in ids and gate.token(row["sheet_id"]) and row["sheet_id"].casefold() not in sheets and gate.token(row["revision"]) and row["discipline"] in gate.DISCIPLINES,"Identidad de declaración/lámina inválida o duplicada.")
        ids.add(row["row_id"]);sheets.add(row["sheet_id"].casefold())
        require(row["row_id"]==ledger.digest({"baseline":baseline,"sheet":{k:row[k] for k in sheet_fields}}),"Identidad de fila declarada no coincide.")
        refs=row["source_locators"];require(isinstance(refs,list) and 1<=len(refs)<=2,"Localizadores de fuente declarados inválidos.")
        formats=[]
        for ref_row in refs:
            fmt=ref_row.get("format");require(fmt in ("pdf","dxf"),"Formato de localizador inválido.")
            field="page" if fmt=="pdf" else "layout"
            require(exact(ref_row,("format","filename","file_sha256",field)) and gate.safe_name(ref_row["filename"],"."+fmt) and good(ref_row["file_sha256"]),"Fuente declarada inválida.")
            loc=ref_row[field];require(type(loc) is int and 1<=loc<=100 if fmt=="pdf" else declarations.literal(loc,80),"Página/layout declarado inválido.")
            name=ref_row["filename"];key=(name.casefold(),loc if fmt=="pdf" else loc.casefold())
            require(key not in locators and file_hashes.get(name.casefold(),(name,ref_row["file_sha256"]))==(name,ref_row["file_sha256"]),"Fuentes/locadores declarados contradictorios.")
            locators.add(key);file_hashes[name.casefold()]=(name,ref_row["file_sha256"]);formats.append(fmt)
        require(formats in (["pdf"],["dxf"],["pdf","dxf"]) and len(file_hashes)<=12,"Inventario de fuentes declaradas inválido.")
        chosen=row["evidence_locators_declared"];allowed={declarations.canonical(x) for x in refs}
        require(isinstance(chosen,list) and 1<=len(chosen)<=len(allowed),"Selección de evidencia declarada inválida.")
        picked=[declarations.canonical(x) for x in chosen]
        require(len(set(picked))==len(picked) and set(picked)<=allowed,"Selección de evidencia fuera del alcance declarado.")
        changes=row["affected_changes"];require(isinstance(changes,list) and 1<=len(changes)<=closure.MAX_CHANGES,"Cambios afectados declarados inválidos.")
        keys=[]
        for c in changes:
            require(exact(c,("canonical_id","field","old","new","unit")) and closure.token(c["canonical_id"]) and closure.token(c["field"]) and all(closure.safe_text(c[k]) for k in ("old","new","unit")) and c["old"]!=c["new"],"Cambio afectado declarado inválido.")
            k=(c["canonical_id"],c["field"]);require(global_changes.get(k,c)==c,"Cambio declarado contradictorio entre láminas.")
            keys.append(k);global_changes[k]=c;links+=1
        require(keys==sorted(set(keys)) and len(global_changes)<=closure.MAX_CHANGES and links<=ledger.MAX_EDGES,"Población de cambios declarados incoherente.")
        require(row["decision"] in declarations.DECISIONS and declarations.literal(row["reviewer_declared"],120) and declarations.literal(row["note"],500) and declarations.literal(row["evidence_ref_declared"],300),"Declaración humana incompleta o decisión no admitida.")
        d=row["date_declared"];require(isinstance(d,str) and len(d)==10 and date.fromisoformat(d).isoformat()==d,"Fecha declarada inválida.")
    require([row["row_id"] for row in rows]==sorted(ids),"Orden de declaraciones incoherente.")
    counts=r["counts"];expected=Counter(row["decision"] for row in rows)
    require(isinstance(counts,dict) and all(type(v) is int and v>0 for v in counts.values()) and counts==expected,"Conteos de declaraciones contradictorios.")
    references=[ref("Expediente original declarado",baseline["ledger_file_sha256"]),ref("Manifiesto de expediente declarado",baseline["ledger_manifest_sha256"]),ref("Declaraciones originales declaradas",r["declaration_file_sha256"])]
    if "review_archive" in baseline:references.append(ref("ZIP de revisión declarado",baseline["review_archive"]["archive_sha256"]))
    references.extend(ref(k,v) for k,v in binds.items())
    return result("document_review_declarations","Declaraciones humanas por lámina",r,"receipt_sha256",r["status"],
                  [metric("Láminas con declaración",len(rows)),metric("Contenido revisado según declaración",counts.get("reviewed_content_declared",0)),
                   metric("Corrección requerida declarada",counts.get("correction_required",0)),metric("Pendientes declarados",counts.get("pending",0))],references,
                  "Sólo se inspeccionó el JSON autocontenido y su estructura. No se recibió ni reprodujo el ZIP, expediente, declaraciones originales o PDF/DXF; no se comprueba que la persona revisó el contenido ni se autentica su identidad, vigencia o aprobación. Adjuntar conserva evidencia recibida, no revisión o presentación.")



def specialty_portable_receipt(r):
    # Only compact JSON is supplied. Never call archive/DXF/IFC/PDF reader.
    from app.core import large_specialty as specialty,large_specialty_compare as compare
    from app.core.plan_compiler import PAPERS
    fields=("schema","status","archive","source_reference","manifest_sha256","draft_schema","ifc_schema","declared_config","displayed_ifc_level","nominal_extent_m","segment_content_sha256","counts","boundaries","limitations","receipt_sha256")
    require(exact(r,fields) and r["schema"]=="large-specialty-portable-receipt/v1" and r["status"]=="documentary_draft_review_required","Formato de recibo de especialidad no reconocido.")
    hashcheck(r,"receipt_sha256")
    true_fields=("zip_member_bytes_hash_checked","declared_manifest_consistency_checked","dxf_line_identity_segments_and_nominal_viewport_reread","pdf_member_hash_and_header_checked")
    false_fields=("pdf_vectors_reread","original_ifc_bytes_reread","source_geometry_verified","current_project_revision_verified","authorship_authenticated","professional_approval","whole_level_coverage_verified","design_inferred")
    b=r["boundaries"];require(exact(b,(*true_fields,*false_fields)) and all(b[k] is True for k in true_fields) and all(b[k] is False for k in false_fields),"Alcance declarado de especialidad contradictorio.")
    require(r["limitations"]==["Local exact ZIP/DXF consistency only. References are declared by the archive; hashes are not signatures.","No original IFC or PDF drawing vectors reread; no engineering geometry, design, visibility or approval verified.","Attach as received evidence only; independently confirm project revision and retain exact archive separately."],"Límites declarados de especialidad alterados.")
    a=r["archive"];require(exact(a,("bytes","sha256","members")) and good(a["sha256"]) and type(a["bytes"]) is int and 22<a["bytes"]<=specialty.MAX_PACKAGE,"ZIP de especialidad declarado inválido.")
    names=("manifest.json","specialty.dxf","specialty.pdf");members=a["members"];require(exact(members,names),"Inventario declarado de especialidad inválido.")
    for m in members.values():
        require(exact(m,("bytes","sha256")) and type(m["bytes"]) is int and 0<m["bytes"]<=specialty.MAX_PACKAGE and good(m["sha256"]),"Miembro declarado de especialidad inválido.")
    # Only uncompressed member lengths are declared. Do not infer compression
    # ratio, exact archive bytes, or CRC from them. ZIP envelope minimum still
    # follows from the fixed simple three-member structure of the producer.
    min_zip=22+sum(76+2*len(n)+1 for n in names)
    require(min_zip<=a["bytes"] and members["specialty.pdf"]["bytes"]>=len(b"%PDF-") and sum(m["bytes"] for m in members.values())<=specialty.MAX_PACKAGE,"Tamaños declarados de especialidad incoherentes.")
    source=r["source_reference"];require(exact(source,("filename","sha256")) and isinstance(source["filename"],str) and re.fullmatch(r"[A-Za-z0-9 .()_-]{1,120}\.ifc",source["filename"],re.I) and good(source["sha256"]) and good(r["manifest_sha256"]) and good(r["segment_content_sha256"]),"Referencias de especialidad inválidas.")
    cfg=specialty.validate_request(r["declared_config"]);expanded=cfg["schema"]==specialty.SPACE_SCHEMA
    require(r["draft_schema"]==(compare.EXPANDED if expanded else compare.DIRECT) and compare.step_ok(cfg["storey_step_id"]) and isinstance(r["ifc_schema"],str) and re.fullmatch(r"IFC[0-9][A-Z0-9_]{0,35}",r["ifc_schema"]) and isinstance(r["displayed_ifc_level"],str) and specialty.LEVEL.fullmatch(r["displayed_ifc_level"]),"Alcance de nivel declarado incoherente.")
    # Use only installed schema declarations, never an IFC file or parser.
    identities=compare.DeclaredIdentities(r["ifc_schema"])
    identities.add({"step_id":cfg["storey_step_id"],"guid":cfg["storey_guid"],"type":"IfcBuildingStorey"})
    e=r["nominal_extent_m"];require(isinstance(e,list) and len(e)==4 and all(compare.point_number(v) for v in e) and e[0]<=e[2] and e[1]<=e[3] and (e[0]<e[2] or e[1]<e[3]),"Extensión nominal declarada en metros inválida.")
    pw,ph=PAPERS[cfg["paper"]];require((e[2]-e[0])*1000/cfg["scale"]<=pw-30 and (e[3]-e[1])*1000/cfg["scale"]<=ph-72,"Extensión declarada no cabe en papel/escala nominal.")
    c=r["counts"];population=("selected_elements","included_elements","selected_omitted","unselected_elements","excluded_opening_elements","model_ifc_elements_total","direct_selected","direct_included","direct_omitted","space_descendant_selected","space_descendant_included","space_descendant_omitted")
    require(exact(c,(*population,"declared_mesh_triangles","projected_dxf_segments")) and all(compare.count_ok(c[k],compare.MAX_ELEMENTS) for k in population) and compare.count_ok(c["declared_mesh_triangles"],500000) and compare.count_ok(c["projected_dxf_segments"],compare.MAX_SEGMENTS),"Conteos de especialidad declarados inválidos.")
    require(0<c["included_elements"]<=c["selected_elements"]<=3500 and c["included_elements"]+c["selected_omitted"]==c["selected_elements"]
            and c["selected_elements"]+c["unselected_elements"]+c["excluded_opening_elements"]==c["model_ifc_elements_total"]
            and c["direct_included"]+c["direct_omitted"]==c["direct_selected"] and c["space_descendant_included"]+c["space_descendant_omitted"]==c["space_descendant_selected"]
            and c["direct_selected"]+c["space_descendant_selected"]==c["selected_elements"] and c["direct_included"]+c["space_descendant_included"]==c["included_elements"] and c["direct_omitted"]+c["space_descendant_omitted"]==c["selected_omitted"]
            and (expanded or all(c[k]==0 for k in ("space_descendant_selected","space_descendant_included","space_descendant_omitted")))
            and c["declared_mesh_triangles"]>=c["included_elements"] and c["projected_dxf_segments"]>=c["included_elements"],"Conteos de especialidad declarados contradictorios.")
    scope=(f"Alcance declarado: {'nivel directo + espacios explícitos' if expanded else 'nivel directo'}; nivel IFC {r['displayed_ifc_level']} (STEP {cfg['storey_step_id']}), {cfg['discipline']}, {cfg['mode']}, papel {cfg['paper']} escala 1:{cfg['scale']}. Banda y extensión declaradas en metros, sin verificar unidad de fuente. "
           "Sólo se inspeccionó el JSON: no se recibió ni reabrió ZIP, manifiesto, IFC, DXF o PDF. El recibo declara comprobaciones locales previas, no autentica fuente, vigencia, geometría, cobertura total, diseño o aprobación. Adjuntar conserva evidencia recibida.")
    metrics=[metric(label,c[k]) for label,k in (("Elementos seleccionados declarados","selected_elements"),("Incluidos declarados","included_elements"),("Omitidos seleccionados declarados","selected_omitted"),("No seleccionados declarados","unselected_elements"),("Aberturas excluidas declaradas","excluded_opening_elements"),("Incluidos directos declarados","direct_included"),("Incluidos de espacios declarados","space_descendant_included"),("Segmentos DXF declarados","projected_dxf_segments"))]
    references=[ref("IFC original declarado",source["sha256"]),ref("ZIP declarado",a["sha256"]),ref("Manifiesto canónico declarado",r["manifest_sha256"]),ref("Contenido de segmentos declarado",r["segment_content_sha256"]),*[ref(n,members[n]["sha256"]) for n in names]]
    return result("large_specialty_portable","Borrador de especialidad IFC declarado",r,"receipt_sha256",r["status"],metrics,references,scope)



def full_contract_operator_receipt(r):
    # Compact declaration only: do not open a ZIP or invoke compiler replay.
    from app.core import contract_full_operator as operator,contract_full_reissue as full,draft_contract as dc
    fields=("schema","status","operator_plan_file","operator_confirmation_sha256","inputs","full_archive","manifest_sha256","core_confirmation_sha256","baseline_revision","current_revision","current_contract_sha256","counts","explicit_retirement","full_archive_bytes_reproduced","active_origin_artifacts_replayed","prior_delta_member_bytes_compared","professional_approval","authorship_authenticated","current_project_revision_verified","submission_performed","design_inferred","previous_archive_mutation_performed","limitations","receipt_sha256")
    require(exact(r,fields) and r["schema"]==operator.RECEIPT and r["status"]=="documentary_review_required","Formato de recibo de reemisión completa no reconocido.")
    hashcheck(r,"receipt_sha256")
    require(all(r[k] is True for k in ("full_archive_bytes_reproduced","active_origin_artifacts_replayed","prior_delta_member_bytes_compared")) and all(r[k] is False for k in ("professional_approval","authorship_authenticated","current_project_revision_verified","submission_performed","design_inferred","previous_archive_mutation_performed")),"Alcance declarado de reemisión contradictorio.")
    require(r["limitations"]==["Exact bytes reproduced from supplied local archives and declared standalone contracts; a self-digest is not a signature or authenticated history.","Active origin compiler replay and prior/delta byte comparison are bounded documentary checks, not physical design, general CAD/PDF visual equivalence or professional approval.","Keep exact inputs, plan and output separately; attach as received evidence only."],"Límites declarados de reemisión alterados.")
    require(all(good(r[k]) for k in ("operator_confirmation_sha256","manifest_sha256","core_confirmation_sha256","current_contract_sha256")),"Huellas declaradas de reemisión inválidas.")
    require(dc.key(r["baseline_revision"]) and dc.key(r["current_revision"]) and r["baseline_revision"]!=r["current_revision"],"Revisiones declaradas inválidas o iguales.")
    def identity(o,cap,minimum=1):return exact(o,("bytes","sha256")) and type(o["bytes"]) is int and minimum<=o["bytes"]<=cap and good(o["sha256"])
    inputs=r["inputs"];require(exact(inputs,("previous_zip","current_contract_raw","delta_zip","retirement_declaration_raw")) and identity(inputs["previous_zip"],full.MAX_ARCHIVE,23) and identity(inputs["delta_zip"],full.MAX_ARCHIVE,23) and identity(inputs["current_contract_raw"],full.MAX_CONTRACT) and (inputs["retirement_declaration_raw"] is None or identity(inputs["retirement_declaration_raw"],operator.MAX_RETIRE)) and identity(r["operator_plan_file"],operator.MAX_PLAN) and identity(r["full_archive"],full.MAX_ARCHIVE,23),"Identidad/tamaño declarado de entradas o ZIP inválido.")
    require(len({inputs["previous_zip"]["sha256"],inputs["delta_zip"]["sha256"],r["full_archive"]["sha256"]})==3,"Identidades de archivo declaradas contradictorias.")
    c=r["counts"];require(exact(c,("active_sheets","prior_sheets_preserved","delta_sheets_included","active_origin_contracts","retired_sheets")) and all(type(v) is int and 0<=v<=full.MAX_SHEETS for v in c.values()) and 1<=c["active_sheets"]<=full.MAX_SHEETS and c["prior_sheets_preserved"]+c["delta_sheets_included"]==c["active_sheets"] and c["prior_sheets_preserved"]+c["retired_sheets"]<=full.MAX_SHEETS,"Conteos de láminas declarados contradictorios.")
    # Current delta contributes exactly one active origin if nonempty; old
    # retained sheets can have one through min(retained, MAX_ORIGINS) origins.
    prior=c["prior_sheets_preserved"];delta=c["delta_sheets_included"];origins=c["active_origin_contracts"]
    require((int(prior>0)+int(delta>0))<=origins<=min(full.MAX_ORIGINS,prior+int(delta>0),c["active_sheets"]),"Conteos de orígenes declarados contradictorios.")
    retired=r["explicit_retirement"];require(isinstance(retired,list) and len(retired)==c["retired_sheets"] and all(isinstance(k,list) and len(k)==2 and isinstance(k[0],str) and re.fullmatch(r'[A-Za-z0-9_-]{1,48}',k[0]) and k[1] in dc.DISCIPLINES for k in retired) and retired==sorted(retired) and len(set(tuple(k) for k in retired))==len(retired) and (not retired or inputs["retirement_declaration_raw"] is not None),"Retiro explícito declarado incoherente.")
    levels={k[0] for k in retired};require(len(levels)<=8 and len({x.casefold() for x in levels})==len(levels),"Niveles de retiro declarados imposibles para el contrato previo.")
    # No member inventory is present in this compact receipt. Use only lower
    # bound from known minimum number of simple ZIP members; do not infer
    # byte preservation, compression ratio or actual origin identity.
    # Both local and central records repeat names; every accepted member is
    # nonempty. Shortest possible artifact path is one-letter level + "otra".
    def zip_min(sheets,metadata):
        return 22+sheets*sum(77+2*len(n) for n in full.path_names("a","otra"))+sum(77+2*len(n) for n in metadata)
    require(r["full_archive"]["bytes"]>=zip_min(c["active_sheets"],[full.CURRENT,full.BASELINE,full.MANIFEST,full.REVIEW]+["origins/"+"a"*64+".json"]*origins),"Tamaño declarado del archivo completo imposible para su inventario mínimo.")
    require(inputs["previous_zip"]["bytes"]>=zip_min(max(1,prior+c["retired_sheets"]),[full.CURRENT,"review.json"]) and inputs["delta_zip"]["bytes"]>=zip_min(delta,["revision-review.json","current-contract.json"]),"Tamaño declarado de ZIP anterior o delta imposible para su inventario mínimo.")
    require(inputs["retirement_declaration_raw"] is None or inputs["retirement_declaration_raw"]["bytes"]>=len(full.canonical(retired)),"Tamaño declarado de retiros imposible para su alcance.")
    # Known exact field subsets provide conservative minimum JSON lengths;
    # these are not reconstructed missing plans or contracts.
    require(inputs["current_contract_raw"]["bytes"]>=len(full.canonical({"schema":dc.SCHEMA,"revision":r["current_revision"]})) and r["operator_plan_file"]["bytes"]>=len(full.canonical({"schema":operator.SCHEMA,"status":r["status"],"inputs":inputs,"operator_confirmation_sha256":r["operator_confirmation_sha256"]})),"Tamaño declarado de contrato o plan imposible para sus campos conocidos.")

    scope=(f"Reemisión documental declarada {r['baseline_revision']} → {r['current_revision']}. Retiros explícitos declarados: "
           + (", ".join(f"{l} / {d}" for l,d in retired) if retired else "ninguno")
           + ". Sólo se inspeccionó el JSON y su estructura. No se recibió ni reprodujo el ZIP completo, anterior, delta, contratos o plan de operador. Las comprobaciones de bytes y orígenes son declaraciones previas, no verificación de autoría, vigencia, fidelidad visual, diseño o aprobación. Adjuntar conserva evidencia recibida.")
    metrics=[metric(label,c[k]) for label,k in (("Láminas activas declaradas","active_sheets"),("Láminas previas conservadas declaradas","prior_sheets_preserved"),("Láminas delta incluidas declaradas","delta_sheets_included"),("Orígenes activos declarados","active_origin_contracts"),("Retiros explícitos declarados","retired_sheets"))]
    references=[ref("ZIP anterior declarado",inputs["previous_zip"]["sha256"]),ref("Contrato actual crudo declarado",inputs["current_contract_raw"]["sha256"]),ref("ZIP delta declarado",inputs["delta_zip"]["sha256"])]
    if inputs["retirement_declaration_raw"] is not None:references.append(ref("Declaración de retiros cruda",inputs["retirement_declaration_raw"]["sha256"]))
    references.extend([ref("Plan de operador declarado",r["operator_plan_file"]["sha256"]),ref("Confirmación de operador declarada",r["operator_confirmation_sha256"]),ref("ZIP completo declarado",r["full_archive"]["sha256"]),ref("Manifiesto declarado",r["manifest_sha256"]),ref("Confirmación del núcleo declarada",r["core_confirmation_sha256"]),ref("Contrato actual canónico declarado",r["current_contract_sha256"])])
    return result("full_contract_operator","Recibo de reemisión completa documental",r,"receipt_sha256",r["status"],metrics,references,scope)


def inspect(blob):
    try:
        r=ledger.decode(blob)
        require(isinstance(r,dict),"Se esperaba un objeto JSON de recibo.")
        schema=r.get("schema");status=r.get("status")
        if schema in ("office-literal-register/v1","office-literal-reverification/v1"):
            from app.core.office_literal_reverify import strict_decode
            r=strict_decode(blob)
            out=literal_register_receipt(r) if schema=="office-literal-register/v1" else literal_reverification_receipt(r)
        elif schema=="mixed-native-historical-current-review-receipt/v1":
            from app.core.mixed_historical_receipt_inspection import inspect as mixed_historical_receipt
            out=mixed_historical_receipt(blob)
        elif schema=="imported-draft-order-delta-receipt/v1":
            from app.core.imported_order_receipt_inspection import inspect as imported_order_receipt
            out=imported_order_receipt(blob)
        elif schema=="large-selected-ifc-native-receipt/v1":
            from app.core.large_selected_native_receipt_inspection import inspect as selected_native_receipt
            out=selected_native_receipt(blob)
        elif schema in ("drawing-production-work-order-receipt/v1","declared-ifc-native-receipt/v1","declared-ifc-native-literal-tags-receipt/v1"):
            from app.core.native_draft_receipt_inspection import inspect as native_receipt
            from app.core.drawing_production_work_order import MAX_RECEIPT,decode
            out=native_receipt(decode(blob,MAX_RECEIPT))
        elif schema=="gate-source-reverification/v1":out=gate_source_reverification_receipt(r)
        elif schema=="release-review-archive-replay/v1":out=review_archive_replay_receipt(r)
        elif schema=="documentary-contract-operator-receipt/v1":
            from app.core.contract_full_operator import MAX_RECEIPT
            require(len(blob)<=MAX_RECEIPT,"Recibo de reemisión excede límite.")
            out=full_contract_operator_receipt(r)
        elif schema=="large-specialty-portable-receipt/v1":
            from app.core.large_specialty_receipt import MAX_RECEIPT
            require(len(blob)<=MAX_RECEIPT,"Recibo de especialidad excede límite.")
            out=specialty_portable_receipt(r)
        elif schema=="document-review-declaration-receipt/v1":
            from app.core.document_review_declarations import MAX_DECLARATIONS
            require(len(blob)<=MAX_DECLARATIONS,"Recibo de declaraciones excede límite.")
            out=document_review_declaration_receipt(r)
        elif schema=="release-case-ledger/v1":out=ledger_receipt(r)
        elif schema=="ifc-product-closure-draft/v1":out=ifc_draft(r)
        elif schema=="ifc-closure-reverification/v1":out=ifc_reverification(r)
        elif schema=="internal-documentary-review/v1" and "handoff_sha256" in r:out=review_handoff(r)
        elif schema is None and status in ("document_metadata_verified","document_metadata_review_required"):out=gate_receipt(r)
        elif schema is None and status in ("verified_declared_tabular_closure","verified_declared_mixed_closure"):out=closure_receipt(r)
        elif schema is None and status=="ifc_product_revision_review_required":out=ifc_delta(r)
        else:raise ValueError("Tipo de recibo no reconocido. Usa el JSON exportado por una herramienta compatible o adjunta como evidencia genérica.")
        return {"schema":"dossier-receipt-inspection/v1","file_sha256":closure.sha(blob),"bytes":len(blob),**out}
    except (KeyError,TypeError,AttributeError,IndexError,OverflowError,RecursionError) as e:
        raise ValueError("Estructura de recibo inválida o incompleta.") from e
