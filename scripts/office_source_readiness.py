"""Local, explicit, read-only source packet readiness. No eligibility or approval claim."""
import argparse
from collections import Counter
import os
from pathlib import Path
import resource
import stat
import sys

from drawing_production_work_order import captured, destination, open_directory, publish, signature
from drawing_order_composer import read_file, FLAGS

ROOT = Path(__file__).resolve().parents[1]
MAX_MANIFEST = 64 * 1024
MAX_TOTAL = 32 * 1024 * 1024
MAX_FILES = 12
MAX_REPORT = 128 * 1024
MODES = {"native_register", "paper_template", "ifc_model", "pdf_issue", "other"}
NATIVE = {"csv", "xlsx", "docx", "dxf"}


def cap(e):
    return (1024 * 1024 if e["purpose"] == "native_register" else
            15 * 1024 * 1024 if e["purpose"] == "paper_template" else 16 * 1024 * 1024)


def manifest(raw, op):
    m = op.decode(raw, MAX_MANIFEST)
    op.require(op.exact(m, ("schema", "sources")) and m["schema"] == "office-source-readiness/v1"
               and isinstance(m["sources"], list) and 1 <= len(m["sources"]) <= MAX_FILES,
               "Manifest explícito inválido.")
    names = set()
    from app.core import office_format_triage as triage
    for e in m["sources"]:
        op.require(op.exact(e, ("name", "role", "purpose", "permission_declared", "locator"))
                   and isinstance(e["name"], str) and op.NAME.fullmatch(e["name"])
                   and "." in e["name"] and e["name"].casefold() not in names
                   and isinstance(e["role"], str) and op.NAME.fullmatch(e["role"])
                   and isinstance(e["purpose"], str) and e["purpose"] in MODES
                   and type(e["permission_declared"]) is bool, "Declaración de fuente inválida o duplicada.")
        names.add(e["name"].casefold())
        if e["locator"] is not None:
            fmt = e["name"].rsplit(".", 1)[1].lower()
            op.require(e["purpose"] == "native_register" and fmt in NATIVE,
                       "Localizador sólo para registro nativo.")
            triage.locator_from({"locator": e["locator"]}, fmt)
    return m


def capture_sources(directory, entries, op):
    """Capture only authorized named regular files; reject packet races, links and aggregate overflow."""
    fd = open_directory(directory, op.require)
    observations, files, states = {}, {}, {}
    try:
        for e in entries:
            name = e["name"]
            if not e["permission_declared"]:
                states[name] = ("permission_pending", "Declara autorización del titular antes de leer la fuente.", None)
                continue
            try:
                st = os.stat(name, dir_fd=fd, follow_symlinks=False)
            except FileNotFoundError:
                states[name] = ("missing_source", "Solicita el original exacto declarado.", None)
                continue
            except PermissionError:
                states[name] = ("source_unreadable", "Acceso local no disponible.", None)
                continue
            if not stat.S_ISREG(st.st_mode) or st.st_nlink != 1:
                states[name] = ("source_unreadable", "Archivo regular único requerido; no se siguen enlaces.", None)
                continue
            if not 0 < st.st_size <= cap(e):
                states[name] = ("size_blocked", "Fuente vacía o fuera del límite actual de este alcance.", st.st_size)
                continue
            observations[name] = signature(st)
        op.require(sum(s[2] for s in observations.values()) <= MAX_TOTAL, "Paquete supera 32 MiB de lectura total.")
        op.require(len({s[:2] for s in observations.values()}) == len(observations), "Fuentes ambiguas por identidad local.")
        for name, sig in observations.items():
            try:
                source_fd = os.open(name, FLAGS, dir_fd=fd)
            except PermissionError:
                states[name] = ("source_unreadable", "Acceso local no disponible.", None)
                continue
            # Pin the already-reviewed inode and metadata before reading a
            # single byte. captured() independently verifies the open inode
            # throughout its read, but cannot know our earlier packet stat.
            try:
                opened = os.fstat(source_fd)
                op.require(stat.S_ISREG(opened.st_mode) and opened.st_nlink == 1
                           and signature(opened) == sig, "Fuente cambió antes de lectura.")
            except BaseException:
                os.close(source_fd)
                raise
            data, inode = captured(source_fd, lambda: os.stat(name, dir_fd=fd, follow_symlinks=False), sig[2], op.require)
            op.require(inode == sig[:2], "Fuente cambió durante lectura.")
            files[name] = data
        for name, sig in observations.items():
            op.require(signature(os.stat(name, dir_fd=fd, follow_symlinks=False)) == sig, "Fuente cambió durante lectura.")
        current = open_directory(directory, op.require)
        try:
            a, b = os.fstat(fd), os.fstat(current)
            op.require((a.st_dev, a.st_ino) == (b.st_dev, b.st_ino), "Directorio cambió durante lectura.")
        finally:
            os.close(current)
        return files, states
    finally:
        os.close(fd)


def observe(e, raw, op):
    from app.core import cad_execution, large_specialty, office_format_triage as triage, office_titleblock as titleblock
    fmt = e["name"].rsplit(".", 1)[1].lower()
    purpose = e["purpose"]
    ident = op.ident(raw)
    result = {"identity": ident}
    def done(status, action, **extra):
        # Aggregate-only boundary. Never emit arbitrary worker-derived text,
        # even if an unexpected reply retains a matching source hash.
        if "counts" in extra:
            op.require(isinstance(extra["counts"], dict) and all(type(v) is int and 0 <= v <= 10**9 for v in extra["counts"].values()),
                       "Conteos de inventario inválidos.")
        return {**result, "status": status, "next_action": action, **extra}
    try:
        if purpose == "native_register" and fmt in NATIVE:
            sel = {} if e["locator"] is None else {"locator": e["locator"]}
            r = cad_execution.run("office_format_triage", {"name": e["name"], "selection": sel}, [raw])
            expected_locator,_=triage.locator_from(sel,fmt)
            op.require(r["schema"] == "office-format-triage/v1" and r["format"] == fmt
                       and r["source_sha256"] == ident["sha256"] and type(r["source_bytes"]) is int
                       and r["source_bytes"] == ident["bytes"] and r["read_only"] is True
                       and r["approval_inferred"] is False and r["role_inferred"] is False and r["source_modified"] is False
                       and op.canonical(r["selected_locator"]) == op.canonical(expected_locator)
                       and r["selected_mapping_sha256"] is None
                       and r["selected_mapping_check"]["status"] == "not_declared", "Inventario no coincide.")
            op.require(isinstance(r["issues"],list) and len(r["issues"]) <= len(triage.ACTIONS)
                       and all(isinstance(x,dict) and isinstance(x.get("code"),str) and x["code"] in triage.ACTIONS for x in r["issues"]),
                       "Códigos de inventario inválidos.")
            codes = [x["code"] for x in r["issues"]]
            v = r["inventory"]
            op.require(isinstance(v,dict),"Inventario no verificable.")
            # Only aggregate shape counts; do not propagate headers, values, tags, layout/worksheet names or worker text.
            counts = {}
            if fmt == "xlsx":
                sheets = v.get("worksheets", [])
                op.require(isinstance(sheets,list) and all(isinstance(s,dict) and s["state"] in ("visible","hidden","veryHidden")
                           and all(type(s[k]) is int and s[k]>=0 for k in ("formula_cells","merged_ranges","hidden_rows")) for s in sheets),
                           "Inventario de hojas no verificable.")
                counts = {"worksheets": len(sheets), "formula_cells": sum(s["formula_cells"] for s in sheets),
                          "merged_ranges": sum(s["merged_ranges"] for s in sheets), "hidden_worksheets": sum(s["state"] != "visible" for s in sheets),
                          "hidden_rows":sum(s["hidden_rows"] for s in sheets)}
                if any(counts[k] for k in ("formula_cells", "merged_ranges", "hidden_worksheets","hidden_rows")):
                    codes.append("formula_merge_or_hidden_observed")
            elif fmt == "csv":
                counts = {k: v[k] for k in ("row_records", "header_width", "ragged_rows") if k in v}
                if counts.get("ragged_rows"): codes.append("ragged_rows")
            elif fmt == "docx":
                tables=v.get("direct_tables",[])
                op.require(isinstance(tables,list) and all(isinstance(t,dict) for t in tables),"Inventario de tablas inválido.")
                counts = {"tables": len(tables)}
            else:
                layouts=v.get("layouts",[])
                op.require(isinstance(layouts,list) and all(isinstance(l,dict) and isinstance(l["insert_groups"],list)
                           and all(isinstance(g,dict) and type(g["attributed_instances"]) is int and g["attributed_instances"]>=0 for g in l["insert_groups"])
                           for l in layouts),"Inventario de layouts inválido.")
                counts = {"layouts": len(layouts),
                          "attributed_instances": sum(g["attributed_instances"] for l in layouts for g in l["insert_groups"])}
                if e["locator"] is not None and not (r.get("selected_header_or_tags") or {}).get("attributed_instances"):
                    codes.append("selected_scope_has_no_attributed_inserts")
            if e["locator"] is not None and not codes:
                header=r["selected_header_or_tags"]
                op.require(isinstance(header,dict),"Localizador declarado sin observación.")
                if fmt=="dxf":
                    op.require(isinstance(header["observed_tags"],list)
                               and type(header["attributed_instances"]) is int,"Inventario de atributos inválido.")
                    if not header["observed_tags"]:codes.append("selected_scope_has_no_usable_tags")
                else:
                    op.require(isinstance(header["cells"],list)
                               and all(type(header[k]) is int and header[k]>=0
                                       for k in ("omitted_cells","non_literal_or_empty","duplicate_labels")),
                               "Inventario de encabezado inválido.")
                    if not header["cells"] or header["non_literal_or_empty"] or header["duplicate_labels"]:
                        codes.append("header_ambiguous")
            codes = sorted(set(codes))
            pending_only = set(codes) <= {"choose_delimiter"}
            if codes and not pending_only:
                return done("manual_or_author_export_review", "Revisar diagnóstico estricto; solicitar registro literal autorizado o declarar obligación manual, sin sustituir original.", issue_codes=codes, counts=counts)
            if e["locator"] is None:
                return done("locator_pending", "Declara localizador exacto y después mapeo ID/campo/unidad; no se ha probado escritura.", issue_codes=codes, counts=counts)
            op.require(not codes and isinstance(r["selected_header_or_tags"],dict),"Localizador declarado sin observación.")
            return done("observed_shape_mapping_pending", "Declara mapeos exactos y compara valores/contrato en vista previa estricta.", issue_codes=codes, counts=counts)
        if purpose == "paper_template" and fmt == "dxf":
            r = cad_execution.run("office_titleblock_catalog", {}, [raw])
            op.require(r["source_sha256"] == ident["sha256"] and r["schema"] == titleblock.SCHEMA
                       and r["flat_schema"] == titleblock.FLAT_SCHEMA, "Inventario no coincide.")
            c = r["candidates"]; layouts = r["flat_layouts"]
            op.require(isinstance(c,list) and all(isinstance(x,dict) and type(x["candidate_flat_block"]) is bool
                       and (not x["candidate_flat_block"] or isinstance(x["field_tags"],list)) for x in c)
                       and isinstance(layouts,list) and all(isinstance(x,dict) and isinstance(x["eligible_layers"],dict)
                           and (x["paper_mm"] is None or isinstance(x["paper_mm"],list) and len(x["paper_mm"])==2
                                and all(type(v) in (int,float) and 100<=v<=2000 for v in x["paper_mm"]))
                           for x in layouts),"Catálogo de plantilla inválido.")
            counts = {"paper_layouts": len(layouts),
                      "block_candidates_with_tags": sum(x.get("candidate_flat_block") is True and bool(x.get("field_tags")) for x in c),
                      "paper_layouts_with_direct_layers_and_size": sum(bool(x["eligible_layers"]) and x["paper_mm"] is not None for x in layouts)}
            if not counts["block_candidates_with_tags"] and not counts["paper_layouts_with_direct_layers_and_size"]:
                return done("manual_or_author_export_review", "Solicita plantilla papel de CAD autorizado; no se deduce viñeta.", counts=counts)
            return done("observed_template_selection_pending", "Selecciona layout/capas/campos y confirma vista previa; falta verificar viñeta y fidelidad de trazado.", counts=counts)
        if purpose == "ifc_model" and fmt == "ifc":
            r = large_specialty.run(e["name"], raw, ident["sha256"], space_catalog=True)
            op.require(r["source"] == {"filename": e["name"], "sha256": ident["sha256"]}
                       and r["schema"] == "large-specialty-storey-spaces-catalog/v1"
                       and r["status"] == "explicit_storey_selection_review_required"
                       and r["source_step_identity_inventory_verified"] is True
                       and r["professional_approval"] is False and r["design_inferred"] is False
                       and r["whole_level_coverage_verified"] is False, "Inventario no coincide.")
            s = r["storeys"]
            op.require(isinstance(s,list) and all(isinstance(x,dict) and type(x["step_id"]) is int and x["step_id"]>0
                       and type(x["guid_unique"]) is bool and isinstance(x["terminal_storey_guard"],dict)
                       and (not x["guid_unique"] or isinstance(x["guid"],str) and large_specialty.GUID.fullmatch(x["guid"]))
                       and (x["placement_origin_m"] is None or isinstance(x["placement_origin_m"],list)
                            and len(x["placement_origin_m"])==3 and all(large_specialty.finite(v) for v in x["placement_origin_m"]))
                       for x in s) and len({x["step_id"] for x in s})==len(s),"Catálogo de niveles inválido.")
            guid_counts=Counter(x["guid"] for x in s if isinstance(x["guid"],str))
            op.require(all(not x["guid_unique"] or guid_counts[x["guid"]]==1 for x in s),"Identidad IFC de nivel duplicada.")
            n = sum(x["guid_unique"] is True and x["terminal_storey_guard"]["status"] == "unique_terminal_storey_boundary"
                    and isinstance(x["placement_origin_m"], list) and len(x["placement_origin_m"]) == 3 for x in s)
            counts = {"storeys": len(s), "selectable_storey_identities": n}
            if not n:
                return done("manual_or_author_export_review", "Solicita IFC con identidad y ubicación explícitas; no se presume cobertura.", counts=counts)
            return done("observed_ifc_scope_pending", "Declara GUID/STEP, vista/disciplinas, marco y corte; geometría/cobertura no comprobadas.", counts=counts)
        if purpose == "pdf_issue" and fmt == "pdf":
            return done("pdf_identity_review_pending", "Declara registro, revisión, página y cajas; PDF no inspeccionado en este lote.")
        if fmt == "dwg":
            return done("unsupported_format", "Conserva DWG; solicita DXF y PDF trazado desde CAD autorizado con cotejo de oficina.")
        return done("unsupported_format", "No hay adaptador para formato y propósito declarado; revisar con autor o mantener obligación manual.")
    except (ValueError, KeyError, TypeError, AttributeError, RecursionError, OSError):
        # No untrusted worker text in report.
        return done("inventory_blocked", "Inventario estricto no completado; revisar localmente el diagnóstico o solicitar exportación autorizada.")


def report(raw, directory, op):
    m = manifest(raw, op)
    files, states = capture_sources(directory, m["sources"], op)
    rows = []
    for e in m["sources"]:
        name = e["name"]
        row = {k: e[k] for k in ("name", "role", "purpose", "permission_declared")}
        row["locator_declared"] = e["locator"] is not None
        if name in states:
            status, action, size = states[name]
            row.update(status=status, next_action=action, identity=None, observed_size_without_hash=size)
        else:
            row.update(observe(e, files[name], op))
        rows.append(row)
    output = {"schema": "office-source-readiness-report/v1", "manifest": op.ident(raw),
              "sources": rows, "declared_sources": len(rows),
              "status_counts": dict(sorted(Counter(x["status"] for x in rows).items())),
              "exact_source_hashes_observed": sum(x["identity"] is not None for x in rows),
              "eligibility_denominator_assessed": False, "permission_authenticated": False,
              "mapping_verified": False, "coverage_verified": False, "professional_approval": False,
              "source_modified": False, "limitations": [
                  "Only explicit named sources and roles. No directory discovery, network or raw content export.",
                  "Shape inventory and declared permission are not a mapping, authorization, native writeability or pilot eligibility decision.",
                  "Source-count denominator is not D/E/M/P obligation coverage. Independently declare obligations, evidence and author permission.",
                  "Missing, blocked and unsupported sources remain obligations; no substitution, automated approval or scope reduction."]}
    output["report_sha256"] = op.digest(output)
    data = op.canonical(output)
    op.require(len(data) <= MAX_REPORT, "Informe fuera de límite.")
    return data


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("manifest", type=Path)
    p.add_argument("source_dir", type=Path)
    p.add_argument("--output", required=True, type=Path)
    a = p.parse_args()
    if not sys.platform.startswith("linux"):
        p.error("Operador Linux local requerido.")
    resource.setrlimit(resource.RLIMIT_AS, (3 * 1024**3, 3 * 1024**3))
    resource.setrlimit(resource.RLIMIT_CPU, (90, 90))
    os.environ["OPENBLAS_NUM_THREADS"] = "1"
    os.environ["OMP_NUM_THREADS"] = "1"
    sys.path.insert(0, str(ROOT / "backend"))
    from app.core import documentary_work_order as op
    fd = None
    try:
        fd = destination(a.output, op.require)
        data = report(read_file(a.manifest, MAX_MANIFEST, op.require), a.source_dir, op)
        publish(a.output, fd, data, op.require)
        print("Diagnóstico de fuentes local; no determina elegibilidad ni aprobación.")
        return 0
    except (ValueError, TypeError, KeyError, AttributeError, UnicodeError, OSError, RecursionError):
        p.exit(1, "Manifiesto, paquete o salida rechazado; revisa límites y rutas locales.\n")
    finally:
        if fd is not None:
            os.close(fd)


if __name__ == "__main__":
    sys.exit(main())
