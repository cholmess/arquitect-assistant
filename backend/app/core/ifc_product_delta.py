"""Compare explicit IFC product data across revisions, without guessing identities or geometry."""
import json
import math
from collections import Counter,defaultdict

from app.core.cad_revision import proposal_id
from app.core.ifc_products import inspect,_csv,_zip,MAX_SCOPED_EXPORT
from app.core.ifc_product_scope import DEFAULT_PROFILE,AUTHORED_PROFILE,classes_for

MAX_CHANGES=20000
DIM_EPS_M=1e-9
ORIGIN_EPS_M=1e-6
ROT_EPS_DEG=1e-6
SCALAR_FIELDS=("name","tag","description","object_type","predefined_type")
TYPE_FIELDS=("guid","ifc_class","name","element_type","predefined_type","operation_type","construction_type")
SPATIAL_FIELDS=("guid","ifc_class","name")


def _summary(p):
    return None if p is None else {k:p[k] for k in ("guid","step_id","ifc_class","name","tag","identity_status")}


def _change(target,kind,status,before,after,**kwargs):
    return {"field":target,"kind":kind,"status":status,"before":before,"after":after,**kwargs}


def _equal_numeric(a,b,tol):
    return math.isclose(a,b,rel_tol=0,abs_tol=tol)


def _type(p):
    if p["type_status"]=="explicit" and p["type_assignments"][0]["target"]["identity_status"]=="unique":
        return p["type_assignments"][0]
    return None


def _space(p,field):
    v=p["spatial"].get(field)
    if v and v["identity_status"]=="unique":
        return {"target":v,"containment":p["spatial"]["containment"],"storey_ancestry":p["spatial"]["storey_ancestry"]}
    return None


def _spatial_candidates(p,field):
    refs=p["spatial"][field]
    if any(r["target"]["identity_status"]!="unique" for r in refs):return None
    return sorted({r["target"]["guid"] for r in refs})


def _fields_differ(a,b,fields):
    return [field for field in fields if a.get(field)!=b.get(field)]


def _target_delta(a,b,field,extractor,fields):
    x,y=extractor(a),extractor(b)
    if x and y:
        diffs=_fields_differ(x["target"],y["target"],fields)
        if diffs:
            return _change(field,"explicit_relation","relation_target_or_metadata_changed",x,y,changed_fields=diffs)
    elif bool(x)!=bool(y):
        return _change(field,"explicit_relation","relationship_evidence_availability_changed",x,y)
    return None


def _dimension_groups(p):
    result=defaultdict(list)
    for d in p["dimensions"]:
        key=(d["scope"],d["kind"],d["set_name"] if d.get("set_name") is not None else "",d["name"])
        result[key].append(d)
    return result


def _dimension_delta(a,b):
    old,new=_dimension_groups(a),_dimension_groups(b)
    changes,blocked=[],[]
    for semantic in sorted(set(old)|set(new)):
        x,y=old.get(semantic,[]),new.get(semantic,[])
        scope,kind,set_name,name=semantic
        field=f"{scope}/{kind}/{set_name}/{name}"
        if (kind!="attribute" and not set_name) or len(x)>1 or len(y)>1:
            # Preserve source-backed ambiguity separately; do not choose arbitrary occurrence/type facts.
            blocked.append({"field":field,"reason":"unnamed_or_nonunique_dimension_fact","before":x,"after":y})
            continue
        if not x or not y:
            changes.append(_change(field,"length_fact","fact_evidence_availability_changed",x[0] if x else None,y[0] if y else None))
            continue
        p,q=x[0],y[0]
        vm1,vm2=p["value_m"],q["value_m"]
        if vm1 is not None and vm2 is not None and p.get("value_status") in ("positive","typed_finite_value") and q.get("value_status") in ("positive","typed_finite_value"):
            if not _equal_numeric(vm1,vm2,DIM_EPS_M):
                changes.append(_change(field,"length_fact","explicit_length_value_changed" if p.get("semantic_status")=="named_dimension" else "explicit_other_typed_length_changed",p,q,delta_m=vm2-vm1))
            elif not math.isclose(p["raw_value"],q["raw_value"],rel_tol=1e-12,abs_tol=1e-12) or p["unit_status"]!=q["unit_status"]:
                changes.append(_change(field,"length_fact","representation_changed_same_metres",p,q,delta_m=vm2-vm1))
        elif p["raw_value"]!=q["raw_value"] or (vm1 is None)!=(vm2 is None) or p.get("value_status")!=q.get("value_status"):
            changes.append(_change(field,"length_fact","raw_or_unit_evidence_changed_unresolved",p,q))
        if vm1 is None or vm2 is None or p.get("value_status") not in ("positive","typed_finite_value") or q.get("value_status") not in ("positive","typed_finite_value"):
            blocked.append({"field":field,"reason":"unit_or_length_value_unresolved","before":p,"after":q})
    return changes,blocked


def _placement_delta(a,b,compare_coordinates):
    x,y=a["placement"],b["placement"]
    if not compare_coordinates:return [],[{"field":"placement","reason":"common_coordinate_frame_not_confirmed"}]
    if x["status"]!="explicit_local_chain" or y["status"]!="explicit_local_chain":
        return ([_change("placement","local_origin","placement_evidence_availability_changed",x,y)] if x["status"]!=y["status"] else [],
                [{"field":"placement","reason":"local_origin_unresolved"}])
    delta=[v-u for u,v in zip(x["origin_m"],y["origin_m"])]
    distance=math.sqrt(sum(v*v for v in delta));changes=[];blocked=[]
    if distance>ORIGIN_EPS_M:
        changes.append(_change("origin_m","local_origin","explicit_local_origin_changed",x,y,delta_xyz_m=delta,distance_m=distance))
    if x["upright_xy"] and y["upright_xy"]:
        rotation=((y["rotation_deg"]-x["rotation_deg"]+180)%360)-180
        if abs(rotation)>ROT_EPS_DEG:
            changes.append(_change("rotation_deg","upright_xy_rotation","explicit_upright_rotation_changed",x,y,delta_deg=rotation))
    else:
        blocked.append({"field":"rotation_deg","reason":"orientation_not_upright_in_both_sources"})
        if x["upright_xy"]!=y["upright_xy"]:
            changes.append(_change("upright_xy","upright_xy_rotation","orientation_evidence_availability_changed",x,y))
    return changes,blocked


def _match(a,b,compare_coordinates,metadata_only=False):
    changes=[];blocked=[]
    if a["ifc_class"]!=b["ifc_class"]:
        return [_change("ifc_class","identity","same_guid_different_class",a["ifc_class"],b["ifc_class"])],[{"field":"other_fields","reason":"product_class_changed_under_same_guid"}]
    for field in SCALAR_FIELDS:
        if a[field]!=b[field]:changes.append(_change(field,"metadata","metadata_evidence_availability_changed" if (a[field] is None or b[field] is None) else "explicit_metadata_changed",a[field],b[field]))
    t=_target_delta(a,b,"type_assignment",_type,TYPE_FIELDS)
    if t:changes.append(t)
    if not _type(a) or not _type(b):
        blocked.append({"field":"type_assignment","reason":"type_missing_or_ambiguous","before":a["type_assignments"],"after":b["type_assignments"]})
    for field in ("room","storey"):
        t=_target_delta(a,b,field,lambda p:_space(p,field),SPATIAL_FIELDS)
        if t:changes.append(t)
        if not _space(a,field) or not _space(b,field):
            blocked.append({"field":field,"reason":"unique_explicit_spatial_target_unresolved","before":a["spatial"]["status"],"after":b["spatial"]["status"]})
    for field in ("space_boundaries","spatial_references"):
        x,y=_spatial_candidates(a,field),_spatial_candidates(b,field)
        if x is None or y is None:
            blocked.append({"field":field,"reason":"ambiguous_candidate_target_identity"})
        elif x!=y:
            changes.append(_change(field,"nonexclusive_spatial_candidate","candidate_evidence_target_set_changed",
                                   a["spatial"][field],b["spatial"][field]))
    d,b1=_dimension_delta(a,b);changes+=d;blocked+=b1
    if not metadata_only:
        d,b2=_placement_delta(a,b,compare_coordinates);changes+=d;blocked+=b2
    return changes,blocked


def compare(before_name,before,current_name,current,confirm_common_coordinates=False,scope_profile=DEFAULT_PROFILE):
    classes_for(scope_profile)
    metadata_only=scope_profile==AUTHORED_PROFILE
    if type(confirm_common_coordinates)!=bool:raise ValueError("Confirma coordenadas comunes de forma explícita.")
    if metadata_only and confirm_common_coordinates:raise ValueError("El perfil de elementos clasificados sólo compara metadatos; no compara coordenadas.")
    a,b=inspect(before_name,before,scope_profile),inspect(current_name,current,scope_profile)
    return compare_registers(a,b,confirm_common_coordinates,scope_profile)


def compare_registers(a,b,confirm_common_coordinates=False,scope_profile=DEFAULT_PROFILE,*,cancel_check=None):
    """Build exact legacy ledger; optional cooperative cancellation between rows."""
    def check():
        if cancel_check is not None:cancel_check()
    check()
    classes_for(scope_profile)
    metadata_only=scope_profile==AUTHORED_PROFILE
    if type(confirm_common_coordinates)!=bool:raise ValueError("Confirma coordenadas comunes de forma explícita.")
    if metadata_only and confirm_common_coordinates:raise ValueError("El perfil de elementos clasificados sólo compara metadatos; no compara coordenadas.")
    if a.get("scope_profile",DEFAULT_PROFILE)!=scope_profile or b.get("scope_profile",DEFAULT_PROFILE)!=scope_profile:
        raise ValueError("Los registros IFC no corresponden al mismo perfil.")
    before_name,current_name=a["source_file"],b["source_file"]
    if a["ifc_schema"]!=b["ifc_schema"]:raise ValueError("Compara versiones del mismo esquema IFC; migración entre esquemas requiere revisión independiente.")
    def index(report):
        all_guids=defaultdict(list);invalid=[]
        for p in report["products"]:
            check()
            if p["guid"]:all_guids[p["guid"]].append(p)
            else:invalid.append(p)
        return all_guids,invalid
    old,invalid_a=index(a);new,invalid_b=index(b)
    results=[];n=0;block_count=0
    for guid in sorted(set(old)|set(new)):
        check()
        x,y=old.get(guid,[]),new.get(guid,[])
        valid=lambda r:len(r)==1 and r[0]["identity_status"]=="unique"
        p,q=x[0] if valid(x) else None,y[0] if valid(y) else None
        if (x and not p) or (y and not q):
            row={"guid":guid,"status":"identity_blocked","before":[_summary(r) for r in x],"after":[_summary(r) for r in y],
                 "changes":[],"unresolved":[{"field":"identity","reason":"duplicate_invalid_or_ambiguous_guid"}]}
        elif not p or not q:
            row={"guid":guid,"status":"observed_only_before" if p else "observed_only_after","before":_summary(p),"after":_summary(q),
                 "changes":[],"unresolved":[{"field":"identity","reason":"counterpart_not_observed_in_supported_product_scope_not_deletion_or_creation_proof"}]}
        else:
            changes,blocked=_match(p,q,confirm_common_coordinates,metadata_only)
            row={"guid":guid,"status":"matched_changed" if changes else "matched_no_detected_changes",
                 "before":_summary(p),"after":_summary(q),"changes":changes,"unresolved":blocked}
        n+=len(row["changes"]);block_count+=len(row["unresolved"])
        if n>MAX_CHANGES or block_count>MAX_CHANGES:
            raise ValueError("Límite de cambios/evidencia irresuelta excedido; divide las versiones IFC.")
        results.append(row)
    for side,invalid in (("before",invalid_a),("after",invalid_b)):
        for p in invalid:
            check()
            results.append({"guid":None,"status":"identity_blocked","before":_summary(p) if side=="before" else None,
                            "after":_summary(p) if side=="after" else None,"changes":[],
                            "unresolved":[{"field":"identity","reason":"missing_guid"}]})
    coverage=dict(sorted(Counter(r["status"] for r in results).items()))
    report={"status":"ifc_product_revision_review_required","ifc_schema":a["ifc_schema"],
            "baseline":{"source_file":before_name,"source_sha256":a["source_sha256"],"register_sha256":a["register_sha256"],"coverage":a["coverage"]},
            "current":{"source_file":current_name,"source_sha256":b["source_sha256"],"register_sha256":b["register_sha256"],"coverage":b["coverage"]},
            "common_coordinates_confirmed":confirm_common_coordinates,"coverage":coverage,"changed_facts":n,
            "unresolved_comparisons":sum(len(r["unresolved"]) for r in results),"products":results,
            "limitations":["Sólo GUID exacto único en cada fuente y clase coincidente. No empareja por nombre, número, proximidad, clase nueva o geometría. Ausencias indican no observado en alcance, no eliminación o creación.",
                           "No se comparan STEP IDs como cambios de identidad: sólo evidencias. Tipos, niveles y recintos tienen vínculos explícitos; cambio de relación no demuestra movimiento físico.",
                           "Longitudes explícitamente tipadas por clave ámbito/tipo de hecho/nombre de set/nombre de medida única; se distinguen nombres de dimensión y otras longitudes con signo sin inferir significado geométrico. No se colapsa instancia/tipo ni se decide entre duplicados. Comparación de metros con tolerancia absoluta 1e-9 m; valores/unidades irresueltos nunca son cambio físico probado.",
                           "Origen y giro sólo si confirmas mismo marco de coordenadas y ambas cadenas locales válidas; tolerancia 1e-6 m para distancia y 1e-6 grados para giro XY, no georreferenciación ni requisitos normativos.",
                           "Sin diferencias detectadas no significa mismo producto/modelo o lámina; no compara geometría, redes, materiales, propiedades no incluidas, compatibilidad, ingeniería ni normativa. Revisión profesional." ]}
    if metadata_only:
        report["scope_profile"]=scope_profile
        report["baseline"]["scope_coverage"]=a["scope_coverage"]
        report["current"]["scope_coverage"]=b["scope_coverage"]
        report["product_classes"]=a["product_classes"]
        report["limitations"][3]="Perfil de metadatos: no se solicitan orígenes, giro ni geometría; no se contabilizan como pendientes de coordenadas."
        report["limitations"].append("Sólo compara metadatos, longitudes tipadas y relaciones IFC explícitas de clases autorizadas; excluye proxies genéricos, aperturas, ensamblajes y otras clases. No alimenta contratos ni propuestas de marcadores.")
    if metadata_only and len(json.dumps(report,ensure_ascii=False,separators=(",",":")).encode())>MAX_SCOPED_EXPORT:
        raise ValueError("Comparación de metadatos supera 32 MB; divide las fuentes.")
    check()
    report["confirmation_sha256"]=proposal_id(report)
    check()
    return report


def encoded_cell(value):
    raw=json.dumps(value,ensure_ascii=False,separators=(",",":"))
    # Excel limit is 32,767 characters/cell, preserving complete evidence in JSON.
    return raw if len(raw)<=30000 else json.dumps({"status":"read_full_evidence_in_json","characters":len(raw),"evidence_sha256":proposal_id(value)},separators=(",",":"))


def export(before_name,before,current_name,current,confirm_coordinates,confirmed,scope_profile=DEFAULT_PROFILE):
    r=compare(before_name,before,current_name,current,confirm_coordinates,scope_profile)
    if r["confirmation_sha256"]!=confirmed:raise ValueError("Comparación cambió; vuelve a revisar las dos fuentes.")
    identities=[];facts=[];pending=[]
    common={"baseline_sha256":r["baseline"]["source_sha256"],"current_sha256":r["current"]["source_sha256"],**({"scope_profile":AUTHORED_PROFILE} if scope_profile==AUTHORED_PROFILE else {})}
    encoded=encoded_cell
    for p in r["products"]:
        base={**common,"guid":p["guid"],"status":p["status"]}
        identities.append({**base,"before":encoded(p["before"]),"after":encoded(p["after"]),"changed_facts":len(p["changes"]),"unresolved":len(p["unresolved"])})
        for c in p["changes"]:
            facts.append({**base,"field":c["field"],"kind":c["kind"],"change_status":c["status"],
                          "before":encoded(c["before"]),"after":encoded(c["after"]),"delta_m":c.get("delta_m"),"delta_xyz_m":encoded(c.get("delta_xyz_m")),
                          "distance_m":c.get("distance_m"),"delta_deg":c.get("delta_deg")})
        for u in p["unresolved"]:
            pending.append({**base,"field":u["field"],"reason":u["reason"],"before":encoded(u.get("before")),"after":encoded(u.get("after"))})
    cols=("scope_profile " if scope_profile==AUTHORED_PROFILE else "")+"baseline_sha256 current_sha256 guid status "
    payload=_zip({
       "product-revisions.csv":_csv((cols+"before after changed_facts unresolved").split(),identities),
       "change-ledger.csv":_csv((cols+"field kind change_status before after delta_m delta_xyz_m distance_m delta_deg").split(),facts),
       "unresolved-evidence.csv":_csv((cols+"field reason before after").split(),pending),
       "product-revision-review.json":json.dumps(r,ensure_ascii=False,indent=2).encode(),
       "README.txt":("Importa los CSV en Excel mediante Datos > Desde texto/CSV; selecciona tipo Texto para GUID, SHA, códigos e identificadores.\n"
                     "No abrir directamente: puede eliminar ceros y redondear identificadores largos. El JSON contiene evidencia fuente.\n"
                     "No se demuestra igualdad geométrica, creación/eliminación ni movimiento real. Revisión profesional.\n"+
                     ("Perfil elementos clasificados sólo metadatos; clases excluidas y alcance en JSON.\n" if scope_profile==AUTHORED_PROFILE else "")).encode("utf-8-sig")})
    if scope_profile==AUTHORED_PROFILE and len(payload)>MAX_SCOPED_EXPORT:raise ValueError("Exportación de comparación supera 32 MB; divide las fuentes.")
    return payload
