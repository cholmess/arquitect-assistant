"""Deterministic closure of explicitly approved, non-engineering tabular changes.

Original tabular files are never modified. UTF-8 CSV copies retain every byte
outside approved cell tokens (including quoting, line endings, BOM, and notes).
"""
import csv
import hashlib
import io
import json
import re
import zipfile
import unicodedata
from collections import defaultdict

from app.core.release_xlsx import Workbook
from app.core.release_docx import DocxTable
from app.core.release_dxf import DxfArtifact,tag as dxf_tag

MAX_FILES = 12
MAX_BYTES = 1024 * 1024
MAX_ROWS = 5000
MAX_COLUMNS = 100
MAX_CHANGES = 100
TOKEN = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:/-]{0,127}")
FILE = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,123}\.(?:csv|xlsx|docx|dxf)", re.I)
ROLES = {"schedule", "boq", "spec_register", "native_dxf"}


def sha(data):
    return hashlib.sha256(data).hexdigest()


def digest(obj):
    return sha(json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8"))


def formula_like(v):
    """Detect spreadsheet prefixes after compatibility normalization and invisible prefixes."""
    if not isinstance(v, str):
        return False
    normalized = unicodedata.normalize("NFKC", v)
    i = 0
    while i < len(normalized) and (normalized[i].isspace() or unicodedata.category(normalized[i]) in ("Cc", "Cf")):
        i += 1
    return (i < len(normalized) and normalized[i] in "=+@-"
            and re.fullmatch(r"-?\d+(?:[.,]\d+)?", v) is None)


def safe_text(v, max_len=256):
    # Reject controls and spreadsheet formulas, including whitespace-prefixed
    # formulas. A signed numerical literal is not a formula.
    return (isinstance(v, str) and 0 < len(v) <= max_len and v.strip() == v
            and all(unicodedata.category(c) not in ("Cc", "Cf", "Cs") for c in v)
            and not formula_like(v))


def token(v):
    return isinstance(v, str) and TOKEN.fullmatch(v) is not None


def exact_keys(obj, keys):
    return isinstance(obj, dict) and set(obj) == set(keys)


def parse_csv(data, delimiter):
    """Return exact decoded cells and token offsets; retain raw UTF-8 content.

    Strictly validate CSV quoting and row width ourselves, then independently
    check against stdlib CSV. Only comma and semicolon are supported.
    """
    if delimiter not in (",", ";") or not data or len(data) > MAX_BYTES:
        raise ValueError("CSV vacío, tamaño o separador no admitido.")
    text = data.decode("utf-8")
    start = 1 if text.startswith("\ufeff") else 0
    rows, spans, row, cells = [], [], [], []
    i = start
    if i == len(text):
        raise ValueError("CSV sin contenido.")
    while i < len(text):
        a = i
        if text[i] == '"':
            i += 1
            value = []
            while i < len(text):
                if text[i] != '"':
                    value.append(text[i]); i += 1
                elif i + 1 < len(text) and text[i + 1] == '"':
                    value.append('"'); i += 2
                else:
                    i += 1
                    break
            else:
                raise ValueError("Comilla CSV sin cierre.")
            v = "".join(value)
            if i < len(text) and text[i] not in (delimiter, "\r", "\n"):
                raise ValueError("Texto después de comilla CSV.")
        else:
            while i < len(text) and text[i] not in (delimiter, "\r", "\n"):
                if text[i] == '"':
                    raise ValueError("Comilla CSV fuera de campo.")
                i += 1
            v = text[a:i]
        if "\0" in v or len(v) > MAX_BYTES:
            raise ValueError("Campo CSV inválido.")
        row.append(v); cells.append((a, i))
        if len(row) > MAX_COLUMNS:
            raise ValueError("Demasiadas columnas.")
        if i < len(text) and text[i] == delimiter:
            i += 1
            if i == len(text):
                row.append(""); cells.append((i, i))
            else:
                continue
        elif i < len(text):
            if text[i] == "\r" and i + 1 < len(text) and text[i + 1] == "\n":
                i += 2
            else:
                i += 1
        rows.append(row); spans.append(cells)
        row, cells = [], []
        if len(rows) > MAX_ROWS + 1:
            raise ValueError("Demasiadas filas.")
    independent = list(csv.reader(io.StringIO(text[start:], newline=""), delimiter=delimiter, strict=True))
    if rows != independent or not rows or not rows[0] or any(len(r) != len(rows[0]) for r in rows):
        raise ValueError("CSV ambiguo o filas de ancho desigual.")
    headers = rows[0]
    if any(not safe_text(h) for h in headers) or len({h.casefold() for h in headers}) != len(headers):
        raise ValueError("Encabezados CSV vacíos o duplicados.")
    return text, rows, spans


def validate(files, contract, mappings):
    if not 1 <= len(files) <= MAX_FILES or any(len(b) > MAX_BYTES for _, b in files):
        raise ValueError("Cantidad o tamaño de archivos excedido.")
    names = [n for n, _ in files]
    if (not all(isinstance(n, str) and FILE.fullmatch(n) for n in names)
            or len({n.casefold() for n in names}) != len(names)
            or not isinstance(mappings, dict) or set(mappings) != set(names)):
        raise ValueError("Nombres CSV/XLSX/DOCX/DXF simples y únicos; declara un esquema por archivo.")
    if (not exact_keys(contract, ("approved", "approved_by", "approval_ref", "changes"))
            or contract["approved"] is not True or not safe_text(contract["approved_by"])
            or not safe_text(contract["approval_ref"])):
        raise ValueError("Se requiere autorización explícitamente declarada del cambio y su alcance.")
    changes = contract["changes"]
    if not isinstance(changes, list) or not 1 <= len(changes) <= MAX_CHANGES:
        raise ValueError("Se requieren 1–100 cambios explícitos.")
    seen = set()
    for c in changes:
        if not exact_keys(c, ("id", "field", "old", "new", "unit", "required_roles")):
            raise ValueError("Contrato de cambio inválido.")
        roles = c["required_roles"]
        if (not token(c["id"]) or not token(c["field"]) or not safe_text(c["old"])
                or not safe_text(c["new"]) or c["old"] == c["new"]
                or not safe_text(c["unit"]) or not isinstance(roles, list)
                or not roles or not all(isinstance(r, str) and r in ROLES for r in roles)
                or len(set(roles)) != len(roles)):
            raise ValueError("ID, campo, valor, unidad o roles requeridos inválidos.")
        key = (c["id"], c["field"])
        if key in seen:
            raise ValueError("Más de un cambio para la misma celda canónica.")
        seen.add(key)
    byrole = {}
    for name, m in mappings.items():
        dxf = name.lower().endswith(".dxf")
        xlsx = name.lower().endswith(".xlsx")
        docx = name.lower().endswith(".docx")
        keys = (("role", "layout", "block", "id_tag", "fields", "aliases") if dxf else
                ("role", "worksheet", "header_row", "id_column", "fields", "aliases") if xlsx else
                ("role", "table_index", "header_row", "id_column", "fields", "aliases") if docx else
                ("role", "delimiter", "id_column", "fields", "aliases"))
        if (not exact_keys(m, keys)
                or not isinstance(m["role"], str) or m["role"] not in ROLES
                or m["role"] in byrole
                or (m["role"]=="native_dxf") != dxf
                or (dxf and (not safe_text(m["layout"],64) or not safe_text(m["block"],64) or not dxf_tag(m["id_tag"])))
                or (xlsx and (not safe_text(m["worksheet"], 31) or type(m["header_row"]) is not int
                              or not 1 <= m["header_row"] <= MAX_ROWS))
                or (docx and (type(m["table_index"]) is not int or not 1 <= m["table_index"] <= 100
                              or type(m["header_row"]) is not int or not 1 <= m["header_row"] <= MAX_ROWS))
                or (not dxf and not xlsx and not docx and m["delimiter"] not in (",", ";"))
                or (not dxf and not safe_text(m["id_column"])) or not isinstance(m["fields"], dict)
                or not m["fields"] or len(m["fields"]) > MAX_COLUMNS
                or not isinstance(m["aliases"], dict) or len(m["aliases"]) > MAX_ROWS):
            raise ValueError("Esquema inválido o más de un archivo para el mismo rol.")
        byrole[m["role"]] = name
        if not all(token(k) and token(v) for k, v in m["aliases"].items()):
            raise ValueError("Alias inválidos.")
        if dxf:
            value_tags,unit_tags=set(),set()
            for field,b in m["fields"].items():
                if (not token(field) or not isinstance(b,dict) or set(b) not in ({"attribute_tag","fixed_unit"},{"attribute_tag","unit_tag"})
                        or not dxf_tag(b["attribute_tag"]) or ("unit_tag" in b and not dxf_tag(b["unit_tag"]))
                        or ("fixed_unit" in b and not safe_text(b["fixed_unit"]))):
                    raise ValueError("Vinculación de atributo DXF inválida.")
                t=b["attribute_tag"].casefold()
                if t in value_tags:raise ValueError("Más de un campo usa el mismo ATTRIB.")
                value_tags.add(t)
                if "unit_tag" in b:unit_tags.add(b["unit_tag"].casefold())
            if m["id_tag"].casefold() in value_tags|unit_tags or value_tags&unit_tags:
                raise ValueError("ID, valor y unidad deben usar ATTRIB independientes.")
            continue
        value_cols, unit_cols = set(), set()
        for field, binding in m["fields"].items():
            if (not token(field) or not isinstance(binding, dict)
                    or set(binding) not in ({"value_column", "unit_column"}, {"value_column", "fixed_unit"})
                    or not safe_text(binding["value_column"])
                    or not safe_text(binding.get("unit_column", binding.get("fixed_unit")))):
                raise ValueError("Esquema de campo inválido.")
            value = binding["value_column"]
            if value in value_cols:
                raise ValueError("Más de un campo canónico usa la misma columna de valor.")
            value_cols.add(value)
            if "unit_column" in binding:
                unit_cols.add(binding["unit_column"])
        if m["id_column"] in value_cols | unit_cols or value_cols & unit_cols:
            raise ValueError("ID/unidad/valor deben ser columnas independientes.")
    return byrole


def scan(files, contract, mappings, *, require_distinct_sources=True):
    byrole = validate(files, contract, mappings)
    sources, tables, blockers, coverage, proposals, warnings = {}, {}, [], [], [], []
    contract_sha = digest(contract)
    all_ids = {c["id"] for c in contract["changes"]}
    source_hashes = defaultdict(list)
    for name, data in sorted(files):
        mapping = mappings[name]
        source_hashes[sha(data)].append(name)
        aliases = mapping["aliases"]
        canonical = all_ids | set(aliases)
        owners = defaultdict(list)
        for identity in sorted(canonical):
            owners[aliases.get(identity, identity)].append(identity)
        for local, identities in sorted(owners.items()):
            if len(identities) > 1 or (local in canonical and identities != [local]):
                blockers.append({"file": name, "reason": "alias_collision", "local_id": local,
                                 "canonical_ids": identities})
        sources[name] = {"sha256": sha(data), "mapping_sha256": digest(mapping), "role": mapping["role"]}
        try:
            book = None
            if name.lower().endswith(".dxf"):
                book=DxfArtifact(data,mapping)
                sources[name].update(format="dxf",layout=book.layout.name,block=book.definition.name,
                                     matching_blocks_outside_layout=book.outside_scope)
                tables[name]=("",[],[],{},book.ids,book)
                continue
            if name.lower().endswith(".xlsx"):
                book = Workbook(data, mapping["worksheet"], mapping["header_row"])
                text, rows, spans = "", book.rows, []
                if any(not safe_text(h) for h in rows[0]) or len({h.casefold() for h in rows[0]}) != len(rows[0]):
                    raise ValueError("Encabezados XLSX vacíos o duplicados.")
                sources[name].update(format="xlsx", worksheet=book.worksheet, header_row=book.header_row)
                if book.formulas:
                    blockers.append({"file": name, "reason": "xlsx_formula_workbook_read_only",
                                     "detail": "Hay fórmulas, protecciones, validaciones o estructuras con dependencias no resueltas en el libro. Los cambios escalares son instrucciones, no una copia modificable."})
            elif name.lower().endswith(".docx"):
                book = DocxTable(data, mapping["table_index"], mapping["header_row"])
                text, rows, spans = "", book.rows, []
                if any(not safe_text(h) for h in rows[0]) or len({h.casefold() for h in rows[0]}) != len(rows[0]):
                    raise ValueError("Encabezados DOCX vacíos o duplicados.")
                sources[name].update(format="docx", table_index=book.table_index, header_row=book.header_row)
                if book.read_only_reasons:
                    blockers.append({"file": name, "reason": "docx_document_read_only",
                                     "detail": "Campos, revisiones o protecciones Word no modificables: " + ", ".join(sorted(book.read_only_reasons))})
            else:
                text, rows, spans = parse_csv(data, mapping["delimiter"])
            columns = {h: i for i, h in enumerate(rows[0])}
            needed = {mapping["id_column"]}
            for b in mapping["fields"].values():
                needed.add(b["value_column"])
                if "unit_column" in b:
                    needed.add(b["unit_column"])
            if needed - set(columns):
                raise ValueError("Faltan columnas declaradas: " + ", ".join(sorted(needed - set(columns))))
            ids = defaultdict(list)
            for i, row in enumerate(rows[1:], 1):
                id_col = columns[mapping["id_column"]]
                if book:
                    identity = book.cell(i, id_col)
                    if (identity.kind != "blank" and not identity.writable) or identity.reason == "merged_cell":
                        raise ValueError("ID tabular ambiguo en " + identity.ref)
                ids[row[id_col]].append(i)
            tables[name] = (text, rows, spans, columns, ids, book)
            unsafe = [(i + 1, rows[0][j]) for i, row in enumerate(rows[1:], 1)
                      for j, value in enumerate(row) if formula_like(value)]
            if unsafe:
                warnings.append({"file": name, "reason": "original_spreadsheet_formula_like_cells",
                                 "count": len(unsafe), "examples": [{"record": i, "column": col} for i, col in unsafe[:20]]})
        except (ValueError, UnicodeError, csv.Error) as exc:
            blockers.append({"file": name, "reason": ("invalid_dxf_or_schema" if name.lower().endswith(".dxf") else
                              "invalid_xlsx_or_schema" if name.lower().endswith(".xlsx") else
                              "invalid_docx_or_schema" if name.lower().endswith(".docx") else "invalid_csv_or_schema"), "detail": str(exc)})
    for source_hash, names in sorted(source_hashes.items()):
        if require_distinct_sources and len(names) > 1:
            blockers.append({"reason": "identical_source_artifacts", "files": names, "sha256": source_hash})
    def add(entry, status, detail=None):
        item = {**entry, "status": status}
        if detail:
            item.update(detail)
        coverage.append(item)
        if status not in ("proposed", "already_current"):
            blockers.append({**item, "reason": status})
    for c in sorted(contract["changes"], key=lambda x: (x["id"], x["field"])):
        for role in sorted(c["required_roles"]):
            entry = {"canonical_id": c["id"], "field": c["field"], "role": role,
                     "old": c["old"], "new": c["new"], "unit": c["unit"]}
            name = byrole.get(role)
            if not name:
                add(entry, "missing_artifact"); continue
            entry.update(file=name, **sources[name])
            mapping = mappings[name]
            if name not in tables:
                add(entry, "invalid_artifact"); continue
            text, rows, spans, columns, ids, book = tables[name]
            binding = mapping["fields"].get(c["field"])
            if not binding:
                add(entry, "missing_field_mapping"); continue
            aliases = mapping["aliases"]
            local = aliases.get(c["id"], c["id"])
            entry["local_id"] = local
            # Explicit aliases may not collapse any declared identities, even
            # if the alias belongs to an ID unchanged in this contract.
            owners = [x for x in all_ids | set(aliases) if aliases.get(x, x) == local]
            if len(owners) != 1:
                add(entry, "alias_collision"); continue
            # If both original and alias are present the data is ambiguous.
            matching = ids.get(local, [])
            if local != c["id"] and ids.get(c["id"]):
                add(entry, "alias_and_original_present"); continue
            if not matching:
                add(entry, "missing_id"); continue
            if len(matching) != 1:
                add(entry, "duplicate_id", {"records": [i[0].dxf.handle for i in matching] if isinstance(book,DxfArtifact) else [i + 1 for i in matching]}); continue
            if isinstance(book,DxfArtifact):
                try:entry.update(book.cell(local,binding))
                except ValueError as exc:
                    add(entry,"dxf_unsupported_attribute",{"detail":str(exc)});continue
                unit,observed=entry["observed_unit"],entry["observed"]
                if unit!=c["unit"]:add(entry,"unit_mismatch");continue
                if observed==c["new"]:add(entry,"already_current");continue
                if observed!=c["old"]:add(entry,"conflicting_value");continue
                reason=book.edit_reason(binding,c["new"])
                if reason:add(entry,"dxf_read_only_instruction",{"cell_reason":reason});continue
                p={**entry,"contract_sha256":contract_sha};p["proposal_id"]=digest(p);proposals.append(p)
                add(entry,"proposed",{"proposal_id":p["proposal_id"]});continue
            i = matching[0]
            j = columns[binding["value_column"]]
            observed = rows[i][j]
            unit = (rows[i][columns[binding["unit_column"]]]
                    if "unit_column" in binding else binding["fixed_unit"])
            entry.update(record=i + 1, column=binding["value_column"], observed=observed,
                         observed_unit=unit, unit_source=binding.get("unit_column", "declared_fixed_unit"))
            if isinstance(book, DocxTable):
                target = book.cell(i, j)
                entry.update(table_index=book.table_index, table_row=book.header_row + i,
                             cell_column=j + 1, cell_reference=target.ref, value_kind=target.kind)
                if "unit_column" in binding:
                    unit_cell = book.cell(i, columns[binding["unit_column"]])
                    if not unit_cell.writable:
                        add(entry, "docx_ambiguous_unit_cell", {"cell_reason": unit_cell.reason, "unit_cell_reference": unit_cell.ref}); continue
                if not target.writable:
                    if target.manual_safe and observed == c["old"] and unit == c["unit"]:
                        add(entry, "docx_read_only_instruction", {"cell_reason": target.reason})
                    else:
                        add(entry, "docx_ambiguous_target_cell", {"cell_reason": target.reason})
                    continue
            elif book:
                target = book.cell(i, j)
                entry.update(worksheet=book.worksheet, worksheet_row=book.header_row + i,
                             cell_reference=target.ref, value_kind=target.kind)
                if "unit_column" in binding:
                    unit_cell = book.cell(i, columns[binding["unit_column"]])
                    if not unit_cell.writable:
                        add(entry, "xlsx_ambiguous_unit_cell", {"cell_reason": unit_cell.reason, "unit_cell_reference": unit_cell.ref}); continue
                if not target.writable:
                    add(entry, "xlsx_ambiguous_target_cell", {"cell_reason": target.reason}); continue
            if unit != c["unit"]:
                add(entry, "unit_mismatch"); continue
            if observed == c["new"]:
                add(entry, "already_current"); continue
            if observed != c["old"]:
                add(entry, "conflicting_value"); continue
            if isinstance(book, DocxTable):
                reason = book.edit_reason(i, j, c["new"])
                if reason:
                    add(entry, "docx_read_only_instruction", {"cell_reason": reason})
                    continue
            elif book:
                reason = book.edit_reason(i, j, c["new"])
                if reason or book.formulas:
                    add(entry, "xlsx_read_only_instruction", {"cell_reason": reason or "formula_workbook"})
                    continue
            p = {**entry, "contract_sha256": contract_sha}
            p["proposal_id"] = digest(p)
            proposals.append(p)
            add(entry, "proposed", {"proposal_id": p["proposal_id"]})
    # Protect against different change entries aliasing an actual physical cell.
    targets = [(p["file"], p["record"], p["column"]) for p in proposals]
    if len(set(targets)) != len(targets):
        blockers.append({"reason": "duplicate_target_cell"})
    report = {"status": "blocked" if blockers else "review_required", "contract_sha256": contract_sha,
              "sources": sources, "proposals": proposals, "blockers": blockers, "coverage": coverage, "warnings": warnings,
              "approval": {"declared_by": contract["approved_by"], "reference": contract["approval_ref"],
                           "identity_verified": False},
              "limitations": ["CSV UTF-8, bounded XLSX scalar cells, and DOCX direct table scalar text only; one artifact per role. Non-verifiable workbook/document features are read-only; no free-text inference, CAD/BIM geometry or calculations.",
                              "Exact user-declared IDs/aliases, roles, units and field mappings only. No unit conversion.",
                              "Receipt is documentary closure within this declared scope; not engineering approval."]}
    if any(n.lower().endswith(".dxf") for n,_ in files):
        report["limitations"].append("DXF nativo: solo ATTRIB literal visible por flags y capa, bloque/layout/ID/tag explícitos, sin alterar geometría ni el ID estable; sin verificación de ajuste visual, viewport, CTB, PDF o aprobación. El conteo fuera del layout sólo incluye INSERT de primer nivel, no es búsqueda exhaustiva. La copia original DXF se incluye en sources/ para prueba independiente de bytes.")
    report["preview_sha256"] = digest(report)
    return report, tables


def preview(files, contract, mappings):
    return scan(files, contract, mappings)[0]


def replacement(value, delimiter, old_token):
    # Preserve quoting style when it is legal. Only requested cell changes.
    if old_token.startswith('"') or any(c in value for c in (delimiter, '"', "\r", "\n")):
        return '"' + value.replace('"', '""') + '"'
    return value


def export(files, contract, mappings, confirmation):
    report, tables = scan(files, contract, mappings)
    if report["blockers"]:
        raise ValueError("Emisión bloqueada: resuelve todas las inconsistencias antes de exportar.")
    expected_ids = [p["proposal_id"] for p in report["proposals"]]
    if (not exact_keys(confirmation, ("preview_sha256", "approved_proposal_ids"))
            or confirmation["preview_sha256"] != report["preview_sha256"]
            or not isinstance(confirmation["approved_proposal_ids"], list)
            or not all(isinstance(x, str) for x in confirmation["approved_proposal_ids"])
            or sorted(expected_ids) != sorted(confirmation["approved_proposal_ids"])):
        raise ValueError("Confirma la revisión exacta y todas sus propuestas para cerrar la emisión.")
    outputs = {}
    for name, data in sorted(files):
        text, rows, spans, columns, _, book = tables[name]
        selected = [p for p in report["proposals"] if p["file"] == name]
        if isinstance(book,DxfArtifact):
            outputs[name]=book.patch(selected) if selected else data
            continue
        expected = [r.copy() for r in rows]
        edits = []
        for p in selected:
            i, j = p["record"] - 1, columns[p["column"]]
            expected[i][j] = p["new"]
            if book:
                edits.append((i, j, p["new"]))
            else:
                a, b = spans[i][j]
                edits.append((a, b, replacement(p["new"], mappings[name]["delimiter"], text[a:b])))
        if book:
            output = book.patch(edits) if edits else data
            reread = (DocxTable(output, book.table_index, book.header_row) if isinstance(book, DocxTable) else
                      Workbook(output, book.worksheet, book.header_row))
            if reread.rows != expected:
                raise ValueError("La relectura nativa no confirma la conservación de las celdas.")
            outputs[name] = output
            continue
        out = text
        for a, b, v in sorted(edits, reverse=True):
            out = out[:a] + v + out[b:]
        output = out.encode("utf-8")
        _, checked, _ = parse_csv(output, mappings[name]["delimiter"])
        if checked != expected:
            raise ValueError("La relectura no confirma la conservación de las celdas.")
        outputs[name] = output
    # Re-run the complete closure scan against emitted copies, never just a
    # successful write. All declared entries must now be current.
    verified = scan(list(outputs.items()), contract, mappings, require_distinct_sources=False)[0]
    if verified["blockers"] or verified["proposals"]:
        raise ValueError("La relectura no confirma el cierre de todas las dependencias.")
    native_sources={name:{"sha256":sha(blob),"bytes":len(blob),"path":"sources/"+name} for name,blob in files if name.lower().endswith(".dxf")}
    receipt = {"status": "verified_declared_mixed_closure" if native_sources else "verified_declared_tabular_closure",
               "preview": report, "confirmation": confirmation, "contract": contract,
               "mappings": mappings,
               "outputs": {name: {"sha256": sha(blob), "bytes": len(blob)} for name, blob in outputs.items()},
               "verification": verified}
    if native_sources:receipt["native_dxf_sources"]=native_sources
    receipt["receipt_sha256"] = digest(receipt)
    z = io.BytesIO()
    with zipfile.ZipFile(z, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, data in outputs.items():
            archive.writestr("copies/" + name, data)
        for name,data in files:
            if name in native_sources:archive.writestr("sources/"+name,data)
        archive.writestr("closure-evidence.json", json.dumps(receipt, ensure_ascii=False, indent=2))
    return z.getvalue()
