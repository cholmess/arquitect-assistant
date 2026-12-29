import copy
import importlib.util
import json
from pathlib import Path

import pytest

ROOT=Path(__file__).resolve().parents[2]
spec=importlib.util.spec_from_file_location('pilot_acceptance',ROOT/'scripts'/'pilot_acceptance.py')
m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)


def test_exact_detection_deferred_and_critical_silent():
    truth=[
        dict(check='1',eligible=True,critical=True,expected='finding',finding_type='stale',reference='fixture'),
        dict(check='2',eligible=True,critical=False,expected='clear',reference='fixture'),
        dict(check='3',eligible=False,critical=True,expected='finding',reference='fixture'),
    ]
    obs=[dict(check='1',outcome='finding',finding_type='stale',reference='report'),
         dict(check='2',outcome='clear',reference='report'),
         dict(check='3',outcome='deferred',reference='report')]
    result=m.quality(truth,obs)
    assert result['precision']==result['recall']==1
    assert result['critical_unresolved']==['3'] and not result['critical_silent_errors']
    assert result['eligible_coverage']==1 and result['eligibility_share']==2/3
    broken=copy.deepcopy(obs);broken[0]['finding_type']='different'
    bad=m.quality(truth,broken)
    assert bad['critical_silent_errors']==['1'] and bad['fp']==bad['fn']==1 and not bad['quality_gate_pass']
    assert m.quality(truth,obs[1:])['critical_silent_errors']==['1']
    with pytest.raises(ValueError):m.quality(truth,obs+obs[:1])


def test_effort_requires_all_stages_and_pairs_no_fake_cost():
    x=json.loads((ROOT/'examples/pilot-acceptance/synthetic-effort.json').read_text())
    report=m.effort(x)
    assert report['kind']=='synthetic_simulation' and not report['human_results']
    assert report['complete_pairs']==2 and report['paired_effort_reduction']==pytest.approx(.417910447761194)
    assert all(p['net_value_after_allocated_recurring_cost'] is None for p in report['projects'])
    incomplete=copy.deepcopy(x);incomplete['projects'][0]['baseline']['events'].pop()
    with pytest.raises(ValueError):m.effort(incomplete)
    overlap=copy.deepcopy(x);overlap['projects'][0]['baseline']['events'][1]['start_s']=0
    with pytest.raises(ValueError):m.effort(overlap)
    failed=copy.deepcopy(x);failed['projects'][0]['baseline']['completed']=False
    assert m.effort(failed)['complete_pairs']==1
    priced=copy.deepcopy(x)
    for pair in priced['projects']:
        for arm in ('baseline','assisted'):
            pair[arm]['allocated_recurring_cost']=10
            for event in pair[arm]['events']:event['labor_cost_per_hour']=30
    assert m.effort(priced)['projects'][0]['net_value_after_allocated_recurring_cost']>0
