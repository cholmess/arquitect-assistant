"""Source-linked IFC product register and selected existing-origin symbol proposals."""
import csv
import io
import json
import unicodedata
import zipfile
from collections import Counter

from app.core.cad_revision import proposal_id,sha
from app.core.ifc_runtime import IFCWorkerError,run_json_worker
from app.core.ifc_product_scope import DEFAULT_PROFILE,AUTHORED_PROFILE,classes_for
from app.core.plan_compiler import valid_name,DISCIPLINES,PAPERS
from app.core.draft_contract import key,text,number,parse_symbol_library,preview_overlay

MAX_BYTES=16*1024*1024
MAX_SELECTED=2000
MAX_SCOPED_EXPORT=32*1024*1024

def inspect(name,blob,scope_profile=DEFAULT_PROFILE):
    classes_for(scope_profile)
    if not valid_name(name) or not blob or len(blob)>MAX_BYTES:
        raise ValueError("Carga IFC STEP con nombre válido y hasta 16 MB.")
    try:
        payload=run_json_worker("products_authored" if scope_profile==AUTHORED_PROFILE else "products",blob)
    except IFCWorkerError as exc:
        raise ValueError("No se pudo extraer registro dentro de límites IFC.") from exc
    return report_from_worker(name,blob,payload,scope_profile)

def report_from_worker(name,blob,payload,scope_profile=DEFAULT_PROFILE):
    classes_for(scope_profile)
    if "error" in payload:raise ValueError(payload["error"])
    if not isinstance(payload.get("products"),list):
        raise ValueError("Extractor de productos IFC devolvió una respuesta inválida.")
    if (scope_profile==AUTHORED_PROFILE and payload.get("scope_profile")!=scope_profile) or (scope_profile==DEFAULT_PROFILE and "scope_profile" in payload):
        raise ValueError("Extractor IFC devolvió un alcance distinto del solicitado.")
    rows=payload["products"]
    stats={"products":len(rows),"unique_product_identities":sum(p["identity_status"]=="unique" for p in rows),
           "explicit_type_assignments":sum(p["type_status"]=="explicit" for p in rows),
           "products_with_explicit_length_facts":sum(bool(p["dimensions"]) for p in rows),
           "length_facts":sum(len(p["dimensions"]) for p in rows),
           "named_dimension_facts":sum(d["semantic_status"]=="named_dimension" for p in rows for d in p["dimensions"]),
           "other_typed_length_facts":sum(d["semantic_status"]=="other_typed_length" for p in rows for d in p["dimensions"]),
           "products_with_named_dimensions":sum(any(d["semantic_status"]=="named_dimension" for d in p["dimensions"]) for p in rows),
           "products_with_other_typed_lengths":sum(any(d["semantic_status"]=="other_typed_length" for d in p["dimensions"]) for p in rows),
           "omitted_length_labels":sum(p["omitted_length_labels"] for p in rows),"invalid_length_values":sum(p["invalid_length_values"] for p in rows),
           "length_facts_with_metres":sum(d["value_m"] is not None for p in rows for d in p["dimensions"]),
           "storey_associations":sum(p["spatial"]["storey"] is not None for p in rows),
           "unique_storey_associations":sum(bool(p["spatial"]["storey"] and p["spatial"]["storey"]["identity_status"]=="unique") for p in rows),
           "groupable_existing_instances":sum(bool(p["identity_status"]=="unique" and p["type_status"]=="explicit" and p["type_assignments"][0]["target"]["identity_status"]=="unique"
                                                  and p["spatial"]["storey"] and p["spatial"]["storey"]["identity_status"]=="unique") for p in rows),
           "direct_room_associations":sum(p["spatial"]["room"] is not None for p in rows),
           "unique_direct_room_associations":sum(bool(p["spatial"]["room"] and p["spatial"]["room"]["identity_status"]=="unique") for p in rows),
           "space_boundary_candidates":sum(bool(p["spatial"]["space_boundaries"]) for p in rows),
           "explicit_local_placements":sum(p["placement"]["status"]=="explicit_local_chain" for p in rows),
           "upright_placements":sum(p["placement"].get("upright_xy",False) for p in rows),
           "classes":dict(sorted(Counter(p["ifc_class"] for p in rows).items()))}
    report={"status":"ifc_product_register_review_required","source_file":name,"source_sha256":sha(blob),
            **payload,"coverage":stats,
            "limitations":[
             "Registro de productos existentes. Incluye puertas, ventanas, mobiliario, transporte y distribución; no incluye proxies ni toda la estructura arquitectónica.",
             "Hechos explícitos de longitud: atributos OverallWidth/OverallHeight, IfcQuantityLength e IfcPropertySingleValue con IfcLengthMeasure, IfcPositiveLengthMeasure o IfcNonNegativeLengthMeasure. Nombres exactos de medidas; distinguir named_dimension (lista explícita de nombres) de other_typed_length (otras longitudes, incluso offsets/elevaciones con signo). No se infiere significado, geometría, caja, tamaño ni cantidades de diseño; ocurrencia y tipo separados, no se decide entre discrepancias.",
             "Se usa unidad de longitud explícita del único proyecto o unidad explícita del hecho. Unidad ausente/ambigua no convierte a metros.",
             "Recinto únicamente por contención directa en IfcSpace; nivel por contención/ascendencia IfcRelAggregates unívoca. Límites de espacio y referencias son candidatos distintos, no demuestran recinto exclusivo ni ubicación física.",
             "Origen y rotación derivan de cadenas explícitas IfcLocalPlacement y ejes por defecto del esquema; no representan centro geométrico, punto de conexión, georreferenciación ni comprobación de colisiones. Selección profesional obligatoria.",
             "Nombres, valores y textos pueden faltar, ser contradictorios o exceder límites; se preserva la evidencia válida, sin rellenar faltantes."
            ]}
    if scope_profile==AUTHORED_PROFILE:
        report["coverage"].pop("groupable_existing_instances",None)
        report["limitations"][0]="Inventario de metadatos de elementos IFC explícitamente clasificados: productos de alcance base y familias arquitectónicas/estructurales de lista cerrada. Excluye proxies genéricos, aperturas, ensamblajes y otras clases fuera de alcance."
        report["limitations"][4]="Perfil de metadatos: no extrae orígenes, giros ni geometría, no genera marcadores ni cantidades agrupadas. Vínculos espaciales explícitos sólo como evidencia documental."
        report["limitations"].append("Los recuentos son ocurrencias IFC observadas, no cubicación, materiales, cantidades de diseño, avance físico ni cobertura completa de un proyecto.")
    report["register_sha256"]=proposal_id(report)
    return report

def _csv(columns,rows):
    def safe(v):
        if v is None:return ''
        if isinstance(v,str):
            normalized=unicodedata.normalize("NFKC",v)
            i=0
            while i<len(normalized) and (normalized[i].isspace() or unicodedata.category(normalized[i])[0] in ("C","Z")):
                i+=1
            # Formula metacharacters may appear fullwidth, after whitespace, BOM,
            # zero-width/control marks, or spreadsheet normalization.
            dangerous=bool(normalized[i:] and normalized[i] in "=+-@−–—")
            control_prefix=any(unicodedata.category(c).startswith("C") for c in normalized[:i])
            if dangerous or control_prefix:return "'"+v
        return v
    out=io.StringIO(newline="")
    writer=csv.DictWriter(out,fieldnames=columns,lineterminator="\n",extrasaction="ignore")
    writer.writeheader()
    for r in rows:writer.writerow({k:safe(v) for k,v in r.items()})
    return out.getvalue().encode("utf-8-sig")


def exports(report):
    products=[];dimensions=[];relationships=[];groups={}
    metadata_only=report.get("scope_profile")==AUTHORED_PROFILE
    scope_cols="scope_profile " if metadata_only else ""
    for p in report["products"]:
        sp=p["spatial"];placement=p["placement"]
        storey=sp.get("storey") or {};room=sp.get("room") or {}
        typ=p["type_assignments"][0]["target"] if p["type_status"]=="explicit" else {}
        coords=placement.get("origin_m",[None,None,None])
        common={"source_file":report["source_file"],"source_sha256":report["source_sha256"],"product_guid":p["guid"],"product_step_id":p["step_id"],**({"scope_profile":AUTHORED_PROFILE} if metadata_only else {})}
        products.append({**common,**p,"type_guid":typ.get("guid"),"type_name":typ.get("name"),"type_step_id":typ.get("step_id"),"type_predefined":typ.get("predefined_type"),"type_element":typ.get("element_type"),"type_operation":typ.get("operation_type"),"type_identity_status":typ.get("identity_status","unresolved"),
                         "storey_identity_status":storey.get("identity_status","unresolved"),"room_identity_status":room.get("identity_status","unresolved"),
                         "source_length_unit_status":report["length_unit"]["status"],"upright_xy":placement.get("upright_xy"),
                         "placement_chain_count":len(placement.get("chain",[])),
                         "unresolved_length_fact_count":sum(d["value_m"] is None for d in p["dimensions"]),
                         "non_positive_length_fact_count":sum(d.get("value_status")=="non_positive_length" for d in p["dimensions"]),
                         "space_boundary_candidate_count":len(sp["space_boundaries"]),"spatial_reference_count":len(sp["spatial_references"]),
                         "storey_guid":storey.get("guid"),"storey_name":storey.get("name"),"room_guid":room.get("guid"),"room_name":room.get("name"),
                         "spatial_status":sp["status"],"placement_status":placement["status"],"origin_x_m":coords[0],"origin_y_m":coords[1],"origin_z_m":coords[2],
                         "rotation_deg":placement.get("rotation_deg"),"dimension_fact_count":len(p["dimensions"]),
                         "named_dimension_fact_count":sum(d["semantic_status"]=="named_dimension" for d in p["dimensions"]),
                         "other_typed_length_fact_count":sum(d["semantic_status"]=="other_typed_length" for d in p["dimensions"])})
        dimensions.extend({**common,**d} for d in p["dimensions"])
        # Count only positively identified instances. Missing type/storey and invalid identities
        # are visible in products.csv, never collapsed into a named equipment type.
        if not metadata_only and p["identity_status"]=="unique" and typ.get("identity_status")=="unique" and storey.get("identity_status")=="unique":
            roomkey=room["guid"] if room.get("identity_status")=="unique" else ""
            group=(p["ifc_class"],typ["guid"],storey["guid"],roomkey)
            if group not in groups:
                groups[group]={"source_file":report["source_file"],"source_sha256":report["source_sha256"],"ifc_class":p["ifc_class"],"type_guid":typ["guid"],"type_name":typ["name"],
                               "storey_guid":storey["guid"],"storey_name":storey["name"],"room_guid":roomkey or None,"room_name":room.get("name") if roomkey else None,
                               "existing_instance_count":0,"room_status":"direct_containment" if roomkey else "no_unique_direct_room"}
            groups[group]["existing_instance_count"]+=1
        for mechanism,items in (("type",p["type_assignments"]),("containment",sp["containment"]),("space_boundary",sp["space_boundaries"]),("spatial_reference",sp["spatial_references"])):
            for item in items:
                target=item["target"]
                relationships.append({**common,"mechanism":mechanism,"relation_step_id":item["relation_step_id"],"target_guid":target["guid"],"target_step_id":target["step_id"],"target_class":target["ifc_class"],"target_name":target["name"],"target_identity_status":target["identity_status"]})
        for item in sp["storey_ancestry"]:
            relationships.append({**common,"mechanism":"spatial_ancestry","relation_step_id":item["relation_step_id"],
                                  "from_step_id":item["from_step_id"],"target_step_id":item["to_step_id"]})
    files={
      "products.csv": _csv((scope_cols+"source_file source_sha256 product_guid product_step_id ifc_class identity_status name tag description object_type predefined_type type_status type_guid type_name type_step_id type_predefined type_element type_operation type_identity_status storey_guid storey_name storey_identity_status room_guid room_name room_identity_status spatial_status space_boundary_candidate_count spatial_reference_count source_length_unit_status placement_status placement_chain_count upright_xy origin_x_m origin_y_m origin_z_m rotation_deg dimension_fact_count named_dimension_fact_count other_typed_length_fact_count unresolved_length_fact_count non_positive_length_fact_count omitted_length_labels invalid_length_values").split(),products),
      "dimensions.csv": _csv((scope_cols+"source_file source_sha256 product_guid product_step_id scope owner_step_id name semantic_status raw_value raw_numeric_repr metres_per_unit_decimal value_m value_status value_ifc_type unit_status unit_step_id kind set_step_id set_name value_step_id property_relation_step_id type_relation_step_id").split(),dimensions),
      "type-groups.csv": _csv("source_file source_sha256 ifc_class type_guid type_name storey_guid storey_name room_guid room_name room_status existing_instance_count".split(),[groups[k] for k in sorted(groups)]),
      "relationships.csv": _csv((scope_cols+"source_file source_sha256 product_guid product_step_id mechanism relation_step_id from_step_id target_guid target_step_id target_class target_name target_identity_status").split(),relationships)
    }
    if metadata_only:files.pop("type-groups.csv")
    return files

def package(name,blob,confirmed,scope_profile=DEFAULT_PROFILE):
    report=inspect(name,blob,scope_profile)
    if report["register_sha256"]!=confirmed:raise ValueError("Registro cambió; revisa fuente antes de exportar.")
    files=exports(report)
    readme=("Registro documental IFC. No constituye cantidades de diseño ni edición del IFC.\n"
            "IMPORTACIÓN EN EXCEL: importa mediante Datos > Desde texto/CSV y elige tipo Texto para "
            "GUID, SHA, STEP ID, Tag, códigos, nombre y demás identificadores antes de cargar. "
            "No abras el CSV directamente: Excel puede eliminar ceros iniciales o redondear identificadores largos. "
            "El JSON conserva evidencia y valores de fuente exactos dentro del alcance extraído. "
            "Las cadenas potencialmente interpretables como fórmula llevan apóstrofo protector en CSV.\n"
            "No se selecciona una dimensión entre hechos discrepantes ni se infiere recinto, tipo o ubicación. "
            "Revisar las columnas de identidad, unidades, orientación, estado y vínculos antes de reutilizar.\n")
    if scope_profile==AUTHORED_PROFILE:readme+="Perfil elementos clasificados, sólo metadatos. No hay archivo de cantidades agrupadas, orígenes, giros ni marcadores. JSON contiene alcance y clases excluidas.\n"
    payload=_zip({**files,"README.txt":readme.encode("utf-8-sig"),"product-register.json":json.dumps(report,ensure_ascii=False,indent=2).encode()})
    if scope_profile==AUTHORED_PROFILE and len(payload)>MAX_SCOPED_EXPORT:raise ValueError("Exportación de metadatos supera 32 MB; divide la fuente.")
    return payload

def _zip(files):
    out=io.BytesIO()
    with zipfile.ZipFile(out,"w",zipfile.ZIP_DEFLATED) as z:
        for filename,data in files.items():z.writestr(filename,data)
    return out.getvalue()


def propose_overlay(name,blob,request):
    report=inspect(name,blob)
    required={"schema","register_sha256","project","revision","paper","scale","symbols","storey_levels","placements","confirm_common_coordinates"}
    if not isinstance(request,dict) or set(request)!=required or request["schema"]!="ifc-product-overlay/v1" or request["register_sha256"]!=report["register_sha256"]:
        raise ValueError("Registro obsoleto o contrato de selección inválido.")
    text(request["project"],80);key(request["revision"])
    if request["paper"] not in PAPERS or request["scale"] not in (20,25,50,75,100,150,200,250,500) or request["confirm_common_coordinates"] is not True:
        raise ValueError("Confirma escala, papel y coordenadas comunes con la fuente IFC.")
    library=parse_symbol_library(request["symbols"])
    storey_map=request["storey_levels"]
    known_storeys={p["spatial"]["storey"]["guid"] for p in report["products"] if p["spatial"]["storey"] and p["spatial"]["storey"]["identity_status"]=="unique"}
    if not isinstance(storey_map,dict) or not 1<=len(storey_map)<=8 or not set(storey_map)<=known_storeys:
        raise ValueError("Declara correspondencia explícita de GlobalId de nivel IFC y nivel documental.")
    for v in storey_map.values():key(v)
    if len(set(storey_map.values()))!=len(storey_map):
        raise ValueError("Correspondencia de niveles debe ser unívoca.")
    selection=request["placements"]
    if not isinstance(selection,list) or not 1<=len(selection)<=MAX_SELECTED:raise ValueError("Selecciona hasta 2000 instancias existentes explícitas.")
    rows={p["guid"]:p for p in report["products"] if p["identity_status"]=="unique"}
    operations=[];proof=[];blocked=[];used=set()
    for item in selection:
        if not isinstance(item,dict) or set(item) not in ({"guid","symbol","discipline"},{"guid","symbol","discipline","absolute_rotation_deg","rotation_source_ref"}) or not isinstance(item["symbol"],str) or item["symbol"] not in library or item["discipline"] not in DISCIPLINES or not isinstance(item["guid"],str):
            raise ValueError("Selecciona GUID, símbolo aprobado y especialidad explícitos.")
        guid=item["guid"]
        author_rotation="absolute_rotation_deg" in item
        if author_rotation:
            if not number(item["absolute_rotation_deg"]) or abs(item["absolute_rotation_deg"])>360:raise ValueError("Rotación absoluta inválida.")
            text(item["rotation_source_ref"],72)
        if guid in used:raise ValueError("GUID repetido en la selección.")
        used.add(guid)
        p=rows.get(guid)
        if not p:
            blocked.append({"guid":guid,"reason":"missing_or_ambiguous_identity"});continue
        st=p["spatial"]["storey"]
        if not st or st["identity_status"]!="unique" or st["guid"] not in storey_map:
            blocked.append({"guid":guid,"reason":"missing_explicit_storey_mapping"});continue
        pl=p["placement"]
        if pl["status"]!="explicit_local_chain" or (not author_rotation and not pl.get("upright_xy")):
            blocked.append({"guid":guid,"reason":"missing_or_nonplanar_local_placement"});continue
        op={"id":"IFCP-"+proposal_id(guid)[:28],"level":storey_map[st["guid"]],"discipline":item["discipline"],
            "kind":"symbol","symbol":item["symbol"],"at":pl["origin_m"][:2],"rotation_deg":item["absolute_rotation_deg"] if author_rotation else pl["rotation_deg"],
            "source_ref":f"IFC {guid} #{p['step_id']} existing placement"}
        operations.append(op)
        proof.append({"operation_id":op["id"],"guid":guid,"step_id":p["step_id"],"source_sha256":report["source_sha256"],
                      "storey":st,"spatial_containment":p["spatial"]["containment"],"storey_ancestry":p["spatial"]["storey_ancestry"],
                      "placement":pl,"symbol":item["symbol"],"type_evidence":{"status":p["type_status"],"assignments":p["type_assignments"],"selection_mode":"author_selected_occurrence_symbol_not_type_mapping"},"rotation_evidence":{"mode":"author_absolute","source_ref":item["rotation_source_ref"],"rotation_deg":item["absolute_rotation_deg"]} if author_rotation else {"mode":"source_upright","rotation_deg":pl["rotation_deg"]}})
    contract={"schema":"draft-contract/v1","project":request["project"],"revision":request["revision"],"scale":request["scale"],
              "paper":request["paper"],"units":"m","levels":list(storey_map.values()),"symbols":request["symbols"],"operations":operations,
              "source_bindings":{name:report["source_sha256"]}} if operations else None
    verified=preview_overlay(contract)["spec_sha256"] if contract else None
    result={"status":"existing_ifc_origins_review_required","source_file":name,"source_sha256":report["source_sha256"],
            "register_sha256":report["register_sha256"],"requested":len(selection),"proposed":len(operations),
            "blocked":blocked,"provenance":proof,"overlay_contract":contract,"overlay_spec_sha256":verified,
            "request":request,
            "limitations":["Símbolo documental seleccionado expresamente por autor para cada ocurrencia (independiente de identidad del tipo, incluso si éste no es resoluble). No es inferencia tipo→símbolo; el origen local IFC existente no es centro, punto de conexión, ubicación de diseño o proyección geométrica.",
                           "Nivel por vínculo IFC y mapeo explícito; plano XY usa orientación local compuesta únicamente con eje Z hacia arriba o rotación absoluta expresamente dada por autor (sin afirmar orientación del componente). Confirma alineación de coordenadas, unidades, nivel y visualización en CAD/BIM.",
                           "No se comprueba huella, contención, colisiones, norma, ingeniería o seguridad. No se emiten elementos bloqueados ni se redimensiona un símbolo por dimensiones IFC.",
                           "Contrato conserva SHA de fuente. Debe revisarse antes de combinarlo con arquitectura y no modifica IFC existente."]}
    result["confirmation_sha256"]=proposal_id(result)
    return result

def export_overlay(name,blob,request,confirmed):
    report=propose_overlay(name,blob,request)
    if report["confirmation_sha256"]!=confirmed:raise ValueError("Propuesta cambió; revisa fuente y selección.")
    if not report["overlay_contract"] or report["blocked"]:raise ValueError("No se exporta contrato parcial con instancias bloqueadas; ajusta selección explícita.")
    return _zip({"overlay-contract.json":json.dumps(report["overlay_contract"],ensure_ascii=False,indent=2).encode(),
                 "overlay-review.json":json.dumps(report,ensure_ascii=False,indent=2).encode()})
