"""Generate only three original synthetic ordinary IFC/DXF inputs and a Spanish brief.

Derived from the public rectangular ordinary native test examples. No source
file reads, model extraction, template preview, choices JSON, plan or approval.
"""
import argparse
import os
from pathlib import Path
import sys
import uuid

ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/"scripts"),str(ROOT/"backend")]
from drawing_production_work_order import destination
from generate_mixed_native_training import write_new_private_dir,write_training_dxf
from app.core import drawing_production_work_order as work

ARCH="arq-aurora.ifc"
SPECIALTY="san-aurora.ifc"
TEMPLATE="papel-aurora.dxf"
BRIEF="ENCARGO.md"
LEVEL="Authored floor"
LAYOUT="A3"
BLOCK="OFFICE"


def make_ifc(filename,kind,origin,length,width,height):
    """Public synthetic box geometry, never dimension or design inference."""
    import ifcopenshell
    import ifcopenshell.api
    import numpy as np
    model=ifcopenshell.api.run("project.create_file",version="IFC4")
    def new(cls,name):return ifcopenshell.api.run("root.create_entity",model,ifc_class=cls,name=name)
    project=new("IfcProject","Centro Aurora - ejercicio")
    unit=ifcopenshell.api.run("unit.add_si_unit",model,unit_type="LENGTHUNIT",prefix="MILLI")
    ifcopenshell.api.run("unit.assign_unit",model,units=[unit])
    ctx=ifcopenshell.api.run("context.add_context",model,context_type="Model")
    body=ifcopenshell.api.run("context.add_context",model,context_type="Model",context_identifier="Body",target_view="MODEL_VIEW",parent=ctx)
    storey=new("IfcBuildingStorey",LEVEL);storey.Elevation=0.
    ifcopenshell.api.run("aggregate.assign_object",model,products=[storey],relating_object=project)
    ifcopenshell.api.run("geometry.edit_object_placement",model,product=storey,matrix=np.eye(4),is_si=True)
    elem=new(kind,"Training wall" if kind=="IfcWall" else "Training pipe box")
    # Both are neutral demonstration solids, not systems or engineered designs.
    rep=ifcopenshell.api.run("geometry.add_wall_representation",model,context=body,length=length,height=height,thickness=width)
    ifcopenshell.api.run("geometry.assign_representation",model,product=elem,representation=rep)
    ifcopenshell.api.run("spatial.assign_container",model,products=[elem],relating_structure=storey)
    matrix=np.eye(4);matrix[:3,3]=origin
    ifcopenshell.api.run("geometry.edit_object_placement",model,product=elem,matrix=matrix,is_si=True)
    # Unique, stable synthetic authored GUIDs by source+entity identity.
    for e in model.by_type("IfcRoot"):
        e.GlobalId=ifcopenshell.guid.compress(uuid.uuid5(uuid.NAMESPACE_URL,f"architect-ordinary-aurora-v1:{filename}:{e.is_a()}:{e.id()}").hex)
    model.header.file_name.name=filename
    model.header.file_name.time_stamp="2000-01-01T00:00:00"
    model.header.file_name.author=("Synthetic training",)
    model.header.file_name.organization=("Synthetic training",)
    model.header.file_name.authorization="SYNTHETIC NOT FOR CONSTRUCTION"
    return model.to_string().encode("utf-8")


def make_template():
    import ezdxf
    # Deterministic writer metadata in this pinned synthetic fixture only;
    # restore global option for callers. No customer DXF is ever opened.
    previous=ezdxf.options.write_fixed_meta_data_for_testing
    try:
        ezdxf.options.write_fixed_meta_data_for_testing=True
        doc=ezdxf.new("R2018");doc.units=4
        paper=doc.layouts.new(LAYOUT);paper.page_setup(size=(420,297),units="mm")
        block=doc.blocks.new(BLOCK)
        block.add_lwpolyline([(0,0),(100,0),(100,40),(0,40)],close=True)
        block.add_line((0,15),(100,15),dxfattribs={"color":3})
        block.add_arc((80,30),3,0,180)
        block.add_circle((85,30),3)
        block.add_text("DOCUMENT",height=2,dxfattribs={"insert":(3,30)})
        fields=[("ID",(3,20),"SAMPLE-ID"),("REV",(3,7),"SAMPLE-REV"),("SCALE",(50,7),"SAMPLE-SCALE")]
        for tag,pt,value in fields:block.add_attdef(tag,insert=pt,height=2.5,text=value)
        ins=paper.add_blockref(BLOCK,(300,5));ins.add_auto_attribs({tag:value for tag,_,value in fields})
        # Neutral unrelated model-space marker must not enter selected paper.
        doc.modelspace().add_text("MODEL-SAMPLE")
        return write_training_dxf(doc)
    finally:ezdxf.options.write_fixed_meta_data_for_testing=previous


def brief():
    return f"""# Encargo de oficina ficticio — Centro Aurora

Tienes tres originales sintéticos para practicar un encargo ordinario de
producción documental. No corresponden a un cliente ni a una obra, y estos
sólidos rectangulares no son instalaciones diseñadas. Conserva los bytes
originales. Trabaja con las selecciones explícitas de la interfaz gráfica;
no deduzcas decisiones ni elabores JSON técnico a mano. Revisa y confirma
cada etapa por separado, no hay aprobación preconfigurada.

## Qué necesitamos

Dos borradores de una sola planta, de arquitectura y alcantarillado:
**{ARCH}** es el modelo de arquitectura, **{SPECIALTY}** el de
alcantarillado. Cada fuente tiene su propio nivel de origen **{LEVEL}**;
la oficina lo llama **Nivel 1**. Elige la identidad de nivel observada en
cada archivo (GUID y STEP de su propio inventario), no por nombre solamente.

Para este ejercicio el marco declarado es **Marco local AURORA, coordenadas
comunes SI declaradas** (en metros SI, sin transformación). No constituye
verificación de georreferenciación o alineación profesional.

- Encargo: **AURORA-DOC-01**.
- Código de proyecto **AUR-27**, proyecto **Centro Aurora**.
- Oficina **Taller Aurora**; propósito **Revision documental inicial**.
- Alias de nivel **Nivel 1**, corte horizontal absoluto z **1,20 m**,
  banda absoluta inferior **0 m**, superior **3,00 m**. No etiquetas de recintos.
- Papel A3 (420 × 297 mm), escala **1:50**, una lámina por especialidad.
- Arquitectura: código **A-101**, título **Planta arquitectura**, revisión **R02**.
- Alcantarillado: código **S-201**, título **Planta alcantarillado**, revisión **R03**.
- Fecha ficticia para ambas **2026-12-30**; preparado por **Equipo Aurora**.
  Sin firmas o declaraciones de aprobación.

## Papelería

Selecciona del original **{TEMPLATE}** la viñeta como bloque INSERT
**{BLOCK}** en layout **{LAYOUT}**, con geometría del bloque y rótulo
estático **DOCUMENT**. El campo **ID** corresponde al código individual de
lámina, **REV** a su revisión y **SCALE** a su escala. Los atributos SAMPLE
son marcadores de origen, no valores de la nueva lámina. No copies el
texto MODEL-SAMPLE del modelo ni otros elementos ajenos. La muestra para
revisar composición es la lámina **A-101**.

En coordenadas de papel mm, el encargo propone región reservada de viñeta
desde **(295, 2)** a **(405, 50)** y viewport desde **(15, 60)** a
**(405, 250)**. Revisa el inventario, selecciones, papel y límites antes de
confirmar la composición. No es una autorización técnica.

## Qué debería observarse

Si las fuentes pasan los controles, el operador compone una orden explícita,
la selecciona para preparar un plan de sólo lectura y, sólo tras revisar el
plan y confirmar por separado, genera un ZIP de 2 láminas: 4 artefactos
DXF/PDF con evidencia y recibo. A-101 y S-201 mantienen sus revisiones
individuales R02/R03, escala 1:50, DOCUMENT y aviso de borrador.

El muro de enseñanza mide 5 m por 0,20 m; el segmento de tubería demostrado
como sólido sencillo mide 2 m por 0,10 m, con inicio x=1 m y z=2 m.
El muro se corta en planta; la especialidad incluye contexto arquitectónico
y el sólido sanitario dentro de la banda declarada, por encima del corte.
No inventes conexiones, cotas, cálculos, instalaciones o clases.
No se prueba diseño de instalaciones, calidad de impresión, cobertura de
una obra, aprobación ni emisión profesional. Si una decisión o fuente no
se puede verificar, registra el bloqueo. Descarga el resultado únicamente
cuando el flujo explícito lo permita.

El generador no produce orden, plan, decisiones JSON, receta, recibo ni
láminas. Consulta docs/ORDINARY_NATIVE_TRAINING.md.
""".encode("utf-8")


def files():
    return {ARCH:make_ifc(ARCH,"IfcWall",(0.,0.,0.),5.,.2,3.),
            SPECIALTY:make_ifc(SPECIALTY,"IfcPipeSegment",(1.,0.,2.),2.,.1,.1),
            TEMPLATE:make_template(),BRIEF:brief()}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out",required=True,type=Path,help="New private directory under existing local parent")
    a=p.parse_args()
    if not sys.platform.startswith("linux"):p.error("Local Linux operator only.")
    try:
        # Existing parent and no overwrite checked before generating originals.
        preflight=destination(a.out,work.require);os.close(preflight)
        write_new_private_dir(a.out,files())
    except (ValueError,OSError,TypeError,KeyError):p.exit(1,"Generación rechazada: usa directorio nuevo en ubicación local de confianza.\n")
    print("Tres fuentes sintéticas originales y encargo; no se genera orden, plan, lámina, recibo ni aprobación.")
    return 0

if __name__=="__main__":sys.exit(main())
