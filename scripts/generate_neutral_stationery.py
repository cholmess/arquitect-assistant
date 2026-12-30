"""Original neutral Edivetra draft-only paper starter, not an office template.

No existing source file is opened or transformed. Fixed metadata and CLASS
order apply only to the new generated DXF. No confirmation or plan exported.
"""
import argparse
import hashlib
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/'scripts'),str(ROOT/'backend')]
from generate_mixed_native_training import write_training_dxf,write_new_private_dir
from app.core import office_titleblock as tb,office_sheet_composition as office
from app.core.plan_compiler import PAPERS

PACK=ROOT/'examples/neutral-stationery'
FORMATS=('A3','A2','A1')
SCHEMA='edivetra-neutral-stationery-starter/v1'
BLOCK='EDIVETRA_NEUTRAL_DRAFT'
LAYOUT_PREFIX='EDIVETRA_'


def sha(raw):return hashlib.sha256(raw).hexdigest()
def ident(raw):return {'bytes':len(raw),'sha256':sha(raw)}
def canonical(v):return (json.dumps(v,ensure_ascii=False,sort_keys=True,indent=2)+'\n').encode('utf-8')


def make_template(paper,*,block_only=False):
    import ezdxf
    from ezdxf.colors import rgb2int
    if paper not in FORMATS or (block_only and paper!='A3'):raise ValueError('Papel no incluido en el starter')
    pw,ph=PAPERS[paper];w=400;h=79;x=pw-w-10;y=10
    previous=ezdxf.options.write_fixed_meta_data_for_testing
    try:
        ezdxf.options.write_fixed_meta_data_for_testing=True
        doc=ezdxf.new('R2018');doc.units=4
        layout_name=LAYOUT_PREFIX+paper+('_BLOCK' if block_only else '')
        layout=doc.layouts.new(layout_name);layout.page_setup(size=(pw,ph),units='mm')
        for layer,plot in [('EDIVETRA_FRAME',1),('EDIVETRA_TITLE',1),('EDIVETRA_GUIDE',0)]:
            doc.layers.new(layer,dxfattribs={'color':7,'plot':plot})
        navy=rgb2int((32,49,65));muted=rgb2int((69,83,96));grid=rgb2int((94,108,120))
        viewport=[16,96,pw-16,ph-24]
        if not block_only:
            frame=layout.add_lwpolyline([(8,8),(pw-8,8),(pw-8,ph-8),(8,ph-8)],close=True,dxfattribs={'layer':'EDIVETRA_FRAME','lineweight':35,'true_color':navy})
            guide=layout.add_lwpolyline([(viewport[0],viewport[1]),(viewport[2],viewport[1]),(viewport[2],viewport[3]),(viewport[0],viewport[3])],close=True,dxfattribs={'layer':'EDIVETRA_GUIDE','lineweight':13})
        block=doc.blocks.new(BLOCK)
        block.add_lwpolyline([(0,0),(w,0),(w,h),(0,h)],close=True,dxfattribs={'lineweight':35,'true_color':navy})
        for yy in (10,20,31,43,55,67):
            block.add_line((0,yy),(w,yy),dxfattribs={'lineweight':18,'true_color':grid})
        # Paper-space full-height panel, physically identical on larger formats.
        # Every field has a dedicated label and cell; no approval/signature field.
        labels=[];fields=[];cells={};max_chars={}
        def text(value,px,py,height=2.,color=muted):
            e=block.add_text(value,dxfattribs={'insert':(px,py),'height':height,'true_color':color});labels.append(e.dxf.handle)
        def cell(tag,role,label,left,bottom,right,top,height=2.5,recommended=32):
            text(label,left+3,top-3,2.)
            e=block.add_attdef(tag,insert=(left+3,bottom+2.7),height=height,text='PENDIENTE',dxfattribs={'true_color':navy})
            fields.append({'tag':tag,'role':role});cells[role]=[round(x+left,6),y+bottom,round(x+right,6),y+top];max_chars[role]=recommended
        def separators(xs,bottom,top):
            for xx in xs:block.add_line((xx,bottom),(xx,top),dxfattribs={'lineweight':18,'true_color':grid})
        text('EDIVETRA | BORRADOR DOCUMENTAL',4,72,3.5,navy)
        text('PAPELERIA NEUTRA',w-75,72,2.5,muted)
        cell('PROJECT_TITLE','project_title','PROYECTO / NOMBRE',0,55,w,67,2.7,90)
        cell('SHEET_TITLE','title','TITULO DE LAMINA',0,43,w,55,2.7,95)
        separators([200],31,43)
        cell('OFFICE','office','OFICINA',0,31,200,43,2.5,48)
        cell('PREPARED_BY','prepared_by','PREPARADO POR',200,31,w,43,2.5,48)
        separators([176,256],20,31)
        cell('PURPOSE','purpose','PROPOSITO DOCUMENTAL',0,20,176,31,2.5,44)
        cell('DISCIPLINE','discipline','ESPECIALIDAD',176,20,256,31,2.4,20)
        cell('LEVEL','level','NIVEL',256,20,w,31,2.4,36)
        thirds=(w/3,2*w/3)
        separators(thirds,10,20);separators(thirds,0,10)
        for tag,role,label,a,b,bottom,top,maxlen in (
            ('DATE','date','FECHA AAAA-MM-DD',0,thirds[0],10,20,10),('SCALE','scale','ESCALA',thirds[0],thirds[1],10,20,12),('PAPER','paper','FORMATO',thirds[1],w,10,20,2),
            ('PROJECT_CODE','project_code','CODIGO PROYECTO',0,thirds[0],0,10,32),('SHEET_ID','sheet_id','CODIGO LAMINA',thirds[0],thirds[1],0,10,32),('REVISION','revision','REVISION',thirds[1],w,0,10,32)):
            if block_only and role=='paper':
                text(label,a+3,top-3,2.)
                text('A3',a+3,bottom+2.7,2.5,navy)
            else:cell(tag,role,label,a,bottom,b,top,2.5,maxlen)
        inst=layout.add_blockref(BLOCK,(x,y),dxfattribs={'layer':'EDIVETRA_TITLE'})
        inst.add_auto_attribs({f['tag']:'PENDIENTE' for f in fields})
        raw=write_training_dxf(doc)
        selection={'schema':tb.SCHEMA if block_only else tb.COMBINED_SCHEMA,'source_sha256':sha(raw),'layout':layout_name,'insert_handle':inst.dxf.handle,
                   'static_text_handles':labels,'fields':fields,'confirm_blank_stationery':False,'confirm_paper_mm':False}
        placement={'schema':office.SCHEMA if block_only else office.COMBINED_PLACEMENT,'reserved_rect_mm':[x-1,y-1,pw-9,y+h+1],
                   'viewport_rect_mm':viewport,'confirm_reserved_area':False}
        if not block_only:
            selection.update(paper_geometry_handles=[frame.dxf.handle],paper_static_text_handles=[],excluded_paper_handles=[guide.dxf.handle],declared_paper=paper,
                             confirm_standard_font_substitution=False,confirm_discard_xdata=False)
            placement.update(paper_reserved_rects_mm=[[7,7,pw-7,9],[7,ph-9,pw-7,ph-7],[7,7,9,ph-7],[pw-9,7,pw-7,ph-7]],draft_warning_insert_mm=[16,ph-17])
        return raw,{'name':f'edivetra-neutral-{paper.lower()}{"-block" if block_only else ""}.dxf',**ident(raw),'paper_mm':[pw,ph],'block_name':BLOCK,
                    'compatible_route':'block_only' if block_only else 'combined_native_paper',
                    'selection_candidate':selection,'placement_candidate':placement,'field_cells_mm':cells,
                    'recommended_max_chars':max_chars,'professional_approval':False}
    finally:ezdxf.options.write_fixed_meta_data_for_testing=previous


def readme():
    return '''# Papelería neutra Edivetra — sólo borrador documental

Cuatro originales DXF R2018 editables, tres combinados A3/A2/A1 horizontal y uno A3 sólo bloque (milímetros, presentación 1:1). Diseño nuevo, no copiado de una oficina ni de un proyecto. La viñeta es un único bloque INSERT con 13 atributos (12 en la variante sólo bloque); dice **BORRADOR DOCUMENTAL** de forma fija. No incluye firmas, cargos de aprobación, logos ajenos, datos de proyecto, modelo IFC, plano producido, orden, plan ni confirmación. Es una alternativa neutral para practicar o comenzar un borrador; no constituye plantilla oficial ni acreditación de fidelidad de ploteo, diseño o normativa.

## Uso intencional

1. Elige el DXF del formato físico deseado. Conserva los bytes originales. `manifest.json` describe los handles y las regiones observables; es una **propuesta no confirmada**, no una orden importable ni una selección autorizada. Los archivos `edivetra-neutral-a3.dxf`, `edivetra-neutral-a2.dxf` y `edivetra-neutral-a1.dxf` usan la ruta de papelería nativa combinada (CLI o compositor ordinario/mixto compatible): bloque + marco directo de papel; la guía rectangular no imprimible se excluye. Para el operador guiado de ocurrencias IFC grandes seleccionadas con viñeta sólo bloque, elige `edivetra-neutral-a3-block.dxf`: panel inferior con su propio borde, sin marco perimetral de papel ni guía, campo A3 fijo, 12 atributos editables incluido propósito. No confundir los dos esquemas. No cambies unidades, papel o geometría fuente si quieres conservar el hash.
2. En el compositor nativo local, selecciona el archivo y confirma explícitamente que tienes autorización para usar papelería neutra en milímetros. Revisa los handles observados y asocia cada atributo al rol propuesto sólo si coincide con tu registro. Ingresa tus valores reales por separado, sin firmantes ni aprobaciones. Para el campo combinado `paper` usa el formato exacto y para `scale` la escala real del viewport; para un borrador parcial de ocurrencias seleccionadas usa el propósito explícito requerido por ese flujo, `PARTIAL SELECTED OCCURRENCES`, no un propósito heredado.
3. Confirma por separado las regiones de papel/viñeta y el viewport después de revisar que la geometría real cabe a escala. En A2/A1 el espacio inferior izquierdo queda deliberadamente vacío; las celdas tienen tamaño físico fijo de lectura. La barra superior libre permite al compilador añadir su aviso de borrador independiente. Composición, plan y ejecución son confirmaciones distintas, nunca automáticas.
4. El manifest incluye rectángulos de celdas y longitudes recomendadas conservadoras; acorta etiquetas/IDs cuando sea necesario. El motor limita la envolvente general, no certifica que cualquier texto quepa en una celda. Comprueba texto, unidades, trazos, escala, omisiones y ploteo en tu CAD autorizado; el PDF usa fuente sustituta y no demuestra fidelidad de DWG/CTB. La revisión y emisión final quedan fuera del starter.

## Reproducibilidad

En el checkout revisado y con las dependencias fijadas: `python -I -B scripts/generate_neutral_stationery.py --out /tmp/papeleria-neutra-nueva` crea una carpeta privada nueva exclusivamente. `python scripts/generate_neutral_stationery.py --check` compara los archivos originales versionados con una regeneración determinista. No sobrescribe archivos ni lee un DXF de terceros. Las huellas corresponden sólo a estos originales sintéticos.
'''


def generate():
    entries=[];files={}
    for paper in FORMATS:
        raw,entry=make_template(paper);files[entry['name']]=raw;entries.append(entry)
    raw,entry=make_template('A3',block_only=True);files[entry['name']]=raw;entries.append(entry)
    files['manifest.json']=canonical({'schema':SCHEMA,'kind':'original_synthetic_blank_stationery','templates':entries,'source_only':True,
                                      'operator_confirmation_performed':False,'plan_performed':False,'professional_approval':False,
                                      'limitations':['Explicit neutral source candidate only. No automatic application, final plot, engineering or office approval.','Field cell rectangles and recommended lengths are design aids, not a validated fit rule for user data.']})
    files['LEEME.md']=readme().encode('utf-8');return files


def check(directory):
    expected=generate()
    if not directory.is_dir() or set(p.name for p in directory.iterdir())!=set(expected):raise ValueError('Inventario de starter difiere')
    for name,raw in expected.items():
        p=directory/name
        if p.is_symlink() or not p.is_file() or p.stat().st_size!=len(raw) or p.read_bytes()!=raw:raise ValueError('Archivo starter difiere: '+name)
    return {name:ident(raw) for name,raw in expected.items()}


def main():
    parser=argparse.ArgumentParser(description=__doc__);mode=parser.add_mutually_exclusive_group(required=True);mode.add_argument('--out',type=Path);mode.add_argument('--check',action='store_true');args=parser.parse_args()
    if args.check:print(json.dumps(check(PACK),indent=2));return
    write_new_private_dir(args.out,generate())


if __name__=='__main__':main()
