"""Source-bound, flat paper-space DXF title-block reuse.

A new drawing is reconstructed from an explicit, bounded subset rather than
importing the original block/resources. Never transfers prior field values,
signatures, XREFs, images, dynamic blocks, plot drivers or source drawing bytes.
"""
import collections
import io
import json
import math
import re
import zipfile

import ezdxf
from app.core.cad_base import read_document
from app.core.cad_revision import sha, proposal_id

SCHEMA = "office-native-titleblock/v1"
FLAT_SCHEMA = "office-native-titleblock-flat/v1"
COMBINED_SCHEMA = "office-native-titleblock-combined/v1"
MAX_CANDIDATES = 300
MAX_ENTITIES = 1500
MAX_VERTICES = 10000
MAX_FIELDS = 48
SUPPORTED = {"LINE", "LWPOLYLINE", "CIRCLE", "ARC", "TEXT", "ATTDEF"}
ROLES = {
    "project_code", "project_title", "office", "sheet_id", "title",
    "revision", "date", "prepared_by", "discipline", "level", "scale", "purpose",
}
TAG = re.compile(r"^[A-Za-z0-9_.-]{1,64}$")
HANDLE = re.compile(r"^[0-9A-Fa-f]{1,16}$")
APPROVAL = re.compile(r"(?:firm[aa]|signatur|signed|aprob|approv|certific|timbre|sello|seal|revisad[oa]|reviewed|checked|verificad[oa]|verified|autorizad[oa]|authorized|vistobueno|visto[ _-]+bueno|(?<![A-Za-z0-9])v[º°o.]?\s*b[º°o.]?(?![A-Za-z0-9]))", re.I)
LIMITATIONS = [
    "Un INSERT plano o entidades de papel seleccionadas explícitamente en layout milimétrico 1:1, sin márgenes/desplazamiento ni rotación; no se importa el dibujo fuente ni sus configuraciones de impresión.",
    "Subset nativo: líneas, polilíneas rectas sin ancho, círculos, arcos, TEXT y ATTDEF seleccionados. Solo estilo Standard/txt, o sustitución de fuente explícitamente confirmada para entidades planas; sin MTEXT, HATCH, logos raster, XREF, bloques anidados o dinámicos.",
    "Los valores de atributos/campos fuente nunca se trasladan; se construyen atributos editables exclusivamente de las vinculaciones declaradas. XDATA de entidades planas solo se descarta con confirmación explícita, sin transportar datos ocultos.",
    "Fidelidad de coordenadas del subset y relectura verificadas; no se verifica ajuste de texto en celdas, apariencia, fuentes/CTB, impresión CAD, DWG, normativa o firma profesional.",
    "El usuario debe confirmar que la geometría es papelería neutra autorizada y revisar visualmente la salida en su CAD. No contiene firmas ni aprobación generada.",
]
LINEWEIGHTS = {0, 5, 9, 13, 15, 18, 20, 25, 30, 35, 40, 50, 53, 60, 70, 80, 90,
               100, 106, 120, 140, 158, 200, 211}


def _fail(message):
    raise ValueError(message)


def _num(v, low=-1e5, high=1e5):
    if isinstance(v, bool) or not isinstance(v, (float, int)) or not math.isfinite(v) or not low <= v <= high:
        _fail("Valor geométrico de viñeta fuera de límite.")
    return round(float(v), 9)


def _point(v):
    if len(v) not in (2, 3) or len(v) == 3 and (not math.isfinite(float(v[2])) or abs(float(v[2])) > 1e-8):
        _fail("Solo geometría de viñeta plana en coordenadas XY.")
    return [_num(v[0]), _num(v[1])]


def _plain_text(value, maxlen=160):
    if (not isinstance(value, str) or not value or len(value)>maxlen or not value.isprintable()
            or value != value.strip() or any(x in value for x in ("%<", "%%", "\\"))):
        _fail("Texto de viñeta inválido o con formato no soportado.")
    try:
        value.encode("cp1252")
    except UnicodeError as exc:
        raise ValueError("Texto de viñeta fuera del alfabeto documental.") from exc
    return value


def _no_extras(entity, allow_source_xdata=False):
    if (not allow_source_xdata and getattr(entity,"xdata",None)) or any(getattr(entity, k, None) for k in ("appdata", "reactors", "extension_dict", "proxy_graphic")):
        _fail("Entidad del bloque con datos extendidos, reactores o geometría proxy; no se copia.")
    d = entity.dxf
    if d.hasattr("extrusion") and not d.extrusion.isclose((0, 0, 1)):
        _fail("Viñeta no plana en WCS.")
    if (d.hasattr("thickness") and d.thickness) or (d.hasattr("invisible") and d.invisible) or d.hasattr("transparency"):
        _fail("Entidad con espesor, invisibilidad o transparencia no soportada.")


def _layer(doc, name):
    try:
        layer = doc.layers.get(name)
    except Exception as exc:
        raise ValueError("Capa de la viñeta no localizada.") from exc
    if layer.is_off() or layer.is_frozen() or not layer.dxf.plot or layer.transparency != 0:
        _fail("La viñeta contiene capas no imprimibles, ocultas o transparentes.")
    return layer


def _appearance(doc, entity, insert=None):
    """Resolve layer-0/BYBLOCK inheritance without transporting CAD resources."""
    d = entity.dxf
    layer = _layer(doc, insert.dxf.layer if insert is not None and d.layer == "0" else d.layer)
    color = d.get("color", 256)
    true = d.get("true_color", None)
    ltype = d.get("linetype", "BYLAYER")
    lw = d.get("lineweight", -1)
    if insert is not None:
        parent = _appearance(doc, insert)
        if color == 0:
            color = parent["color"]
            true = parent.get("true_color") if true is None else true
        if str(ltype).upper() == "BYBLOCK":
            ltype = "CONTINUOUS"
        if lw == -2:
            lw = parent["lineweight"]
    if color in (0, 256):
        color = abs(layer.dxf.color)
        true = layer.dxf.get("true_color", None) if true is None else true
    if str(ltype).upper() in ("BYLAYER", "BYBLOCK"):
        ltype = layer.dxf.linetype
    if str(ltype).upper() != "CONTINUOUS":
        _fail("Linetype no continuo: se requiere revisar la viñeta en CAD nativo.")
    if lw in (-1, -2):
        lw = layer.dxf.lineweight
    if lw == -3:
        lw = doc.header.get("$LWDEFAULT", 25)
    if not 1 <= color <= 255 or lw not in LINEWEIGHTS or true is not None and not 0 <= true <= 0xFFFFFF:
        _fail("Propiedad de impresión de viñeta no soportada.")
    attrs = {"color": color, "lineweight": lw}
    if true is not None:
        attrs["true_color"] = true
    return attrs


def _text_geometry(doc, d, entity, allow_font_substitution=False):
    if getattr(entity, "has_embedded_mtext_entity", False):
        _fail("Atributo MTEXT incorporado no soportado.")
    s = doc.styles.get(d.style).dxf
    standard = d.style.casefold()=="standard" and str(s.font).lower() in ("txt", "txt.shx", "")
    if not standard and not allow_font_substitution:
        _fail("Viñeta con estilo de texto no Standard/txt.")
    if (s.bigfont or s.height or s.flags or s.generation_flags or s.oblique or s.width != 1.0
            or not standard and (len(str(s.font))>128 or any(c in str(s.font) for c in ("/","\\",":")))):
        _fail("Estilo de texto modificado o fuente no soportada.")
    if d.get("text_generation_flag", 0) != 0 or d.get("halign", 0) not in (0, 1, 2) or d.get("valign", 0) not in (0, 1, 2, 3):
        _fail("Alineamiento/mirroring de texto no soportado.")
    rec = {"insert": _point(d.insert), "height": _num(d.height, 0.2, 30),
           "rotation": _num(d.rotation, -360, 360), "width": _num(d.width, .1, 10),
           "oblique": _num(d.oblique, -80, 80), "halign": int(d.halign), "valign": int(d.valign)}
    if d.halign or d.valign:
        if not d.hasattr("align_point"):
            _fail("Texto alineado sin punto de alineamiento.")
        rec["align_point"] = _point(d.align_point)
    if entity.dxftype() == "ATTDEF" and d.flags:
        _fail("ATTDEF constante, invisible o especial no soportado.")
    return rec


def _record(doc, e, insert, allow_font_substitution=False, allow_source_xdata=False):
    _no_extras(e,allow_source_xdata)
    kind = e.dxftype()
    d = e.dxf
    rec = {"kind":kind, "style": _appearance(doc, e, insert)}
    if kind == "LINE":
        rec.update(start=_point(d.start), end=_point(d.end))
        if rec["start"] == rec["end"]:
            _fail("Línea de viñeta degenerada.")
    elif kind == "LWPOLYLINE":
        if e.has_width or not math.isfinite(float(d.elevation)) or abs(float(d.elevation)) > 1e-8:
            _fail("Polilínea con ancho/elevación no soportada.")
        points = list(e.get_points("xyb"))
        if not 2 <= len(points) <= MAX_VERTICES or any(not math.isfinite(float(p[2])) or abs(float(p[2])) > 1e-10 for p in points):
            _fail("Polilínea curva o compleja no soportada.")
        rec.update(points=[_point(p[:2]) for p in points], closed=bool(e.closed))
    elif kind in {"CIRCLE","ARC"}:
        rec.update(center=_point(d.center), radius=_num(d.radius, 1e-6, 1e4))
        if kind == "ARC":
            rec.update(start_angle=_num(d.start_angle, -360, 360), end_angle=_num(d.end_angle, -360, 360))
            if math.isclose((rec["end_angle"]-rec["start_angle"])%360,0,abs_tol=1e-8):
                _fail("Arco de apertura nula o vuelta completa ambiguo; usa CIRCLE.")
    elif kind in {"TEXT","ATTDEF"}:
        rec.update(_text_geometry(doc,d,e,allow_font_substitution))
        if kind == "TEXT":
            v = _plain_text(d.text)
            if APPROVAL.search(v):
                _fail("Etiqueta de aprobación/firma no autorizada para papelería neutra.")
            rec["text"] = v
        else:
            if not TAG.fullmatch(d.tag):
                _fail("Etiqueta ATTDEF fuera de límite.")
            rec["tag"] = d.tag
    else:
        _fail("Viñeta con objeto no soportado: " + kind)
    return rec


def _paper(layout):
    p = layout.dxf_layout.dxf
    if (p.plot_paper_units != 1 or p.plot_rotation != 0 or p.scale_numerator != 1
            or p.scale_denominator != 1 or p.plot_type != 5 or p.plot_layout_flags & (4|8)
            or p.plot_layout_flags & 16 and p.standard_scale_type != 16
            or not math.isclose(p.unit_factor,1,abs_tol=1e-9)
            or not math.isclose(float(p.plot_origin_x_offset),0,abs_tol=1e-8)
            or not math.isclose(float(p.plot_origin_y_offset),0,abs_tol=1e-8)):
        _fail("Se requiere layout explícito de papel mm, escala nominal 1:1 y origen sin desplazamiento.")
    wh = [_num(p.paper_width,100,2000),_num(p.paper_height,100,2000)]
    # Paper coordinates exposed by the UI are full-paper millimetres. A
    # nonzero printable margin shifts the physical plot origin even with a
    # nominal 1:1 scale. Do not silently translate a source or destination.
    if (any(not math.isclose(float(p.get(k,0)),0,abs_tol=1e-8) for k in ("left_margin","bottom_margin","right_margin","top_margin","paper_image_origin_x","paper_image_origin_y"))
            or not p.limmin.isclose((0,0,0)) or not p.limmax.isclose((*wh,0))
            or not math.isclose(float(p.elevation),0,abs_tol=1e-8) or not p.ucs_origin.isclose((0,0,0))
            or not p.ucs_xaxis.isclose((1,0,0)) or not p.ucs_yaxis.isclose((0,1,0))):
        _fail("Se requiere papel sin márgenes/desplazamiento y origen WCS de página verificable.")
    return wh


def _flat_block(doc, ins):
    _no_extras(ins)
    if (ins.mcount != 1 or any(not math.isclose(float(ins.dxf.get(k,1)),1,abs_tol=1e-9) for k in ("xscale","yscale","zscale"))
            or not math.isclose(float(ins.dxf.rotation),0,abs_tol=1e-9) or ins.dxf.name.startswith("*")):
        _fail("INSERT de viñeta debe ser único, no dinámico, a escala unitaria y sin rotación.")
    try:
        block = doc.blocks.get(ins.dxf.name)
    except Exception as exc:
        raise ValueError("Definición de viñeta ausente.") from exc
    _no_extras(block.block)
    if block.block.dxf.flags & ~2 or block.block.dxf.get("xref_path","") or len(block) > MAX_ENTITIES:
        _fail("Bloque externo, anónimo o complejo no soportado.")
    if block.block_record.extension_dict or block.block_record.xdata or block.block_record.reactors:
        _fail("Registro de bloque extendido/dinámico no soportado.")
    return block


def catalog(blob):
    doc=read_document(blob); out=[];flat=[]
    for layout in doc.layouts:
        if layout.name.casefold() == "model":
            continue
        types=collections.Counter(e.dxftype() for e in layout)
        try:wh=_paper(layout)
        except ValueError:wh=None
        layers=collections.Counter(e.dxf.layer for e in layout if e.dxftype() in SUPPORTED-{"ATTDEF"})
        flat.append({"layout":layout.name,"paper_mm":wh,"types":dict(types),"eligible_layers":dict(layers)})
        for ins in layout.query("INSERT"):
            if len(out)>=MAX_CANDIDATES:
                _fail("Demasiados INSERT de layout; separa la plantilla en un archivo de oficina.")
            try:
                block=doc.blocks.get(ins.dxf.name)
                types=collections.Counter(e.dxftype() for e in block)
                tags=[{"handle":e.dxf.handle,"tag":e.dxf.tag} for e in block.query("ATTDEF")][:MAX_FIELDS+1]
                labels=[{"handle":e.dxf.handle,"text":e.dxf.text[:160]} for e in block.query("TEXT")][:MAX_ENTITIES]
                eligible=True;reason=None
                try:
                    _paper(layout);_flat_block(doc,ins)
                    if set(types)-SUPPORTED:
                        _fail("Contiene tipos no soportados: "+", ".join(sorted(set(types)-SUPPORTED)))
                except ValueError as exc:
                    eligible=False;reason=str(exc)
                out.append({"layout":layout.name,"insert_handle":ins.dxf.handle,"block_name":ins.dxf.name,
                    "types":dict(types), "field_tags":tags,"text_labels":labels,
                    "candidate_flat_block":eligible,"reason":reason})
            except (KeyError, AttributeError):
                out.append({"layout":layout.name,"insert_handle":ins.dxf.handle,"block_name":ins.dxf.name,
                    "candidate_flat_block":False,"reason":"No se pudo inventariar definición."})
    return {"source_sha256":sha(blob),"schema":SCHEMA,"flat_schema":FLAT_SCHEMA,"candidates":out,"flat_layouts":flat,"limitations":LIMITATIONS}


def preview(blob, request):
    if isinstance(request,dict) and request.get("schema")==FLAT_SCHEMA:return _preview_flat(blob,request)
    if isinstance(request,dict) and request.get("schema")==COMBINED_SCHEMA:return _preview_combined(blob,request)
    return _preview_block(blob,request)


def _preview_block(blob,request,*,combined=False):
    required={"schema","source_sha256","layout","insert_handle","static_text_handles","fields",
              "confirm_blank_stationery","confirm_paper_mm"}
    if (not isinstance(request,dict) or set(request)!=required or request["schema"]!=SCHEMA
            or request["source_sha256"]!=sha(blob) or request["confirm_blank_stationery"] is not True
            or request["confirm_paper_mm"] is not True):
        _fail("Solicitud inválida u obsoleta; confirma papelería neutra autorizada y unidades de papel.")
    if (not isinstance(request["layout"],str) or request["layout"].casefold()=="model"
            or not isinstance(request["insert_handle"],str) or not HANDLE.fullmatch(request["insert_handle"])):
        _fail("Selecciona layout e INSERT exactos.")
    hs=request["static_text_handles"]; fs=request["fields"]
    if (not isinstance(hs,list) or len(hs)>MAX_ENTITIES or any(not isinstance(h,str) or not HANDLE.fullmatch(h) for h in hs)
            or len(set(h.upper() for h in hs))!=len(hs)
            or not isinstance(fs,list) or not 1<=len(fs)<=MAX_FIELDS):
        _fail("Selección de etiquetas/atributos inválida.")
    labels={h.upper() for h in hs}; fields={}; roles=set()
    for f in fs:
        if (not isinstance(f,dict) or set(f)!={"tag","role","value"}
                or not isinstance(f["tag"],str) or not TAG.fullmatch(f["tag"])
                or not isinstance(f["role"],str) or f["role"] not in (ROLES|{"paper"} if combined else ROLES)
                or f["tag"].upper() in fields or f["role"] in roles or APPROVAL.search(f["tag"])):
            _fail("Vinculación de campo desconocida, repetida o de aprobación/firma.")
        value=_plain_text(f["value"])
        if APPROVAL.search(value):
            _fail("Valor de aprobación/firma no soportado.")
        fields[f["tag"].upper()]={**f,"value":value};roles.add(f["role"])
    doc=read_document(blob)
    try:
        layout=doc.layouts.get(request["layout"])
    except KeyError as exc:
        raise ValueError("Layout no encontrado.") from exc
    matches=[x for x in layout.query("INSERT") if x.dxf.handle.upper()==request["insert_handle"].upper()]
    if len(matches)!=1:
        _fail("INSERT no localizado unívocamente en layout.")
    ins=matches[0];wh=_paper(layout);block=_flat_block(doc,ins)
    base=_point(block.block.dxf.base_point); origin=_point(ins.dxf.insert)
    records=[];used_tags=set();used_labels=set();omitted_text=0;omitted_fields=0;vertices=0
    all_tags=[e.dxf.tag.upper() for e in block.query("ATTDEF")]
    # A selected TEXT label identical to an old attribute value is not a
    # trustworthy neutral label. Avoid silently transferring prior fields
    # through explicitly selected static text.
    old_values={e.dxf.text.strip().casefold() for e in [*block.query("ATTDEF"),*ins.attribs] if e.dxf.text.strip()}
    if len(all_tags)!=len(set(all_tags)):
        _fail("ATTDEF duplicados en bloque.")
    for e in block:
        kind=e.dxftype()
        if kind not in SUPPORTED:
            _fail("Viñeta con objeto no soportado: "+kind)
        if kind=="TEXT" and e.dxf.handle.upper() not in labels:
            omitted_text+=1;continue
        if kind=="ATTDEF" and e.dxf.tag.upper() not in fields:
            omitted_fields+=1;continue
        rec=_record(doc,e,ins)
        if kind=="TEXT":
            if rec["text"].casefold() in old_values:_fail("Etiqueta estática coincide con un valor previo de atributo; no es papelería neutra.")
            used_labels.add(e.dxf.handle.upper())
        if kind=="ATTDEF":
            f=fields[e.dxf.tag.upper()];used_tags.add(e.dxf.tag.upper())
            # Use definition positions, refusing a source instance with a manually
            # relocated/styled mapped attribute rather than silently moving text.
            instances=[a for a in ins.attribs if a.dxf.tag.upper()==e.dxf.tag.upper()]
            if len(instances)>1:
                _fail("Atributo de instancia duplicado.")
            if instances:
                a=instances[0];_no_extras(a)
                expected_geom=_text_geometry(doc,e.dxf,e)
                for coord in ("insert","align_point"):
                    if coord in expected_geom:
                        expected_geom[coord]=[round(expected_geom[coord][i]-base[i]+origin[i],9) for i in range(2)]
                if (_text_geometry(doc,a.dxf,a)!=expected_geom or a.dxf.flags
                        or _appearance(doc,a,ins)!=rec["style"]):
                    _fail("Atributo de instancia fue desplazado o modificado; usa una viñeta neutra sin overrides.")
            rec.update(role=f["role"],value=f["value"])
        if kind=="LWPOLYLINE":
            vertices+=len(rec["points"])
        rec["source_handle"]=e.dxf.handle
        records.append(rec)
    if used_labels!=labels or used_tags!=set(fields) or vertices>MAX_VERTICES:
        _fail("Etiqueta seleccionada no localizada o complejidad de geometría excesiva.")
    if not combined and not any(r["kind"] in {"LINE","LWPOLYLINE","CIRCLE","ARC"} for r in records):
        _fail("No hay geometría nativa de viñeta seleccionada.")
    # Bound all base-relative coordinates in paper space, not just INSERT position.
    def inside(pt):
        return all(0 <= pt[i]-base[i]+origin[i] <= wh[i] for i in range(2))
    for rec in records:
        pts=[rec[k] for k in ("start","end","insert","align_point") if k in rec]
        pts+=rec.get("points",[])
        if "center" in rec:
            c=rec["center"]; r=rec["radius"];pts += [[c[0]-r,c[1]-r],[c[0]+r,c[1]+r]]
        if not all(inside(p) for p in pts):
            _fail("Geometría fuera del formato de papel; confirma unidades o revisa la plantilla.")
    ir={"schema":SCHEMA,"source_sha256":sha(blob),"layout":layout.name,"insert_handle":ins.dxf.handle,
        "source_block":block.name,"paper_mm":wh,"block_base":base,"insertion_mm":origin,"entities":records,
        "omitted_unselected_text":omitted_text,"omitted_unbound_fields":omitted_fields}
    result={"status":"office_titleblock_review_required","source_sha256":sha(blob),"template":ir,
        "selected_geometry":sum(r["kind"] not in {"TEXT","ATTDEF"} for r in records),
        "selected_labels":len(labels),"selected_fields":len(fields),"limitations":LIMITATIONS}
    result["confirmation_sha256"]=proposal_id(result)
    return result



def _preview_combined(blob,request):
    """Explicitly reconstruct one editable INSERT and selected direct paper
    geometry in the same destination block without changing paper coordinates.

    Source paper records remain identified and exact; no other paper entities,
    guides, viewports or unselected source objects enter the new block.
    """
    keys={"schema","source_sha256","layout","insert_handle","static_text_handles","fields",
          "confirm_blank_stationery","confirm_paper_mm","paper_geometry_handles","paper_static_text_handles","excluded_paper_handles",
          "confirm_standard_font_substitution","confirm_discard_xdata","declared_paper"}
    if (set(request)!=keys or request["schema"]!=COMBINED_SCHEMA or
            not isinstance(request["confirm_standard_font_substitution"],bool) or not isinstance(request["confirm_discard_xdata"],bool)):
        _fail("Selección combinada explícita de bloque y geometría de papel requerida.")
    from app.core.plan_compiler import PAPERS
    paper=request["declared_paper"]
    if not isinstance(paper,str) or paper not in PAPERS:_fail("Formato de papel explícito A3/A2/A1 requerido.")
    def handles(value):
        if not isinstance(value,list) or len(value)>MAX_ENTITIES or any(not isinstance(h,str) or not HANDLE.fullmatch(h) for h in value):
            _fail("Selección de handles de papel inválida.")
        result={h.upper() for h in value}
        if len(result)!=len(value):_fail("Handle de papel repetido.")
        return result
    geom=handles(request["paper_geometry_handles"]);labels=handles(request["paper_static_text_handles"]);excluded=handles(request["excluded_paper_handles"])
    if not geom or geom&labels or (geom|labels)&excluded:_fail("Selecciona geometría, etiquetas y exclusiones de papel distintas.")
    inherited={k:request[k] for k in ("source_sha256","layout","insert_handle","static_text_handles","fields","confirm_blank_stationery","confirm_paper_mm")}
    inherited["schema"]=SCHEMA
    result=_preview_block(blob,inherited,combined=True)
    ir=result["template"];wh=ir["paper_mm"]
    if wh!=list(PAPERS[paper]):_fail("Formato de papel declarado no coincide con plantilla exacta.")
    if any(r["kind"]=="ATTDEF" and r["role"]=="paper" and r["value"]!=paper for r in ir["entities"]):
        _fail("Campo papel difiere del formato declarado y observado.")
    # Re-read same input in this isolated parsing job for direct paper entities.
    doc=read_document(blob);layout=doc.layouts.get(ir["layout"])
    ins=next(i for i in layout.query("INSERT") if i.dxf.handle==ir["insert_handle"])
    block=doc.blocks.get(ins.dxf.name)
    if len(layout)>MAX_ENTITIES:_fail("Layout combinado excede límite de inventario.")
    direct={e.dxf.handle.upper():e for e in layout if e.dxftype() in SUPPORTED-{"ATTDEF"}}
    if set(direct)!=geom|labels|excluded:
        _fail("Declara selección o exclusión explícita de cada entidad directa de papel admitida.")
    excluded_rows=[{"handle":e.dxf.handle,"kind":e.dxftype(),"layer":e.dxf.layer} for h,e in direct.items() if h in excluded]
    other=[{"handle":e.dxf.handle,"kind":e.dxftype(),"layer":e.dxf.layer} for e in layout
           if e.dxf.handle.upper() not in direct and e.dxf.handle!=ins.dxf.handle]
    old_values={e.dxf.text.strip().casefold() for e in [*block.query("ATTDEF"),*ins.attribs] if e.dxf.text.strip()}
    base,origin=ir["block_base"],ir["insertion_mm"]
    def local(pt):return [round(pt[i]-origin[i]+base[i],9) for i in range(2)]
    paper_records=[];used=set()
    for e in layout:
        h=e.dxf.handle.upper()
        if h not in geom|labels:continue
        kind=e.dxftype()
        if (h in geom and kind not in {"LINE","LWPOLYLINE","CIRCLE","ARC"}) or (h in labels and kind!="TEXT"):
            _fail("Handle de papel no corresponde a geometría/etiqueta admitida.")
        # Direct paper entities have no INSERT parent. BYBLOCK resolves
        # differently outside a block (default layout color/lineweight or
        # continuous pattern); do not reinterpret it as BYLAYER on relocation.
        if e.dxf.get("color",256)==0 or str(e.dxf.get("linetype","BYLAYER")).upper()=="BYBLOCK" or e.dxf.get("lineweight",-1)==-2:
            _fail("Papelería directa con estilo BYBLOCK no reproducible al trasladar a bloque combinado.")
        rec=_record(doc,e,None,allow_font_substitution=request["confirm_standard_font_substitution"],
                    allow_source_xdata=request["confirm_discard_xdata"])
        if kind=="TEXT" and rec["text"].casefold() in old_values:
            _fail("Etiqueta de papel coincide con valor anterior de atributo.")
        pts=[rec[k] for k in ("start","end","insert","align_point") if k in rec]+rec.get("points",[])
        if "center" in rec:
            c=rec["center"];rad=rec["radius"];pts += [[c[0]-rad,c[1]-rad],[c[0]+rad,c[1]+rad]]
        if not all(0<=pt[0]<=wh[0] and 0<=pt[1]<=wh[1] for pt in pts):
            _fail("Geometría de papel seleccionada fuera de formato.")
        original={k:rec[k] for k in ("start","end","insert","align_point","center","points") if k in rec}
        for k in ("start","end","insert","align_point","center"):
            if k in rec:rec[k]=local(rec[k])
        if "points" in rec:rec["points"]=[local(p) for p in rec["points"]]
        rec.update(source_handle=e.dxf.handle,source_scope="paper",source_paper_geometry=original)
        if kind=="TEXT":
            style=doc.styles.get(e.dxf.style).dxf
            if e.dxf.style.casefold()!="standard" or str(style.font).lower() not in ("txt","txt.shx",""):
                rec["source_style"]=e.dxf.style
        if e.xdata:rec["source_xdata_discarded"]=True
        paper_records.append(rec);used.add(h)
    if used!=geom|labels:_fail("Handle de papel no localizado en layout seleccionado.")
    records=ir["entities"]+paper_records
    vertices=sum(len(r.get("points",[])) for r in records)
    if len(records)>MAX_ENTITIES or vertices>MAX_VERTICES:_fail("Papelería combinada excede límites.")
    ir.update(schema=COMBINED_SCHEMA,declared_paper=paper,entities=records,
              selected_paper_geometry_count=len(geom),selected_paper_label_count=len(labels),
              excluded_paper_entities=excluded_rows,unselected_unsupported_layout_entities=other,
              paper_font_substitutions=sum("source_style" in r for r in paper_records),
              paper_discarded_entity_xdata=sum(r.get("source_xdata_discarded",False) for r in paper_records))
    result.pop("confirmation_sha256")
    result.update(selected_geometry=result["selected_geometry"]+len(geom),
                  selected_labels=result["selected_labels"]+len(labels),
                  limitations=[*LIMITATIONS,"Modo combinado explícito: se reconstruye el bloque editable junto con las entidades de papel elegidas en coordenadas exactas del layout. No se trasladan viewports, guías no imprimibles, otros objetos o valores anteriores. Las entidades de papel seleccionadas quedan dentro del bloque editable de destino; fuente sin cambios."])
    result["confirmation_sha256"]=proposal_id(result)
    return result


def append_titleblock(doc, paper, validated_preview):
    """Compose native block into an already-created paper layout (trusted preview only).

    Callers must re-run preview against original uploaded bytes and confirmation
    hash, and separately mark their complete sheet as a draft. This method is
    not an untrusted-JSON import endpoint.
    """
    if (validated_preview.get("status")!="office_titleblock_review_required" or
            validated_preview.get("confirmation_sha256")!=proposal_id({k:v for k,v in validated_preview.items() if k!="confirmation_sha256"})):
        _fail("Solo se compone una propuesta interna verificada.")
    ir=validated_preview["template"]
    name="OFFICE_"+validated_preview["confirmation_sha256"][:16].upper()
    if name in doc.blocks:
        _fail("Bloque de oficina ya existe en documento de destino.")
    if _paper(paper) != ir["paper_mm"]:
        _fail("Formato de papel del destino no coincide con la viñeta.")
    block=doc.blocks.new(name,base_point=ir["block_base"])
    values={}
    for r in ir["entities"]:
        typ=r["kind"]; attrs={"layer":"0",**r["style"]}
        if typ=="LINE":
            block.add_line(r["start"],r["end"],dxfattribs=attrs)
        elif typ=="LWPOLYLINE":
            block.add_lwpolyline(r["points"],close=r["closed"],dxfattribs=attrs)
        elif typ=="CIRCLE":
            block.add_circle(r["center"],r["radius"],dxfattribs=attrs)
        elif typ=="ARC":
            block.add_arc(r["center"],r["radius"],r["start_angle"],r["end_angle"],dxfattribs=attrs)
        else:
            attrs.update({k:r[k] for k in ("insert","height","rotation","width","oblique","halign","valign","align_point") if k in r})
            if typ=="TEXT":
                block.add_text(r["text"],dxfattribs=attrs)
            elif typ=="ATTDEF":
                pos=attrs.pop("insert"); height=attrs.pop("height")
                block.add_attdef(r["tag"],insert=pos,height=height,text="",dxfattribs=attrs)
                values[r["tag"]]=r["value"]
            else:
                _fail("Primitiva desconocida.")
    ins=paper.add_blockref(name,ir["insertion_mm"]);ins.add_auto_attribs(values)
    return ins


def export(blob, request, confirmed):
    if isinstance(request,dict) and request.get("schema")==COMBINED_SCHEMA:
        _fail("Papelería combinada requiere áreas explícitas del compilador IFC nativo directo.")
    result=preview(blob,request)
    if not isinstance(confirmed,str) or confirmed!=result["confirmation_sha256"]:
        _fail("La propuesta de viñeta ha cambiado; vuelve a confirmar.")
    ir=result["template"]; wh=ir["paper_mm"]
    doc=ezdxf.new("R2018");doc.units=4
    paper=doc.layouts.new("VIÑETA");paper.page_setup(size=wh,margins=(0,0,0,0),units="mm")
    ins=append_titleblock(doc,paper,result)
    paper.add_text("BORRADOR DOCUMENTAL - REVISION PROFESIONAL",height=2.5,
                   dxfattribs={"insert":(5,wh[1]-5),"color":1})
    buf=io.StringIO();doc.write(buf);data=buf.getvalue().encode(doc.output_encoding)
    check=read_document(data);layout=check.layouts.get("VIÑETA");matches=list(layout.query("INSERT"))
    if len(check.modelspace()) or len(matches)!=1 or _point(matches[0].dxf.insert)!=ir["insertion_mm"]:
        _fail("No se pudo verificar salida nativa única.")
    actual=matches[0]
    expected_values={r["tag"]:r["value"] for r in ir["entities"] if r["kind"]=="ATTDEF"}
    if len(actual.attribs)!=len(expected_values) or {a.dxf.tag:a.dxf.text for a in actual.attribs}!=expected_values:
        _fail("Campos editables difieren al releer salida.")
    for a in actual.attribs:
        expected_record=next(r for r in ir["entities"] if r.get("tag")==a.dxf.tag)
        g={k:expected_record[k] for k in ("insert","height","rotation","width","oblique","halign","valign","align_point") if k in expected_record}
        for coord in ("insert","align_point"):
            if coord in g:
                g[coord]=[round(g[coord][i]-ir["block_base"][i]+ir["insertion_mm"][i],9) for i in range(2)]
        if _text_geometry(check,a.dxf,a)!=g:
            _fail("Geometría de atributo editable difiere al releer salida.")
    b=check.blocks.get(actual.dxf.name)
    reread=[]
    for e in b:
        rec=_record(check,e,actual)
        if rec["kind"]=="ATTDEF":
            rec.update(role=next(r["role"] for r in ir["entities"] if r.get("tag")==rec["tag"]),value=expected_values[rec["tag"]])
        reread.append(rec)
    expected=[{k:v for k,v in r.items() if k not in ("source_handle","source_style","source_xdata_discarded","source_scope","source_paper_geometry")} for r in ir["entities"]]
    if reread!=expected or _point(b.block.dxf.base_point)!=ir["block_base"] or _paper(layout)!=wh:
        _fail("No se pudo verificar geometría de viñeta reconstruida.")
    result["verification"]={"native_entities":len(reread),"editable_attributes":len(actual.attribs),
        "format":"DXF AC1032","source_bytes_in_output":False,"output_sha256":sha(data)}
    out=io.BytesIO()
    with zipfile.ZipFile(out,"w",zipfile.ZIP_DEFLATED) as z:
        z.writestr("vineta-nativa.dxf",data)
        z.writestr("vineta-revision.json",json.dumps(result,ensure_ascii=False,indent=2))
    return out.getvalue()


def flat_catalog(blob,layout_name,layer_name):
    """Inventory direct paper entities; never select a region automatically."""
    if not isinstance(layout_name,str) or layout_name.casefold()=="model" or not isinstance(layer_name,str):
        _fail("Declara layout de papel y capa explícitos.")
    doc=read_document(blob)
    try:layout=doc.layouts.get(layout_name)
    except KeyError as exc:raise ValueError("Layout no encontrado.") from exc
    wh=_paper(layout);out=[]
    for e in layout:
        if e.dxf.layer!=layer_name or e.dxftype() not in SUPPORTED-{"ATTDEF"}:continue
        if len(out)>=MAX_ENTITIES:_fail("Demasiadas entidades de capa; subdivide la plantilla.")
        d=e.dxf;kind=e.dxftype();row={"handle":d.handle,"kind":kind}
        try:
            if kind=="LINE":row.update(start=_point(d.start),end=_point(d.end))
            elif kind=="LWPOLYLINE":
                pts=list(e.get_points("xy"))
                if len(pts)>100:_fail("Polilínea demasiado compleja para inventario.")
                row.update(points=[_point(p) for p in pts],closed=bool(e.closed))
            elif kind in {"ARC","CIRCLE"}:row.update(center=_point(d.center),radius=float(d.radius))
            elif kind=="TEXT":row.update(insert=_point(d.insert),text=d.text[:160],style=d.style)
        except ValueError:row["unsupported_geometry"]=True
        out.append(row)
    return {"source_sha256":sha(blob),"schema":FLAT_SCHEMA,"layout":layout.name,
            "paper_mm":wh,"layer":layer_name,"entities":out,"limitations":LIMITATIONS}


def _preview_flat(blob, request):
    req={"schema","source_sha256","layout","geometry_handles","static_text_handles","fields",
         "confirm_blank_stationery","confirm_paper_mm","confirm_standard_font_substitution","confirm_discard_xdata"}
    if (set(request)!=req or request["source_sha256"]!=sha(blob) or request["confirm_blank_stationery"] is not True
            or request["confirm_paper_mm"] is not True or not isinstance(request["confirm_standard_font_substitution"],bool)
            or not isinstance(request["confirm_discard_xdata"],bool)):
        _fail("Solicitud plana inválida u obsoleta; confirma papelería neutra/unidades.")
    layout_name=request["layout"]
    if not isinstance(layout_name,str) or layout_name.casefold()=="model":
        _fail("Selecciona layout de papel.")
    geom=request["geometry_handles"];labels=request["static_text_handles"];fields=request["fields"]
    def handles(items,maxlen):
        if not isinstance(items,list) or len(items)>maxlen or any(not isinstance(h,str) or not HANDLE.fullmatch(h) for h in items):
            _fail("Selección de handles inválida.")
        hs={h.upper() for h in items}
        if len(hs)!=len(items):_fail("Handle repetido.")
        return hs
    gs=handles(geom,MAX_ENTITIES); ls=handles(labels,MAX_ENTITIES)
    if not gs or gs&ls or not isinstance(fields,list) or not 1<=len(fields)<=MAX_FIELDS:
        _fail("Selecciona geometría y campos de texto distintos.")
    fs={};tags=set();roles=set()
    for f in fields:
        if (not isinstance(f,dict) or set(f)!={"source_handle","tag","role","value"} or not isinstance(f["source_handle"],str)
                or not HANDLE.fullmatch(f["source_handle"]) or not isinstance(f["tag"],str) or not TAG.fullmatch(f["tag"])
                or APPROVAL.search(f["tag"]) or not isinstance(f["role"],str) or f["role"] not in ROLES
                or f["role"] in roles or f["tag"].upper() in tags):
            _fail("Vinculación plana desconocida, repetida o de aprobación/firma.")
        h=f["source_handle"].upper();value=_plain_text(f["value"])
        if h in fs or h in gs or h in ls or APPROVAL.search(value):
            _fail("Vinculación de campo superpuesta o con aprobación/firma.")
        fs[h]={**f,"value":value};tags.add(f["tag"].upper());roles.add(f["role"])
    if len(gs)+len(ls)+len(fs)>MAX_ENTITIES:_fail("Selección plana demasiado extensa.")
    doc=read_document(blob)
    try:layout=doc.layouts.get(layout_name)
    except KeyError as exc:raise ValueError("Layout no encontrado.") from exc
    wh=_paper(layout);records=[];used=set();vertices=0
    old_values={e.dxf.text.strip().casefold() for e in layout.query("TEXT") if e.dxf.handle.upper() in fs}
    substitution=request["confirm_standard_font_substitution"];discard=request["confirm_discard_xdata"]
    for e in layout:
        h=e.dxf.handle.upper()
        if h not in gs and h not in ls and h not in fs:continue
        kind=e.dxftype();used.add(h)
        if h in gs:
            if kind not in {"LINE","LWPOLYLINE","CIRCLE","ARC"}:_fail("Handle de geometría plana no soportada.")
            rec=_record(doc,e,None,allow_source_xdata=discard)
        elif h in ls:
            if kind!="TEXT":_fail("Handle de etiqueta plana no es TEXT.")
            rec=_record(doc,e,None,substitution,discard)
            if rec["text"].casefold() in old_values:_fail("Etiqueta estática coincide con valor previo seleccionado para reemplazo.")
        else:
            if kind!="TEXT" or APPROVAL.search(e.dxf.text):
                _fail("Handle de campo plano no es texto válido o representa aprobación/firma.")
            # Replace a selected old TEXT at its explicit position with a native ATTDEF.
            _no_extras(e,discard)
            f=fs[h]
            rec={"kind":"ATTDEF","style":_appearance(doc,e),**_text_geometry(doc,e.dxf,e,substitution),
                 "tag":f["tag"],"role":f["role"],"value":f["value"]}
        if kind=="TEXT":
            style=doc.styles.get(e.dxf.style).dxf
            if e.dxf.style.casefold()!="standard" or str(style.font).lower() not in ("txt","txt.shx",""):
                rec["source_style"]=e.dxf.style
        if kind=="LWPOLYLINE":vertices+=len(rec["points"])
        if e.xdata:rec["source_xdata_discarded"]=True
        rec["source_handle"]=e.dxf.handle;records.append(rec)
    if used!=gs|ls|set(fs) or vertices>MAX_VERTICES:_fail("Algún handle no localizado o complejidad excesiva.")
    # All coordinates are already paper XY: exact selected entity positions.
    for rec in records:
        pts=[rec[k] for k in ("start","end","insert","align_point") if k in rec]+rec.get("points",[])
        if "center" in rec:
            x,y=rec["center"];r=rec["radius"];pts += [[x-r,y-r],[x+r,y+r]]
        if any(not all(0<=pt[i]<=wh[i] for i in range(2)) for pt in pts):
            _fail("Geometría fuera del formato de papel.")
    ir={"schema":FLAT_SCHEMA,"source_sha256":sha(blob),"layout":layout.name,"insert_handle":None,
        "source_block":None,"paper_mm":wh,"block_base":[0.,0.],"insertion_mm":[0.,0.],"entities":records,
        "font_substitutions":sum("source_style" in r for r in records),"discarded_entity_xdata":sum(r.get("source_xdata_discarded",False) for r in records),"unselected_layout_entities":len(layout)-len(records)}
    result={"status":"office_titleblock_review_required","source_sha256":sha(blob),"template":ir,
        "selected_geometry":len(gs),"selected_labels":len(ls),"selected_fields":len(fs),"limitations":LIMITATIONS}
    result["confirmation_sha256"]=proposal_id(result)
    return result
