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
        "insert":prepared["content_signature_component"].get("draft_warning_insert_mm",[15.,ph-10.]),"height":2.5,"rotation":0.,"width":1.,"oblique":0.,"halign":0,"valign":0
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


def _combined_pdf_resources(doc,page):
    """Only the actual plain-page resource profile emitted by this compiler."""
    def ref(obj,key):
        kind,value=doc.xref_get_key(obj,key)
        require(kind=="xref" and re.fullmatch(r"[1-9][0-9]* 0 R",value),"Recursos de papelería PDF no admitidos.")
        x=int(value.split()[0]);require(0<x<doc.xref_length(),"Referencia PDF fuera de límites.")
        return x
    def keys(obj,names):
        require(set(doc.xref_get_keys(obj))==set(names),"Recursos de papelería PDF no admitidos.")
    root=doc.pdf_catalog();keys(root,("Type","Pages"))
    require(doc.xref_get_key(root,"Type")==("name","/Catalog"),"Catálogo PDF no admitido.")
    pages=ref(root,"Pages");keys(pages,("Type","Count","Kids"))
    require(doc.xref_get_key(pages,"Type")==("name","/Pages") and doc.xref_get_key(pages,"Count")==("int","1")
            and re.fullmatch(r"\[\s*"+str(page.xref)+r"\s+0 R\s*\]",doc.xref_get_key(pages,"Kids")[1]),"Árbol de página PDF no admitido.")
    keys(page.xref,("Type","MediaBox","Rotate","Resources","Parent","Contents"))
    require(doc.xref_get_key(page.xref,"Type")==("name","/Page") and ref(page.xref,"Parent")==pages and not page.rotation and not doc.needs_pass,
            "Página PDF no admitida.")
    resources=ref(page.xref,"Resources");keys(resources,("Font",))
    kind,value=doc.xref_get_key(resources,"Font")
    require(kind=="dict" and re.fullmatch(r"<<\s*/helv\s+[1-9][0-9]* 0 R\s*>>",value),"Fuentes PDF no admitidas.")
    font=ref(resources,"Font/helv");keys(font,("Type","Subtype","BaseFont","Encoding"))
    require([doc.xref_get_key(font,k) for k in ("Type","Subtype","BaseFont","Encoding")]==
            [("name","/Font"),("name","/Type1"),("name","/Helvetica"),("name","/WinAnsiEncoding")],"Fuente PDF sustituida o no admitida.")


def _combined_pdf_streams(doc,page):
    contents=page.get_contents()
    require(isinstance(contents,list) and 1<=len(contents)<=16000 and len(set(contents))==len(contents),"Inventario de contenido PDF no admitido.")
    result=[];total=0
    for x in contents:
        require(type(x) is int and 0<x<doc.xref_length() and doc.xref_is_stream(x),"Contenido PDF no admitido.")
        # No external stream file, custom filter chains or decode params.
        require(set(doc.xref_get_keys(x))<= {"Length","Filter"} and doc.xref_get_key(x,"Filter") in (("null","null"),("name","/FlateDecode")),
                "Flujo de papelería PDF no admitido.")
        stream=doc.xref_stream(x)
        require(isinstance(stream,bytes) and 0<len(stream)<=32*1024**2,"Flujo PDF fuera de límites.")
        total+=len(stream);require(total<=32*1024**2,"Contenido PDF fuera de límites.")
        result.append(stream)
    return result


def _combined_model_stream(stream,expected_lines):
    from app.core.native_pdf_vectors import MAX_LINES
    from app.core.plan_compiler import PDF_COLORS
    # Exact grammar emitted by append_explicit_lines. No clipping, forms,
    # graphics-state, text, fills, transforms, masks or extra paint commands.
    headers={("q "+ " ".join(f"{v:.8f}" for v in color)+f" RG {0.7 if role=='arquitectura' else 0.85:.2f} w").encode()
             for role,color in PDF_COLORS.items()}
    decimal=rb"-?(?:0|[1-9][0-9]{0,15})\.[0-9]{8}"
    line=re.compile(decimal+b" "+decimal+b" m "+decimal+b" "+decimal+b" l")
    count=0;opened=False;used=set();in_group=0
    require(stream.endswith(b"\n"),"Flujo de modelo PDF no admitido.")
    for row in stream.split(b"\n")[:-1]:
        if not opened:
            require(row in headers and row not in used,"Comando de modelo PDF no admitido.")
            used.add(row);opened=True;in_group=0
        elif row==b"S Q":
            require(in_group>0,"Grupo de modelo PDF vacío.")
            opened=False
        else:
            require(line.fullmatch(row) is not None,"Comando de modelo PDF no admitido.")
            count+=1;in_group+=1;require(count<=MAX_LINES,"Trazos de modelo PDF fuera de límites.")
    require(not opened and count==expected_lines and count>0,"Inventario de trazos PDF no coincide.")


def _assert_combined_pdf_streams(actual,oracle,frame_oracle,sheet):
    """Raw stationery/room text streams and resource bound; native vectors
    remain independently checked against DXF endpoints elsewhere."""
    require(len(actual)==len(oracle)==1,"Número de páginas PDF no admitido.")
    a,b=actual[0],oracle[0]
    _combined_pdf_resources(actual,a);_combined_pdf_resources(oracle,b)
    require(all(actual.xref_get_key(a.xref,k)==oracle.xref_get_key(b.xref,k) for k in ("MediaBox","Rotate")),"Marco de página PDF difiere de papelería exacta.")
    a_streams=_combined_pdf_streams(actual,a);b_streams=_combined_pdf_streams(oracle,b)
    if frame_oracle is None:
        prefix=len(b_streams)
    else:
        frame=_combined_pdf_streams(frame_oracle,frame_oracle[0]);prefix=len(frame)
        require(b_streams[:prefix]==frame,"Oráculo de papelería PDF no coincide.")
    require(len(a_streams)==len(b_streams)+1 and a_streams[:prefix]==b_streams[:prefix]
            and a_streams[prefix+1:]==b_streams[prefix:],"Texto o papelería PDF no reproduce los flujos exactos de la plantilla.")
    _combined_model_stream(a_streams[prefix],sheet["segments"])


def assert_pdf_stationery(pdf,level,sheet,prepared,config):
    """Independent generated text/stationery oracle, not pixel/print proof."""
    import fitz
    from app.core import plan_compiler as compiler,office_titleblock as tb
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
        if prepared["preview"]["template"]["schema"]==tb.COMBINED_SCHEMA:
            frame=None
            try:
                if labels:
                    frame=fitz.open(stream=compiler.generate_pdf([],level["extent_m"],l["level"],sheet["discipline"],config["scale"],
                        l["section_z"],l["band_bottom"],l["band_top"],config["paper"],labels=(),
                        sheet_meta=sheet["sheet_metadata"],native=prepared),filetype="pdf")
                _assert_combined_pdf_streams(actual,wanted,frame,sheet)
            finally:
                if frame is not None:frame.close()
        a,b=actual[0],wanted[0]
        require(not a.get_image_info() and not a.get_links() and not list(a.annots() or ()) and not list(a.widgets() or ()),
                "Objetos PDF no declarados en primera emisión.")
        require(text(a)==text(b) and paint(a)==paint(b) and stationery(a)==stationery(b),
                "Texto o papelería PDF de primera emisión no reproduce plantilla y etiquetas declaradas.")
