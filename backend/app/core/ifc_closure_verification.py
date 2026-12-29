"""Operational, source-reread IFC-to-document provenance. No file persistence."""
import io
import json
import re
import zipfile
from app.core.cad_revision import proposal_id,sha
from app.core.ifc_products import MAX_BYTES as MAX_IFC
from app.core.ifc_product_closure import draft,verify_draft,_checked_hash
from app.core import release_ledger as ledger
from app.core.cad_execution import run as execute

MAX_DRAFT=2*1024*1024
MAX_CLOSURE=ledger.MAX_ZIP
MAX_PACKET=4*1024*1024
HEX=re.compile(r"[a-f0-9]{64}\Z")


def _optional_hash(value):
    if value is None or value=="":return None
    if not isinstance(value,str) or not HEX.fullmatch(value):
        raise ValueError("SHA-256 esperado inválido; ingresa 64 caracteres hexadecimales en minúscula.")
    return value


def _reread_draft(before_name,before,current_name,current,draft_blob,pin):
    if not draft_blob or len(draft_blob)>MAX_DRAFT:
        raise ValueError("Borrador JSON vacío o supera 2 MB.")
    try:envelope=ledger.decode(draft_blob)
    except (ValueError,UnicodeError,RecursionError) as exc:
        raise ValueError("Borrador JSON IFC inválido o ambiguo.") from exc
    h=_checked_hash(envelope,"evidence_sha256",pin)
    if envelope.get("schema")!="ifc-product-closure-draft/v1":
        raise ValueError("Esquema de borrador IFC no admitido.")
    evidence=envelope.get("evidence")
    if not isinstance(evidence,dict):raise ValueError("Borrador sin evidencia IFC.")
    coordinates=evidence.get("comparison_common_coordinates")
    confirmed=evidence.get("comparison_sha256")
    if type(coordinates)!=bool or not isinstance(confirmed,str) or not HEX.fullmatch(confirmed):
        raise ValueError("Marco declarado o SHA de comparación IFC inválido.")
    selected=evidence.get("selected_changes")
    if not isinstance(selected,list) or not 1<=len(selected)<=100 or not all(isinstance(s,dict) and isinstance(s.get("mapping"),dict) for s in selected):
        raise ValueError("Selección de hechos IFC vacía o fuera de límites.")
    sources=[]
    for key,name,blob in (("baseline",before_name,before),("current",current_name,current)):
        declared=evidence.get(key)
        if not isinstance(declared,dict) or not isinstance(declared.get("source_file"),str) or not isinstance(declared.get("source_sha256"),str):
            raise ValueError("Borrador sin identidad de ambas fuentes IFC.")
        if not isinstance(blob,bytes) or not blob or len(blob)>MAX_IFC:
            raise ValueError("Cada IFC debe ser no vacío y de hasta 16 MB.")
        actual=sha(blob)
        if actual!=declared["source_sha256"]:
            raise ValueError("Los bytes del IFC "+("anterior" if key=="baseline" else "actual")+" no corresponden al borrador.")
        sources.append({"side":key,"declared_filename":declared["source_file"],"uploaded_filename":name,
                        "filename_matches":declared["source_file"]==name,"source_sha256":actual,
                        "register_sha256":declared.get("register_sha256"),"bytes":len(blob)})
    # Filenames participate in the ledger digest. Use explicitly declared names
    # only after independently comparing immutable source bytes; a renamed
    # upload is recorded rather than pretending the name is unchanged.
    try:
        fresh=draft(sources[0]["declared_filename"],before,sources[1]["declared_filename"],current,
                    coordinates,confirmed,[s["mapping"] for s in selected])
    except ValueError as exc:
        raise ValueError("No se reprodujo el borrador desde los IFC con el alcance actual; vuelve a generarlo y revisar los mapeos.") from exc
    if fresh!=envelope or fresh["evidence_sha256"]!=h:
        raise ValueError("El borrador o sus hechos/STEP IDs no coinciden con la extracción IFC reproducida.")
    fresh_rows=fresh["evidence"]["selected_changes"]
    row_digests=[{"source_row_sha256":proposal_id(s),"recomputed_row_sha256":proposal_id(f)}
                 for s,f in zip(selected,fresh_rows)]
    return envelope,fresh,sources,row_digests


def _verified_receipt(blob):
    if not isinstance(blob,bytes) or not blob or len(blob)>MAX_CLOSURE:
        raise ValueError("ZIP de cierre vacío o supera 16 MB.")
    # Existing isolated, bounded release action invokes closure_contents(),
    # independently re-reading actual CSV/XLSX/DOCX output cells and
    # native DXF source/copy byte proof when explicitly declared. The
    # exact same immutable ZIP bytes are then used only to decode the bounded
    # receipt JSON; no native/Office parser runs in the web process.
    proof=execute("release_ledger_template",{},[blob])
    try:
        with zipfile.ZipFile(io.BytesIO(blob)) as z:
            info=z.getinfo("closure-evidence.json")
            if info.file_size>ledger.MAX_JSON:raise ValueError("Recibo de cierre demasiado grande.")
            with z.open(info) as stream:raw=stream.read(ledger.MAX_JSON+1)
        receipt=ledger.decode(raw)
        if _checked_hash(receipt,"receipt_sha256")!=proof.get("receipt_sha256"):
            raise ValueError("Recibo no coincide con salida del verificador documental.")
    except (ValueError,KeyError,AttributeError,TypeError,UnicodeError,RecursionError,zipfile.BadZipFile,RuntimeError) as exc:
        raise ValueError("No fue posible vincular el recibo con las copias releídas.") from exc
    return receipt,proof


def verify(before_name,before,current_name,current,draft_blob,closure_blob,expected_draft_sha256=None,expected_contract_sha256=None):
    pin=_optional_hash(expected_draft_sha256);contract_pin=_optional_hash(expected_contract_sha256)
    envelope,fresh,sources,row_digests=_reread_draft(before_name,before,current_name,current,draft_blob,pin)
    receipt,proof=_verified_receipt(closure_blob)
    contract=receipt["contract"]
    contract_hash=proposal_id(contract)
    if contract_pin is not None and contract_pin!=contract_hash:
        raise ValueError("El SHA del contrato aprobado no coincide con el recibo.")
    relation=verify_draft(envelope,contract,receipt,pin)
    previous={(r["canonical_id"],r["field"],r["role"]):r for r in receipt["preview"]["coverage"]}
    def output_roles(c):
        roles=[]
        if c is None:return roles
        for r in receipt["verification"]["coverage"]:
            if (r["canonical_id"],r["field"])!=(c["id"],c["field"]):continue
            old=previous[(c["id"],c["field"],r["role"])]
            roles.append({"role":r["role"],"file":r["file"],"format":r.get("format","csv"),"native_reference":ledger.role_reference(r),
                          "output_sha256":receipt["outputs"][r["file"]]["sha256"],"output_bytes":receipt["outputs"][r["file"]]["bytes"],
                          "observed_value":r["observed"],"observed_unit":r["observed_unit"],"status":r["status"],
                          "output_row_sha256":proposal_id(r),"verified_output_row":r,
                          "prior_declared_observed":old["observed"],"prior_declared_status":old["status"],
                          "prior_input_sha256":old["sha256"],"original_document_reread":r.get("format")=="dxf" and r["file"] in receipt.get("native_dxf_sources",{})})
        return roles
    rows=[]
    for row,digests in zip(relation["mapped_changes"],row_digests):
        roles=output_roles(row["approved"])
        exact=row["status"]=="exact_mapping_match"
        rows.append({**row,**digests,"ifc_fact_reproduced":True,
                     "closure_output_proof":roles,"output_proof_for_exact_ifc_mapping":exact,
                     "manual_action":("Conservar vínculo; falta revisión profesional del significado y alcance." if exact else
                                      "Resolver diferencia entre el mapeo IFC reproducido y el contrato declarado; no atribuir esas copias al cambio IFC.")})
    unrelated=[{"approved":c,"closure_output_proof":output_roles(c),"manual_action":"Declarar otro origen documental; no se vincula por similitud."}
               for c in relation["unlinked_approved_changes"]]
    packet={"schema":"ifc-closure-reverification/v1","status":relation["status"],
            "draft_evidence_sha256":envelope["evidence_sha256"],"recomputed_draft_sha256":fresh["evidence_sha256"],
            "comparison_sha256":fresh["evidence"]["comparison_sha256"],"sources":sources,
            "closure_zip_sha256":sha(closure_blob),"closure_receipt_sha256":receipt["receipt_sha256"],
            "closure_contract_sha256":contract_hash,"closure_outputs":receipt["outputs"],
            "draft_pin_supplied":pin is not None,"contract_pin_supplied":contract_pin is not None,
            "ifc_sources_reread":True,"closure_output_files_reread":True,"original_office_inputs_reread":False,
            "native_dxf_original_reread":bool(receipt.get("native_dxf_sources")),
            "identity_authenticated":False,"professional_approval_verified":False,
            "all_draft_changes_match":relation["all_draft_changes_match"],"all_approved_changes_linked":relation["all_approved_changes_linked"],
            "manual_declarations":{"mapping_confirmed_in_draft":True,"common_coordinates_declared":fresh["evidence"]["comparison_common_coordinates"],
                                   "approval_declared_by":contract["approved_by"],"approval_reference":contract["approval_ref"],"identity_authenticated":False},
            "coverage":{"draft_changes":len(rows),"exact_mapping_matches":sum(r["status"]=="exact_mapping_match" for r in rows),
                        "changed_or_missing_mappings":sum(r["status"]!="exact_mapping_match" for r in rows),
                        "unlinked_approved_changes":len(unrelated),"closure_contract_changes":proof["changes"],
                        "output_roles_rechecked":len(receipt["verification"]["coverage"])},
            "mapped_changes":rows,"unlinked_approved_changes":unrelated,
            "unsupported":["Cambios IFC sin selección no quedan vinculados a copias; el flujo no afirma cobertura de toda la revisión.",
                           "Geometría, nueva clase/identidad ambigua, relaciones, origen/giro, semántica no demostrada, evidencia ausente y unidades irresueltas.",
                           "No se releen entradas Office originales, ni PDF o contenido gráfico de láminas. En DXF nativo declarado se relee la fuente/copia exacta y el ATTRIB autorizado, no ajuste visual ni geometría técnica.",
                           "No se autentican autor, aprobación, firma, permiso ni cumplimiento técnico."],
            "limitations":["Los dos IFC se extrajeron nuevamente y el borrador completo (incluidos hechos y filas) coincidió exactamente. La equivalencia semántica de campo/ID sigue siendo declarada por el autor.",
                           "El lector documental aislado releyó copias emitidas, comprobó roles/celdas/atributos/valores/unidades y vínculo del recibo. Evidencia previa de Office es declaración; DXF sólo reabre el original incluido y reconstruye los cambios de bytes aprobados.",
                           "Los hashes fijados ayudan a detectar cambios; incluso un hash correctamente recalculado no autentica a quien emite."]}
    packet["evidence_packet_sha256"]=proposal_id(packet)
    if len(json.dumps(packet,ensure_ascii=False,separators=(",",":")).encode())>MAX_PACKET:
        raise ValueError("Paquete de evidencia excede 4 MB; divide los cambios.")
    return packet
