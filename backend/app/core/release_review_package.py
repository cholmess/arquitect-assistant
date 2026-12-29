"""Exact transient release review handoff, never an issue/submission."""
import io
import json
import zipfile
from app.core import release_ledger as ledger, release_closure as closure, issue_gate

MAX_PACKAGE=42*1024*1024
MAX_CHECKLIST=8*1024*1024
LIMITS=(ledger.MAX_ZIP,ledger.MAX_JSON,issue_gate.MAX_CSV,ledger.MAX_MAPPING,ledger.MAX_JSON)
INPUT_MEMBERS=("cierre-documental.zip","control-entrega.json","registro-laminas.csv","vinculos-cambio-lamina.csv","expediente-cambio.json")
CHECKLIST_NAME="revision-planos.csv"
MANIFEST_NAME="paquete-revision.json"
ALL_MEMBERS=(*INPUT_MEMBERS,CHECKLIST_NAME,MANIFEST_NAME)

def build(closure_zip,gate_json,register_csv,mapping_csv,ledger_json):
    """Reproduce ledger from all 4 upstream bytes and compare exact fifth JSON."""
    inputs=(closure_zip,gate_json,register_csv,mapping_csv,ledger_json)
    if not all(isinstance(blob,bytes) and 0<len(blob)<=bound for blob,bound in zip(inputs,LIMITS)):
        raise ValueError("Archivos del paquete de revisión fuera de límites.")
    replay=ledger.build(*inputs[:4])
    manifest=replay["manifest"]
    # Session retains backend's exact UTF-8 receipt. No lenient parsing,
    # whitespace normalization, rehash or historical receipt promotion.
    if replay["manifest_json"].encode("utf-8")!=ledger_json:
        raise ValueError("El expediente original no coincide con la reproducción exacta; prepara uno nuevo con estas fuentes.")
    if (manifest.get("status") not in ("blocked","human_drawing_review_required")
            or manifest.get("professional_approval") is not False
            or manifest["counts"].get("drawing_content_reviewed")!=0
            or manifest["verification_boundaries"].get("drawing_artifact_bytes_rechecked") is not False):
        raise ValueError("El expediente no declara el alcance de revisión pendiente admitido.")
    # Match the existing separate review-CSV download, including UTF-8 BOM.
    checklist=b"\xef\xbb\xbf"+replay["checklist_csv"].encode("utf-8")
    if not 0<len(checklist)<=MAX_CHECKLIST:raise ValueError("Lista de revisión excede límites.")
    parts=dict(zip(INPUT_MEMBERS,inputs))
    parts[CHECKLIST_NAME]=checklist
    package_manifest={
        "schema":"release-review-package/v1",
        "status":"documentary_review_blocked" if manifest["status"]=="blocked" else "human_drawing_review_required",
        "ledger_declared_status":manifest["status"],
        "ledger_manifest_sha256":manifest["manifest_sha256"],
        "ledger_file_sha256":closure.sha(ledger_json),
        "ledger_exactly_reproduced":True,
        "closure_zip_preserved_untouched":True,
        "gate_source_artifact_members_added":False,
        "gate_source_artifact_bytes_rechecked":False,
        "drawing_content_reviewed":False,
        "receipt_authorship_authenticated":False,
        "professional_approval":False,
        "submission_performed":False,
        "impact_scope_completeness_verified":False,
        "counts":manifest["counts"],
        "members":[{"name":name,"bytes":len(blob),"sha256":closure.sha(blob)} for name,blob in parts.items()],
        "limitations":[
            "Paquete para revisión documental humana; no constituye emisión, entrega, firma, autenticación ni aprobación profesional.",
            "Los cinco archivos de sesión se conservan byte por byte. El expediente se reprodujo exactamente con cierre, control, registro y vínculos aportados; la lista CSV nueva queda sin decisiones humanas.",
            "No se agregan ni se releen los PDF/DXF originales vinculados por control de entrega. El ZIP de cierre anidado se preserva completo y puede contener sus propios DXF de origen y copias de atributos declarados; eso no equivale a replay de originales del control.",
            "No se verifica contenido de láminas, geometría, cálculos, completitud del impacto ni normativa. Si el expediente estaba bloqueado sigue bloqueado. Las huellas propias no son firmas.",
        ],
    }
    package_manifest["package_manifest_sha256"]=ledger.digest(package_manifest)
    parts[MANIFEST_NAME]=json.dumps(package_manifest,ensure_ascii=False,sort_keys=True,separators=(",",":"),allow_nan=False).encode()
    if sum(map(len,parts.values()))>MAX_PACKAGE:raise ValueError("Paquete de revisión excede límites.")
    out=io.BytesIO()
    with zipfile.ZipFile(out,"w",compression=zipfile.ZIP_STORED,allowZip64=False) as z:
        for name,blob in parts.items():
            info=zipfile.ZipInfo(name,date_time=(1980,1,1,0,0,0))
            info.compress_type=zipfile.ZIP_STORED
            info.external_attr=0o100644<<16
            z.writestr(info,blob)
    raw=out.getvalue()
    if len(raw)>MAX_PACKAGE:raise ValueError("Paquete de revisión excede límites.")
    # Bounded fixed-name readback, no source extraction and no flattening.
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        members=z.infolist()
        if tuple(i.filename for i in members)!=ALL_MEMBERS or len(set(i.filename for i in members))!=len(ALL_MEMBERS) or sum(i.file_size for i in members)>MAX_PACKAGE:
            raise ValueError("Inventario del paquete de revisión incoherente.")
        if any(z.read(name)!=blob for name,blob in parts.items()):
            raise ValueError("El paquete de revisión no conserva exactamente sus archivos.")
    return raw
