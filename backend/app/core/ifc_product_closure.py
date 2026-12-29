"""Author-mapped documentary proposals; never approve or populate unknown values."""
import re
import unicodedata
from decimal import Decimal,InvalidOperation,localcontext
from app.core.cad_revision import proposal_id
from app.core.ifc_product_delta import compare

ROLES={"schedule","boq","spec_register","native_dxf"}
UNITS={"m":Decimal(1),"cm":Decimal(100),"mm":Decimal(1000)}
TOKEN=re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:/-]{0,127}")
LENGTH_STATUSES={"explicit_length_value_changed","explicit_other_typed_length_changed"}


def safe_text(value):
    if not isinstance(value,str) or not value or len(value)>256 or value.strip()!=value:
        return False
    if any(unicodedata.category(c).startswith("C") for c in value):
        return False
    normalized=unicodedata.normalize("NFKC",value).lstrip()
    return not (normalized and normalized[0] in "=+@-−–—" and not re.fullmatch(r"-?\d+(?:[.,]\d+)?",value))


def _number(fact,unit,allow_legacy=False):
    # Parsed numerical repr is distinct from original STEP lexical spelling.
    # Exact source conversion factor avoids binary conversion residue.
    try:
        if fact.get("raw_numeric_repr") is not None and fact.get("metres_per_unit_decimal") is not None:
            with localcontext() as ctx:
                ctx.prec=512
                value=Decimal(fact["raw_numeric_repr"])
                factor=Decimal(fact["metres_per_unit_decimal"])
                if (not value.is_finite() or not factor.is_finite() or factor<=0 or value!=Decimal(str(fact["raw_value"])) or
                    abs(value.adjusted())>324 or abs(factor.adjusted())>216):
                    raise ValueError("Evidencia decimal inválida.")
                result=value*factor*UNITS[unit]
        elif allow_legacy:
            result=Decimal(str(fact["value_m"]))*UNITS[unit]
        else:raise ValueError("Falta factor de conversión decimal explícito.")
        text=format(result,"f")
    except (InvalidOperation,TypeError,KeyError) as exc:
        raise ValueError("Evidencia decimal inválida.") from exc
    if "." in text:text=text.rstrip("0").rstrip(".")
    return "0" if text=="-0" else text


def _representation(canonical,explicit):
    if explicit=="":return canonical
    if not isinstance(explicit,str) or len(explicit)>256 or not re.fullmatch(r"-?[0-9]+(?:[.,][0-9]+)?",explicit):
        raise ValueError("Representación documental decimal inválida.")
    if Decimal(explicit.replace(",","."))!=Decimal(canonical):
        raise ValueError("La representación documental cambia el valor numérico IFC; no se redondea.")
    return explicit


def _values(change,unit,mapping=None,allow_legacy=False):
    mapping=mapping or {}
    formatted_old,formatted_new=(mapping.get(k,"") for k in ("formatted_old","formatted_new"))
    if change["kind"]=="metadata" and change["status"]=="explicit_metadata_changed" and unit=="texto":
        if formatted_old!="" or formatted_new!="":raise ValueError("El metadato textual debe conservarse exactamente.")
        return change["before"],change["after"]
    if change["kind"]=="length_fact" and change["status"] in LENGTH_STATUSES and unit in UNITS:
        old,new=change["before"],change["after"]
        if (old.get("value_m") is not None and new.get("value_m") is not None and
            old.get("semantic_status")==new.get("semantic_status") and
            old.get("value_ifc_type")==new.get("value_ifc_type")):
            return _representation(_number(old,unit,allow_legacy),formatted_old),_representation(_number(new,unit,allow_legacy),formatted_new)
    raise ValueError("Cambio no apto para cierre documental o unidad incompatible. No se proponen geometría, relaciones, disponibilidad o identidad ambigua.")


def draft(before_name,before,current_name,current,coordinates,confirmed,mappings):
    review=compare(before_name,before,current_name,current,coordinates)
    if review["confirmation_sha256"]!=confirmed:
        raise ValueError("Comparación IFC cambió; vuelve a revisar ambas fuentes.")
    if not isinstance(mappings,list) or not 1<=len(mappings)<=100:
        raise ValueError("Selecciona y mapea de 1 a 100 cambios explícitos.")
    rows={r["guid"]:r for r in review["products"] if r["guid"] and r["status"]=="matched_changed"}
    used=set();targets=set();guid_to_id={};id_to_guid={};changes=[];evidence=[]
    for mapping in mappings:
        if not isinstance(mapping,dict) or set(mapping) not in ({"guid","change_index","id","field","unit","required_roles","confirm_mapping"},{"guid","change_index","id","field","unit","required_roles","confirm_mapping","formatted_old","formatted_new"}):
            raise ValueError("Mapeo explícito inválido.")
        guid,index,canonical,field,unit,roles=(mapping[k] for k in ("guid","change_index","id","field","unit","required_roles"))
        if (mapping["confirm_mapping"] is not True or not isinstance(guid,str) or type(index)!=int or index<0 or
            not isinstance(canonical,str) or not TOKEN.fullmatch(canonical) or not isinstance(field,str) or not TOKEN.fullmatch(field) or
            not isinstance(unit,str) or not isinstance(roles,list) or not roles or not all(isinstance(r,str) and r in ROLES for r in roles) or len(set(roles))!=len(roles)):
            raise ValueError("Confirma GUID, ID canónico, campo, unidad y roles explícitos.")
        row=rows.get(guid)
        if (row is None or index>=len(row["changes"]) or row["before"]["ifc_class"]!=row["after"]["ifc_class"] or
            row["before"]["identity_status"]!="unique" or row["after"]["identity_status"]!="unique"):
            raise ValueError("GUID o cambio IFC no unívoco en ambas fuentes.")
        if (guid,index) in used or (canonical,field) in targets or guid_to_id.get(guid,canonical)!=canonical or id_to_guid.get(canonical,guid)!=guid:
            raise ValueError("Mapeo repetido o colisión entre GUID e ID canónico.")
        change=row["changes"][index]
        if (change["kind"]=="length_fact" and isinstance(change["before"],dict) and change["before"].get("scope")=="type" and
            (any(c["field"]=="type_assignment" for c in row["changes"]) or any(u["field"]=="type_assignment" for u in row["unresolved"]))):
            raise ValueError("Cambio de longitud de tipo con identidad de tipo cambiada o irresuelta.")
        old,new=_values(change,unit,mapping)
        if not safe_text(old) or not safe_text(new) or old==new:
            raise ValueError("Los valores exactos no son compatibles con el cierre documental.")
        used.add((guid,index));targets.add((canonical,field));guid_to_id[guid]=canonical;id_to_guid[canonical]=guid
        contract_row={"id":canonical,"field":field,"old":old,"new":new,"unit":unit,"required_roles":sorted(roles)}
        changes.append(contract_row)
        evidence.append({"mapping":mapping,"contract_change":contract_row,"ifc_change":change,
                         "before_identity":row["before"],"after_identity":row["after"]})
    contract={"approved":False,"approved_by":"","approval_ref":"","changes":changes}
    # Shape is accepted by ReleaseClosure's JSON import. The evidence envelope
    # remains separate from its strict execution contract.
    envelope={"schema":"ifc-product-closure-draft/v1","contract":contract,"mappings":{},
              "evidence":{"comparison_sha256":confirmed,"baseline":review["baseline"],"current":review["current"],
                          "comparison_common_coordinates":coordinates,"selected_changes":evidence},
              "limitations":["Mapeo documental declarado por autor, no equivalencia inferida ni aprobación técnica.",
                             "Sólo cambios exactos de metadato de ocurrencia o longitud tipada comparable; no cambios geométricos, relaciones ni evidencia ausente.",
                             "Las longitudes se expresan mediante representación numérica IFC parseada y factor decimal explícito; no es texto STEP literal. El autor puede declarar formato decimal equivalente, sin redondear ni cambiar el valor.",
                             "Los valores de cierre se contrastan como texto exacto. Conserva este sobre de evidencia; su importación no sustituye revisión de fuentes, mapeos, autorización ni emisión."]}
    envelope["evidence_sha256"]=proposal_id(envelope)
    return envelope


def _checked_hash(obj,key,expected=None):
    if not isinstance(obj,dict):
        raise ValueError("Objeto de evidencia inválido.")
    claimed=obj.get(key)
    try:actual=proposal_id({k:v for k,v in obj.items() if k!=key})
    except (TypeError,ValueError,RecursionError,UnicodeError) as exc:
        raise ValueError("Contenido de evidencia inválido.") from exc
    if not isinstance(claimed,str) or claimed!=actual or (expected is not None and expected!=actual):
        raise ValueError("Hash de evidencia ausente, modificado o desactualizado.")
    return claimed


def _checked_changes(contract,approved):
    if (not isinstance(contract,dict) or set(contract)!={"approved","approved_by","approval_ref","changes"} or
        contract["approved"] is not approved or (approved and (not safe_text(contract["approved_by"]) or not safe_text(contract["approval_ref"]))) or
        (not approved and (contract["approved_by"]!="" or contract["approval_ref"]!=""))):
        raise ValueError("Contrato de cierre incompatible con la declaración esperada.")
    changes=contract["changes"]
    if not isinstance(changes,list) or not 1<=len(changes)<=100:
        raise ValueError("Contrato sin cambios acotados.")
    index={}
    for c in changes:
        if (not isinstance(c,dict) or set(c)!={"id","field","old","new","unit","required_roles"} or
            not all(isinstance(c[k],str) and TOKEN.fullmatch(c[k]) for k in ("id","field")) or
            not all(safe_text(c[k]) for k in ("old","new","unit")) or c["old"]==c["new"] or
            not isinstance(c["required_roles"],list) or not c["required_roles"] or
            not all(isinstance(r,str) and r in ROLES for r in c["required_roles"]) or len(c["required_roles"])!=len(set(c["required_roles"]))):
            raise ValueError("Cambio contractual inválido.")
        key=(c["id"],c["field"])
        if key in index:raise ValueError("Celda canónica duplicada.")
        index[key]=c
    return index


def verify_draft(envelope,approved_contract,receipt=None,expected_evidence_sha256=None):
    """Compare exact documentary mappings, not IFC files, certificates or signatures.

    Optional receipt binding checks content hashes and contract agreement only.
    Use the release ledger's independent output re-read for actual closure proof.
    No source IFC parse, no network, and no external authentication.
    """
    envelope_hash=_checked_hash(envelope,"evidence_sha256",expected_evidence_sha256)
    if envelope.get("schema")!="ifc-product-closure-draft/v1" or envelope.get("mappings")!={}:
        raise ValueError("Sobre de borrador IFC incompatible.")
    original=_checked_changes(envelope.get("contract"),False)
    approved=_checked_changes(approved_contract,True)
    evidence=envelope.get("evidence")
    if not isinstance(evidence,dict):raise ValueError("Evidencia IFC ausente.")
    hashes={}
    for side in ("baseline","current"):
        data=evidence.get(side)
        if not isinstance(data,dict) or not all(isinstance(data.get(k),str) and re.fullmatch(r"[a-f0-9]{64}",data[k]) for k in ("source_sha256","register_sha256")):
            raise ValueError("Procedencia IFC incompleta.")
        hashes[side]={k:data[k] for k in ("source_sha256","register_sha256")}
    ledger_hash=evidence.get("comparison_sha256")
    if not isinstance(ledger_hash,str) or not re.fullmatch(r"[a-f0-9]{64}",ledger_hash):
        raise ValueError("Hash de comparación IFC ausente.")
    selected=evidence.get("selected_changes")
    if not isinstance(selected,list) or len(selected)!=len(original):
        raise ValueError("Selección y contrato IFC no coinciden.")
    source_by_key={}
    for item in selected:
        if not isinstance(item,dict) or not isinstance(item.get("mapping"),dict) or not isinstance(item.get("contract_change"),dict) or not isinstance(item.get("ifc_change"),dict):
            raise ValueError("Mapeo fuente incompleto.")
        mapping=item["mapping"];key=(mapping.get("id"),mapping.get("field"))
        if not all(isinstance(k,str) for k in key) or key in source_by_key or original.get(key)!=item["contract_change"]:
            raise ValueError("El cambio contractual no coincide con la evidencia seleccionada.")
        guid=mapping.get("guid")
        if (mapping.get("confirm_mapping") is not True or not isinstance(guid,str) or mapping.get("unit")!=item["contract_change"]["unit"] or
            not isinstance(mapping.get("required_roles"),list) or not all(isinstance(r,str) for r in mapping["required_roles"]) or
            sorted(mapping["required_roles"])!=sorted(item["contract_change"]["required_roles"])):
            raise ValueError("Declaración de mapeo fuente inconsistente.")
        for side in ("before_identity","after_identity"):
            identity=item.get(side)
            if not isinstance(identity,dict) or identity.get("guid")!=guid or identity.get("identity_status")!="unique" or type(identity.get("step_id"))!=int:
                raise ValueError("Identidad fuente inconsistente.")
        if item["before_identity"].get("ifc_class")!=item["after_identity"].get("ifc_class"):
            raise ValueError("Clase IFC inconsistente.")
        try:
            raw_old,raw_new=_values(item["ifc_change"],mapping["unit"],mapping,allow_legacy=True)
        except (KeyError,TypeError,AttributeError,ValueError) as exc:
            raise ValueError("Hecho IFC seleccionado incompatible.") from exc
        if (raw_old,raw_new)!=(item["contract_change"]["old"],item["contract_change"]["new"]):
            raise ValueError("Los valores de mapeo no coinciden con el hecho IFC declarado.")
        # Preserve full source STEP/typed values in the provenance report.
        source_by_key[key]=item
    if set(source_by_key)!=set(original):
        raise ValueError("Faltan evidencias de cambios del contrato IFC.")
    receipt_hash=None
    if receipt is not None:
        receipt_hash=_checked_hash(receipt,"receipt_sha256")
        if receipt.get("status") not in {"verified_declared_tabular_closure","verified_declared_mixed_closure"} or receipt.get("contract")!=approved_contract:
            raise ValueError("Recibo de cierre no coincide con contrato aprobado.")
        for field in ("preview","verification"):
            report=receipt.get(field)
            _checked_hash(report,"preview_sha256")
            if report.get("contract_sha256")!=proposal_id(approved_contract) or report.get("status")!="review_required" or report.get("blockers"):
                raise ValueError("Contrato o estado del recibo inconsistente.")
        if receipt["verification"].get("proposals"):
            raise ValueError("Recibo no declara relectura completa.")
    rows=[]
    for key,mapped in original.items():
        actual=approved.get(key)
        differing=[] if actual is None else [k for k in ("old","new","unit","required_roles")
              if (sorted(mapped[k])!=sorted(actual[k]) if k=="required_roles" else mapped[k]!=actual[k])]
        rows.append({"canonical_id":key[0],"field":key[1],
                     "status":"missing_in_approved_contract" if actual is None else "mapping_changed" if differing else "exact_mapping_match",
                     "differing_fields":differing,"expected":mapped,"approved":actual,"source_evidence":source_by_key[key]})
    unrelated=[approved[k] for k in approved if k not in original]
    all_match=all(r["status"]=="exact_mapping_match" for r in rows)
    return {"status":"all_exact_mappings_match" if all_match and not unrelated else "matched_with_unlinked_changes" if all_match else "mapping_mismatch",
            "draft_evidence_sha256":envelope_hash,"expected_draft_hash_supplied":expected_evidence_sha256 is not None,
            "closure_contract_sha256":proposal_id(approved_contract),"closure_receipt_sha256":receipt_hash,
            "ifc_provenance":{**hashes,"comparison_sha256":ledger_hash},"ifc_sources_reread":False,
            "receipt_output_files_reread":False,"identity_authenticated":False,
            "all_draft_changes_match":all_match,"all_approved_changes_linked":all_match and not unrelated,
            "mapped_changes":rows,"unlinked_approved_changes":unrelated,
            "limitations":["Compara contenido y hashes, no autentica emisor o aprobación. Un sobre rehashado por terceros no es autenticado; fija y conserva el SHA original.",
                           "No se releyeron IFC ni copias de Office. El verificador independiente del ledger debe comprobar la emisión real.",
                           "Cambios aprobados sin mapeo IFC se informan aparte; no se atribuyen a un GUID por parecido."]}
