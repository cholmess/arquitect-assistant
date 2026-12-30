import copy
import hashlib
import json
import shutil
import subprocess
from pathlib import Path
import pytest

from app.core.workspace_snapshot_schema import SEEDS,RETAIL_TEMPLATES,validate_workspace_snapshot
from app.core.server_workspace import WorkspaceInputError

ROOT=Path(__file__).resolve().parents[2]

def fixture():
    if not shutil.which('node') or not (ROOT/'frontend/src/components/dossierModel.js').is_file():
        pytest.skip('Node and frontend model required for cross-runtime fixture')
    output=subprocess.check_output(['node',str(ROOT/'scripts/generate_retail_workspace_fixture.mjs'),
        str(ROOT/'frontend/src/components/dossierModel.js')],timeout=30)
    return json.loads(output)['workspace']

def test_old_seed_hash_and_new_template_parity():
    old=copy.deepcopy(SEEDS)
    old['templates']={k:v for k,v in old['templates'].items() if k not in RETAIL_TEMPLATES|{'bounded_change','prospect_feasibility'}}
    # The new coordination-only template can add disciplines that every
    # historical template already contained. Preserve the frozen old seed.
    old['disciplineItems']={k:v for k,v in old['disciplineItems'].items() if k not in {'architecture','authority'}}
    digest=hashlib.sha256(json.dumps(old,sort_keys=True,ensure_ascii=False,separators=(',',':')).encode()).hexdigest()
    assert digest=='1cf8efc754b83d122d56fa9d3066d719a88b1333e104e32ffd09dc8e41c330f2'
    workspace=fixture()
    assert validate_workspace_snapshot(workspace)==workspace
    assert {p['project']['template'] for p in workspace['projects']}==RETAIL_TEMPLATES
    for p in workspace['projects']:
        assert all(row['status']=='missing' and not row['evidence'] and row['applicabilityDecision'] is None for row in p['items'])
        assert any(row['required'] and row['applicability']=='conditional' for row in p['items'])
        assert 'routeConfirmation' not in p['project']
        assert p['history'][0]['details']['data']['routeConfirmation']['confirmed'] is True

@pytest.mark.parametrize('mutation',['missing','false','extra','empty','control','opaque','swap_seed','scope_omission','old_route'])
def test_retail_created_event_and_seed_fail_closed(mutation):
    w=fixture()
    project=w['projects'][0]
    creation=project['history'][0]['details']['data']
    route=creation['routeConfirmation']
    if mutation=='missing':del creation['routeConfirmation']
    elif mutation=='false':route['confirmed']=False
    elif mutation=='extra':route['approved']=True
    elif mutation=='empty':route['professional']=''
    elif mutation=='control':route['reference']='x\x00'
    elif mutation=='opaque':route['reference']='a'*256
    elif mutation=='swap_seed':project['project']['template']=creation['template']='cl_retail_exempt_5121'
    elif mutation=='scope_omission':project['items'].pop()
    else:
        project['project']['template']=creation['template']='technical_delivery'
    with pytest.raises(WorkspaceInputError):validate_workspace_snapshot(w)


@pytest.mark.parametrize('field,value',[
    ('actor','Usuario local (no autenticado)'),
    ('actor','édata:text/plain,hello'),
    ('reference','édata:text/plain,hello'),
    ('professional','édata:text/plain,hello'),
])
def test_retail_route_rejects_implicit_actor_and_unicode_prefixed_data_uri(field,value):
    workspace=fixture()
    event=workspace['projects'][0]['history'][0]
    if field=='actor':event['actor']=value
    else:event['details']['data']['routeConfirmation'][field]=value
    with pytest.raises(WorkspaceInputError):validate_workspace_snapshot(workspace)


def test_integrated_retail_cas_preserves_valid_snapshot_after_tamper(tmp_path):
    from fastapi.testclient import TestClient
    from tests.test_server_workspace import application,credentials,private_dir,auth,put,URL
    from app.core.server_workspace import SnapshotStore
    store=SnapshotStore(private_dir(tmp_path)/'retail.sqlite',validate_workspace_snapshot)
    tokens,_,creds=credentials()
    with TestClient(application(lambda:store,creds),base_url='https://testserver') as client:
        w=fixture()
        good=put(client,'alpha',tokens['a_write'],0,w)
        assert good.status_code==200 and good.json()['version']==1
        assert good.json()['snapshot']==w
        bad=copy.deepcopy(w);bad['projects'][0]['history'][0]['details']['data']['routeConfirmation']['confirmed']=False
        result=put(client,'alpha',tokens['a_write'],1,bad)
        assert result.status_code==422
        assert put(client,'alpha',tokens['a_write'],0,w).status_code==409
        after=client.get(f'{URL}/alpha',headers=auth(tokens['a_read']))
        assert after.status_code==200 and after.json()==good.json()
