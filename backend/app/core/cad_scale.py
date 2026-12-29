"""Explicit scale calibration from two exact, independently measured CAD lines.

No inference from labels, unit header, drawing size, paper scale or model context.
The two references are a consistency check, not a survey/control certification.
"""
import math,re
from app.core.cad_base import read_document,UNITS,valid_cad_name
from app.core.cad_revision import sha,proposal_id
from app.core.draft_contract import text
from app.core.cad_source_analysis import read_source

MAX_LINES=1000
MAX_FACTOR=1000
MIN_FACTOR=1e-8
TOLERANCE=.01
HANDLE=re.compile(r'[0-9A-Fa-f]{1,16}\Z')

def line_record(e):
    if e.dxftype()!='LINE' or not e.is_alive:return None
    a=tuple(float(v) for v in e.dxf.start);b=tuple(float(v) for v in e.dxf.end)
    if len(a)!=3 or len(b)!=3 or not all(math.isfinite(v) and abs(v)<=1e9 for v in (*a,*b)) or abs(a[2])>1e-6 or abs(b[2])>1e-6:return None
    length=math.hypot(b[0]-a[0],b[1]-a[1])
    if length<=1e-8:return None
    return {'handle':e.dxf.handle,'layer':e.dxf.layer,'start_raw':a[:2],'end_raw':b[:2],'length_raw':length}

def lines(name,blob,layer,source_analysis=None):
    if not valid_cad_name(name) or not isinstance(layer,str):raise ValueError('Nombre o capa inválidos.')
    d,report=read_source(name,blob,source_analysis) if source_analysis is not None else (read_document(blob),None)
    if layer not in d.layers:raise ValueError('Capa de líneas no existe.')
    records=[];total=0
    for e in d.modelspace():
        if e.dxf.layer!=layer:continue
        q=line_record(e)
        if q:
            total+=1
            if len(records)<MAX_LINES:records.append(q)
    result={'source_file':name,'source_sha256':sha(blob),'insunits':d.units,'layer':layer,'lines':records,'total_lines':total,'truncated':total>len(records),
            'limitations':['Líneas WCS planas, no se infiere longitud real ni escala; selecciona dos referencias no paralelas cuya longitud real conozcas independientemente.']}
    if report is not None:result['source_analysis']=report
    return result

def calibrate(name,blob,request):
    if not valid_cad_name(name) or not isinstance(request,dict) or set(request)-{'source_analysis'}!={'schema','source_sha256','references'} or request['schema']!='cad-scale/v1' or request['source_sha256']!=sha(blob):
        raise ValueError('Solicitud de calibración no coincide con DXF.')
    refs=request['references']
    if not isinstance(refs,list) or len(refs)!=2:raise ValueError('Declara exactamente dos referencias independientes.')
    d,report=read_source(name,blob,request['source_analysis']) if 'source_analysis' in request else (read_document(blob),None)
    by_handle={}
    for e in d.modelspace():
        q=line_record(e)
        if q:by_handle[q['handle'].upper()]=q
    measurements=[];seen=set()
    for ref in refs:
        if not isinstance(ref,dict) or set(ref)!={'handle','length_m','source_ref'} or not isinstance(ref['handle'],str) or not HANDLE.fullmatch(ref['handle']):
            raise ValueError('Referencia debe identificar handle y longitud real.')
        h=ref['handle'].upper();v=ref['length_m'];evidence=text(ref['source_ref'],120)
        if h in seen or h not in by_handle or type(v) not in (float,int) or not math.isfinite(v) or not .0001<=v<=100000:
            raise ValueError('Referencia ausente, repetida o longitud real inválida.')
        seen.add(h);line=by_handle[h];factor=v/line['length_raw']
        if not MIN_FACTOR<=factor<=MAX_FACTOR:raise ValueError('Factor de escala fuera de límites documentales.')
        measurements.append({**line,'length_m':v,'m_per_raw_unit':factor,'source_ref':evidence})
    a,b=measurements
    va=[a['end_raw'][i]-a['start_raw'][i] for i in range(2)];vb=[b['end_raw'][i]-b['start_raw'][i] for i in range(2)]
    cos=abs(sum(x*y for x,y in zip(va,vb))/(a['length_raw']*b['length_raw']))
    angle=math.degrees(math.acos(min(1.,max(0.,cos))))
    factor=(a['m_per_raw_unit']+b['m_per_raw_unit'])/2
    disagreement=abs(a['m_per_raw_unit']-b['m_per_raw_unit'])/factor
    if angle<60-1e-8:raise ValueError('Referencias demasiado paralelas; elige dos direcciones separadas al menos 60°.')
    if disagreement>TOLERANCE:raise ValueError('Las dos longitudes implican escalas discordantes (>1%); corrige referencias antes de producir.')
    header=next((f for _,(code,f) in UNITS.items() if code==d.units),None)
    result={'status':'scale_review_required','source_file':name,'source_sha256':sha(blob),'source_insunits':d.units,'references':measurements,
            'm_per_raw_unit':factor,'relative_disagreement':disagreement,'reference_angle_deg':angle,'header_m_per_unit':header,
            'factor_to_header_ratio':factor/header if header else None,'header_disagrees':header is None or abs(factor-header)/factor>TOLERANCE,
            'limitations':['La tolerancia del 1% y separación angular de 60° son controles de consistencia del producto, no requisitos normativos.',
                         'Las longitudes reales provienen del usuario; dos referencias no garantizan escala de todas las zonas ni precisión topográfica.',
                         'No cambia el archivo ni INSUNITS. El overlay conserva el encabezado y coordenadas crudas de la base; revisar alineación en CAD.']}
    if report is not None:result['source_analysis']=report
    result['confirmation_sha256']=proposal_id(result);return result

def verify(name,blob,certificate):
    if not isinstance(certificate,dict) or set(certificate)!={'request','confirmation_sha256'}:raise ValueError('Confirma calibración explícita.')
    p=calibrate(name,blob,certificate['request'])
    if p['confirmation_sha256']!=certificate['confirmation_sha256']:raise ValueError('Calibración obsoleta o no confirmada.')
    return p
