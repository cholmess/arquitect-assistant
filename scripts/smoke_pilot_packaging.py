"""Local pilot smoke with bundled synthetic files; never starts a server.
Default: real backend ASGI app in process (no socket), optional --compose checks
an ALREADY RUNNING proxy at the fixed loopback URL. No external traffic.
"""
import argparse
import csv
import asyncio
import hashlib
import io
import json
from pathlib import Path
import re
import runpy
import socket
import sys
import time
import zipfile

import httpx

ROOT=Path(__file__).resolve().parents[1]
MIB=1024*1024
PUBLIC=ROOT/'frontend/public'
DEMO='/examples/release-office-demo/'
RETAIL='/examples/retail-mep-pilot/'
LOOPBACK='http://127.0.0.1:8080'


def built_spa():
    root=ROOT/'frontend/build'
    html=(root/'index.html').read_text()
    scripts=re.findall(r'<script[^>]+src="(/[^"]+)"[^>]*></script>',html)
    assert scripts and all((root/path.lstrip('/')).is_file() for path in scripts)
    assert len(re.findall(r'<script\b',html))==len(scripts),'Unexpected inline script conflicts with pilot CSP.'
    assert not list(root.rglob('*.map')),'Unexpected source maps in pilot build.'
    for filename in ('configuration.json','demo-equipos.xlsx','demo-eett.docx','demo-equipos.dxf','demo-presupuesto.csv'):
        rel=Path(DEMO.lstrip('/'))/filename;assert (root/rel).read_bytes()==(PUBLIC/rel).read_bytes()
    verify=runpy.run_path(str(ROOT/"scripts/check_native_training_downloads.py"))["verify_directory"]
    training=verify(PUBLIC)
    assert verify(root)==training,"Native training static assets changed or are absent in SPA build."
    verify_starter=runpy.run_path(str(ROOT/"scripts/check_neutral_stationery_download.py"))["verify_directory"]
    starter=verify_starter(PUBLIC)
    assert verify_starter(root)==starter,"Neutral starter static asset changed or is absent in SPA build."
    return {'native_training_downloads':training,'neutral_stationery_download':starter,'external_scripts':len(scripts),'inline_scripts':0,'source_maps':0,'synthetic_demo_assets_byte_exact':5}


# Test each mounted family (including the more specific override for replay)
# at one byte over its documented aggregate ingress ceiling, headers only.
LIMIT_PROBES={
    '/api/v1/plan-compiler/native-reissue/preview':192,
    '/api/v1/plan-compiler/order/import-preview':3,
    '/api/v1/plan-compiler/order/import-export':3,
    '/api/v1/office-mapping-profile/candidate':20,
    '/api/v1/office-mapping-profile/apply':20,
    '/api/v1/office-format-triage/inspect':2,
    '/api/v1/office-format-triage/mapping-candidates':2,
    '/api/v1/office-format-triage/derive':2,
    '/api/v1/office-format-triage/reverify':5,
    '/api/v1/office-format-triage/manual-instruction':4,
    '/api/v1/office-format-triage/manual-observation':3,
    '/api/v1/issue-gate/verify':56,
    '/api/v1/issue-gate/reverify':56,
    '/api/v1/release-ledger/document-review-template':43,
    '/api/v1/release-ledger/document-review-build':45,
    '/api/v1/release-ledger/review-archive-replay':43,
    '/api/v1/release-ledger/review-package':34,
    '/api/v1/release-ledger/build':30,
}


def proxy_declared_oversize(path,mib):
    # Send only headers, expect nginx's early 413; don't transmit up to 192 MiB.
    assert path in LIMIT_PROBES and LIMIT_PROBES[path]==mib
    with socket.create_connection(('127.0.0.1',8080),timeout=5) as sock:
        headers=(f'POST {path} HTTP/1.1\r\nHost: 127.0.0.1:8080\r\nConnection: close\r\n'
                 f'Content-Type: multipart/form-data; boundary=pilot\r\nContent-Length: {mib*MIB+1}\r\n\r\n')
        sock.sendall(headers.encode('ascii'))
        first=bytearray()
        while b'\r\n\r\n' not in first and len(first)<=8192:
            chunk=sock.recv(4096)
            if not chunk:break
            first.extend(chunk)
        header_bytes=bytes(first).split(b'\r\n\r\n',1)[0]
        assert b'\r\n\r\n' in first,(path,'incomplete response headers')
        line=header_bytes.split(b'\r\n',1)[0]
        assert b' 413 ' in line,(path,line)
        assert b'\r\ncache-control: no-store' in header_bytes.lower(),path
        assert b'\r\nlocation:' not in header_bytes.lower(),path
    return 413


def proxy_accepts_declared_boundary(path,mib):
    # At the exact ceiling, require HTTP 100 Continue from nginx's request
    # body admission. Close immediately without transmitting any large body.
    # The +1 check above separately requires early final 413.
    assert path in LIMIT_PROBES and LIMIT_PROBES[path]==mib
    with socket.create_connection(('127.0.0.1',8080),timeout=5) as sock:
        headers=(f'POST {path} HTTP/1.1\r\nHost: 127.0.0.1:8080\r\nConnection: close\r\n'
                 f'Content-Type: multipart/form-data; boundary=pilot\r\nContent-Length: {mib*MIB}\r\n'
                 'Expect: 100-continue\r\n\r\n')
        sock.sendall(headers.encode('ascii'))
        first=bytearray()
        while b'\r\n\r\n' not in first and len(first)<=8192:
            chunk=sock.recv(4096)
            if not chunk:break
            first.extend(chunk)
        assert b'\r\n\r\n' in first and b' 100 ' in bytes(first).split(b'\r\n',1)[0],(path,bytes(first[:128]))
    return 100


def sha(raw):return hashlib.sha256(raw).hexdigest()


def canonical_sha(value):
    return sha(json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False).encode())


async def review_package_workflow(client,use_proxy,asset,gate_raw,register):
    # Same bundled retail fixture, actual closure/ledger API outputs. Never
    # precompute or reconstruct the five original files in the smoke client.
    def ok(response):return assert_private_response(response,use_proxy)
    cfg=json.loads(await asset('closure-config.json',RETAIL))
    docs=[('files',(name,await asset(name,RETAIL),'application/octet-stream')) for name in cfg['mappings']]
    form={'contract':json.dumps(cfg['contract']),'mappings':json.dumps(cfg['mappings'])}
    preview=ok(await client.post('/api/v1/release-closure/preview',files=docs,data=form)).json()
    assert len(preview['proposals'])==3 and not preview['blockers']
    confirmation={'preview_sha256':preview['preview_sha256'],'approved_proposal_ids':[row['proposal_id'] for row in preview['proposals']]}
    closure=ok(await client.post('/api/v1/release-closure/export',files=docs,
                                 data={**form,'confirmation':json.dumps(confirmation)})).content
    mapping=await asset('change-sheet-mapping.csv',RETAIL)
    raw=[closure,gate_raw,register,mapping]
    names=('cierre-documental.zip','control-entrega.json','registro-laminas.csv','vinculos-cambio-lamina.csv','expediente-cambio.json')
    keys=('closure','gate','register','mapping','ledger_json')
    files=[(key,(name,blob)) for key,name,blob in zip(keys,names,raw)]
    ledger_response=ok(await client.post('/api/v1/release-ledger/build',files=files)).json()
    ledger=ledger_response['manifest'];ledger_raw=ledger_response['manifest_json'].encode('utf-8')
    assert ledger['status']=='human_drawing_review_required' and ledger['professional_approval'] is False
    raw.append(ledger_raw);files.append((keys[-1],(names[-1],ledger_raw)))
    package=ok(await client.post('/api/v1/release-ledger/review-package',files=files))
    assert package.headers['content-type']=='application/zip'
    assert package.headers['cache-control']=='no-store'
    assert package.headers['x-review-package-sha256']==sha(package.content)
    assert package.headers['x-review-ledger-sha256']==sha(ledger_raw)
    checklist_name='revision-planos.csv';manifest_name='paquete-revision.json'
    with zipfile.ZipFile(io.BytesIO(package.content)) as z:
        assert tuple(z.namelist())==(*names,checklist_name,manifest_name)
        assert all(i.compress_type==zipfile.ZIP_STORED for i in z.infolist())
        assert [z.read(name) for name in names]==raw
        checklist=z.read(checklist_name)
        assert checklist==b'\xef\xbb\xbf'+ledger_response['checklist_csv'].encode('utf-8')
        rows=list(csv.DictReader(io.StringIO(checklist.decode('utf-8-sig'))))
        assert rows and all(row['drawing_content_status']=='not_reviewed' and
                            not any(row[k] for k in ('human_reviewer','human_decision','human_evidence_ref')) for row in rows)
        meta=json.loads(z.read(manifest_name))
        assert meta['schema']=='release-review-package/v1' and meta['status']=='human_drawing_review_required'
        assert meta['package_manifest_sha256']==canonical_sha({k:v for k,v in meta.items() if k!='package_manifest_sha256'})
        assert meta['ledger_file_sha256']==sha(ledger_raw) and meta['ledger_manifest_sha256']==ledger['manifest_sha256']
        assert meta['ledger_exactly_reproduced'] is True and meta['closure_zip_preserved_untouched'] is True
        assert meta['counts']==ledger['counts']
        assert all(meta[k] is False for k in ('gate_source_artifact_members_added','gate_source_artifact_bytes_rechecked',
                    'drawing_content_reviewed','receipt_authorship_authenticated','professional_approval',
                    'submission_performed','impact_scope_completeness_verified'))
        exact_members=[{'name':name,'bytes':len(z.read(name)),'sha256':sha(z.read(name))}
                       for name in (*names,checklist_name,manifest_name)]
        assert meta['members']==exact_members[:-1]
    # One byte change in supplied ledger JSON, semantic JSON still unchanged.
    mismatched=await client.post('/api/v1/release-ledger/review-package',files=[*files[:-1],
                                  (keys[-1],(names[-1],ledger_raw+b'\n'))])
    assert mismatched.status_code==422 and 'reproducción exacta' in mismatched.json()['detail']
    assert mismatched.headers.get('content-type','').startswith('application/json')
    if use_proxy:assert mismatched.headers.get('cache-control')=='no-store'
    # Replay the actual archived ZIP alone. Do not supply current drawings or
    # reconstruct any archived member in the smoke client.
    replay_path='/api/v1/release-ledger/review-archive-replay'
    replay=ok(await client.post(replay_path,files={'archive':('original-review.zip',package.content,'application/zip')}))
    assert replay.headers['cache-control']=='no-store'
    proof_raw=replay.content;proof=replay.json()
    assert proof['schema']=='release-review-archive-replay/v1' and proof['status']=='review_archive_reproduced_pending'
    assert proof['exact_archive_bytes_reproduced'] is True
    assert proof['archive_sha256']==sha(package.content) and proof['archive_bytes']==len(package.content)
    assert proof['package_manifest_sha256']==meta['package_manifest_sha256']
    assert proof['ledger_manifest_sha256']==ledger['manifest_sha256']
    assert proof['members']==exact_members and proof['counts']==ledger['counts']
    assert proof['replay_sha256']==canonical_sha({k:v for k,v in proof.items() if k!='replay_sha256'})
    assert all(proof[k] is False for k in ('gate_originals_reread','current_project_revision_verified',
                     'authorship_authenticated','professional_approval','submission_performed'))
    # Inspect the exact emitted replay receipt bytes as a separate metadata-only
    # handoff; the inspector must not claim that it reopened the archived ZIP.
    inspection=ok(await client.post('/api/v1/receipt-inspect/inspect',
                                    files={'file':('replay.json',proof_raw,'application/json')})).json()
    assert inspection['kind']=='review_archive_replay' and inspection['declared_status']==proof['status']
    assert inspection['file_sha256']==sha(proof_raw) and inspection['bytes']==len(proof_raw)
    assert inspection['embedded_digest']=={'field':'replay_sha256','sha256':proof['replay_sha256']}
    assert 'no se recibió ni reabrió el ZIP' in inspection['scope']
    assert all(inspection[k] is False for k in ('source_artifact_bytes_reread','current_project_revision_verified',
                                                  'authorship_authenticated','professional_approval'))
    # Trailing bytes must fail exact archive reconstruction. A coherently
    # rehashed but falsely approved receipt must fail inspection too.
    bad_archive=await client.post(replay_path,files={'archive':('tampered.zip',package.content+b'\n','application/zip')})
    assert bad_archive.status_code==422 and bad_archive.headers.get('content-type','').startswith('application/json')
    claimed={**proof,'professional_approval':True}
    claimed['replay_sha256']=canonical_sha({k:v for k,v in claimed.items() if k!='replay_sha256'})
    bad_proof=await client.post('/api/v1/receipt-inspect/inspect',
                                files={'file':('forged.json',json.dumps(claimed,ensure_ascii=False).encode(),'application/json')})
    assert bad_proof.status_code==422 and bad_proof.headers.get('content-type','').startswith('application/json')
    if use_proxy:
        for response in (bad_archive,bad_proof):assert response.headers.get('cache-control')=='no-store'
    # Explicit received-only human declarations from the exact archived
    # seven-member review ZIP. No current original drawings or project mutation.
    declaration_template_path='/api/v1/release-ledger/document-review-template'
    declaration_build_path='/api/v1/release-ledger/document-review-build'
    archive_file=('archive',('original-review.zip',package.content,'application/zip'))
    declaration_template_response=ok(await client.post(declaration_template_path,files=[archive_file]))
    assert declaration_template_response.headers['cache-control']=='no-store'
    declared=declaration_template_response.json()
    assert declared['schema']=='document-review-declarations/v1'
    assert declared['baseline']=={'ledger_file_sha256':sha(ledger_raw),
             'ledger_manifest_sha256':ledger['manifest_sha256'],'ledger_source_bindings':ledger['source_bindings'],
             'review_archive':{'archive_sha256':sha(package.content),'archive_bytes':len(package.content),
                               'package_manifest_sha256':meta['package_manifest_sha256']}}
    assert len(declared['rows'])==2 and all(r['source_locators'] and r['affected_changes'] for r in declared['rows'])
    assert all(not any(r[k] for k in ('reviewer_declared','date_declared','decision','note','evidence_ref_declared','evidence_locators_declared')) for r in declared['rows'])
    for index,row in enumerate(declared['rows']):
        row.update(reviewer_declared='Operador DEMO sintético',date_declared='2026-12-29',
                   decision='reviewed_content_declared' if index==0 else 'pending',
                   note='Declaración sintética; no aprobación profesional.',
                   evidence_ref_declared='Cuaderno de prueba DEMO, fila '+str(index+1),
                   evidence_locators_declared=row['source_locators'][:1])
    # Deliberately use the exact submitted bytes, not a normalized reserialization
    # when checking the declaration-file binding in the returned receipt.
    declaration_raw=json.dumps(declared,ensure_ascii=False,indent=2).encode('utf-8')+b'\n'
    declaration_receipt_response=ok(await client.post(declaration_build_path,files=[archive_file,
                    ('declarations',('submitted.json',declaration_raw,'application/json'))]))
    assert declaration_receipt_response.headers['cache-control']=='no-store'
    declaration_receipt_raw=declaration_receipt_response.content
    declaration_receipt=declaration_receipt_response.json()
    assert declaration_receipt['schema']=='document-review-declaration-receipt/v1'
    assert declaration_receipt['status']=='received_only_human_declarations'
    assert declaration_receipt['baseline']==declared['baseline']
    assert declaration_receipt['declaration_file_sha256']==sha(declaration_raw)
    assert declaration_receipt['counts']=={'reviewed_content_declared':1,'pending':1}
    assert declaration_receipt['rows']==sorted(declared['rows'],key=lambda r:r['row_id'])
    assert declaration_receipt['ledger_exactly_reproduced'] is True
    assert all(declaration_receipt[k] is False for k in ('gate_original_source_bytes_reread','drawing_content_independently_verified',
                    'reviewer_identity_authenticated','professional_approval','submission_performed','project_review_status_changed','impact_scope_complete_verified'))
    assert declaration_receipt['receipt_sha256']==canonical_sha({k:v for k,v in declaration_receipt.items() if k!='receipt_sha256'})
    # Independently replay via the pure core with the same exact archive and
    # submitted JSON bytes on the test host; compare actual HTTP receipt bytes.
    sys.path.insert(0,str(ROOT/'backend'))
    from app.core.document_review_declarations import archive_build,canonical
    assert declaration_receipt_raw==canonical(archive_build(package.content,declaration_raw))
    # A false approval decision or stale archived binding cannot promote a row.
    false_declaration=json.loads(declaration_raw)
    false_declaration['rows'][0]['decision']='approved'
    false_result=await client.post(declaration_build_path,files=[archive_file,
                     ('declarations',('false.json',json.dumps(false_declaration).encode(),'application/json'))])
    assert false_result.status_code==422 and false_result.headers.get('content-type','').startswith('application/json')
    stale_declaration=json.loads(declaration_raw)
    stale_declaration['baseline']['review_archive']['archive_sha256']='0'*64
    stale_result=await client.post(declaration_build_path,files=[archive_file,
                     ('declarations',('stale.json',json.dumps(stale_declaration).encode(),'application/json'))])
    assert stale_result.status_code==422 and stale_result.headers.get('content-type','').startswith('application/json')
    if use_proxy:
        for response in (false_result,stale_result):assert response.headers.get('cache-control')=='no-store'
    return {'document_review_declarations':{'rows':2,'status':declaration_receipt['status'],
                'submitted_json_sha256':sha(declaration_raw),'exact_receipt_sha256':sha(declaration_receipt_raw),
                'core_replay_byte_exact':True,'false_promotion_blocked':422,'stale_archive_binding_blocked':422,
                'current_originals_approval_or_project_status_verified':False},
            'raw_members_exact':5,'generated_members_verified':2,'checklist_rows_unreviewed':len(rows),
            'approval_inferred':False,'mismatched_receipt_blocked':422,
            'archive_replay':{'exact_members':len(exact_members),'archive_sha256':proof['archive_sha256'],
                              'replay_receipt_sha256':inspection['file_sha256'],'status':proof['status'],
                              'tampered_archive_blocked':422,'forged_approval_blocked':422,
                              'current_originals_or_approval_verified':False}}



def assert_private_response(response,use_proxy):
    assert response.status_code==200,response.text
    if use_proxy:
        assert response.headers.get('cache-control')=='no-store'
        assert response.headers.get('x-content-type-options')=='nosniff'
        assert 'access-control-allow-origin' not in response.headers
        assert 'set-cookie' not in response.headers and 'location' not in response.headers
    return response


async def native_mapping_candidate_workflow(client,use_proxy,cfg,docs,expected_preview):
    # Exact same bundled sources and independently authored declarations used
    # by the preceding ordinary mixed closure preview. Candidates are proposals;
    # native DXF stays explicitly mapped, not inferred by this XLSX/CSV/DOCX tool.
    path='/api/v1/office-format-triage/mapping-candidates'
    def ok(response):return assert_private_response(response,use_proxy)
    proposed={}
    scanned=[]
    csv_probe=None
    for _,(name,blob,mime) in docs:
        mapping=cfg['mappings'][name]
        if mapping['role']=='native_dxf':
            proposed[name]=mapping
            continue
        locator={k:v for k,v in mapping.items() if k in ('delimiter','worksheet','header_row','table_index')}
        request={'schema':'office-mapping-candidate-request/v1','source_sha256':sha(blob),
                 'role':mapping['role'],'locator':locator,'contract':cfg['contract'],'aliases':mapping['aliases'],
                 'units':{field:{k:v for k,v in spec.items() if k!='value_column'} for field,spec in mapping['fields'].items()}}
        response=ok(await client.post(path,files={'source':(name,blob,mime)},data={'selection':json.dumps(request)}))
        assert response.headers['cache-control']=='no-store'
        report=response.json()
        assert report['schema']=='office-mapping-candidates/v1' and report['status']=='unique_literal_candidate_review_required'
        assert report['filename']==name and report['source_sha256']==sha(blob) and report['source_bytes']==len(blob)
        assert report['request_sha256']==canonical_sha(request) and report['contract_sha256']==canonical_sha(cfg['contract'])
        assert report['report_sha256']==canonical_sha({k:v for k,v in report.items() if k!='report_sha256'})
        assert report['read_only'] is True and all(report[k] is False for k in ('authority_inferred','writeability_inferred','mapping_applied'))
        candidate=report['candidate']
        assert candidate=={'id_column':mapping['id_column'],'fields':mapping['fields'],'aliases':mapping['aliases'],'matched_changes':1}
        proposed[name]={**locator,'role':mapping['role'],**{k:v for k,v in candidate.items() if k!='matched_changes'}}
        scanned.append(report['role'])
        if name.lower().endswith('.csv'):csv_probe=(name,blob,mime,request)
    assert set(scanned)=={'schedule','boq','spec_register'} and proposed==cfg['mappings'] and csv_probe is not None
    # Explicit use of the complete proposed mappings only for an ordinary
    # preview; this backend independently validates exact sources/contract.
    independent=ok(await client.post('/api/v1/release-closure/preview',files=docs,
                         data={'contract':json.dumps(cfg['contract']),'mappings':json.dumps(proposed)})).json()
    assert independent==expected_preview and not independent['blockers'] and len(independent['proposals'])==4

    # Same filename with one duplicate original CSV data row. Stale exact SHA
    # rejects first; even when accurately rehashed, ambiguity must abstain.
    name,blob,mime,request=csv_probe
    duplicate=blob.rstrip(b'\r\n')+b'\n'+blob.splitlines()[1]+b'\n'
    stale=await client.post(path,files={'source':(name,duplicate,mime)},data={'selection':json.dumps(request)})
    assert stale.status_code==422 and stale.headers.get('content-type','').startswith('application/json')
    if use_proxy:assert stale.headers.get('cache-control')=='no-store'
    rehashed={**request,'source_sha256':sha(duplicate)}
    ambiguous=ok(await client.post(path,files={'source':(name,duplicate,mime)},data={'selection':json.dumps(rehashed)})).json()
    assert ambiguous['status']=='review_required' and ambiguous['candidate'] is None
    assert ambiguous['source_sha256']==sha(duplicate) and ambiguous['mapping_applied'] is False
    return {'supported_roles':sorted(scanned),'exact_preview_proposals':len(independent['proposals']),
            'ordinary_preview_identical':True,'preview_sha256':independent['preview_sha256'],
            'duplicate_id_abstained':True,'stale_source_blocked':422,'mapping_auto_applied':False}


async def manual_literal_workflow(client,use_proxy,source_name,source,proof,proof_raw):
    """Exact selected-coordinate manual fallback, original and independently supplied revision."""
    def ok(response):return assert_private_response(response,use_proxy)
    instruction_path='/api/v1/office-format-triage/manual-instruction'
    observation_path='/api/v1/office-format-triage/manual-observation'
    src=('source',(source_name,source,'text/csv'))
    # Explicit independent operator declaration; no file is edited by this API.
    change={'approved_declared':True,'approved_by_declared':'SYNTH-PILOT-OPERATOR',
            'approval_reference_declared':'SYNTH-LOCAL-42','canonical_id':'FX-01','local_id':'FX-01',
            'field':'modelo','value_label':'Modelo','unit_binding':{'unit_label':'Unidad'},
            'unit':'texto','old':'MX-A','new':'MX-B'}
    change_raw=json.dumps(change,ensure_ascii=False,indent=2).encode('utf-8')+b'\n'
    instruction_response=ok(await client.post(instruction_path,files=[
        src,('proof',('literal-provenance.json',proof_raw,'application/json')),
        ('change',('declared-change.json',change_raw,'application/json'))]))
    assert instruction_response.headers['cache-control']=='no-store'
    transport=instruction_response.json();plan=transport['instruction']
    assert transport['schema']=='manual-literal-instruction-transport/v1'
    assert transport['proof_file_sha256']==sha(proof_raw) and transport['change_file_sha256']==sha(change_raw)
    assert transport['transport_sha256']==canonical_sha({k:v for k,v in transport.items() if k!='transport_sha256'})
    assert plan['status']=='manual_edit_instruction_review_required' and plan['source_sha256']==sha(source)
    assert plan['old_provenance_sha256']==proof['report_sha256'] and plan['old_derived_csv_sha256']==proof['derived_csv_sha256']
    assert plan['selection']==proof['selection'] and plan['change']==change
    assert plan['target']['source_row']==2 and plan['target']['source_coordinate']=='R2C2'
    assert plan['target']['old_value_sha256']==sha(b'MX-A') and plan['target']['new_value_sha256']==sha(b'MX-B')
    assert plan['selected_cells']==6 and plan['selected_controls']==5 and plan['unit_evidence']=='selected_literal_unit_checked'
    assert plan['instruction_sha256']==canonical_sha({k:v for k,v in plan.items() if k!='instruction_sha256'})
    assert all(plan[k] is False for k in ('source_modified','native_writeback_performed','professional_approval_authenticated','whole_source_fidelity_verified'))

    sys.path.insert(0,str(ROOT/'backend'))
    from app.core.manual_literal_operator import instruction as core_instruction,observation as core_observation
    from app.core.office_literal_reverify import canonical
    # JSONResponse preserves the core report's ordering, compact exact UTF-8.
    wire=lambda value:json.dumps(value,ensure_ascii=False,allow_nan=False,separators=(',',':')).encode('utf-8')
    assert instruction_response.content==wire(core_instruction(source_name,source,proof_raw,change_raw))
    plan_raw=canonical(plan)
    # Independently supplied synthetic revision: only MX-B replaces MX-A in
    # the selected scope. Quantity outside the selected columns is deliberately
    # changed too (1→9); we must never claim full-file fidelity.
    revised_name='demo-presupuesto-revisado.csv'
    revised=b'ID;Modelo;Unidad;Cantidad\nFX-01;MX-B;texto;2\nFX-02;MX-A;texto;9\n'
    def observation_files(raw_revision,raw_plan=plan_raw):
        return [src,('revised',(revised_name,raw_revision,'text/csv')),
                ('instruction',('instruction.json',raw_plan,'application/json'))]
    response=ok(await client.post(observation_path,files=observation_files(revised)))
    assert response.headers['cache-control']=='no-store'
    observation_transport=response.json();observation=observation_transport['observation']
    assert observation_transport['schema']=='manual-literal-observation-transport/v1'
    assert observation_transport['instruction_file_sha256']==sha(plan_raw)
    assert observation_transport['original_source_bytes']==len(source) and observation_transport['current_source_bytes']==len(revised)
    assert observation_transport['transport_sha256']==canonical_sha({k:v for k,v in observation_transport.items() if k!='transport_sha256'})
    assert observation['status']=='selected_manual_change_observed_review_required'
    assert observation['original_source_sha256']==sha(source) and observation['current_source_sha256']==sha(revised)
    assert observation['instruction_sha256']==plan['instruction_sha256'] and observation['target']==plan['target']
    assert observation['selected_target_changes_observed']==1 and observation['selected_controls_exactly_unchanged']==5
    assert observation['observation_sha256']==canonical_sha({k:v for k,v in observation.items() if k!='observation_sha256'})
    assert all(observation[k] is False for k in ('source_modified','native_writeback_performed','professional_approval_authenticated','whole_source_fidelity_verified'))
    assert response.content==wire(core_observation(source_name,source,revised_name,revised,plan_raw))
    # Unchanged target, changed selected control, and a coherently rehashed
    # false professional approval in the instruction must all fail closed.
    forged={**plan,'professional_approval_authenticated':True}
    forged['instruction_sha256']=canonical_sha({k:v for k,v in forged.items() if k!='instruction_sha256'})
    cases=[('unchanged',source,plan_raw),('wrong_selected_control',revised.replace(b'FX-02;MX-A;',b'FX-02;OTHER;'),plan_raw),
           ('forged_approval',revised,canonical(forged))]
    failures={}
    for case,raw_revision,raw_plan in cases:
        bad=await client.post(observation_path,files=observation_files(raw_revision,raw_plan))
        assert bad.status_code==422 and bad.headers.get('content-type','').startswith('application/json'),(case,bad.status_code)
        if use_proxy:assert bad.headers.get('cache-control')=='no-store'
        failures[case]=bad.status_code
    return {'target_coordinate':'R2C2','selected_target_changes':1,'selected_controls_unchanged':5,
            'instruction_raw_sha256':sha(instruction_response.content),'submitted_plan_sha256':sha(plan_raw),
            'observation_raw_sha256':sha(response.content),'core_replay_byte_exact':True,
            'outside_scope_deliberately_changed':True,'native_modified_or_full_fidelity_verified':False,'blocked':failures}


async def newer_workflow(client,use_proxy,asset,cfg,docs,closure_zip,expected_preview):
    # Exact profile candidate from the actual previously exported ZIP; apply
    # its structure against the bundled original roles, not inherited approval.
    def ok(response):return assert_private_response(response,use_proxy)
    candidate=ok(await client.post('/api/v1/office-mapping-profile/candidate',
                         files={'closure':('smoke-closure.zip',closure_zip,'application/zip')})).json()
    assert candidate['status']=='profile_candidate_available'
    profile=candidate['profile'];profile_raw=json.dumps(profile,ensure_ascii=False).encode()
    assert b'approved_by' not in profile_raw and b'approval_ref' not in profile_raw
    selection={m['role']:{'file':name,'aliases':m['aliases']} for name,m in cfg['mappings'].items()}
    applied=ok(await client.post('/api/v1/office-mapping-profile/apply',
                 files=[('profile',('profile.json',profile_raw,'application/json')),*docs],
                 data={'selection':json.dumps(selection)})).json()
    assert applied['status']=='mapping_proposal_requires_new_approved_contract'
    assert applied['mappings']==cfg['mappings'] and applied['new_contract_required'] is True
    assert applied['approval_inherited'] is False and applied['proposal_only'] is True

    native_candidates=await native_mapping_candidate_workflow(client,use_proxy,cfg,docs,expected_preview)

    source_name='demo-presupuesto.csv';source=await asset(source_name)
    src=('source',(source_name,source,'text/csv'))
    triage=ok(await client.post('/api/v1/office-format-triage/inspect',files=[src],
                              data={'selection':json.dumps({'locator':{'delimiter':';'}})})).json()
    assert triage['schema']=='office-format-triage/v1' and triage['source_sha256']==sha(source)
    assert triage['read_only'] is True and triage['source_modified'] is False and triage['approval_inferred'] is False
    selection={'delimiter':';','row_ranges':[[2,3]],'columns':[
        {'column':'A','label':'ID','kind':'id'},{'column':'B','label':'Modelo','kind':'literal'},
        {'column':'C','label':'Unidad','kind':'unit'}]}
    derivative=ok(await client.post('/api/v1/office-format-triage/derive',files=[src],
                                  data={'selection':json.dumps(selection)})).json()
    derived_csv=derivative['csv_utf8'].encode('utf-8');proof=derivative['evidence']
    assert derived_csv==b'ID,Modelo,Unidad\nFX-01,MX-A,texto\nFX-02,MX-A,texto\n'
    assert proof['source_sha256']==sha(source) and proof['derived_csv_sha256']==sha(derived_csv) and proof['selected_cells']==6
    assert proof['source_modified'] is False and proof['derived_register_approved'] is False
    proof_raw=json.dumps(proof,ensure_ascii=False).encode()
    # Valid JSON whitespace up to the proof's 2 MiB individual cap makes
    # aggregate multipart >2 MiB: proves the 5 MiB more-specific replay
    # ingress actually admits a legitimate request, not the triage 2 MiB cap.
    assert len(proof_raw)<2*MIB
    padded_proof=proof_raw+b' '*(2*MIB-len(proof_raw))
    replay=ok(await client.post('/api/v1/office-format-triage/reverify',
                               files=[src,('derivative',('derived.csv',derived_csv,'text/csv')),
                                      ('proof',('proof.json',padded_proof,'application/json'))])).json()
    assert replay['reverified'] is True and replay['uploaded_proof_bytes_sha256']==sha(padded_proof)
    assert replay['verified_counts']=={'selected_rows':2,'selected_columns':3,'selected_cells':6}
    assert replay['professional_approval_inferred'] is False and replay['native_writeback_performed'] is False
    manual=await manual_literal_workflow(client,use_proxy,source_name,source,proof,proof_raw)

    # Verify the strict gate then replay the exact returned receipt bytes with
    # original bundled PDF/DXF and register. No generated or substituted source.
    gate_config=json.loads(await asset('gate-config.json',RETAIL))
    register=await asset('sheet-register.csv',RETAIL)
    bindings=await asset('sheet-bindings.csv',RETAIL)
    gate_files=[('files',(name,await asset(name,RETAIL),'application/octet-stream'))
                for name in ('local-017-planos.pdf','local-017-planos.dxf')]
    reg=('register',('sheet-register.csv',register,'text/csv'))
    gate=ok(await client.post('/api/v1/issue-gate/verify',
                 files=[reg,('bindings',('sheet-bindings.csv',bindings,'text/csv')),*gate_files],
                 data={'config':json.dumps(gate_config)}))
    gate_raw=gate.content;gate_report=gate.json()
    assert gate_report['status']=='document_metadata_verified' and gate_report['pdf_identity_policy']=='strict-native-literal/v2'
    gate_replay=ok(await client.post('/api/v1/issue-gate/reverify',
                          files=[('receipt',('gate.json',gate_raw,'application/json')),reg,*gate_files])).json()
    assert gate_replay['status']=='strict_gate_report_reproduced' and gate_replay['report_semantically_reproduced'] is True
    assert gate_replay['pdf_identity_policy']=='strict-native-literal/v2' and gate_replay['professional_approval'] is False
    bound=gate_replay['source_bindings']
    assert bound['receipt_file_sha256']==sha(gate_raw)
    assert bound['gate_report_sha256']==bound['replayed_report_sha256']==gate_report['report_sha256']
    assert bound['register_sha256']==sha(register) and bound['bindings_sha256']==sha(bindings)
    assert {x['filename']:x['sha256'] for x in gate_replay['input_files']}=={f[1][0]:sha(f[1][1]) for f in gate_files}
    review=await review_package_workflow(client,use_proxy,asset,gate_raw,register)
    return {'review_package':review,'native_mapping_candidates':native_candidates,'manual_literal':manual,'profile_roles_reused':len(applied['mappings']),
            'literal_derivative_cells_replayed':replay['verified_counts']['selected_cells'],
            'literal_replay_proof_bytes':len(padded_proof),'gate_originals_replayed':len(gate_replay['input_files']),
            'strict_gate_and_approval_boundary':True}


async def await_loopback_ready(client, seconds=20):
    """Allow bounded host port publication readiness, not skipped HTTP checks."""
    deadline=time.monotonic()+seconds
    last='no attempt'
    while True:
        remaining=deadline-time.monotonic()
        if remaining<=0:
            raise RuntimeError(f'Host loopback health not ready at {LOOPBACK} after {seconds}s ({last}).')
        try:
            r=await asyncio.wait_for(client.get('/health',timeout=min(2,remaining)),timeout=min(2,remaining))
            if r.status_code==200 and r.json().get('status')=='healthy':
                return r
            last=f'HTTP {r.status_code} without healthy status'
        except (httpx.TransportError,asyncio.TimeoutError,ValueError,AttributeError) as exc:
            last=type(exc).__name__
        await asyncio.sleep(min(.5,max(0,deadline-time.monotonic())))


async def smoke(use_proxy=False):
    if use_proxy:
        client=httpx.AsyncClient(base_url=LOOPBACK,trust_env=False,timeout=30,follow_redirects=False)
    else:
        sys.path.insert(0,str(ROOT/'backend'))
        from main import app
        client=httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url='http://asgi-local-pilot',trust_env=False,timeout=30)
    async with client:
        health=await await_loopback_ready(client) if use_proxy else await client.get('/health')
        assert health.status_code==200 and health.json()['status']=='healthy'
        private_paths=[('GET','/api/v1/server-workspaces'),('GET','/api/v1/server-workspaces/pilot'),
                       ('PUT','/api/v1/server-workspaces/pilot'),('GET','/api/v1/server-workspaces/pilot/export'),
                       ('GET','/api/v2/server-workspaces'),('GET','/api/v2/server-workspaces/pilot'),
                       ('PUT','/api/v2/server-workspaces/pilot'),('GET','/api/v2/server-workspaces/pilot/export'),
                       ('GET','/api/v1/large-ifc'),('GET','/api/v1/large-ifc/jobs/placeholder'),
                       ('GET','/api/v1/large-ifc/jobs/placeholder/result'),('POST','/api/v1/large-ifc/inspect'),
                       ('POST','/api/v1/large-ifc/delta-preview'),('POST','/api/v1/large-ifc/specialty/storeys-with-spaces'),
                       ('POST','/api/v1/large-ifc/specialty/generate'),('POST','/api/v1/large-ifc/jobs/inspect')]
        for method,path in private_paths:
            remote=await client.request(method,path,headers={'Authorization':'Bearer SYNTHETIC_TEST_ONLY','Cookie':'pilot_test=synthetic'})
            assert remote.status_code==404,(path,remote.status_code)
            if use_proxy:assert remote.headers.get('cache-control')=='no-store' and 'location' not in remote.headers
        if use_proxy:
            home=await client.get('/');deep=await client.get('/proyectos')
            assert home.status_code==deep.status_code==200 and home.content==deep.content
            assert home.headers.get('content-security-policy') and home.headers.get('cache-control')=='no-store'
            assert (await client.get('/health',headers={'Host':'not-local.invalid:8080'})).status_code==403
            assert (await client.get('/health',headers={'Origin':'https://not-local.invalid'})).status_code==403
            assert (await client.get('/health',headers={'Sec-Fetch-Site':'cross-site'})).status_code==403
            assert 'access-control-allow-origin' not in (await client.get('/health',headers={'Origin':LOOPBACK})).headers
            forwarded=await client.get('/health',headers={'Forwarded':'host=invalid.example;proto=https',
                    'X-Forwarded-For':'192.0.2.1','X-Forwarded-Host':'invalid.example','X-Forwarded-Proto':'https'})
            assert_private_response(forwarded,use_proxy)
        oversizes={}
        for path,mib in LIMIT_PROBES.items():
            if use_proxy:
                oversizes[path]=proxy_declared_oversize(path,mib)
            else:
                r=await client.post(path,headers={'Content-Length':str(mib*MIB+1),'Content-Type':'multipart/form-data; boundary=pilot'},content=b'')
                assert r.status_code==413,(path,r.text)
                oversizes[path]=r.status_code
        async def asset(name,folder=DEMO):
            expected=(PUBLIC/folder.strip('/')/name).read_bytes()
            if use_proxy:
                r=await client.get(folder+name);assert_private_response(r,use_proxy)
                assert r.content==expected,(folder,name)
                return r.content
            return expected
        training=runpy.run_path(str(ROOT/'scripts/check_native_training_downloads.py'))
        training_report=training['verify_directory'](PUBLIC)
        for name in training['NAMES']:
            raw=await asset(name,'/'+training['RELATIVE'].as_posix()+'/')
            training['verify'](name,raw)
        starter=runpy.run_path(str(ROOT/'scripts/check_neutral_stationery_download.py'))
        starter_report=starter['verify_directory'](PUBLIC)
        starter_raw=await asset(starter['NAME'],'/'+starter['RELATIVE'].as_posix()+'/')
        assert starter['verify'](starter_raw)==starter_report
        cfg=json.loads(await asset('configuration.json'))
        for change in cfg['contract']['changes']:change['required_roles'].append('native_dxf')
        cfg['mappings']['demo-equipos.dxf']={'role':'native_dxf','layout':'Model','block':'DEMO_EQUIPMENT','id_tag':'ID','aliases':{},
            'fields':{c['field']:{'attribute_tag':'MODEL','unit_tag':'UNIT'} for c in cfg['contract']['changes']}}
        docs=[('files',(name,await asset(name),'application/octet-stream')) for name in cfg['mappings']]
        form={'contract':json.dumps(cfg['contract']),'mappings':json.dumps(cfg['mappings'])}
        preview=await client.post('/api/v1/release-closure/preview',files=docs,data=form)
        assert preview.status_code==200,preview.text
        result=preview.json();assert not result['blockers'] and len(result['proposals'])==4,result
        approval={'preview_sha256':result['preview_sha256'],'approved_proposal_ids':[p['proposal_id'] for p in result['proposals']]}
        exported=await client.post('/api/v1/release-closure/export',files=docs,data={**form,'confirmation':json.dumps(approval)})
        assert exported.status_code==200,exported.text
        with zipfile.ZipFile(io.BytesIO(exported.content)) as z:
            evidence=json.loads(z.read('closure-evidence.json'))
            for name,entry in evidence['outputs'].items():assert hashlib.sha256(z.read('copies/'+name)).hexdigest()==entry['sha256']
            assert not evidence['verification']['blockers'] and not evidence['verification']['proposals']
        newer=await newer_workflow(client,use_proxy,asset,cfg,docs,exported.content,result)
        assert (await client.get('/health')).status_code==200
        boundaries={}
        # Final boundary probe closes a header-only request before the full
        # body arrives; do not race it against further workflow operations.
        for path in ('/api/v1/release-ledger/document-review-template','/api/v1/release-ledger/document-review-build',
                     '/api/v1/release-ledger/review-archive-replay','/api/v1/release-ledger/review-package','/api/v1/release-ledger/build',
                     '/api/v1/office-format-triage/mapping-candidates',
                     '/api/v1/office-format-triage/manual-instruction','/api/v1/office-format-triage/manual-observation',
                     '/api/v1/plan-compiler/order/import-preview','/api/v1/plan-compiler/order/import-export'):
            mib=LIMIT_PROBES[path]
            if use_proxy:boundaries[path]=proxy_accepts_declared_boundary(path,mib)
            else:
                at_cap=await client.post(path,headers={'Content-Length':str(mib*MIB),
                          'Content-Type':'multipart/form-data; boundary=pilot'},content=b'')
                assert at_cap.status_code in (400,422),(path,at_cap.status_code,at_cap.text)
                boundaries[path]=at_cap.status_code
        return {'native_training_downloads':training_report,'neutral_stationery_download':starter_report,'mode':'actual loopback proxy' if use_proxy else 'in-process ASGI; no Docker/proxy',
                'health':health.status_code,'workspace_disabled':404,'private_routes_blocked':len(private_paths),
                'native_declared_oversize':oversizes['/api/v1/plan-compiler/native-reissue/preview'],
                'declared_oversize_checks':len(oversizes),
                'candidate_at_cap_header_check':boundaries.pop('/api/v1/office-format-triage/mapping-candidates'),
                'ledger_at_cap_header_checks':boundaries,'newer_workflow':newer,
                'synthetic_csv_xlsx_docx_dxf_verified_outputs':len(evidence['outputs']),'exact_verified_proposals':len(result['proposals'])}


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--compose',action='store_true',help='Explicitly test already-running loopback pilot; never launches it.');p.add_argument('--check-build',action='store_true')
    a=p.parse_args();report=asyncio.run(smoke(a.compose))
    if a.check_build:report['spa_build']=built_spa()
    print(json.dumps(report,indent=2))
