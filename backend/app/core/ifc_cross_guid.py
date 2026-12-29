"""Observed unmatched IFC Tag candidates and distinct human-declared mapping.

No automatic equivalence, no mutation of the source GUID ledger, no closure
contract, no coordinate or geometric comparison in the declared cross-GUID view.
"""
import json
import re
from collections import Counter,defaultdict
from app.core.cad_revision import proposal_id
from app.core.plan_compiler import valid_name
from app.core.ifc_products import MAX_BYTES,report_from_worker
from app.core.ifc_product_scope import DEFAULT_PROFILE,AUTHORED_PROFILE,classes_for
from app.core.ifc_product_delta import compare_registers,_dimension_delta,_dimension_groups,_change,SCALAR_FIELDS,_type
from app.core.ifc_runtime import run_json_worker,IFCWorkerError
from app.core.ifc_products_worker import stable_tag

MAX_CANDIDATES=3000
MAX_SELECTION=100
MAX_REPORT=8*1024*1024
HEX=re.compile(r"[a-f0-9]{64}\Z")


def _text(value,maxlen):
    return isinstance(value,str) and 0<len(value)<=maxlen and value.strip()==value and all(c.isprintable() for c in value)


def _hash(value):
    if not isinstance(value,str) or not HEX.fullmatch(value):
        raise ValueError("Se requieren los SHA-256 exactos del registro y comparación revisados.")
    return value


def _bounded(report):
    if len(json.dumps(report,ensure_ascii=False,separators=(",",":")).encode())>MAX_REPORT:
        raise ValueError("Evidencia de candidatos supera 8 MB; divide el alcance.")
    return report


def _read(name,blob,profile):
    if not valid_name(name) or not isinstance(blob,bytes) or not blob or len(blob)>MAX_BYTES:
        raise ValueError("IFC STEP válido de hasta 16 MB por versión.")
    kind="identity_authored" if profile==AUTHORED_PROFILE else "identity_products"
    try:data=run_json_worker(kind,blob)
    except IFCWorkerError as exc:raise ValueError("No se pudo releer el índice Tag dentro de límites IFC.") from exc
    if "error" in data:raise ValueError(data["error"])
    if not isinstance(data.get("register"),dict) or not isinstance(data.get("identity_index"),dict):
        raise ValueError("Índice IFC inválido.")
    report=report_from_worker(name,blob,data["register"],profile)
    index=data["identity_index"]
    if not isinstance(index.get("tags"),dict) or type(index.get("ifc_elements_scanned"))!=int or type(index.get("ifc_products_scanned"))!=int:
        raise ValueError("Índice Tag no verificable.")
    return report,index


def _checked_sources(before_name,before,current_name,current,profile,coordinates,expected_before,expected_current,expected_comparison):
    classes_for(profile)
    for value in (expected_before,expected_current,expected_comparison):_hash(value)
    if type(coordinates)!=bool:raise ValueError("Marco de coordenadas debe ser declarado explícitamente.")
    a,tag_a=_read(before_name,before,profile);b,tag_b=_read(current_name,current,profile)
    if a["register_sha256"]!=expected_before or b["register_sha256"]!=expected_current:
        raise ValueError("Los registros fuente cambiaron; vuelve a comparar ambos IFC.")
    ledger=compare_registers(a,b,coordinates,profile)
    if ledger["confirmation_sha256"]!=expected_comparison:
        raise ValueError("SHA de comparación cambió; vuelve a revisar la comparación IFC.")
    return a,b,tag_a,tag_b,ledger


def _reference(p):
    return {k:p.get(k) for k in ("guid","step_id","ifc_class","tag","name","identity_status")}


def _entry(index,tag):
    return index["tags"].get(tag,{"count":0,"examples":[]})


def _candidate_report(a,b,index_a,index_b,ledger,profile):
    old={p["guid"]:p for p in a["products"] if p["identity_status"]=="unique"}
    new={p["guid"]:p for p in b["products"] if p["identity_status"]=="unique"}
    left=[old[r["guid"]] for r in ledger["products"] if r["status"]=="observed_only_before"]
    right=[new[r["guid"]] for r in ledger["products"] if r["status"]=="observed_only_after"]
    by_left,by_right=defaultdict(list),defaultdict(list)
    for items,groups in ((left,by_left),(right,by_right)):
        for p in items:
            tag=stable_tag(p["tag"])
            if tag is not None:groups[tag].append(p)
    source={"baseline":{"source_file":a["source_file"],"source_sha256":a["source_sha256"],"register_sha256":a["register_sha256"],
                        "ifc_elements_scanned":index_a["ifc_elements_scanned"],"ifc_products_scanned":index_a["ifc_products_scanned"]},
            "current":{"source_file":b["source_file"],"source_sha256":b["source_sha256"],"register_sha256":b["register_sha256"],
                       "ifc_elements_scanned":index_b["ifc_elements_scanned"],"ifc_products_scanned":index_b["ifc_products_scanned"]},"comparison_sha256":ledger["confirmation_sha256"]}
    accepted=[];excluded=[]
    def inspect_side(p,side,other):
        tag=stable_tag(p["tag"])
        if tag is None:return {"side":side,"identity":_reference(p),"reason":"missing_or_unsupported_exact_tag"}
        ai,bi=_entry(index_a,tag),_entry(index_b,tag)
        own=ai if side=="before" else bi
        opposite=bi if side=="before" else ai
        matches=other.get(tag,[])
        evidence={"global_tag_before":ai,"global_tag_after":bi}
        if own["count"]!=1 or opposite["count"]>1:
            return {"side":side,"identity":_reference(p),"reason":"tag_not_globally_unique",**evidence}
        if not matches:
            return {"side":side,"identity":_reference(p),"reason":"no_exact_unmatched_counterpart",**evidence}
        if len(matches)!=1 or opposite["count"]!=1:
            return {"side":side,"identity":_reference(p),"reason":"ambiguous_unmatched_tag",**evidence}
        target=matches[0]
        if p["ifc_class"]!=target["ifc_class"]:
            return {"side":side,"identity":_reference(p),"reason":"exact_tag_different_ifc_class","counterpart":_reference(target),**evidence}
        # Global uniqueness must refer to exactly these selected IFC records.
        left_ref,right_ref=(p,target) if side=="before" else (target,p)
        if (len(ai["examples"])!=1 or ai["examples"][0]["step_id"]!=left_ref["step_id"] or not ai["examples"][0]["in_scope"] or
            len(bi["examples"])!=1 or bi["examples"][0]["step_id"]!=right_ref["step_id"] or not bi["examples"][0]["in_scope"]):
            return {"side":side,"identity":_reference(p),"reason":"global_tag_evidence_not_same_unmatched_occurrence",**evidence}
        if side=="after":return None
        candidate={"kind":"exact_unique_tag_candidate","tag":tag,"before":_reference(left_ref),"after":_reference(right_ref),
                   **evidence,"scope_profile":profile,"comparison_sha256":source["comparison_sha256"],
                   "baseline_register_sha256":a["register_sha256"],"current_register_sha256":b["register_sha256"]}
        candidate["candidate_sha256"]=proposal_id(candidate)
        accepted.append(candidate)
        return None
    for p in left:
        reason=inspect_side(p,"before",by_right)
        if reason:excluded.append(reason)
    for p in right:
        reason=inspect_side(p,"after",by_left)
        if reason:excluded.append(reason)
    if len(accepted)>MAX_CANDIDATES or len(excluded)>2*MAX_CANDIDATES:
        raise ValueError("Demasiados candidatos Tag; divide el alcance.")
    report={"schema":"ifc-cross-guid-candidates/v1","scope_profile":profile,"common_coordinates_confirmed_in_original_ledger":ledger["common_coordinates_confirmed"],
            "sources":source,"coverage":{"observed_only_before":len(left),"observed_only_after":len(right),
             "candidate_pairs":len(accepted),"unpaired_before":sum(x["side"]=="before" for x in excluded),
             "unpaired_after":sum(x["side"]=="after" for x in excluded),"identity_blocked_rows_in_original_ledger":sum(r["status"]=="identity_blocked" for r in ledger["products"]),
             "unpaired_reasons":dict(sorted(Counter(x["reason"] for x in excluded).items()))},
            "candidates":accepted,"unpaired":excluded,
            "limitations":["Tag de ocurrencia exacto único entre todos los IfcProduct en cada fuente (incluidos IfcProxy y clases fuera de perfil) y misma clase IFC exacta. No se normaliza ni se interpreta por proximidad, nombre o clase base; los IDs externos de otras propiedades no se infieren.",
                           "Sólo ocurrencias con GUID único que el ledger original observó exclusivamente en un lado. No se cambia su identidad ni se prueba creación/eliminación.",
                           "Un candidato no prueba estabilidad histórica ni equivalencia del objeto; requiere declaración humana explícita. No se verifica identidad del declarante."]}
    report["candidate_report_sha256"]=proposal_id(report)
    return _bounded(report)


def candidates(before_name,before,current_name,current,scope_profile,coordinates,expected_before,expected_current,expected_comparison):
    a,b,ia,ib,r=_checked_sources(before_name,before,current_name,current,scope_profile,coordinates,expected_before,expected_current,expected_comparison)
    return _candidate_report(a,b,ia,ib,r,scope_profile)


def _compare_declared_pair(a,b):
    changes=[];unresolved=[]
    for field in SCALAR_FIELDS:
        if a[field]!=b[field]:
            changes.append(_change(field,"metadata","metadata_evidence_availability_changed" if a[field] is None or b[field] is None else "explicit_metadata_changed",a[field],b[field]))
    ta,tb=_type(a),_type(b)
    comparable_type=bool(ta and tb and ta["target"]["guid"]==tb["target"]["guid"] and ta["target"]["ifc_class"]==tb["target"]["ifc_class"])
    left,right=dict(a),dict(b)
    left["dimensions"]=[d for d in a["dimensions"] if d["scope"]=="occurrence" or comparable_type]
    right["dimensions"]=[d for d in b["dimensions"] if d["scope"]=="occurrence" or comparable_type]
    if not comparable_type and any(d["scope"]=="type" for p in (a,b) for d in p["dimensions"]):
        unresolved.append({"field":"type_length_facts","reason":"type_identity_not_same_unique_guid","before_count":sum(d["scope"]=="type" for d in a["dimensions"]),
                           "after_count":sum(d["scope"]=="type" for d in b["dimensions"])})
    old,new=_dimension_groups(left),_dimension_groups(right)
    incompatible=set()
    for key in sorted(set(old)&set(new)):
        x,y=old[key],new[key]
        if len(x)==len(y)==1 and (x[0].get("value_ifc_type")!=y[0].get("value_ifc_type") or x[0].get("semantic_status")!=y[0].get("semantic_status")):
            incompatible.add(key)
            unresolved.append({"field":"/".join(key),"reason":"typed_length_semantics_incompatible","before":x[0],"after":y[0]})
    if incompatible:
        left["dimensions"]=[d for key,items in old.items() if key not in incompatible for d in items]
        right["dimensions"]=[d for key,items in new.items() if key not in incompatible for d in items]
    d,u=_dimension_delta(left,right)
    return changes+d,unresolved+u


def confirm(before_name,before,current_name,current,scope_profile,coordinates,expected_before,expected_current,expected_comparison,
            expected_candidate_report,declared_by,mappings):
    _hash(expected_candidate_report)
    if not _text(declared_by,120) or not isinstance(mappings,list) or not 1<=len(mappings)<=MAX_SELECTION:
        raise ValueError("Declara responsable y selecciona de 1 a 100 pares candidatos.")
    a,b,ia,ib,ledger=_checked_sources(before_name,before,current_name,current,scope_profile,coordinates,expected_before,expected_current,expected_comparison)
    report=_candidate_report(a,b,ia,ib,ledger,scope_profile)
    if report["candidate_report_sha256"]!=expected_candidate_report:
        raise ValueError("Informe de candidatos cambió; vuelve a revisar ambos IFC.")
    choices={c["candidate_sha256"]:c for c in report["candidates"]}
    old={p["guid"]:p for p in a["products"] if p["identity_status"]=="unique"}
    new={p["guid"]:p for p in b["products"] if p["identity_status"]=="unique"}
    used_before,used_after=set(),set();rows=[]
    for m in mappings:
        if (not isinstance(m,dict) or set(m)!={"candidate_sha256","before_guid","after_guid","confirm_mapping","note"} or
            m["confirm_mapping"] is not True or not _text(m["note"],1000) or not isinstance(m["before_guid"],str) or not isinstance(m["after_guid"],str)):
            raise ValueError("Cada vínculo requiere candidato exacto, GUID anterior/actual y nota explícita.")
        cid=_hash(m["candidate_sha256"]);c=choices.get(cid);x,y=m["before_guid"],m["after_guid"]
        if c is None or c["before"]["guid"]!=x or c["after"]["guid"]!=y or x==y:
            raise ValueError("Selección no coincide con un candidato Tag único.")
        if x in used_before or y in used_after or x in used_after or y in used_before:
            raise ValueError("Vínculo duplicado, cadena o colisión entre GUID.")
        used_before.add(x);used_after.add(y)
        differences,unresolved=_compare_declared_pair(old[x],new[y])
        row={"status":"human_declared_cross_guid_not_authenticated","candidate":c,"declared_mapping":m,
             "metadata_and_length_changes":differences,"unresolved_evidence":unresolved,
             "comparison_status":"declared_pair_with_detected_changes" if differences else "declared_pair_no_detected_changes_in_scope"}
        row["row_sha256"]=proposal_id(row);rows.append(row)
    result={"schema":"ifc-cross-guid-declared-review/v1","scope_profile":scope_profile,"sources":report["sources"],
            "candidate_report_sha256":expected_candidate_report,"common_coordinates_confirmed_in_original_ledger":ledger["common_coordinates_confirmed"],"declared_by":declared_by,"identity_authenticated":False,
            "original_guid_ledger_modified":False,"closure_contract_generated":False,"coverage":{"declared_pairs":len(rows),
            "candidate_pairs_not_declared":len(choices)-len(rows),"changes":sum(len(r["metadata_and_length_changes"]) for r in rows),
            "unresolved":sum(len(r["unresolved_evidence"]) for r in rows)},
            "declared_pairs":rows,"limitations":["Comparación documental separada de pares declarados por persona, no equivalencia IFC confirmada por algoritmo ni creación/eliminación.",
                           "Metadatos escalares y longitudes tipadas con semántica exacta. Las medidas de tipo requieren mismo GUID y clase de tipo únicos; otros tipos quedan pendientes.",
                           "No compara geometría, colocación, relaciones espaciales, redes ni diseño. No modifica el ledger por GUID, ni genera contrato de cierre."]}
    result["declared_report_sha256"]=proposal_id(result)
    return _bounded(result)
