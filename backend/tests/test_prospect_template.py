import copy, hashlib, json, shutil, subprocess
from pathlib import Path
import pytest
from app.core.workspace_snapshot_schema import validate_workspace_snapshot,dossier_at_history,SEEDS
from app.core.server_workspace import WorkspaceInputError,canonical_json
from app.core import workspace_extensions_v2 as v2

ROOT=Path(__file__).resolve().parents[2]
def fixture():
    if not shutil.which('node'):
        pytest.skip('Node needed for exact cross-runtime template fixture')
    return json.loads(subprocess.check_output(['node',str(ROOT/'scripts/generate_prospect_template_fixture.mjs')],timeout=30))

def test_prospect_seed_and_handoff_exact_js_v1_v2_history():
    data=fixture();w=data['workspace'];d=w['projects'][0]
    assert validate_workspace_snapshot(w)==w
    seed=SEEDS['templates']['prospect_feasibility']
    assert [i['id'] for i in seed['items']]==['prospect_report','prospect_source','prospect_availability','prospect_zoning','prospect_study']
    assert len(d['items'])==5 and all(i['status']=='missing' and i['applicabilityDecision'] is None and not i['evidence'] and not i['review'] and not i['submission'] for i in d['items'])
    assert 'a'*64 in d['items'][0]['description'] and 'Ejemplo ficticio' in d['items'][0]['description']
    assert d['history'][1]['type']=='item_edited'
    imported=v2.import_workspace_v2(data['portableJson'].encode(),enabled=True)
    assert imported['body']['workspace']==w and canonical_json(imported['derived'])==canonical_json(data['derived'])
    for c in data['historyChecks']:
        assert hashlib.sha256(canonical_json({'schema':'project-dossier/v1','dossier':dossier_at_history(d,c['seq'])})).hexdigest()==c['sha256']
    wrong=copy.deepcopy(w);wrong['projects'][0]['items'].pop()
    with pytest.raises(WorkspaceInputError):validate_workspace_snapshot(wrong)
