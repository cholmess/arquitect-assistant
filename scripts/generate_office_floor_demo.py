"""Original fictional office-like source solids + neutral stationery.

No external source files, model inference, installations, functional design,
drawing production or confirmation. Optional QA uses separate native workflow.
"""
import argparse
from pathlib import Path
import sys
import uuid

ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/"scripts"),str(ROOT/"backend")]
from drawing_production_work_order import destination
from generate_mixed_native_training import write_new_private_dir,write_training_dxf
from app.core import drawing_production_work_order as work
from app.core import office_titleblock as tb,office_sheet_composition as office

MODEL="demo-patio-floor.ifc"
TEMPLATE="demo-patio-paper.dxf"
LAYOUT="DEMO_A3"
LEVEL="Fictional floor"
PROJECT={"project_code":"DEMO-PATIO","project_title":"Patio Norte - ficticio","office":"Taller de ejemplo","purpose":"FICTICIO NO CONSTRUIR"}
FRAME="Fictional authored local SI axes, no transform"
# x, y, length, width, orientation; deliberately drawn teaching shapes,
# not dimensions selected for a real lot, building, occupancy or compliance.
WALLS=[
    (0,0,6.8,.18,0),(9.2,0,6.8,.18,0),(0,8.82,16,.18,0),
    (.18,.18,8.64,.18,90),(16,.18,8.64,.18,90),
    (5.5,.18,3.0,.16,90),(5.5,5.4,3.42,.16,90),
    (10.6,.18,3.0,.16,90),(10.6,5.4,3.42,.16,90),
    (.18,4.4,3.82,.16,0),(6.8,4.4,2.8,.16,0),(11.9,4.4,3.92,.16,0),
]
# Isolated decorative markers are intentionally NOT circuit, installation,
# lighting design, sanitary design, furniture plan or specification.
MARKERS=[
    ("DEMO-L01",1.6,1.5,.35,.35),("DEMO-L02",7.0,1.5,.35,.35),
    ("DEMO-L03",12.1,1.5,.35,.35),("DEMO-L04",1.6,6.6,.35,.35),
    ("DEMO-L05",7.0,6.6,.35,.35),("DEMO-L06",12.1,6.6,.35,.35),
]
OBJECTS=[
    ("DEMO-O01",1.0,1.2,1.8,.65),("DEMO-O02",1.2,6.1,1.25,.7),
    ("DEMO-O03",6.8,1.15,1.7,.65),("DEMO-O04",6.8,6.1,1.7,.65),
    ("DEMO-O05",11.8,1.2,1.8,.7),("DEMO-O06",11.8,6.1,1.8,.7),
]


def make_ifc(revision="A"):
    if revision not in ("A","B"):raise ValueError("Explicit synthetic revision A or B required.")
    import ifcopenshell
    import ifcopenshell.api
    import numpy as np
    f=ifcopenshell.api.run("project.create_file",version="IFC4")
    def new(kind,name):return ifcopenshell.api.run("root.create_entity",f,ifc_class=kind,name=name)
    project=new("IfcProject","Patio Norte fictional example");site=new("IfcSite","Synthetic site")
    building=new("IfcBuilding","Synthetic floor assembly");storey=new("IfcBuildingStorey",LEVEL)
    unit=ifcopenshell.api.run("unit.add_si_unit",f,unit_type="LENGTHUNIT")
    ifcopenshell.api.run("unit.assign_unit",f,units=[unit])
    ctx=ifcopenshell.api.run("context.add_context",f,context_type="Model")
    body=ifcopenshell.api.run("context.add_context",f,context_type="Model",context_identifier="Body",target_view="MODEL_VIEW",parent=ctx)
    for parent,child in [(project,site),(site,building),(building,storey)]:
        ifcopenshell.api.run("aggregate.assign_object",f,products=[child],relating_object=parent)
        ifcopenshell.api.run("geometry.edit_object_placement",f,product=child,matrix=np.eye(4),is_si=True)
    storey.Elevation=0.
    by_view={"AR":[],"EL":[],"EQ":[]};pending=[]
    def solid(view,kind,tag,x,y,length,width,angle,z,height):
        e=new(kind,"Fictional teaching solid "+tag);e.Tag=tag
        rep=ifcopenshell.api.run("geometry.add_wall_representation",f,context=body,length=length,height=height,thickness=width)
        ifcopenshell.api.run("geometry.assign_representation",f,product=e,representation=rep)
        ifcopenshell.api.run("spatial.assign_container",f,products=[e],relating_structure=storey)
        matrix=np.eye(4)
        if angle==90:matrix[:2,:2]=[[0,-1],[1,0]]
        matrix[:3,3]=[x,y,z]
        ifcopenshell.api.run("geometry.edit_object_placement",f,product=e,matrix=matrix,is_si=True)
        bbox=[x-width,y,x,y+length] if angle==90 else [x,y,x+length,y+width]
        pending.append((view,e,tag,bbox))
    for n,(x,y,l,w,a) in enumerate(WALLS,1):solid("AR","IfcWall",f"DEMO-W{n:02}",x,y,l,w,a,0,2.8)
    # Authored electricity-themed decorative square icons on the demonstration
    # plane; no cables, routing, elevation assessment or installation meaning.
    for tag,x,y,l,w in MARKERS:
        # Revision B is independently authored by this fixture generator,
        # not a mutation or auto-reissue of prior source/native output.
        if revision=="B" and tag=="DEMO-L03":x+=1.0
        solid("EL","IfcLightFixture",tag,x,y,l,w,0,.1,.07)
    for tag,x,y,l,w in OBJECTS:solid("EQ","IfcFurnishingElement",tag,x,y,l,w,0,.1,.6)
    for rel in f.by_type("IfcRelContainedInSpatialStructure"):
        rel.RelatedElements=sorted(rel.RelatedElements,key=lambda e:e.id())
    for e in f.by_type("IfcRoot"):
        e.GlobalId=ifcopenshell.guid.compress(uuid.uuid5(uuid.NAMESPACE_URL,f"edivetra-patio-fiction-v1:{e.is_a()}:{e.id()}").hex)
    f.header.file_name.name=MODEL;f.header.file_name.time_stamp="2000-01-01T00:00:00"
    f.header.file_name.author=("Synthetic demonstration",);f.header.file_name.organization=("Synthetic demonstration",)
    f.header.file_name.authorization="SYNTHETIC NOT FOR CONSTRUCTION"
    for view,e,tag,bbox in pending:
        by_view[view].append({"occurrence":{"step_id":e.id(),"guid":e.GlobalId,"type":e.is_a()},
                              "literal_tag":tag,"authored_bbox_m":[round(q,8) for q in bbox]})
    return f.to_string().encode(),{"step_id":storey.id(),"guid":storey.GlobalId},by_view


def make_template():
    import ezdxf
    old=ezdxf.options.write_fixed_meta_data_for_testing
    try:
        ezdxf.options.write_fixed_meta_data_for_testing=True
        doc=ezdxf.new("R2018");doc.units=4
        paper=doc.layouts.new(LAYOUT);paper.page_setup(size=(420,297),units="mm")
        for layer in ("DEMO_FRAME","DEMO_TITLE","DEMO_GUIDE"):
            doc.layers.new(layer,dxfattribs={"plot":int(layer!="DEMO_GUIDE")})
        frame=paper.add_lwpolyline([(8,8),(412,8),(412,289),(8,289)],close=True,dxfattribs={"layer":"DEMO_FRAME"})
        grid=paper.add_lwpolyline([(255,8),(412,8),(412,58),(255,58)],close=True,dxfattribs={"layer":"DEMO_TITLE"})
        divider=paper.add_line((255,27),(412,27),dxfattribs={"layer":"DEMO_TITLE"})
        static_paper=paper.add_text("FICTICIO / NO CONSTRUIR",height=3,dxfattribs={"insert":(16,20),"layer":"DEMO_FRAME"})
        guide=paper.add_lwpolyline([(18,75),(402,75),(402,279),(18,279)],close=True,dxfattribs={"layer":"DEMO_GUIDE"})
        block=doc.blocks.new("DEMO_TITLEBLOCK")
        static=block.add_text("EDIVETRA DEMO",height=2.5,dxfattribs={"insert":(5,44)})
        specs=[("PROJ","project_title",(5,36)),("TITLE","title",(5,26)),("SHEET","sheet_id",(5,12)),
               ("REV","revision",(55,12)),("SCALE","scale",(83,12)),("LEVEL","level",(105,12)),("PURPOSE","purpose",(5,4))]
        for tag,role,xy in specs:block.add_attdef(tag,insert=xy,height=2.4,text="SAMPLE")
        ins=paper.add_blockref(block.name,(255,8),dxfattribs={"layer":"DEMO_TITLE"})
        ins.add_auto_attribs({tag:"SAMPLE" for tag,_,_ in specs})
        request={"schema":tb.COMBINED_SCHEMA,"layout":LAYOUT,"insert_handle":ins.dxf.handle,
                 "static_text_handles":[static.dxf.handle],"fields":[{"tag":t,"role":r} for t,r,_ in specs],
                 "paper_geometry_handles":[frame.dxf.handle,grid.dxf.handle,divider.dxf.handle],
                 "paper_static_text_handles":[static_paper.dxf.handle],"excluded_paper_handles":[guide.dxf.handle],
                 "confirm_blank_stationery":False,"confirm_paper_mm":False,
                 "confirm_standard_font_substitution":False,"confirm_discard_xdata":False}
        placement={"schema":office.COMBINED_PLACEMENT,"reserved_rect_mm":[254,7,413,59],
                   "viewport_rect_mm":[18,75,402,279],
                   "paper_reserved_rects_mm":[[7,7,413,9],[7,288,413,290],[7,7,9,290],[411,7,413,290],[254,7,413,59],[15,15,205,25]],
                   "draft_warning_insert_mm":[16,66],"confirm_reserved_area":False}
        return write_training_dxf(doc),request,placement
    finally:ezdxf.options.write_fixed_meta_data_for_testing=old


def files(revision="A"):
    source,storey,rows=make_ifc(revision);template,request,placement=make_template()
    specs=[("AR","architecture-cut","arquitectura","A-101","PLANTA FICTICIA"),("EL","decorative-electrical-markers","electricidad","E-101","MARCADORES FICTICIOS"),
           ("EQ","decorative-furnishing-objects","otra","Q-101","OBJETOS FICTICIOS")]
    choices=[]
    for vid,role,palette,sid,title in specs:
        view={"view_id":vid,"declared_role":role,"palette_role":palette,"storey":storey,
              "mode":"section" if vid=="AR" else "projection","plane_z":1.2,"band_bottom":0,
              "band_top":3 if vid=="AR" else 1.2,"selected_occurrences":[r["occurrence"] for r in rows[vid]],
              "context_view_ids":[] if vid=="AR" else ["AR"],
              "sheet":{"level":"NIVEL 1","discipline":palette,"sheet_id":sid,"title":title,"revision":"DEMO-R1" if revision=="B" and vid=="EL" else "DEMO-R0","date":"2000-01-01","prepared_by":"Synthetic operator"},
              "literal_tag_labels":[{"occurrence":r["occurrence"],"tag":r["literal_tag"],
                                     "placement":{"mode":"bbox_center_offset","offset_m":[-.3,.65]},"height_m":.12}
                                     for r in rows[vid]] if vid!="AR" else []}
        choices.append(view)
    index={"schema":"synthetic-office-floor-demo-index/v1","synthetic":True,"professional_approval":False,
           "source":{"name":MODEL,**work.ident(source)},"template":{"name":TEMPLATE,**work.ident(template)},
           "frame_declaration":{"reference":FRAME,"confirm_project_si_coordinates_no_transform":False},
           "paper":"A3","scale":50,"project":PROJECT,"storey":storey,"authored_shapes":rows,"views":choices,
           "template_request_choices":request,"placement_choices":placement}
    brief="""# Patio Norte · ensayo ficticio de producción documental

Los sólidos IFC, coordenadas, Tags y la papelería son inventados para mostrar
un flujo documental; no corresponden a una obra ni a un terreno. Los huecos
en muros y las cajas decorativas no constituyen una planta diseñada ni
ubicación especificada de equipamiento o luminarias. No contienen circuitos,
redes, dimensionamiento, cálculos, rutas, normativa o instalaciones.

Fuente única explícita: demo-patio-floor.ifc, nivel y coordenadas locales SI
declarados en SOURCE-INDEX.json. Revisar inventario, tres selecciones,
papelería neutral y cada campo. A3 1:50 fijo. AR: corte a z=1,2 m, banda
0–3 m. EL: proyección de marcadores cuadrados ficticios; EQ: proyección
de cajas decorativas; cada una por separado con contexto AR declarado
explícitamente, banda 0–1,2 m, Tags literales escogidos. No inferir roles,
objetos, contexto, instalaciones ni etiquetas.

El índice permite comprobar los STEP/GUID/clase y opciones literales
propuestas. Las confirmaciones de fuente, composición, papelería y marco
permanecen falsas. El generador no produce una receta confirmada, un plan,
láminas, recibos ni aprobación. Usar el flujo nativo existente y revisar
el plan exacto antes de otra confirmación explícita. Siempre conservar
el aviso FICTICIO / NO CONSTRUIR y BORRADOR DOCUMENTAL.
"""
    if revision=="B":
        index["synthetic_revision"]="B"
        brief+="\n**Revisión B:** nueva fuente ficticia creada independientemente, marcador DEMO-L03 desplazado +1 m en X; EL declara revisión DEMO-R1. Los demás sólidos, IDs, fuentes de marco y decisiones de lámina se mantienen. No implica autorización de reemisión ni copia anterior.\n"
    return {MODEL:source,TEMPLATE:template,"SOURCE-INDEX.json":work.canonical(index),"LEEME.md":brief.encode("utf-8")}


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--out",required=True,type=Path);p.add_argument("--revision",choices=("A","B"),default="A")
    a=p.parse_args()
    try:
        import os
        check=destination(a.out,work.require);os.close(check)
        write_new_private_dir(a.out,files(a.revision))
    except (ValueError,OSError,TypeError,KeyError) as exc:p.exit(1,"Demo generation refused: "+str(exc)[:240]+"\n")
    print("Original fictional inputs only; no plan, native drafts, confirmation or approval.")


if __name__=="__main__":main()
