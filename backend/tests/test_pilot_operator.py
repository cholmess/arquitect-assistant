"""Synthetic arithmetic/control tests only; no human timing or customer outcome."""
import csv
import hashlib
import json
import sys
from pathlib import Path

import pytest

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'scripts'))
from pilot_operator import TRUTH, OBS, TIME, STAGES, run


def write_csv(path, headers, rows):
    with path.open('w',newline='',encoding='utf-8') as f:
        writer=csv.DictWriter(f,fieldnames=headers)
        writer.writeheader()
        writer.writerows(rows)


def fixture(tmp, kind='synthetic_exercise'):
    paths={k:tmp/(k+('.json' if k in ('manifest','output') else '.csv')) for k in ('manifest','truth','obs','time','output')}
    gt=[];obs=[];timing=[];episodes=[]
    for n in range(4):
        eid=f'E{n+1}';project=f'P{n//2+1}'
        episodes.append({'episode':eid,'project':project,'scope_sha256':'a'*64,'reviewer_ref':'SYNTHETIC independent fixture label',
                         'baseline_method':'SYNTHETIC comparator','repeat':bool(n%2),'baseline_completed':True,'assisted_completed':True})
        for i in range(5):
            for j,role in enumerate(('schedule','boq','spec')):
                check=f'F{i}-{role}'
                eligible=not (i==0 and j==0) # one excluded role out of 15; denominator remains 15
                gt.append(dict(episode=eid,check=check,fact_id=f'F{i}',role_instance=check,artifact_id=role,artifact_role=role,required='true',
                               eligible=str(eligible).lower(),eligibility_reason='fixture supported' if eligible else 'fixture unsupported',
                               expected='finding',finding_type='update_required',critical='true',source_sha256='b'*64,locator=f'{role}:cell{i}'))
                for arm in ('baseline','assisted'):
                    automatic=('finding' if eligible else 'deferred') if arm=='assisted' else ''
                    obs.append(dict(episode=eid,arm=arm,check=check,final_outcome='finding',final_type='update_required',final_ref='fixture',
                                    automatic_outcome=automatic,automatic_type='update_required' if automatic=='finding' else '',
                                    automatic_ref='fixture' if automatic else ''))
        for arm in ('baseline','assisted'):
            for idx,stage in enumerate(STAGES):
                span=1000 if arm=='baseline' else 100
                timing.append(dict(episode=eid,arm=arm,actor='office1',worker_kind='office',stage=stage,start_s=str(idx*span),
                                   end_s=str((idx+1)*span),reference='fictional time'))
            for kind_ in ('seller_support','seller_customization'):
                timing.append(dict(episode=eid,arm=arm,actor='seller1',worker_kind=kind_,stage='setup',start_s='0',end_s='0',reference='fictional zero'))
    manifest={'schema':'release-pilot-operator/v1','kind':kind,'authorization_ref':'synthetic','truth_sha256':'',
              'frozen_scope_ref':'synthetic fixture','episodes':episodes}
    def rewrite():
        write_csv(paths['truth'],TRUTH,gt);write_csv(paths['obs'],OBS,obs);write_csv(paths['time'],TIME,timing)
        manifest['truth_sha256']=hashlib.sha256(paths['truth'].read_bytes()).hexdigest()
        paths['manifest'].write_text(json.dumps(manifest))
    rewrite()
    return paths,gt,obs,timing,manifest,rewrite


def assess(paths):
    return run(paths['manifest'],paths['truth'],paths['obs'],paths['time'],paths['output'])


def test_synthetic_threshold_arithmetic_not_human_result(tmp_path):
    paths,*_=fixture(tmp_path)
    report=assess(paths)
    assert report['required_changed_facts']==20
    assert report['required_role_instances']==60
    assert report['automatic_covered_required_role_instances']==56
    assert report['all_required_role_coverage']==56/60
    assert report['proposed_thresholds_met_arithmetically'] is True
    assert report['declared_real_provisional_gate'] is False
    assert report['independently_authenticated_human_results'] is False
    assert report['commercial_validation'] is False


def test_frozen_hash_and_output_no_overwrite(tmp_path):
    paths,*_=fixture(tmp_path)
    paths['truth'].write_bytes(paths['truth'].read_bytes()+b'\n')
    with pytest.raises(ValueError):assess(paths)
    assert not paths['output'].exists()


def test_missing_observation_not_silent_clear(tmp_path):
    paths,gt,obs,timing,manifest,rewrite=fixture(tmp_path)
    obs[:]=[o for o in obs if not(o['episode']=='E1' and o['arm']=='assisted' and o['check']=='F1-boq')]
    rewrite()
    report=assess(paths)
    assert not report['proposed_thresholds_met_arithmetically']
    assert 'F1-boq' in report['episodes'][0]['automatic']['critical_silent_errors']


def test_ineligible_automatic_claim_rejected(tmp_path):
    paths,gt,obs,timing,manifest,rewrite=fixture(tmp_path)
    row=next(o for o in obs if o['episode']=='E1' and o['arm']=='assisted' and o['check']=='F0-schedule')
    row.update(automatic_outcome='clear',automatic_type='')
    rewrite()
    with pytest.raises(ValueError,match='outside declared'):assess(paths)
    assert not paths['output'].exists()


def test_ineligible_roles_remain_denominator_and_bespoke_repeat_fails(tmp_path):
    paths,gt,obs,timing,manifest,rewrite=fixture(tmp_path)
    for row in gt:
        if row['artifact_role']=='boq':
            row['eligible']='false';row['eligibility_reason']='unsupported'
    for row in obs:
        if row['arm']=='assisted' and row['check'].endswith('-boq'):
            row.update(automatic_outcome='deferred',automatic_type='')
    timing.append(dict(episode='E2',arm='assisted',actor='seller1',worker_kind='seller_customization',stage='mapping',start_s='0',end_s='10',reference='fictional'))
    rewrite()
    report=assess(paths)
    assert report['all_required_role_coverage']==36/60
    assert not report['proposed_thresholds_met_arithmetically']
    assert not report['episodes'][1]['repeat_gate']


def test_duplicate_and_overlap_fail_closed(tmp_path):
    paths,gt,obs,timing,manifest,rewrite=fixture(tmp_path)
    timing.append(dict(episode='E1',arm='assisted',actor='office1',worker_kind='office',stage='qa',start_s='5',end_s='7',reference='fictional'))
    rewrite()
    with pytest.raises(ValueError,match='Overlapping person time'):assess(paths)
    timing.pop()
    gt.append({**gt[0],'check':'duplicate-opportunity'})
    rewrite()
    with pytest.raises(ValueError,match='Duplicate physical opportunity'):assess(paths)


def test_required_roles_cannot_be_counted_more_than_once(tmp_path):
    paths,gt,obs,timing,manifest,rewrite=fixture(tmp_path)
    duplicate={**gt[0],'check':'second-check-same-role','locator':'another-cell'}
    gt.append(duplicate)
    for arm in ('baseline','assisted'):
        auto='deferred' if arm=='assisted' else ''
        obs.append(dict(episode='E1',arm=arm,check=duplicate['check'],final_outcome='finding',final_type='update_required',
                        final_ref='fixture',automatic_outcome=auto,automatic_type='',automatic_ref='fixture' if auto else ''))
    rewrite()
    report=assess(paths)
    assert report['required_role_instances']==60
    assert report['required_changed_facts']==20


def test_denominator_split_and_unreported_seller_are_rejected(tmp_path):
    paths,gt,obs,timing,manifest,rewrite=fixture(tmp_path)
    gt.append({**gt[0],'check':'split-role','role_instance':'split-role','locator':'different-cell'})
    rewrite()
    with pytest.raises(ValueError,match='Duplicate denominator identity'):assess(paths)
    gt.pop()
    timing[:]=[r for r in timing if not (r['episode']=='E1' and r['arm']=='assisted' and r['worker_kind']=='seller_customization')]
    rewrite()
    with pytest.raises(ValueError,match='Record seller support AND customization'):assess(paths)


def test_declaration_does_not_authenticate_real_result_and_never_overwrites(tmp_path):
    paths,*_=fixture(tmp_path,kind='real_declared')
    report=assess(paths)
    assert report['declared_real_provisional_gate'] is True
    assert report['independently_authenticated_human_results'] is False
    assert report['commercial_validation'] is False
    original=paths['output'].read_bytes()
    with pytest.raises(FileExistsError):assess(paths)
    assert paths['output'].read_bytes()==original
