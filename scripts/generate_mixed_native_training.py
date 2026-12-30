"""Generate original synthetic IFC/DXF inputs for the explicit mixed-view training.

No user files are read. No plan, confirmed order, output drawing or approval.
Optional exemplars are unconfirmed review material for this generated fixture.
"""
import argparse
import io
import json
import os
from pathlib import Path
import sys
import uuid

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"backend"))
from drawing_production_work_order import open_directory,destination
from app.core import drawing_production_work_order as work
from app.core import declared_ifc_native as native, office_titleblock as tb
from app.core import office_sheet_composition as office

MODEL="training-mixed.ifc"
TEMPLATE="training-paper.dxf"
LAYOUT="TRAINING_A3"
PALETTE_LAYERS=["TRAIN_FRAME","TRAIN_TITLE","TRAIN_GUIDE"]
PROJECT={"project_code":"TRAIN-01","project_title":"Synthetic learning","office":"Training office","purpose":"DEMO ONLY"}
FRAME={"reference":"Synthetic local SI metre axes, unchanged","confirm_project_si_coordinates_no_transform":True}
LEVEL="Training Level"
ROLES=[("PROJ","project_title"),("SHEET","sheet_id"),("REV","revision"),("SCALE","scale"),("PAPER","paper"),("PURPOSE","purpose")]


def make_ifc():
    import ifcopenshell
    import ifcopenshell.api
    import numpy as np
    f=ifcopenshell.api.run("project.create_file",version="IFC4")
    def new(kind,name):return ifcopenshell.api.run("root.create_entity",f,ifc_class=kind,name=name)
    project=new("IfcProject","Synthetic Training")
    unit=ifcopenshell.api.run("unit.add_si_unit",f,unit_type="LENGTHUNIT")
    ifcopenshell.api.run("unit.assign_unit",f,units=[unit])
    ctx=ifcopenshell.api.run("context.add_context",f,context_type="Model")
    body=ifcopenshell.api.run("context.add_context",f,context_type="Model",context_identifier="Body",target_view="MODEL_VIEW",parent=ctx)
    site=new("IfcSite","Training Site");building=new("IfcBuilding","Training Building");storey=new("IfcBuildingStorey",LEVEL)
    for parent,child in [(project,site),(site,building),(building,storey)]:
        ifcopenshell.api.run("aggregate.assign_object",f,products=[child],relating_object=parent)
        matrix=np.eye(4)
        ifcopenshell.api.run("geometry.edit_object_placement",f,product=child,matrix=matrix,is_si=True)
    storey.Elevation=0.
    def occurrence(kind,name,tag,origin,length,width,height):
        e=new(kind,name);e.Tag=tag
        # Authored neutral rectangular demonstration solids only; no systems or design.
        rep=ifcopenshell.api.run("geometry.add_wall_representation",f,context=body,length=length,height=height,thickness=width)
        ifcopenshell.api.run("geometry.assign_representation",f,product=e,representation=rep)
        ifcopenshell.api.run("spatial.assign_container",f,products=[e],relating_structure=storey)
        matrix=np.eye(4);matrix[:3,3]=origin
        ifcopenshell.api.run("geometry.edit_object_placement",f,product=e,matrix=matrix,is_si=True)
        return e
    wall=occurrence("IfcWall","Training wall","TRAIN-W01",(0.,0.,0.),6.,.18,2.8)
    eq1=occurrence("IfcFurnishingElement","Training object A","DEMO-E01",(1.1,1.6,.1),.65,.5,.6)
    eq2=occurrence("IfcSanitaryTerminal","Training object B","DEMO-E02",(4.1,2.1,.15),.5,.45,.55)
    # IfcOpenShell may reorder this unordered IFC SET across process hashes.
    # Sort only the freshly authored synthetic relationship; no original is edited.
    for rel in f.by_type("IfcRelContainedInSpatialStructure"):
        rel.RelatedElements=sorted(rel.RelatedElements,key=lambda e:e.id())
    # Stable synthetic identities and header metadata, fixture-only. The exact
    # generated source is still hashed for every independent operator run.
    for e in f.by_type("IfcRoot"):
        e.GlobalId=ifcopenshell.guid.compress(uuid.uuid5(uuid.NAMESPACE_URL,f"architect-training-v1:{e.is_a()}:{e.id()}").hex)
    f.header.file_name.name=MODEL
    f.header.file_name.time_stamp="2000-01-01T00:00:00"
    f.header.file_name.author=("Synthetic training",)
    f.header.file_name.organization=("Synthetic training",)
    f.header.file_name.authorization="SYNTHETIC NOT FOR CONSTRUCTION"
    ident=lambda e:{"step_id":e.id(),"guid":e.GlobalId,"type":e.is_a()}
    return f.to_string().encode(),{"step_id":storey.id(),"guid":storey.GlobalId},ident(wall),[ident(eq1),ident(eq2)]


def write_training_dxf(doc):
    """Canonical CLASS ordering only in a newly authored synthetic document."""
    # ezdxf adds CLASS features by iterating a set of entity types. Register
    # them all before sorting; the writer's second registration is a no-op.
    doc.commit_pending_changes()
    doc.classes.add_required_classes(doc.dxfversion)
    doc.classes.classes=dict(sorted(doc.classes.classes.items()))
    stream=io.StringIO();doc.write(stream)
    return stream.getvalue().encode(doc.output_encoding)


def make_template():
    import ezdxf
    previous=ezdxf.options.write_fixed_meta_data_for_testing
    try:
        ezdxf.options.write_fixed_meta_data_for_testing=True
        return _make_template(ezdxf)
    finally:ezdxf.options.write_fixed_meta_data_for_testing=previous


def _make_template(ezdxf):
    doc=ezdxf.new("R2018");doc.units=4
    paper=doc.layouts.new(LAYOUT);paper.page_setup(size=(420,297),units="mm")
    for name in PALETTE_LAYERS:doc.layers.new(name,dxfattribs={"plot":int(name!="TRAIN_GUIDE")})
    frame=paper.add_lwpolyline([(8,8),(412,8),(412,289),(8,289)],close=True,dxfattribs={"layer":"TRAIN_FRAME"})
    grid=paper.add_lwpolyline([(255,8),(412,8),(412,58),(255,58)],close=True,dxfattribs={"layer":"TRAIN_TITLE"})
    divider=paper.add_line((255,32),(412,32),dxfattribs={"layer":"TRAIN_TITLE"})
    text=paper.add_text("SYNTHETIC TRAINING",height=2.5,dxfattribs={"insert":(16,20),"layer":"TRAIN_FRAME"})
    guide=paper.add_lwpolyline([(18,75),(402,75),(402,279),(18,279)],close=True,dxfattribs={"layer":"TRAIN_GUIDE"})
    block=doc.blocks.new("TRAIN_TITLEBLOCK")
    static=block.add_text("TRAINING SHEET",height=2,dxfattribs={"insert":(5,45)})
    fields=[("PROJ",(5,37)),("SHEET",(5,27)),("REV",(110,27)),("SCALE",(5,14)),("PAPER",(80,14)),("PURPOSE",(5,5))]
    for tag,xy in fields:block.add_attdef(tag,insert=xy,height=2,text="SAMPLE")
    ins=paper.add_blockref(block.name,(255,8),dxfattribs={"layer":"TRAIN_TITLE"})
    ins.add_auto_attribs({k:"SAMPLE" for k,_ in fields})
    blob=write_training_dxf(doc)
    request={"schema":tb.COMBINED_SCHEMA,"layout":LAYOUT,"insert_handle":ins.dxf.handle,
        "static_text_handles":[static.dxf.handle],"fields":[{"tag":tag,"role":role} for tag,role in ROLES],
        "confirm_blank_stationery":True,"confirm_paper_mm":True,
        "paper_geometry_handles":[frame.dxf.handle,grid.dxf.handle,divider.dxf.handle],
        "paper_static_text_handles":[text.dxf.handle],"excluded_paper_handles":[guide.dxf.handle],
        "confirm_standard_font_substitution":False,"confirm_discard_xdata":False}
    placement={"schema":office.COMBINED_PLACEMENT,"reserved_rect_mm":[254,7,413,59],
        "viewport_rect_mm":[18,75,402,279],
        "paper_reserved_rects_mm":[[7,7,413,9],[7,288,413,290],[7,7,9,290],[411,7,413,290],[254,7,413,59],[15,15,200,25]],
        "draft_warning_insert_mm":[16,66],"confirm_reserved_area":True}
    return blob,request,placement


def sheet_metadata():
    return [{"level":LEVEL,"discipline":role,"sheet_id":sid,"title":title,"revision":"DEMO-R0","date":"2000-01-01","prepared_by":"Training operator"}
            for role,sid,title in [("arquitectura","TRAIN-A01","Training wall cut"),("otra","TRAIN-E01","Training objects projection")]]


def training_choices(storey,wall,equipment,request,placement):
    # Exact ids from the file just generated; no candidate or approved plan.
    sheets=sheet_metadata()
    return {"schema":"mixed-native-composer-choices/v1","inventory_sha256":"REPLACE_AFTER_REVIEW",
        "recipe_id":"SYNTHETIC-TRAINING","frame_declaration":FRAME,"paper":"A3","scale":50,"project":PROJECT,
        "views":[{"view_id":"AR","declared_role":"architecture-cut","storey_step_id":storey["step_id"],
                  "mode":"section","plane_z":1.2,"band_bottom":0,"band_top":3,"selected_step_ids":[wall["step_id"]],
                  "palette_role":"arquitectura","context_view_ids":[],"sheet":{k:v for k,v in sheets[0].items() if k!="discipline"},"literal_tag_labels":[]},
                 {"view_id":"EQ","declared_role":"equipment-projection","storey_step_id":storey["step_id"],
                  "mode":"projection","plane_z":1.2,"band_bottom":0,"band_top":1.2,"selected_step_ids":[e["step_id"] for e in equipment],
                  "palette_role":"otra","context_view_ids":["AR"],"sheet":{k:v for k,v in sheets[1].items() if k!="discipline"},
                  "literal_tag_labels":[{"step_id":e["step_id"],"placement":{"mode":"bbox_center_offset","offset_m":[.15,.65]},"height_m":.12} for e in equipment]}],
        "template_selection":{"name":TEMPLATE,"sample_sheet_id":sheets[0]["sheet_id"],"request":request,"placement":placement}}


def exemplar_files(source,template,storey,wall,equipment,request,placement):
    # Optional read-only source replay and preview. The confirmation field in
    # recipe remains deliberately invalid pending explicit human review.
    raw_inv=native.views.inventory(MODEL,source);inv=json.loads(raw_inv)
    raw_tags=native.tag_labels.catalog(MODEL,source);tags=json.loads(raw_tags)
    choices=training_choices(storey,wall,equipment,request,placement)
    views=[];bindings=[];labels=[]
    by_step={e["step_id"]:e for e in [wall,*equipment]}
    tag_by_step={r["step_id"]:r for r in tags["rows"]}
    for v in choices["views"]:
        views.append({k:v[k] for k in ("view_id","declared_role","mode","plane_z","band_bottom","band_top")}|
                     {"storey":storey,"selected_occurrences":[by_step[k] for k in v["selected_step_ids"]]})
        bindings.append({"view_id":v["view_id"],"palette_role":v["palette_role"],"sheet_id":v["sheet"]["sheet_id"],"context_view_ids":v["context_view_ids"]})
        for label in v["literal_tag_labels"]:
            step=label["step_id"];observed=tag_by_step[step]
            work.require(observed["status"]=="explicit_choice_required","Synthetic authored Tag not eligible.")
            labels.append({"view_id":v["view_id"],"occurrence":by_step[step],"tag":observed["tag"],"placement":label["placement"],"height_m":label["height_m"]})
    raw_decl=work.canonical({"schema":native.views.DECLARATION,"source":inv["source"],"inventory_sha256":inv["inventory_sha256"],"frame_declaration":FRAME,"views":views})
    vals={**PROJECT,**sheet_metadata()[0],"scale":"1:50","paper":"A3"}
    template_request={**request,"source_sha256":native.sha(template),"declared_paper":"A3",
                      "fields":[{**f,"value":vals[f["role"]]} for f in request["fields"]]}
    preview=native.cad_execution.run("office_titleblock_preview",{"request":template_request},[template])
    recipe={"schema":native.RECIPE,"recipe_id":"SYNTHETIC-TRAINING","source":inv["source"],"inventory_raw":work.ident(raw_inv),
        "declaration_raw":work.ident(raw_decl),"native_template":{"name":TEMPLATE,**work.ident(template)},"paper":"A3","scale":50,
        "native_titleblock":{"schema":"ifc-office-template/v1","request":template_request,"confirmation_sha256":"REPLACE_AFTER_TEMPLATE_REVIEW","placement":placement},
        "sheet_profile":{"schema":"office-sheet-profile/v1",**PROJECT,"sheets":sheet_metadata()},"view_bindings":bindings,
        "literal_tag_labels":{"schema":native.tag_labels.LABELS,"tag_catalog_sha256":tags["catalog_sha256"],"labels":labels}}
    return {"inventory.example.json":raw_inv,"tags.example.json":raw_tags,"views.example.json":raw_decl,
        "template-preview.UNCONFIRMED.json":work.canonical(preview),"recipe.UNCONFIRMED.json":work.canonical(recipe),
        "composer-choices.UNCONFIRMED.json":work.canonical(choices)}


def files(exemplars=False):
    source,storey,wall,equipment=make_ifc();template,request,placement=make_template()
    index={"schema":"synthetic-mixed-training-source-index/v1","synthetic":True,"professional_approval":False,
        "source":{"name":MODEL,**work.ident(source)},"template":{"name":TEMPLATE,**work.ident(template)},
        "storey":storey,"wall":wall,"equipment":equipment,"paper_layout":LAYOUT,"paper_layers":PALETTE_LAYERS,
        "template_request_choices":{**request,"confirm_blank_stationery":False,"confirm_paper_mm":False},
        "placement_choices":{**placement,"confirm_reserved_area":False}}
    brief=f"""# Ejercicio ficticio de producción de planos IFC y DXF

Todo el IFC, los Tags y la papelería de este ejercicio se crearon para practicar.
No corresponden a un cliente ni a una obra; los sólidos rectangulares no son
instalaciones diseñadas ni especificadas.

**Tu tarea:** generar dos borradores documentales a partir de una sola fuente,
sin modificarla y revisando explícitamente cada selección.

1. Abre {MODEL} en tu visor IFC. Comprueba el nivel STEP {storey['step_id']} y
   su GUID exacto en el inventario. Las coordenadas locales están en metros.
2. Vista AR (arquitectura): selecciona sólo el muro STEP {wall['step_id']}, corte
   a z=1,2 m, banda de 0 a 3 m.
3. Vista EQ (objetos): selecciona los STEP {equipment[0]['step_id']} y
   {equipment[1]['step_id']}, proyección en banda de 0 a 1,2 m y plano de
   referencia de 1,2 m. Declara AR explícitamente como contexto.
4. Sólo en EQ, elige los Tags literales DEMO-E01 y DEMO-E02. Para practicar,
   declara el centro de cada caja proyectada más el desplazamiento
   (+0,15; +0,65) m, altura de texto 0,12 m (2,4 mm nominal a 1:50).
   Revisa visualmente ubicación, cruces, etiquetas y ventana gráfica.
5. A3 a 1:50, códigos TRAIN-A01 y TRAIN-E01, revisión DEMO-R0; fecha
   ficticia 2000-01-01. Revisa la plantilla DXF, selección de entidades y
   campos, regiones reservadas y aviso de borrador. Excluye la guía no
   imprimible TRAIN_GUIDE. SOURCE-INDEX.json identifica los handles y
   propone valores de práctica, pero las confirmaciones permanecen falsas.
6. Revisa el plan exacto (alcance, contexto, omisiones y etiquetas) antes de
   confirmar por separado la generación de los borradores. No es un permiso,
   emisión, aprobación profesional o prueba de interferencias/seguridad.

El generador sólo crea originales ficticios. No produce plan, receta
confirmada, borradores ni recibos. Si necesitas ejemplos de JSON para
aprender, ejecuta el generador en otro directorio NUEVO con --exemplars:
son ejemplos sin confirmación válida. Consulta el procedimiento completo en
docs/MIXED_NATIVE_TRAINING.md.
"""
    out={MODEL:source,TEMPLATE:template,"SOURCE-INDEX.json":work.canonical(index),"LEEME.md":brief.encode()}
    if exemplars:out.update(exemplar_files(source,template,storey,wall,equipment,request,placement))
    return out


def write_new_private_dir(path,output):
    # Existing parent only, no overwrite, symlinks or traversal. All generated
    # content is memory-local; source paths are never supplied by the operator.
    work.require(path.name not in ("",".",".."),"New named output directory required.")
    parent=open_directory(path.parent,work.require);fd=None
    try:
        os.mkdir(path.name,mode=0o700,dir_fd=parent)
        fd=os.open(path.name,os.O_RDONLY|os.O_DIRECTORY|os.O_CLOEXEC|os.O_NOFOLLOW,dir_fd=parent)
        os.fchmod(fd,0o700)
        for name,data in output.items():
            dest=os.open(name,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_CLOEXEC|os.O_NOFOLLOW,0o600,dir_fd=fd)
            with os.fdopen(dest,"wb") as f:os.fchmod(f.fileno(),0o600);f.write(data)
    finally:
        if fd is not None:os.close(fd)
        os.close(parent)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out",type=Path,required=True,help="New private directory under existing parent")
    p.add_argument("--exemplars",action="store_true",help="Also write unconfirmed exact fixture choices and read-only evidence")
    a=p.parse_args()
    if not sys.platform.startswith("linux"):p.error("Local Linux operator only.")
    try:
        # Refuse an existing/symlink/invalid parent before any metadata worker.
        preflight=destination(a.out,work.require);os.close(preflight)
        write_new_private_dir(a.out,files(a.exemplars))
    except (ValueError,OSError,TypeError,KeyError) as e:p.exit(1,"Training generation refused: "+str(e)[:240]+"\n")
    print("Synthetic original inputs only; no drawing plan, confirmation, generated draft or approval.")
    return 0


if __name__=="__main__":sys.exit(main())
