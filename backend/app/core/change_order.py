"""Bounded drafting instruction interpreter; no semantic inference or engineering.
A model or person can supply structured actions; every mutation is deterministic,
requires a baseline contract, and compiles to a hash-bound preview before export.
"""
import copy,io,json,re,zipfile
from app.core.cad_revision import proposal_id
from app.core.draft_contract import key,text,number,point,points,preview_spec,compare_contracts,regenerate_contract

MAX_ACTIONS=100
SCHEMA='draft-change-order/v1'
DEC=r'[+-]?(?:\d+(?:\.\d*)?|\.\d+)'
ID=r'[A-Za-z0-9_.-]{1,48}'
COORD=rf'\(\s*({DEC})\s*,\s*({DEC})\s*\)'

def parse_controlled_language(raw):
    """Spanish/English commands with explicit coordinates in metres only."""
    if not isinstance(raw,str) or not raw or len(raw)>20000:raise ValueError('Orden de texto vacía o demasiado extensa.')
    actions=[]
    for n,line in enumerate(raw.splitlines(),1):
        line=line.strip()
        if not line:continue
        m=re.fullmatch(rf'(?:MOVER|MOVE)\s+({ID})\s+DX\s+({DEC})\s+DY\s+({DEC})',line,re.I)
        if m:
            actions.append({'action':'translate','id':m[1],'dx':float(m[2]),'dy':float(m[3]),'line':n});continue
        m=re.fullmatch(rf'(?:ROTACION|ROTATION)\s+({ID})\s+({DEC})',line,re.I)
        if m:
            actions.append({'action':'set_rotation','id':m[1],'rotation_deg':float(m[2]),'line':n});continue
        m=re.fullmatch(rf'(?:ESPESOR|THICKNESS)\s+({ID})\s+({DEC})',line,re.I)
        if m:
            actions.append({'action':'set_thickness','id':m[1],'thickness':float(m[2]),'line':n});continue
        m=re.fullmatch(rf'(?:ETIQUETA|LABEL)\s+({ID})\s+"([^"\r\n]+)"',line,re.I)
        if m:
            actions.append({'action':'set_text','id':m[1],'text':m[2],'line':n});continue
        m=re.fullmatch(rf'(?:ELIMINAR|REMOVE)\s+({ID})',line,re.I)
        if m:
            actions.append({'action':'remove','id':m[1],'line':n});continue
        m=re.fullmatch(rf'(?:RUTA|PATH)\s+({ID})\s+(.+)',line,re.I)
        if m:
            seq=m[2].split(';')
            q=[re.fullmatch(COORD,item.strip()) for item in seq]
            if all(q) and 2<=len(q)<=1000:
                actions.append({'action':'replace_path','id':m[1],'points':[[float(v[1]),float(v[2])] for v in q],'line':n});continue
        raise ValueError(f'Línea {n}: instrucción no reconocida. Usa comandos y valores explícitos; no se interpretan indicaciones ambiguas.')
    if not 1<=len(actions)<=MAX_ACTIONS:raise ValueError('Máximo 100 instrucciones.')
    return actions

def make_controlled_order(baseline,revision,source_ref,commands):
    preview=preview_spec(baseline)
    by_id={o['id']:o for o in baseline['operations']}
    actions=parse_controlled_language(commands)
    for a in actions:
        if a['id'] not in by_id:raise ValueError(f'Línea {a["line"]}: ID no localizado: {a["id"]}.')
        a.pop('line')
        a['expected_operation_sha256']=proposal_id(by_id[a['id']])
        a['source_ref']=source_ref
    return {'schema':SCHEMA,'baseline_sha256':preview['spec_sha256'],'revision':revision,'actions':actions}

def canonical_numbers(value):
    # Browser JSON serialisation collapses integral floats to integers.
    # Canonicalise the order before hashing so preview/export use identical semantics.
    if type(value) is float and value.is_integer():return int(value)
    if isinstance(value,list):return [canonical_numbers(v) for v in value]
    if isinstance(value,dict):return {k:canonical_numbers(v) for k,v in value.items()}
    return value

def apply_order(baseline,order):
    order=canonical_numbers(order)
    before=preview_spec(baseline)
    if not isinstance(order,dict) or set(order)!={'schema','baseline_sha256','revision','actions'} or order['schema']!=SCHEMA or before['spec_sha256']!=order['baseline_sha256']:
        raise ValueError('Orden o contrato base obsoleto.')
    revision=key(order['revision'])
    if revision==baseline['revision']:raise ValueError('Declara nueva revisión distinta.')
    actions=order['actions']
    if not isinstance(actions,list) or not 1<=len(actions)<=MAX_ACTIONS:raise ValueError('Máximo 100 acciones.')
    after=copy.deepcopy(baseline);after['revision']=revision
    by_id={o['id']:o for o in after['operations']};seen=set();evidence=[]
    for a in actions:
        if not isinstance(a,dict) or not {'action','id','source_ref'}<=set(a):raise ValueError('Acción sin procedencia.')
        oid=key(a['id']);source=text(a['source_ref']);action=a['action']
        if oid in seen:raise ValueError('Una acción por ID en cada orden; agrupa los cambios en una operación explícita.')
        seen.add(oid)
        old=by_id.get(oid)
        if action=='add':
            if set(a)!={'action','id','source_ref','operation'} or old or not isinstance(a['operation'],dict) or a['operation'].get('id')!=oid:
                raise ValueError('Alta inválida; declara operación completa con ID nuevo.')
            new={**copy.deepcopy(a['operation']),'source_ref':source}
            after['operations'].append(new);by_id[oid]=new
        else:
            if not old or a.get('expected_operation_sha256')!=proposal_id(old):
                raise ValueError(f'{oid}: operación no localizada o huella obsoleta.')
            new=copy.deepcopy(old);base={'action','id','source_ref','expected_operation_sha256'}
            if action=='translate':
                if set(a)!=base|{'dx','dy'} or not all(number(a[k]) for k in ('dx','dy')) or (a['dx']==0 and a['dy']==0):
                    raise ValueError('Desplazamiento DX/DY inválido.')
                def shift(q):
                    x,y=point(q);return [round(x+a['dx'],8),round(y+a['dy'],8)]
                for k in ('start','end','at','center'):
                    if k in new:new[k]=shift(new[k])
                for k in ('points','polygon'):
                    if k in new:new[k]=[shift(p) for p in new[k]]
            elif action=='replace_path':
                if set(a)!=base|{'points'} or old['kind'] not in ('route','polyline'):raise ValueError('Ruta solo para polilínea o recorrido previamente declarado.')
                new['points']=[list(q) for q in points(a['points'])]
            elif action=='set_rotation':
                if set(a)!=base|{'rotation_deg'} or old['kind']!='symbol' or not number(a['rotation_deg']):raise ValueError('Rotación absoluta solo para símbolo.')
                new['rotation_deg']=a['rotation_deg']
            elif action=='set_thickness':
                if set(a)!=base|{'thickness'} or old['kind']!='wall' or not number(a['thickness']):raise ValueError('Espesor explícito solo para contorno de muro.')
                new['thickness']=a['thickness']
            elif action=='set_text':
                if set(a)!=base|{'text'} or old['kind'] not in ('label','room'):raise ValueError('Texto solo para etiqueta o nombre descriptivo de recinto.')
                new['text' if old['kind']=='label' else 'label']=text(a['text'],70 if old['kind']=='room' else 120)
            elif action=='replace':
                if set(a)!=base|{'operation'} or not isinstance(a['operation'],dict) or a['operation'].get('id')!=oid:raise ValueError('Reemplazo requiere operación completa con mismo ID.')
                new=copy.deepcopy(a['operation'])
            elif action=='remove':
                if set(a)!=base:raise ValueError('Baja inválida.')
                new=None
            else:raise ValueError('Acción desconocida.')
            idx=next(i for i,o in enumerate(after['operations']) if o['id']==oid)
            if new is None:
                after['operations'].pop(idx);by_id.pop(oid)
            else:
                new['source_ref']=source
                after['operations'][idx]=new;by_id[oid]=new
        evidence.append({'id':oid,'action':action,'source_ref':source,'before':old,'after':new})
    report=compare_contracts(baseline,after)
    result={'status':'proposed_change_order_review_required','baseline_sha256':before['spec_sha256'],
            'order':order,'evidence':evidence,'proposed_contract':after,'delta':report,
            'limitations':['Interpretación literal de valores o acciones explícitas, no modelo de lenguaje ni inferencia técnica.',
                           'Las operaciones se aplican a copia documental; no se modifica archivo fuente ni se valida diseño.']}
    result['confirmation_sha256']=proposal_id(result)
    return result

def export_order(baseline,order,confirmation_sha256):
    result=apply_order(baseline,order)
    if result['confirmation_sha256']!=confirmation_sha256:raise ValueError('Orden cambiada o sin confirmar. Recalcula la propuesta.')
    data=regenerate_contract(baseline,result['proposed_contract'],result['delta']['diff_sha256'])
    out=io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(data)) as old,zipfile.ZipFile(out,'w',zipfile.ZIP_DEFLATED) as z:
        for p in old.namelist():z.writestr(p,old.read(p))
        z.writestr('change-order-review.json',json.dumps(result,ensure_ascii=False,indent=2))
    return out.getvalue()
