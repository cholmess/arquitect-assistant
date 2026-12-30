"""Source-bound release case ledger: verified tabular outputs + sheet-metadata receipt.

This is an evidence join, not a signature or an engineering approval. Tabular output
bytes are re-read; underlying PDF/DXF and original CSV bytes are not in this
workflow. A valid report hash is an integrity check, not proof of authorship.
"""
import base64
import binascii
import csv
import copy
import io
import json
import math
import re
import struct
import unicodedata
import zipfile
import zlib
from collections import Counter
from pathlib import PurePosixPath

from app.core import issue_gate as gate, release_closure as closure

MAX_ZIP = 16 * 1024 * 1024
MAX_JSON = 8 * 1024 * 1024
MAX_MAPPING = 256 * 1024
MAX_EDGES = 1000
MAX_CENTRAL_DIRECTORY = 128 * 1024
HEX = re.compile(r"[0-9a-f]{64}\Z")
HANDLE = re.compile(r"[0-9A-Fa-f]{1,16}\Z")
FIELDS = ("canonical_id", "field", "sheet_id", "sheet_revision")


def fail(message):
    raise ValueError(message)


def digest(obj):
    return closure.digest(obj)


def good_hash(value):
    return isinstance(value, str) and HEX.fullmatch(value) is not None


def checked_hash(obj, key):
    if not isinstance(obj, dict) or not good_hash(obj.get(key)):
        fail("Hash de evidencia ausente o inválido: " + key)
    if digest({k: v for k, v in obj.items() if k != key}) != obj[key]:
        fail("Hash de evidencia no coincide: " + key)


def pairs(items):
    result = {}
    for k, v in items:
        if k in result:
            fail("Clave JSON duplicada.")
        result[k] = v
    return result


def decode(raw):
    if not raw or len(raw) > MAX_JSON:
        fail("JSON vacío o supera 8 MB.")
    return json.loads(raw.decode("utf-8-sig"), object_pairs_hook=pairs,
                      parse_constant=lambda value: fail("Constante JSON no admitida."))


def _exact_closure_member(blob,info,cursor,directory_offset):
    # The verified closure writer emits seekable ordinary local records with
    # ASCII fixed names, no extra fields/data descriptors/comments. Merely
    # trusting the central directory allows concealed orphan local members or
    # trailing DEFLATE payload to be preserved in a later review package.
    if info.header_offset!=cursor or cursor+30>directory_offset or blob[cursor:cursor+4]!=b"PK\x03\x04":
        fail("Registro local ZIP de cierre oculto o incoherente.")
    _,flags,method,_,_,crc,compressed,size,name_len,extra_len=struct.unpack_from("<5H3L2H",blob,cursor+4)
    name_start=cursor+30;data_start=name_start+name_len+extra_len;data_end=data_start+compressed
    if (flags!=0 or method!=info.compress_type or crc!=info.CRC or compressed!=info.compress_size or size!=info.file_size
            or extra_len or data_end>directory_offset or blob[name_start:name_start+name_len]!=info.filename.encode("ascii")):
        fail("Metadatos locales ZIP de cierre contradictorios.")
    encoded=memoryview(blob)[data_start:data_end]
    if method==zipfile.ZIP_STORED:
        if compressed!=size:fail("Tamaño ZIP almacenado incoherente.")
        value=bytes(encoded)
    else:
        decoder=zlib.decompressobj(-15);value=decoder.decompress(encoded,size+1)
        if not decoder.eof or decoder.unused_data or decoder.unconsumed_tail:
            fail("Datos DEFLATE de cierre inválidos u ocultos.")
    if len(value)!=size or zlib.crc32(value)!=crc:fail("Tamaño o CRC ZIP de cierre incoherente.")
    return value,data_end


def closure_contents(blob):
    if not blob or len(blob) > MAX_ZIP:
        fail("ZIP de cierre vacío o supera 16 MB.")
    # Before allocating ZipInfo records, require a bounded ordinary ZIP central
    # directory. No prepended executable, trailing payload, ZIP64, or multivolume.
    end = blob.rfind(b"PK\x05\x06", max(0, len(blob)-65557))
    if end < 0 or end + 22 > len(blob):
        fail("Directorio de ZIP de cierre inválido.")
    disk, first, on_disk, total, size, offset, comment_size = struct.unpack_from("<4H2LH", blob, end+4)
    if (disk or first or on_disk != total or not 2 <= total <= closure.MAX_FILES + 2
            or size > MAX_CENTRAL_DIRECTORY or offset + size != end
            or comment_size!=0 or end + 22 + comment_size != len(blob) or not blob.startswith(b"PK\x03\x04")):
        fail("Directorio de ZIP de cierre fuera de límites o no admitido.")
    try:
        with zipfile.ZipFile(io.BytesIO(blob)) as z:
            infos = z.infolist()
            names = [i.filename for i in infos]
            if (len(infos) != total or len(set(names)) != len(names)
                    or len({n.casefold() for n in names}) != len(names)
                    or "closure-evidence.json" not in names
                    or sum(i.file_size for i in infos) > MAX_JSON + (closure.MAX_FILES+1) * closure.MAX_BYTES):
                fail("Inventario de ZIP de cierre inválido.")
            outputs,original_dxf = {},{}
            # Validate sizes/names first; only then decompress each member
            # with the declared output bound and no ignored compressed tail.
            for info in infos:
                n = info.filename
                if (info.orig_filename != n or info.is_dir() or info.flag_bits!=0 or info.extra or info.comment
                        or not info.file_size or (info.external_attr >> 16) & 0o170000 not in (0,0o100000)
                        or info.compress_type not in (zipfile.ZIP_STORED,zipfile.ZIP_DEFLATED)):
                    fail("Entrada ZIP no admitida.")
                if n == "closure-evidence.json":
                    if info.file_size > MAX_JSON:
                        fail("Recibo de cierre demasiado grande.")
                    continue
                if len(PurePosixPath(n).parts)!=2 or info.file_size>closure.MAX_BYTES:
                    fail("Entrada inesperada en ZIP de cierre.")
                filename=n.split("/",1)[1]
                if n.startswith("copies/") and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,123}\.(?:csv|xlsx|docx|dxf)",filename,re.I):pass
                elif n.startswith("sources/") and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,123}\.dxf",filename,re.I):pass
                else:fail("Entrada inesperada en ZIP de cierre.")
            exact={};cursor=0
            for info in sorted(infos,key=lambda i:i.header_offset):
                value,cursor=_exact_closure_member(blob,info,cursor,offset)
                exact[info.filename]=value
            if cursor!=offset:fail("Datos locales ZIP de cierre ocultos.")
            for n in names:
                if n.startswith("copies/"):outputs[n.split("/",1)[1]]=exact[n]
                elif n.startswith("sources/"):original_dxf[n.split("/",1)[1]]=exact[n]
            receipt = decode(exact["closure-evidence.json"])
    except (zipfile.BadZipFile, RuntimeError, NotImplementedError, OSError, zlib.error, struct.error) as exc:
        raise ValueError("ZIP de cierre no verificable.") from exc
    checked_hash(receipt, "receipt_sha256")
    native_names={n for n in outputs if n.lower().endswith(".dxf")}
    if native_names:
        if (receipt.get("status")!="verified_declared_mixed_closure" or len(native_names)!=1 or set(original_dxf)!=native_names
                or receipt.get("native_dxf_sources")!={n:{"sha256":closure.sha(b),"bytes":len(b),"path":"sources/"+n} for n,b in original_dxf.items()}):
            fail("Recibo DXF mixto requiere fuente original exacta y copia verificable.")
    elif receipt.get("status")!="verified_declared_tabular_closure" or original_dxf or "native_dxf_sources" in receipt:
        fail("Recibo no representa cierre tabular verificado.")
    contract, mappings = receipt["contract"], receipt["mappings"]
    p, v = receipt["preview"], receipt["verification"]
    for report in (p, v):
        checked_hash(report, "preview_sha256")
        if report.get("status") != "review_required" or report.get("blockers"):
            fail("Recibo contiene bloqueos o estado inconsistente.")
        if report.get("contract_sha256") != digest(contract):
            fail("Contrato de cambio no coincide con recibo.")
    if receipt["outputs"] != {n: {"sha256": closure.sha(b), "bytes": len(b)} for n, b in outputs.items()}:
        fail("Copias emitidas no coinciden con hashes y tamaños declarados.")
    manifest = receipt["confirmation"]
    if (manifest.get("preview_sha256") != p["preview_sha256"]
            or sorted(manifest.get("approved_proposal_ids", [])) != sorted(q["proposal_id"] for q in p["proposals"])):
        fail("Confirmación tabular incompleta o desactualizada.")
    # Each proposal binds its actual content (not just an echoed ID).
    for q in p["proposals"]:
        checked_hash(q, "proposal_id")
    # Re-evaluate all declared roles and values on actual output bytes. The
    # integrated scan invokes bounded Workbook/DocxTable adapters, not filename
    # checks or receipt claims. On an installation without native adapters,
    # do not let an Office file be treated as CSV.
    native = any(n.lower().endswith((".xlsx", ".docx")) for n in outputs)
    if native and not (hasattr(closure, "Workbook") and hasattr(closure, "DocxTable")):
        fail("Esta instalación no permite releer las copias nativas XLSX/DOCX. Usa la versión con adaptadores nativos o repite el cierre en CSV.")
    rescanned = closure.scan(list(outputs.items()), contract, mappings, require_distinct_sources=False)[0]
    # Text-only limitations can change across versions. The supplied receipt's
    # own digest is already checked; every evidential field must match exactly.
    # In particular, final native cell refs, worksheet/table, row, kind, value,
    # unit and source hash are included in coverage and sources.
    def evidence_fields(report):
        return {k: val for k, val in report.items() if k not in ("preview_sha256", "limitations")}
    if evidence_fields(rescanned) != evidence_fields(v) or rescanned["blockers"] or rescanned["proposals"]:
        fail("La relectura de copias no confirma el recibo de cierre.")
    if native_names:
        # Re-open actual original DXF alongside the verified current tabular
        # copies under the *same* approved contract and mapping. Compare native
        # proposal and coverage, then independently reproduce the exact raw
        # group-1 patches (including source bytes outside approved values).
        before_sources=[(n,original_dxf.get(n,b)) for n,b in outputs.items()]
        before_report,before_tables=closure.scan(before_sources,contract,mappings,require_distinct_sources=False)
        if before_report["blockers"]:
            fail("La fuente DXF original no reproduce el cierre declarado.")
        for n in native_names:
            for k in ("proposals","coverage"):
                if [x for x in before_report[k] if x.get("file")==n]!=[x for x in p[k] if x.get("file")==n]:
                    fail("Evidencia DXF de fuente/atributo no coincide con el recibo.")
            if before_report["sources"][n]!=p["sources"][n]:
                fail("Hash o vínculo de fuente DXF no coincide.")
            adapter=before_tables[n][5]
            selected=[q for q in p["proposals"] if q["file"]==n]
            exact=adapter.patch(selected) if selected else original_dxf[n]
            if exact!=outputs[n]:
                fail("Copia DXF contiene cambios fuera de ATTRIB aprobados.")
    required = {(c["id"], c["field"], role) for c in contract["changes"] for role in c["required_roles"]}
    preview_rows = p["coverage"]
    preview_keys = [(c["canonical_id"], c["field"], c["role"]) for c in preview_rows]
    if set(preview_keys) != required or len(preview_keys) != len(required):
        fail("Cobertura previa no coincide con roles declarados.")
    final_rows = {(c["canonical_id"], c["field"], c["role"]): c for c in rescanned["coverage"]}
    proposed = {q["proposal_id"]: q for q in p["proposals"]}
    used = set()
    for c in preview_rows:
        k = (c["canonical_id"], c["field"], c["role"])
        after = final_rows[k]
        source = p["sources"][c["file"]]
        if (source["mapping_sha256"] != digest(mappings[c["file"]]) or not good_hash(source["sha256"])
                or source["role"] != c["role"] or c["sha256"] != source["sha256"]
                or any(c.get(f) != after.get(f) for f in ("file", "old", "new", "unit", "local_id", "record", "column", "observed_unit", "unit_source", "mapping_sha256",
                                                          "format", "worksheet", "header_row", "worksheet_row",
                                                          "table_index", "table_row", "cell_column", "cell_reference", "value_kind",
                                                          "layout", "block", "insert_handle", "id_attribute_handle", "attribute_handle",
                                                          "attribute_tag", "unit_attribute_handle", "position", "group_index", "matching_blocks_outside_layout"))):
            fail("Evidencia tabular previa incongruente con rol/celda verificada.")
        if c["status"] == "proposed":
            pid = c["proposal_id"]; q = proposed.get(pid)
            if (not q or pid in used or c["observed"] != c["old"]
                    or any(q.get(f) != val for f, val in c.items() if f not in ("status", "proposal_id"))):
                fail("Propuesta anterior no coincide con evidencia de celda.")
            used.add(pid)
        elif c["status"] != "already_current" or c["observed"] != c["new"]:
            fail("Estado anterior de celda no válido.")
    if used != set(proposed) or len(proposed) != len(p["proposals"]):
        fail("Inventario de propuestas anterior inconsistente.")
    if set(p["sources"]) != set(outputs):
        fail("Inventario previo de fuentes inconsistente.")
    for name, source in p["sources"].items():
        if (not good_hash(source.get("sha256")) or source.get("mapping_sha256") != digest(mappings[name])
                or source.get("role") != mappings[name]["role"]
                or {k: val for k,val in source.items() if k != "sha256"} != {k: val for k,val in rescanned["sources"][name].items() if k != "sha256"}):
            fail("Hash o rol inválido en inventario previo de fuentes.")
    source_hashes = [source["sha256"] for source in p["sources"].values()]
    if len(set(source_hashes)) != len(source_hashes):
        fail("Inventario previo declara fuentes idénticas como roles independientes.")
    changed_files = {q["file"] for q in p["proposals"]}
    for name,source in p["sources"].items():
        same = source["sha256"] == receipt["outputs"][name]["sha256"]
        if same == (name in changed_files):
            fail("Hash de origen/destino no concuerda con existencia de propuestas para archivo.")
    declared = {"declared_by": contract["approved_by"], "reference": contract["approval_ref"], "identity_verified": False}
    if p["approval"] != declared or v["approval"] != declared:
        fail("Aprobación declarada no coincide con el contrato.")
    return receipt, rescanned


def _finite_box(value):
    return (isinstance(value,list) and len(value)==4 and all(type(v) in (int,float) and math.isfinite(v) for v in value)
            and value[0]<value[2] and value[1]<value[3])


def _same_box(a,b,tolerance=.002):
    return _finite_box(a) and _finite_box(b) and all(abs(x-y)<=tolerance for x,y in zip(a,b))


def _contains(outer,inner,tolerance=.002):
    return (_finite_box(outer) and _finite_box(inner) and outer[0]-tolerance<=inner[0]
            and outer[1]-tolerance<=inner[1] and inner[2]<=outer[2]+tolerance and inner[3]<=outer[3]+tolerance)


def _display_box(raw,w,h,rotation):
    x0,y0,x1,y1=raw
    # Display dimensions are swapped for 90/270 degrees. All coordinates
    # use the cropped page's top-left origin, as in PyMuPDF text extraction.
    return {0:[x0,y0,x1,y1],90:[w-y1,x0,w-y0,x1],180:[w-x1,h-y1,w-x0,h-y0],
            270:[y0,h-x1,y1,h-x0]}[rotation]


def drawing_metadata_scope(policy):
    return policy+" gate report, exact embedded binding source, claimed page/layout inventory and coordinate evidence internally checked against current register; underlying PDF/DXF bytes not supplied or re-read; role/discipline declared only"


def pdf_visibility_fields(item,pdf_policy,w,h,rotation):
    """Check claimed marker/witness coherence, not PDF bytes or rendering."""
    fields={"status","value","text","bbox_pt","bbox_display_pt","text_bbox_display_pt","visibility"}
    marker=item.get("visibility")
    if pdf_policy==gate.OUTLINE_PDF_IDENTITY_POLICY and marker==gate.OUTLINE_PDF_VISIBILITY:
        evidence=item.get("outline_witness")
        if (set(item)!=fields|{"outline_witness"} or not isinstance(evidence,dict)
                or set(evidence)!={"schema","stroke_seqno","rectangle_pt","whole_glyph_envelope_pt","width_pt",
                                  "minimum_edge_clearance_pt","required_clearance_pt","rendered_visibility_proven"}
                or evidence["schema"]!=gate.OUTLINE_WITNESS_SCHEMA
                or type(evidence["stroke_seqno"]) is not int or evidence["stroke_seqno"]!=0
                or evidence["rendered_visibility_proven"] is not False or type(rotation) is not int or rotation!=0
                or not all(type(v) in (int,float) and math.isfinite(v) and 0<v<=1e6 for v in (w,h))):
            fail("Testigo de contorno inicial PDF no verificable; repite el control.")
        rect,env,box=evidence["rectangle_pt"],evidence["whole_glyph_envelope_pt"],item.get("bbox_pt")
        width,clearance,need=(evidence[k] for k in ("width_pt","minimum_edge_clearance_pt","required_clearance_pt"))
        if (not all(type(v) in (int,float) and math.isfinite(v) for v in (width,clearance,need))
                or not .05<=width<=10 or not _contains([0,0,w,h],rect,0)
                or not _contains(rect,env,0) or not _contains(env,box,0)):
            fail("Geometría declarada del testigo PDF no válida.")
        measured=min(env[0]-rect[0],env[1]-rect[1],rect[2]-env[2],rect[3]-env[3])
        if clearance<=need or not math.isclose(clearance,measured,rel_tol=0,abs_tol=1e-9) or not math.isclose(need,10*width+.5,rel_tol=0,abs_tol=1e-9):
            fail("Holgura declarada del testigo PDF no válida.")
        return
    expected=gate.STRICT_PDF_VISIBILITY if pdf_policy in gate.SUPPORTED_PDF_IDENTITY_POLICIES else gate.LEGACY_PDF_VISIBILITY
    if set(item)!=fields or marker!=expected:
        fail("Evidencia de texto PDF incompleta o anterior al control de visibilidad; repite el control.")


def observed_evidence(ev, fmt, config, *, pdf_policy=gate.PDF_IDENTITY_POLICY,binding=None):
    """Require current gate evidence schema, not a pre-visibility-check receipt."""
    if fmt == "dxf" and (not isinstance(ev.get("block_handle"),str) or not HANDLE.fullmatch(ev["block_handle"]) or ev.get("block", "").casefold() != gate.dxf_block_for(config,binding).casefold()):
        fail("Evidencia CAD no identifica el bloque declarado.")
    if fmt=="pdf":
        w,h,rotation=ev.get("page_width_pt"),ev.get("page_height_pt"),ev.get("page_rotation")
        if not all(type(v) in (float,int) and math.isfinite(v) and 0<v<=1e6 for v in (w,h)) or type(rotation) is not int or rotation not in (0,90,180,270):
            fail("Dimensiones/rotación PDF no verificables; repite el control.")
    handles={ev["block_handle"].upper()} if fmt=="dxf" else set()
    for field in ("code", "revision"):
        item = ev[field]
        if item["status"] != "observed":
            if fmt=="pdf" and "outline_witness" in item:
                fail("Un campo PDF no observado no puede declarar testigo de contorno.")
            continue
        value = item.get("value")
        if not gate.token(value):
            fail("Valor de campo documental no válido.")
        if fmt == "pdf":
            prefix = config["pdf_" + field + "_prefix"]
            bbox = item.get("bbox_pt")
            pdf_visibility_fields(item,pdf_policy,w,h,rotation)
            if (item.get("text") != (prefix + " " if prefix else "") + value
                    or not _finite_box(bbox)):
                fail("Evidencia de texto PDF incompleta o anterior al control de visibilidad; repite el control.")
            region=config["pdf_"+field+"_box"]
            expected=[region[0]*w,region[1]*h,region[2]*w,region[3]*h]
            actual=item.get("text_bbox_display_pt")
            if (not _same_box(item.get("bbox_display_pt"),expected)
                    or not _same_box(actual,_display_box(bbox,w,h,rotation))
                    or not _contains(expected,actual) or not _contains([0,0,w,h],actual)):
                fail("Caja de texto PDF fuera de la selección/página declarada o transformación inconsistente.")
        else:
            handle=item.get("attribute_handle")
            if (set(item)!={"status","value","text","attribute_handle","tag"} or not isinstance(handle,str) or not HANDLE.fullmatch(handle) or handle.upper() in handles or item.get("text") != value
                    or item.get("tag", "").casefold() != config["dxf_" + field + "_tag"].casefold()):
                fail("Evidencia de atributo CAD no coincide con la etiqueta seleccionada.")
            handles.add(handle.upper())


def checked_gate_hash(report):
    """Older browser export reserialized JSON, dropping .0 for integral floats.

    Recover only known PyMuPDF float fields, then require the original digest.
    No generic coercion, trusted replacement hash, or tolerance for data changes.
    """
    try:
        checked_hash(report, "report_sha256")
        return report
    except ValueError as original:
        restored = copy.deepcopy(report)
        try:
            for sheet in restored["sheets"]:
                ev = sheet["evidence"]["pdf"]
                for field in ("page_width_pt", "page_height_pt"):
                    if type(ev.get(field)) is int: ev[field] = float(ev[field])
                for field in ("code", "revision"):
                    item = ev.get(field, {})
                    for bbox in ("bbox_pt", "bbox_display_pt", "text_bbox_display_pt"):
                        if isinstance(item.get(bbox), list):
                            item[bbox] = [float(v) if type(v) is int else v for v in item[bbox]]
            checked_hash(restored, "report_sha256")
            return restored
        except (ValueError, TypeError, KeyError, AttributeError, OverflowError):
            raise original


def gate_contents(raw, register_raw):
    r = checked_gate_hash(decode(raw))
    expected = gate.expected_register(register_raw)
    if r.get("register_sha256") != closure.sha(register_raw):
        fail("El registro actual no es el mismo que verificó el control de entrega. Repite el control.")
    return gate_report_contents(r, expected)


def gate_report_contents(r, expected, *, allow_legacy_history=False):
    """Validate report-internal binding, inventory and evidence consistency.

    Caller must establish whether expected rows came from an independent
    authoritative register or only from the receipt itself.
    """
    policy=r.get("pdf_identity_policy")
    if policy not in gate.SUPPORTED_PDF_IDENTITY_POLICIES and not (allow_legacy_history and "pdf_identity_policy" not in r):
        fail("Control PDF anterior a la política estricta de identidad; repite el control con los PDF/DXF originales.")
    if not good_hash(r.get("register_sha256")) or not good_hash(r.get("bindings_sha256")):
        fail("Hash de vínculos ausente.")
    encoded=r.get("bindings_source_base64")
    if not isinstance(encoded,str) or len(encoded)>4*((gate.MAX_CSV+2)//3):
        fail("El recibo no contiene los vínculos originales verificables; repite el control.")
    try:
        binding_bytes=base64.b64decode(encoded,validate=True)
    except (ValueError,binascii.Error) as exc:
        raise ValueError("Vínculos originales codificados no válidos.") from exc
    if closure.sha(binding_bytes)!=r["bindings_sha256"]:
        fail("Hash de vínculos no coincide con sus bytes originales.")
    config=gate.validate(r["config"])
    selector=config.get(gate.DXF_SELECTOR_FIELD)
    if policy is None:
        if selector is not None or gate.PDF_POLICY_FIELD in config:
            fail("Una declaración explícita de selector o política PDF requiere una política PDF estricta vigente.")
    elif gate.configured_pdf_policy(config)!=policy:
        fail("Política de identidad PDF no coincide con configuración explícita.")
    binding_index=gate.bindings(binding_bytes,expected,selector_policy=selector)
    file_index = {}
    for f in r["input_files"]:
        n = f["filename"]
        if (set(f)!={"filename","sha256"} or not (gate.safe_name(n, ".pdf") or gate.safe_name(n, ".dxf")) or not good_hash(f["sha256"])
                or n.casefold() in file_index):
            fail("Inventario de hashes del control inválido.")
        file_index[n.casefold()] = f
    if not 1 <= len(file_index) <= 12:
        fail("Cantidad de archivos del control inválida.")
    inventory={}
    if not isinstance(r.get("artifact_inventory"),list) or len(r["artifact_inventory"])!=len(file_index):
        fail("El recibo no contiene inventario verificable de páginas/layouts; repite el control.")
    for f in r["artifact_inventory"]:
        n=f.get("filename","");key=n.casefold()
        base=file_index.get(key)
        fmt="pdf" if n.lower().endswith(".pdf") else "dxf"
        if key in inventory or not base or f.get("sha256")!=base["sha256"] or f.get("filename")!=base["filename"] or f.get("format")!=fmt:
            fail("Inventario de páginas/layouts no coincide con hashes declarados.")
        fields={"filename","sha256","format","status"}
        if f.get("status")=="unsupported":
            if set(f)!=fields:fail("Inventario de archivo no verificable inválido.")
        elif f.get("status")=="parsed":
            if fmt=="pdf":
                if set(f)!=fields|{"page_count"} or type(f.get("page_count")) is not int or not 1<=f["page_count"]<=100:
                    fail("Inventario de páginas PDF inválido.")
            else:
                all_layouts=f.get("layouts");issued=f.get("issued_layouts")
                if (set(f)!=fields|{"layouts","issued_layouts"} or not isinstance(all_layouts,list) or not 1<=len(all_layouts)<=101
                        or not isinstance(issued,list) or any(not isinstance(x,str) or not x or len(x)>80 or not x.isprintable() for x in all_layouts)
                        or len({x.casefold() for x in all_layouts})!=len(all_layouts) or not all(isinstance(x,str) for x in issued)
                        or len(set(issued))!=len(issued) or not set(issued)<=set(all_layouts)):
                    fail("Inventario de layouts CAD inválido.")
        else:
            fail("Estado de inventario de archivo no válido.")
        inventory[key]=f
    if set(inventory)!=set(file_index):
        fail("Inventario de archivos del control incompleto.")
    sheets = {}
    pages, layouts, cad_handles = set(), set(), set()
    for s in r["sheets"]:
        if set(s)!={"expected","binding","evidence","issues","status"} or set(s["evidence"])!={"pdf","dxf"}:
            fail("Esquema de lámina/evidencia no válido.")
        e = s["expected"]; sid = e["sheet_id"]
        if sid in sheets or expected.get(sid.casefold()) != e:
            fail("Código o revisión del control no coincide con registro actual.")
        b = s.get("binding")
        if b!=binding_index.get(sid.casefold()):
            fail("Vínculo de lámina no coincide con CSV original.")
        problems = []
        for fmt in ("pdf", "dxf"):
            ev = s["evidence"][fmt]
            name = b.get(fmt + "_file") if b else None
            if name:
                if not gate.safe_name(name, "." + fmt):
                    fail("Nombre de archivo de vínculo inválido.")
                loc = b.get("pdf_page" if fmt == "pdf" else "dxf_layout")
                if fmt == "pdf":
                    if type(loc) is not int or not 1 <= loc <= 999:
                        fail("Página de vínculo inválida.")
                    key = (name.casefold(), loc); seen = pages
                else:
                    if not isinstance(loc, str) or not loc or len(loc) > 80:
                        fail("Layout de vínculo inválido.")
                    key = (name.casefold(), loc.casefold()); seen = layouts
                if key in seen:
                    fail("Un mismo espacio de documento se asigna a varias láminas.")
                seen.add(key)
            f = file_index.get((name or "").casefold())
            inv=inventory.get((name or "").casefold())
            if not name:
                if ev!={"status":"missing_binding"}:fail("Evidencia sin vínculo declarado.")
            elif not f:
                if ev!={"status":"missing_file","filename":name}:fail("Evidencia de archivo ausente contradictoria.")
            else:
                if ev.get("filename")!=f["filename"] or ev.get("file_sha256")!=f["sha256"]:
                    fail("Evidencia de página/layout no coincide con su archivo/vínculo.")
                if inv["status"]=="unsupported":
                    if ev["status"]!="unsupported_or_unverified_file":fail("Evidencia contradice archivo no verificable.")
                else:
                    exists=loc<=inv["page_count"] if fmt=="pdf" else loc.casefold() in {x.casefold() for x in inv["layouts"]}
                    if not exists:
                        if ev["status"]!=("missing_page" if fmt=="pdf" else "missing_layout"):fail("Página/layout no existe en inventario.")
                    elif ev["status"] in ("missing_page","missing_layout","missing_file","missing_binding","unsupported_or_unverified_file"):
                        fail("Evidencia contradice página/layout inventariado.")
                    elif ev["status"]=="observed_fields":
                        if ev.get("page" if fmt=="pdf" else "layout")!=loc:
                            fail("Evidencia de página/layout no coincide con su archivo/vínculo.")
                        observed_evidence(ev, fmt, config,pdf_policy=policy,binding=b)
                        if fmt=="dxf":
                            hs=[ev["block_handle"]]+[ev[field]["attribute_handle"] for field in ("code","revision") if ev[field]["status"]=="observed"]
                            for handle in hs:
                                key=(f["filename"].casefold(),handle.upper())
                                if key in cad_handles:fail("Handle CAD repetido entre láminas.")
                                cad_handles.add(key)
            problems.extend({"format": fmt, "reason": issue} for issue in gate.evaluate_format(e, ev, fmt))
        if s["issues"] != problems or s["status"] != ("review_required" if problems else "metadata_verified"):
            fail("Estado de lámina no concuerda con la evidencia del control.")
        sheets[sid] = s
    if {k.casefold() for k in sheets} != set(expected):
        fail("Control no contiene todas las láminas del registro.")
    counts = Counter(s["status"] for s in sheets.values())
    required_unsupported=[file_index[k] for k,f in inventory.items() if f["status"]=="unsupported"]
    required_unmapped=[]
    for k,f in inventory.items():
        if f["status"]!="parsed":continue
        if f["format"]=="pdf":
            required_unmapped.extend({"filename":f["filename"],"page":i} for i in range(1,f["page_count"]+1) if (k,i) not in pages)
        else:
            required_unmapped.extend({"filename":f["filename"],"layout":x} for x in f["issued_layouts"] if (k,x.casefold()) not in layouts)
    def sorted_entries(entries):
        return sorted(json.dumps(e,sort_keys=True,ensure_ascii=False) for e in entries)
    if sorted_entries(r["unsupported"])!=sorted_entries(required_unsupported):
        fail("Cobertura de archivos no verificables no coincide con inventario.")
    if sorted_entries(r["unmapped"])!=sorted_entries(required_unmapped):
        fail("Cobertura de páginas/layouts sin vínculo no coincide con inventario.")
    actual = {"expected": len(sheets), "metadata_verified": counts["metadata_verified"],
              "review_required": counts["review_required"], "unmapped_pages_layouts": len(r["unmapped"]),
              "unsupported_files": len(r["unsupported"])}
    status = "document_metadata_review_required" if actual["review_required"] or actual["unmapped_pages_layouts"] or actual["unsupported_files"] else "document_metadata_verified"
    if r["counts"] != actual or r["status"] != status:
        fail("Estado del paquete no concuerda con su inventario y cobertura.")
    return r, sheets


def mapping_rows(raw, changes):
    if not raw or len(raw) > MAX_MAPPING:
        fail("CSV de vínculos de cambio vacío o mayor a 256 KB.")
    reader = csv.DictReader(io.StringIO(raw.decode("utf-8-sig"), newline=""), strict=True)
    if reader.fieldnames != list(FIELDS):
        fail("CSV requiere encabezados exactos canonical_id,field,sheet_id,sheet_revision.")
    rows, seen, pending, linked = [], set(), set(), set()
    for row_number, row in enumerate(reader, 1):
        if row_number > MAX_EDGES or None in row or any(not isinstance(v, str) or v != v.strip() for v in row.values()):
            fail("Fila de vínculo inválida o más de 1000 vínculos.")
        key = (row["canonical_id"], row["field"])
        if key not in changes:
            fail("Vínculo contiene cambio no declarado.")
        if not row["sheet_id"] and not row["sheet_revision"]:
            # A blank template row declares this change still pending. It may
            # be supplied once, but never coexist with an explicit link: the
            # operator must replace the placeholder rather than silently drop it.
            if key in pending or key in linked:
                fail("Vínculo pendiente duplicado o contradictorio con láminas declaradas.")
            pending.add(key)
            continue
        if key in pending:
            fail("Vínculo pendiente contradictorio con láminas declaradas.")
        if not gate.token(row["sheet_id"]) or not gate.token(row["sheet_revision"]):
            fail("Identificador o revisión de lámina inválido en vínculo.")
        link = (*key, row["sheet_id"].casefold())
        if link in seen:
            fail("Vínculo duplicado o revisiones conflictivas para el mismo cambio/lámina.")
        seen.add(link); linked.add(key); rows.append(row)
    return rows


def csv_text(columns, rows):
    # Text destined for spreadsheets is neutralized without changing manifest JSON.
    def safe(v):
        if v is None: return ""
        if not isinstance(v, str): return v
        prefix = unicodedata.normalize("NFKC", v)
        prefix = prefix.lstrip()
        while prefix and unicodedata.category(prefix[0]) in ("Cc", "Cf"):
            prefix = prefix[1:].lstrip()
        return "'" + v if (prefix and prefix[0] in "=+-@") or v.startswith(("\t", "\r", "\n")) else v
    out = io.StringIO(newline="")
    writer = csv.DictWriter(out, fieldnames=columns, lineterminator="\n")
    writer.writeheader()
    for row in rows: writer.writerow({k: safe(row.get(k)) for k in columns})
    return out.getvalue()


def template(blob):
    receipt, _ = closure_contents(blob)
    return {"changes": len(receipt["contract"]["changes"]), "receipt_sha256": receipt["receipt_sha256"],
            "closure_archive_sha256": closure.sha(blob),
            "change_rows": [{"canonical_id": c["id"], "field": c["field"], "old": c["old"], "new": c["new"], "unit": c["unit"]} for c in receipt["contract"]["changes"]],
            "mapping_template_csv": csv_text(FIELDS, [{"canonical_id": c["id"], "field": c["field"]} for c in receipt["contract"]["changes"]])}


def role_reference(row):
    """Human-traceable native coordinate or CSV logical record, never inferred."""
    prefix = row["role"] + ": " + row["file"]
    if row.get("format") == "dxf":
        return prefix+" / layout "+row["layout"]+" / INSERT "+row["insert_handle"]+" / ATTRIB "+row["attribute_tag"]+" ("+row["attribute_handle"]+")"
    if row.get("format") == "xlsx":
        return prefix + " / " + row["worksheet"] + "!" + row["cell_reference"]
    if row.get("format") == "docx":
        return prefix + " / tabla " + str(row["table_index"]) + ", fila " + str(row["table_row"]) + ", columna " + str(row["cell_column"]) + " (" + row["cell_reference"] + ")"
    return prefix + " / registro " + str(row["record"]) + ", columna " + row["column"]


def build(closure_zip, gate_json, register_csv, mapping_csv):
    receipt, verified = closure_contents(closure_zip)
    report, sheets = gate_contents(gate_json, register_csv)
    changes = {(c["id"], c["field"]): c for c in receipt["contract"]["changes"]}
    mappings = mapping_rows(mapping_csv, changes)
    rows, blockers, cases = [], [], []
    if report["status"] != "document_metadata_verified":
        blockers.append({"reason": "gate_package_review_required", "counts": report["counts"],
                         "unmapped": report["unmapped"], "unsupported": report["unsupported"]})
    for key, change in changes.items():
        linked = [m for m in mappings if (m["canonical_id"], m["field"]) == key]
        roles = [c for c in verified["coverage"] if (c["canonical_id"], c["field"]) == key]
        case = {"canonical_id": key[0], "field": key[1], "old": change["old"], "new": change["new"], "unit": change["unit"],
                "tabular_status": "output_values_independently_rechecked", "roles": roles, "sheet_links": []}
        if any(r.get("format")=="dxf" for r in roles):
            case["native_dxf_attribute_status"]="source_and_output_byte_diff_independently_rechecked"
            if not any(r.get("format")!="dxf" for r in roles):case["tabular_status"]="not_declared"
        if not linked:
            blockers.append({"reason": "missing_sheet_mapping", "canonical_id": key[0], "field": key[1]})
        for m in linked:
            sid, proposed_rev = m["sheet_id"], m["sheet_revision"]
            s = sheets.get(sid)
            reason = None
            if not s: reason = "missing_current_sheet"
            elif s["expected"]["revision"] != proposed_rev: reason = "stale_or_conflicting_sheet_revision"
            elif s["status"] != "metadata_verified": reason = "sheet_metadata_review_required"
            if reason:
                blockers.append({"reason": reason, "canonical_id": key[0], "field": key[1], "sheet_id": sid,
                                 "declared_revision": proposed_rev, "current_revision": s["expected"]["revision"] if s else None})
            link = {"sheet_id": sid, "declared_revision": proposed_rev,
                    "current_revision": s["expected"]["revision"] if s else None,
                    "discipline": s["expected"]["discipline"] if s else None,
                    "metadata_status": reason or "metadata_receipt_matches_current_register", "drawing_content_status": "not_reviewed",
                    "evidence": s["evidence"] if s else None,
                    "next_action": "Revisar el contenido real del plano frente al cambio; registrar responsable, decisión y evidencia exacta de página/layout."}
            case["sheet_links"].append(link)
        cases.append(case)
    manifest = {"schema": "release-case-ledger/v1", "status": "blocked" if blockers else "human_drawing_review_required",
                "professional_approval": False,
                "gate_pdf_identity_policy":report["pdf_identity_policy"],
                "verification_boundaries":{"tabular_output_bytes_rechecked":True,"original_tabular_source_bytes_rechecked":False,
                                           "gate_receipt_integrity_checked":True,"drawing_artifact_bytes_rechecked":False,
                                           "receipt_authorship_authenticated":False,"impact_scope_completeness_verified":False},
                "source_bindings": {"closure_archive_sha256": closure.sha(closure_zip), "closure_receipt_sha256": receipt["receipt_sha256"],
                                    "gate_json_sha256": closure.sha(gate_json), "gate_report_sha256": report["report_sha256"],
                                    "current_register_sha256": closure.sha(register_csv), "mapping_csv_sha256": closure.sha(mapping_csv)},
                "scope": {"tabular_content": "actual output CSV, XLSX scalar cells and DOCX structured table bytes re-read through validated adapters; original input bytes not supplied",
                          "drawing_metadata": drawing_metadata_scope(report["pdf_identity_policy"]),
                          "drawing_content": "no verification of changed drawing content, geometry, calculations or compliance",
                          "mapping": "explicit user-declared affected sheets; completeness of impact scope is not inferred",
                          "receipt_authenticity": "self-hashes are integrity checks, not signatures or authenticated approvals"},
                "approval": {"declared_by": receipt["contract"]["approved_by"], "reference": receipt["contract"]["approval_ref"], "identity_verified": False},
                "gate_package_status": report["status"], "gate_counts": report["counts"], "tabular_warnings": verified["warnings"],
                "counts": {"changes": len(cases), "role_checks": sum(len(c["roles"]) for c in cases),
                           "sheet_links": len(mappings), "metadata_matched_links": sum(x["metadata_status"]=="metadata_receipt_matches_current_register" for c in cases for x in c["sheet_links"]),
                           "drawing_content_reviewed": 0, "blockers": len(blockers)},
                "cases": cases, "blockers": blockers}
    if receipt.get("native_dxf_sources"):
        manifest["verification_boundaries"]["native_dxf_source_output_bytes_rechecked"]=True
        if not any(r.get("format")!="dxf" for r in verified["coverage"]):
            manifest["verification_boundaries"]["tabular_output_bytes_rechecked"]=False
            manifest["scope"]["tabular_content"]="no tabular roles declared"
        manifest["scope"]["native_dxf_attributes"]="exact supplied source and emitted copies independently re-read; only declared visible literal ATTRIB group-1 values modified; no association to gate PDF or sheet drawing-content review, no geometry/plot/technical validation"
    manifest["manifest_sha256"] = digest(manifest)
    for c in cases:
        for link in c["sheet_links"] or [{"sheet_id": "", "declared_revision": "", "current_revision": "", "metadata_status": "missing_sheet_mapping", "drawing_content_status": "not_reviewed", "evidence": None}]:
            e = link.get("evidence") or {}; pdf = e.get("pdf", {}); dxf = e.get("dxf", {})
            rows.append({"manifest_sha256": manifest["manifest_sha256"], "canonical_id": c["canonical_id"], "field": c["field"], "old": c["old"], "new": c["new"], "unit": c["unit"],
                         "roles": ",".join(r["role"] for r in c["roles"]), "role_cell_refs": " | ".join(role_reference(r) for r in c["roles"]), "sheet_id": link["sheet_id"], "declared_revision": link["declared_revision"],
                         "current_revision": link["current_revision"], "metadata_status": link["metadata_status"], "drawing_content_status": "not_reviewed",
                         "pdf_file": pdf.get("filename"), "pdf_page": pdf.get("page"), "pdf_sha256": pdf.get("file_sha256"),
                         "dxf_file": dxf.get("filename"), "dxf_layout": dxf.get("layout"), "dxf_sha256": dxf.get("file_sha256")})
    cols = ("manifest_sha256","canonical_id","field","old","new","unit","roles","role_cell_refs","sheet_id","declared_revision","current_revision","metadata_status",
            "drawing_content_status","pdf_file","pdf_page","pdf_sha256","dxf_file","dxf_layout","dxf_sha256","human_reviewer","human_decision","human_evidence_ref")
    return {"manifest": manifest, "manifest_json": json.dumps(manifest, ensure_ascii=False, sort_keys=True, separators=(",", ":")),
            "checklist_csv": csv_text(cols, rows)}
