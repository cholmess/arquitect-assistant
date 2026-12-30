import importlib.util
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT=Path(__file__).resolve().parents[2]
spec=importlib.util.spec_from_file_location('run_backend_shard',ROOT/'scripts/run_backend_shard.py')
runner=importlib.util.module_from_spec(spec);spec.loader.exec_module(runner)


def test_whole_module_complement_and_order_independent_full_collection_digest():
    nodeids=['tests/test_anchor.py::test_a[a]', 'tests/test_issue_archive_safety.py::test_b',
             'tests/test_office.py::test_c', 'tests/test_office.py::test_c[1]', 'future/test_any.py::test_new',
             'tests/test_native_reissue.py::test_a', 'tests/test_native_reissue.py::test_b[1]',
             'tests/test_specialty_candidate_bridge.py::test_a', 'tests/test_specialty_candidate_bridge.py::test_b[1]',
             'tests/test_drawing_order_composer.py::test_a', 'tests/test_drawing_order_composer.py::test_b[1]']
    digest,groups=runner.partition(nodeids)
    assert len(digest)==64 and set(groups[0]).isdisjoint(groups[1])
    assert set(groups[0])|set(groups[1])==set(nodeids)
    assert len({runner.shard_for(n) for n in nodeids if 'test_office' in n})==1
    assert runner.MOVED_TO_A=={'tests/test_native_reissue.py','tests/test_specialty_candidate_bridge.py'}
    assert all(runner.shard_for(n)==0 for n in nodeids if n.split('::')[0] in runner.MOVED_TO_A)
    assert runner.MOVED_TO_B=={'tests/test_drawing_order_composer.py'}
    assert runner.MOVED_TO_A.isdisjoint(runner.MOVED_TO_B)
    assert all(runner.shard_for(n)==1 for n in nodeids if n.split('::')[0] in runner.MOVED_TO_B)
    assert all(runner.shard_for(n)==1 for n in nodeids if 'test_office' in n)
    assert all(runner.shard_for(n)==(0 if n.split('::')[0]<=runner.CUT_AFTER else 1)
               for n in nodeids if n.split('::')[0] not in runner.MOVED_TO_A|runner.MOVED_TO_B)
    assert runner.partition(list(reversed(nodeids)))[0]==digest
    with pytest.raises(ValueError):runner.partition(nodeids+[nodeids[0]])
    with pytest.raises(ValueError):runner.partition([])


def fixture_shard():
    shard=runner.CompleteShard(0)
    shard.selected=['tests/test_anchor.py::test_a','tests/test_anchor.py::test_b']
    shard.all_count=3;shard.digest='a'*64
    return shard


def report(nodeid,**overrides):
    return SimpleNamespace(**{'nodeid':nodeid,'when':'call','skipped':False,'passed':True,**overrides})


@pytest.mark.parametrize('failure',['missing','duplicate','skip','xfail','collection_skip','early_deselect','bad_call'])
def test_no_manifest_for_incomplete_duplicate_or_skipped_execution(failure):
    shard=fixture_shard();a,b=shard.selected
    shard.pytest_runtest_logreport(report(a))
    if failure!='missing':shard.pytest_runtest_logreport(report(b))
    if failure=='duplicate':shard.pytest_runtest_logreport(report(a))
    if failure=='skip':shard.pytest_runtest_logreport(report(b,when='setup',skipped=True))
    if failure=='xfail':shard.pytest_runtest_logreport(report(b,when='teardown',wasxfail='synthetic'))
    if failure=='collection_skip':shard.pytest_collectreport(SimpleNamespace(skipped=True))
    if failure=='early_deselect':shard.pytest_deselected([object()])
    if failure=='bad_call':shard.pytest_runtest_logreport(report(b,passed=False))
    with pytest.raises(ValueError,match='every selected test exactly once'):shard.complete()


def test_completed_shard_proof():
    shard=fixture_shard()
    for nodeid in shard.selected:shard.pytest_runtest_logreport(report(nodeid))
    assert shard.complete()=={'shard':'0','collection_sha256':'a'*64,'collected':'3','selected':'2','executed':'2'}
