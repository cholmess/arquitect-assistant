"""Offline adversarial v2 replay; never mount or persist v2 state."""
import copy
import hashlib
import json
from pathlib import Path
import pytest

from app.core.server_workspace import WorkspaceInputError,canonical_json
from app.core.workspace_snapshot_schema import dossier_at_history,validate_workspace_snapshot
from app.core import workspace_extensions_v2 as v2

FIXTURE=Path(__file__).parent/'fixtures/workspace_extensions_v2.json'

def fixture():
    return json.loads(FIXTURE.read_bytes())

def envelope():
    return json.loads(fixture()['portableJson'])

def body():
    return {k:v for k,v in envelope().items() if k!='sha256'}

def digest(value):
    return hashlib.sha256(canonical_json(value)).hexdigest()

def raw(b):
    return canonical_json({**b,'sha256':digest(b)})

def rechain(entry):
    prior=None
    for index,e in enumerate(entry['events']):
        e['seq']=index+1;e['previousEventSha256']=prior
        e['eventSha256']=digest({k:v for k,v in e.items() if k!='eventSha256'})
        prior=e['eventSha256']
    entry['headSha256']=prior


def test_js_fixture_exact_cross_runtime_history_derived_and_graph_fingerprints():
    f=fixture()
    result=v2.import_workspace_v2(f['portableJson'].encode(),enabled=True)
    assert canonical_json(result['derived'])==canonical_json(f['derived'])
    projects={d['project']['id']:d for d in result['body']['workspace']['projects']}
    for check in f['historyChecks']:
        d=dossier_at_history(projects[check['projectId']],check['seq'])
        assert digest({'schema':'project-dossier/v1','dossier':d})==check['sha256']
    for d,expected in zip(result['derived'],f['readiness']):
        rows=v2._graph_rows(d['graph'],projects[d['project']['id']])
        for row in expected['graphRows']:
            actual=rows[row['id']]
            assert actual['ready']==row['ready'] and actual['fingerprint']==row['fingerprint']
            assert sorted(actual['rootBlockers'])==row['rootBlockers']
        assert d['milestoneFreshness']==expected['milestoneFreshness']
    assert result['derived'][1]['graph']['confirmations']==[] # old confirmations never promoted
    # v1 endpoint's existing validator cannot accept the v2 body.
    with pytest.raises(WorkspaceInputError):validate_workspace_snapshot(result['body'])


def test_opt_in_canonical_and_duplicate_json_fail_closed():
    e=envelope();valid=fixture()['portableJson'].encode()
    for malformed in (json.dumps(e).encode(),valid.replace(b'"schema":',b'"schema":"bad","schema":',1),
                      valid.replace(b'"sha256":"',b'"__proto__":{},"sha256":"',1)):
        with pytest.raises(WorkspaceInputError):v2.import_workspace_v2(malformed,enabled=True)
    with pytest.raises(WorkspaceInputError):v2.import_workspace_v2(valid)
    with pytest.raises(WorkspaceInputError):v2.import_workspace_v2(valid+b' '*v2.MAX_V2_BYTES,enabled=True)


@pytest.mark.parametrize('mutation',['anchor','head','orphan','duplicate','identity','cycle','graph_unknown',
                                     'graph_confirm_early','witness_missing','witness_future','legacy_unknown',
                                     'milestone_unknown','implicit_discard','data_uri','reserved_milestone'])
def test_rehashed_semantic_forgery_rejected(mutation):
    b=body();entry=b['extensions'][0];legacy=b['extensions'][1]
    if mutation=='anchor':entry['events'][0]['dossierHistorySha256']='0'*64
    elif mutation=='head':
        entry['headSha256']='0'*64
        with pytest.raises(WorkspaceInputError):v2.import_workspace_v2(raw(b),enabled=True)
        return
    elif mutation=='orphan':entry['project']['id']='unknown-project'
    elif mutation=='duplicate':b['extensions'].append(copy.deepcopy(entry))
    elif mutation=='identity':entry['project']['createdAt']='2027-01-01T00:00:00.000Z'
    elif mutation=='cycle':
        event=copy.deepcopy(entry['events'][0])
        event['payload']={'downstream':'scope','prerequisite':'register'}
        entry['events'].insert(1,event)
    elif mutation=='graph_unknown':entry['events'][0]['payload']['prerequisite']='unknown-item'
    elif mutation=='graph_confirm_early':
        d=b['workspace']['projects'][0]
        for e in entry['events'][:2]:
            e['dossierSeq']=1;e['dossierHistorySha256']=digest(d['history'][:1])
    elif mutation=='witness_missing':legacy['events'][1]['payload']['witnesses']=[]
    elif mutation=='witness_future':legacy['events'][1]['payload']['witnesses'][0]['initialSeq']=999
    elif mutation=='legacy_unknown':
        graph=legacy['events'][0]['payload']['legacyGraph'];graph['edges'][0]['prerequisite']='unknown-item'
    elif mutation=='milestone_unknown':entry['events'][2]['payload']['itemIds']=['unknown-item']
    elif mutation=='implicit_discard':
        event=copy.deepcopy(entry['events'][0]);event['kind']='graph_discard';event['payload']={'itemId':'unknown-item'}
        entry['events'].insert(1,event)
    elif mutation=='data_uri':entry['events'][0]['note']='édata:text/plain,hidden'
    elif mutation=='reserved_milestone':entry['events'][2]['payload']['id']='constructor'
    for ext in b['extensions']:rechain(ext)
    with pytest.raises(WorkspaceInputError):v2.import_workspace_v2(raw(b),enabled=True)


def test_legacy_witness_exact_even_if_numeric_bool_equality():
    b=body();legacy=b['extensions'][1]
    snap=legacy['events'][1]['payload']['legacyRegister']['milestones'][0]['initialSnapshot']
    # Python True == 1. Witness matching must instead compare canonical JSON.
    assert snap['counts']['total']==1
    snap['counts']['total']=True
    rechain(legacy)
    with pytest.raises(WorkspaceInputError):v2.import_workspace_v2(raw(b),enabled=True)


def test_legacy_snapshot_forgery_with_rehashed_inner_fields():
    b=body();legacy=b['extensions'][1];m=legacy['events'][1]['payload']['legacyRegister']['milestones'][0]
    snap=m['initialSnapshot'];snap['items'][0]['description']='Not in actual historical source'
    snap['versionSha256']=digest({'project':snap['project'],'items':[
        {k:v for k,v in i.items() if k not in ('status','submission')} for i in snap['items']]})
    snap['submissionSha256']=digest({'versionSha256':snap['versionSha256'],'items':[
        {'id':i['id'],'status':i['status'],'submission':i['submission']} for i in snap['items']]})
    snap['snapshotSha256']=digest({k:v for k,v in snap.items() if k not in ('snapshotSha256','counts')})
    rechain(legacy)
    with pytest.raises(WorkspaceInputError):v2.import_workspace_v2(raw(b),enabled=True)


def _reopen_same_ms(b):
    d=b['workspace']['projects'][0]
    # Fully consistent same-timestamp A→reopen→review→submit history.
    # Final item values, review/note/hashes, submission and updatedAt all equal.
    reopen=copy.deepcopy(d['history'][7]);reopen['seq']=9
    reopen['details']['summary']='Reapertura'
    reopen['details']['data'].update(action='reopen',**{'from':'submitted','to':'received'})
    review=copy.deepcopy(d['history'][6]);review['seq']=10
    submitted=copy.deepcopy(d['history'][7]);submitted['seq']=11
    d['history'].extend([reopen,review,submitted])
    validate_workspace_snapshot(b['workspace'])
    return d


def test_same_ms_reopen_does_not_resurrect_readiness_submission_or_acceptance():
    b=body();d=_reopen_same_ms(b)
    result=v2.validate_workspace_v2(b)
    stages=result['derived'][0]['milestoneFreshness'][0]
    assert stages['readiness']['historyCurrent'] is False
    assert stages['submission']['historyCurrent'] is False
    assert stages['decision']['historyCurrent'] is False
    # Attacker re-anchors the old submission/decision to identical current
    # metadata and rehashes the entire outer chain. Exact stage cursor blocks.
    for e in b['extensions'][0]['events'][-2:]:
        e['dossierSeq']=11;e['dossierHistorySha256']=digest(d['history'])
    rechain(b['extensions'][0])
    with pytest.raises(WorkspaceInputError):v2.import_workspace_v2(raw(b),enabled=True)


def test_forward_rejects_removed_or_rehashed_extension_and_history():
    old=body();valid=copy.deepcopy(old)
    assert v2.assert_workspace_v2_forward(old,valid)['body']==valid
    bad=copy.deepcopy(old);bad['extensions'].pop()
    with pytest.raises(WorkspaceInputError):v2.assert_workspace_v2_forward(old,bad)
    bad=copy.deepcopy(old);bad['extensions'][0]['events'][0]['note']='Another valid declared reason'
    rechain(bad['extensions'][0]);v2.validate_workspace_v2(bad)
    with pytest.raises(WorkspaceInputError):v2.assert_workspace_v2_forward(old,bad)
    b=copy.deepcopy(old);_reopen_same_ms(b)
    assert v2.assert_workspace_v2_forward(old,b)['body']==b


@pytest.mark.parametrize('limit',['MAX_HISTORY_PREFIXES','MAX_HISTORY_EVENT_VISITS','MAX_HISTORY_CACHE_BYTES','MAX_TOTAL_EXTENSION_EVENTS','MAX_DERIVED_REPLAY_BYTES','MAX_DERIVED_STATE_BYTES','MAX_GRAPH_CONFIRMATION_HASH_WORK'])
def test_global_replay_budget_limits_before_activation(monkeypatch,limit):
    monkeypatch.setattr(v2,limit,1)
    with pytest.raises(WorkspaceInputError):v2.validate_workspace_v2(body())


def test_real_js_generator_reproduces_exact_fixture_if_available():
    import os,shutil,subprocess
    root=Path(__file__).resolve().parents[2]
    generator=Path(os.environ.get('WORKSPACE_V2_FIXTURE_GENERATOR',str(root/'scripts/generate_workspace_v2_fixture.mjs')))
    if not generator.is_file() or not shutil.which('node'):pytest.skip('Integrated JS fixture generator required')
    output=subprocess.check_output(['node',str(generator)],timeout=60)
    assert output==FIXTURE.read_bytes()
    compiled=json.loads(output)
    assert canonical_json(v2.import_workspace_v2(compiled['portableJson'].encode(),enabled=True)['derived'])==canonical_json(compiled['derived'])


def test_actual_129_distinct_history_prefix_budget():
    b=body();d=b['workspace']['projects'][0]
    at=d['history'][0]['at']
    for n in range(130):
        before={k:d['project'][k] for k in ('name','code','owner','dueDate')}
        after={**before,'name':'Synthetic A' if n%2 else 'Synthetic B'}
        d['history'].append({'seq':len(d['history'])+1,'at':at,'actor':'QA','type':'project_edited','itemId':None,
                             'details':{'summary':'Synthetic bounded history','data':{'before':before,'after':after}}})
        d['project'].update(after)
    b={'schema':v2.V2_SCHEMA,'workspace':{'schema':'project-workspace/v1','projects':[d],'selectedId':d['project']['id'],'updatedAt':at},
       'extensions':[{'project':{'id':d['project']['id'],'createdAt':d['project']['createdAt']},'events':[],'headSha256':None}]}
    entry=b['extensions'][0]
    for n in range(129):
        seq=n+1
        e={'seq':n+1,'dossierSeq':seq,'dossierHistorySha256':digest(d['history'][:seq]),
           'kind':'graph_add' if n%2==0 else 'graph_remove','actor':'QA','at':at,'note':'Synthetic replay',
           'payload':{'downstream':'register','prerequisite':'scope'},'previousEventSha256':None}
        e['eventSha256']=digest(e);entry['events'].append(e)
    rechain(entry)
    validate_workspace_snapshot(b['workspace'])
    with pytest.raises(WorkspaceInputError):v2.validate_workspace_v2(b)
    entry['events'].pop();rechain(entry)
    assert v2.validate_workspace_v2(b)['derived'][0]['graph']['sequence']==128


def test_identical_inner_event_hashes_in_two_milestones_cannot_overwrite_anchor():
    b=body();d=_reopen_same_ms(b);entry=b['extensions'][0]
    # Same selected item, same ms timestamp, same actor/note, identical review
    # snapshot after reopening. Inner readiness event digest does not include
    # the milestone ID and is identical across these two declarations.
    for prior in entry['events'][2:4]:
        e=copy.deepcopy(prior);e['payload']['id']='m-second'
        e['dossierSeq']=10;e['dossierHistorySha256']=digest(d['history'][:10])
        entry['events'].append(e)
    rechain(entry)
    result=v2.validate_workspace_v2(b)['derived'][0]
    m1,m2=result['milestones']['milestones']
    assert m1['events'][0]['eventSha256']==m2['events'][0]['eventSha256']
    first,second=result['milestoneFreshness']
    assert first['readiness']=={'anchorSeq':7,'historyCurrent':False}
    assert second['readiness']=={'anchorSeq':10,'historyCurrent':True}


def test_typed_deletion_prunes_only_selected_project_and_its_extension():
    old=body();p=old['workspace']['projects'][0]['project']
    with pytest.raises(WorkspaceInputError):v2.delete_workspace_v2_project(old,p['id'],'wrong','2026-12-30T00:00:00.000Z')
    new=v2.delete_workspace_v2_project(old,p['id'],p['name'],'2026-12-30T00:00:00.000Z')
    assert len(new['workspace']['projects'])==len(old['workspace']['projects'])-1
    assert len(new['extensions'])==len(old['extensions'])-1
    assert v2.assert_workspace_v2_deletion(old,new,p['id'],p['name'])['body']==new
    with pytest.raises(WorkspaceInputError):v2.assert_workspace_v2_forward(old,new)
    forged=copy.deepcopy(new);forged['workspace']['selectedId']=None if new['workspace']['selectedId'] is not None else new['workspace']['projects'][0]['project']['id']
    with pytest.raises(WorkspaceInputError):v2.assert_workspace_v2_deletion(old,forged,p['id'],p['name'])
    assert len(old['extensions'])==2 # detached, no modification
