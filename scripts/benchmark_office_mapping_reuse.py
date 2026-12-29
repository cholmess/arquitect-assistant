"""Synthetic repeated retail releases; mapping-effort proxy, not human ROI."""
import json,sys,time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path[:0]=[str(ROOT/"backend"),str(ROOT/"backend"/"tests")]
from test_office_mapping_profile import release,emitted
from app.core import office_mapping_profile as p,release_ledger as ledger


def run():
    files,c,m,_=release("INITIAL","MODEL-A","MODEL-B")
    first=emitted(files,c,m)
    t=time.perf_counter();candidate=p.candidate(first);seconds=time.perf_counter()-t
    assert candidate["profile"]
    profile=candidate["profile"];raw=json.dumps(profile).encode()
    repeats=[]
    for i in range(1,4):
        files,c,m,select=release(f"REPEAT-{i}","MODEL-C","MODEL-D")
        t=time.perf_counter();proposal=p.apply(raw,files,select);elapsed=time.perf_counter()-t
        assert proposal["mappings"]==m and proposal["new_contract_required"]
        # Each release supplies its own explicit synthetic contract and fresh
        # new proposal confirmation; profile never transfers approval.
        output=emitted(files,c,proposal["mappings"])
        _,verification=ledger.closure_contents(output)
        assert not verification["blockers"] and not verification["proposals"] and len(verification["coverage"])==4
        assert p.candidate(output)["profile"]==profile
        repeats.append({"release":i,"profile_apply_seconds":round(elapsed,3),"roles_reverified":len(proposal["observations"]),
                        "mapping_effort_proxy":proposal["effort_proxy"],"actual_output_cells_rechecked":len(verification["coverage"]),
                        "new_approval_and_confirmation_required":True,"same_portable_profile":True})
    return {"scope":"Synthetic repeated retail template; software inspection time and count of reused mapping decisions, not human effort or ROI.",
            "profile_sha256":profile["profile_sha256"],"candidate_seconds":round(seconds,3),"repeats":repeats}
if __name__=="__main__":print(json.dumps(run(),indent=2))
