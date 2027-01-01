"""Read-only, bounded literal checks outside the declared target cells.

Covers every CSV cell, every XLSX worksheet, Word paragraphs (tables, body,
headers, footers, notes and comments) and visible-text entities of a DXF.

This is an advisory view, intentionally NOT part of the closure report/hash,
confirmation, ZIP receipt or verification. No cell is edited or inferred.
"""
import json
import re
from dataclasses import dataclass

from app.core import release_closure as closure
from app.core import release_docx as word
from app.core import release_xlsx as excel

SCHEMA = "residual-literal-advisory/v2"
MAX_CELL_CHECKS = 100_000
MAX_CHARACTERS_CHECKED = 4 * 1024 * 1024
MAX_EXAMPLES = 24
MAX_LOCATION = 400
# The declared cell was located and its observed value confirmed. Read-only
# instructions qualify: the operator still has to change that value by hand.
RESOLVED = {"proposed", "already_current", "xlsx_read_only_instruction",
            "docx_read_only_instruction", "dxf_read_only_instruction"}
WORD_TEXT_PARTS = {"document": "Cuerpo", "hdr": "Encabezado", "ftr": "Pie de página",
                   "footnotes": "Nota al pie", "endnotes": "Nota final", "comments": "Comentario"}


@dataclass(frozen=True)
class Unit:
    """One independently readable text. `cell` matches a declared target."""
    text: str
    location: str
    record: object
    cell: object


def _pattern(old):
    # Unicode word boundaries PLUS connected ID/decimal boundaries. Exact
    # spelling only: no number parsing, decimal normalization or unit conversion.
    # A numeric prefix/suffix can also occur in a multi-token literal ("10 kW").
    numeric_start = re.match(r"-?\d", old) is not None
    numeric_end = re.search(r"\d$", old) is not None
    before = r"(?<![\w.,+\-/])" if numeric_start else r"(?<!\w)(?<!\w[./:\-])"
    after = r"(?!\w|[.,]\d|[+\-/])" if numeric_end else r"(?!\w|[./:\-]\w)"
    return re.compile(before + re.escape(old) + after)


def _csv_units(rows):
    for i, row in enumerate(rows[1:], 2):
        for j, value in enumerate(row):
            yield Unit(value, f"Registro {i} · Columna {rows[0][j]} ({j + 1})", i, (i, rows[0][j]))


def _xlsx_units(book):
    for sheet, root in book.sheet_roots.items():
        for node in root.find(excel.q("sheetData")).iter(excel.q("c")):
            value = excel.decode_cell(node, book.shared, book.formats).value
            if value:
                row, _ = excel.coordinates(node.get("r"))
                yield Unit(value, f"Hoja {sheet} · Celda {node.get('r')}", (sheet, row), (sheet, node.get("r")))


def _own_text(paragraph):
    """Text of one paragraph; a paragraph nested in a text box is its own unit."""
    parts, stack = [], list(reversed(paragraph))
    while stack:
        node = stack.pop()
        if node.tag == word.q("p"):
            continue
        if node.tag == word.q("t"):
            parts.append(node.text or "")
        elif node.tag in (word.q("tab"), word.q("br"), word.q("cr")):
            parts.append(" ")
        stack.extend(reversed(node))
    return "".join(parts)


def _docx_units(book):
    for part, root in book.word_roots.items():
        label = WORD_TEXT_PARTS.get(word.local(root.tag))
        if label is None:
            continue
        cells = {}
        if part == word.MAIN:
            for t, table in enumerate(root.find(word.q("body")).findall(word.q("tbl")), 1):
                for r, row in enumerate(table.findall(word.q("tr")), 1):
                    for c, cell in enumerate(row.findall(word.q("tc")), 1):
                        for paragraph in cell.iter(word.q("p")):
                            cells[id(paragraph)] = (t, r, c)
        for n, paragraph in enumerate(root.iter(word.q("p")), 1):
            text = _own_text(paragraph)
            if not text:
                continue
            if id(paragraph) in cells:
                t, r, c = cells[id(paragraph)]
                yield Unit(text, f"Tabla {t} · Fila {r} · Columna {c}", (t, r), f"T{t}:R{r}C{c}")
            else:
                yield Unit(text, f"{label} · Párrafo {n}", None, (part, n))


def _dxf_entity_text(entity):
    kind = entity.dxftype()
    if kind == "MTEXT":
        return entity.plain_text()
    if kind == "MULTILEADER":
        return entity.get_mtext_content()
    if kind in ("TEXT", "ATTRIB", "ATTDEF", "DIMENSION"):
        return entity.dxf.get("text", "")
    return ""


def _dxf_units(book):
    layouts = [(f"Layout {layout.name}", layout) for layout in book.doc.layouts]
    # Anonymous blocks hold CAD-generated graphics (e.g. dimension pictures).
    blocks = [(f"Bloque {block.name}", block) for block in book.doc.blocks if not block.name.startswith("*")]
    for place, container in layouts + blocks:
        for entity in container:
            text = _dxf_entity_text(entity)
            if text:
                yield Unit(text, f"{place} · {entity.dxftype()} {entity.dxf.handle}",
                           entity.dxf.handle, entity.dxf.handle)
            for attr in getattr(entity, "attribs", ()):
                if attr.dxf.text:
                    yield Unit(attr.dxf.text, f"{place} · Bloque {entity.dxf.name} {entity.dxf.handle} · Atributo {attr.dxf.tag}",
                               entity.dxf.handle, attr.dxf.handle)


def _format(name):
    return name.rsplit(".", 1)[-1].lower()


def _units(name, table):
    _, rows, _, _, _, book = table
    kind = _format(name)
    if kind == "csv":
        return list(_csv_units(rows))
    return list({"xlsx": _xlsx_units, "docx": _docx_units, "dxf": _dxf_units}[kind](book))


def _target(entry):
    """(record, cell) of a located coverage entry, comparable with its units."""
    kind = _format(entry["file"])
    if kind == "csv":
        return entry["record"], (entry["record"], entry["column"])
    if kind == "xlsx":
        return (entry["worksheet"], entry["worksheet_row"]), (entry["worksheet"], entry["cell_reference"])
    if kind == "docx":
        return (entry["table_index"], entry["table_row"]), entry["cell_reference"]
    return entry["insert_handle"], entry["attribute_handle"]


def inspect(report, tables):
    """Inspect remaining texts of files with a resolved declared target.

    Same-record texts are searched first to make the small evidence budget
    useful. Other records can be entirely unrelated; every match is a possible
    mention only. Results locate a text and change, never expose its content.
    """
    eligible = [r for r in report["coverage"] if r["status"] in RESOLVED]
    # Every explicitly located target cell is already covered by the exact
    # closure review, even when blocked; don't double-count it as a residual.
    targets = {(r["file"], _target(r)[1]) for r in report["coverage"] if "record" in r and "column" in r}
    patterns = {r["old"]: _pattern(r["old"]) for r in eligible}
    units, uninspected = {}, []
    for name in sorted({r["file"] for r in eligible}):
        try:
            units[name] = _units(name, tables[name])
        except Exception:
            # An advisory must never block the exact review of a valid file.
            # Report the gap instead of implying that no mention exists.
            uninspected.append(name)
    examples = []
    cells = characters = observed = 0
    budget_exhausted = False
    for same_record in (True, False):
        for entry in eligible:
            name, old = entry["file"], entry["old"]
            record, _ = _target(entry)
            for unit in units.get(name, ()):
                if (unit.record == record) != same_record or (name, unit.cell) in targets:
                    continue
                if cells >= MAX_CELL_CHECKS or characters + len(unit.text) > MAX_CHARACTERS_CHECKED:
                    budget_exhausted = True
                    break
                cells += 1
                characters += len(unit.text)
                exact = unit.text == old
                if exact or patterns[old].search(unit.text) is not None:
                    observed += 1
                    if len(examples) < MAX_EXAMPLES:
                        examples.append({
                            "file": name, "canonical_id": entry["canonical_id"], "field": entry["field"],
                            "old": old, "location": unit.location[:MAX_LOCATION],
                            "same_record": same_record, "match_type": "whole_cell" if exact else "bounded_text",
                        })
            if budget_exhausted:
                break
        if budget_exhausted:
            break
    unresolved = len(report["coverage"]) - len(eligible)
    status = ("partial" if budget_exhausted or unresolved or uninspected else
              "complete" if eligible else "not_applicable")
    return {
        "schema": SCHEMA,
        "preview_sha256": report["preview_sha256"],
        "status": status,
        "eligible_targets": len(eligible),
        "unresolved_targets": unresolved,
        "inspected_files": list(units),
        "uninspected_files": uninspected,
        "cell_change_pairs_checked": cells,
        "characters_checked": characters,
        "budget_exhausted": budget_exhausted,
        "matching_cell_change_pairs_observed": observed,
        "examples_truncated": observed > len(examples),
        "examples": examples,
    }


def preview_with_advisory(files, contract, mappings):
    # Reuse the exact validated parse; no second parse and no changes to scan().
    report, tables = closure.scan(files, contract, mappings)
    # The JSON string is the exact report consumed by the approval/config flow.
    # In particular, keep float lexical representations (including DXF values).
    return {"review_json": json.dumps(report, ensure_ascii=False, allow_nan=False, separators=(",", ":")),
            "residual_literal_scan": inspect(report, tables)}
