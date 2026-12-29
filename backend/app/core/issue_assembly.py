"""Assemble a complete draft IFC issue from an exact predecessor and reissue delta.

All supplied ZIP paths, identities, confirmation records and declared file hashes
are checked. Files from the predecessor are copied byte-for-byte, not re-rendered.
This is release bookkeeping, not signing, construction approval or model QA.
"""
import io,json,re,stat,struct,zipfile
from copy import deepcopy
from app.core.cad_revision import sha,proposal_id
from app.core.plan_compiler import DISCIPLINES
from app.core.draft_contract import key

MAX_ARCHIVE=48*1024*1024
MAX_EXPANDED=120*1024*1024
MAX_JSON=8*1024*1024
MAX_SHEETS=72
MAX_CENTRAL_DIRECTORY=256*1024
HEX=re.compile(r'[0-9a-f]{64}\Z')
PLAN=re.compile(r'planos/(?:nivel-[0-9]{2}/)?[a-z_]+\.(?:dxf|pdf)\Z')
META={'manifest.json','overlay-contract.json','anchor-review.json','schedule-review.json','source-schedule.csv',
      'placement-templates.json','reissue-review.json','reissue-recipe.json','assembly-review.json','sheet-register.csv'}

def digest(value):
    return isinstance(value,str) and bool(HEX.fullmatch(value))

def json_bytes(x):
    return json.dumps(x,ensure_ascii=False,indent=2).encode()

def require(condition,message):
    if not condition:raise ValueError(message)

def _check_zip_directory(blob):
    # ZipFile materializes every central-directory entry at construction time,
    # before our member-count check. Bound its allocation using the ordinary
    # single-disk EOCD. Product packages do not need ZIP64 or self-extractors.
    start=max(0,len(blob)-(65535+22))
    tail=blob[start:]
    end=tail.rfind(b'PK\x05\x06')
    require(end>=0 and len(tail)-end>=22,'ZIP sin directorio final válido.')
    _,disk,cd_disk,disk_count,count,size,offset,comment=struct.unpack_from('<4s4H2LH',tail,end)
    require(end+22+comment==len(tail),'Comentario o fin ZIP inválido.')
    require(disk==cd_disk==0 and disk_count==count and 1<=count<=MAX_SHEETS*2+len(META),
            'Cantidad de entradas o ZIP multidisco/ZIP64 no compatible.')
    require(size<=MAX_CENTRAL_DIRECTORY and offset+size==start+end,
            'Directorio ZIP excesivo o no compatible.')

def _looks_like_artifact(path,data):
    # Reject obvious non-artifacts without executing or opening untrusted CAD
    # or PDF parsers in the web process. This is a format-marker sanity check,
    # NOT authenticity, render-equivalence or full file validation.
    if path.endswith('.pdf'):
        return data.startswith(b'%PDF-') and data.rstrip().endswith(b'%%EOF')
    if path.endswith('.dxf'):
        return re.match(rb'\s*0\r?\nSECTION\r?\n',data[:64]) is not None and re.search(rb'\s*0\r?\nEOF\s*$',data[-64:]) is not None
    return False

def archive(blob):
    require(isinstance(blob,bytes) and 0<len(blob)<=MAX_ARCHIVE,'ZIP vacío o superior a 48 MB.')
    _check_zip_directory(blob)
    with zipfile.ZipFile(io.BytesIO(blob)) as z:
        files=z.infolist();names=[m.filename for m in files]
        require(1<=len(files)<=MAX_SHEETS*2+len(META) and len(set(names))==len(names),'Número de archivos o rutas repetidas no compatibles.')
        require(all((n in META or PLAN.fullmatch(n)) for n in names),'ZIP contiene rutas o archivos ajenos a una emisión IFC.')
        require(all(m.orig_filename==m.filename and not m.is_dir() and not (m.flag_bits&1) and not stat.S_ISLNK(m.external_attr>>16) and m.compress_type in (zipfile.ZIP_DEFLATED,zipfile.ZIP_STORED) for m in files),'ZIP cifrado, enlace o método no permitido.')
        require(sum(m.file_size for m in files)<=MAX_EXPANDED and all(m.file_size<=MAX_JSON for m in files if m.filename.endswith('.json')),'Contenido descomprimido supera límites.')
        required={'manifest.json','overlay-contract.json','reissue-recipe.json'}
        require(required<=set(names),'Faltan manifiesto, contrato o receta de reemisión.')
        return {n:z.read(n) for n in names}

def inspect(blob,delta=False):
    try:
        files=archive(blob)
        manifest=json.loads(files['manifest.json']);contract=json.loads(files['overlay-contract.json']);recipe=json.loads(files['reissue-recipe.json'])
        require(manifest['status']=='documentary_draft_review_required' and recipe['schema']=='anchor-reissue-recipe/v1' and recipe['source_kind']=='IFC','Paquete no corresponde a emisión IFC anclada.')
        require(digest(recipe['source_sha256']) and digest(recipe['baseline_confirmation_sha256']) and contract['source_bindings']=={recipe['source_file']:recipe['source_sha256']} and manifest['overlay_spec_sha256']==proposal_id(contract),'Fuente, receta y contrato no coinciden.')
        require(contract['revision']==recipe['rules']['revision'],'Revisión de receta y contrato no coincide.')
        require(isinstance(manifest['sheets'],list) and 1<=len(manifest['sheets'])<=MAX_SHEETS,'Inventario de láminas inválido.')
        from app.core.sheet_profile import validate_profile
        profile=recipe['config'].get('sheet_profile')
        profile_by_id=validate_profile(profile,{l['level'] for l in recipe['config']['levels']},DISCIPLINES)
        require((profile is None and 'sheet_profile_sha256' not in manifest) or (profile is not None and manifest.get('sheet_profile_sha256')==proposal_id(profile)),'Perfil de láminas no coincide con receta.')
        sheets={};paths=set()
        for s in manifest['sheets']:
            level=key(s['level']);disc=s['discipline'];prefix=s['file_prefix'];sid=(level,disc)
            require(disc in DISCIPLINES and sid not in sheets and digest(s['content_sha256']),'Identidad o firma de lámina inválida.')
            require(isinstance(prefix,str) and (prefix=='planos' or re.fullmatch(r'planos/nivel-[0-9]{2}',prefix)),'Prefijo de ruta inválido.')
            require(s.get('sheet_metadata')==profile_by_id.get(sid) and (profile is None or sid in profile_by_id),'Metadatos de lámina no coinciden con registro.')
            expected={f'{prefix}/{disc}.dxf',f'{prefix}/{disc}.pdf'};declared=s['files']
            require(isinstance(declared,dict) and (set(declared)==expected or delta and not declared),'Cada lámina activa requiere par DXF/PDF, salvo conservadas en delta.')
            for path,d in declared.items():
                require(path not in paths and path in files and digest(d) and sha(files[path])==d,'Archivo declarado faltante, duplicado o hash no coincide.')
                require(_looks_like_artifact(path,files[path]),'Archivo de lámina no tiene marcadores DXF/PDF compatibles.')
                paths.add(path)
            sheets[sid]=s
        require(paths=={p for p in files if PLAN.fullmatch(p)},'ZIP tiene archivos de lámina no declarados.')
        require(isinstance(manifest['levels'],list) and 1<=len(manifest['levels'])<=8,'Niveles inválidos.')
        nested={}
        for l in manifest['levels']:
            for s in l['sheets']:
                sid=(s['level'],s['discipline'])
                require(sid not in nested and s['level']==l['level']['level'],'Inventario por nivel contradictorio.')
                nested[sid]=s
        require(nested==sheets,'Inventario de láminas por nivel no coincide.')
        if profile is not None:
            from app.core.sheet_profile import csv_register
            require(files.get('sheet-register.csv')==csv_register(manifest['sheets'],{'revision':contract['revision'],'source_sha256':recipe['source_sha256']}),'Registro CSV de láminas no coincide.')
        else:require('sheet-register.csv' not in files,'Registro de láminas sin perfil declarado.')
        if 'assembly-review.json' in files:
            require(not delta,'Un delta no debe ser una emisión ya ensamblada.')
            ar=json.loads(files['assembly-review.json'])
            require(ar['confirmation_sha256']==proposal_id({k:v for k,v in ar.items() if k!='confirmation_sha256'})==manifest['assembly_confirmation_sha256'],'Huella de ensamblaje previo no coincide.')
            require(ar['current_revision']==contract['revision'] and ar['project']==contract['project'],'Ensamblaje no coincide con proyecto/revisión.')
            active={}
            for a in ar['actions']:
                if a['action']=='retired_review_required':continue
                sid=(a['level'],a['discipline']);origin=a['artifact_origin']
                require(a['action'] in ('copied_unchanged','included_delta') and sid not in active and isinstance(origin,dict) and set(origin)=={'revision','source_sha256','package_sha256'} and digest(origin['source_sha256']) and digest(origin['package_sha256']),'Procedencia de lámina previa inválida.')
                key(origin['revision']);active[sid]=a
            require(active.keys()==sheets.keys() and all(a['files']==sheets[k]['files'] and a['artifact_origin']==sheets[k].get('artifact_origin') for k,a in active.items()),'Procedencia previa no coincide con el manifiesto.')
        else:
            require('assembly_confirmation_sha256' not in manifest and all('artifact_origin' not in s for s in sheets.values()),'Procedencia sin registro de ensamblaje.')
        return {'archive_sha256':sha(blob),'files':files,'manifest':manifest,'contract':contract,'recipe':recipe,'sheets':sheets}
    except ValueError:raise
    except (KeyError,TypeError,AttributeError,RuntimeError,zipfile.BadZipFile,UnicodeError,OverflowError) as exc:
        raise ValueError('Paquete de emisión inválido.') from exc

def prepare(previous_blob,delta_blob):
    old=inspect(previous_blob);new=inspect(delta_blob,delta=True)
    try:
        review=json.loads(new['files']['reissue-review.json'])
        require(review['status']=='source_revision_review_required' and review['can_export'] is True,'Delta no está habilitado para emisión documental.')
        require(review['confirmation_sha256']==proposal_id({k:v for k,v in review.items() if k!='confirmation_sha256'}),'Huella de revisión de fuente no coincide.')
        require(review['baseline_recipe']==old['recipe'] and review['baseline_sha256']==old['recipe']['source_sha256'],'El paquete base no es el predecesor de este delta.')
        p=review['current_proposal'];r=new['recipe']
        require(review['current_sha256']==r['source_sha256'] and review['current_file']==r['source_file'] and review['new_config']==r['config'] and p['rules_request']==r['rules'] and p['confirmation_sha256']==r['baseline_confirmation_sha256'] and p['overlay_contract']==new['contract'],'La receta actual no coincide con la revisión.')
        require(p['confirmation_sha256']==proposal_id({k:v for k,v in p.items() if k!='confirmation_sha256'}),'Huella de propuesta actual inválida.')
        require(old['contract']['project']==new['contract']['project'] and old['contract']['revision']!=new['contract']['revision'],'Proyecto distinto o revisión sin cambio.')
        changes=review['sheet_delta'];seen=set();actions=[];data={};assembled=[]
        require(isinstance(changes,list) and len(changes)<=MAX_SHEETS*2,'Delta de láminas inválido.')
        for c in changes:
            k=(c['level'],c['discipline']);a=old['sheets'].get(k);b=new['sheets'].get(k);status=c['status']
            require(k not in seen and (a or b),'Identidad de delta repetida o ausente.')
            seen.add(k)
            require(c['before_content_sha256']==(a['content_sha256'] if a else None) and c['after_content_sha256']==(b['content_sha256'] if b else None),'Firma de lámina en delta no coincide.')
            expected='new' if not a else 'not_reissued' if not b else 'keep_prior' if a['content_sha256']==b['content_sha256'] else 'regenerate'
            require(status==expected,'Acción de delta contradictoria.')
            if status=='not_reissued':
                actions.append({'level':k[0],'discipline':k[1],'action':'retired_review_required','previous_files':a['files']})
                continue
            if status=='keep_prior':
                require(not b['files'] and a['file_prefix']==b['file_prefix'],'Lámina conservada tiene archivos nuevos o ruta distinta.')
                origin=a.get('artifact_origin',{'revision':old['contract']['revision'],'source_sha256':old['recipe']['source_sha256'],'package_sha256':old['archive_sha256']})
                source=old;hashes=a['files'];action='copied_unchanged'
            else:
                require(bool(b['files']),'Falta par de lámina nueva o regenerada.')
                source=new;hashes=b['files'];action='included_delta';origin={'revision':new['contract']['revision'],'source_sha256':r['source_sha256'],'package_sha256':new['archive_sha256']}
            for path,h in hashes.items():
                require(path not in data and sha(source['files'][path])==h,'Colisión o modificación de archivo seleccionado.')
                data[path]=source['files'][path]
            assembled.append({**deepcopy(b),'files':hashes,'artifact_origin':origin})
            actions.append({'level':k[0],'discipline':k[1],'action':action,'files':hashes,'artifact_origin':origin})
        require(seen==old['sheets'].keys()|new['sheets'].keys() and len(assembled)==len(new['sheets']),'Delta no cubre todas las láminas.')
        result={'status':'complete_draft_issue_review_required','project':new['contract']['project'],'previous_revision':old['contract']['revision'],'current_revision':new['contract']['revision'],
                'previous_archive_sha256':old['archive_sha256'],'delta_archive_sha256':new['archive_sha256'],'actions':actions,'active_sheets':len(assembled),
                'limitations':['Las láminas conservadas se copian byte a byte desde el paquete anterior; mantienen su procedencia original, no se certifica equivalencia BIM.',
                               'Las láminas no reemitidas se listan y no entran en el nuevo paquete activo; conservar la emisión previa y revisar su retiro.',
                               'Los hashes verifican consistencia interna, no identidad de autor, firma digital ni aprobación profesional.']}
        result['confirmation_sha256']=proposal_id(result)
        manifest=deepcopy(new['manifest']);manifest['sheets']=assembled
        by_id={(s['level'],s['discipline']):s for s in assembled}
        for l in manifest['levels']:
            l['sheets']=[by_id[(s['level'],s['discipline'])] for s in l['sheets']]
        manifest['assembly_confirmation_sha256']=result['confirmation_sha256']
        return result,manifest,data,new
    except ValueError:raise
    except (KeyError,TypeError,AttributeError,UnicodeError,OverflowError) as exc:raise ValueError('Delta de emisión inválido.') from exc

def preview(previous_blob,delta_blob):
    return prepare(previous_blob,delta_blob)[0]

def assemble(previous_blob,delta_blob,confirmed):
    prepared=prepare(previous_blob,delta_blob)
    require(confirmed==prepared[0]['confirmation_sha256'],'Cambió la propuesta de ensamblaje; revisa nuevamente.')
    return assemble_prepared(prepared)

def assemble_prepared(prepared):
    # Internal: receives the verified result and bytes from prepare().
    result,manifest,data,new=prepared
    out=io.BytesIO()
    with zipfile.ZipFile(out,'w',zipfile.ZIP_DEFLATED) as z:
        for path,b in data.items():z.writestr(path,b)
        for path in ('overlay-contract.json','reissue-recipe.json','reissue-review.json'):z.writestr(path,new['files'][path])
        z.writestr('manifest.json',json_bytes(manifest));z.writestr('assembly-review.json',json_bytes(result))
        if 'sheet_profile_sha256' in manifest:
            from app.core.sheet_profile import csv_register
            z.writestr('sheet-register.csv',csv_register(manifest['sheets']))
    return out.getvalue()
