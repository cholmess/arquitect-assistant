"""Narrow, bounded DOCX structured-table adapter for approved scalar text.

Only selected w:t text-node bytes are replaced: no reserialization of the
document, runs, tables, styles, or unrelated package members. Complex cells
and documents are review-only rather than silently flattened into edits.
"""
import io
import re
import posixpath
import xml.parsers.expat as expat
import zipfile
from dataclasses import dataclass
from xml.sax.saxutils import escape

# Reuse the conservative OOXML ZIP and relationship safeguards; do not change
# the independently tested XLSX implementation.
from app.core.release_xlsx import read_package, relationships, content_types, xml, REL, PKG

WORD = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
MAIN = "word/document.xml"
MAX_TABLE_ROWS = 5001
MAX_TABLE_COLS = 100
MAX_TABLES = 100
REVISION_TAGS = {
    "ins", "del", "moveFrom", "moveTo", "delText", "delInstrText",
    "moveFromRangeStart", "moveFromRangeEnd", "moveToRangeStart", "moveToRangeEnd",
    "rPrChange", "pPrChange", "tblPrChange", "trPrChange", "tcPrChange",
    "cellIns", "cellDel", "cellMerge", "numberingChange", "sectPrChange", "tblGridChange",
}
FIELD_TAGS = {"fldChar", "fldSimple", "instrText", "delInstrText"}
UNSAFE_TAGS = REVISION_TAGS | FIELD_TAGS | {"altChunk", "object", "dataBinding", "subDoc", "sdt",
    "customXml", "smartTag", "AlternateContent", "contentPart", "txbxContent", "docPartObj",
    "bookmarkStart", "bookmarkEnd", "permStart", "permEnd", "commentRangeStart", "commentRangeEnd",
    "commentReference", "footnoteReference", "endnoteReference"}
HIDDEN_TAGS = {"vanish", "webHidden", "specVanish", "hidden", "hideMark"}
WORD_REL_TYPES = {REL + "/" + t for t in ("officeDocument", "extended-properties", "custom-properties",
    "styles","settings","webSettings","fontTable","theme","numbering","customXml","customXmlProps",
    "header","footer","footnotes","endnotes","comments","glossaryDocument","image","hyperlink")}
WORD_REL_TYPES |= {PKG + "/metadata/core-properties", PKG + "/metadata/thumbnail",
                   "http://schemas.microsoft.com/office/2007/relationships/stylesWithEffects"}
WORD_PART_ROOTS = {
    "header":"hdr","footer":"ftr","footnotes":"footnotes","endnotes":"endnotes","comments":"comments",
    "glossaryDocument":"glossaryDocument","styles":"styles","settings":"settings","webSettings":"webSettings",
    "fontTable":"fonts","numbering":"numbering",
}
DEPENDENCY_REL_TYPES = {REL + "/" + t for t in ("footnotes","endnotes","comments","glossaryDocument","hyperlink")}
XML_SPACE = "{http://www.w3.org/XML/1998/namespace}space"
WORD_MIME = "application/vnd.openxmlformats-officedocument.wordprocessingml."
WORD_TYPE_BY_REL = {REL + "/" + t: {WORD_MIME + t + "+xml"} for t in WORD_PART_ROOTS}
WORD_TYPE_BY_REL.update({
    REL + "/glossaryDocument": {WORD_MIME + "document.glossary+xml"},
    REL + "/officeDocument": {"application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"},
    REL + "/extended-properties":{"application/vnd.openxmlformats-officedocument.extended-properties+xml"},
    REL + "/custom-properties":{"application/vnd.openxmlformats-officedocument.custom-properties+xml"},
    REL + "/theme":{"application/vnd.openxmlformats-officedocument.theme+xml"},
    REL + "/customXml":{"application/xml","text/xml"},
    REL + "/customXmlProps":{"application/vnd.openxmlformats-officedocument.customXmlProperties+xml"},
    PKG + "/metadata/core-properties":{"application/vnd.openxmlformats-package.core-properties+xml"},
    "http://schemas.microsoft.com/office/2007/relationships/stylesWithEffects":{"application/vnd.ms-word.stylesWithEffects+xml"},
    PKG + "/metadata/thumbnail":{"image/jpeg","image/png"},
    REL + "/image":{"image/jpeg","image/png","image/gif","image/bmp","image/tiff"},
})
PROTECTION_TAGS = {"documentProtection", "writeProtection", "trackRevisions"}
SIMPLE_TEXT_TAGS = {"r", "rPr", "t"}
DOCX_TYPE = "application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"


def q(name):
    return "{" + WORD + "}" + name


def local(tag):
    return tag.rsplit("}", 1)[-1]


def related_word_parts(parts, rels, types):
    """Locate Word text/formatting/protection by package relationships, not guessed names."""
    result = {MAIN: xml(parts[MAIN])}
    for links in rels.values():
        for typ, name in links.values():
            if typ in WORD_TYPE_BY_REL and types[name] not in WORD_TYPE_BY_REL[typ]:
                raise ValueError("Tipo de contenido no coincide con relación Word.")
            kind = typ.removeprefix(REL + "/")
            if typ == "http://schemas.microsoft.com/office/2007/relationships/stylesWithEffects":
                kind = "styles"
            if kind not in WORD_PART_ROOTS:
                continue
            root = xml(parts[name])
            if root.tag != q(WORD_PART_ROOTS[kind]):
                raise ValueError("Tipo o parte Word relacionada no admitida.")
            if name in result:
                raise ValueError("Parte Word relacionada de forma ambigua.")
            result[name] = root
    for name,root in result.items():
        directory, tail = posixpath.split(name)
        links = rels.get(posixpath.join(directory, "_rels", tail + ".rels"), {})
        for node in root.iter():
            for attr, rid in node.attrib.items():
                if attr.startswith("{" + REL + "}") and attr.rsplit("}",1)[-1] in ("id","embed","link"):
                    if rid not in links:
                        raise ValueError("Referencia Word sin relación verificable.")
                    if node.tag in (q("headerReference"),q("footerReference")):
                        expected = REL + ("/header" if node.tag == q("headerReference") else "/footer")
                        if links[rid][0] != expected:
                            raise ValueError("Tipo de referencia de encabezado/pie no coincide.")
    return result


def text_spans(data):
    """Expat identifies real w:t elements and their byte spans, never regex hits."""
    parser = expat.ParserCreate(namespace_separator="|")
    result = []
    current = None

    def start(tag, attrs):
        nonlocal current
        if tag != WORD + "|t":
            return
        if current is not None:
            raise ValueError("Nodos de texto Word anidados.")
        a = parser.CurrentByteIndex
        # Find > only outside quoted XML attributes.
        pos = a
        quote = None
        while pos < len(data):
            ch = data[pos]
            if quote:
                if ch == quote:
                    quote = None
            elif ch in (34, 39):
                quote = ch
            elif ch == 62:
                break
            pos += 1
        if pos >= len(data):
            raise ValueError("Etiqueta de texto Word sin cierre.")
        current = (a, pos + 1, data[pos - 1:pos] == b"/")

    def end(tag):
        nonlocal current
        if tag != WORD + "|t":
            return
        if current is None:
            raise ValueError("Rango Word ambiguo.")
        _, content_start, empty = current
        content_end = parser.CurrentByteIndex
        # Self-closing nodes are never writable. We still retain their ordinal.
        if empty:
            result.append(None)
        elif content_end < content_start or data[content_end:content_end + 2] != b"</":
            raise ValueError("Cierre de texto Word no verificable.")
        else:
            result.append((content_start, content_end))
        current = None

    parser.StartElementHandler = start
    parser.EndElementHandler = end
    parser.StartDoctypeDeclHandler = lambda *_: (_ for _ in ()).throw(ValueError("DOCTYPE Word no admitido."))
    try:
        parser.Parse(data, True)
    except expat.ExpatError as exc:
        raise ValueError("XML Word inválido.") from exc
    return result


@dataclass
class Cell:
    ref: str
    value: str
    kind: str
    writable: bool
    reason: str = ""
    text_index: int = -1
    manual_safe: bool = False


def decode_cell(node, ref, text_indices):
    # Logical text is shown for manual review only when the entire cell
    # consists of plain paragraphs/runs. Do not infer from fields, revisions,
    # drawings, hyperlinks, nested tables, tabs, or content controls.
    paragraphs = node.findall(q("p"))
    children = [x for x in node if x.tag != q("tcPr")]
    def plain_paragraph(p):
        for child in p:
            if child.tag == q("pPr"):
                continue
            if child.tag != q("r"):
                return False
            for rchild in child:
                if rchild.tag not in (q("rPr"), q("t")):
                    return False
                if rchild.tag == q("t") and (len(rchild) or set(rchild.attrib) - {XML_SPACE}):
                    return False
        return True
    plain = (bool(paragraphs) and len(children) == len(paragraphs)
             and all(plain_paragraph(p) for p in paragraphs)
             and not any(local(x.tag) in UNSAFE_TAGS | HIDDEN_TAGS for x in node.iter()))
    value = "\n".join("".join(t.text or "" for t in p.iter(q("t"))) for p in paragraphs) if plain else ""
    if not plain:
        return Cell(ref, "", "unsupported", False, "complex_cell_content")
    if not value:
        return Cell(ref, "", "blank", False, "empty_scalar")
    if len(paragraphs) != 1:
        return Cell(ref, value, "text", False, "multiple_paragraphs", manual_safe=False)
    runs = paragraphs[0].findall(q("r"))
    texts = list(paragraphs[0].iter(q("t")))
    if len(runs) != 1 or len(texts) != 1:
        return Cell(ref, value, "text", False, "multiple_runs_or_text_nodes", manual_safe=True)
    text = texts[0]
    return Cell(ref, value, "text", True, text_index=text_indices[id(text)], manual_safe=True)


class DocxTable:
    def __init__(self, blob, table_index, header_row):
        self.entries, self.parts, self.comment = read_package(blob)
        if MAIN not in self.parts or "[Content_Types].xml" not in self.parts:
            raise ValueError("DOCX sin documento principal.")
        types = content_types(self.parts)
        if types.get(MAIN) != DOCX_TYPE:
            raise ValueError("Sólo DOCX sin macros admitido.")
        rels = relationships(self.parts,main_part=MAIN,allowed_types=WORD_REL_TYPES)
        roots = related_word_parts(self.parts,rels,types)
        self.word_roots = roots
        self.data = self.parts[MAIN]
        document = roots[MAIN]
        if document.tag != q("document") or len(document.findall(q("body"))) != 1:
            raise ValueError("Documento Word no admitido.")
        body = document.find(q("body"))
        self.read_only_reasons = set()
        if any(typ in DEPENDENCY_REL_TYPES for links in rels.values() for typ,_ in links.values()):
            self.read_only_reasons.add("related_document_dependencies")
        for name,root in roots.items():
            for tag in (local(t.tag) for t in root.iter()):
                if tag in REVISION_TAGS:
                    self.read_only_reasons.add("tracked_revisions")
                if tag in FIELD_TAGS:
                    self.read_only_reasons.add("field_codes")
                if tag in UNSAFE_TAGS - REVISION_TAGS - FIELD_TAGS:
                    self.read_only_reasons.add("linked_or_dynamic_content")
                if tag in PROTECTION_TAGS:
                    self.read_only_reasons.add("document_protection_or_tracking")
                if tag in HIDDEN_TAGS:
                    self.read_only_reasons.add("hidden_or_nonvisible_content")
        if type(table_index) is not int or type(header_row) is not int or body is None:
            raise ValueError("Tabla y fila explícitas requeridas.")
        tables = body.findall(q("tbl"))
        if not 1 <= table_index <= len(tables) <= MAX_TABLES:
            raise ValueError("No se encontró la tabla directa declarada.")
        selected = tables[table_index - 1]
        self.table_index = table_index
        self.header_row = header_row
        raw_rows = selected.findall(q("tr"))
        if not 1 <= header_row <= len(raw_rows) <= MAX_TABLE_ROWS:
            raise ValueError("Fila de encabezados o longitud de tabla inválida.")
        # Wrapped/inserted rows, nested tables, merges, or omitted grid cells
        # can change the semantic column index. No logical-grid reconstruction.
        if any(x.tag not in {q("tblPr"), q("tblGrid"), q("tr")} for x in selected):
            raise ValueError("Tabla Word con filas envueltas o revisiones.")
        if selected.find(".//" + q("tbl")) is not None:
            raise ValueError("Tabla Word anidada no admitida.")
        if any(selected.find(".//" + q(tag)) is not None for tag in ("gridSpan", "vMerge", "hMerge", "gridBefore", "gridAfter")):
            raise ValueError("Tabla Word combinada o con columnas omitidas.")
        grid = selected.find(q("tblGrid"))
        width = len(grid.findall(q("gridCol"))) if grid is not None else 0
        if len(selected.findall(q("tblGrid"))) != 1 or not 1 <= width <= MAX_TABLE_COLS:
            raise ValueError("Ancho de tabla Word no verificable.")
        all_text = list(document.iter(q("t")))
        text_indices = {id(t): i for i, t in enumerate(all_text)}
        self.spans = text_spans(self.data)
        if len(self.spans) != len(all_text):
            raise ValueError("Rangos de texto Word no coinciden con el árbol XML.")
        self.cells = []
        for r, row in enumerate(raw_rows[header_row - 1:], header_row):
            cells = row.findall(q("tc"))
            if len(cells) != width or any(x.tag not in {q("trPr"), q("tc")} for x in row):
                raise ValueError("Tabla Word de ancho desigual o envuelta.")
            self.cells.append([decode_cell(cell, f"T{table_index}:R{r}C{c}", text_indices)
                               for c, cell in enumerate(cells, 1)])
        if any(not c.writable or not c.value for c in self.cells[0]):
            raise ValueError("Encabezado Word ambiguo o no escalar.")
        self.rows = [[c.value for c in row] for row in self.cells]

    def cell(self, i, j):
        return self.cells[i][j]

    def edit_reason(self, i, j, value):
        cell = self.cell(i, j)
        if self.read_only_reasons:
            return ",".join(sorted(self.read_only_reasons))
        if not cell.writable:
            return cell.reason
        if cell.text_index < 0 or self.spans[cell.text_index] is None:
            return "unsupported_word_text_span"
        a,b = self.spans[cell.text_index]
        if b"<" in self.data[a:b]:
            return "unsupported_word_text_markup"
        # XML 1.0 bans controls, surrogates, U+FFFE and U+FFFF. Core rejects
        # controls already, but check scalar replacement at this boundary too.
        if any(not (0x20 <= ord(c) <= 0xD7FF or 0xE000 <= ord(c) <= 0xFFFD or 0x10000 <= ord(c) <= 0x10FFFF)
               for c in value):
            return "unsupported_xml_character"
        return ""

    def patch(self, edits):
        spans = []
        indices = set()
        for i, j, value in edits:
            if self.edit_reason(i, j, value):
                raise ValueError("Celda DOCX no modificable.")
            cell = self.cell(i, j)
            if cell.text_index in indices:
                raise ValueError("Celda DOCX repetida.")
            indices.add(cell.text_index)
            a, b = self.spans[cell.text_index]
            spans.append((a, b, escape(value).encode("utf-8")))
        out = self.data
        for a, b, value in sorted(spans, reverse=True):
            out = out[:a] + value + out[b:]
        memory = io.BytesIO()
        with zipfile.ZipFile(memory, "w") as z:
            z.comment = self.comment
            for info in self.entries:
                z.writestr(info, out if info.filename == MAIN else self.parts[info.filename])
        result = memory.getvalue()
        _, actual, comment = read_package(result)
        if (comment != self.comment or set(actual) != set(self.parts)
                or any(actual[name] != data for name, data in self.parts.items() if name != MAIN)
                or actual[MAIN] != out):
            raise ValueError("Contenido Word ajeno al cambio no conservado.")
        return result
