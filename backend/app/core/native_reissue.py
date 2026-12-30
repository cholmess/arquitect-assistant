"""Source-bound, local reissue of a directly compiled native-office IFC package.

The exact prior source DXF and IFCs are supplied each run. Nothing is persisted.
Previous files are copied byte-for-byte only when independently recomputed sheet
signatures agree. This is documentary change control, not archival authenticity,
professional issuance, approval or verification of every drawing entity.
"""
import copy
import io
import json
import math
import re
import stat
import zipfile

from app.core.cad_revision import sha,proposal_id
from app.core.plan_compiler import compile_plans, _NATIVE_REISSUE_TOKEN, PAPERS, DISCIPLINES
from app.core.sheet_profile import csv_register
from app.core.native_pdf_vectors import V2,LEGACY,legacy_marker,valid_marker

MAX_ARCHIVE=48*1024*1024
MAX_EXPANDED=120*1024*1024
MAX_JSON=8*1024*1024
MAX_SHEETS=72
PLAN=re.compile(r'planos/(?:nivel-[0-9]{2}/)?[a-z_]+\.(?:dxf|pdf)\Z')
HEX=re.compile(r'[0-9a-f]{64}\Z')
META={'manifest.json','sheet-register.csv','native-reissue-review.json'}
SCHEMA='native-ifc-reissue/v1'
PDF_REVIEW_POLICY='native-ifc-pdf-vector-review/v1'
PDF_ACTION_FIELDS={'before_native_pdf_emission_schema','before_native_pdf_endpoint_status','after_native_pdf_emission_schema','after_native_pdf_endpoint_status'}


def require(condition,message):
    if not condition:raise ValueError(message)


def digest(d):return isinstance(d,str) and HEX.fullmatch(d) is not None


def identity(s):return s['level'],s['discipline']


def _source_map(files):
    return {name:sha(blob) for name,blob in files}


def _reported_sources(manifest):
    maps=[]
    for level in manifest['levels']:
        sources=level['source_models']
        mapping={s['file']:s['sha256'] for s in sources}
        require(len(mapping)==len(sources) and all(digest(x) for x in mapping.values()),'Fuentes previas inválidas.')
        maps.append(mapping)
    require(maps and all(x==maps[0] for x in maps),'Inventario de fuentes previo contradictorio.')
    return maps[0]


def _origin(s,source_map,reference_hash,reference_kind="prior_package"):
    return {'revision':s['sheet_metadata']['revision'],'source_sha256':proposal_id(source_map),
            'source_bindings':source_map,'reference_kind':reference_kind,'reference_sha256':reference_hash}


def pdf_emission_schema(s):
    """Absent marker is legacy, never promotion by merely inspecting bytes."""
    return s.get('native_pdf_emission',{}).get('schema',LEGACY)


def pdf_review_status(action,before):
    require(action in ('added','regenerated','copied_unchanged','retired_review_required'),'Acción PDF nativa inválida.')
    require(before in (V2,LEGACY) if action!='added' else before is None,'Estado PDF anterior inválido.')
    status={}
    if before is not None:
        status.update(before_native_pdf_emission_schema=before,before_native_pdf_endpoint_status='prior_v2_rechecked' if before==V2 else 'legacy_unverified')
    if action=='copied_unchanged':
        status.update(after_native_pdf_emission_schema=before,after_native_pdf_endpoint_status='v2_prior_rechecked_copy' if before==V2 else 'legacy_copy_unverified')
    elif action in ('added','regenerated'):
        status.update(after_native_pdf_emission_schema=V2,after_native_pdf_endpoint_status='v2_check_required_on_generation')
    return status


def validate_pdf_review_policy(manifest,review,sheets):
    present='native_pdf_review_policy' in manifest or 'native_pdf_review_policy' in review
    if not present:
        require(all(not (PDF_ACTION_FIELDS&set(a)) for a in review['actions']),'Estado PDF de revisión sin política declarada.')
        return # exact historical reports retain old schema/digest
    require(manifest.get('native_pdf_review_policy')==review.get('native_pdf_review_policy')==PDF_REVIEW_POLICY and manifest.get('native_pdf_emission_policy')==V2,'Política PDF de revisión contradictoria.')
    for a in review['actions']:
        expected=pdf_review_status(a['action'],a.get('before_native_pdf_emission_schema'))
        require({k:a[k] for k in PDF_ACTION_FIELDS&set(a)}==expected,'Estado PDF antes/después contradictorio.')
        if a['action']!='retired_review_required':
            require(pdf_emission_schema(sheets[identity(a)])==expected['after_native_pdf_emission_schema'],'Estado PDF confirmado no coincide con artefacto conservado/regenerado.')


def inspect_package(blob):
    """Read only explicitly supported package paths, with bounded expansion."""
    require(isinstance(blob,bytes) and 0<len(blob)<=MAX_ARCHIVE,'ZIP de emisión previo vacío o superior a 48 MB.')
    try:
        with zipfile.ZipFile(io.BytesIO(blob)) as z:
            members=z.infolist();names=[m.filename for m in members]
            require(1<=len(names)<=MAX_SHEETS*2+len(META) and len(set(names))==len(names),'Rutas de ZIP duplicadas o demasiado numerosas.')
            require({'manifest.json','sheet-register.csv'}<=set(names) and all(n in META or PLAN.fullmatch(n) for n in names),'Solo emisión directa IFC nativa (sin contrato, overlay ni receta anclada).')
            require(all(not m.is_dir() and not m.flag_bits&1 and not stat.S_ISLNK(m.external_attr>>16) and m.compress_type in (zipfile.ZIP_STORED,zipfile.ZIP_DEFLATED) for m in members),'ZIP cifrado, enlace o formato no permitido.')
            require(sum(m.file_size for m in members)<=MAX_EXPANDED and all(m.file_size<=MAX_JSON for m in members if m.filename.endswith('.json')),'ZIP descomprimido supera límites.')
            files={n:z.read(n) for n in names}
        m=json.loads(files['manifest.json']);cfg=m['config'];spec=cfg['native_titleblock']
        require(m['status']=='documentary_draft_review_required' and 'overlay_spec_sha256' not in m and spec['schema']=='ifc-office-template/v1' and spec['request']['source_sha256'] and digest(spec['confirmation_sha256']),'Paquete no es emisión directa IFC con viñeta nativa.')
        bindings=_reported_sources(m)
        require(set(bindings)==set(cfg['disciplines']),'Fuentes y configuración previas no coinciden.')
        require(isinstance(m['sheets'],list) and 1<=len(m['sheets'])<=MAX_SHEETS,'Inventario de láminas inválido.')
        policy=m.get('native_pdf_emission_policy')
        combined=spec.get("request",{}).get("schema")=="office-native-titleblock-combined/v1"
        require(not combined or policy==V2,"Papelería combinada requiere evidencia PDF v2 sin legado.")
        require(('native_pdf_emission_policy' not in m) or policy==V2,'Política de emisión PDF nativa desconocida.')
        sheets={};paths=set();ids=set()
        for s in m['sheets']:
            sid=identity(s);prefix=s['file_prefix'];meta=s['sheet_metadata'];code=meta['sheet_id'].casefold()
            require(sid not in sheets and s['discipline'] in DISCIPLINES and code not in ids and digest(s['content_sha256']),'Identidad de lámina previa inválida.')
            require(meta['level']==sid[0] and meta['discipline']==sid[1] and (prefix=='planos' or re.fullmatch(r'planos/nivel-[0-9]{2}',prefix)),'Registro de lámina discordante.')
            expected={f'{prefix}/{sid[1]}.dxf',f'{prefix}/{sid[1]}.pdf'}
            require(set(s['files'])==expected and not paths&expected,'Par DXF/PDF previo inválido.')
            for path,h in s['files'].items():
                require(path in files and digest(h) and sha(files[path])==h,'Archivo previo faltante o hash alterado.')
            if policy==V2:
                proof=s.get('native_pdf_emission')
                legacy=(isinstance(proof,dict) and proof==legacy_marker() and proof.get('endpoint_multiset_rechecked') is False)
                require(valid_marker(proof,s['segments']) or legacy and not combined,'Evidencia de emisión PDF nativa inválida.')
                require(not legacy or 'native-reissue-review.json' in files,'PDF legado solo puede ser copia histórica explícita.')
            else:require('native_pdf_emission' not in s,'PDF legado con evidencia de versión contradictoria.')
            native=s['native_titleblock']
            require(native['output_sha256']==s['files'][f'{prefix}/{sid[1]}.dxf'] and native['template_confirmation_sha256']==spec['confirmation_sha256'] and native['content_signature_component']['source_sha256']==spec['request']['source_sha256'],'Evidencia de viñeta previa discordante.')
            sheets[sid]=s;paths.update(expected);ids.add(code)
        require(paths=={p for p in files if PLAN.fullmatch(p)},'ZIP contiene láminas no declaradas.')
        nested={}
        for l in m['levels']:
            for s in l['sheets']:
                sid=identity(s);require(sid not in nested and sid[0]==l['level']['level'],'Inventario por nivel discordante.')
                nested[sid]=s
        require(nested==sheets,'Inventario interno no coincide.')
        require(files['sheet-register.csv']==csv_register(m['sheets']),'Registro CSV previo alterado.')
        if 'native-reissue-review.json' in files:
            r=json.loads(files['native-reissue-review.json'])
            require(r['schema']==SCHEMA and r['confirmation_sha256']==proposal_id({k:v for k,v in r.items() if k!='confirmation_sha256'})==m['native_reissue_confirmation_sha256'],'Confirmación previa de reemisión inválida.')
            require(digest(r['previous_package_sha256']) and r['template_source_sha256']==spec['request']['source_sha256'] and r['current_sources']==bindings and r['native_spec_sha256']==proposal_id(spec) and r['current_config_sha256']==proposal_id(cfg),'Origen de reemisión previo discordante.')
            active={identity(a):a for a in r['actions'] if a['action']!='retired_review_required'}
            require(len({identity(a) for a in r['actions']})==len(r['actions']) and len(active)==len(sheets) and set(active)==set(sheets),'Inventario de revisión previa discordante.')
            validate_pdf_review_policy(m,r,sheets)
            for sid,s in sheets.items():
                a=active[sid];origin=s['artifact_origin']
                require(s['content_sha256']==a['after_content_sha256'] and s['sheet_metadata']['revision']==a['after_revision'],'Firma de reemisión previa discordante.')
                require(isinstance(origin,dict) and set(origin)=={'revision','source_sha256','source_bindings','reference_kind','reference_sha256'} and origin['revision']==s['sheet_metadata']['revision'] and origin['reference_kind'] in ('prior_package','reissue_confirmation') and digest(origin['reference_sha256']) and all(digest(h) for h in origin['source_bindings'].values()) and origin['source_sha256']==proposal_id(origin['source_bindings']),'Procedencia anterior inválida.')
                if policy==V2 and s['native_pdf_emission'].get('schema')!=V2:
                    require(a['action']=='copied_unchanged','PDF legado no puede declararse regenerado.')
                if a['action']=='copied_unchanged':
                    require(origin==a['before_origin'] and s['files']==a['before_files'],'Procedencia conservada no coincide.')
                else:
                    require(a['action'] in ('regenerated','added') and origin==_origin(s,bindings,r['confirmation_sha256'],'reissue_confirmation'),'Procedencia regenerada no coincide.')
        else:
            require('native_reissue_confirmation_sha256' not in m and 'native_pdf_review_policy' not in m and all('artifact_origin' not in s for s in sheets.values()),'Procedencia previa sin revisión.')
        return {'manifest':m,'files':files,'sheets':sheets,'source_bindings':bindings,'package_sha256':sha(blob)}
    except ValueError:raise
    except (KeyError,TypeError,AttributeError,IndexError,UnicodeError,zipfile.BadZipFile,RuntimeError,OverflowError) as exc:
        raise ValueError('Paquete IFC nativo previo inválido.') from exc


def _native_component(s):
    return s['native_titleblock']['content_signature_component']


def _same_manifest_sheet(actual,baseline):
    return (actual['content_sha256']==baseline['content_sha256']
            and actual['file_prefix']==baseline['file_prefix']
            and actual['sheet_metadata']==baseline['sheet_metadata']
            and _native_component(actual)==_native_component(baseline)
            and (actual.get('native_model_sha256') is None or actual['native_model_sha256']==baseline.get('native_model_sha256')))


def _compile(files,config,blob,cache,*,preview=False,selected=None):
    return compile_plans(files,config,geometry_cache=cache,preview_only=preview,only_sheets=selected,
                         native_template_blob=blob,_native_reissue_token=_NATIVE_REISSUE_TOKEN)


def _preserve_prior_numeric_representation(previous,current):
    """Respect numerically unchanged archived config when JSON clients lose
    integer/float lexical distinction (0.0 becomes 0). No changed value,
    boolean, key, list shape or string is rewritten. Old signatures remain
    computed from their original config rather than globally reversioned."""
    if type(previous) in (int,float) and type(current) in (int,float) and previous==current:
        if (type(previous) is not float or math.isfinite(previous)) and (type(current) is not float or math.isfinite(current)):
            return previous
    if isinstance(previous,dict) and isinstance(current,dict):
        return {k:_preserve_prior_numeric_representation(previous[k],v) if k in previous else v for k,v in current.items()}
    if isinstance(previous,list) and isinstance(current,list) and len(previous)==len(current):
        return [_preserve_prior_numeric_representation(a,b) for a,b in zip(previous,current)]
    return current


def _compute(previous,old_files,new_files,template,new_config,cache):
    old=inspect_package(previous);old_config=old['manifest']['config'];spec=old_config['native_titleblock']
    require(isinstance(template,bytes) and sha(template)==spec['request']['source_sha256'],'DXF fuente exacto de la viñeta anterior requerido.')
    require(_source_map(old_files)==old['source_bindings'] and len(old_files)==len(old['source_bindings']),'Aporta los IFC anteriores exactos, con sus nombres y SHA.')
    require(isinstance(new_config,dict),'Configuración de reemisión inválida.')
    new_config=_preserve_prior_numeric_representation(old_config,new_config)
    require(isinstance(new_config.get('native_titleblock'),dict) and proposal_id(new_config['native_titleblock'])==proposal_id(spec),'No se admite cambiar plantilla, vinculación ni áreas en reemisión; realiza una emisión inicial confirmada.')
    require((new_config.get('sheet_profile') or {}).get('project_code')==old_config['sheet_profile']['project_code'],'Código de proyecto no coincide con la emisión anterior.')
    before=_compile(old_files,old_config,template,cache,preview=True)
    b={identity(s):s for s in before['sheets']}
    require(set(b)==set(old['sheets']) and all(_same_manifest_sheet(old['sheets'][sid],b[sid]) for sid in b),'No se reproduce firma de emisión anterior con fuentes exactas; no se conservan láminas.')
    if spec.get("request",{}).get("schema")=="office-native-titleblock-combined/v1":
        # Combined first issue always has source-bound stationery v2 proof.
        # Do not use self-declared historical room-label/source reports as
        # the independent PDF stationery oracle without replaying them.
        def level_content(levels):
            return proposal_id([{k:l[k] for k in ("level","extent_m","warnings","source_models")} for l in levels])
        require(level_content(old["manifest"]["levels"])==level_content(before["levels"]),
                "Inventario de nivel previo combinado no reproduce fuentes exactas.")

    from app.core.cad_execution import run
    check=run('native_prior_issue_verify',{'components':[{'level':k[0],'discipline':k[1],'component':_native_component(s),'model_sha256':s['native_model_sha256']} for k,s in b.items()]},[previous,template])
    require(check.get('verified_sheets')==len(b),'No se pudieron verificar las viñetas anteriores.')
    current=_compile(new_files,new_config,template,cache,preview=True)
    after={identity(s):s for s in current['sheets']}
    old_ids={s['sheet_metadata']['sheet_id'].casefold():k for k,s in b.items()}
    for k,s in after.items():
        code=s['sheet_metadata']['sheet_id'].casefold()
        require(code not in old_ids or old_ids[code]==k,'No reasignes identificadores de láminas anteriores.')
        if k in b:
            require(s['sheet_metadata']['sheet_id']==b[k]['sheet_metadata']['sheet_id'],'No se permite reasignar el código de una lámina activa.')
    actions=[]
    for sid in sorted(set(b)|set(after)):
        prev=old['sheets'].get(sid);nxt=after.get(sid)
        action='retired_review_required' if nxt is None else 'added' if prev is None else 'copied_unchanged' if _same_manifest_sheet(prev,nxt) else 'regenerated'
        if action=='regenerated':
            require(prev['sheet_metadata']['revision']!=nxt['sheet_metadata']['revision'],f'Actualiza explícitamente la revisión de la lámina modificada {nxt["sheet_metadata"]["sheet_id"]}.')
        a={'level':sid[0],'discipline':sid[1],'action':action}
        if prev:
            a.update(before_revision=prev['sheet_metadata']['revision'],before_content_sha256=prev['content_sha256'],
                     before_files=prev['files'],before_origin=prev.get('artifact_origin',_origin(prev,old['source_bindings'],old['package_sha256'])))
        if nxt:
            a.update(after_revision=nxt['sheet_metadata']['revision'],after_content_sha256=nxt['content_sha256'],sheet_id=nxt['sheet_metadata']['sheet_id'])
        else:a['sheet_id']=prev['sheet_metadata']['sheet_id']
        a.update(pdf_review_status(action,pdf_emission_schema(prev) if prev is not None else None))
        actions.append(a)
    report={'schema':SCHEMA,'native_pdf_review_policy':PDF_REVIEW_POLICY,'status':'native_reissue_review_required','previous_package_sha256':old['package_sha256'],
            'template_source_sha256':sha(template),'native_spec_sha256':proposal_id(spec),
            'previous_sources':old['source_bindings'],'current_sources':_source_map(new_files),'current_config_sha256':proposal_id(new_config),
            'actions':actions,'limitations':['Solo primera plantilla exacta y configuración de viñeta sin cambios, emisión IFC directa sin overlay.',
             'Se reproducen firmas y multiset canónico LINE/TEXT de modelspace IFC directo, además de viñeta, viewport, campos PDF y hashes. No se verifica igualdad gráfica PDF completa, ploteo CAD ni autenticidad externa del ZIP.',
             'Los valores numéricos iguales conservan la representación exacta de la configuración previa (por ejemplo 0.0 frente a 0 de un cliente JSON); valores cambiados no se normalizan.',
             'PDF legado: extremos no verificados, copia histórica sin promoción. PDF v2 anterior: extremos de trazos DXF/PDF re-leídos, sin prueba de píxeles. Regeneración: exige verificación de extremos al producir el archivo; esta revisión todavía no lo genera.',
             'Retiro de lámina es propuesta documental explícita; requiere revisión. No es aprobación ni emisión profesional.']}
    report['confirmation_sha256']=proposal_id(report)
    return old,current,report


def preview_reissue(previous,old_files,new_files,template,new_config):
    return _compute(previous,old_files,new_files,template,new_config,{})[2]


def export_reissue(previous,old_files,new_files,template,new_config,confirmed):
    cache={};old,current,report=_compute(previous,old_files,new_files,template,new_config,cache)
    require(isinstance(confirmed,str) and confirmed==report['confirmation_sha256'],'La revisión de reemisión cambió. Confirma la propuesta exacta de nuevo.')
    # The verified preview retained the exact prior representation of equal
    # numeric configuration values. Render that same confirmed config.
    new_config=current['config']
    selected={identity(a) for a in report['actions'] if a['action'] in ('added','regenerated')}
    raw=_compile(new_files,new_config,template,cache,selected=selected)
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        generated=json.loads(z.read('manifest.json'));outputs={n:z.read(n) for n in z.namelist() if PLAN.fullmatch(n)}
    generated_by_id={identity(s):s for s in generated['sheets']}
    current_by_id={identity(s):s for s in current['sheets']}
    require(set(generated_by_id)==set(current_by_id) and all(_same_manifest_sheet(generated_by_id[k],current_by_id[k]) for k in current_by_id),'La generación posterior no reproduce la revisión confirmada.')
    result={};records={}
    for a in report['actions']:
        sid=identity(a)
        if a['action']=='retired_review_required':continue
        if a['action']=='copied_unchanged':
            s=copy.deepcopy(old['sheets'][sid]);s['artifact_origin']=a['before_origin']
            s.setdefault('native_pdf_emission',legacy_marker())
            s['native_model_sha256']=current_by_id[sid]['native_model_sha256']
            for path,h in s['files'].items():
                data=old['files'][path];require(sha(data)==h,'Lámina conservada cambió.');result[path]=data
        else:
            s=copy.deepcopy(generated_by_id[sid]);s['artifact_origin']=_origin(s,report['current_sources'],report['confirmation_sha256'],'reissue_confirmation')
            for path,h in s['files'].items():
                data=outputs.pop(path);require(sha(data)==h,'Lámina regenerada cambió.');result[path]=data
        records[sid]=s
    require(not outputs,'Archivos regenerados no declarados.')
    # Preserve current level/source inventory while unchanged artifact metadata
    # explicitly points to its historical source bindings.
    generated['sheets']=[records[identity(s)] for s in current['sheets']]
    for level in generated['levels']:
        level['sheets']=[records[identity(s)] for s in level['sheets']]
    generated['native_reissue_confirmation_sha256']=report['confirmation_sha256']
    generated['native_pdf_review_policy']=PDF_REVIEW_POLICY
    generated['limitations'].append('Reemisión nativa local: las láminas conservadas retienen bytes y procedencia de su generación previa; fuentes del manifiesto corresponden al modelo actual.')
    out=io.BytesIO()
    with zipfile.ZipFile(out,'w',zipfile.ZIP_DEFLATED) as z:
        for path,data in sorted(result.items()):z.writestr(path,data)
        z.writestr('manifest.json',json.dumps(generated,ensure_ascii=False,indent=2))
        z.writestr('sheet-register.csv',csv_register(generated['sheets']))
        z.writestr('native-reissue-review.json',json.dumps(report,ensure_ascii=False,indent=2))
    package=out.getvalue();inspect_package(package)
    return package


def verify_prior_artifacts(previous,template,components):
    """Isolated CAD worker: re-read prior native artifacts against exact template.

    Components are produced by independently compiled baseline in the parent
    process, not an externally callable public endpoint.
    """
    import fitz
    from app.core.cad_base import read_document
    from app.core import office_titleblock as tb
    from app.core.office_sheet_composition import compiler_sheet,_viewport,_verify_native,DRAFT
    package=inspect_package(previous);cfg=package['manifest']['config'];spec=cfg['native_titleblock']
    p=tb.preview(template,spec['request'])
    require(p['confirmation_sha256']==spec['confirmation_sha256'] and p['source_sha256']==sha(template),'Fuente de viñeta previa no coincide.')
    roles={r['role'] for r in p['template']['entities'] if r['kind']=='ATTDEF'}
    expected={identity(x):x for x in components}
    require(set(expected)==set(package['sheets']),'Componentes de láminas previas discordantes.')
    pt=72/25.4
    for sid,s in package['sheets'].items():
        component=expected[sid]['component'];require(component==_native_component(s),'Componente de viñeta previa no reproduce.')
        prepared=compiler_sheet(spec,(roles,p),s['sheet_metadata'],cfg['scale'])
        # Calculated viewport center / any newer shared signature fields come
        # from independently compiled baseline; all locally derived fields must match.
        require(all(component.get(k)==v for k,v in prepared['content_signature_component'].items()),'Vinculaciones nativas previas no coinciden.')
        ir=prepared['preview']['template'];native=s['native_titleblock'];prefix=s['file_prefix']
        dxf=package['files'][f'{prefix}/{sid[1]}.dxf'];pdf=package['files'][f'{prefix}/{sid[1]}.pdf']
        doc=read_document(dxf);layout=doc.layouts.get('LAMINA')
        require(doc.units==6 and tb._paper(layout)==ir['paper_mm'],'Formato DXF previo no coincide.')
        from app.core.native_model_evidence import actual_model_sha256
        historical=s.get('artifact_origin',{}).get('source_bindings',package['source_bindings'])
        require(actual_model_sha256(doc,historical)==expected[sid]['model_sha256'],'Geometría o etiquetas de modelo IFC previo no reproducen fuentes exactas.')
        if expected[sid].get('exact_first_source_tags') is True:
            # First-issue operator alone requests exact current source tags.
            # Historical reissue deliberately keeps original STEP provenance.
            require('native-reissue-review.json' not in package['files'] and 'artifact_origin' not in s,'No se verifica procedencia actual de una copia histórica.')
            from app.core.native_first_source_evidence import assert_sheet,assert_paper,assert_pdf_stationery
            level=next(l for l in package['manifest']['levels'] if l['level']['level']==sid[0])
            assert_sheet(doc,level,s)
            assert_paper(doc,layout,s,prepared)
            assert_pdf_stationery(pdf,level,s,prepared,cfg)
        elif ir["schema"]==tb.COMBINED_SCHEMA:
            # New combined mode has no legacy fallback; re-check paper and
            # stationery before copying historical native bytes. Do not
            # assert current STEP tags for an unchanged historical artifact.
            from app.core.native_first_source_evidence import assert_paper,assert_pdf_stationery
            level=next(l for l in package['manifest']['levels'] if l['level']['level']==sid[0])
            assert_paper(doc,layout,s,prepared)
            assert_pdf_stationery(pdf,level,s,prepared,cfg)

        if s.get('native_pdf_emission',{}).get('schema')==V2:
            from app.core.native_pdf_vectors import verify
            proof=verify(pdf,doc,component,ir['paper_mm'])
            require(proof==s['native_pdf_emission'],'Evidencia PDF nativa previa no reproduce el modelo DXF.')
        vp=_viewport(layout,component)
        require(vp.dxf.handle==native['viewport_handle'],'Viewport previo no coincide.')
        inserts=list(layout.query('INSERT'));require(len(inserts)==1 and inserts[0].dxf.handle==native['native_insert_handle'],'Viñeta previa no coincide.')
        _verify_native(doc,inserts[0],ir)
        drafts=[e for e in layout.query('TEXT') if e.dxf.text==DRAFT];require(len(drafts)==1,'Aviso de borrador previo faltante.')
        tb._no_extras(drafts[0]);tb._appearance(doc,drafts[0])
        with fitz.open(stream=pdf,filetype='pdf') as f:
            pw,ph=ir['paper_mm'];require(len(f)==1 and not f[0].rotation and math.isclose(f[0].rect.width,pw*pt,abs_tol=.05) and math.isclose(f[0].rect.height,ph*pt,abs_tol=.05),'Formato PDF previo no coincide.')
            x1,y1,x2,y2=component['reserved_rect_mm'];region=fitz.Rect(x1*pt,(ph-y2)*pt,x2*pt,(ph-y1)*pt)
            page=f[0];txt=page.get_text(clip=region)
            require(DRAFT in page.get_text() and all(value in txt and page.search_for(value,clip=region) for value in component['values'].values()),'Campos de viñeta o aviso faltantes en PDF previo.')
    return {'verified_sheets':len(expected)}
