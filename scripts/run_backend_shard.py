"""Run one exact complementary backend pytest shard, no new dependency.

Each invocation collects the complete suite with the normal working directory,
then deterministically partitions whole modules; only a fully executed shard
emits its full-collection hash/count and selected/executed counts.
"""
import argparse
from collections import Counter
import hashlib
import json
import os
from pathlib import Path
import sys

import pytest

# Historical hosted timing brackets: early IFC/CAD files have fewer test IDs
# but much more native processing than the later Office/workspace modules.
CUT_AFTER='tests/test_issue_archive_safety.py'
# Hosted runs 52604427614 and 52605753087 showed substantial B imbalance.
# Transfer two measured native-heavy modules together, keeping all other
# assignments and the exact full-collection/aggregate proof unchanged.
MOVED_TO_A=frozenset({
    'tests/test_native_reissue.py',
    'tests/test_specialty_candidate_bridge.py',
})
# Hosted runs 52642200966, 52643545063 and 52644748817:
# A/B pytest seconds 403.61/265.71, 295.08/223.01, 430.15/221.45.
# Move the newly added drawing composer as one whole module to B.
MOVED_TO_B=frozenset({
    'tests/test_drawing_order_composer.py',
})


def shard_for(nodeid):
    module=nodeid.split('::',1)[0]
    return 0 if module not in MOVED_TO_B and (module<=CUT_AFTER or module in MOVED_TO_A) else 1


def partition(nodeids):
    if not nodeids or len(set(nodeids))!=len(nodeids):
        raise ValueError('Empty or duplicate full collection.')
    ordered=sorted(nodeids)
    digest=hashlib.sha256(json.dumps(ordered,ensure_ascii=False,separators=(',',':')).encode()).hexdigest()
    return digest,[[n for n in nodeids if shard_for(n)==i] for i in (0,1)]


class CompleteShard:
    def __init__(self,shard):
        self.shard=shard
        self.digest=None
        self.all_count=0
        self.selected=[]
        self.executed=Counter()
        self.early_deselection=False
        self.partitioning=False
        self.unexpected_outcome=False

    def pytest_deselected(self,items):
        if items and not self.partitioning:
            self.early_deselection=True

    @pytest.hookimpl(trylast=True)
    def pytest_collection_modifyitems(self,config,items):
        if self.early_deselection:
            raise pytest.UsageError('Unexpected test deselection before backend partition.')
        original=[item.nodeid for item in items]
        try:self.digest,groups=partition(original)
        except ValueError as exc:raise pytest.UsageError(str(exc)) from exc
        self.all_count=len(original)
        self.selected=groups[self.shard]
        wanted=set(self.selected)
        if not wanted:
            raise pytest.UsageError('Empty backend shard.')
        discarded=[x for x in items if x.nodeid not in wanted]
        items[:]=[x for x in items if x.nodeid in wanted]
        self.partitioning=True
        try:config.hook.pytest_deselected(items=discarded)
        finally:self.partitioning=False

    def pytest_collection_finish(self,session):
        if self.early_deselection or [x.nodeid for x in session.items]!=self.selected:
            raise pytest.UsageError('Backend shard selection changed after exact partition.')

    def pytest_collectreport(self,report):
        if report.skipped:self.unexpected_outcome=True

    def pytest_runtest_logreport(self,report):
        if report.skipped or getattr(report,'wasxfail',None) is not None:
            self.unexpected_outcome=True
        if report.when=='call':
            if not report.passed:self.unexpected_outcome=True
            self.executed[report.nodeid]+=1

    def complete(self):
        if (not self.digest or not self.selected or self.early_deselection or self.unexpected_outcome
                or self.executed!=Counter(self.selected)):
            raise ValueError('Backend shard did not execute every selected test exactly once, all passing.')
        return {'shard':str(self.shard),'collection_sha256':self.digest,
                'collected':str(self.all_count),'selected':str(len(self.selected)),'executed':str(sum(self.executed.values()))}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--shard',type=int,required=True,choices=(0,1))
    args=parser.parse_args()
    if os.environ.get('PYTEST_ADDOPTS'):
        print('Unexpected PYTEST_ADDOPTS; refuse hidden selection.',file=sys.stderr)
        return 2
    # python -m pytest includes the working directory in sys.path. Preserve
    # that import behavior despite invoking from the sibling scripts folder.
    sys.path.insert(0,str(Path.cwd()))
    plugin=CompleteShard(args.shard)
    result=pytest.main(['-q','-rs','--durations=20'],plugins=[plugin])
    if result!=pytest.ExitCode.OK:return int(result)
    try:record=plugin.complete()
    except ValueError as exc:
        print(str(exc),file=sys.stderr)
        print('Incomplete backend shard diagnostic (not a success proof): '+json.dumps({
            'shard':plugin.shard,'collection_sha256':plugin.digest,'collected':plugin.all_count,
            'selected':len(plugin.selected),'executed_calls':sum(plugin.executed.values())},sort_keys=True),file=sys.stderr)
        return 1
    print('Backend full-collection proof: '+json.dumps(record,sort_keys=True))
    if os.environ.get('GITHUB_OUTPUT'):
        with open(os.environ['GITHUB_OUTPUT'],'a',encoding='utf-8') as target:
            for key,value in record.items():target.write(f'{key}={value}\n')
    return 0


if __name__=='__main__':
    sys.exit(main())
