"""Conservative bridge for freshly compiled metre-model IFC DXF sheets.

No caller-supplied preview JSON is trusted: prepare_sheet revalidates the
original template bytes and its user confirmation before preparing each sheet.
Composition never relocates an existing viewport, model object or paper object.
"""
import copy
import io
import math

from shapely.geometry import LineString, box
from shapely.affinity import rotate, translate
from shapely.ops import unary_union

from app.core.cad_base import fingerprints, read_document
from app.core.cad_revision import proposal_id, sha
from app.core import office_titleblock as tb

SCHEMA = "office-sheet-placement/v1"
COMBINED_PLACEMENT = "office-sheet-placement-combined/v1"
DRAFT = "BORRADOR DOCUMENTAL - REVISION PROFESIONAL"


class CombinedPlacementError(ValueError):
    """Bounded local diagnosis; no source text or field value is disclosed."""
    def __init__(self, message, diagnostic):
        self.diagnostic = {"schema":"office-combined-placement-diagnostic/v1", **diagnostic}
        super().__init__(message)


def _region_rows(reserved, paper_regions, viewport=None):
    rows=[{"region":"vineta","index":0,"rect_mm":reserved}]
    rows.extend({"region":"papel","index":i+1,"rect_mm":r} for i,r in enumerate(paper_regions))
    if viewport is not None:rows.append({"region":"viewport","index":0,"rect_mm":viewport})
    return rows


def _bbox_label(bbox):
    # Concise display only; machine record keeps full observed float precision.
    return "["+", ".join(f"{x:.3f}" for x in bbox)+"]"


def _combined_failure(p, reason, message, *, record=None, bbox=None, regions=(), **details):
    diag={"reason":reason,"source_sha256":p["source_sha256"],"paper_mm":p["template"]["paper_mm"],
          "source_layout":p["template"]["layout"],"source_insert_handle":p["template"]["insert_handle"],
          "coordinate_frame":"paper_mm_xy_lower_left","regions":list(regions),**details}
    if record is not None:
        identity={"handle":record["source_handle"],"type":record["kind"],
                  "scope":record.get("source_scope","block")}
        if record["kind"]=="ATTDEF":identity["role"]=record["role"]
        diag["entity"]=identity
        message+=f" Handle {identity['handle']} {identity['type']} ({identity['scope']})."
    if bbox is not None:
        diag["observed_bbox_mm"]=list(bbox)
        message+=" Envolvente mm "+_bbox_label(bbox)+"."
    raise CombinedPlacementError(message,diag)


def _rect(value, paper):
    if not isinstance(value, list) or len(value) != 4:
        raise ValueError("Rectángulo de papel explícito requerido.")
    x1,y1,x2,y2 = [tb._num(v, 0, 2000) for v in value]
    if not 0 <= x1 < x2 <= paper[0] or not 0 <= y1 < y2 <= paper[1]:
        raise ValueError("Rectángulo fuera del formato de papel.")
    return [x1,y1,x2,y2]


def _shape(rec):
    """Deliberately conservative geometric envelope, NOT a glyph-fit check."""
    kind=rec["kind"]
    stroke=max(.018,rec.get("style",{}).get("lineweight",0)*.005)
    if kind=="LINE":
        return LineString([rec["start"],rec["end"]]).buffer(stroke)
    if kind=="LWPOLYLINE":
        pts=rec["points"]
        return LineString(pts+[pts[0]] if rec["closed"] else pts).buffer(stroke)
    if kind in {"ARC","CIRCLE"}:
        x,y=rec["center"];r=rec["radius"]
        return box(x-r-stroke,y-r-stroke,x+r+stroke,y+r+stroke)
    if kind in {"TEXT","ATTDEF"}:
        val=rec.get("text",rec.get("value"))
        h=rec["height"]; w=h*rec["width"]*len(val)*1.5
        w+=abs(math.tan(math.radians(rec["oblique"])))*h
        ha,va=rec["halign"],rec["valign"]
        x={0:0,1:-w/2,2:-w}[ha]; y={0:-h/2,1:-h/2,2:-h,3:-1.5*h}[va]
        p=rec.get("align_point",rec["insert"])
        return translate(rotate(box(x,y,x+w,y+1.5*h),rec["rotation"],origin=(0,0)),*p)
    raise ValueError("Geometría de papel no soportada para composición.")


def prepare_sheet(template_blob, template_request, confirmed, placement, values, scale):
    """Return an internal verified preview + deterministic signature component.

    Caller must build values explicitly for each sheet (not infer old field text).
    The full returned object is internal, not an importable authorization token.
    """
    if isinstance(template_request,dict) and template_request.get("schema")==tb.COMBINED_SCHEMA:
        raise ValueError("Papelería combinada sólo en compilador IFC nativo directo.")
    p=tb.preview(template_blob,template_request)
    if not isinstance(confirmed,str) or p["confirmation_sha256"]!=confirmed:
        raise ValueError("Confirma de nuevo la plantilla de oficina.")
    return _prepare_verified_preview(p,confirmed,placement,values,scale)


def _prepare_verified_preview(p, confirmed, placement, values, scale):
    p=copy.deepcopy(p) # same-job internal immutable source preview, never caller JSON
    ir=p["template"]; wh=ir["paper_mm"]
    combined=ir["schema"]==tb.COMBINED_SCHEMA
    keys={"schema","reserved_rect_mm","viewport_rect_mm","confirm_reserved_area"}
    if combined:keys|={"paper_reserved_rects_mm","draft_warning_insert_mm"}
    if (not isinstance(placement,dict) or set(placement)!=keys
            or placement["schema"]!=(COMBINED_PLACEMENT if combined else SCHEMA) or placement["confirm_reserved_area"] is not True):
        raise ValueError("Confirma las áreas reservadas de viñeta y viewport.")
    reserved=_rect(placement["reserved_rect_mm"],wh)
    viewport=_rect(placement["viewport_rect_mm"],wh)
    paper_regions=[];warning_insert=None
    if combined:
        regions=placement["paper_reserved_rects_mm"]
        if not isinstance(regions,list) or not 1<=len(regions)<=12:
            raise ValueError("Declara 1–12 regiones reservadas para geometría de papel.")
        paper_regions=[_rect(r,wh) for r in regions]
        if len({tuple(r) for r in paper_regions})!=len(paper_regions):
            raise ValueError("Regiones reservadas de papel duplicadas.")
        if not isinstance(placement["draft_warning_insert_mm"],list) or len(placement["draft_warning_insert_mm"])!=2:
            raise ValueError("Posición de aviso de borrador XY explícita requerida.")
        warning_insert=tb._point(placement["draft_warning_insert_mm"])
    for row in _region_rows(reserved,paper_regions):
        distance=box(*row["rect_mm"]).distance(box(*viewport))
        if distance<1:
            if combined:
                _combined_failure(p,"viewport_clearance",
                    f"Región {row['region']} {row['index']} sin margen de 1 mm al viewport (distancia {distance:.3f} mm).",
                    regions=[row,{"region":"viewport","index":0,"rect_mm":viewport}],
                    measured_clearance_mm=distance,required_clearance_mm=1)
            raise ValueError("Área reservada de viñeta/papel y viewport se superponen o no tienen margen.")
    if isinstance(scale,bool) or not isinstance(scale,int) or not 1<=scale<=10000:
        raise ValueError("Escala de viewport explícita requerida.")
    roles={r["role"] for r in ir["entities"] if r["kind"]=="ATTDEF"}
    if not isinstance(values,dict) or set(values)!=roles:
        raise ValueError("Valores explícitos de todos los campos por lámina requeridos.")
    vals={k:tb._plain_text(v) for k,v in values.items()}
    if any(tb.APPROVAL.search(v) for v in vals.values()):
        raise ValueError("Campo de aprobación/firma no permitido.")
    if "scale" in vals and vals["scale"]!=f"1:{scale}":
        raise ValueError("Campo escala de viñeta difiere de viewport.")
    if "paper" in vals and (not combined or vals["paper"]!=ir["declared_paper"]):
        raise ValueError("Campo papel difiere de formato exacto declarado.")
    # Exclude confirmation's sample field values from content identity. Source
    # hash remains, so a changed template requires its own confirmation.
    template_geometry=proposal_id({**ir,"entities":[{k:v for k,v in r.items() if k!="value"} for r in ir["entities"]]})
    paper_union=unary_union([box(*r) for r in paper_regions]) if combined else None
    for r in ir["entities"]:
        if r["kind"]=="ATTDEF":r["value"]=vals[r["role"]]
        shp=translate(_shape(r),ir["insertion_mm"][0]-ir["block_base"][0],ir["insertion_mm"][1]-ir["block_base"][1])
        region=paper_union if combined and r.get("source_scope")=="paper" else box(*reserved)
        if not region.covers(shp):
            if combined:
                paper_scope=r.get("source_scope")=="paper"
                rows=_region_rows(reserved,paper_regions,viewport)
                allowed=[row for row in rows if row["region"]==("papel" if paper_scope else "vineta")]
                _combined_failure(p,"entity_envelope_outside_reserved_area",
                    "Envolvente fuera de región "+("papel declarada." if paper_scope else "viñeta declarada."),
                    record=r,bbox=shp.bounds,regions=rows,
                    allowed_region_indices=[row["index"] for row in allowed],
                    allowed_region_kind="papel" if paper_scope else "vineta",
                    bounds_method="conservative_stroke_or_text_envelope_not_glyph_fit")
            raise ValueError("Geometría o envolvente de texto excede el área reservada de viñeta/papel.")
    p.pop("confirmation_sha256")
    p["confirmation_sha256"]=proposal_id(p)
    component={"schema":COMBINED_PLACEMENT if combined else SCHEMA,"source_sha256":p["source_sha256"],"template_geometry_sha256":template_geometry,
               "reserved_rect_mm":reserved,"viewport_rect_mm":viewport,"scale":scale,"values":vals}
    if combined:
        component.update(paper_reserved_rects_mm=paper_regions,draft_warning_insert_mm=warning_insert)
    return {"preview":p,"content_signature_component":component,"original_confirmation_sha256":confirmed}


def _viewport(layout, component):
    viewports=[v for v in layout.query("VIEWPORT") if v.dxf.id>1]
    if len(viewports)!=1:
        raise ValueError("Una ventana de modelo explícita requerida.")
    d=viewports[0].dxf
    x,y,z=d.center;w=d.width;h=d.height
    observed=[x-w/2,y-h/2,x+w/2,y+h/2]
    expected=component["viewport_rect_mm"]
    if any(abs(a-b)>1e-7 for a,b in zip(observed,expected)) or abs(z)>1e-8:
        raise ValueError("Viewport existente no coincide con el área declarada; no se mueve.")
    if not math.isclose(d.view_height,h*component["scale"]/1000,rel_tol=1e-9,abs_tol=1e-9):
        raise ValueError("Escala real del viewport difiere de la lámina.")
    if (d.flags & (0x1|0x2|0x4|0x8|0x800|0x10000|0x20000) or viewports[0].frozen_layers
            or not d.view_direction_vector.isclose((0,0,1)) or not d.view_target_point.isclose((0,0,0))
            or abs(d.view_twist_angle)>1e-8 or not d.flags & 16384 or d.status<=0 or d.render_mode!=0):
        raise ValueError("Viewport debe estar activo, bloqueado, plano y sin giro.")
    if "view_center_m" in component and not d.view_center_point.isclose((*component["view_center_m"],0),abs_tol=1e-8):
        raise ValueError("Centro de modelo del viewport difiere de las coordenadas compiladas.")
    return viewports[0]


def _existing_paper(doc, layout, rect):
    forbidden=box(*rect)
    draft=False
    for ent in layout:
        kind=ent.dxftype()
        if kind=="VIEWPORT":continue
        if kind=="TEXT" and ent.dxf.text==DRAFT:
            draft=True
        # Compiler-generated paper primitives only. Reject unclassified CAD
        # objects instead of implying their bounds or clipping are proven.
        if kind=="TEXT":
            tb._no_extras(ent);tb._appearance(doc,ent)
            rec={"kind":"TEXT","text":tb._plain_text(ent.dxf.text),**tb._text_geometry(doc,ent.dxf,ent)}
        else:
            rec=tb._record(doc,ent,None)
        if forbidden.intersects(_shape(rec)):
            raise ValueError("Papelería previa invade el área reservada de viñeta; no se elimina.")
    if not draft:
        raise ValueError("La lámina de origen debe llevar el aviso documental de borrador.")


def _verify_native(doc, ins, ir):
    expected_vals={r["tag"]:r["value"] for r in ir["entities"] if r["kind"]=="ATTDEF"}
    if tb._point(ins.dxf.insert)!=ir["insertion_mm"] or len(ins.attribs)!=len(expected_vals) or {a.dxf.tag:a.dxf.text for a in ins.attribs}!=expected_vals:
        raise ValueError("Difieren posición o campos editables al releer.")
    expected_records={r["tag"]:r for r in ir["entities"] if r["kind"]=="ATTDEF"}
    for attr in ins.attribs:
        if ir["schema"]==tb.COMBINED_SCHEMA and attr.dxf.layer!="0":
            raise ValueError("Atributo combinado fuera de capa nativa exacta.")
        r=expected_records[attr.dxf.tag]
        geom={k:r[k] for k in ("insert","height","rotation","width","oblique","halign","valign","align_point") if k in r}
        for k in ("insert","align_point"):
            if k in geom:geom[k]=[round(geom[k][i]-ir["block_base"][i]+ir["insertion_mm"][i],9) for i in range(2)]
        if tb._text_geometry(doc,attr.dxf,attr)!=geom or tb._appearance(doc,attr,ins)!=r["style"]:
            raise ValueError("Geometría o estilo de atributo difiere al releer.")
    block=doc.blocks.get(ins.dxf.name)
    actual=[]
    for e in block:
        if ir["schema"]==tb.COMBINED_SCHEMA and (e.dxf.layer!="0" or e.dxftype()=="ATTDEF" and e.dxf.text!=""):
            raise ValueError("Definición de papelería combinada no conserva capa/atributo neutro exacto.")
        rec=tb._record(doc,e,ins)
        if rec["kind"]=="ATTDEF":
            r=expected_records[rec["tag"]];rec.update(role=r["role"],value=r["value"])
        actual.append(rec)
    expected=[{k:v for k,v in r.items() if k not in ("source_handle","source_style","source_xdata_discarded","source_scope","source_paper_geometry")} for r in ir["entities"]]
    if actual!=expected or tb._point(block.block.dxf.base_point)!=ir["block_base"]:
        raise ValueError("Geometría nativa difiere al releer.")


def compose_generated_dxf(fresh_dxf_bytes, prepared, layout_name="LAMINA"):
    """Return a verified new DXF and audit; no filesystem writes to input.

    Only call with the internal result of prepare_sheet in the same trusted job.
    This is not a standalone endpoint for arbitrary user-provided prepared JSON.
    """
    component=prepared["content_signature_component"]; p=prepared["preview"];ir=p["template"]
    doc=read_document(fresh_dxf_bytes)
    if doc.units!=6:
        raise ValueError("El modelo IFC debe estar en metros.")
    try:layout=doc.layouts.get(layout_name)
    except KeyError as exc:raise ValueError("Layout de lámina no encontrado.") from exc
    if tb._paper(layout)!=ir["paper_mm"]:
        raise ValueError("Formato de papel difiere de la plantilla.")
    vp=_viewport(layout,component)
    _existing_paper(doc,layout,component["reserved_rect_mm"])
    original=fingerprints(doc); vp_handle=vp.dxf.handle
    layout_tags=copy.deepcopy(layout.dxf_layout.dxf.all_existing_dxf_attribs())
    ins=tb.append_titleblock(doc,layout,p); handle=ins.dxf.handle
    stream=io.StringIO();doc.write(stream);out=stream.getvalue().encode(doc.output_encoding)
    check=read_document(out);paper=check.layouts.get(layout_name);after=fingerprints(check)
    if check.units!=6 or any(after.get(h)!=v for h,v in original.items()) or paper.dxf_layout.dxf.all_existing_dxf_attribs()!=layout_tags:
        raise ValueError("Entidades originales o configuración de papel difieren al releer.")
    if _viewport(paper,component).dxf.handle!=vp_handle:
        raise ValueError("Identidad del viewport difiere al releer.")
    matches=[e for e in paper.query("INSERT") if e.dxf.handle==handle]
    if len(matches)!=1:raise ValueError("No se localizó viñeta nativa añadida.")
    _verify_native(check,matches[0],ir)
    return out,{"source_dxf_sha256":sha(fresh_dxf_bytes),"output_sha256":sha(out),
                "original_entities_verified":len(original),"viewport_handle":vp_handle,
                "native_insert_handle":handle,"editable_attributes":len(matches[0].attribs),
                "content_signature_component":component,"template_confirmation_sha256":prepared["original_confirmation_sha256"],
                "limitations":["Validación de coordenadas y relectura, no ajuste preciso de texto, apariencia/CTB, impresión, equivalencia visual con PDF, normativa o aprobación."]}


def prepare_compiler_template(blob, spec, paper_mm):
    """Validate bounded first-issue recipe and required visible identifiers."""
    if not isinstance(blob,bytes) or not isinstance(spec,dict) or set(spec)!={"schema","request","confirmation_sha256","placement"} or spec["schema"]!="ifc-office-template/v1":
        raise ValueError("Adjunta plantilla DXF original y receta de viñeta confirmada.")
    # Untrusted source parsing stays in the same resource-limited CAD process
    # used by the standalone title-block route. Internal IR stays in this job.
    from app.core.cad_execution import run
    p=run("office_titleblock_preview",{"request":spec["request"]},[blob])
    if p["source_sha256"]!=sha(blob) or spec["confirmation_sha256"]!=p["confirmation_sha256"] or p["template"]["paper_mm"]!=list(paper_mm):
        raise ValueError("Confirmación o formato de plantilla no coincide.")
    roles={r["role"] for r in p["template"]["entities"] if r["kind"]=="ATTDEF"}
    if not {"sheet_id","revision","scale"}<=roles:
        raise ValueError("La viñeta IFC requiere código de lámina, revisión y escala vinculados.")
    for r in p["template"]["entities"]:
        if r["kind"] in {"TEXT","ATTDEF"} and (r["rotation"]!=0 or r["width"]!=1 or r["oblique"]!=0):
            raise ValueError("PDF de viñeta IFC requiere texto horizontal sin ancho especial ni oblicuidad.")
    return roles,p


def compiler_sheet(spec, validated, meta, scale):
    roles,p=validated
    values={role:(f"1:{scale}" if role=="scale" else p["template"]["declared_paper"] if role=="paper" else meta[role]) for role in roles}
    prepared=_prepare_verified_preview(p,spec["confirmation_sha256"],spec["placement"],values,scale)
    # Signature also binds the exact reviewed request and source confirmation.
    component=prepared["content_signature_component"]
    component["template_request_sha256"]=proposal_id(spec["request"])
    component["template_confirmation_sha256"]=spec["confirmation_sha256"]
    pw,ph=prepared["preview"]["template"]["paper_mm"]
    warning={"kind":"TEXT","insert":component.get("draft_warning_insert_mm",[15,ph-10]),"height":2.5,"width":1,"rotation":0,"oblique":0,
             "halign":0,"valign":0,"text":DRAFT}
    envelope=_shape(warning)
    warning_regions=_region_rows(component["reserved_rect_mm"],component.get("paper_reserved_rects_mm",[]),component["viewport_rect_mm"])
    intersections=[r for r in warning_regions if envelope.intersects(box(*r["rect_mm"]))]
    if intersections:
        if component["schema"]==COMBINED_PLACEMENT:
            _combined_failure(prepared["preview"],"draft_warning_intersection",
                "Aviso de borrador invade región reservada; requiere franja libre.",
                bbox=envelope.bounds,regions=intersections,draft_warning_insert_mm=warning["insert"],
                bounds_method="conservative_stroke_or_text_envelope_not_glyph_fit")
        raise ValueError("El aviso de borrador necesita una franja libre de viñeta/papel y viewport.")
    if component["schema"]==COMBINED_PLACEMENT and not box(0,0,pw,ph).covers(envelope):
        _combined_failure(prepared["preview"],"draft_warning_outside_paper","Aviso de borrador fuera del formato de papel.",
            bbox=envelope.bounds,regions=[{"region":"formato","index":0,"rect_mm":[0,0,pw,ph]}],
            draft_warning_insert_mm=warning["insert"],bounds_method="conservative_stroke_or_text_envelope_not_glyph_fit")
    return prepared


def draw_template_pdf(page, prepared, pt):
    """Vector preview of the same approved IR; Helvetica substitute, not CAD plot."""
    import fitz
    from ezdxf.colors import DXF_DEFAULT_COLORS, int2rgb
    ir=prepared["preview"]["template"];ph=ir["paper_mm"][1]
    expected=[]
    ox,oy=[ir["insertion_mm"][i]-ir["block_base"][i] for i in range(2)]
    def p(xy):return ((xy[0]+ox)*pt,(ph-xy[1]-oy)*pt)
    for r in ir["entities"]:
        style=r["style"];aci=style["color"]
        rgb=int2rgb(style.get("true_color",DXF_DEFAULT_COLORS[aci] if aci!=7 else 0))
        color=tuple(c/255 for c in rgb); width=max(.1,style["lineweight"]*.01*pt)
        k=r["kind"]
        # Extraction can return invisible white glyphs. On the fixed white
        # PDF background require measurable contrast for selected text; do
        # not silently recolor from the authorized native stationery.
        channel=lambda c:c/12.92 if c<=.04045 else ((c+.055)/1.055)**2.4
        lum=sum(w*channel(c) for w,c in zip((.2126,.7152,.0722),color))
        if (k in ("TEXT","ATTDEF") and 1.05/(lum+.05)<3) or min(rgb)>=250:
            raise ValueError("Color de viñeta no visible con contraste suficiente en PDF blanco.")
        if k=="LINE":page.draw_line(p(r["start"]),p(r["end"]),color=color,width=width)
        elif k=="LWPOLYLINE":
            points=[p(x) for x in r["points"]]
            if r["closed"]:points.append(points[0])
            if ir["schema"]==tb.COMBINED_SCHEMA and r.get("source_scope")=="paper":
                # Separate paper-space border edges: a closed border's entire
                # bounding box encloses the viewport although no edge does.
                for a,b in zip(points,points[1:]):page.draw_line(a,b,color=color,width=width)
            else:page.draw_polyline(points,color=color,width=width)
        elif k=="CIRCLE":page.draw_circle(p(r["center"]),r["radius"]*pt,color=color,width=width)
        elif k=="ARC":
            # Bounded vector polyline with at most 0.02 mm sagitta (or 2 deg).
            rad=r["radius"]; span=(r["end_angle"]-r["start_angle"])%360
            if span==0:raise ValueError("Arco de viñeta ambiguo para PDF.")
            angle=min(math.radians(2),2*math.acos(max(-1,min(1,1-.02/rad))))
            n=max(2,math.ceil(math.radians(span)/angle))
            if n>4096:raise ValueError("Arco de viñeta demasiado complejo para PDF.")
            cx,cy=r["center"]
            pts=[p((cx+rad*math.cos(a),cy+rad*math.sin(a))) for a in
                 (math.radians(r["start_angle"]+span*i/n) for i in range(n+1))]
            page.draw_polyline(pts,color=color,width=width)
        else:
            if r["rotation"] or r["oblique"] or r["width"]!=1:raise ValueError("Texto PDF no soportado.")
            value=r.get("text",r.get("value"))
            x,y=p(r.get("align_point",r["insert"]));size=r["height"]*pt
            w=fitz.get_text_length(value,fontname="helv",fontsize=size)
            x-=w*[0,.5,1][r["halign"]]
            # Approximate CAD vertical alignment using actual Helvetica metrics.
            font=fitz.Font("helv")
            y+=size*{0:0,1:font.descender,2:(font.ascender+font.descender)/2,3:font.ascender}[r["valign"]]
            page.insert_text((x,y),value,fontsize=size,fontname="helv",color=color)
            expected.append((value,x,y,r))
    warning_insert=prepared["content_signature_component"].get("draft_warning_insert_mm",[15,ph-10])
    page.insert_text((warning_insert[0]*pt,(ph-warning_insert[1])*pt),DRAFT,fontsize=2.5*pt,color=(.1,.1,.1))
    # Do not rely solely on approximate width. Verify the actual PDF text
    # characters and baselines, and that their extracted bounding boxes are
    # contained in the reserved region, before returning the compiled sheet.
    x1,y1,x2,y2=prepared["content_signature_component"]["reserved_rect_mm"]
    reserved=[x1*pt,(ph-y2)*pt,x2*pt,(ph-y1)*pt]
    lines=[]
    for block in page.get_text("rawdict")["blocks"]:
        for line in block.get("lines",[]):
            chars=[c for span in line["spans"] for c in span["chars"]]
            lines.append(("".join(c["c"] for c in chars),chars))
    paper_reserved=[[a*pt,(ph-d)*pt,c*pt,(ph-b)*pt] for a,b,c,d in prepared["content_signature_component"].get("paper_reserved_rects_mm",[])]
    for val,x,y,record in expected:
        on_paper=record.get("source_scope")=="paper"
        regions=paper_reserved if on_paper and ir["schema"]==tb.COMBINED_SCHEMA else [reserved]
        matched=False;observed_bbox=None
        for text,chars in lines:
            start=text.find(val)
            while start>=0:
                candidate=chars[start:start+len(val)]
                cx,cy=candidate[0]["origin"]
                if abs(cx-x)<.1 and abs(cy-y)<.1:
                    observed_bbox=[min(c["bbox"][0] for c in candidate)/pt,ph-max(c["bbox"][3] for c in candidate)/pt,
                                   max(c["bbox"][2] for c in candidate)/pt,ph-min(c["bbox"][1] for c in candidate)/pt]
                    if all(any(c["bbox"][0]>=region[0]-.1 and c["bbox"][1]>=region[1]-.1 and
                           c["bbox"][2]<=region[2]+.1 and c["bbox"][3]<=region[3]+.1 for region in regions) for c in candidate):
                        matched=True;break
                start=text.find(val,start+1)
            if matched:break
        if not matched:
            if ir["schema"]==tb.COMBINED_SCHEMA:
                rows=_region_rows(prepared["content_signature_component"]["reserved_rect_mm"],
                                  prepared["content_signature_component"]["paper_reserved_rects_mm"],
                                  prepared["content_signature_component"]["viewport_rect_mm"])
                _combined_failure(prepared["preview"],"pdf_text_unverified_or_outside_reserved_area",
                    "Texto PDF no verificable o fuera de región declarada.",record=record,bbox=observed_bbox,regions=rows,
                    allowed_region_kind="papel" if on_paper else "vineta",
                    bounds_method="pdf_extracted_character_bbox" if observed_bbox is not None else "no_matching_baseline_or_text")
            raise ValueError("Texto de viñeta no verificable en PDF o fuera de área reservada.")
    if DRAFT not in page.get_text():raise ValueError("No se pudo verificar aviso de borrador en PDF.")
