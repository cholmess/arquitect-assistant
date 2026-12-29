import io,json
import pytest
from openpyxl import Workbook
from app.core import manual_literal_change as manual,release_closure as closure,office_literal_reverify as replay

SCOPE={"worksheet":"Equipment","row_ranges":[[3,4]],"columns":[{"column":"A","label":"Mark","kind":"id"},{"column":"B","label":"Model","kind":"literal"},{"column":"C","label":"Unit","kind":"unit"},{"column":"D","label":"Control","kind":"literal"}]}
CHANGE={"approved_declared":True,"approved_by_declared":"SYNTH-OPERATOR","approval_reference_declared":"SYNTH-TEST","canonical_id":"EQ-1","local_id":"L-01","field":"model","value_label":"Model","unit_binding":{"unit_label":"Unit"},"unit":"text","old":"OLD-A","new":"NEW-A"}

def workbook(value="OLD-A",case=None):
    w=Workbook();s=w.active;s.title="Equipment";s.append(["Synthetic office schedule"]);s.merge_cells("A1:E1");s.append(["ID","Model","Unit","Control","Outside formula"])
    s.append(["L-01",value,"text","KEEP-1","=1+2"]);s.append(["L-02","OLD-B","text","KEEP-2","=2+3"])
    if case=="control":s["D4"]="OTHER"
    elif case=="unit":s["C3"]="other"
    elif case=="duplicate":s["A4"]="L-01"
    elif case=="alias":s["A4"]="EQ-1"
    elif case=="shift":s.insert_rows(3)
    elif case=="formula":s["B3"]="=1+2"
    elif case=="hidden":s.row_dimensions[3].hidden=True
    elif case=="merge":s.merge_cells("B3:B4")
    elif case=="outside":s["E3"]="=3+7"
    elif case=="type":s["B3"]=42
    buf=io.BytesIO();w.save(buf);return buf.getvalue()

def test_exact_independent_revised_workbook_and_scope_bound_controls():
    old=workbook();new=workbook("NEW-A","outside")
    p=manual.propose("original.xlsx",old,SCOPE,CHANGE)
    assert p["target"]["source_coordinate"]=="B3" and p["selected_controls"]==7
    assert p["unit_evidence"]=="selected_literal_unit_checked"
    assert p["source_sha256"]==closure.sha(old)
    r=manual.verify("original.xlsx",old,"revision.xlsx",new,replay.canonical(p))
    assert r["selected_controls_exactly_unchanged"]==7 and r["selected_target_changes_observed"]==1
    assert r["current_source_sha256"]==closure.sha(new)
    assert not any(r[k] for k in ("source_modified","native_writeback_performed","professional_approval_authenticated","whole_source_fidelity_verified"))
    assert r["observation_sha256"]==closure.digest({k:v for k,v in r.items() if k!="observation_sha256"})

@pytest.mark.parametrize("case",["control","unit","duplicate","shift","formula","hidden","merge","type","alias"])
def test_refuse_revised_unsafe_or_unrelated_selected_changes(case):
    old=workbook();p=manual.propose("original.xlsx",old,SCOPE,CHANGE)
    with pytest.raises(ValueError):manual.verify("original.xlsx",old,"revision.xlsx",workbook("NEW-A",case),replay.canonical(p))

@pytest.mark.parametrize("case",["duplicate","formula","hidden","merge","alias"])
def test_no_instruction_for_unsafe_original(case):
    with pytest.raises(ValueError):manual.propose("original.xlsx",workbook(case=case),SCOPE,CHANGE)

def test_rehashed_instruction_change_refused():
    old=workbook();p=manual.propose("original.xlsx",old,SCOPE,CHANGE);p["professional_approval_authenticated"]=True
    p.pop("instruction_sha256");p["instruction_sha256"]=closure.digest(p)
    with pytest.raises(ValueError,match="exactly reproduce"):manual.verify("original.xlsx",old,"revision.xlsx",workbook("NEW-A"),replay.canonical(p))

def test_fixed_declared_csv_unit_not_source_verified_and_unchanged_target_fails():
    s={"delimiter":",","row_ranges":[[2,3]],"columns":[{"column":"A","label":"Mark","kind":"id"},{"column":"B","label":"Model","kind":"literal"}]}
    c={**CHANGE,"unit_binding":{"fixed_unit_declared":"text"}}
    a=b"ID,Model\nL-01,OLD-A\nL-02,OLD-B\n";b=b"ID,Model\nL-01,NEW-A\nL-02,OLD-B\n"
    p=manual.propose("original.csv",a,s,c)
    assert p["target"]["source_coordinate"]=="R2C2" and p["unit_evidence"]=="fixed_unit_user_declared_not_source_verified"
    assert manual.verify("original.csv",a,"new.csv",b,replay.canonical(p))["selected_controls_exactly_unchanged"]==3
    with pytest.raises(ValueError,match="target value not observed"):manual.verify("original.csv",a,"new.csv",a,replay.canonical(p))

def test_original_bytes_name_and_approval_declaration_exact():
    old=workbook();p=manual.propose("original.xlsx",old,SCOPE,CHANGE)
    with pytest.raises(ValueError,match="exactly reproduce"):manual.verify("renamed.xlsx",old,"new.xlsx",workbook("NEW-A"),replay.canonical(p))
    with pytest.raises(ValueError):manual.propose("original.xlsx",old,SCOPE,{**CHANGE,"approved_declared":False})

def test_cli_manual_only_exclusive_output(tmp_path):
    import subprocess,sys
    from pathlib import Path
    cli=Path(__file__).resolve().parents[2]/"scripts"/"manual_literal_change.py"
    old=tmp_path/"original.xlsx";new=tmp_path/"revision.xlsx";declaration=tmp_path/"declaration.json";instruction=tmp_path/"instruction.json";observation=tmp_path/"observation.json"
    old.write_bytes(workbook());new.write_bytes(workbook("NEW-A","outside"))
    before=(old.read_bytes(),new.read_bytes());declaration.write_bytes(replay.canonical({"selection":SCOPE,"change":CHANGE}))
    args=[sys.executable,str(cli),"propose",str(old),str(declaration),"--output",str(instruction)]
    r=subprocess.run(args,capture_output=True,timeout=30);assert r.returncode==0,r.stderr
    r=subprocess.run([sys.executable,str(cli),"verify",str(old),str(new),str(instruction),"--output",str(observation)],capture_output=True,timeout=30);assert r.returncode==0,r.stderr
    output=json.loads(observation.read_bytes());assert output["selected_controls_exactly_unchanged"]==7 and not output["professional_approval_authenticated"]
    assert (old.read_bytes(),new.read_bytes())==before
    saved=instruction.read_bytes();assert subprocess.run(args,capture_output=True,timeout=30).returncode!=0 and instruction.read_bytes()==saved

def test_numeric_lexical_new_incompatible_abstains_before_manual_instruction():
    from tests.test_office_literal_register import workbook as numeric_workbook,req
    c={**CHANGE,"canonical_id":"EQ-1","local_id":"EQ-1","old":"2","new":"not-numeric","value_label":"Valor literal","unit":"m","unit_binding":{"unit_label":"Unidad"}}
    with pytest.raises(ValueError,match="numeric lexical"):manual.propose("original.xlsx",numeric_workbook(),req(),c)

@pytest.mark.parametrize("unit",["m","text"])
def test_fixed_unit_cannot_bypass_explicit_selected_unit_column(unit):
    c={**CHANGE,"unit_binding":{"fixed_unit_declared":unit},"unit":unit}
    with pytest.raises(ValueError,match="Fixed unit declaration is not admitted"):
        manual.propose("original.xlsx",workbook(),SCOPE,c)


def test_source_replacement_with_identical_selected_literals_is_stale():
    old=workbook();p=manual.propose("original.xlsx",old,SCOPE,CHANGE)
    replaced=workbook(case="outside")
    assert old!=replaced
    # A different source is not the approved original, even if literal values
    # in every selected cell were unchanged.
    with pytest.raises(ValueError,match="exactly reproduce"):
        manual.verify("original.xlsx",replaced,"revision.xlsx",workbook("NEW-A"),replay.canonical(p))


@pytest.mark.parametrize("alter",[
    lambda p:p["target"].update(source_coordinate="B4",source_row=4),
    lambda p:p.update(selected_controls=6),
    lambda p:p.update(old_provenance_sha256="0"*64),
])
def test_resealed_scope_conflict_rejected_against_original_bytes(alter):
    old=workbook();p=manual.propose("original.xlsx",old,SCOPE,CHANGE)
    alter(p);p.pop("instruction_sha256");p["instruction_sha256"]=closure.digest(p)
    with pytest.raises(ValueError,match="exactly reproduce"):
        manual.verify("original.xlsx",old,"revision.xlsx",workbook("NEW-A"),replay.canonical(p))


def test_cli_fifo_is_rejected_without_waiting_for_writer(tmp_path):
    import os,sys,subprocess
    from pathlib import Path
    fifo=tmp_path/"input.xlsx";os.mkfifo(fifo)
    declaration=tmp_path/"declaration.json";declaration.write_bytes(replay.canonical({"selection":SCOPE,"change":CHANGE}))
    output=tmp_path/"instruction.json"
    cli=Path(__file__).resolve().parents[2]/"scripts"/"manual_literal_change.py"
    cmd=[sys.executable,str(cli),"propose",str(fifo),str(declaration),"--output",str(output)]
    result=subprocess.run(cmd,capture_output=True,timeout=5)
    assert result.returncode!=0 and b"Bounded regular file required" in result.stderr and not output.exists()
