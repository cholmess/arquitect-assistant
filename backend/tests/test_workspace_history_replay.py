"""Historical views use the same verified v1 replay, never user-supplied snapshots."""
import copy
import hashlib
import json
from pathlib import Path
import subprocess
import shutil
import pytest

from app.core.server_workspace import WorkspaceInputError, canonical_json
from app.core.workspace_snapshot_schema import dossier, dossier_at_history, validate_workspace_snapshot

ROOT=Path(__file__).resolve().parents[2]
FIXTURE=ROOT/'backend/tests/fixtures/workspace_model_v1.json'

def baseline():
    return json.loads(FIXTURE.read_bytes())['workspace']['projects'][0]

def test_every_legacy_prefix_validates_and_final_exact():
    source=baseline()
    for seq in range(1,len(source['history'])+1):
        state=dossier_at_history(source,seq)
        dossier(state)
        assert state['history']==source['history'][:seq]
        assert state['project']['createdAt']==source['project']['createdAt']
        assert state['project']['updatedAt']==source['history'][seq-1]['at']
        assert state['project']['id']==source['project']['id']
    assert canonical_json(dossier_at_history(source,len(source['history'])))==canonical_json(source)
    assert hashlib.sha256(FIXTURE.read_bytes()).hexdigest()=='d8db00bbf717faf8bf4aa83be03a07cd4bb1b3c8a7348c22275cc4892d01719b'

def test_historical_events_and_state_detached_even_nested():
    source=baseline();original=canonical_json(source)
    prefix=dossier_at_history(source,len(source['history'])-1)
    prefix['project']['name']='different'
    prefix['history'][0]['details']['data']['name']='changed seed'
    evidence=next(item['evidence'] for item in prefix['items'] if item['evidence'])
    evidence[0]['sha256']='b'*64
    prefix['activeDisciplines'].append('other')
    assert canonical_json(source)==original
    first=dossier_at_history(source,1)
    first['items'][0]['title']='tampered seed'
    assert dossier_at_history(source,1)['items'][0]['title']!='tampered seed'

@pytest.mark.parametrize('seq',[0,-1,999,1.0,True,None,'1'])
def test_invalid_index_rejected(seq):
    with pytest.raises(WorkspaceInputError):dossier_at_history(baseline(),seq)

@pytest.mark.parametrize('mutation',['tail_state','tail_event','missing_seed','future_index'])
def test_bad_tail_cannot_obtain_valid_looking_prefix(mutation):
    value=baseline()
    if mutation=='tail_state':value['project']['name']='not in replay'
    elif mutation=='tail_event':value['history'][-1]['type']='project_edited'
    elif mutation=='missing_seed':value['history'].pop(0)
    else:value['history'][-1]['seq']=999
    with pytest.raises(WorkspaceInputError):dossier_at_history(value,1)

def test_retail_route_stays_only_in_creation_history():
    if not shutil.which('node'):pytest.skip('Node required for actual retail fixture')
    model=ROOT/'frontend/src/components/dossierModel.js'
    output=subprocess.check_output(['node',str(ROOT/'scripts/generate_retail_workspace_fixture.mjs'),str(model)],timeout=30)
    workspace=json.loads(output)['workspace']
    validate_workspace_snapshot(workspace)
    for source in workspace['projects']:
        state=dossier_at_history(source,1)
        assert state==source
        assert state['history'][0]['details']['data']['routeConfirmation']['confirmed'] is True
        assert 'routeConfirmation' not in state['project']
        state['history'][0]['details']['data']['routeConfirmation']['confirmed']=False
        assert source['history'][0]['details']['data']['routeConfirmation']['confirmed'] is True
        with pytest.raises(WorkspaceInputError):dossier_at_history(state,1)
