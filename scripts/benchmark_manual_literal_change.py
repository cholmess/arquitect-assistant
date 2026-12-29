"""Read-only licensed CTR pair: hypothetical instruction, unchanged pair refuses."""
import csv,io,json,sys,time
from pathlib import Path
from benchmark_office_literal_register import PIN,DOORS
from app.core import manual_literal_change as manual,office_literal_register as literal,office_literal_reverify as replay,release_closure as closure

def run(before,markup):
    a=Path(before).read_bytes();b=Path(markup).read_bytes()
    assert closure.sha(a)==PIN["doors-before.csv"][0] and closure.sha(b)==PIN["doors-markup.csv"][0]
    # Benchmark explicitly designates the first source record in an already
    # declared scope; no production inference and no actual authorization.
    independent=list(csv.reader(io.StringIO(a.decode("utf-8-sig"),newline=""),strict=True))
    row=independent[DOORS["row_ranges"][0][0]-1]
    change={"approved_declared":True,"approved_by_declared":"HYPOTHETICAL SYNTHETIC TEST ONLY - NO PROJECT AUTHORITY",
            "approval_reference_declared":"NOT A REAL CHANGE ORDER","canonical_id":row[0],"local_id":row[0],"field":"hardware_set",
            "value_label":"HwSet#","unit_binding":{"fixed_unit_declared":"text"},"unit":"text","old":row[1],"new":"SYNTHETIC-DO-NOT-APPLY"}
    t=time.perf_counter();p=manual.propose("doors-before.csv",a,DOORS,change);proposal_seconds=time.perf_counter()-t
    assert p["target"]["source_coordinate"]=="R2C2" and p["target"]["old_value_sha256"]==closure.sha(row[1].encode())
    assert p["selected_cells"]==124 and p["selected_controls"]==123
    old_csv,old_proof=literal.derive("doors-before.csv",a,DOORS);new_csv,new_proof=literal.derive("doors-markup.csv",b,DOORS)
    assert old_csv==new_csv
    t=time.perf_counter()
    try:manual.verify("doors-before.csv",a,"doors-markup.csv",b,replay.canonical(p))
    except ValueError as e:
        assert "target value not observed" in str(e);blocked=True
    else:raise AssertionError("unchanged real revision must not verify hypothetical edit")
    print(json.dumps({"source_license":"CC BY-SA 4.0 entire OpeningDesign CTR project team","source_repository":"https://github.com/OpeningDesign/CTR/blob/8bd6f2a27715c863ff729457a2dc433de75b5005/README.md",
                      "source_sha256s":[closure.sha(a),closure.sha(b)],"selected_cells":124,"selected_controls":123,"unit_status":p["unit_evidence"],
                      "hypothetical_instruction_eligible":True,"actual_project_change_authorized":False,"selected_values_same_in_markup":True,
                      "unchanged_real_pair_rejected_hypothetical_observation":blocked,"proposal_seconds":proposal_seconds,"negative_replay_seconds":time.perf_counter()-t,
                      "no_source_modified":True,"no_raw_values_published":True},indent=2))
if __name__=="__main__":run(*sys.argv[1:])
