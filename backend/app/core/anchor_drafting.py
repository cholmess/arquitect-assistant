"""IFC-derived room anchors and explicitly authorized repetitive drafting rules."""
import math,re
from shapely.geometry import Polygon,Point,LineString
from app.core.cad_revision import sha,proposal_id
from app.core.plan_compiler import geometry,levels_from_config,valid_name,DISCIPLINES,PAPERS
from app.core.draft_contract import key,text,point,number,parse_symbol_library,translate,preview_overlay
from app.core.ifc_runtime import cached_views

MAX_ANCHORS=2000
MAX_RULES=100
MAX_PLACEMENTS=2000
SCHEMA='anchor-rules/v1'

def catalog(name,blob,config,*,geometry_cache=None):
    if not valid_name(name):raise ValueError('Nombre IFC inválido.')
    if not isinstance(config,dict) or set(config) not in ({'levels'},{'levels','sheet_profile'}):raise ValueError('Declara niveles y cortes explícitos.')
    levels=levels_from_config(config)
    for l in levels:key(l['level'])
    views=[{'mode':'section','z':l['section_z'],'bottom':l['band_bottom'],'top':l['band_top']} for l in levels]
    results=cached_views(geometry,blob,{'views':views,'include_rooms':True,'rooms_only':True},geometry_cache)
    digest=sha(blob);anchors=[];omitted=[]
    for l,r in zip(levels,results):
        # An entity omitted from this view can still duplicate a globally
        # assigned IFC GUID. Never certify an ID only among drawable rooms.
        guid_steps={}
        for x in r['rooms']+r['room_omissions']:
            guid_steps.setdefault(x.get('guid'),set()).add(x.get('step_id'))
        guids={g:len(steps) for g,steps in guid_steps.items()}
        for x in r['room_omissions']:
            omitted.append({'level':l['level'],**x})
        for room in r['rooms']:
            guid=room.get('guid')
            if not isinstance(guid,str) or not guid or guids[guid]!=1:
                omitted.append({'level':l['level'],'step_id':room.get('step_id'),'guid':guid,'reason':'ambiguous_guid'})
                continue
            poly=Polygon(room['polygon'])
            if not poly.is_valid or poly.area<=0:
                omitted.append({'level':l['level'],'step_id':room['step_id'],'guid':guid,'reason':'invalid_polygon'})
                continue
            p=poly.representative_point()
            record={'level':l['level'],'guid':guid,'step_id':room['step_id'],'name':room.get('name'),'label':room.get('label'),
                    'source_file':name,'source_sha256':digest,'position_m':[round(p.x,5),round(p.y,5)],'polygon_m':room['polygon'],
                    'section_area_m2':round(poly.area,3)}
            record['anchor_id']=proposal_id({'level':record['level'],'guid':guid,'source_sha256':digest,'position_m':record['position_m'],'polygon_m':record['polygon_m']})
            anchors.append(record)
            if len(anchors)>MAX_ANCHORS:raise ValueError('Límite de anclajes excedido; divide niveles.')
    anchors.sort(key=lambda a:(a['level'],str(a.get('name')),a['guid']))
    omitted.sort(key=lambda a:(str(a.get('level')),str(a.get('guid')),str(a.get('step_id')),str(a.get('reason'))))
    result={'status':'anchor_catalog_review_required','source_file':name,'source_sha256':digest,'levels':levels,'anchors':anchors,'omitted':omitted,
            'limitations':['Punto representativo dentro de polígono de corte IfcSpace cerrado, no centro técnico ni ubicación de diseño.',
                           'Solo recintos con geometría representable; IDs de fuente y niveles explícitos. No garantiza área normativa ni registro con otros modelos.']}
    if 'sheet_profile' in config:
        from app.core.sheet_profile import validate_profile
        validate_profile(config['sheet_profile'],{l['level'] for l in levels},DISCIPLINES)
        result['sheet_profile_sha256']=proposal_id(config['sheet_profile'])
    result['catalog_sha256']=proposal_id(result)
    return result

def anchor_identity(anchor):
    return (anchor["level"],anchor.get("source_kind","IFC"),anchor["name"] if anchor.get("source_kind")=="DXF" else anchor["guid"])


def make_overlay(catalogue,request,allow_empty=False):
    required={'schema','catalog_sha256','project','revision','scale','paper','symbols','rules'}
    if not isinstance(request,dict) or set(request)!=required or request['schema']!=SCHEMA or request['catalog_sha256']!=catalogue['catalog_sha256']:
        raise ValueError('Catálogo de anclajes obsoleto o solicitud inválida.')
    text(request['project'],80);key(request['revision'])
    scale=request['scale'];paper=request['paper']
    if scale not in (20,25,50,75,100,150,200,250,500) or paper not in PAPERS:raise ValueError('Escala o papel inválidos.')
    library=parse_symbol_library(request['symbols'])
    rules=request['rules']
    if not isinstance(rules,list) or not 1<=len(rules)<=MAX_RULES:raise ValueError('Máximo 100 reglas explícitas.')
    by_id={a['anchor_id']:a for a in catalogue['anchors']}
    if len(by_id)!=len(catalogue['anchors']):raise ValueError('Catálogo contiene identificadores duplicados.')
    ops=[];proof=[];blockers=[];seen_prefix=set();seen_operations=set();seen_rule_anchors=set();total=0
    for rule in rules:
        base={'id_prefix','kind','discipline','anchor_ids','offset_m','source_ref'}
        if not isinstance(rule,dict) or not base<=rule.keys():raise ValueError('Regla incompleta.')
        prefix=key(rule['id_prefix'])
        if len(prefix)>25 or prefix in seen_prefix:raise ValueError('Prefijo de regla inválido o repetido.')
        seen_prefix.add(prefix)
        kind=rule['kind'];disc=rule['discipline'];source=text(rule['source_ref'],72)
        if disc not in DISCIPLINES or kind not in ('symbol','label'):raise ValueError('Regla solo admite símbolo o etiqueta documental.')
        ids=rule['anchor_ids']
        if not isinstance(ids,list) or not ids or not all(isinstance(i,str) for i in ids) or len(set(ids))!=len(ids):raise ValueError('Selecciona anclajes explícitos sin repetir.')
        total+=len(ids)
        if total>MAX_PLACEMENTS:raise ValueError('Máximo 2000 colocaciones por solicitud.')
        offset=point(rule['offset_m'])
        if kind=='symbol':
            if set(rule)!=base|{'symbol','rotation_deg'} or rule.get('symbol') not in library or not number(rule.get('rotation_deg')) or abs(rule['rotation_deg'])>360:
                raise ValueError('Declara símbolo de biblioteca y rotación absoluta.')
            symbol=rule['symbol'];theta=math.radians(rule['rotation_deg'])
        else:
            if set(rule)!=base|{'template'} or not isinstance(rule['template'],str):raise ValueError('Plantilla de etiqueta inválida.')
            template=text(rule['template'],80)
            if re.search(r'\{(?!name\}|label\})|(?<!\{name)(?<!\{label)\}',template):raise ValueError('Solo se permiten variables {name} y {label}.')
        for aid in ids:
            a=by_id.get(aid)
            if not a:raise ValueError('Anclaje no localizado; recalcula catálogo.')
            oid=prefix+'-'+proposal_id(anchor_identity(a))[:16]
            if oid in seen_operations:raise ValueError('Colisión de ID de operación.')
            seen_operations.add(oid)
            p=(round(a['position_m'][0]+offset[0],5),round(a['position_m'][1]+offset[1],5))
            room=Polygon(a['polygon_m'])
            evidence={'anchor_id':aid,'level':a['level'],'guid':a['guid'],'step_id':a['step_id'],'position_m':p,'source_sha256':a['source_sha256'],'rule':prefix}
            if not room.contains(Point(p)):
                blockers.append({**evidence,'reason':'offset_outside_room'});continue
            if kind=='symbol':
                inside=True
                for q in library[symbol]:
                    if q['kind']=='circle':
                        c=translate(q['center'],p,theta)
                        # Distance to true boundary avoids polygonal buffer under-approximation.
                        if not room.contains(Point(c)) or room.boundary.distance(Point(c))<=q['radius']:
                            inside=False;break
                    else:
                        pts=[translate(x,p,theta) for x in q['points']]
                        if q['closed']:pts.append(pts[0])
                        if not room.contains(LineString(pts)):inside=False;break
                if not inside:
                    blockers.append({**evidence,'reason':'symbol_footprint_outside_room'});continue
                # Same symbol at identical position in same room/discipline is likely duplicate documentation.
                identity=(aid,disc,symbol,p,rule['rotation_deg'])
                if identity in seen_rule_anchors:
                    blockers.append({**evidence,'reason':'duplicate_symbol_position'});continue
                seen_rule_anchors.add(identity)
                extra={'symbol':symbol,'rotation_deg':rule['rotation_deg']}
            else:
                if ('{name}' in template and not a.get('name')) or ('{label}' in template and not a.get('label')):
                    blockers.append({**evidence,'reason':'missing_explicit_room_metadata'});continue
                try:value=text(template.replace('{name}',str(a.get('name') or '')).replace('{label}',str(a.get('label') or '')))
                except ValueError:
                    blockers.append({**evidence,'reason':'unsupported_label_text'});continue
                extra={'text':value}
            source_with_anchor=f"{source} | {a.get('source_kind','IFC')} {a['guid']}"
            text(source_with_anchor,120)
            ops.append({'id':oid,'level':a['level'],'discipline':disc,'kind':kind,'source_ref':source_with_anchor,'at':list(p),**extra})
            proof.append({**evidence,'operation_id':oid})
    if not ops and not allow_empty:raise ValueError('Ninguna colocación elegible; revisa anclajes, offsets y geometría de símbolo.')
    spec={'schema':'draft-contract/v1','project':request['project'],'revision':request['revision'],'units':'m','paper':paper,'scale':scale,
          'levels':[l['level'] for l in catalogue['levels']],'symbols':request['symbols'],'operations':ops,'source_bindings':{catalogue['source_file']:catalogue['source_sha256']}}
    check=preview_overlay(spec) if ops else None
    result={'status':'anchored_overlay_review_required','catalog_sha256':catalogue['catalog_sha256'],'requested':total,'proposed':len(ops),
            'blocked':blockers,'provenance':proof,'overlay_contract':spec,'overlay_spec_sha256':check['spec_sha256'] if check else None,'rules_request':request,
            'limitations':['Ubicaciones propuestas desde regla explícita y polígono de recinto. No implica ubicación de diseño deseable, clearance, circuitos, cálculo ni seguridad.',
                           'Símbolo geométrico debe quedar dentro del recinto; no se revisa solapamiento con otras instalaciones ni artefactos. Etiquetas quedan en punto interior; su texto no se comprueba dentro del recinto.',
                           'Contrato vinculado por SHA-256 a la fuente CAD/BIM; usuario confirma y revisa la documentación antes de emitir.']}
    result['confirmation_sha256']=proposal_id(result)
    return result


def schedule_to_rules(catalogue,rows_blob,templates):
    """Convert an explicit equipment schedule + office placement templates into rules.

    Quantities and offset templates come from the author, never inferred from room use.
    """
    import csv,io
    if not rows_blob or len(rows_blob)>512*1024:raise ValueError('Cuadro de recintos vacío o mayor a 512 KB.')
    required={'project','revision','scale','paper','symbols','templates'}
    if not isinstance(templates,dict) or set(templates)!=required:raise ValueError('Configuración de plantillas inválida.')
    library=parse_symbol_library(templates['symbols'])
    temp=templates['templates']
    if not isinstance(temp,dict) or not 1<=len(temp)<=100:raise ValueError('Biblioteca de ubicaciones inválida.')
    for name,entries in temp.items():
        key(name)
        if not isinstance(entries,list) or not 1<=len(entries)<=20:raise ValueError('Plantilla requiere 1–20 ubicaciones aprobadas.')
        for item in entries:
            if not isinstance(item,dict) or set(item)!={'offset_m','rotation_deg'} or not number(item['rotation_deg']) or abs(item['rotation_deg'])>360:
                raise ValueError('Ubicación de plantilla inválida.')
            point(item['offset_m'])
    by_name={};by_guid={}
    for a in catalogue['anchors']:
        by_guid.setdefault((a['level'],a['guid']),[]).append(a)
        if a.get('name'):by_name.setdefault((a['level'],a['name']),[]).append(a)
    try:
        reader=csv.DictReader(io.StringIO(rows_blob.decode('utf-8-sig'),newline=''),strict=True)
        if reader.fieldnames!=['level','room','discipline','symbol','template','quantity','source_ref']:
            raise ValueError('CSV debe contener: level,room,discipline,symbol,template,quantity,source_ref.')
        groups={};blocks=[];included=[];seen=set();requested=0;row_count=0
        for n,row in enumerate(reader,2):
            row_count+=1
            if n>2001:raise ValueError('Máximo 2000 filas.')
            if None in row or not all(isinstance(v,str) and v.strip()==v and v for v in row.values()):raise ValueError(f'Fila {n} inválida.')
            level,room,disc,sym,template,qty,source=(row[k] for k in reader.fieldnames)
            key(level);text(room,100);key(sym);key(template);text(source,72)
            if disc not in DISCIPLINES:raise ValueError(f'Fila {n}: especialidad inválida.')
            if not re.fullmatch(r'[1-9][0-9]?',qty) or int(qty)>20:raise ValueError(f'Fila {n}: cantidad inválida.')
            requested+=int(qty)
            if requested>MAX_PLACEMENTS:raise ValueError('Máximo 2000 ubicaciones totales.')
            identity=(level,room,disc,sym,template)
            if identity in seen:
                blocks.append({'row':n,'room':room,'reason':'duplicate_schedule_row','quantity':int(qty)});continue
            seen.add(identity)
            # The CSV column accepts a room name OR GUID/handle; an exact
            # name colliding with a different anchor's GUID is ambiguous.
            matches=list({a['anchor_id']:a for a in by_guid.get((level,room),[])+by_name.get((level,room),[])}.values())
            if len(matches)!=1:
                blocks.append({'row':n,'room':room,'reason':'room_not_unique_or_missing','quantity':int(qty)});continue
            if sym not in library or template not in temp or len(temp[template])!=int(qty):
                blocks.append({'row':n,'room':room,'reason':'missing_symbol_template_or_quantity_mismatch','quantity':int(qty)});continue
            a=matches[0];rule_ids=[]
            for item in temp[template]:
                props={'kind':'symbol','discipline':disc,'symbol':sym,'offset_m':item['offset_m'],'rotation_deg':item['rotation_deg'],'source_ref':source}
                signature=proposal_id(props);prefix='S'+signature[:20]
                group=groups.setdefault(signature,{'id_prefix':prefix,**props,'anchor_ids':[]})
                if a['anchor_id'] in group['anchor_ids']:
                    blocks.append({'row':n,'room':room,'reason':'duplicate_template_position','quantity':1});continue
                group['anchor_ids'].append(a['anchor_id'])
                rule_ids.append(prefix)
            included.append({'row':n,'room':room,'level':level,'anchor_id':a['anchor_id'],'rule_prefixes':rule_ids,'quantity':int(qty)})
        if not groups:raise ValueError('No hay filas de cuadro elegibles.')
        if len(groups)>MAX_RULES:raise ValueError('Demasiadas combinaciones distintas; agrupa por plantilla y fuente.')
        request={'schema':SCHEMA,'catalog_sha256':catalogue['catalog_sha256'],'project':templates['project'],'revision':templates['revision'],'scale':templates['scale'],'paper':templates['paper'],'symbols':templates['symbols'],'rules':list(groups.values())}
        proposal=make_overlay(catalogue,request)
        result={'status':'schedule_overlay_review_required','schedule_sha256':sha(rows_blob),'templates_sha256':proposal_id(templates),'catalog_sha256':catalogue['catalog_sha256'],
                'input_rows':row_count,'requested_placements':requested,'proposed':proposal['proposed'],'schedule_blockers':blocks,'resolved_rows':included,'placement_proposal':proposal,'rules_count':len(groups),
                'limitations':['Cantidad y desplazamientos de plantilla son decisiones explícitas del autor, no reglas de diseño ni cálculo.',
                               'Nombres de recintos deben ser únicos por nivel o usa GUID. Filas y colocaciones bloqueadas requieren revisión, no se rellenan.']}
        result['confirmation_sha256']=proposal_id(result)
        return result
    except (UnicodeError,csv.Error) as exc:
        raise ValueError('CSV UTF-8 inválido.') from exc
