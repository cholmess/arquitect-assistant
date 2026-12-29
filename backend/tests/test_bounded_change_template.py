import copy,hashlib,json,shutil,subprocess
from pathlib import Path
import pytest
from app.core.workspace_snapshot_schema import validate_workspace_snapshot,dossier_at_history,SEEDS
from app.core.server_workspace import WorkspaceInputError,canonical_json
from app.core import workspace_extensions_v2 as v2

ROOT=Path(__file__).resolve().parents[2]
def fixture():
    if not shutil.which('node'):
        pytest.skip('Node needed for exact cross-runtime template fixture')
    return json.loads(subprocess.check_output(['node',str(ROOT/'scripts/generate_bounded_change_fixture.mjs')],timeout=30))
def digest(value):return hashlib.sha256(canonical_json(value)).hexdigest()

def test_additive_bounded_seed_exact_js_v1_v2_and_history_prefix():
    data=fixture();w=data['workspace'];d=w['projects'][0]
    assert validate_workspace_snapshot(w)==w
    seed=SEEDS['templates']['bounded_change']
    assert [i['id'] for i in seed['items']]==['change_scope','source_register','tabular_closure','title_gate','change_dossier','content_review']
    assert sum(i['required'] and i['applicability']=='conditional' for i in seed['items'])==3
    assert d['project']['archivedAt'] and len(d['items'])==10
    assert next(i for i in d['items'] if i['id']=='change_dossier')['status']=='received'
    assert next(i for i in d['items'] if i['id']=='content_review')['status']=='missing'
    imported=v2.import_workspace_v2(data['portableJson'].encode(),enabled=True)
    assert imported['body']['workspace']==w and canonical_json(imported['derived'])==canonical_json(data['derived'])
    for c in data['historyChecks']:
        assert digest({'schema':'project-dossier/v1','dossier':dossier_at_history(d,c['seq'])})==c['sha256']

def test_bounded_template_cannot_omit_human_review_or_fake_approval_after_rehash():
    data=fixture();w=copy.deepcopy(data['workspace'])
    d=w['projects'][0];d['items']=[i for i in d['items'] if i['id']!='content_review']
    with pytest.raises(WorkspaceInputError):validate_workspace_snapshot(w)
    body=json.loads(data['portableJson']);body.pop('sha256');body['workspace']=w
    forged=canonical_json({**body,'sha256':digest(body)})
    with pytest.raises(WorkspaceInputError):v2.import_workspace_v2(forged,enabled=True)
