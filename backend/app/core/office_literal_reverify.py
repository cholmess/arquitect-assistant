"""Independent original→literal derivative reverification, never authority or approval."""
import csv,json,re,struct,zipfile
from app.core import release_closure as closure,office_literal_register as literal
from app.core.office_format_triage import file_format

MAX_PROOF=literal.MAX_REPORT
MAX_DEPTH=24
MAX_STRUCTURE=100000
HEX=re.compile(r"[a-f0-9]{64}\Z")
PROOF_KEYS={"schema","source_name","source_sha256","source_bytes","selection","selection_sha256",
            "derived_csv_sha256","selected_rows","selected_columns","selected_cells","inventory",
            "cell_provenance","source_modified","source_approval_inferred","derived_register_approved",
            "labels_are_user_declarations","no_unit_conversion","limitations","report_sha256"}
CHECKS=("proof_integrity","source_name_exact","source_bytes_match","derivative_declared_sha_match",
        "scope_reproduced","derivative_bytes_reproduced","semantic_provenance_reproduced")

def require(ok,detail):
    if not ok:raise ValueError(detail)

def canonical(obj):
    return json.dumps(obj,sort_keys=True,ensure_ascii=False,separators=(",",":"),allow_nan=False).encode("utf-8")

def strict_decode(blob):
    """Bound lexical nesting before parser allocation; no duplicate keys or floats."""
    require(isinstance(blob,bytes) and 0<len(blob)<=MAX_PROOF,"Evidencia JSON fuera de límites.")
    try:text=blob.decode("utf-8")
    except UnicodeError as exc:raise ValueError("Evidencia debe ser JSON UTF-8.") from exc
    depth=0;structure=0;quoted=False;escape=False
    for c in text:
        if quoted:
            if escape:escape=False
            elif c=="\\":escape=True
            elif c=='"':quoted=False
        elif c=='"':quoted=True
        elif c in "[{":
            depth+=1;structure+=1
            require(depth<=MAX_DEPTH and structure<=MAX_STRUCTURE,"Evidencia JSON demasiado compleja.")
        elif c in "]}":
            depth-=1;require(depth>=0,"Evidencia JSON inválida.")
        elif c in ",:":
            structure+=1;require(structure<=MAX_STRUCTURE,"Evidencia JSON demasiado compleja.")
    require(depth==0 and not quoted,"Evidencia JSON incompleta.")
    def unique(pairs):
        out={}
        for k,v in pairs:
            require(k not in out,"Clave duplicada en evidencia JSON.")
            out[k]=v
        return out
    def integer(raw):
        require(len(raw)<=16,"Número de evidencia fuera de límites.")
        return int(raw)
    def reject(_):raise ValueError("Evidencia admite sólo enteros, no flotantes ni constantes.")
    try:
        obj=json.loads(text,object_pairs_hook=unique,parse_int=integer,parse_float=reject,parse_constant=reject)
        # Reject surrogate escape sequences even if json.loads admitted them.
        canonical(obj)
        return obj
    except (UnicodeError,TypeError,RecursionError,json.JSONDecodeError) as exc:raise ValueError("Evidencia JSON inválida.") from exc

def valid_names(options):
    if not isinstance(options,dict) or set(options)!={"source_name","derivative_name"}:return False
    try:return (file_format(options["source_name"]) in ("xlsx","csv") and closure.safe_text(options["source_name"],255)
                and file_format(options["derivative_name"])=="csv" and closure.safe_text(options["derivative_name"],255))
    except (ValueError,TypeError):return False

def valid_transport(options,sizes):
    return valid_names(options) and isinstance(sizes,list) and len(sizes)==3 and all(type(n) is int and 0<n<=lim for n,lim in zip(sizes,(closure.MAX_BYTES,literal.MAX_CSV,MAX_PROOF)))

def validate_proof(proof):
    require(isinstance(proof,dict) and set(proof)==PROOF_KEYS and proof["schema"]=="office-literal-register/v1","Esquema de procedencia literal no admitido.")
    require(all(isinstance(proof[k],str) and HEX.fullmatch(proof[k]) for k in ("source_sha256","selection_sha256","derived_csv_sha256","report_sha256")),"Huellas de procedencia inválidas.")
    require(isinstance(proof["source_name"],str) and closure.safe_text(proof["source_name"],255) and file_format(proof["source_name"]) in ("xlsx","csv"),"Nombre de fuente de procedencia inválido.")
    require(type(proof["source_bytes"]) is int and 0<proof["source_bytes"]<=closure.MAX_BYTES,"Tamaño fuente de procedencia inválido.")
    require(all(proof[k] is False for k in ("source_modified","source_approval_inferred","derived_register_approved")) and proof["labels_are_user_declarations"] is True and proof["no_unit_conversion"] is True,"La procedencia no representa una derivación literal sin aprobación.")
    inv=proof["inventory"];fmt=file_format(proof["source_name"])
    inv_keys={"source_row_records","last_source_row"}|({"formula_cells_outside_selection","merged_ranges_outside_selection","selected_worksheet","numeric_values_are_stored_lexical_not_visual_format"} if fmt=="xlsx" else {"coordinate_basis"})
    require(isinstance(inv,dict) and set(inv)==inv_keys and all(type(inv[k]) is int and inv[k]>=0 for k in inv_keys & {"source_row_records","last_source_row","formula_cells_outside_selection","merged_ranges_outside_selection"})
            and isinstance(proof["limitations"],list) and len(proof["limitations"])==3 and all(isinstance(x,str) and 0<len(x)<=512 for x in proof["limitations"]),"Metadatos de procedencia inválidos.")
    selection=proof["selection"]
    require(len(canonical(selection))<=literal.MAX_SELECTION,"Selección de procedencia supera límite.")
    rows,cols,_=literal.validate_request(fmt,selection)
    require(inv["source_row_records"]>=len(rows) and inv["last_source_row"]>=rows[-1],"Inventario de procedencia no coincide con selección.")
    if fmt=="xlsx":require(inv["selected_worksheet"]==selection["worksheet"] and inv["numeric_values_are_stored_lexical_not_visual_format"] is True,"Inventario XLSX de procedencia inválido.")
    else:require(inv["coordinate_basis"]=="CSV logical records (not physical text lines)","Base de coordenadas CSV no admitida.")
    counts={"selected_rows":len(rows),"selected_columns":len(cols),"selected_cells":len(rows)*len(cols)}
    require(all(type(proof[k]) is int and proof[k]==n for k,n in counts.items()),"Recuento de procedencia no coincide con selección.")
    records=proof["cell_provenance"]
    require(isinstance(records,list) and len(records)==len(rows),"Filas de procedencia no coinciden con selección.")
    for i,(r,row) in enumerate(zip(records,rows),2):
        require(isinstance(r,dict) and set(r)=={"output_row","source_row","cells"} and type(r["output_row"]) is int and type(r["source_row"]) is int and r["output_row"]==i and r["source_row"]==row and isinstance(r["cells"],list) and len(r["cells"])==len(cols),"Coordenadas de procedencia no coinciden con selección.")
        for j,(c,col) in enumerate(zip(r["cells"],cols),1):
            coord=literal.reference(row,col) if fmt=="xlsx" else f"R{row}C{col}"
            require(isinstance(c,dict) and set(c)=={"output_column","source_coordinate","stored_kind","value_sha256"} and type(c["output_column"]) is int and c["output_column"]==j and c["source_coordinate"]==coord and c["stored_kind"] in ("literal_text","raw_numeric_lexical") and isinstance(c["value_sha256"],str) and HEX.fullmatch(c["value_sha256"]),"Celda de procedencia inválida.")
    return counts

def verify(source_name,derivative_name,source,derivative,proof_blob):
    """Re-read the original and regenerate exact bytes+semantic proof.

    A matching envelope is self-consistent, not authenticated. Proof bytes are
    separately hashed; harmless JSON whitespace/order may vary while exact
    canonical semantics and CSV bytes must match.
    """
    opts={"source_name":source_name,"derivative_name":derivative_name}
    require(all(isinstance(x,bytes) for x in (source,derivative,proof_blob)) and valid_transport(opts,[len(source),len(derivative),len(proof_blob)]),"Archivos de reverificación fuera de límites.")
    checks={k:False for k in CHECKS}
    failure=None;counts=None;declared=None;reproduced=None
    base={"schema":"office-literal-reverification/v1","uploaded_source_name":source_name,"uploaded_derivative_name":derivative_name,
          "uploaded_source_sha256":closure.sha(source),"uploaded_source_bytes":len(source),
          "uploaded_derivative_sha256":closure.sha(derivative),"uploaded_derivative_bytes":len(derivative),
          "uploaded_proof_bytes_sha256":closure.sha(proof_blob),"uploaded_proof_bytes":len(proof_blob)}
    try:
        proof=strict_decode(proof_blob);counts=validate_proof(proof)
        declared={"proof_report_sha256":proof["report_sha256"],"selection_sha256":proof["selection_sha256"]}
        # Canonical byte comparison later is deliberate: dict equality would
        # equate booleans and integers, and silently tolerate semantic drift.
        checks["proof_integrity"]=(closure.sha(canonical({k:v for k,v in proof.items() if k!="report_sha256"}))==proof["report_sha256"]
                                  and closure.sha(canonical(proof["selection"]))==proof["selection_sha256"])
        checks["source_name_exact"]=source_name==proof["source_name"]
        checks["source_bytes_match"]=(base["uploaded_source_sha256"]==proof["source_sha256"] and len(source)==proof["source_bytes"])
        checks["derivative_declared_sha_match"]=base["uploaded_derivative_sha256"]==proof["derived_csv_sha256"]
        if not checks["proof_integrity"]:failure="proof_integrity_mismatch"
        elif not checks["source_name_exact"]:failure="source_name_mismatch"
        elif not checks["source_bytes_match"]:failure="source_bytes_mismatch"
        elif not checks["derivative_declared_sha_match"]:failure="derivative_sha_mismatch"
        else:
            try:
                exact,actual=literal.derive(source_name,source,proof["selection"])
                checks["scope_reproduced"]=True
                checks["derivative_bytes_reproduced"]=exact==derivative
                checks["semantic_provenance_reproduced"]=canonical(actual)==canonical(proof)
                reproduced={"proof_report_sha256":actual["report_sha256"],"derived_csv_sha256":actual["derived_csv_sha256"]}
                if not checks["derivative_bytes_reproduced"]:failure="rederived_csv_bytes_mismatch"
                elif not checks["semantic_provenance_reproduced"]:failure="semantic_provenance_mismatch"
            except (ValueError,TypeError,UnicodeError,RecursionError,csv.Error,zipfile.BadZipFile,RuntimeError,struct.error,OverflowError):
                failure="source_scope_no_longer_admitted"
    except (ValueError,TypeError,KeyError,UnicodeError,RecursionError):
        failure="proof_invalid_or_unsupported"
    verified=all(checks.values()) and failure is None
    result={**base,"status":"literal_derivative_reverified" if verified else "literal_derivative_reverification_blocked",
            "reverified":verified,"failure":failure,"checks":checks,"declared_proof":declared,
            "reproduced_proof":reproduced,"verified_counts":counts if verified else None,
            "source_modified":False,"source_authority_authenticated":False,"professional_approval_inferred":False,
            "derived_register_adopted":False,"native_writeback_performed":False,
            "limitations":["Se reproduce únicamente la selección declarada con los bytes de origen y CSV aportados, bajo los límites vigentes.",
                           "El JSON se compara semánticamente de forma canónica; su archivo aportado se identifica también por SHA de bytes.",
                           "No prueba autoría, autoridad del origen, completitud, equivalencia profesional, diseño ni aprobación; no adopta el derivado ni modifica archivos."]}
    result["reverification_sha256"]=closure.sha(canonical(result))
    return result
