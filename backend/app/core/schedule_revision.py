"""Authoritative schedule deltas to separately mapped DXF copies."""
import csv
import io
from collections import defaultdict

from app.core.cad_revision import (
    MAX_BYTES, MAX_FILES, MAX_CHANGES, TOKEN, PLAIN, sha, parse, scan,
    proposal_id, apply_selected,
)

MAX_CSV_BYTES = 512 * 1024
MAX_ROWS = 2000
MAX_TAGS = 16
MAX_SCHEMA_CANDIDATES = 8


def table(blob):
    if not blob or len(blob)>MAX_CSV_BYTES:
        raise ValueError("Cuadro CSV vacío o mayor a 512 KB.")
    try:
        reader=csv.DictReader(io.StringIO(blob.decode('utf-8-sig'),newline=''),strict=True)
        if reader.fieldnames!=['id','label']:
            raise ValueError("CSV debe incluir exactamente las columnas id,label en ese orden.")
        rows={}
        for n,row in enumerate(reader,2):
            if n>MAX_ROWS+1:
                raise ValueError("Máximo 2000 recintos.")
            key,label=row.get('id'),row.get('label')
            if (None in row or not isinstance(key,str) or not TOKEN.fullmatch(key)
                    or key in rows or not isinstance(label,str) or not PLAIN.fullmatch(label)
                    or label.strip()!=label):
                raise ValueError(f"Fila CSV {n}: ID/texto inválido o ID duplicado.")
            rows[key]={'label':label,'row':n}
    except (UnicodeError,csv.Error) as exc:
        raise ValueError("CSV UTF-8 inválido.") from exc
    if not rows:
        raise ValueError("Cuadro sin recintos.")
    return rows


def delta(before,after,source_context=None):
    a,b=table(before),table(after)
    added=sorted(b.keys()-a.keys())
    removed=sorted(a.keys()-b.keys())
    changes=[{'id':k,'before':a[k]['label'],'after':b[k]['label'],
              'before_row':a[k]['row'],'after_row':b[k]['row']}
             for k in sorted(a.keys()&b.keys()) if a[k]['label']!=b[k]['label']]
    if len(changes)>MAX_CHANGES:
        raise ValueError("Más de 100 cambios de etiqueta; divide la emisión.")
    result={'baseline_sha256':sha(before),'current_sha256':sha(after),
            'changes':changes,'added_ids':added,'removed_ids':removed,
            'baseline_count':len(a),'current_count':len(b)}
    if source_context:
        result['derived_csv_sha256']={'baseline':result['baseline_sha256'],'current':result['current_sha256']}
        result.update({k:v for k,v in source_context.items() if k!='identities'})
        for c in changes:
            c['ifc_identity']=source_context['identities'][c['id']]
    return result


def validate_files(files):
    if not 1<=len(files)<=MAX_FILES or sum(len(b) for _,b in files)>MAX_BYTES:
        raise ValueError("Máximo 12 DXF y 15 MB totales.")
    if len({name.casefold() for name,_ in files})!=len(files):
        raise ValueError("Nombres de archivo repetidos.")


def discover(before,after,files,source_context=None):
    validate_files(files)
    source=delta(before,after,source_context)
    baseline=table(before)
    result=[]
    for name,blob in files:
        try:
            doc,_,_=parse(blob)
        except ValueError:
            result.append({'file':name,'candidates':[],'reason':'unsupported_file'})
            continue
        # Discover syntactic hypotheses only: exact ID and label old pair.
        # Count one supported candidate per entity; not a semantic match.
        scores=defaultdict(set)
        for block in doc.modelspace().query('INSERT'):
            if not TOKEN.fullmatch(block.dxf.name) or len(block.attribs)>MAX_TAGS:
                continue
            attrs=defaultdict(list)
            for attr in block.attribs:
                if TOKEN.fullmatch(attr.dxf.tag) and not attr.has_embedded_mtext_entity and not attr.has_extension_dict:
                    attrs[attr.dxf.tag.upper()].append(attr.dxf.text)
            attrs={k:v[0] for k,v in attrs.items() if len(v)==1}
            for idtag,key in attrs.items():
                if key not in baseline:
                    continue
                for labeltag,value in attrs.items():
                    if labeltag!=idtag and value==baseline[key]['label']:
                        scores[(block.dxf.name.upper(),idtag,labeltag)].add(key)
        ranked=sorted(scores.items(),key=lambda kv:(-len(kv[1]),kv[0]))[:MAX_SCHEMA_CANDIDATES]
        result.append({'file':name,'sha256':sha(blob),'candidates':[
            {'block':key[0],'id_tag':key[1],'label_tag':key[2],'matching_pairs':len(ids)}
            for key,ids in ranked]})
    return {'source':source,'files':result,'warning':'Coincidencias exactas de texto, no prueba de significado. Confirma cada esquema manualmente.'}


def schedule_scan(before,after,files,config,source_context=None):
    validate_files(files)
    source=delta(before,after,source_context)
    if source_context and (not isinstance(config,dict) or config.get('confirm_ifc_metadata') is not True):
        raise ValueError('Confirma explícitamente el uso de Name y LongName del IFC.')
    baseline=table(before)
    current=table(after)
    source_ids=set(baseline)|set(current)
    if source_context:
        source_ids.update(source_context['all_source_ids'])
    mappings=config.get('mappings') if isinstance(config,dict) else None
    if not isinstance(mappings,dict) or set(mappings)!={name for name,_ in files}:
        raise ValueError("Declara un esquema por archivo DXF.")
    all_proposals,all_blockers,all_coverage,parsed=[],[],[],{}
    for name,blob in files:
        mapping=mappings[name]
        if not isinstance(mapping,dict) or set(mapping)-{'block','id_tag','label_tag','aliases','prefix'}:
            raise ValueError("Esquema inválido.")
        if not all(isinstance(mapping.get(k),str) and TOKEN.fullmatch(mapping[k]) for k in ('block','id_tag','label_tag')) or mapping['id_tag'].upper()==mapping['label_tag'].upper():
            raise ValueError("Esquema de atributos inválido.")
        aliases=mapping.get('aliases',{})
        if not isinstance(aliases,dict) or len(aliases)>MAX_ROWS or not all(
            k in source_ids and isinstance(v,str) and TOKEN.fullmatch(v) for k,v in aliases.items()
        ):
            raise ValueError("Alias de ID inválido o no presente en la fuente.")
        rule=mapping.get('prefix')
        if rule is not None and (not isinstance(rule,dict) or set(rule)!={'from','to'}
            or not all(isinstance(rule[k],str) and 1<=len(rule[k])<=32 and TOKEN.fullmatch(rule[k]) for k in ('from','to'))):
            raise ValueError("Regla de prefijo inválida; declara dos prefijos explícitos.")
        def local_id(k):
            if k in aliases:
                return aliases[k]
            if rule and k.startswith(rule['from']) and len(k)>len(rule['from']):
                return rule['to']+k[len(rule['from']):]
            return k
        local_ids=defaultdict(list)
        for k in source_ids:
            local_ids[local_id(k)].append(k)
        ambiguous={k for ids in local_ids.values() if len(ids)>1 for k in ids}
        local_changes=[]
        original_by_local={}
        for c in source['changes']:
            key=c['id']
            if key in ambiguous:
                all_blockers.append({'file':name,'id':key,'reason':'alias_collision'})
                continue
            local=local_id(key)
            if not TOKEN.fullmatch(local):
                all_blockers.append({'file':name,'id':key,'reason':'invalid_transformed_id'})
                continue
            local_changes.append({'id':local,'before':c['before'],'after':c['after']})
            original_by_local[local]=c
        if not local_changes:
            continue
        report,cache=scan([(name,blob)],{**mapping,'changes':local_changes})
        parsed.update(cache)
        all_coverage.extend(report['coverage'])
        for b in report['blockers']:
            if b.get('id') in original_by_local:
                b['local_id']=b['id']
                b['id']=original_by_local[b['id']]['id']
            all_blockers.append(b)
        for p in report['proposals']:
            original=original_by_local[p['id']]
            p['local_id']=p['id']
            p['canonical_id']=original['id']
            p['source']={**original,'baseline_sha256':source['baseline_sha256'],'current_sha256':source['current_sha256']}
            p['mapping_sha256']=proposal_id(mapping)
            p.pop('proposal_id')
            p['proposal_id']=proposal_id(p)
            all_proposals.append(p)
    return {'status':'review_required','source_delta':source,'proposals':all_proposals,
            'blockers':all_blockers,'coverage':all_coverage,
            'limitations':['La fuente es declarada por el usuario. Altas y bajas solo se enumeran; no se crean ni eliminan recintos.',
                           'Esquemas, alias y sustitución explícita de prefijos requieren confirmación semántica humana; coincidencia exacta no prueba identidad espacial.',
                           'Solo etiquetas simples de DXF con ID único y valor anterior exacto. No se modifican geometría ni instalaciones.']},parsed


def preview_schedule(before,after,files,config,source_context=None):
    return schedule_scan(before,after,files,config,source_context)[0]


def apply_schedule(before,after,files,config,source_context=None):
    report,parsed=schedule_scan(before,after,files,config,source_context)
    return apply_selected(report,parsed,config.get('approved_ids'))
