"""Export a verified LOCAL conceptual retail diagram, never a native CAD source.

The declared input/site fit is recomputed; no supplied drawing/receipt is
trusted and no artifact is written to disk. All coordinates are schematic
metres. A blocked or non-representable drawing yields no package.
"""
import hashlib
import io
import json
import math
import re
import zipfile

from app.core import brand
from app.core.plus_retail_layout import evaluate_retail_layout


SCHEMA = "plus-retail-concept-drawing/v1"
MAX_BYTES = 2 * 1024 * 1024
WARNING = "EXPERIMENTAL / NO CONSTRUCTIVO / NO GEORREFERENCIADO"
DXF_NAME = "retail-concept.dxf"
PDF_NAME = "retail-concept.pdf"
ANNOTATION_LAYER = "PLUS_ANNOTATION"
SOURCE_STATUS_TEXT = {
    "synthetic": "SINTETICO / NO TERRENO REAL",
    "operator_declared": "DATOS DECLARADOS / NO VERIFICADOS",
}
# Stable presentation roles, not inferred CAD/BIM disciplines.
PALETTE = {
    "parcel": ("PLUS_PARCEL", 7, (0.15, 0.15, 0.15), (5, 3)),
    "envelope": ("PLUS_ENVELOPE", 3, (0.08, 0.48, 0.23), (3, 2)),
    "building": ("PLUS_BUILDING", 5, (0.07, 0.26, 0.67), ()),
    "unit": ("PLUS_UNIT", 4, (0.00, 0.50, 0.65), ()),
    "aisle": ("PLUS_AISLE", 6, (0.59, 0.15, 0.53), (2, 2)),
    "parking": ("PLUS_PARKING", 1, (0.70, 0.21, 0.12), (4, 2)),
}
MIN_RECT_PT = 0.02
PDF_COORD_TOL_PT = 0.002
LIMITATIONS = [
    "Conceptual local metric diagram from operator-declared assumptions only; "
    "not a survey, georeferenced parcel, source CAD/BIM or construction drawing.",
    "No design, optimization, parking capacity, access, structure, safety, "
    "regulatory/permit check, approval or submission.",
    "PDF page-fit is uniform for display, not an engineering drawing scale. "
    "Overlapping boundaries can coincide visually; identification remains in the layer/rectangle inventory.",
    "Tiny inline unit IDs that do not fit legibly are printed in the complete "
    "separate rectangle inventory; no rectangle or declared unit is omitted.",
    "Editable DXF model units are metres; writer metadata may vary across exports. "
    "Hashes bind these exact emitted bytes, not an authoritative source or signer.",
    "Source status and parent scenario raw SHA are operator declarations. "
    "The parent report is not supplied or revalidated here; no source truth or parent authenticity is established.",
]


def _canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"),
                      allow_nan=False).encode("utf-8")


def _sha(raw):
    return hashlib.sha256(raw).hexdigest()


def _ident(raw):
    return {"bytes": len(raw), "sha256": _sha(raw)}


def _records(report):
    mass = report["site_envelope"]["rectangles"]
    layout = report["rectangles"]
    rows = [
        ("PARCELA", "parcel", mass["parcel"]),
        ("ENVOLVENTE", "envelope", mass["envelope"]),
        ("HUELLA EDIFICIO", "building", mass["footprint"]),
        *((f"U{u['unit_index']:03d}", "unit", {k:u[k] for k in ("x","y","width","depth")})
          for u in layout["units"]),
        ("BANDA PEATONAL", "aisle", layout["aisle"]),
    ]
    if layout["parking"] is not None:
        rows.append(("ESTACIONAMIENTO DECLARADO", "parking", layout["parking"]))
    if not 5 <= len(rows) <= 105 or len({x[0] for x in rows}) != len(rows):
        raise ValueError("Inventario conceptual de rectángulos inválido.")
    for _, _, rect in rows:
        x,y,w,d = (rect[k] for k in ("x","y","width","depth"))
        if not all(math.isfinite(v) for v in (x,y,w,d)) or not (x+w>x and y+d>y):
            raise ValueError("Rectángulo no representable.")
    return rows


def _vertices(rect):
    x,y,w,d = (rect[k] for k in ("x","y","width","depth"))
    return [(x,y),(x+w,y),(x+w,y+d),(x,y+d)]


def _provenance_text(source_status, parent_scenario_sha256):
    return ("ORIGEN DECLARADO: "+SOURCE_STATUS_TEXT[source_status],
            "ESCENARIO PADRE SHA256 DECLARADO (NO REVALIDADO) "+parent_scenario_sha256)


def _dxf(rows, digest, source_status, parent_scenario_sha256):
    import ezdxf
    from ezdxf.enums import TextEntityAlignment

    doc = ezdxf.new("R2018")
    doc.units = 6  # metres, not a drawing scale or geospatial CRS.
    for layer,aci,_,_ in PALETTE.values():
        doc.layers.new(layer,dxfattribs={"color":aci})
    doc.layers.new(ANNOTATION_LAYER,dxfattribs={"color":7})
    model = doc.modelspace()
    for label,role,r in rows:
        model.add_lwpolyline(_vertices(r),close=True,dxfattribs={"layer":PALETTE[role][0]})
        # One fully editable ID at the conceptual rectangle centroid. This is
        # annotation, not a new architectural/geometric assertion.
        h = min(r["depth"]*.18,r["width"]/(max(len(label),1)*1.15))
        e = model.add_text(label,height=h,dxfattribs={"layer":ANNOTATION_LAYER})
        e.set_placement((r["x"]+r["width"]/2,r["y"]+r["depth"]/2),align=TextEntityAlignment.MIDDLE_CENTER)
    parcel = rows[0][2]
    h = max(parcel["width"],parcel["depth"])/120
    for i, text in enumerate((WARNING,"COORDENADAS LOCALES / METROS",
                              "SUPUESTOS SHA256 "+digest,*_provenance_text(source_status,parent_scenario_sha256))):
        model.add_text(text,height=h,dxfattribs={"layer":ANNOTATION_LAYER,
                                               "insert":(0,parcel["depth"]+(i+1)*h*2)})
    stream = io.StringIO()
    doc.write(stream)
    return stream.getvalue().encode(doc.output_encoding)


def _pdf_transform(rows):
    from reportlab.lib.pagesizes import A3, landscape

    W,H = landscape(A3)
    parcel = rows[0][2]
    available_w,available_h = W-100,H-260
    scale = min(available_w/parcel["width"],available_h/parcel["depth"])
    origin_x = 50+(available_w-scale*parcel["width"])/2
    origin_y = 75+(available_h-scale*parcel["depth"])/2
    transform = {"page_width_pt":W,"page_height_pt":H,
                 "uniform_pt_per_local_m":scale,"origin_x_pt":origin_x,"origin_y_pt":origin_y}
    # Refuse depiction of a sub-resolution rectangle rather than hide it, or
    # secretly change its dimensions to fit a fixed physical output page.
    if not math.isfinite(scale) or scale<=0 or any(
        min(r["width"]*scale,r["depth"]*scale)<MIN_RECT_PT for _,_,r in rows
    ):
        raise ValueError("Un rectángulo no es representable en el esquema PDF A3 sin alterar la escala relativa.")
    return transform


def _page_rect(rect, transform):
    s = transform["uniform_pt_per_local_m"]
    return (transform["origin_x_pt"]+rect["x"]*s,
            transform["origin_y_pt"]+rect["y"]*s,
            rect["width"]*s,rect["depth"]*s)


def _pdf(rows, digest, transform, source_status, parent_scenario_sha256):
    from reportlab.pdfgen.canvas import Canvas

    W,H = transform["page_width_pt"],transform["page_height_pt"]
    buf = io.BytesIO()
    c = Canvas(buf,pagesize=(W,H),pageCompression=1,invariant=1)
    c.setTitle(f"{brand.NAME} Plus | Esquema comercial experimental")
    c.setAuthor(f"{brand.NAME} Plus - esquema de supuestos")
    c.setSubject(WARNING)

    def header(title):
        c.setFont("Helvetica-Bold",18);c.setFillColorRGB(.55,.08,.08)
        c.drawString(50,H-38,WARNING)
        c.setFont("Helvetica-Bold",14);c.setFillColorRGB(.12,.12,.12)
        c.drawString(50,H-62,title)
        c.setFont("Helvetica",10)
        c.drawString(50,H-80,"COORDENADAS LOCALES / METROS | Supuestos SHA256 "+digest)
        source_line,parent_line=_provenance_text(source_status,parent_scenario_sha256)
        c.setFont("Helvetica-Bold",11);c.setFillColorRGB(.55,.08,.08)
        c.drawString(50,H-95,source_line)
        c.setFont("Helvetica",10);c.setFillColorRGB(.12,.12,.12)
        c.drawString(50,H-110,parent_line)

    header(f"{brand.NAME} Plus | Opcion conceptual de fila comercial")
    c.setFont("Helvetica",11);c.drawString(50,H-128,
        "Ajuste uniforme a pagina, no escala constructiva. Contornos coincidentes pueden superponerse.")
    # Text-only legend, independent of geometry paths and no invented symbols.
    for i, (role,(_,_,rgb,_)) in enumerate(PALETTE.items()):
        c.setFillColorRGB(*rgb);c.setFont("Helvetica-Bold",10)
        c.drawString(50+i*(W-100)/6,H-153,role.upper())
    for label,role,rect in rows:
        _,_,rgb,dash=PALETTE[role]
        x,y,w,d=_page_rect(rect,transform)
        c.setStrokeColorRGB(*rgb);c.setLineWidth(.7)
        c.setDash(dash)
        c.rect(x,y,w,d,stroke=1,fill=0)
    c.setDash(())
    # Unit IDs in the diagram only when legible; every ID and coordinate is
    # printed in the complete paginated inventory below, including tiny units.
    for label,role,rect in rows:
        if role!="unit":continue
        x,y,w,d=_page_rect(rect,transform)
        max_width=c.stringWidth(label,"Helvetica",1)
        h=min(11,d*.5,w/(max_width*1.1))
        if h>=5:
            c.setFillColorRGB(.08,.25,.29);c.setFont("Helvetica",h)
            c.drawCentredString(x+w/2,y+d/2-h*.3,label)
    c.setFillColorRGB(.12,.12,.12);c.setFont("Helvetica",10)
    c.drawString(50,40,"Inventario de todos los rectangulos y etiquetas en paginas siguientes. No hay verificacion de terreno real.")
    c.showPage()

    def literal(v):
        return str(v)

    per_page=46
    for off in range(0,len(rows),per_page):
        header("Inventario literal de rectangulos locales (m)")
        c.setFont("Helvetica-Bold",10);c.drawString(50,H-136,"ID / ROL")
        c.drawString(340,H-136,"X / Y / ANCHO / PROFUNDIDAD (m)")
        c.setFont("Helvetica",10)
        for i,(label,role,r) in enumerate(rows[off:off+per_page]):
            yy=H-156-i*14
            c.drawString(50,yy,label+" / "+role)
            c.drawString(340,yy," / ".join(literal(r[k]) for k in ("x","y","width","depth")))
        c.drawString(50,40,"No es plano de especialidad, permiso, diseno profesional ni cuadro de superficies vendibles.")
        c.showPage()
    c.save()
    return buf.getvalue()


def _verify_dxf(raw, rows, digest, source_status, parent_scenario_sha256):
    import ezdxf

    doc=ezdxf.read(io.StringIO(raw.decode("utf-8")))
    entities=list(doc.modelspace())
    polylines=[e for e in entities if e.dxftype()=="LWPOLYLINE"]
    text=[e for e in entities if e.dxftype()=="TEXT"]
    if (doc.units!=6 or len(entities)!=len(polylines)+len(text)
            or len(polylines)!=len(rows) or len(text)!=len(rows)+5):
        raise ValueError("DXF conceptual no reproduce exactamente el inventario.")
    for layer in [*(v[0] for v in PALETTE.values()), ANNOTATION_LAYER]:
        table=doc.layers.get(layer)
        if table.is_off() or table.is_frozen() or table.is_locked() or not table.dxf.plot:
            raise ValueError("DXF conceptual contiene una capa oculta o no editable.")
    for line,(_,role,r) in zip(polylines,rows):
        if (line.dxf.layer!=PALETTE[role][0] or line.dxf.flags!=1
                or line.dxf.const_width!=0 or line.dxf.elevation!=0
                or tuple(line.dxf.extrusion)!=(0,0,1) or line.dxf.invisible
                or any(any(v!=0 for v in p[2:]) for p in line.get_points("xyseb"))
                or [tuple(x) for x in line.get_points("xy")]!=_vertices(r)):
            raise ValueError("DXF conceptual no reproduce exactamente los rectángulos.")
    expected=[label for label,_,_ in rows]+[WARNING,"COORDENADAS LOCALES / METROS","SUPUESTOS SHA256 "+digest,
                                           *_provenance_text(source_status,parent_scenario_sha256)]
    if [e.dxf.text for e in text]!=expected or any(
        e.dxf.layer!=ANNOTATION_LAYER or e.dxf.height<=0 or e.dxf.invisible for e in text
    ):
        raise ValueError("DXF conceptual no reproduce exactamente las etiquetas.")


def _verify_pdf(raw, rows, digest, transform, source_status, parent_scenario_sha256):
    import fitz

    with fitz.open(stream=raw,filetype="pdf") as pdf:
        if len(pdf)!=1+math.ceil(len(rows)/46) or len(pdf)>4:
            raise ValueError("PDF conceptual no reproduce la paginación.")
        page=pdf[0]
        if abs(page.rect.width-transform["page_width_pt"])>PDF_COORD_TOL_PT or abs(
            page.rect.height-transform["page_height_pt"]
        )>PDF_COORD_TOL_PT:
            raise ValueError("PDF conceptual no reproduce el papel declarado.")
        actual=page.get_drawings(extended=True)
        if len(actual)!=len(rows):
            raise ValueError("PDF conceptual perdió o agregó rectángulos.")
        for drawing,(_,role,r) in zip(actual,rows):
            if (drawing["type"]!="s" or drawing["level"]!=0 or drawing["stroke_opacity"]!=1
                    or abs(drawing["width"]-.7)>1e-5 or len(drawing["items"])!=1 or drawing["items"][0][0]!="re"):
                raise ValueError("PDF conceptual no reproduce los caminos rectangulares.")
            seen=tuple(drawing["items"][0][1])
            x,y,w,d=_page_rect(r,transform)
            H=transform["page_height_pt"]
            expected=(x,H-y-d,x+w,H-y)
            if (any(abs(a-b)>PDF_COORD_TOL_PT for a,b in zip(seen,expected))
                    or seen[2]<=seen[0] or seen[3]<=seen[1]
                    or any(abs(a-b)>1e-5 for a,b in zip(drawing["color"],PALETTE[role][2]))):
                raise ValueError("PDF conceptual no reproduce geometría, escala relativa o capa de presentación.")
        texts=[]
        for i,p in enumerate(pdf):
            traces=p.get_texttrace()
            if (p.get_images() or list(p.annots() or ()) or p.get_links()
                    or (i and p.get_drawings(extended=True))
                    or any(span["type"]!=0 or span["opacity"]!=1 for span in traces)):
                raise ValueError("PDF conceptual contiene contenido adicional no declarado.")
            t=p.get_text()
            if WARNING not in t or digest not in t or "METROS" not in t:
                raise ValueError("PDF conceptual perdió aviso o identificación de supuestos.")
            for literal in (WARNING,*_provenance_text(source_status,parent_scenario_sha256)):
                observed=[span for span in traces
                          if "".join(chr(c[0]) for c in span["chars"])==literal]
                if not (len(observed)==1 and observed[0]["type"]==0 and observed[0]["opacity"]==1
                        and p.rect.contains(fitz.Rect(observed[0]["bbox"]))):
                    raise ValueError("PDF conceptual perdió advertencia o procedencia declarada visible.")
            texts.append(t)
        from reportlab.pdfbase.pdfmetrics import stringWidth
        inline=[]
        for label,role,r in rows:
            if role=="unit":
                _,_,w,d=_page_rect(r,transform)
                if min(11,d*.5,w/(stringWidth(label,"Helvetica",1)*1.1))>=5:
                    inline.append(label)
        expected_page1=[WARNING,f"{brand.NAME} Plus | Opcion conceptual de fila comercial",
                        "COORDENADAS LOCALES / METROS | Supuestos SHA256 "+digest,
                        *_provenance_text(source_status,parent_scenario_sha256),
                        "Ajuste uniforme a pagina, no escala constructiva. Contornos coincidentes pueden superponerse.",
                        *(r.upper() for r in PALETTE),*inline,
                        "Inventario de todos los rectangulos y etiquetas en paginas siguientes. No hay verificacion de terreno real."]
        if texts[0].splitlines()!=expected_page1:
            raise ValueError("PDF conceptual no reproduce las etiquetas de presentación exactas.")
        for i,t in enumerate(texts[1:]):
            expected=[]
            for label,role,r in rows[i*46:(i+1)*46]:
                expected.extend([label+" / "+role," / ".join(str(r[k]) for k in ("x","y","width","depth"))])
            lines=t.splitlines()
            header=[WARNING,"Inventario literal de rectangulos locales (m)",
                    "COORDENADAS LOCALES / METROS | Supuestos SHA256 "+digest,
                    *_provenance_text(source_status,parent_scenario_sha256),
                    "ID / ROL","X / Y / ANCHO / PROFUNDIDAD (m)"]
            if (lines[:7]!=header or lines[7:-1]!=expected
                    or lines[-1]!="No es plano de especialidad, permiso, diseno profesional ni cuadro de superficies vendibles."):
                raise ValueError("PDF conceptual no reproduce el inventario literal completo.")


def export_retail_concept(site: dict, program: dict, source_status: str, parent_scenario_sha256: str) -> bytes:
    """Return a bounded ZIP of independently re-read conceptual geometry.

    No input source artifact, disk write, external access or authority. Invalid
    or blocked inputs raise ValueError before any archive is produced.
    """
    if type(source_status) is not str or source_status not in SOURCE_STATUS_TEXT:
        raise ValueError("source_status: se requiere declaración synthetic u operator_declared.")
    if type(parent_scenario_sha256) is not str or re.fullmatch(r"[0-9a-f]{64}",parent_scenario_sha256) is None:
        raise ValueError("parent_scenario_sha256: se requiere SHA-256 declarado exacto en minúsculas.")
    report=evaluate_retail_layout(site,program)
    if report["status"]!="layout_ready":
        raise ValueError("Composición conceptual bloqueada; no se genera ningún archivo.")
    assumptions={"site":report["site_envelope"]["assumptions"],"program":report["program"]}
    digest=_sha(_canonical(assumptions))
    rows=_records(report)
    transform=_pdf_transform(rows)
    dxf,pdf=_dxf(rows,digest,source_status,parent_scenario_sha256),_pdf(rows,digest,transform,source_status,parent_scenario_sha256)
    if sum(map(len,(dxf,pdf)))>MAX_BYTES or not dxf or not pdf:
        raise ValueError("Archivos conceptuales exceden el límite.")
    _verify_dxf(dxf,rows,digest,source_status,parent_scenario_sha256)
    _verify_pdf(pdf,rows,digest,transform,source_status,parent_scenario_sha256)
    manifest={
        "schema":SCHEMA,"status":"conceptual_draft_review_required","warning":WARNING,
        "assumptions":assumptions,"assumptions_sha256":digest,
        "source_status":source_status,"parent_scenario_sha256":parent_scenario_sha256,
        "layout_sha256":_sha(_canonical(report)),
        "coordinate_units":"m","coordinate_space":"declared_local_not_georeferenced",
        "counts":{"rectangles":len(rows),"units":report["program"]["unit_count"],
                  "parking_rectangles":int(report["rectangles"]["parking"] is not None)},
        "layers":{role:values[0] for role,values in PALETTE.items()},
        "annotation_layer":ANNOTATION_LAYER,
        "pdf_display_transform":transform,
        "artifacts":{DXF_NAME:_ident(dxf),PDF_NAME:_ident(pdf)},
        "editable_dxf_geometry_reread":True,"pdf_rectangles_reread":True,
        "source_cad_bim_read":False,"survey_verified":False,"georeferencing_verified":False,
        "professional_approval":False,"submission_performed":False,
        "limitations":[*report["site_envelope"]["limitations"],*report["limitations"],*LIMITATIONS],
    }
    manifest["manifest_sha256"]=_sha(_canonical(manifest))
    raw=_canonical(manifest)
    if len(raw)+len(dxf)+len(pdf)>MAX_BYTES:
        raise ValueError("Paquete conceptual excede el límite.")
    out=io.BytesIO()
    with zipfile.ZipFile(out,"w",compression=zipfile.ZIP_DEFLATED) as archive:
        for name,data in (("manifest.json",raw),(DXF_NAME,dxf),(PDF_NAME,pdf)):
            entry=zipfile.ZipInfo(name,date_time=(2000,1,1,0,0,0))
            entry.compress_type=zipfile.ZIP_DEFLATED
            entry.external_attr=0o600<<16
            archive.writestr(entry,data)
    blob=out.getvalue()
    if len(blob)>MAX_BYTES:
        raise ValueError("Paquete conceptual excede el límite.")
    return blob
