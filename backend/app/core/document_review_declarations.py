"""Local received-only human declarations against exactly replayed ledger inputs."""
from collections import Counter
from datetime import date
import json
from app.core import release_ledger as ledger, release_closure as closure, release_review_package as package

MAX_DECLARATIONS=2*1024*1024
SCHEMA='document-review-declarations/v1'
DECISIONS=('reviewed_content_declared','correction_required','pending')

def require(ok,message):
    if not ok:raise ValueError(message)

def canonical(obj):return json.dumps(obj,ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False).encode('utf-8')

def literal(value,limit):return isinstance(value,str) and 0<len(value)<=limit and bool(value.strip()) and value.isprintable()

def baseline(inputs,archive_binding=None):
    require(len(inputs)==5 and all(isinstance(b,bytes) and 0<len(b)<=limit for b,limit in zip(inputs,package.LIMITS)), 'Se requieren cinco archivos originales dentro de límites.')
    replay=ledger.build(*inputs[:4]);m=replay['manifest']
    require(replay['manifest_json'].encode('utf-8')==inputs[4], 'Expediente no coincide con reproducción exacta.')
    require(m['status']=='human_drawing_review_required' and m['counts']['blockers']==0 and m['counts']['drawing_content_reviewed']==0 and m['professional_approval'] is False, 'Expediente bloqueado o fuera de alcance; no registrar declaraciones.')
    sheets={}
    for case in m['cases']:
        for link in case['sheet_links']:
            require(link['metadata_status']=='metadata_receipt_matches_current_register' and link['declared_revision']==link['current_revision'] and link['drawing_content_status']=='not_reviewed','Vínculo de lámina pendiente, ausente o desactualizado.')
            key=link['sheet_id'];e=link['evidence'];refs=[]
            for fmt in ('pdf','dxf'):
                if e[fmt]:
                    item=e[fmt];loc='page' if fmt=='pdf' else 'layout'
                    if item.get('filename') and item.get('file_sha256') and item.get(loc) is not None:
                        refs.append({'format':fmt,'filename':item['filename'],'file_sha256':item['file_sha256'],loc:item[loc]})
            require(bool(refs),'Lámina sin referencias de fuente declaradas.')
            row=sheets.setdefault(key,{'sheet_id':key,'revision':link['current_revision'],'discipline':link['discipline'],'source_locators':refs,'affected_changes':[]})
            require(row['revision']==link['current_revision'] and row['discipline']==link['discipline'] and row['source_locators']==refs,'Identidad de lámina contradictoria.')
            row['affected_changes'].append({'canonical_id':case['canonical_id'],'field':case['field'],'old':case['old'],'new':case['new'],'unit':case['unit']})
    require(0<len(sheets)<=ledger.MAX_EDGES,'Inventario de láminas afectadas fuera de límites.')
    hashes={'ledger_file_sha256':closure.sha(inputs[4]),'ledger_manifest_sha256':m['manifest_sha256'],'ledger_source_bindings':m['source_bindings']}
    if archive_binding is not None:hashes['review_archive']=archive_binding
    result=[]
    for key,s in sorted(sheets.items()):
        s['affected_changes'].sort(key=lambda c:(c['canonical_id'],c['field']))
        result.append({'row_id':ledger.digest({'baseline':hashes,'sheet':s}),**s})
    return hashes,result

def template(*inputs,archive_binding=None):
    hashes,rows=baseline(inputs,archive_binding)
    result={'schema':SCHEMA,'baseline':hashes,'rows':[{**row,'reviewer_declared':'','date_declared':'','decision':'','note':'','evidence_ref_declared':'','evidence_locators_declared':[]} for row in rows]}
    require(len(canonical(result))<=MAX_DECLARATIONS,'Plantilla excede límites.')
    return result

def build(*inputs,declarations_raw,archive_binding=None):
    require(isinstance(declarations_raw,bytes) and 0<len(declarations_raw)<=MAX_DECLARATIONS,'Declaraciones exceden límite.')
    dec=ledger.decode(declarations_raw);expected=template(*inputs,archive_binding=archive_binding)
    require(isinstance(dec,dict) and set(dec)=={'schema','baseline','rows'} and dec['schema']==SCHEMA and canonical(dec['baseline'])==canonical(expected['baseline']),'Declaraciones no coinciden con expediente exacto.')
    index={r['row_id']:r for r in expected['rows']};rows=dec['rows'];seen=set();out=[]
    require(isinstance(rows,list) and len(rows)==len(index),'Debe declarar todas las láminas afectadas; use pendiente explícito.')
    for row in rows:
        require(isinstance(row,dict) and isinstance(row.get('row_id'),str) and row['row_id'] in index and row['row_id'] not in seen,'ID de declaración desconocido, duplicado o desactualizado.')
        ref=index[row['row_id']];seen.add(row['row_id'])
        require(set(row)==set(ref) and all(canonical(row[k])==canonical(ref[k]) for k in ('row_id','sheet_id','revision','discipline','source_locators','affected_changes')),'Lámina, revisión, fuente o cambios vinculados no coinciden.')
        require(row['decision'] in DECISIONS and literal(row['reviewer_declared'],120) and literal(row['note'],500) and literal(row['evidence_ref_declared'],300),'Decisión, responsable, nota y referencia explícitas requeridas.')
        locators=row['evidence_locators_declared'];allowed={canonical(x) for x in ref['source_locators']}
        require(isinstance(locators,list) and 1<=len(locators)<=len(allowed),'Selecciona referencias exactas de página/layout.')
        declared=[canonical(x) for x in locators]
        require(len(set(declared))==len(declared) and set(declared)<=allowed,'Página/layout de referencia desconocida, duplicada o desactualizada.')
        d=row['date_declared'];require(isinstance(d,str) and len(d)==10,'Fecha declarada ISO requerida.')
        try:parsed=date.fromisoformat(d)
        except ValueError:raise ValueError('Fecha declarada ISO inválida.') from None
        require(parsed.isoformat()==d,'Fecha declarada ISO inválida.')
        out.append(row)
    require(seen==set(index),'Inventario incompleto de declaraciones.')
    out.sort(key=lambda r:r['row_id'])
    receipt={'schema':'document-review-declaration-receipt/v1','status':'received_only_human_declarations','baseline':expected['baseline'],
             'declaration_file_sha256':closure.sha(declarations_raw),'counts':dict(sorted(Counter(r['decision'] for r in out).items())), 'rows':out,
             'ledger_exactly_reproduced':True,'gate_original_source_bytes_reread':False,'drawing_content_independently_verified':False,
             'reviewer_identity_authenticated':False,'professional_approval':False,'submission_performed':False,'project_review_status_changed':False,'impact_scope_complete_verified':False,
             'limitations':['Declaraciones humanas de contenido por lámina explícitamente afectada; no verificación independiente de notas ni referencias declaradas.',
                            'El expediente se reproduce con los cinco archivos exactos aportados; originales del control PDF/DXF no se reciben ni releen.',
                            'No implica aprobación profesional, autenticación, estado de proyecto revisado, emisión, entrega ni cobertura de impacto completa.']}
    receipt['receipt_sha256']=ledger.digest(receipt)
    require(len(canonical(receipt))<=MAX_DECLARATIONS,'Recibo excede límites.')
    return canonical(receipt)


def verify(*inputs,declarations_raw,receipt_raw):
    require(isinstance(receipt_raw,bytes) and 0<len(receipt_raw)<=MAX_DECLARATIONS,'Recibo fuera de límites.')
    require(build(*inputs,declarations_raw=declarations_raw)==receipt_raw,'Recibo no coincide con reproducción exacta; no se verifica autoría ni revisión.')
    return True


def archived_inputs(raw):
    from app.core.release_review_archive import members
    parts=members(raw)
    inputs=tuple(parts[n] for n in package.INPUT_MEMBERS)
    require(package.build(*inputs)==raw,'ZIP no coincide con reproducción exacta vigente.')
    m=ledger.decode(parts[package.MANIFEST_NAME])
    require(m['status']=='human_drawing_review_required','Paquete bloqueado; no registrar declaraciones.')
    return inputs,{'archive_sha256':closure.sha(raw),'archive_bytes':len(raw),'package_manifest_sha256':m['package_manifest_sha256']}


def archive_template(raw):
    inputs,binding=archived_inputs(raw)
    return template(*inputs,archive_binding=binding)


def archive_build(raw,declarations_raw):
    inputs,binding=archived_inputs(raw)
    return ledger.decode(build(*inputs,declarations_raw=declarations_raw,archive_binding=binding))
