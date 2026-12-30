"""The old fixed fixture and new expanded role scope are separate witnesses."""
import asyncio,hashlib,json,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT/'scripts'))
from benchmark_all_discipline_contract import spec,run,LEGACY_DISCIPLINES,EXPANDED_DISCIPLINES


def test_historical_fixture_stays_exact_and_expanded_scope_is_explicit():
    old=spec(LEGACY_DISCIPLINES);new=spec(EXPANDED_DISCIPLINES)
    assert spec()==old
    assert hashlib.sha256(json.dumps(old,sort_keys=True,separators=(',',':')).encode()).hexdigest()=='76486c648f95f157489f1c16f583cbe1eae9dde0e386c22cd298312b39e1081e'
    assert len(old['operations'])==40 and len(new['operations'])==56
    assert {o['discipline'] for o in old['operations']}==LEGACY_DISCIPLINES
    assert {o['discipline'] for o in new['operations']}==EXPANDED_DISCIPLINES
    assert EXPANDED_DISCIPLINES-LEGACY_DISCIPLINES=={'calefaccion','ventilacion','gas','telecomunicaciones'}
    # Preserve existing operation IDs in the historical sorted fixture.
    assert next(o for o in old['operations'] if o['level']=='L1' and o['discipline']=='electricidad' and o['kind']=='polyline')['id']=='L1-S3-P'


def test_actual_expanded_14_role_api_initial_and_deltas(capsys):
    asyncio.run(run(EXPANDED_DISCIPLINES));report=json.loads(capsys.readouterr().out)
    assert set(report['supported_disciplines'])==EXPANDED_DISCIPLINES
    assert {k:report['initial'][k] for k in ('sheets','dxf_entities','pdf_path_occurrences','pdf_labels')}=={'sheets':28,'dxf_entities':108,'pdf_path_occurrences':164,'pdf_labels':54}
    assert report['specialty_only_delta']['sheets']==2 and report['specialty_only_delta']['unchanged_prior_artifact_bytes']==52
    assert report['architecture_L1_delta']['sheets']==14 and report['architecture_L1_delta']['unchanged_L2_artifact_bytes']==28
    assert report['changed_frame_requires_all_sheets'] and report['stale_confirmation_rejected'] and not report['professional_approval']
