"""Run one exact three-way complementary backend pytest shard, no new dependency.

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

# Balancing estimates only; these never decide whether a test runs.
# Latest observed hosted run 52658816720: 686 A IDs in 594.29s,
# 1236 B IDs in 491.74s, with reported slowest-20 totals 140.54s/150.32s.
# Rounded residual per-test weight after subtracting those phase times.
SHARD_COUNT=3
HISTORICAL_A_CUT='tests/test_issue_archive_safety.py'
HISTORICAL_A_EXTRAS=frozenset({'tests/test_native_reissue.py','tests/test_specialty_candidate_bridge.py'})
HISTORICAL_B_EXTRAS=frozenset({'tests/test_drawing_order_composer.py'})
# Reported top-20 phase sums from the historical run, plus 13 rounded
# underweight adjustments from hosted PR106/107/108 repeated slow phases
# normalized by per-job median repeated-phase speed. These estimates do not
# decide coverage; add the existing conservative residual for every ID.
OBSERVED_SLOW_MS={
    'tests/test_ordinary_native_training.py': 9600,
    'tests/test_office_floor_revision.py': 17400,
    'tests/test_office_floor_demo.py': 7200,
    'tests/test_neutral_stationery_starter.py': 7900,
    'tests/test_native_draft_receipt_inspection.py': 8200,
    'tests/test_mixed_historical_current_review_cli.py': 41900,
    'tests/test_mixed_historical_current_review.py': 45500,
    'tests/test_local_mixed_revision_portal.py': 8900,
    'tests/test_distinct_native_source_roles.py': 24900,
    'tests/test_disjoint_standalone_native.py': 12200,
    'tests/test_declared_link_witness.py': 14400,
    'tests/test_combined_native_stationery.py': 11190,
    'tests/test_declared_ifc_literal_tags_cli.py': 10790,
    'tests/test_drawing_production_work_order.py': 21900,
    'tests/test_native_reissue.py': 7970,
    'tests/test_declared_ifc_native.py': 19460,
    'tests/test_full_contract_operator_receipt_inspector.py': 7730,
    'tests/test_ifc_cross_guid.py': 7650,
    'tests/test_contract_full_reissue.py': 7480,
    'tests/test_documentary_work_order_composer.py': 6550,
    'tests/test_ifc_product_closure.py': 6360,
    'tests/test_contract_full_operator.py': 11190,
    'tests/test_declared_ifc_literal_tags.py': 13600,
    'tests/test_documentary_work_order.py': 5600,
    'tests/test_guided_release_independent.py': 5570,
    'tests/test_foodservice_substitution_demo.py': 5540,
    'tests/test_local_drawing_composer.py': 33780,
    'tests/test_mixed_native_composer.py': 23960,
    'tests/test_mixed_native_training.py': 10330,
    'tests/test_drawing_order_composer.py': 32900,
    'tests/test_native_pdf_vectors.py': 7520,
    'tests/test_local_work_order_portal_independent.py': 7290,
    'tests/test_native_reissue_numeric_roundtrip.py': 5950,
    'tests/test_local_work_order_portal.py': 4960,
    'tests/test_native_pdf_review_policy.py': 4230,
    'tests/test_sheet_profile.py': 4150,
    'tests/test_selected_space_draft.py': 4140,
    'tests/test_local_portal_composer.py': 4060,
    'tests/test_space_membership_worklist.py': 3730,
    'tests/test_receipt_inspector.py': 3320,
}

# New modules absent from that hosted run: local focused suite wall observations
# (mixed plan revision 24/134.27s, selected revision 25/89.66s across two
# modules, selected native 16/25.38s, selected portal 5/18.92s).
# Rounded per-ID proxies include setup; cross-host timings are NOT forecasts.
LOCAL_WEIGHT_MS_PER_ID={
    'tests/test_mixed_plan_revision.py': 5600,
    'tests/test_large_selected_ifc_native_revision.py': 3600,
    'tests/test_large_selected_ifc_native_revision_cli.py': 3600,
    'tests/test_large_selected_ifc_native.py': 1600,
    'tests/test_local_large_selected_portal.py': 3800,
}


def module_weight(module, count):
    if module in LOCAL_WEIGHT_MS_PER_ID:return count*LOCAL_WEIGHT_MS_PER_ID[module]
    historical_a=module not in HISTORICAL_B_EXTRAS and (module<=HISTORICAL_A_CUT or module in HISTORICAL_A_EXTRAS)
    return count*(680 if historical_a else 280)+OBSERVED_SLOW_MS.get(module,0)


def partition(nodeids):
    if not nodeids or len(set(nodeids))!=len(nodeids):
        raise ValueError('Empty or duplicate full collection.')
    ordered=sorted(nodeids)
    digest=hashlib.sha256(json.dumps(ordered,ensure_ascii=False,separators=(',',':')).encode()).hexdigest()
    counts=Counter(n.split('::',1)[0] for n in nodeids)
    # Deterministic greedy longest-estimated-module first. Never split a
    # module or consult timing at runtime; every collected ID has one owner.
    loads=[0]*SHARD_COUNT
    owners={}
    for module in sorted(counts,key=lambda m:(-module_weight(m,counts[m]),m)):
        shard=min(range(SHARD_COUNT),key=lambda i:(loads[i],i))
        owners[module]=shard
        loads[shard]+=module_weight(module,counts[module])
    return digest,[[n for n in nodeids if owners[n.split('::',1)[0]]==i] for i in range(SHARD_COUNT)]


def partition_digest(groups):
    return hashlib.sha256(json.dumps([sorted(g) for g in groups],ensure_ascii=False,separators=(',',':')).encode()).hexdigest()


class CompleteShard:
    def __init__(self,shard):
        self.shard=shard
        self.digest=None
        self.partition_digest=None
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
        self.partition_digest=partition_digest(groups)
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
        if (not self.digest or not self.partition_digest or not self.selected or self.early_deselection or self.unexpected_outcome
                or self.executed!=Counter(self.selected)):
            raise ValueError('Backend shard did not execute every selected test exactly once, all passing.')
        return {'shard':str(self.shard),'collection_sha256':self.digest,
                'partition_sha256':self.partition_digest,'shard_count':str(SHARD_COUNT),
                'collected':str(self.all_count),'selected':str(len(self.selected)),'executed':str(sum(self.executed.values()))}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--shard',type=int,required=True,choices=range(SHARD_COUNT))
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
