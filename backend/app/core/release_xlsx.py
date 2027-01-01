"""Small, fail-closed OOXML adapter for scalar cells in a declared worksheet.

No workbook reserialization. Only approved worksheet cell byte ranges are
changed; every other ZIP member and the unaffected worksheet bytes are retained.
"""
import io
import math
import posixpath
import re
import stat
import struct
import xml.etree.ElementTree as ET
import xml.parsers.expat as expat
import zipfile
import zlib
from dataclasses import dataclass
from xml.sax.saxutils import escape

NS = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
REL = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
PKG = "http://schemas.openxmlformats.org/package/2006/relationships"
CONTENT = "http://schemas.openxmlformats.org/package/2006/content-types"
MAX_MEMBERS = 256
MAX_UNCOMPRESSED = 16 * 1024 * 1024
MAX_PART = 8 * 1024 * 1024
MAX_ROWS = 5001
MAX_COLS = 100
MAX_CENTRAL_DIRECTORY = 256 * 1024
MAX_XML_NODES = 250_000
MAX_LAYOUT_RANGES = 1000
SAFE_PART = re.compile(r"[A-Za-z0-9_.-]+(?:/[A-Za-z0-9_.-]+)*")
COORD = re.compile(r"([A-Z]{1,3})([1-9][0-9]{0,6})")
EXCEL_ESCAPE = re.compile(r"_x[0-9A-Fa-f]{4}_", re.I)
NUMERIC = re.compile(r"-?(?:0|[1-9][0-9]*)(?:\.[0-9]+)?")
NUMERIC_FORMATS = {"0", "1", "2", "3", "4"}


def q(name):
    return "{" + NS + "}" + name


def xml(data):
    if b"\x00" in data:
        raise ValueError("Sólo XML UTF-8 admitido.")
    raw = data.decode("utf-8-sig")
    if re.search(r"<!\s*(?:DOCTYPE|ENTITY)\b", raw, re.I):
        raise ValueError("Declaraciones XML externas no admitidas.")
    declaration = re.match(r"\s*<\?xml[^?]+\?>", raw)
    if declaration and re.search(r"encoding\s*=\s*['\"](?!utf-8['\"])[^'\"]+['\"]", declaration.group(), re.I):
        raise ValueError("Sólo XML UTF-8 admitido.")
    try:
        root = ET.fromstring(data)
        count = 0
        stack = [(root, 1)]
        while stack:
            node, depth = stack.pop()
            count += 1
            if count > MAX_XML_NODES or depth > 100:
                raise ValueError("XML OOXML demasiado complejo.")
            stack.extend((child, depth + 1) for child in node)
        return root
    except ET.ParseError as exc:
        raise ValueError("XML OOXML inválido.") from exc


def coordinates(ref):
    match = COORD.fullmatch(ref or "")
    if not match:
        raise ValueError("Coordenada XLSX inválida.")
    col = 0
    for ch in match[1]:
        col = col * 26 + ord(ch) - ord("A") + 1
    row = int(match[2])
    if col > 16384 or row > 1048576:
        raise ValueError("Coordenada XLSX fuera de rango.")
    return row, col


def reference(row, col):
    s = ""
    while col:
        col, n = divmod(col - 1, 26)
        s = chr(65 + n) + s
    return s + str(row)


def read_package(blob):
    # Bound the ordinary central directory before stdlib allocates ZipInfo
    # objects. No ZIP64, multi-disk, trailing payload or prepended archive.
    end = blob.rfind(b"PK\x05\x06", max(0, len(blob)-65557))
    if end < 0 or end + 22 > len(blob):
        raise ValueError("Directorio XLSX inválido.")
    disk, first, on_disk, total, size, offset, comment_size = struct.unpack_from("<4H2LH", blob, end+4)
    if (disk or first or on_disk != total or not 1 <= total <= MAX_MEMBERS
            or size > MAX_CENTRAL_DIRECTORY or offset + size != end or end + 22 + comment_size != len(blob)
            or not blob.startswith(b"PK\x03\x04")):
        raise ValueError("Directorio XLSX fuera de límites o no admitido.")
    try:
        with zipfile.ZipFile(io.BytesIO(blob)) as z:
            entries = z.infolist()
            if len(entries) != total or sum(i.file_size for i in entries) > MAX_UNCOMPRESSED:
                raise ValueError("Paquete XLSX descomprimido demasiado grande.")
            names = set()
            parts = {}
            for i in entries:
                name = i.filename
                if (name != i.orig_filename or (name != "[Content_Types].xml" and not SAFE_PART.fullmatch(name))
                        or not name or name.startswith("/") or "\\" in name or any(x in ("", ".", "..") for x in name.split("/"))
                        or name.casefold() in names or i.flag_bits & 1 or i.file_size > MAX_PART
                        or i.compress_type not in (zipfile.ZIP_DEFLATED, zipfile.ZIP_STORED)
                        or stat.S_IFMT(i.external_attr >> 16) not in (0, stat.S_IFREG)
                        or i.file_size > 1024 * max(i.compress_size, 1)):
                    raise ValueError("Miembro XLSX inseguro o duplicado.")
                names.add(name.casefold())
                low = name.lower()
                if (any(x in low for x in ("vbaproject", "macrosheet", "externallink", "connections.xml", "activex", "embeddings/", "_xmlsignatures/", "customui", "querytables/", "ctrlprops/"))
                        or low.endswith((".bin", ".vba"))):
                    raise ValueError("XLSX con macros, conexiones, firma u objetos no admitidos.")
                data = z.read(i)
                if len(data) != i.file_size:
                    raise ValueError("Tamaño XLSX no coincide.")
                if low.endswith((".xml", ".rels", ".vml")):
                    if low.endswith(".rels") and not name.endswith(".rels"):
                        raise ValueError("Nombre de relaciones OOXML no canónico.")
                    xml(data)
                parts[name] = data
            return entries, parts, z.comment
    except (zipfile.BadZipFile, RuntimeError, NotImplementedError, UnicodeError, OSError, EOFError, zlib.error) as exc:
        raise ValueError("Paquete XLSX inválido.") from exc


BASE_REL_TYPES = {
    REL + "/" + t for t in ("officeDocument", "worksheet", "styles", "sharedStrings", "theme",
                              "extended-properties", "custom-properties", "calcChain", "drawing", "chart",
                              "image", "comments", "vmlDrawing", "table", "pivotTable",
                              "pivotCacheDefinition", "pivotCacheRecords")
} | {PKG + "/metadata/core-properties"}
DEPENDENCY_REL_TYPES = {REL + "/" + t for t in ("calcChain", "drawing", "chart", "image", "comments", "vmlDrawing",
                                                 "table", "pivotTable", "pivotCacheDefinition", "pivotCacheRecords",
                                                 "custom-properties")}

def relationships(parts, main_part="xl/workbook.xml", allowed_types=BASE_REL_TYPES):
    result = {}
    for name, data in parts.items():
        if not name.endswith(".rels"):
            continue
        if name != "_rels/.rels":
            directory, tail = posixpath.split(name)
            if posixpath.basename(directory) != "_rels" or not tail.endswith(".rels") or not tail[:-5]:
                raise ValueError("Ruta de relaciones OOXML no canónica.")
            owner = posixpath.join(posixpath.dirname(directory), tail[:-5])
            if owner not in parts:
                raise ValueError("Relaciones sin parte propietaria.")
        root = xml(data)
        if root.tag != "{" + PKG + "}Relationships":
            raise ValueError("Relaciones OOXML inválidas.")
        rels = {}
        for rel in root:
            rid, typ, target = rel.get("Id"), rel.get("Type"), rel.get("Target")
            if (rel.tag != "{" + PKG + "}Relationship" or set(rel.attrib) - {"Id","Type","Target","TargetMode"}
                    or len(rel) or not rid or typ not in allowed_types or not target or rid in rels or rel.get("TargetMode", "Internal") != "Internal"
                    or "\\" in target or ":" in target or "%" in target or "#" in target or "?" in target):
                raise ValueError("Relación externa o ambigua no admitida.")
            source_dir = posixpath.dirname(posixpath.dirname(name))
            absolute = posixpath.normpath(target.lstrip("/") if target.startswith("/") else posixpath.join(source_dir, target))
            if absolute.startswith("../") or absolute not in parts or absolute.endswith(".rels") or absolute == "[Content_Types].xml":
                raise ValueError("Destino de relación ausente o inseguro.")
            rels[rid] = (typ, absolute)
        result[name] = rels
    root = result.get("_rels/.rels", {})
    office = [target for typ, target in root.values() if typ == REL + "/officeDocument"]
    if office != [main_part]:
        raise ValueError("Relación principal del libro ausente o ambigua.")
    # Reject orphan package parts and unrelated relationships. OPC parts must
    # be reachable from the root graph; otherwise a renderer may see a
    # different package from the mapped worksheet.
    visited = set()
    pending = [target for _, target in root.values()]
    while pending:
        target = pending.pop()
        if target in visited:
            continue
        visited.add(target)
        directory, tail = posixpath.split(target)
        rel_name = posixpath.join(directory, "_rels", tail + ".rels")
        pending.extend(path for _, path in result.get(rel_name, {}).values())
    if visited != {n for n in parts if n != "[Content_Types].xml" and not n.endswith(".rels")}:
        raise ValueError("Partes XLSX sin relación verificable.")
    return result


def content_types(parts):
    root = xml(parts["[Content_Types].xml"])
    if root.tag != "{" + CONTENT + "}Types":
        raise ValueError("Tipos OOXML inválidos.")
    overrides, defaults = {}, {}
    for node in root:
        typ = node.get("ContentType")
        if not typ or len(node) or any(s in typ.lower() for s in ("macroenabled", "externallink", "vba", "activex")):
            raise ValueError("Tipo OOXML ambiguo o activo.")
        if node.tag == "{" + CONTENT + "}Override" and set(node.attrib) == {"PartName","ContentType"}:
            name = node.get("PartName")
            if not name.startswith("/") or name[1:] not in parts or name[1:].casefold() in overrides:
                raise ValueError("Tipo de parte OOXML duplicado o ausente.")
            overrides[name[1:].casefold()] = typ
        elif node.tag == "{" + CONTENT + "}Default" and set(node.attrib) == {"Extension","ContentType"}:
            ext = node.get("Extension").casefold()
            if not ext or ext in defaults:
                raise ValueError("Extensión OOXML duplicada.")
            defaults[ext] = typ
        else:
            raise ValueError("Declaración de tipo OOXML no admitida.")
    resolved = {}
    for name in parts:
        if name == "[Content_Types].xml":
            continue
        typ = overrides.get(name.casefold(), defaults.get(name.rsplit(".",1)[-1].casefold()))
        if not typ:
            raise ValueError("Parte OOXML sin tipo declarado.")
        if name.endswith(".rels") and typ != "application/vnd.openxmlformats-package.relationships+xml":
            raise ValueError("Tipo de relaciones OOXML inválido.")
        resolved[name] = typ
    return resolved


def text_items(root):
    """Simple scalar string and whether its exact format is safe to replace."""
    text = "".join(x.text or "" for x in root.iter(q("t")))
    simple = len(root) == 1 and root[0].tag == q("t") and len(root[0]) == 0
    return text, simple and not EXCEL_ESCAPE.search(text)


def column_formats(parts, rels):
    styles = [target for typ, target in rels.values() if typ == REL + "/styles"]
    if not styles:
        return ["0"]
    if len(styles) != 1:
        raise ValueError("Estilos XLSX ambiguos.")
    root = xml(parts[styles[0]])
    formats = root.find(q("cellXfs"))
    if root.tag != q("styleSheet") or len(root.findall(q("cellXfs"))) != 1 or formats is None or not len(formats) or any(x.tag != q("xf") for x in formats):
        raise ValueError("Formatos XLSX no verificables.")
    if formats.get("count") is not None and formats.get("count") != str(len(formats)):
        raise ValueError("Conteo de formatos XLSX no coincide.")
    bases = root.find(q("cellStyleXfs"))
    resolved = []
    for xf in formats:
        fmt = xf.get("numFmtId")
        # A nonnumeric inherited style can make a raw number display as a
        # date or identifier. Only accept explicit numeric styles or a
        # numeric base; do not infer from visual formatting.
        base_idx = xf.get("xfId")
        if base_idx is not None:
            try:
                n = int(base_idx)
                base = list(bases)[n] if bases is not None and n >= 0 else None
            except (ValueError, IndexError):
                base = None
            if base is None or (base.get("numFmtId") not in NUMERIC_FORMATS and xf.get("applyNumberFormat") not in ("1","true")):
                fmt = None
        resolved.append(fmt)
    return resolved


@dataclass
class Cell:
    ref: str
    value: str
    kind: str
    writable: bool
    reason: str = ""


def safe_numeric(value):
    return len(value) <= 256 and bool(NUMERIC.fullmatch(value)) and len(value.lstrip("-").replace(".", "").lstrip("0")) <= 15


def decode_cell(node, shared, formats):
    ref = node.get("r")
    t = node.get("t", "n")
    v = node.find(q("v"))
    if node.find(q("f")) is not None:
        return Cell(ref, "", "formula", False, "formula_cell")
    if t == "s":
        try:
            index = int(v.text)
            if index < 0:
                raise ValueError
            value, simple = shared[index]
        except (AttributeError, ValueError, TypeError, IndexError) as exc:
            raise ValueError("Índice de cadena compartida inválido.") from exc
        cell = Cell(ref, value, "shared", simple, "rich_or_escaped_string" if not simple else "")
    elif t == "inlineStr":
        inline = node.find(q("is"))
        if inline is None:
            return Cell(ref, "", "blank", False, "empty_scalar")
        value, simple = text_items(inline)
        cell = Cell(ref, value, "inline", simple, "rich_or_escaped_string" if not simple else "")
    elif t == "n" and v is not None and v.text:
        try:
            idx = int(node.get("s", "0"))
            number_format = formats[idx] if idx >= 0 else None
        except (ValueError, IndexError):
            number_format = None
        simple = safe_numeric(v.text) and number_format in NUMERIC_FORMATS
        cell = Cell(ref, v.text, "numeric", simple, "unsupported_numeric_style_or_value" if not simple else "")
    elif t == "n" and v is None:
        return Cell(ref, "", "blank", False, "empty_scalar")
    else:
        return Cell(ref, v.text or "" if v is not None else "", "unsupported", False, "unsupported_cell_type")
    expected_child = q("is") if cell.kind == "inline" else q("v")
    if set(node.attrib) - {"r", "s", "t"} or len(node) != 1 or node[0].tag != expected_child:
        cell.writable = False
        cell.reason = "unsupported_cell_metadata"
    return cell


def byte_spans(data):
    """Locate OOXML worksheet cells using Expat's own byte offsets."""
    parser = expat.ParserCreate(namespace_separator="|")
    ends = {}
    current = None

    def start(tag, attrs):
        nonlocal current
        if tag == NS + "|c":
            if current is not None or attrs.get("r") in ends:
                raise ValueError("Celdas XLSX duplicadas o anidadas.")
            current = (attrs.get("r"), parser.CurrentByteIndex)

    def end(tag):
        nonlocal current
        if tag != NS + "|c":
            return
        if current is None:
            raise ValueError("Rangos de celda XLSX inválidos.")
        ref, a = current
        b = parser.CurrentByteIndex
        if data[b:b + 2] == b"</":
            b = data.find(b">", b) + 1
        if b <= a:
            raise ValueError("Rango de celda XLSX no verificable.")
        ends[ref] = (a, b)
        current = None

    parser.StartElementHandler = start
    parser.EndElementHandler = end
    parser.StartDoctypeDeclHandler = lambda *_: (_ for _ in ()).throw(ValueError("DOCTYPE no admitido."))
    try:
        parser.Parse(data, True)
    except expat.ExpatError as exc:
        raise ValueError("XML XLSX inválido.") from exc
    return ends


class Workbook:
    def __init__(self, blob, worksheet, header_row):
        self.entries, self.parts, self.comment = read_package(blob)
        if "[Content_Types].xml" not in self.parts or "xl/workbook.xml" not in self.parts:
            raise ValueError("Paquete XLSX sin libro de trabajo.")
        types = content_types(self.parts)
        expected = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"
        if types.get("xl/workbook.xml") != expected:
            raise ValueError("Sólo se admite XLSX sin macros.")
        all_rels = relationships(self.parts)
        workbook_rels = all_rels.get("xl/_rels/workbook.xml.rels", {})
        workbook = xml(self.parts["xl/workbook.xml"])
        if workbook.tag != q("workbook"):
            raise ValueError("Libro OOXML no admitido.")
        sheets = workbook.find(q("sheets"))
        if sheets is None or len(workbook.findall(q("sheets"))) != 1:
            raise ValueError("Libro sin hojas.")
        paths = {}
        sheet_paths = {}
        sheet_ids = set()
        chosen = None
        for sheet in sheets:
            name, rid = sheet.get("name"), sheet.get("{" + REL + "}id")
            typ, path = workbook_rels.get(rid, ("", ""))
            sheet_id = sheet.get("sheetId")
            if (sheet.tag != q("sheet") or not sheet_id or not sheet_id.isascii() or not sheet_id.isdecimal()
                    or not 1 <= int(sheet_id) <= 4294967295 or int(sheet_id) in sheet_ids
                    or not name or name.casefold() in paths or typ != REL + "/worksheet" or path in paths.values()
                    or types.get(path) != "application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"
                    or sheet.get("state","visible") not in ("visible","hidden","veryHidden")):
                raise ValueError("Hojas XLSX ambiguas o no admitidas.")
            sheet_ids.add(int(sheet_id))
            paths[name.casefold()] = path
            sheet_paths[name] = path
            if name == worksheet:
                if sheet.get("state", "visible") != "visible":
                    raise ValueError("No se admite seleccionar una hoja oculta.")
                chosen = path
        if chosen is None:
            raise ValueError("No se encontró exactamente la hoja declarada.")
        if workbook.find(q("externalReferences")) is not None:
            raise ValueError("Referencias externas del libro no admitidas.")
        protection = workbook.find(q("workbookProtection"))
        self.formulas = (protection is not None and bool(protection.attrib)
                         or workbook.find(q("definedNames")) is not None and bool(len(workbook.find(q("definedNames"))))
                         or workbook.find(q("extLst")) is not None
                         or any(typ in DEPENDENCY_REL_TYPES for rels in all_rels.values() for typ, _ in rels.values()))
        roots = {}
        for path in paths.values():
            root = xml(self.parts[path])
            if root.tag != q("worksheet") or len(root.findall(q("sheetData"))) != 1:
                raise ValueError("Hoja XLSX no admitida.")
            seen = set()
            rows = set()
            for row in root.find(q("sheetData")).findall(q("row")):
                try:r = int(row.get("r"))
                except (TypeError, ValueError) as exc:raise ValueError("Fila XLSX sin referencia.") from exc
                if not 1 <= r <= 1048576 or r in rows:
                    raise ValueError("Fila XLSX inválida o duplicada.")
                rows.add(r)
                for node in row.findall(q("c")):
                    actual,col = coordinates(node.get("r"))
                    if actual != r or (r,col) in seen:
                        raise ValueError("Coordenada XLSX duplicada o ambigua.")
                    seen.add((r,col))
            roots[path] = root
            if any(root.find(".//" + q(tag)) is not None for tag in ("f", "dataValidations", "tableParts", "pivotTableParts", "sheetProtection", "conditionalFormatting", "extLst", "drawing", "legacyDrawing", "oleObjects")):
                self.formulas = True
        # A native write could leave stale caches in any formula on any sheet.
        # We still preview scalar proposals, but the caller blocks export.
        if any("calcChain" in name or "/pivot" in name for name in self.parts):
            self.formulas = True
        shared_paths = [path for typ, path in workbook_rels.values() if typ == REL + "/sharedStrings"]
        if len(shared_paths) > 1:
            raise ValueError("Cadenas compartidas ambiguas.")
        shared = []
        if shared_paths:
            pool = xml(self.parts[shared_paths[0]])
            if pool.tag != q("sst") or any(si.tag != q("si") for si in pool):
                raise ValueError("Tabla de cadenas compartidas inválida.")
            shared = [text_items(si) for si in pool]
            actual_count = sum(c.get("t") == "s" for root in roots.values() for c in root.iter(q("c")))
            for key, expected_count in (("count", actual_count), ("uniqueCount", len(shared))):
                if key in pool.attrib and (not pool.get(key).isascii() or not pool.get(key).isdecimal()
                                           or int(pool.get(key)) != expected_count):
                    raise ValueError("Conteo de cadenas compartidas no coincide.")
        self.shared = shared
        formats = column_formats(self.parts, workbook_rels)
        self.formats = formats
        # Read-only text of every sheet, for the residual-literal advisory.
        self.sheet_roots = {name: roots[path] for name, path in sheet_paths.items()}
        root = roots[chosen]
        self.path = chosen
        self.worksheet = worksheet
        self.header_row = header_row
        self.data = self.parts[chosen]
        def layout_bool(node,key):
            value=node.get(key,"0")
            if value not in ("0","1","false","true"):raise ValueError("Atributo de presentación XLSX inválido.")
            return value in ("1","true")
        def zero_dimension(node,key):
            value=node.get(key)
            if value is None:return False
            try:n=float(value)
            except (TypeError,ValueError) as exc:raise ValueError("Dimensión de presentación XLSX inválida.") from exc
            if not math.isfinite(n) or n<0:raise ValueError("Dimensión de presentación XLSX inválida.")
            return n==0
        sheet_formats=root.findall(q("sheetFormatPr"))
        if len(sheet_formats)>1 or any(layout_bool(f,"zeroHeight") or any(zero_dimension(f,k) for k in ("defaultRowHeight","defaultColWidth","baseColWidth")) for f in sheet_formats):
            raise ValueError("Hoja XLSX con filas o columnas ocultas por defecto.")
        self.cells = {}
        self.hidden_rows = set()
        self.hidden_columns = []
        cols = root.findall(".//" + q("col"))
        merges = root.findall(".//" + q("mergeCell"))
        if len(cols) > MAX_LAYOUT_RANGES or len(merges) > MAX_LAYOUT_RANGES:
            raise ValueError("Demasiados rangos de presentación XLSX.")
        column_intervals=[]
        for col in cols:
            try:a,b = int(col.get("min")),int(col.get("max"))
            except (ValueError,TypeError) as exc:raise ValueError("Rango de columna XLSX inválido.") from exc
            if not 1 <= a <= b <= 16384:raise ValueError("Rango de columna XLSX inválido.")
            column_intervals.append((a,b))
            marked_hidden,zero_width=layout_bool(col,"hidden"),zero_dimension(col,"width")
            if marked_hidden or zero_width:self.hidden_columns.append((a,b))
        ordered=sorted(column_intervals)
        if any(ordered[i-1][1]>=ordered[i][0] for i in range(1,len(ordered))):raise ValueError("Rangos de columnas XLSX solapados.")
        self.merge_ranges = []
        for item in merges:
            parts = (item.get("ref") or "").split(":")
            if len(parts) not in (1, 2):
                raise ValueError("Rango combinado inválido.")
            a = coordinates(parts[0]); b = coordinates(parts[-1])
            if a[0] > b[0] or a[1] > b[1]:
                raise ValueError("Rango combinado inválido.")
            self.merge_ranges.append((a, b))
        sheet_data = root.find(q("sheetData"))
        if sheet_data is None:
            raise ValueError("Hoja XLSX vacía.")
        seen_rows = set()
        for row in sheet_data.findall(q("row")):
            try:
                r = int(row.get("r"))
            except (ValueError, TypeError) as exc:
                raise ValueError("Fila XLSX sin referencia explícita.") from exc
            if r in seen_rows or not 1 <= r <= 1048576:
                raise ValueError("Fila XLSX duplicada.")
            seen_rows.add(r)
            marked_hidden,zero_height=layout_bool(row,"hidden"),zero_dimension(row,"ht")
            if marked_hidden or zero_height:self.hidden_rows.add(r)
            for node in row.findall(q("c")):
                actual, col = coordinates(node.get("r"))
                if actual != r or (r, col) in self.cells:
                    raise ValueError("Coordenada XLSX duplicada o ambigua.")
                # Only the declared table is bounded; other worksheet regions
                # are preserved byte-for-byte but never interpreted.
                if r >= header_row and (r - header_row >= MAX_ROWS or col > MAX_COLS):
                    if node.find(q("v")) is not None or node.find(q("is")) is not None or node.find(q("f")) is not None:
                        raise ValueError("Hoja declarada excede el rango de prueba.")
                    continue
                self.cells[(r, col)] = decode_cell(node, shared, formats)
        header = sorted((col, cell) for (r, col), cell in self.cells.items() if r == header_row and cell.value)
        if not header or any(not cell.writable or cell.kind not in ("inline", "shared") or self.merged(header_row, col) or self.hidden(header_row, col)
                             for col, cell in header):
            raise ValueError("Encabezado XLSX ambiguo, combinado o no textual.")
        self.columns = [col for col, _ in header]
        self.headers = [cell.value for _, cell in header]
        last = max((r for r, col in self.cells if r >= header_row and col in self.columns), default=header_row)
        self.rows = [self.headers] + [[self.cells.get((r, col), Cell("", "", "blank", False)).value for col in self.columns]
                                   for r in range(header_row + 1, last + 1)]
        self.spans = byte_spans(self.data)

    def merged(self, row, col):
        return any(a[0] <= row <= b[0] and a[1] <= col <= b[1] for a, b in self.merge_ranges)

    def hidden(self, row, col):
        return row in self.hidden_rows or any(a <= col <= b for a,b in self.hidden_columns)

    def cell(self, i, j):
        row, col = self.header_row + i, self.columns[j]
        cell = self.cells.get((row, col), Cell(reference(row, col), "", "blank", False, "empty_scalar"))
        if self.hidden(row, col):
            return Cell(cell.ref, cell.value, cell.kind, False, "hidden_cell")
        if self.merged(row, col):
            return Cell(cell.ref, cell.value, cell.kind, False, "merged_cell")
        return cell

    def edit_reason(self, i, j, value):
        cell = self.cell(i, j)
        if not cell.writable or cell.ref not in self.spans:
            return cell.reason or "unsupported_cell"
        a, b = self.spans[cell.ref]
        raw = self.data[a:b]
        opening = re.match(rb"<([A-Za-z_][\w.-]*(?::[A-Za-z_][\w.-]*)?)(?:\s[^<>]*)?>", raw)
        if (not opening or opening.group().endswith(b"/>")
                or not raw.endswith(b"</" + opening.group(1) + b">")):
            return "unsupported_cell_xml"
        if any(ord(c) in (0xfffe,0xffff) for c in value):
            return "unsupported_xml_character"
        if EXCEL_ESCAPE.search(value):
            return "unsupported_excel_escape"
        if cell.kind == "numeric" and not safe_numeric(value):
            return "unsupported_numeric_replacement"
        if cell.kind == "shared" and sum(simple and text == value for text, simple in self.shared) != 1:
            # Replacing a shared reference with an inline string leaves the
            # sharedStrings count metadata stale. Reusing a unique existing
            # plain string keeps count and every unrelated member unchanged.
            return "shared_replacement_not_unique_in_pool"
        return ""

    def patch(self, edits):
        ranges = []
        refs = set()
        for i, j, value in edits:
            cell = self.cell(i, j)
            if cell.ref in refs:
                raise ValueError("Celda XLSX repetida.")
            refs.add(cell.ref)
            if self.edit_reason(i, j, value) or self.formulas:
                raise ValueError("Celda XLSX no modificable.")
            a, b = self.spans[cell.ref]
            raw = self.data[a:b]
            opening = re.match(rb"<([A-Za-z_][\w.-]*(?::[A-Za-z_][\w.-]*)?)(?:\s[^<>]*)?>", raw)
            if not opening or opening.group().endswith(b"/>"):
                raise ValueError("Etiqueta XLSX de destino no admitida.")
            name = opening.group(1)
            close = b"</" + name + b">"
            if not raw.endswith(close):
                raise ValueError("Cierre de celda XLSX no verificable.")
            prefix = name.split(b":")[0] + b":" if b":" in name else b""
            start = opening.group()
            if cell.kind == "numeric":
                payload = b"<" + prefix + b"v>" + value.encode("utf-8") + b"</" + prefix + b"v>"
            elif cell.kind == "shared":
                index = next(i for i, (text, simple) in enumerate(self.shared) if simple and text == value)
                payload = b"<" + prefix + b"v>" + str(index).encode("ascii") + b"</" + prefix + b"v>"
            else:
                type_attr = re.compile(rb"(\s+t\s*=\s*)(['\"])(.*?)\2")
                if not type_attr.search(start):
                    raise ValueError("Tipo de cadena XLSX ausente.")
                start = type_attr.sub(lambda m: m[1] + m[2] + b"inlineStr" + m[2], start, count=1)
                payload = (b"<" + prefix + b"is><" + prefix + b"t>" + escape(value).encode("utf-8")
                           + b"</" + prefix + b"t></" + prefix + b"is>")
            ranges.append((a, b, start + payload + close))
        out = self.data
        for a, b, value in sorted(ranges, reverse=True):
            out = out[:a] + value + out[b:]
        # Confirm unselected ZIP member payloads and archive comment remain
        # unchanged. ZIP headers/compression bytes can differ; bodies cannot.
        mem = io.BytesIO()
        with zipfile.ZipFile(mem, "w") as z:
            z.comment = self.comment
            for info in self.entries:
                z.writestr(info, out if info.filename == self.path else self.parts[info.filename])
        result = mem.getvalue()
        _, actual, comment = read_package(result)
        if comment != self.comment or set(actual) != set(self.parts) or any(
                actual[name] != data for name, data in self.parts.items() if name != self.path):
            raise ValueError("Miembros XLSX ajenos al cambio no conservados.")
        if actual[self.path] != out:
            raise ValueError("Hoja XLSX no coincide con la escritura verificada.")
        return result
