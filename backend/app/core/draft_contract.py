"""Deterministic, editable architectural documentation from explicit design decisions.

No autonomous sizing, connectivity, system design, regulatory or safety approval.
All coordinates and symbols are supplied/approved by an author. Native CAD entities.
"""
import io,json,math,re,zipfile
from collections import defaultdict
import ezdxf,fitz
from ezdxf.enums import TextEntityAlignment
from app.core.cad_revision import sha,proposal_id
from app.core.plan_compiler import PAPERS,PT,DISCIPLINES,COLORS,PDF_COLORS

MAX_OPERATIONS=3000
MAX_POINTS=40000
MAX_EXPANDED_POINTS=120000
KEY=re.compile(r'[A-Za-z0-9_.-]{1,48}\Z')
KINDS={'wall','route','polyline','circle','label','dimension','symbol','room'}
SCHEMA='draft-contract/v1'

def number(x):
    return type(x) in (int,float) and math.isfinite(x) and abs(x)<=1e5

def point(p):
    if not isinstance(p,list) or len(p)!=2 or not all(number(x) for x in p):raise ValueError('Coordenada 2D inválida.')
    return tuple(float(x) for x in p)

def key(x):
    if not isinstance(x,str) or not KEY.fullmatch(x) or x in ('.','..'):raise ValueError('Identificador inválido.')
    return x

def text(x,maxlen=120):
    if not isinstance(x,str) or not 1<=len(x)<=maxlen or x.strip()!=x or not all(c.isprintable() for c in x):raise ValueError('Texto inválido.')
    try:x.encode('cp1252')
    except UnicodeError as exc:raise ValueError('Texto no compatible con fuente documental.') from exc
    return x

def points(raw,minn=2,maxn=1000):
    if not isinstance(raw,list) or not minn<=len(raw)<=maxn:raise ValueError('Número de vértices inválido.')
    q=[point(p) for p in raw]
    if any(a==b for a,b in zip(q,q[1:])):raise ValueError('Vértices consecutivos idénticos.')
    return q

def vector(a,b):
    dx,dy=b[0]-a[0],b[1]-a[1];d=math.hypot(dx,dy)
    if d<1e-5:raise ValueError('Longitud insuficiente.')
    return dx,dy,d

def translate(p,origin,theta):
    x,y=p;c=math.cos(theta);s=math.sin(theta)
    return (origin[0]+x*c-y*s,origin[1]+x*s+y*c)

def primitive(kind,**kw):
    return {'kind':kind,**kw}

def wall_polygon(a,b,t):
    dx,dy,d=vector(a,b)
    n=(-dy*t/(2*d),dx*t/(2*d))
    return [(a[0]+n[0],a[1]+n[1]),(b[0]+n[0],b[1]+n[1]),(b[0]-n[0],b[1]-n[1]),(a[0]-n[0],a[1]-n[1])]

def parse_symbol_library(raw):
    if not isinstance(raw,dict) or len(raw)>100:raise ValueError('Biblioteca de símbolos inválida.')
    result={}
    for name,items in raw.items():
        key(name)
        if not isinstance(items,list) or not 1<=len(items)<=50:raise ValueError('Símbolo vacío o complejo.')
        primitives=[]
        for item in items:
            if not isinstance(item,dict):raise ValueError('Primitiva inválida.')
            if item.get('kind')=='polyline' and set(item)=={'kind','points','closed'} and type(item['closed']) is bool:
                primitives.append(primitive('polyline',points=points(item['points']),closed=item['closed']))
            elif item.get('kind')=='circle' and set(item)=={'kind','center','radius'} and number(item['radius']) and 0<item['radius']<=20:
                primitives.append(primitive('circle',center=point(item['center']),radius=float(item['radius'])))
            else:raise ValueError('Símbolo solo admite polilíneas y círculos explícitos.')
        result[name]=primitives
    return result

def compile_op(op,library,scale):
    kind=op['kind'];d=op['discipline'];base={'id','level','discipline','kind','source_ref'}
    if kind=='wall':
        if set(op)!=base|{'start','end','thickness'} or not number(op['thickness']) or not 0<op['thickness']<=5:raise ValueError('Muro documental requiere eje y espesor explícitos.')
        return [primitive('polyline',points=wall_polygon(point(op['start']),point(op['end']),op['thickness']),closed=True)]
    if kind in ('route','polyline'):
        if set(op)!=base|{'points','closed'} or type(op['closed']) is not bool:raise ValueError('Polilínea inválida.')
        return [primitive('polyline',points=points(op['points']),closed=op['closed'])]
    if kind=='circle':
        if set(op)!=base|{'center','radius'} or not number(op['radius']) or not 0<op['radius']<=100:raise ValueError('Círculo inválido.')
        return [primitive('circle',center=point(op['center']),radius=float(op['radius']))]
    if kind=='label':
        if set(op)!=base|{'at','text'}:raise ValueError('Etiqueta inválida.')
        return [primitive('text',at=point(op['at']),value=text(op['text']))]
    if kind=='dimension':
        if set(op)!=base|{'start','end','offset'} or not number(op['offset']) or not .01<=abs(op['offset'])<=50:raise ValueError('Cota requiere dos puntos y separación declarada.')
        a,b=point(op['start']),point(op['end'])
        dx,dy,dist=vector(a,b);n=(-dy*op['offset']/dist,dx*op['offset']/dist)
        p,q=(a[0]+n[0],a[1]+n[1]),(b[0]+n[0],b[1]+n[1])
        return [primitive('dimension',start=a,end=b,offset=float(op['offset']),p=p,q=q,value=f'{dist:.3f} m')]
    if kind=='symbol':
        if set(op)!=base|{'symbol','at','rotation_deg'} or not number(op['rotation_deg']) or abs(op['rotation_deg'])>360:raise ValueError('Símbolo requiere ubicación y rotación explícitas.')
        name=key(op['symbol'])
        if name not in library:raise ValueError('Símbolo inexistente en biblioteca aprobada.')
        return [primitive('symbol',name=name,at=point(op['at']),rotation=float(op['rotation_deg']))]
    if kind=='room':
        if d!='arquitectura' or set(op)!=base|{'polygon','name','label'}:raise ValueError('Recinto requiere polígono y texto explícitos.')
        from shapely.geometry import Polygon
        pts=points(op['polygon'],3,1000)
        poly=Polygon(pts)
        if not poly.is_valid or poly.area<=.01:raise ValueError('Polígono de recinto inválido.')
        p=poly.representative_point()
        # Room boundary is not a wall. Text is documentary, no inferred floor area.
        return [primitive('polyline',points=pts,closed=True),primitive('text',at=(p.x,p.y),value=text(op['name'],48)+' '+text(op['label'],70))]
    raise ValueError('Operación desconocida.')

def spec_to_ir(spec,require_architecture=True):
    required={'schema','project','revision','units','paper','scale','levels','symbols','operations'}
    if not isinstance(spec,dict) or not required<=set(spec) or set(spec)-required-{'source_bindings'} or spec['schema']!=SCHEMA or spec['units']!='m':
        raise ValueError('Contrato inválido: draft-contract/v1, unidades m.')
    bindings=spec.get('source_bindings',{})
    if not isinstance(bindings,dict) or len(bindings)>6 or not all(isinstance(n,str) and re.fullmatch(r'[\w .()_-]{1,120}\.(?:ifc|dxf)',n,re.I) and isinstance(h,str) and re.fullmatch(r'[0-9a-f]{64}',h) for n,h in bindings.items()):
        raise ValueError('Vínculos de fuente IFC inválidos.')
    if require_architecture and bindings:raise ValueError('Contrato vinculado a fuente CAD/BIM: usa producción híbrida o copia CAD con fuentes correspondientes.')
    text(spec['project'],80);key(spec['revision'])
    if spec['paper'] not in PAPERS or spec['scale'] not in (20,25,50,75,100,150,200,250,500):raise ValueError('Papel o escala inválidos.')
    levels=spec['levels']
    if not isinstance(levels,list) or not 1<=len(levels)<=8 or len(set(key(x) for x in levels))!=len(levels):raise ValueError('Niveles inválidos.')
    lib=parse_symbol_library(spec['symbols'])
    ops=spec['operations']
    if not isinstance(ops,list) or not 1<=len(ops)<=MAX_OPERATIONS:raise ValueError('Operaciones vacías o demasiado numerosas.')
    records=[];seen=set();count=0;expanded_count=0
    for op in ops:
        if not isinstance(op,dict) or not {'id','level','discipline','kind','source_ref'}<=op.keys():raise ValueError('Operación sin procedencia o identidad.')
        oid=key(op['id']);level=key(op['level']);source=text(op['source_ref'])
        if oid in seen or level not in levels or op['discipline'] not in DISCIPLINES or op['kind'] not in KINDS:raise ValueError('ID, nivel, especialidad o tipo inválido.')
        seen.add(oid)
        if op['kind'] in ('route','polyline','room'):
            vertices=op.get('points',op.get('polygon'))
            count+=len(vertices) if isinstance(vertices,list) else 0
        if count>MAX_POINTS:raise ValueError('Límite de vértices excedido.')
        primitives=compile_op(op,lib,spec['scale'])
        for p in primitives:
            expanded_count+=sum(len(q['points']) if q['kind']=='polyline' else 8 for q in expanded(p,lib))
        if expanded_count>MAX_EXPANDED_POINTS:raise ValueError('Complejidad de símbolos y geometría excedida.')
        records.append({'id':oid,'level':level,'discipline':op['discipline'],'kind':op['kind'],'source_ref':source,
                        'operation_sha256':proposal_id(op),'primitives':primitives})
    for lvl in levels:
        if require_architecture and not any(o['level']==lvl and o['discipline']=='arquitectura' and o['kind'] in ('room','wall','polyline') for o in records):
            raise ValueError('Cada nivel requiere geometría arquitectónica explícita.')
    return {'spec_sha256':proposal_id(spec),'project':spec['project'],'revision':spec['revision'],'paper':spec['paper'],'scale':spec['scale'],
            'levels':levels,'library':lib,'operations':records,'source_bindings':bindings}

def expanded(p,lib):
    if p['kind']!='symbol':return [p]
    origin=p['at'];angle=math.radians(p['rotation'])
    result=[]
    for q in lib[p['name']]:
        if q['kind']=='circle':result.append(primitive('circle',center=translate(q['center'],origin,angle),radius=q['radius']))
        else:result.append(primitive('polyline',points=[translate(a,origin,angle) for a in q['points']],closed=q['closed']))
    return result

def extent(records,lib,scale):
    pts=[];factor=PT*1000/scale
    for r in records:
        for x in r['primitives']:
            for p in expanded(x,lib):
                k=p['kind']
                if k=='polyline':pts.extend(p['points'])
                elif k=='circle':
                    a,b=p['center'];rad=p['radius'];pts.extend([(a-rad,b-rad),(a+rad,b+rad)])
                elif k=='dimension':
                    pts.extend([p['start'],p['end'],p['p'],p['q']])
                    x=(p['p'][0]+p['q'][0])/2;y=(p['p'][1]+p['q'][1])/2
                    w=fitz.get_text_length(p['value'],fontsize=8)/factor
                    pts.extend([(x-w/2,y-8/factor),(x+w/2,y+8/factor)])
                else:
                    a,b=p['at'];w=fitz.get_text_length(p['value'],fontname='helv',fontsize=8)/factor
                    pts.extend([(a-w/2,b-8/factor),(a+w/2,b+8/factor)])
    if not pts:raise ValueError('Sin geometría.')
    return [min(q[0] for q in pts),min(q[1] for q in pts),max(q[0] for q in pts),max(q[1] for q in pts)]

def sheets_for(ir):
    result=[]
    for level in ir['levels']:
        base=[o for o in ir['operations'] if o['level']==level and o['discipline']=='arquitectura']
        for disc in sorted({o['discipline'] for o in ir['operations'] if o['level']==level},key=lambda d:(d!='arquitectura',d)):
            records=base if disc=='arquitectura' else base+[o for o in ir['operations'] if o['level']==level and o['discipline']==disc]
            result.append((level,disc,records))
    return result

def level_extent(ir,level):
    # All discipline sheets share scale and framing on the same level.
    return extent([r for r in ir['operations'] if r['level']==level],ir['library'],ir['scale'])

def preview_spec(spec):
    ir=spec_to_ir(spec)
    result=[]
    for level,disc,records in sheets_for(ir):
        b=level_extent(ir,level)
        pw,ph=PAPERS[ir['paper']]
        if (b[2]-b[0])*1000/ir['scale']>pw-30 or (b[3]-b[1])*1000/ir['scale']>ph-75:
            raise ValueError(f'{level}/{disc}: geometría no cabe a la escala declarada.')
        result.append({'level':level,'discipline':disc,'operation_ids':[r['id'] for r in records],'bounds_m':b})
    return {'status':'draft_contract_review_required','spec_sha256':ir['spec_sha256'],'sheets':result,
            'operations':[{k:r[k] for k in ('id','level','discipline','kind','source_ref','operation_sha256')} for r in ir['operations']],
            'limitations':['Geometría y símbolos explícitos del autor; no dimensionamiento o diseño de instalaciones, rutas ni aprobación técnica.',
                           'Muros son contornos de eje/espesor declarados, recintos son polígonos documentales, no unión automática ni aberturas.',
                           'La cota mide distancia entre puntos declarados. No constituye verificación de medida normativa.']}

def append_draft_entities(doc,msp,ir,records,units_per_m=1.,layer_prefix='DRAFT_',block_prefix='SYM_'):
    if 'ARQUITECT_DRAFT' not in doc.appids:doc.appids.new('ARQUITECT_DRAFT')
    height=8/(PT*1000/ir['scale'])*units_per_m
    def scaled(q):return tuple(v*units_per_m for v in q)
    # Only used library blocks are included; primitives are document-owned inputs.
    for r in records:
        layer=layer_prefix+r['discipline'].upper()+'_'+r['kind'].upper()
        if layer not in doc.layers:doc.layers.new(layer,dxfattribs={'color':COLORS[r['discipline']]})
        for p in r['primitives']:
            attr={'layer':layer}
            if p['kind']=='polyline':ent=msp.add_lwpolyline([scaled(q) for q in p['points']],close=p['closed'],dxfattribs=attr)
            elif p['kind']=='circle':ent=msp.add_circle(scaled(p['center']),p['radius']*units_per_m,dxfattribs=attr)
            elif p['kind']=='text':
                ent=msp.add_text(p['value'],dxfattribs={**attr,'height':height})
                ent.set_placement(scaled(p['at']),align=TextEntityAlignment.MIDDLE_CENTER)
            elif p['kind']=='dimension':
                item=msp.add_aligned_dim(p1=scaled(p['start']),p2=scaled(p['end']),distance=p['offset']*units_per_m,text=p['value'],dxfattribs=attr,
                    override={'dimtxt':height,'dimasz':height*.8,'dimtad':1})
                item.render();ent=item.dimension
            elif p['kind']=='symbol':
                name=block_prefix+p['name']
                if name not in doc.blocks:
                    block=doc.blocks.new(name)
                    for q in ir['library'][p['name']]:
                        if q['kind']=='polyline':block.add_lwpolyline([scaled(v) for v in q['points']],close=q['closed'])
                        else:block.add_circle(scaled(q['center']),q['radius']*units_per_m)
                ent=msp.add_blockref(name,scaled(p['at']),dxfattribs={**attr,'rotation':p['rotation']})
            else:raise ValueError('Primitiva no soportada.')
            ent.set_xdata('ARQUITECT_DRAFT',[(1000,ir['spec_sha256']),(1000,r['id']),(1000,r['operation_sha256']),(1000,r['source_ref'])])


def dxf_sheet(ir,level,disc,records):
    doc=ezdxf.new('R2018');doc.units=6
    msp=doc.modelspace()
    append_draft_entities(doc,msp,ir,records)
    b=level_extent(ir,level);pw,ph=PAPERS[ir['paper']]
    paper=doc.layouts.new('LAMINA');paper.page_setup(size=(pw,ph),margins=(5,5,5,5),units='mm')
    paper.add_lwpolyline([(5,5),(pw-5,5),(pw-5,ph-5),(5,ph-5)],close=True)
    paper.add_text(f'{ir["project"]} | {level} | {disc} | Rev {ir["revision"]}',dxfattribs={'insert':(15,ph-17),'height':4})
    paper.add_text(f'BORRADOR DOCUMENTAL - 1:{ir["scale"]}',dxfattribs={'insert':(15,ph-25),'height':3})
    vp=paper.add_viewport(center=(pw/2,ph-42-(ph-75)/2),size=(pw-30,ph-75),view_center_point=((b[0]+b[2])/2,(b[1]+b[3])/2),view_height=(ph-75)*ir['scale']/1000)
    vp.dxf.flags|=16384
    out=io.StringIO();doc.write(out);data=out.getvalue().encode()
    check=ezdxf.read(io.StringIO(data.decode()))
    if len(check.modelspace())!=sum(len(r['primitives']) for r in records) or not all(e.has_xdata('ARQUITECT_DRAFT') for e in check.modelspace()):
        raise ValueError('La relectura no confirma entidades documentales.')
    return data

def draw_draft_records(page,xy,ir,records,factor):
    for r in records:
        color=PDF_COLORS[r['discipline']]
        for original in r['primitives']:
            for p in expanded(original,ir['library']):
                k=p['kind']
                if k=='polyline':
                    q=[xy(x) for x in p['points']]
                    if p['closed']:q.append(q[0])
                    page.draw_polyline(q,color=color,width=.65)
                elif k=='circle':page.draw_circle(xy(p['center']),p['radius']*factor,color=color,width=.65)
                elif k=='dimension':
                    a,b1,p1,q=map(xy,(p['start'],p['end'],p['p'],p['q']))
                    page.draw_polyline([a,p1,q,b1],color=color,width=.5)
                    cx=(p1[0]+q[0])/2;cy=(p1[1]+q[1])/2
                    page.insert_text((cx-fitz.get_text_length(p['value'],fontsize=8)/2,cy-3),p['value'],fontsize=8,color=color)
                else:
                    x,y=xy(p['at']);w=fitz.get_text_length(p['value'],fontsize=8)
                    page.insert_text((x-w/2,y+3),p['value'],fontsize=8,color=color)

def pdf_sheet(ir,level,disc,records):
    b=level_extent(ir,level);pw,ph=PAPERS[ir['paper']];factor=1000*PT/ir['scale']
    ox=15*PT+((pw-30)*PT-(b[2]-b[0])*factor)/2
    oy=42*PT+((ph-75)*PT-(b[3]-b[1])*factor)/2
    def xy(q):return (ox+(q[0]-b[0])*factor,oy+(b[3]-q[1])*factor)
    with fitz.open() as pdf:
        page=pdf.new_page(width=pw*PT,height=ph*PT)
        page.draw_rect(fitz.Rect(5*PT,5*PT,(pw-5)*PT,(ph-5)*PT),color=(.2,.2,.2),width=.6)
        page.insert_text((15*PT,17*PT),f'{ir["project"]} | {level} | {disc} | Rev {ir["revision"]} | 1:{ir["scale"]}',fontsize=13)
        page.insert_text((15*PT,26*PT),'BORRADOR DOCUMENTAL - operaciones explicitas; revision profesional requerida.',fontsize=9)
        draw_draft_records(page,xy,ir,records,factor)
        page.insert_text((15*PT,(ph-12)*PT),'No certifica geometria de obra, dimensionamiento ni cumplimiento normativo.',fontsize=8)
        return pdf.tobytes()

def generate_spec(spec,confirmed_sha256):
    review=preview_spec(spec);ir=spec_to_ir(spec)
    if confirmed_sha256!=review['spec_sha256']:raise ValueError('Contrato cambiado o no confirmado. Revisa la versión actual.')
    out=io.BytesIO()
    with zipfile.ZipFile(out,'w',zipfile.ZIP_DEFLATED) as z:
        for i,(level,disc,records) in enumerate(sheets_for(ir)):
            dxf=dxf_sheet(ir,level,disc,records);pdf=pdf_sheet(ir,level,disc,records)
            paths={f'planos/{level}/{disc}.dxf':dxf,f'planos/{level}/{disc}.pdf':pdf}
            for path,data in paths.items():z.writestr(path,data)
            review['sheets'][i]['files']={p:sha(d) for p,d in paths.items()}
            review['sheets'][i]['entity_count']=sum(len(r['primitives']) for r in records)
        z.writestr('review.json',json.dumps(review,ensure_ascii=False,indent=2))
        z.writestr('design-contract.json',json.dumps(spec,ensure_ascii=False,indent=2))
    return out.getvalue()


def preview_sheet(spec,level,discipline,confirmed_sha256):
    review=preview_spec(spec);ir=spec_to_ir(spec)
    if review['spec_sha256']!=confirmed_sha256:raise ValueError('Contrato cambiado; recalcula la vista previa.')
    for lvl,disc,records in sheets_for(ir):
        if (lvl,disc)==(level,discipline):
            data=pdf_sheet(ir,lvl,disc,records)
            with fitz.open(stream=data,filetype='pdf') as d:
                p=d[0];scale=min(1.,1400/max(p.rect.width,p.rect.height))
                return p.get_pixmap(matrix=fitz.Matrix(scale,scale),alpha=False).tobytes('png')
    raise ValueError('Lámina no localizada.')


def sheet_signatures(spec):
    ir=spec_to_ir(spec);preview_spec(spec)
    result={}
    for level,disc,records in sheets_for(ir):
        symbols={p['name'] for r in records for p in r['primitives'] if p['kind']=='symbol'}
        sig={'project':ir['project'],'level':level,'discipline':disc,'paper':ir['paper'],'scale':ir['scale'],
             'level_extent':level_extent(ir,level),'operations':[{'id':r['id'],'sha256':r['operation_sha256']} for r in records],
             'symbols':{n:ir['library'][n] for n in sorted(symbols)}}
        result[(level,disc)]={'signature':proposal_id(sig),'operation_ids':[r['id'] for r in records]}
    return ir,result


def compare_contracts(baseline,current):
    old,old_s=sheet_signatures(baseline);new,new_s=sheet_signatures(current)
    if old['project']!=new['project']:raise ValueError('Los contratos deben pertenecer al mismo proyecto declarado.')
    if old['revision']==new['revision']:raise ValueError('Declara una revisión nueva distinta.')
    a={r['id']:r for r in old['operations']};b={r['id']:r for r in new['operations']}
    changes=[]
    for oid in sorted(a.keys()|b.keys()):
        p,q=a.get(oid),b.get(oid)
        if not p or not q or p['operation_sha256']!=q['operation_sha256']:
            changes.append({'id':oid,'status':'added' if not p else 'removed' if not q else 'changed',
                            'before':{k:p[k] for k in ('level','discipline','kind','source_ref','operation_sha256')} if p else None,
                            'after':{k:q[k] for k in ('level','discipline','kind','source_ref','operation_sha256')} if q else None})
    sheets=[]
    for (level,disc) in sorted(old_s.keys()|new_s.keys()):
        p,q=old_s.get((level,disc)),new_s.get((level,disc))
        status='new_sheet' if not p else 'removed_sheet_review' if not q else 'regenerate' if p['signature']!=q['signature'] else 'retain_previous_sheet'
        sheets.append({'level':level,'discipline':disc,'status':status,'before':p,'after':q})
    report={'status':'revision_review_required','baseline_sha256':old['spec_sha256'],'current_sha256':new['spec_sha256'],
            'baseline_revision':old['revision'],'current_revision':new['revision'],'operation_changes':changes,'sheets':sheets,
            'limitations':['Las láminas sin cambios materiales conservan su revisión previa; si necesitas reetiquetar todas, genera paquete completo.',
                           'Una lámina removida se informa, no se elimina ningún archivo. No inferimos impacto de diseño ni trazabilidad de decisiones fuera del contrato.',
                           'La comparación no autentica autoría ni aprobación. Revisa operaciones y resultado antes de emitir.']}
    report['diff_sha256']=proposal_id(report)
    return report


def regenerate_contract(baseline,current,confirmed_diff_sha256):
    report=compare_contracts(baseline,current)
    if report['diff_sha256']!=confirmed_diff_sha256:raise ValueError('Revisión obsoleta; confirma el delta actual.')
    ir=spec_to_ir(current);selected={(x['level'],x['discipline']):x for x in report['sheets'] if x['status'] in ('new_sheet','regenerate')}
    out=io.BytesIO()
    with zipfile.ZipFile(out,'w',zipfile.ZIP_DEFLATED) as z:
        for level,disc,records in sheets_for(ir):
            if (level,disc) not in selected:continue
            dxf,pdf=dxf_sheet(ir,level,disc,records),pdf_sheet(ir,level,disc,records)
            data={f'planos/{level}/{disc}.dxf':dxf,f'planos/{level}/{disc}.pdf':pdf}
            for path,blob in data.items():z.writestr(path,blob)
            selected[(level,disc)]['files']={p:sha(v) for p,v in data.items()}
        z.writestr('revision-review.json',json.dumps(report,ensure_ascii=False,indent=2))
        z.writestr('current-contract.json',json.dumps(current,ensure_ascii=False,indent=2))
    return out.getvalue()


def preview_overlay(spec):
    ir=spec_to_ir(spec,require_architecture=False)
    return {'status':'overlay_review_required','spec_sha256':ir['spec_sha256'],'levels':ir['levels'],'paper':ir['paper'],'scale':ir['scale'],
            'operations':[{k:r[k] for k in ('id','level','discipline','kind','source_ref','operation_sha256')} for r in ir['operations']],
            'source_bindings':ir['source_bindings'],
            'limitations':['Operaciones documentales declaradas; coordenadas se deben confirmar con el IFC de entrada. No modifica el modelo ni diseña instalaciones.']}
