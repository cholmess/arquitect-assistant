"""Fictional protocol records test arithmetic/refusal, never actual human ROI."""
import hashlib,json,sys,subprocess
from pathlib import Path
import pytest
from test_pilot_operator import fixture
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'scripts'))
from pilot_cohort import evaluate


def raw(x):return json.dumps(x,ensure_ascii=False).encode()
def sha(b):return hashlib.sha256(b).hexdigest()


def cohort_fixture(tmp,kind='real_declared'):
    paths,gt,obs,timing,manifest,rewrite=fixture(tmp,kind=kind)
    es=[];fs=[]
    for n,c in enumerate(manifest['episodes'],1):
        c['scope_sha256']=sha(f'fictional scope {n}'.encode())
        es.append(dict(episode=c['episode'],sequence=n,office=f'O{(n-1)//2+1}',project=c['project'],authorization_status='declared_authorized',authorization_ref='fictional auth',scope_sha256=c['scope_sha256'],baseline_method=c['baseline_method']))
        fs.append(dict(episode=c['episode'],status='recorded',comparable_scope_declared=True,best_incumbent_declared=True,independent_review_declared=True,full_active_capture_declared=True,permissions_current_declared=True,review_ref='fictional independent reference',
                       artifacts={a:dict(required_artifacts_reviewed=3,elapsed_wall_seconds=10000,machine_wall_seconds=100) for a in ('baseline','assisted')},
                       modality=[dict(role_instance=t['role_instance'],code='D' if t['eligible']=='true' else 'M',evidence_ref='fictional declared mode') for t in gt if t['episode']==c['episode'] and t['required']=='true']))
    e=dict(schema='release-pilot-cohort-enrollment/v1',kind=kind,enrollment_ref='fictional prospective sequence',all_consecutive_episodes_declared=True,episodes=es)
    f=dict(schema='release-pilot-cohort-follow-up/v1',enrollment_sha256='',operator_input_sha256={},episodes=fs)
    def material():
        rewrite();op={k:paths[p].read_bytes() for k,p in [('manifest','manifest'),('truth','truth'),('observations','obs'),('time','time')]}
        f['enrollment_sha256']=sha(raw(e));f['operator_input_sha256']={k:sha(v) for k,v in op.items()}
        return raw(e),raw(f),op
    return e,f,gt,obs,timing,manifest,material


def test_complete_declared_cohort_reuses_truth_includes_manual_and_support(tmp_path):
    *_,material=cohort_fixture(tmp_path)
    r=evaluate(*material());assert r['status']=='aggregate_declared_records_only' and r['office_count']==2
    assert r['episode_count']==4 and r['episodes_per_office']=={'O1':2,'O2':2}
    assert r['episodes'][0]['required_role_modalities']=={'D':14,'E':0,'M':1,'P':0}
    assert r['episodes'][0]['quality']['automatic_deferred_count']==1
    a=r['aggregate'];assert a['baseline_office_person_seconds']==28000 and a['assisted_office_person_seconds']==2800
    assert a['total_office_person_seconds_saved']==25200 and a['total_office_effort_reduction_ratio']==.9
    assert a['median_episode_office_effort_reduction_ratio']==.9 and a['initial_total_office_effort_goal_met_arithmetically']
    assert not r['authorization_authenticated'] and not r['human_timing_authenticated'] and not r['commercial_validation'] and not r['professional_approval']
    assert all(x['wall_seconds']['baseline']['machine_wall_seconds']==100 for x in r['episodes'])


def test_synthetic_excluded_and_real_kind_mismatch(tmp_path):
    e,f,*_,material=cohort_fixture(tmp_path,'synthetic_exercise')
    a,b,op=material();r=evaluate(a,b,op);assert r['aggregate'] is None and 'synthetic_excluded_from_real_aggregate' in r['blockers']
    e['kind']='real_declared';f['enrollment_sha256']=sha(raw(e))
    with pytest.raises(ValueError,match='cannot be mixed'):evaluate(raw(e),raw(f),op)


@pytest.mark.parametrize('key,value', [('comparable_scope_declared',False),('independent_review_declared',None),('full_active_capture_declared',False),('best_incumbent_declared',False),('permissions_current_declared',None),('review_ref',None)])
def test_missing_or_failed_declaration_withholds_whole_cohort(tmp_path,key,value):
    e,f,*_,material=cohort_fixture(tmp_path);f['episodes'][1][key]=value
    r=evaluate(*material());assert r['aggregate'] is None and not r['episodes'][1]['eligible_for_cohort_aggregate']
    assert len(r['episodes'])==4


def test_critical_false_green_and_missing_observation_blocks_not_removed(tmp_path):
    e,f,gt,obs,timing,manifest,material=cohort_fixture(tmp_path)
    target=next(x for x in obs if x['episode']=='E2' and x['arm']=='assisted' and x['check']=='F1-boq')
    target.update(automatic_outcome='clear',automatic_type='')
    r=evaluate(*material());assert r['aggregate'] is None and r['episodes'][1]['quality']['automatic_false_green_count']==1
    obs.remove(target);r=evaluate(*material());assert not r['episodes'][1]['quality']['complete_frozen_catalog'] and r['aggregate'] is None


def test_manual_obligation_retained_permission_pending_blocks_and_census_mismatch_refused(tmp_path):
    e,f,gt,obs,timing,manifest,material=cohort_fixture(tmp_path)
    m=next(x for x in f['episodes'][0]['modality'] if x['code']=='M');m['code']='P'
    r=evaluate(*material());assert r['aggregate'] is None and r['episodes'][0]['required_role_modalities']['P']==1
    m['code']='D'
    with pytest.raises(ValueError,match='ineligible'):evaluate(*material())
    f['episodes'][0]['modality'].remove(m)
    with pytest.raises(ValueError,match='exactly every'):evaluate(*material())


def test_elapsed_time_unknown_or_wrong_artifact_count_blocks(tmp_path):
    e,f,*_,material=cohort_fixture(tmp_path)
    f['episodes'][0]['artifacts']['assisted']['machine_wall_seconds']=None
    f['episodes'][1]['artifacts']['baseline']['required_artifacts_reviewed']=2
    f['episodes'][2]['artifacts']['baseline'].update(elapsed_wall_seconds=100,machine_wall_seconds=10)
    r=evaluate(*material());assert r['aggregate'] is None
    assert 'assisted_wall_time_unknown' in r['episodes'][0]['blockers']
    assert 'baseline_required_artifact_count_not_exact' in r['episodes'][1]['blockers']
    assert 'baseline_elapsed_wall_below_timing_interval' in r['episodes'][2]['blockers']


def test_incomplete_enrollment_visible_no_guessed_time(tmp_path):
    e,f,gt,obs,timing,manifest,material=cohort_fixture(tmp_path)
    # Last episode abandoned, no capture for it. Existing scorer sees only
    # retained recordings, while the cohort keeps the frozen denominator.
    eid=e['episodes'][-1]['episode'];f['episodes'][-1]={'episode':eid,'status':'abandoned','reason_ref':'fictional refusal'}
    manifest['episodes'][:]=[x for x in manifest['episodes'] if x['episode']!=eid]
    for rows in (gt,obs,timing):rows[:]=[x for x in rows if x['episode']!=eid]
    r=evaluate(*material());assert r['aggregate'] is None and r['episode_count']==4
    assert r['episodes'][-1]['active_human_seconds'] is None and r['episodes'][-1]['quality'] is None
    # All pending permission, no operator files whatsoever.
    for n,x in enumerate(e['episodes']):
        x.update(authorization_status='pending',authorization_ref=None,scope_sha256=None,baseline_method=None)
        f['episodes'][n]={'episode':x['episode'],'status':'pending','reason_ref':'not authorized'}
    f.update(enrollment_sha256=sha(raw(e)),operator_input_sha256=None)
    r=evaluate(raw(e),raw(f));assert r['aggregate'] is None and all(x['active_human_seconds'] is None for x in r['episodes'])


def test_stale_binding_and_duplicate_scope_no_replay_inflation(tmp_path):
    e,f,*_,material=cohort_fixture(tmp_path)
    a,b,op=material();changed={**op,'time':op['time']+b'\n'}
    with pytest.raises(ValueError):evaluate(a,b,changed)
    e['episodes'][1]['scope_sha256']=e['episodes'][0]['scope_sha256']
    with pytest.raises(ValueError,match='Duplicate frozen'):evaluate(*material())
    e['episodes'][1]['scope_sha256']=sha(b'different again');e['episodes'][1]['sequence']=3
    with pytest.raises(ValueError,match='consecutive'):evaluate(*material())


def test_no_two_offices_and_goal_not_met_still_honest_metric(tmp_path):
    e,f,gt,obs,timing,manifest,material=cohort_fixture(tmp_path)
    for x in e['episodes']:x['office']='O1'
    assert 'fewer_than_two_offices' in evaluate(*material())['blockers']
    e['episodes'][2]['office']=e['episodes'][3]['office']='O2'
    # Make both arms have identical complete active time; no selective omission.
    for t in timing:
        if t['arm']=='assisted' and t['worker_kind']=='office':
            t['start_s']=str(float(t['start_s'])*10);t['end_s']=str(float(t['end_s'])*10)
    r=evaluate(*material());assert r['aggregate']['total_office_effort_reduction_ratio']==0 and not r['aggregate']['initial_total_office_effort_goal_met_arithmetically']


def test_actual_cli_private_output_and_no_overwrite(tmp_path):
    *_,material=cohort_fixture(tmp_path,'synthetic_exercise');a,b,op=material()
    args=[]
    for k,v in [('enrollment',a),('follow-up',b),*op.items()]:
        path=tmp_path/(k+'.input');path.write_bytes(v);args.extend(['--'+k,str(path)])
    out=tmp_path/'cohort.report';args+=['--output',str(out)]
    command=[sys.executable,str(ROOT/'scripts/pilot_cohort.py'),*args]
    r=subprocess.run(command,capture_output=True,timeout=15);assert r.returncode==0,r.stderr
    original=out.read_bytes();assert out.stat().st_mode&0o777==0o600 and json.loads(original)['aggregate'] is None
    assert subprocess.run(command,capture_output=True,timeout=15).returncode!=0 and out.read_bytes()==original


def test_exact_25_percent_threshold_and_seller_sensitivity_not_erased(tmp_path):
    e,f,gt,obs,timing,manifest,material=cohort_fixture(tmp_path)
    for t in timing:
        if t['arm']=='assisted' and t['worker_kind']=='office':
            t['start_s']=str(float(t['start_s'])*7.5);t['end_s']=str(float(t['end_s'])*7.5)
    for x in e['episodes']:
        timing.append(dict(episode=x['episode'],arm='assisted',actor='extraSeller',worker_kind='seller_support',stage='mapping',start_s='0',end_s='1000',reference='fictional support'))
    r=evaluate(*material());a=r['aggregate']
    assert a['total_office_effort_reduction_ratio']==.25 and a['initial_total_office_effort_goal_met_arithmetically']
    assert a['office_plus_seller_effort_reduction_ratio']<.25
    assert r['recorded_modality_totals']=={'D':56,'E':0,'M':4,'P':0} and r['episodes_without_modality_census']==0
