"""Exact emitted model-space source-tag inventory for a first issue only.

Historical reissue intentionally retains prior STEP tags; it must not use
this current-source-specific first-issue assertion.
"""
from collections import Counter
import re

GUID=re.compile(r"[0-3][0-9A-Za-z_$]{21}\Z")
SHA=re.compile(r"[a-f0-9]{64}\Z")


def require(ok,msg):
    if not ok:raise ValueError(msg)


def expected(level,discipline):
    report={r["discipline"]:r for r in level["source_models"]}
    roles={"arquitectura",discipline}
    require(roles<=set(report),"Fuentes de lámina incompletas.")
    counts=Counter()
    def key(kind,layer,digest,guid,step):
        require(isinstance(digest,str) and SHA.fullmatch(digest) and isinstance(guid,str) and GUID.fullmatch(guid)
                and type(step) is int and 0<step<=2147483647,"Identidad de elemento IFC emitido no verificable.")
        return kind,layer,digest,guid,step
    for role in sorted(roles):
        r=report[role];seen_guid=set();seen_step=set()
        for e in r["provenance"]:
            guid,step=e["guid"],e["step_id"]
            require(guid not in seen_guid and step not in seen_step and type(e["segments"]) is int and e["segments"]>0,
                    "Identidad IFC emitida ambigua.")
            seen_guid.add(guid);seen_step.add(step)
            counts[key("LINE",role+"_"+e["type"].upper(),r["sha256"],guid,step)]+=e["segments"]
    outside={w["guid"] for w in level["warnings"] if w.get("reason")=="room_label_outside_sheet_geometry"}
    seen=set()
    for room in report["arquitectura"]["room_labels"]:
        if room["guid"] in outside:continue
        require(room["guid"] not in seen and room["source_sha256"]==report["arquitectura"]["sha256"],"Etiqueta IFC emitida ambigua.")
        seen.add(room["guid"])
        counts[key("TEXT","ARQUITECTURA_ROOM_TAGS",room["source_sha256"],room["guid"],room["step_id"])]+=2
    return counts


def assert_sheet(doc,level,sheet):
    expected_counts=expected(level,sheet["discipline"])
    require(sum(n for key,n in expected_counts.items() if key[0]=="LINE")==sheet["segments"]
            and sum(n for key,n in expected_counts.items() if key[0]=="TEXT")==2*sheet["room_labels"],"Inventario de procedencia IFC difiere de lámina.")
    actual=Counter()
    for e in doc.modelspace():
        tags=list(e.get_xdata("ARQUITECT"))
        require([t.code for t in tags]==[1000,1000,1071],"Vínculo IFC de entidad inválido.")
        actual[(e.dxftype(),e.dxf.layer,*[t.value for t in tags])]+=1
    require(actual==expected_counts,"Etiquetas exactas SHA/GUID/STEP de primera emisión no reproducen fuente.")


def assert_paper(doc,layout,sheet,prepared):
    """First-generation paper space has an exact, small graphical inventory."""
    from app.core import office_titleblock as tb
    from app.core.office_sheet_composition import DRAFT
    audit=sheet["native_titleblock"];p=prepared["preview"];ir=p["template"];pw,ph=ir["paper_mm"]
    require({l.name for l in doc.layouts}=={"Model","Layout1","LAMINA"} and not len(doc.layouts.get("Layout1")),
            "Layouts adicionales de primera emisión no admitidos.")
    entities=list(layout)
    require(Counter(e.dxftype() for e in entities)==Counter({"VIEWPORT":2,"TEXT":1,"INSERT":1}),
            "Entidades de papel adicionales o ausentes en primera emisión.")
    views=layout.query("VIEWPORT")
    require(sum(v.dxf.id==1 and v.dxf.status==1 and v.dxf.layer=="VIEWPORTS" for v in views)==1
            and sum(v.dxf.id==3 and v.dxf.status==2 and v.dxf.flags==16384 and v.dxf.layer=="VIEWPORTS" for v in views)==1,
            "Inventario de viewport de primera emisión no admitido.")
    draft=layout.query("TEXT")[0];tb._no_extras(draft)
    require(draft.dxf.text==DRAFT and draft.dxf.layer=="0" and tb._text_geometry(doc,draft.dxf,draft)=={
        "insert":[15.,ph-10.],"height":2.5,"rotation":0.,"width":1.,"oblique":0.,"halign":0,"valign":0
    } and tb._appearance(doc,draft)=={"color":7,"lineweight":25},"Aviso de borrador de primera emisión alterado.")
    ins=layout.query("INSERT")[0];tb._no_extras(ins);d=ins.dxf
    expected_name="OFFICE_"+p["confirmation_sha256"][:16].upper()
    require(d.name==expected_name and d.layer=="0" and d.xscale==d.yscale==d.zscale==1
            and d.rotation==0 and d.row_count==d.column_count==1 and d.row_spacing==d.column_spacing==0
            and d.extrusion.isclose((0,0,1)) and tb._appearance(doc,ins)=={"color":7,"lineweight":25},
            "Transformación de viñeta nativa de primera emisión no admitida.")
    for attr in ins.attribs:
        tb._no_extras(attr)
        require(attr.dxf.flags==0,"Atributo de primera emisión oculto o especial.")
    require({b.name for b in doc.blocks}=={"*Model_Space","*Paper_Space","*Paper_Space0",expected_name},
            "Bloques ajenos a primera emisión.")
    # Fresh compiler output has exactly three original graphical paper-space
    # entities before adding the office block, regardless of model geometry.
    require(type(audit["original_entities_verified"]) is int and audit["original_entities_verified"]==len(doc.modelspace())+3
            and type(audit["editable_attributes"]) is int and audit["editable_attributes"]==len(ins.attribs),
            "Conteo declarado de entidades/atributos de primera emisión contradictorio.")


def assert_pdf_stationery(pdf,level,sheet,prepared,config):
    """Independent generated text/stationery oracle, not pixel/print proof."""
    import fitz
    from app.core import plan_compiler as compiler
    from app.core.native_pdf_vectors import TOL,MAX_DRAWING_PATHS
    room_source=next(r for r in level["source_models"] if r["discipline"]=="arquitectura")
    outside={w["guid"] for w in level["warnings"] if w.get("reason")=="room_label_outside_sheet_geometry"}
    labels=[r for r in room_source["room_labels"] if r["guid"] not in outside]
    l=level["level"]
    # Rendering only replayed metadata/template and admitted room labels yields
    # the exact expected text/stationery; no native geometry processing here.
    oracle=compiler.generate_pdf([],level["extent_m"],l["level"],sheet["discipline"],config["scale"],
        l["section_z"],l["band_bottom"],l["band_top"],config["paper"],labels=labels,
        sheet_meta=sheet["sheet_metadata"],native=prepared)
    rect=prepared["content_signature_component"]["viewport_rect_mm"];ph=prepared["preview"]["template"]["paper_mm"][1]
    x1,y1,x2,y2=(rect[0]*compiler.PT,(ph-rect[3])*compiler.PT,rect[2]*compiler.PT,(ph-rect[1])*compiler.PT)
    def stationery(page):
        paths=page.get_drawings();require(len(paths)<=MAX_DRAWING_PATHS,"Trayectos de papelería PDF fuera de límites.")
        return [{k:v for k,v in path.items() if k!="seqno"} for path in paths
                if path["rect"].x1<x1-TOL or path["rect"].x0>x2+TOL or path["rect"].y1<y1-TOL or path["rect"].y0>y2+TOL]
    def text(page):
        return [(line["dir"],span) for block in page.get_text("dict",flags=fitz.TEXTFLAGS_DICT & ~fitz.TEXT_PRESERVE_IMAGES)["blocks"]
                if block["type"]==0 for line in block["lines"] for span in line["spans"]]
    def paint(page):
        # Text extraction alone can see invisible/transparent glyphs; compare
        # the native text trace to the independently emitted stationery.
        fields=("type","opacity","layer","font","chars","color","size","dir","wmode")
        return [tuple(span.get(k) for k in fields) for span in page.get_texttrace()]
    with fitz.open(stream=pdf,filetype="pdf") as actual,fitz.open(stream=oracle,filetype="pdf") as wanted:
        a,b=actual[0],wanted[0]
        require(not a.get_image_info() and not a.get_links() and not list(a.annots() or ()) and not list(a.widgets() or ()),
                "Objetos PDF no declarados en primera emisión.")
        require(text(a)==text(b) and paint(a)==paint(b) and stationery(a)==stationery(b),
                "Texto o papelería PDF de primera emisión no reproduce plantilla y etiquetas declaradas.")
