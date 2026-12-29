"""Evidence-backed internal documentary QA queue; never design approval.

The issue archive remains the authoritative source. Decisions are explicit human
notes, bound to the exact archive and queue digest, not a signature. Nothing is
written back into the source package.
"""
import csv, io, json, re, stat, zipfile, subprocess, sys
from pathlib import Path
from datetime import datetime, timezone
from collections import defaultdict, Counter
from app.core.cad_revision import sha, proposal_id
from app.core.issue_assembly import (MAX_ARCHIVE, MAX_EXPANDED, MAX_JSON, MAX_SHEETS,
    PLAN, META, digest, require, inspect)
from app.core.plan_compiler import DISCIPLINES

MAX_QUEUE=1200
MAX_RECORDS=100_000
MAX_DECISIONS=1600
META_REVIEW=META|{'sheet-register.csv'}


def _read_archive(blob):
    require(isinstance(blob,bytes) and 0<len(blob)<=MAX_ARCHIVE,'ZIP vacío o superior a 48 MB.')
    try:
        with zipfile.ZipFile(io.BytesIO(blob)) as z:
            members=z.infolist();names=[m.filename for m in members]
            require(1<=len(names)<=MAX_SHEETS*2+len(META_REVIEW) and len(set(names))==len(names),'Número de archivos o rutas repetidas no compatibles.')
            require(all(n in META_REVIEW or PLAN.fullmatch(n) for n in names),'ZIP contiene rutas o archivos ajenos a una emisión IFC.')
            require(all(not m.is_dir() and not (m.flag_bits&1) and not stat.S_ISLNK(m.external_attr>>16) and m.compress_type in (zipfile.ZIP_DEFLATED,zipfile.ZIP_STORED) for m in members),'ZIP cifrado, enlace o método no permitido.')
            require(sum(m.file_size for m in members)<=MAX_EXPANDED and all(m.file_size<=MAX_JSON for m in members if m.filename.endswith('.json')),'Contenido descomprimido supera límites.')
            require('manifest.json' in names,'Falta manifest.json de producción IFC.')
            return {n:z.read(n) for n in names}
    except (zipfile.BadZipFile,RuntimeError,OverflowError,OSError) as exc:raise ValueError('ZIP inválido.') from exc


def _payload(files,name):
    if name not in files:return None
    value=json.loads(files[name])
    require(isinstance(value,dict),f'{name}: registro inválido.')
    return value


def _confirmed(value,name):
    require(isinstance(value,dict) and value.get('confirmation_sha256')==proposal_id({k:v for k,v in value.items() if k!='confirmation_sha256'}),f'{name}: huella de revisión no coincide.')


def _records(value,name):
    require(isinstance(value,list) and len(value)<=MAX_RECORDS and all(isinstance(v,dict) for v in value),f'{name}: registros de evidencia inválidos.')
    return value


def _str(v,default='sin dato'):
    return v if isinstance(v,str) and 0<len(v)<=200 and all(c.isprintable() for c in v) else default


def _inspect(blob):
    # Standard anchored issues use the existing authoritative verifier. A plain
    # compiler or blocked schedule export may legitimately have no reissue recipe.
    # Those are still useful to review; validate all sheet bytes ourselves.
    files=_read_archive(blob);manifest=_payload(files,'manifest.json');contract=_payload(files,'overlay-contract.json')
    recipe=_payload(files,'reissue-recipe.json');review=_payload(files,'reissue-review.json');assembly=_payload(files,'assembly-review.json')
    delta=review is not None and assembly is None
    require(manifest.get('status')=='documentary_draft_review_required','No es una emisión documental de producción IFC.')
    if recipe is not None:
        checked=inspect(blob,delta=delta)
        require(checked['manifest']==manifest,'El manifiesto cambió durante la verificación.')
    else:
        require(not delta and assembly is None,'Una reemisión necesita su receta.')
    sheets=_records(manifest.get('sheets'),'Láminas');require(1<=len(sheets)<=MAX_SHEETS,'Inventario de láminas inválido.')
    by_id={};paths=set()
    for s in sheets:
        level=s.get('level');disc=s.get('discipline');prefix=s.get('file_prefix');d=s.get('files');k=(level,disc)
        require(isinstance(level,str) and 0<len(level)<=80 and disc in DISCIPLINES and k not in by_id and digest(s.get('content_sha256')),'Identidad de lámina inválida.')
        require(isinstance(prefix,str) and (prefix=='planos' or re.fullmatch(r'planos/nivel-[0-9]{2}',prefix)),'Prefijo de ruta inválido.')
        expected={f'{prefix}/{disc}.dxf',f'{prefix}/{disc}.pdf'}
        require(isinstance(d,dict) and (set(d)==expected or delta and not d),'Par de archivos de lámina inválido.')
        for path,h in d.items():
            require(path not in paths and path in files and digest(h) and sha(files[path])==h,'Archivo declarado faltante, duplicado o hash no coincide.')
            paths.add(path)
        by_id[k]=s
    require(paths=={p for p in files if PLAN.fullmatch(p)},'ZIP tiene archivos de lámina no declarados.')
    levels=_records(manifest.get('levels'),'Niveles');require(1<=len(levels)<=8,'Niveles inválidos.')
    nested={};seen=set()
    for l in levels:
        level=l['level']['level'];require(isinstance(level,str) and level not in seen,'Nivel repetido.')
        seen.add(level)
        for s in _records(l.get('sheets'),'Láminas de nivel'):
            k=(s['level'],s['discipline']);require(k not in nested and s['level']==level,'Inventario por nivel contradictorio.')
            nested[k]=s
    require(nested==by_id,'Inventario de láminas por nivel no coincide.')
    profile=manifest.get('config',{}).get('sheet_profile')
    if profile is not None or 'sheet_profile_sha256' in manifest:
        # Lazy import keeps generic legacy issues compatible. Office profile is
        # validated when the producer includes it; no external-sheet matching.
        from app.core.sheet_profile import validate_profile,csv_register
        require(profile is not None and manifest.get('sheet_profile_sha256')==proposal_id(profile),'Perfil de láminas no coincide con manifiesto.')
        declared=validate_profile(profile,seen,DISCIPLINES)
        require(all(s.get('sheet_metadata')==declared.get(k) and k in declared for k,s in by_id.items()),'Metadatos de lámina no coinciden con perfil.')
        bindings=contract.get('source_bindings',{}) if contract else {}
        default={'revision':contract['revision'],'source_sha256':next(iter(bindings.values())) if len(bindings)==1 else ''} if contract else None
        require(files.get('sheet-register.csv')==csv_register(sheets,default),'Registro CSV de láminas no coincide.')
    else:require('sheet-register.csv' not in files,'Registro CSV sin perfil declarado.')
    if contract is not None:
        require(manifest.get('overlay_spec_sha256')==proposal_id(contract),'El contrato documental no coincide con el manifiesto.')
    else:require('overlay_spec_sha256' not in manifest,'Falta contrato documental declarado.')
    anchor=_payload(files,'anchor-review.json');schedule=_payload(files,'schedule-review.json')
    require(sum(v is not None for v in (anchor,schedule,review))<=1,'Registros de revisión incompatibles.')
    if schedule is not None:
        _confirmed(schedule,'Cuadro de equipos');anchor=schedule.get('placement_proposal')
        require(isinstance(anchor,dict),'Falta propuesta de colocaciones del cuadro.')
        require('source-schedule.csv' in files and schedule.get('schedule_sha256')==sha(files['source-schedule.csv']),'Cuadro de equipos no coincide.')
        require('placement-templates.json' in files and schedule.get('templates_sha256')==proposal_id(json.loads(files['placement-templates.json'])),'Plantillas de cuadro no coinciden.')
    if review is not None:
        _confirmed(review,'Reemisión');require(review.get('status')=='source_revision_review_required' and review.get('can_export') is True,'Reemisión no habilitada para exportación documental.')
        anchor=review.get('current_proposal');require(isinstance(anchor,dict),'Falta propuesta de la reemisión.')
        require(recipe is not None and review.get('current_sha256')==recipe['source_sha256'] and review.get('current_file')==recipe['source_file'] and review.get('new_config')==recipe['config'],'Registro de revisión no coincide con la receta.')
        require(anchor.get('rules_request')==recipe['rules'],'Reglas de la revisión no coinciden con la receta.')
        impact={}
        for change in _records(review.get('sheet_delta'),'Impacto'):
            k=(change['level'],change['discipline']);status=change['status'];before=change.get('before_content_sha256');after=change.get('after_content_sha256')
            require(k not in impact and status in ('new','regenerate','keep_prior','not_reissued'),'Impacto de lámina inválido.')
            impact[k]=status
            if status=='not_reissued':
                require(k not in by_id and digest(before) and after is None,'Retiro de lámina contradictorio.')
                continue
            require(k in by_id and after==by_id[k]['content_sha256'],'Impacto de lámina no coincide con manifiesto.')
            require((status=='new' and before is None) or (status=='keep_prior' and before==after) or (status=='regenerate' and digest(before) and before!=after),'Transición de firma contradictoria.')
            if delta:require(bool(by_id[k]['files'])==(status!='keep_prior'),'Archivos de delta contradictorios.')
        require({k for k,v in impact.items() if v!='not_reissued'}==set(by_id),'Impacto incompleto.')
        if assembly:
            actions={(a['level'],a['discipline']):a['action'] for a in _records(assembly.get('actions'),'Acciones')}
            require(actions=={k:('retired_review_required' if v=='not_reissued' else 'copied_unchanged' if v=='keep_prior' else 'included_delta') for k,v in impact.items()},'Impacto contradice ensamblaje.')
    if anchor is not None:
        _confirmed(anchor,'Reglas ancladas');require(contract is not None and anchor.get('overlay_contract')==contract and anchor.get('overlay_spec_sha256')==proposal_id(contract),'Propuesta y contrato documental no coinciden.')
        if recipe is not None:require(anchor['confirmation_sha256']==recipe['baseline_confirmation_sha256'],'Propuesta y receta no coinciden.')
    if assembly is not None:_confirmed(assembly,'Ensamblaje')
    return files,manifest,contract,recipe,anchor,schedule,review,assembly,delta


ACTION={
 'geometry_omitted':('Geometría sin representación','Localiza los elementos en el IFC y revisa el corte/proyección. Corrige el insumo si corresponde.'),
 'room_omitted':('Recintos no representados o etiquetados','Contrasta los recintos y rótulos con el plano/IFC de origen; documenta exclusiones justificadas o solicita corrección.'),
 'anchor_omitted':('Recintos excluidos del catálogo de anclajes','Revisa identidad/contorno en el IFC. No asignes automáticamente símbolos a recintos omitidos.'),
 'warning':('Advertencia de nivel o especialidad','Revisa extensión, coordenadas y alcance de la lámina con el responsable.'),
 'blocked':('Colocaciones bloqueadas','Revisa reglas, identidad, huella y desplazamiento. Corrige y vuelve a generar antes de intentar usar estas colocaciones.'),
 'schedule_blocked':('Filas de cuadro bloqueadas','Corrige la identidad, cantidad o plantilla explícita en el cuadro y vuelve a generar.'),
 'unresolved':('Selecciones de revisión sin resolver','Confirma la correspondencia de recintos entre revisiones; nunca inventes una equivalencia.'),
 'revision_conflict':('Revisión individual sin actualizar','Contrasta el cambio documental y actualiza la revisión explícita de la lámina.'),
 'anchor_change':('Cambios de recintos entre fuentes','Revisa cambios de identidad, límite, posición o rótulo. Una ausencia no prueba eliminación.'),
 'baseline_blocked':('Bloqueos documentados en fuente anterior','Contrasta con la revisión previa; no asumas que se resolvieron por cambiar la fuente.'),
 'retired':('Láminas no reemitidas','Comprueba el retiro con el responsable y conserva el paquete anterior. No equivale a eliminación aprobada.'),
 'sheet':('Revisar par documental','Abre PDF y DXF en CAD; contrasta código, revisión, escala nominal, extensión, etiquetas, fuentes y contenido. Registro de revisión documental, no aprobación técnica.'),
 'unused_register':('Registro de lámina sin salida','Revisa si falta una vista/archivo esperado o si debe ajustarse el inventario explícito.'),
}
BLOCK={'blocked','schedule_blocked','unresolved','revision_conflict'}
SCOPE={'outside_or_no_section','coplanar_or_outside_cut'}


def _queue(blob):
    files,manifest,contract,recipe,anchor,schedule,review,assembly,delta=_inspect(blob)
    groups=defaultdict(list);total=0
    def add(category,record,level=None,discipline=None,source=None,source_hash=None,reason=None):
        nonlocal total
        total+=1;require(total<=MAX_RECORDS,'Demasiados registros de QA; divide el alcance.')
        k=(category,_str(level,'General'),_str(discipline,'General'),_str(source,''),_str(source_hash,''),_str(reason or record.get('reason'),'sin causa'))
        groups[k].append(record)
        require(len(groups)<=MAX_QUEUE,'Demasiados grupos de QA; divide el alcance.')
    level_sources={}
    for l in manifest['levels']:
        level=l['level']['level']
        level_sources[level]=[]
        for s in _records(l.get('source_models'),'Fuentes de nivel'):
            level_sources[level].append({k:s.get(k) for k in ('file','sha256','discipline','mode','input_elements','included_elements')})
            for key,category in [('omitted','geometry_omitted'),('room_omissions','room_omitted')]:
                for r in _records(s.get(key),key):add(category,r,level,s.get('discipline'),s.get('file'),s.get('sha256'))
        for r in _records(l.get('warnings'),'Advertencias'):add('warning',r,level,r.get('discipline'))
    for r in _records(manifest.get('unused_sheet_register',[]),'Registro sin salida'):add('unused_register',r,r.get('level'),r.get('discipline'),reason='sin salida')
    src=recipe.get('source_file') if recipe else None;src_hash=recipe.get('source_sha256') if recipe else None
    if anchor is not None:
        rules={r['id_prefix']:r['discipline'] for r in _records(anchor['rules_request']['rules'],'Reglas')}
        for r in _records(anchor.get('blocked'),'Colocaciones bloqueadas'):add('blocked',r,r.get('level'),rules.get(r.get('rule')),src,r.get('source_sha256') or src_hash)
    if schedule:
        for r in _records(schedule.get('schedule_blockers'),'Bloqueos de cuadro'):add('schedule_blocked',r,r.get('level'),r.get('discipline'),'source-schedule.csv',schedule.get('schedule_sha256'))
    impact={}
    if review:
        for category,key in [('unresolved','unresolved_selections'),('baseline_blocked','baseline_blockers'),('anchor_omitted','current_omissions'),('revision_conflict','sheet_revision_conflicts')]:
            for r in _records(review.get(key,[]),key):add(category,r,r.get('level'),r.get('discipline'),src,r.get('source_sha256') or src_hash)
        for r in _records(review.get('changes'),'Cambios de recintos'):
            if r.get('status')!='unchanged':
                identity=r.get('identity');level=identity[0] if isinstance(identity,(tuple,list)) and identity else None
                add('anchor_change',r,level,source=src,source_hash=src_hash,reason=r.get('status'))
        for r in _records(review.get('sheet_delta'),'Impacto de revisión'):
            k=(r['level'],r['discipline']);require(k not in impact,'Impacto de lámina repetido.')
            impact[k]=r
            if r.get('status')=='not_reissued':add('retired',r,*k,reason='no reemitida')
    if assembly:
        for r in _records(assembly.get('actions'),'Acciones de ensamblaje'):
            k=(r['level'],r['discipline'])
            if r.get('action')=='retired_review_required':
                # Don't duplicate the corresponding retired reissue group.
                if impact.get(k,{}).get('status')!='not_reissued':add('retired',r,*k,reason='retiro')
    for s in manifest['sheets']:
        k=(s['level'],s['discipline']);r=impact.get(k,{})
        meta=s.get('sheet_metadata',{});origin=s.get('artifact_origin')
        add('sheet',{'level':k[0],'discipline':k[1],'sheet_id':meta.get('sheet_id'),'sheet_revision':meta.get('revision'),
                     'content_sha256':s['content_sha256'],'files':s['files'],'file_origin':origin,'revision_impact':r.get('status','initial_or_uncompared'),
                     'declared_current_level_sources':[v for v in level_sources[k[0]] if v['discipline'] in ('arquitectura',k[1])],
                     'elements':s.get('element_count'),'segments':s.get('segments'),'room_labels':s.get('room_labels'),
                     'operation_ids':s.get('overlay_operation_ids',[])},*k,reason=r.get('status','initial_or_uncompared'))
    items=[];details={}
    for (category,level,discipline,source,source_hash,reason),evidence in groups.items():
        priority='corregir' if category in BLOCK else 'alcance' if reason in SCOPE else 'revisar'
        title,action=ACTION[category];identity={'category':category,'level':level,'discipline':discipline,'source':source,'source_sha256':source_hash,'reason':reason,'evidence_sha256':proposal_id(evidence)}
        item_id=proposal_id(identity);item={**identity,'id':item_id,'title':title,'action':action,'priority':priority,'count':len(evidence),'examples':evidence[:3]}
        items.append(item);details[item_id]=evidence
    items.sort(key=lambda x:({'corregir':0,'revisar':1,'alcance':2}[x['priority']],x['category'],x['level'],x['discipline'],x['reason'],x['id']))
    snapshot={'schema':'internal-documentary-review/v1','archive_sha256':sha(blob),'project':_str(contract.get('project') if contract else None,'Sin proyecto declarado'),
              'revision':_str(contract.get('revision') if contract else None,'Sin revisión declarada'),'package_type':'delta' if delta else 'assembled' if assembly else 'compiler',
              'source_file':src,'source_sha256':src_hash,'sheets':len(manifest['sheets']),'item_count':len(items),'evidence_count':total,
              'priority_counts':dict(Counter(x['priority'] for x in items)), 'items':items,
              'limitations':['Los hashes prueban consistencia del archivo aportado, no autenticidad, firmas ni correspondencia BIM completa.',
                             'Una decisión agrupa los registros mostrados: consulta toda su evidencia antes de registrar una nota. Ningún estado equivale a aprobación profesional.',
                             'Los elementos fuera de corte o sin sección también se revisan como alcance; no se deduce que sean errores ni que estén correctamente excluidos.',
                             'Las láminas conservadas en un delta solo se revisan con el paquete previo; no se recrean ni se descargan desde un delta sin archivos.']}
    snapshot['queue_sha256']=proposal_id(snapshot)
    return snapshot,details,files


def build(blob):
    try:return _queue(blob)[0]
    except ValueError:raise
    except (KeyError,TypeError,AttributeError,OverflowError,UnicodeError) as exc:raise ValueError('Evidencia documental inválida.') from exc


def detail(blob,queue_hash,item_id,offset=0,limit=50):
    snapshot,details,_=_queue(blob)
    require(snapshot['queue_sha256']==queue_hash,'La cola cambió; vuelve a analizar el ZIP.')
    require(item_id in details and type(offset) is int and 0<=offset<=len(details[item_id]) and type(limit) is int and 1<=limit<=100,'Paginación o tarea de QA inválida.')
    records=details[item_id]
    return {'item_id':item_id,'total':len(records),'offset':offset,'records':records[offset:offset+limit]}


def artifact(blob,queue_hash,path):
    snapshot,_,files=_queue(blob);require(snapshot['queue_sha256']==queue_hash,'La cola cambió; vuelve a analizar el ZIP.')
    require(isinstance(path,str) and PLAN.fullmatch(path) and path in files,'Archivo de lámina no disponible.')
    return files[path]


def sheet_preview(blob,queue_hash,path):
    require(isinstance(path,str) and path.endswith('.pdf'),'Solo vista de PDF documental.')
    pdf=artifact(blob,queue_hash,path)
    require(len(pdf)<=24*1024*1024,'PDF de vista previa superior a 24 MB.')
    try:
        child=subprocess.run([sys.executable,str(Path(__file__).with_name('review_sheet_preview_worker.py'))],input=pdf,stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=15)
    except (OSError,subprocess.TimeoutExpired) as exc:raise ValueError('Vista previa no disponible; descarga el PDF verificado.') from exc
    require(child.returncode==0 and 0<len(child.stdout)<=8*1024*1024 and child.stdout.startswith(b'\x89PNG\r\n\x1a\n'),'Vista previa no disponible; descarga el PDF verificado.')
    return child.stdout


def _safe_csv(v):
    v=str(v if v is not None else '')
    return "'"+v if v.lstrip().startswith(('=','+','-','@','\t','\r')) else v


def export(blob,queue_hash,reviewer,decisions):
    snapshot,details,_=_queue(blob);require(snapshot['queue_sha256']==queue_hash,'La cola cambió; vuelve a analizar el ZIP.')
    require(isinstance(reviewer,str) and 1<=len(reviewer.strip())<=100 and all(c.isprintable() for c in reviewer),'Identifica a quien registra la revisión.')
    require(isinstance(decisions,dict) and len(decisions)<=MAX_DECISIONS,'Decisiones inválidas.')
    items={x['id']:x for x in snapshot['items']};require(set(decisions)<=items.keys(),'Una tarea no pertenece a esta cola.')
    state_counts=Counter();entries=[]
    for i in snapshot['items']:
        d=decisions.get(i['id']);status='pending';note='';assignee=''
        if d is not None:
            require(isinstance(d,dict) and set(d)=={'state','note','assignee'} and d['state'] in ('documentary_review_recorded','correction_requested','deferred'),'Estado de decisión no permitido.')
            status=d['state'];note=d['note'];assignee=d['assignee']
            require(isinstance(note,str) and 1<=len(note.strip())<=2000 and all(c.isprintable() or c in '\n\r\t' for c in note),'Cada decisión requiere una nota explícita.')
            require(isinstance(assignee,str) and len(assignee)<=100 and all(c.isprintable() for c in assignee),'Responsable inválido.')
            require(status=='documentary_review_recorded' or assignee.strip(),'Corrección o aplazamiento requiere responsable.')
            require(i['priority']!='corregir' or status!='documentary_review_recorded','Los bloqueos no se cierran por anotación: corrige la fuente y vuelve a generar.')
        state_counts[status]+=1
        entries.append({k:v for k,v in i.items() if k!='examples'}|{'state':status,'note':note,'assignee':assignee,'evidence':details[i['id']]})
    report={k:v for k,v in snapshot.items() if k!='items'}|{'reviewer_self_reported':reviewer.strip(),'exported_at_utc':datetime.now(timezone.utc).isoformat(),'state_counts':dict(state_counts),'entries':entries,
      'handoff_status':'pending_documentary_actions' if sum(v for k,v in state_counts.items() if k!='documentary_review_recorded') else 'documentary_notes_recorded',
      'professional_approval':False}
    report['handoff_sha256']=proposal_id(report)
    output=io.StringIO(newline='');w=csv.writer(output,lineterminator='\n')
    cols=['id','priority','category','level','discipline','source','source_sha256','reason','count','state','assignee','note','action','evidence_sha256']
    w.writerow(cols)
    for e in entries:w.writerow([_safe_csv(e[k]) for k in cols])
    out=io.BytesIO()
    with zipfile.ZipFile(out,'w',zipfile.ZIP_DEFLATED) as z:
        z.writestr('revision-documental.json',json.dumps(report,ensure_ascii=False,indent=2))
        z.writestr('checklist-documental.csv',output.getvalue().encode('utf-8-sig'))
        z.writestr('LEEME.txt','Registro interno de revisión documental (NO APROBACIÓN PROFESIONAL).\nCada fila CSV corresponde a un grupo de evidencia del JSON. Los hashes se vinculan al ZIP aportado. Conserva ese ZIP.\nLas notas son identificadas por el revisor, no autenticadas ni firmadas. Los bloqueos requieren corrección y nueva generación.\n')
    return out.getvalue()
