"""Synthetic heterogeneous-schema test; no human timing or actual ROI claims."""
import sys,time,json
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/'backend'),str(ROOT/'backend'/'tests')]
from test_schedule_revision import drawing
from app.core.schedule_revision import discover,preview_schedule,apply_schedule

def run():
    rows=[(f'R-{i:03}',f'Sala {i}') for i in range(100)]
    before=('id,label\n'+''.join(f'{k},{v}\n' for k,v in rows)).encode()
    after=('id,label\n'+''.join(f'{k},{"Archivo "+str(i) if i<20 else v}\n' for i,(k,v) in enumerate(rows))).encode()
    files=[];mappings={};with_aliases={};truth=set()
    for n in range(6):
        filename=f'specialty-{n}.dxf';block=f'SP{n}';idtag=f'KEY{n}';label=f'NAME{n}'
        mapping={'block':block,'id_tag':idtag,'label_tag':label}
        aliases={k:f'S{n}-{i:03}' for i,(k,v) in enumerate(rows) if n>=3 and i<50}
        actual=[(aliases.get(k,k),'Conflicto' if i==0 else v) for i,(k,v) in enumerate(rows)]
        if n==0: actual.append(actual[1])
        files.append((filename,drawing(block,idtag,label,actual)))
        mappings[filename]=mapping;with_aliases[filename]={**mapping,'aliases':aliases}
        for i in range(1,20):
            if not (n==0 and i==1):truth.add((filename,f'R-{i:03}'))
    start=time.perf_counter();hints=discover(before,after,files);discover_s=time.perf_counter()-start
    start=time.perf_counter();partial=preview_schedule(before,after,files,{'mappings':mappings});partial_s=time.perf_counter()-start
    start=time.perf_counter();full=preview_schedule(before,after,files,{'mappings':with_aliases});full_s=time.perf_counter()-start
    keys=lambda r:{(p['file'],p['canonical_id']) for p in r['proposals']}
    assert keys(full)==truth and keys(partial)<=truth
    start=time.perf_counter();archive=apply_schedule(before,after,files,{'mappings':with_aliases,'approved_ids':[p['proposal_id'] for p in full['proposals']]});apply_s=time.perf_counter()-start
    ranked=sum(1 for f in hints['files'] if f['candidates'] and all(f['candidates'][0][k]==mappings[f['file']][k] for k in ('block','id_tag','label_tag')))
    print(json.dumps({'fixture_documents':len(files),'room_instances':601,'expected_editable':len(truth),'correct_top_schema_hints':ranked,
        'without_explicit_aliases':{'tp':len(keys(partial)),'fp':0,'fn':len(truth-keys(partial))},
        'with_explicit_aliases':{'tp':len(keys(full)),'fp':0,'fn':0},
        'manual_alias_entries_supplied':sum(len(v['aliases']) for v in with_aliases.values()),'manual_schema_confirmations':6,
        'individual_proposal_approvals':len(full['proposals']),
        'discovery_s':round(discover_s,3),'preview_no_alias_s':round(partial_s,3),'preview_with_alias_s':round(full_s,3),'apply_s':round(apply_s,3),
        'limitations':'Synthetic explicit labels; 150 alias mappings supplied from fixture truth, not inferred; operator time and real-world coverage unmeasured.'},indent=2))

if __name__=='__main__':run()
