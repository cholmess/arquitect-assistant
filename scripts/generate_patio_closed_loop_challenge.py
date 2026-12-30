"""Create new wholly fictional Patio A/B/C challenge inputs only.

No Edivetra execution, developer solutions, expected outputs or oracle.
The original source is the pinned public fictional geometry, with only
the source-author's explicit Tag and Cartesian point changes.
"""
import argparse
import csv
import hashlib
from pathlib import Path
import io
import re
import zipfile
from datetime import datetime, timezone

from docx import Document
from openpyxl import Workbook

ROOT=Path(__file__).resolve().parents[1]
BASE=ROOT/'frontend/public/demo/assets/patio'
GUID='2yg3liqEDTXhMSKElGgx8X'
MARKS=['DEMO-L03-A','DEMO-L03-B','DEMO-L03-C']
XS=['12.1','13.1','13.6']
SOURCE_PIN='afef4f36f2af9d78bf2959652eafef0b2e8c1da5cc66178ed64c6829807a256b'
TEMPLATE_PIN='5318fb5284bd33ef55a9501cdc3b1c2be8b5c0f0e19812fa244c16860eb284b9'

def replace_once(raw, old, new):
    if raw.count(old)!=1: raise ValueError('Authored STEP literal pin differs')
    return raw.replace(old,new)

def source(i,raw):
    raw=replace_once(raw,b"FILE_NAME('demo-patio-floor.ifc','2000-01-01T00:00:00'",b"FILE_NAME('patio-loop-new-instance.ifc','2001-01-01T00:00:00'")
    raw=replace_once(raw, f"#270=IFCLIGHTFIXTURE('{GUID}',$,'Fictional teaching solid DEMO-L03',$,$,#286,#281,'DEMO-L03',$);".encode(),
                     f"#270=IFCLIGHTFIXTURE('{GUID}',$,'Fictional teaching solid DEMO-L03',$,$,#286,#281,'{MARKS[i]}',$);".encode())
    return replace_once(raw,b'#282=IFCCARTESIANPOINT((12.1,1.5,0.10000000000000001));', f'#282=IFCCARTESIANPOINT(({XS[i]},1.5,0.10000000000000001));'.encode())

def csv_rows(path,rows):
    with path.open('x',encoding='utf-8',newline='') as f:csv.writer(f,delimiter=';').writerows(rows)

FIXTURE_DATE=datetime(2001,1,1,tzinfo=timezone.utc)

def stable_author_package(raw):
    """Freeze volatile authoring dates only in newly authored OOXML fixtures.

    Does not operate on user-provided or product-generated native files.
    """
    result=io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(raw)) as src,zipfile.ZipFile(result,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=9) as dest:
        for name in sorted(src.namelist()):
            data=src.read(name)
            if name=='docProps/core.xml':
                for field in (b'created',b'modified'):
                    pattern=rb'(<dcterms:'+field+rb'(?:\s[^>]*)?>)[^<]*(</dcterms:'+field+rb'>)'
                    data,n=re.subn(pattern,rb'\g<1>2001-01-01T00:00:00Z\g<2>',data)
                    if n!=1:raise ValueError('Unexpected author core timestamp')
            member=zipfile.ZipInfo(name,date_time=(2001,1,1,0,0,0))
            member.compress_type=zipfile.ZIP_DEFLATED
            member.create_system=3
            member.external_attr=0o100600<<16
            dest.writestr(member,data,compress_type=zipfile.ZIP_DEFLATED,compresslevel=9)
    return result.getvalue()

def records(d,i):
    old=MARKS[i-1]
    csv_rows(d/'cotizacion.csv',[
        ['Posición','Marca documental','Cantidad','Nota'],['PV-80','DEMO-L04',1,'sin cambio'],
        ['PV-CONTROL',old,6,'control ajeno, mismo literal'],['PV-73',old,1,'cambio autorizado solo marca']])
    w=Workbook();s=w.active;s.title='Equipos'
    for row in [['Patio Norte ficticio, inventario de marcadores'],['Referencia local','Marca','Cantidad','Nota'],
                ['EQ-19',old,1,'mantener cantidad'],['EQ-20','DEMO-L04',1,'control'],['EQ-CONTROL',old,8,'control ajeno, mismo literal']]:s.append(row)
    s.freeze_panes='B3'; w.properties.created=FIXTURE_DATE; w.properties.modified=FIXTURE_DATE
    raw=io.BytesIO();w.save(raw);(d/'cuadro.xlsx').write_bytes(stable_author_package(raw.getvalue()))
    doc=Document();doc.add_heading('Registro ficticio de especificación',0)
    doc.add_paragraph('Sin diseño, normativa ni características técnicas. Solo marca documental.')
    t=doc.add_table(rows=4,cols=3)
    for r,row in zip(t.rows,[['Referencia','Marca documental','Nota'],['SP-80','DEMO-L04','sin cambio'],
                              ['SP-CONTROL',old,'control ajeno'],['SP-73',old,'mantener formato']]):
        for c,v in zip(r.cells,row):c.text=v
    t.cell(3,1).paragraphs[0].runs[0].bold=True
    doc.core_properties.created=FIXTURE_DATE;doc.core_properties.modified=FIXTURE_DATE
    raw=io.BytesIO();doc.save(raw);(d/'especificacion.docx').write_bytes(stable_author_package(raw.getvalue()))

BRIEF="""# Encargo de coordinación documental ficticio

Lee la decisión adjunta y examina los originales. Trabaja con la aplicación local actual, como un operador nuevo. Puedes usar sus funciones y consultar los archivos que te entregamos, pero no crear código, llamadas a API ni archivos de configuración por fuera de la interfaz para completar la tarea. No uses ejemplos resueltos ni ayuda del desarrollador. No modifiques los originales.

El proyecto es Patio Norte, código PNT-CLOSED-LOOP, todo FICTICIO NO CONSTRUIR, nivel único NIVEL 1. El autor declara coordenadas SI locales sin transformación. La papelería A3 neutral se usa a escala 1:50; conserva marco, textos fijos y reserva de viñeta, excluye expresamente cualquier muestra de logo ficticio. No copies revisiones de otra obra. Arquitectura A-101: muros IfcWall, corte a z=1.2 m banda 0–3 m. Marcadores E-101: IfcLightFixture, proyección banda 0–1.2 m con muros como contexto explícito. Etiquetar literalmente todos los seis marcadores, con altura 0.12 m y desplazamiento respecto del centro [-0.3,0.65] m. Los muebles no forman parte de este encargo. Área de vista declarada X18–402 Y75–279 mm en papel; reserva viñeta X254–413 Y7–59; aviso de borrador en 16,66. Reservas adicionales marco inferior/superior/laterales y texto fijo según papelería. Examina y confirma tú las selecciones, sin inferencia.

Genera y conserva si es posible un borrador documental previo exacto y el vigente (no reetiquetar el previo como vigente), comprueba la marca y posición en el cuerpo de E-101, no solo la viñeta, y conserva la relación histórica de A-101. No se exige que el producto retenga automáticamente la lámina previa si no puede probarlo. Cumple las obligaciones independientes de la decisión con copias nativas y evidencia verificable. Usa perfiles reutilizables si están disponibles y guárdalos para el próximo trabajo, pero no reutilices confirmaciones ni revisiones. Adjunta evidencia solo como recibida al requisito y revisión expresos del mismo proyecto. Guarda en carpeta de salidas separada las descargas originales exactas del producto, y anota qué fue posible, no posible, pasos humanos necesarios y bloqueos concretos. No cumplas simulando metadata, reescribiendo un PDF a mano o cambiando un título para aparentar corrección. No envíes ni apruebes nada.

Para esta prueba no hay ingeniería, cálculo, obra real, permisos, cumplimiento normativo ni revisión profesional. Una abstención honesta es mejor que un resultado completo aparente.
"""
def decision(i):
    return f"""PATIO NORTE · FICTICIO NO CONSTRUIR
Decisión documental de ejercicio PNT-{MARKS[i][-1]}-01; responsable declarado Taller de ejemplo.
Cambiar exclusivamente la marca documental del marcador ficticio con GUID {GUID}, de {MARKS[i-1]} a {MARKS[i]}. No es un modelo comercial ni decisión de diseño. El autor del IFC entregó dos versiones; en la nueva, el mismo marcador se desplazó en eje X local, de {XS[i-1]} a {XS[i]} m. No cambiar la ubicación con el producto ni deducir instalaciones.
Obligaciones: cuadro de equipos (EQ-19), cotización/cubicación declarada (PV-73), registro de especificación (SP-73), y cuerpo de E-101. Las tres referencias locales identifican la misma ocurrencia exclusivamente por declaración del responsable. Conservar todas las demás celdas, cantidades, notas y formatos posibles, incluso controles con idéntico literal. No tratar el control como segunda ocurrencia autorizada.
Resultado solicitado: copias nativas corregidas de los tres registros, lámina E-101 DXF/PDF con marca literal nueva y posición del IFC vigente, A-101 como referencia arquitectónica sin cambio de geometría. E-101 revision {MARKS[i][-1]}; A-101 revisión A. Evidencias exactas recibidas en el mismo proyecto Patio Norte, requisito de revisión documental {MARKS[i][-1]}, sin aprobación ni presentación. Si falta una obligación, exponer pendiente y no declarar el expediente completo.
"""

def main(out):
    original=(BASE/'demo-patio-floor.ifc').read_bytes()
    template=(BASE/'demo-patio-paper.dxf').read_bytes()
    if hashlib.sha256(original).hexdigest()!=SOURCE_PIN or hashlib.sha256(template).hexdigest()!=TEMPLATE_PIN:
        raise ValueError('Pinned fictional source/template bytes differ')
    out.mkdir(mode=0o700)
    for i,label in enumerate(('AB','BC'),1):
        d=out/label; d.mkdir(mode=0o700)
        (d/'modelo-anterior.ifc').write_bytes(source(i-1,original))
        (d/'modelo-vigente.ifc').write_bytes(source(i,original))
        (d/'papeleria.dxf').write_bytes(template)
        records(d,i)
        (d/'decision.txt').write_text(decision(i),encoding='utf-8')
        (d/'encargo.md').write_text(BRIEF,encoding='utf-8')
    if (out/'AB/modelo-vigente.ifc').read_bytes()!=(out/'BC/modelo-anterior.ifc').read_bytes():
        raise ValueError('B source and C prior source differ')
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('private_new_directory',type=Path);args=p.parse_args()
    main(args.private_new_directory)
