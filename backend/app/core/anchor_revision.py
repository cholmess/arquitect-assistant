"""Reapply explicit room rules to changed geometry. No guessed IDs or automatic approval."""
from copy import deepcopy
from collections import defaultdict
from shapely.geometry import Polygon
from app.core.anchor_drafting import anchor_identity,make_overlay
from app.core.cad_revision import proposal_id,sha
from app.core.draft_contract import key

def baseline_recipe(catalogue,config,proposal):
    return {'schema':'anchor-reissue-recipe/v1','source_kind':catalogue.get('source_kind','IFC'),
            'source_file':catalogue['source_file'],'source_sha256':catalogue['source_sha256'],
            'config':config,'rules':proposal['rules_request'],'baseline_confirmation_sha256':proposal['confirmation_sha256']}

def extract(kind,name,blob,config,*,geometry_cache=None):
    if kind=='IFC':
        from app.core.anchor_drafting import catalog
        return catalog(name,blob,config,geometry_cache=geometry_cache)
    if kind=='DXF':
        from app.core.cad_base import cad_catalog
        return cad_catalog(name,blob,config)
    raise ValueError('Tipo de fuente no compatible.')

def reconcile(old_name,old_blob,new_name,new_blob,recipe,new_config,revision,*,geometry_cache=None):
    required={'schema','source_kind','source_file','source_sha256','config','rules','baseline_confirmation_sha256'}
    if not isinstance(recipe,dict) or set(recipe)!=required or recipe['schema']!='anchor-reissue-recipe/v1':
        raise ValueError('Receta de reemisión inválida.')
    kind=recipe['source_kind']; key(revision)
    if sha(old_blob)!=recipe['source_sha256'] or old_name!=recipe['source_file']:
        raise ValueError('Fuente base no coincide con la receta confirmada.')
    if revision==recipe['rules']['revision']:raise ValueError('Declara una revisión distinta de la base.')
    if kind=='IFC' and recipe['config'].get('sheet_profile') is not None and (not isinstance(new_config,dict) or new_config.get('sheet_profile') is None):
        raise ValueError('No se puede retirar el registro de láminas de la emisión anterior.')
    if geometry_cache is None:geometry_cache={} # scoped to this request
    before=extract(kind,old_name,old_blob,recipe['config'],geometry_cache=geometry_cache)
    baseline=make_overlay(before,recipe['rules'])
    if baseline['confirmation_sha256']!=recipe['baseline_confirmation_sha256']:
        raise ValueError('No se pudo reproducir la propuesta base; no se reaplican reglas.')
    after=extract(kind,new_name,new_blob,new_config,geometry_cache=geometry_cache)
    def index(c):
        result=defaultdict(list)
        for a in c['anchors']: result[anchor_identity(a)].append(a)
        return result
    old,new=index(before),index(after);changes=[];matches={}
    def summary(a):
        return {k:a.get(k) for k in ('anchor_id','guid','name','label','level','position_m','section_area_m2','source_sha256')}
    for identity in sorted(old.keys()|new.keys()):
        aa,bb=old[identity],new[identity]
        if len(aa)>1 or len(bb)>1:
            changes.append({'identity':identity,'status':'ambiguous','before':[summary(x) for x in aa],'after':[summary(x) for x in bb]});continue
        if not aa or not bb:
            changes.append({'identity':identity,'status':'new_unselected' if bb else 'missing_or_unresolved','before':summary(aa[0]) if aa else None,'after':summary(bb[0]) if bb else None});continue
        a,b=aa[0],bb[0];matches[a['anchor_id']]=b['anchor_id']
        fields=[]
        if a['position_m']!=b['position_m']:fields.append('position')
        if not Polygon(a['polygon_m']).equals(Polygon(b['polygon_m'])):fields.append('boundary')
        if (a['name'],a['label'])!=(b['name'],b['label']):fields.append('label')
        changes.append({'identity':identity,'status':'changed' if fields else 'unchanged','fields':fields,'before':summary(a),'after':summary(b)})
    request=deepcopy(recipe['rules']);request['catalog_sha256']=after['catalog_sha256'];request['revision']=revision
    unresolved=[];rules=[]
    for r in request['rules']:
        ids=[]
        for aid in r['anchor_ids']:
            if aid in matches:ids.append(matches[aid])
            else:unresolved.append({'rule':r['id_prefix'],'old_anchor_id':aid,'reason':'missing_or_ambiguous_identity'})
        if ids:rules.append({**r,'anchor_ids':ids})
    request['rules']=rules
    proposal=make_overlay(after,request,allow_empty=True) if rules else None
    result={'status':'source_revision_review_required','baseline_recipe':recipe,'new_config':new_config,
            'baseline_sha256':before['source_sha256'],'current_sha256':after['source_sha256'],
            'current_file':new_name,'current_proposal':proposal,'changes':changes,'unresolved_selections':unresolved,
            'baseline_blockers':baseline['blocked'],'current_omissions':after['omitted'],
            'counts':{'baseline_placements':baseline['proposed'],'current_placements':proposal['proposed'] if proposal else 0},
            'limitations':['IFC GUID por nivel; DXF ID de recinto explícito, no handle. Altas no heredan reglas; bajas/ambigüedades no prueban eliminación.',
                           'Reaplicar offsets sobre recintos nuevos es solo propuesta documental. No se infiere ni aprueba diseño.',
                           'Igualdad de lámina IFC significa igualdad del contenido documental representado, no del modelo completo ni sus metadatos. La lámina conservada retiene evidencia de la fuente previa; conservar el paquete previo.']}
    result['can_export']=bool(proposal and proposal['proposed'] and not unresolved and not proposal['blocked'])
    if kind=='IFC':
        result['sheet_delta']=ifc_delta(old_name,old_blob,new_name,new_blob,recipe['config'],new_config,baseline,proposal,geometry_cache=geometry_cache)
        result['sheet_revision_conflicts']=[{'level':s['level'],'discipline':s['discipline'],'sheet_id':s['after_sheet_metadata']['sheet_id'],'revision':s['after_sheet_metadata']['revision']}
            for s in result['sheet_delta'] if s['status']=='regenerate' and s.get('before_sheet_metadata') and s.get('after_sheet_metadata') and
            s['before_sheet_metadata']['revision']==s['after_sheet_metadata']['revision']]
        if result['sheet_revision_conflicts']:result['can_export']=False
    else:
        # Every specialty CAD copy contains the whole source; changed bytes cannot
        # be considered equivalent based only on room geometry.
        prior={o['discipline'] for o in baseline['overlay_contract']['operations']}
        now={o['discipline'] for o in proposal['overlay_contract']['operations']} if proposal else set()
        result['sheet_delta']=[{'level':after['levels'][0]['level'],'discipline':d,'status':'not_reissued' if d not in now else 'new' if d not in prior else 'regenerate'} for d in sorted(prior|now)]
    result['confirmation_sha256']=proposal_id(result)
    return result

def ifc_manifest(name,config,p):
    spec=p['overlay_contract']
    return {**config,'scale':spec['scale'],'paper':spec['paper'],'disciplines':{name:'arquitectura'},'confirm_common_coordinates':True}

def ifc_delta(old_name,old_blob,new_name,new_blob,old_config,new_config,baseline,proposal,*,geometry_cache=None):
    from app.core.plan_compiler import compile_plans,geometry,model_geometry_config,levels_from_config
    from app.core.ifc_runtime import prefetch_views
    if geometry_cache is None:geometry_cache={}
    # Two independent source generations can use separate single-threaded kernels.
    # Do not change iterator ordering or the signed-document content hashes.
    jobs=[]
    for blob,config,p in ((old_blob,old_config,baseline),(new_blob,new_config,proposal)):
        if p and p['proposed']:
            jobs.append((blob,model_geometry_config(levels_from_config(config),'arquitectura',config.get('room_tags',True))))
    prefetch_views(geometry,jobs,geometry_cache)
    def sheets(name,blob,config,p):
        if not p or not p['proposed']:return {}
        report=compile_plans([(name,blob)],ifc_manifest(name,config,p),p['overlay_contract'],p['overlay_spec_sha256'],preview_only=True,geometry_cache=geometry_cache)
        return {(x['level'],x['discipline']):x for x in report['sheets']}
    old=sheets(old_name,old_blob,old_config,baseline);new=sheets(new_name,new_blob,new_config,proposal)
    delta=[]
    for k in sorted(old.keys()|new.keys()):
        a,b=old.get(k),new.get(k)
        status='new' if not a else 'not_reissued' if not b else 'keep_prior' if a['content_sha256']==b['content_sha256'] else 'regenerate'
        delta.append({'level':k[0],'discipline':k[1],'status':status,'before_content_sha256':a['content_sha256'] if a else None,'after_content_sha256':b['content_sha256'] if b else None,**({'before_sheet_metadata':a['sheet_metadata']} if a and a.get('sheet_metadata') else {}),**({'after_sheet_metadata':b['sheet_metadata']} if b and b.get('sheet_metadata') else {})})
    return delta

def reissue(old_name,old_blob,new_name,new_blob,recipe,new_config,revision,confirmed):
    geometry_cache={} # Request-local only; never hold uploaded client data across requests.
    result=reconcile(old_name,old_blob,new_name,new_blob,recipe,new_config,revision,geometry_cache=geometry_cache)
    if result['confirmation_sha256']!=confirmed:raise ValueError('La propuesta de revisión cambió; vuelve a confirmar.')
    return export_reconciled(result,new_name,new_blob,geometry_cache)

def export_reconciled(result,new_name,new_blob,geometry_cache=None):
    # Internal call only after authoritative recomputation and explicit confirmation.
    import io,json,zipfile
    if not result['can_export']:raise ValueError('Hay selecciones, colocaciones o revisiones de lámina no resueltas; corrige antes de emitir.')
    if result['current_sha256']!=sha(new_blob) or result['current_file']!=new_name:raise ValueError('Fuente actual no coincide con propuesta.')
    p=result['current_proposal'];kind=result['baseline_recipe']['source_kind'];new_config=result['new_config']
    new_recipe={'schema':'anchor-reissue-recipe/v1','source_kind':kind,'source_file':new_name,'source_sha256':result['current_sha256'],
                'config':new_config,'rules':p['rules_request'],'baseline_confirmation_sha256':p['confirmation_sha256']}
    extra={'reissue-review.json':json.dumps(result,ensure_ascii=False,indent=2),'reissue-recipe.json':json.dumps(new_recipe,ensure_ascii=False,indent=2)}
    if kind=='DXF':
        from app.core.cad_base import write_cad_package
        return write_cad_package(new_blob,new_config,p,extra)
    from app.core.plan_compiler import compile_plans
    changed={(d['level'],d['discipline']) for d in result['sheet_delta'] if d['status'] in ('new','regenerate')}
    package=compile_plans([(new_name,new_blob)],ifc_manifest(new_name,new_config,p),p['overlay_contract'],p['overlay_spec_sha256'],only_sheets=changed,geometry_cache=geometry_cache)
    out=io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(package)) as original,zipfile.ZipFile(out,'w',zipfile.ZIP_DEFLATED) as z:
        for name in original.namelist():z.writestr(name,original.read(name))
        for name,data in extra.items():z.writestr(name,data)
    return out.getvalue()
