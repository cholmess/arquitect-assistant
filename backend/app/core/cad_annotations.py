"""Source-bound CAD text anchors and separate native overlays.

Text anchors do not imply room boundaries or valid engineering locations. The
source is never reserialized by this workflow, and no external XREF is loaded.
"""
import io,json,zipfile,math
import ezdxf
from app.core.cad_base import read_document,valid_cad_name,UNITS,tag_data,cad_overlay_preview
from app.core.draft_contract import key,text,point,number,parse_symbol_library,preview_overlay,spec_to_ir,append_draft_entities
from app.core.plan_compiler import DISCIPLINES,PAPERS
from app.core.cad_revision import sha,proposal_id

def annotations(name,blob,config):
    if not valid_cad_name(name) or not isinstance(config,dict) or set(config)!={'level','unit','tag_layer','confirm_units'} or config['confirm_units'] is not True:
        raise ValueError('Confirma nivel, unidad y capa de anotaciones.')
    level=key(config['level']);unit=config['unit'];layer=config['tag_layer']
    if unit not in UNITS or not isinstance(layer,str):raise ValueError('Unidad o capa inválida.')
    doc=read_document(blob);code,factor=UNITS[unit]
    if doc.units not in (0,code):raise ValueError('Unidad declarada contradice $INSUNITS.')
    if layer not in doc.layers:raise ValueError('Capa de anotaciones no existe.')
    digest=sha(blob);anchors=[];omitted=[]
    for e in doc.modelspace():
        if e.dxf.layer!=layer:continue
        t=tag_data(e,{'tag_mode':'text'})
        if not t:continue
        x,y,v,_,h=t;pos=[round(float(x)*factor,6),round(float(y)*factor,6)]
        try:text(v,80);point(pos)
        except ValueError:omitted.append({'handle':h,'reason':'unsupported_text_or_position'});continue
        entry={'handle':h,'level':level,'text':v,'at_m':pos,'source_sha256':digest,'entity_type':e.dxftype()}
        entry['anchor_id']=proposal_id(entry);anchors.append(entry)
        if len(anchors)>2000:raise ValueError('Demasiadas anotaciones; divide la capa.')
    anchors.sort(key=lambda a:(a['text'],a['handle']))
    result={'status':'text_anchors_review_required','source_file':name,'source_sha256':digest,'level':level,'unit':unit,'tag_layer':layer,'insbase':list(doc.header.get('$INSBASE',(0.,0.,0.))),'anchors':anchors,'omitted':omitted,
            'limitations':['Texto CAD explícito y posición de inserción en WCS, sin inferencia de recinto, polígono o diseño. Etiquetas repetidas se distinguen por handle y fuente exacta.',
                           'Puede tratarse de cotas, notas o títulos; el usuario debe identificar y seleccionar cada anclaje apropiado.']}
    result['catalog_sha256']=proposal_id(result)
    return result

def annotation_proposal(name,blob,config,request):
    c=annotations(name,blob,config)
    if not isinstance(request,dict) or set(request)!={'schema','catalog_sha256','project','revision','scale','paper','symbols','rule'} or request['schema']!='cad-text-rule/v1' or request['catalog_sha256']!=c['catalog_sha256']:
        raise ValueError('Catálogo de anotaciones obsoleto o reglas inválidas.')
    text(request['project'],80);key(request['revision'])
    if request['scale'] not in (20,25,50,75,100,150,200,250,500) or request['paper'] not in PAPERS:raise ValueError('Escala o papel inválidos.')
    library=parse_symbol_library(request['symbols']);r=request['rule']
    required={'discipline','symbol','rotation_deg','offset_m','anchor_ids','source_ref'}
    if not isinstance(r,dict) or set(r)!=required or r['discipline'] not in DISCIPLINES or r['symbol'] not in library or not number(r['rotation_deg']) or abs(r['rotation_deg'])>360:
        raise ValueError('Regla requiere símbolo, especialidad y rotación declarados.')
    offset=point(r['offset_m']);source=text(r['source_ref'],72);ids=r['anchor_ids']
    if not isinstance(ids,list) or not 1<=len(ids)<=2000 or not all(isinstance(i,str) for i in ids) or len(set(ids))!=len(ids):
        raise ValueError('Selecciona anclajes explícitos sin repetir.')
    by_id={a['anchor_id']:a for a in c['anchors']};ops=[];proof=[]
    for aid in ids:
        if aid not in by_id:raise ValueError('Anotación no localizada; recalcula catálogo.')
        a=by_id[aid];at=[round(a['at_m'][0]+offset[0],6),round(a['at_m'][1]+offset[1],6)]
        point(at);oid='TAG-'+aid[:20]
        ops.append({'id':oid,'level':c['level'],'discipline':r['discipline'],'kind':'symbol','symbol':r['symbol'],'at':at,'rotation_deg':r['rotation_deg'],'source_ref':f"{source} | DXF {a['handle']}"})
        proof.append({'operation_id':oid,'anchor_id':aid,'text':a['text'],'handle':a['handle'],'anchor_m':a['at_m'],'proposed_m':at,'source_sha256':c['source_sha256']})
    spec={'schema':'draft-contract/v1','project':request['project'],'revision':request['revision'],'units':'m','paper':request['paper'],'scale':request['scale'],
          'levels':[c['level']],'symbols':request['symbols'],'operations':ops,'source_bindings':{name:c['source_sha256']}}
    p=preview_overlay(spec);result={'status':'unbounded_annotation_overlay_review_required','catalog_sha256':c['catalog_sha256'],'source_sha256':c['source_sha256'],'source_file':name,
        'proposed':len(ops),'provenance':proof,'overlay_contract':spec,'overlay_spec_sha256':p['spec_sha256'],
        'limitations':['Posiciones derivadas de puntos de inserción de texto y offsets aportados. No se verifica interior de recinto, símbolo, colisiones, separación ni ingeniería.',
                       'Salida DXF separada, en unidades y coordenadas WCS declaradas; no incluye geometría base ni reescribe el archivo fuente. Cargar como referencia propia y verificar alineación.']}
    result['confirmation_sha256']=proposal_id(result);return result

def standalone(name,blob,unit,level,spec,confirmed_coordinates):
    p=cad_overlay_preview(name,blob,unit,level,spec,confirmed_coordinates)
    result={**p,'status':'standalone_overlay_review_required','limitations':['El autor confirma unidades y coordenadas WCS. No se comprueba alineación espacial, interferencias ni ingeniería.','Salida como DXF separado con INSBASE de fuente; no se reserializa original ni se modifica su geometría.']}
    result.pop('confirmation_sha256',None);result['confirmation_sha256']=proposal_id(result);return result

def standalone_package(blob,unit,proposal):
    source=read_document(blob);code,factor=UNITS[unit];spec=proposal['overlay_contract'];ir=spec_to_ir(spec,require_architecture=False)
    if list(spec['source_bindings'].values())!=[sha(blob)] or source.units not in (0,code):
        raise ValueError('Contrato separado no coincide con fuente o unidad.')
    origin=tuple(source.header.get('$INSBASE',(0.,0.,0.)))
    if len(origin)!=3 or not all(math.isfinite(v) and abs(v)<=1e9 for v in origin):
        raise ValueError('Punto base de fuente no compatible.')
    reports=[];out=io.BytesIO()
    with zipfile.ZipFile(out,'w',zipfile.ZIP_DEFLATED) as z:
        z.writestr('original/base.dxf',blob)
        for disc in sorted({r['discipline'] for r in ir['operations']}):
            d=ezdxf.new('R2018');d.units=code;d.header['$INSBASE']=origin
            records=[r for r in ir['operations'] if r['discipline']==disc]
            prefix='ARQ_'+ir['spec_sha256'][:8].upper()+'_'
            append_draft_entities(d,d.modelspace(),ir,records,units_per_m=1/factor,layer_prefix=prefix+'L_',block_prefix=prefix+'B_')
            buf=io.StringIO();d.write(buf);data=buf.getvalue().encode(d.output_encoding);check=read_document(data)
            count=sum(len(r['primitives']) for r in records)
            if len(check.modelspace())!=count or not all(e.has_xdata('ARQUITECT_DRAFT') for e in check.modelspace()) or check.units!=code or tuple(check.header['$INSBASE'])!=origin:
                raise ValueError('Geometría o unidades del overlay separado no verificables.')
            path=f'overlays/{disc}.dxf';z.writestr(path,data)
            reports.append({'path':path,'sha256':sha(data),'discipline':disc,'modelspace_entities':count,'unit':unit,'insbase':origin,'dxf_version':check.dxfversion})
        z.writestr('overlay-contract.json',json.dumps(spec,ensure_ascii=False,indent=2))
        z.writestr('overlay-review.json',json.dumps({'status':'separate_documentary_overlay_review_required','source_sha256':sha(blob),'proposal':proposal,'outputs':reports,
            'limitations':['No incluye geometría arquitectónica base. Abrir original sin guardar cambios y usar overlay como referencia/coordenadas comunes; verificar correspondencia en CAD.',
                           'No se valida XREF en software propietario, visualización, ubicación adecuada ni diseño técnico.']},ensure_ascii=False,indent=2))
    return out.getvalue()

def annotation_export(name,blob,config,request,confirmed):
    p=annotation_proposal(name,blob,config,request)
    if p['confirmation_sha256']!=confirmed:raise ValueError('La propuesta de anotaciones cambió; vuelve a confirmar.')
    return standalone_package(blob,config['unit'],p)

def standalone_export(name,blob,unit,level,spec,confirmed_coordinates,confirmed):
    p=standalone(name,blob,unit,level,spec,confirmed_coordinates)
    if p['confirmation_sha256']!=confirmed:raise ValueError('La propuesta de overlay separado cambió.')
    return standalone_package(blob,unit,p)
