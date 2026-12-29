import json,copy
import pytest
from fastapi.testclient import TestClient
from app.core import manual_literal_operator as operator,office_literal_register as literal,office_literal_reverify as replay,release_closure as closure,cad_execution
from tests.test_manual_literal_change import workbook,SCOPE,CHANGE

@pytest.fixture(scope='module')
def inputs():
    old=workbook();_,p=literal.derive('original.xlsx',old,SCOPE);proof=replay.canonical(p);change=replay.canonical(CHANGE);return old,proof,change

def test_instruction_observation_exact_transport_and_adversarial(inputs):
    old,proof,change=inputs;report=operator.instruction('original.xlsx',old,proof,change);p=report['instruction'];plan=replay.canonical(p);new=workbook('NEW-A','outside')
    r=operator.observation('original.xlsx',old,'revision.xlsx',new,plan)
    assert r['instruction_file_sha256']==closure.sha(plan) and r['observation']['target']['source_coordinate']=='B3' and r['observation']['selected_controls_exactly_unchanged']==7
    assert r['observation']['current_source_sha256']==closure.sha(new) and r['observation']['whole_source_fidelity_verified'] is False
    assert report['proof_file_sha256']==closure.sha(proof) and report['change_file_sha256']==closure.sha(change)
    for bad in (old,workbook('NEW-A','control'),workbook('NEW-A','shift')):
        with pytest.raises(ValueError):operator.observation('original.xlsx',old,'revision.xlsx',bad,plan)
    for bad in (workbook('OLD-X'),old+b'x'):
        with pytest.raises(ValueError):operator.instruction('original.xlsx',bad,proof,change)
    forged=json.loads(proof);forged['source_sha256']='0'*64;forged.pop('report_sha256');forged['report_sha256']=closure.digest(forged)
    with pytest.raises(ValueError):operator.instruction('original.xlsx',old,replay.canonical(forged),change)
    bad=json.loads(change);bad['unit_binding']={'fixed_unit_declared':'text'}
    with pytest.raises(ValueError):operator.instruction('original.xlsx',old,proof,replay.canonical(bad))

def test_actual_isolated_routes_exact_files_and_limits(inputs,monkeypatch):
    old,proof,change=inputs;new=workbook('NEW-A','outside');expected=operator.instruction('original.xlsx',old,proof,change);plan=replay.canonical(expected['instruction']);observed=operator.observation('original.xlsx',old,'revision.xlsx',new,plan)
    monkeypatch.setattr(operator,'instruction',lambda *a:pytest.fail('Original parsed in web process'));monkeypatch.setattr(operator,'observation',lambda *a:pytest.fail('Revised parsed in web process'))
    from main import app
    c=TestClient(app);prefix='/api/v1/office-format-triage/manual-'
    files=[('source',('original.xlsx',old)),('proof',('proof.json',proof)),('change',('change.json',change))]
    r=c.post(prefix+'instruction',files=files);assert r.status_code==200,r.text;assert r.json()==expected and r.headers['cache-control']=='no-store'
    assert c.post(prefix+'instruction',files=files+[files[0]]).status_code==422
    r=c.post(prefix+'observation',files={'source':('original.xlsx',old),'revised':('revision.xlsx',new),'instruction':('plan.json',plan)});assert r.status_code==200,r.text;assert r.json()==observed
    from app.core.upload_admission import ROUTE_LIMITS,MIB
    assert ROUTE_LIMITS[prefix+'instruction']==4*MIB and ROUTE_LIMITS[prefix+'observation']==3*MIB and ROUTE_LIMITS['/api/v1/office-format-triage']==2*MIB

def test_pilot_manual_route_caps_precede_unmodified_generic_family():
    import re
    from pathlib import Path
    config=(Path(__file__).resolve().parents[2]/"deploy/pilot/nginx.conf").read_text()
    routes=re.findall(r"location ~ (\S+) \{ client_max_body_size (\d+)m;",config)
    for endpoint,limit in (("manual-instruction",4),("manual-observation",3),("mapping-candidates",2),("derive",2)):
        path="/api/v1/office-format-triage/"+endpoint
        assert next(int(cap) for pattern,cap in routes if re.search(pattern,path))==limit


def test_rehashed_proof_and_plan_coordinate_conflict_with_actual_source(inputs):
    old,raw_proof,change=inputs
    proof=json.loads(raw_proof);proof["cell_provenance"][0]["cells"][1]["source_coordinate"]="B99"
    proof.pop("report_sha256");proof["report_sha256"]=closure.digest(proof)
    with pytest.raises(ValueError):operator.instruction("original.xlsx",old,replay.canonical(proof),change)
    plan=operator.instruction("original.xlsx",old,raw_proof,change)["instruction"]
    plan["target"].update(source_row=99,source_coordinate="B99");plan.pop("instruction_sha256");plan["instruction_sha256"]=closure.digest(plan)
    with pytest.raises(ValueError):operator.observation("original.xlsx",old,"revision.xlsx",workbook("NEW-A"),replay.canonical(plan))
