"""Manual literal edit instruction and source re-verification, never writeback."""
import copy,csv,io
from app.core import office_literal_register as literal,office_literal_reverify as replay,release_closure as closure
from app.core.office_format_triage import file_format
from app.core.release_xlsx import safe_numeric

def require(ok,msg):
    if not ok:raise ValueError(msg)
def exact(obj,fields):return isinstance(obj,dict) and set(obj)==set(fields)
def data(name,blob,selection):
    derived,proof=literal.derive(name,blob,selection)
    replay.validate_proof(proof)
    records=list(csv.reader(io.StringIO(derived.decode("utf-8"),newline=""),strict=True))
    require(records[0]==[c["label"] for c in selection["columns"]],"Declared column labels differ.")
    return records[1:],proof

def validate_change(change,selection):
    fields=("approved_declared","approved_by_declared","approval_reference_declared","canonical_id","local_id","field","value_label","unit_binding","old","new","unit")
    require(exact(change,fields) and change["approved_declared"] is True and all(closure.safe_text(change[k]) for k in ("approved_by_declared","approval_reference_declared","old","new","unit"))
            and all(closure.token(change[k]) for k in ("canonical_id","local_id","field")) and change["old"]!=change["new"],"Exact author-declared change required.")
    cols=selection["columns"];labels=[c["label"] for c in cols]
    require(change["value_label"] in labels and cols[labels.index(change["value_label"])]["kind"]=="literal","Target must be an explicitly selected literal column.")
    unit=change["unit_binding"]
    if exact(unit,("unit_label",)):
        require(unit["unit_label"] in labels and cols[labels.index(unit["unit_label"])]["kind"]=="unit","Explicit selected unit column required.")
        return labels.index(change["value_label"]),labels.index(unit["unit_label"])
    require(exact(unit,("fixed_unit_declared",)) and unit["fixed_unit_declared"]==change["unit"],"Explicit fixed unit declaration or selected unit required.")
    require(not any(c["kind"]=="unit" for c in cols),"Fixed unit declaration is not admitted when a unit column is selected; bind the exact unit column.")
    return labels.index(change["value_label"]),None

def propose(name,blob,selection,change):
    values,proof=data(name,blob,selection)
    target,unit=validate_change(change,selection)
    _,_,id_col=literal.validate_request(file_format(name),selection)
    matches=[i for i,r in enumerate(values) if r[id_col]==change["local_id"]]
    require(len(matches)==1,"Exactly one literal local ID in selected scope required.")
    require(change["local_id"]==change["canonical_id"] or not any(r[id_col]==change["canonical_id"] for r in values),"Canonical ID and alias both present; ambiguous target.")
    index=matches[0];row=values[index];coord=proof["cell_provenance"][index]["cells"][target]
    require(row[target]==change["old"],"Literal old value does not match selected source coordinate.")
    require(unit is None or row[unit]==change["unit"],"Literal selected unit disagrees with declaration.")
    require(coord["stored_kind"]!="raw_numeric_lexical" or safe_numeric(change["new"]),"New value is not an admitted exact numeric lexical value for this stored kind.")
    report={"schema":"manual-literal-instruction/v1","status":"manual_edit_instruction_review_required",
            "source_name":name,"source_sha256":proof["source_sha256"],"source_bytes":proof["source_bytes"],
            "selection":copy.deepcopy(selection),"selection_sha256":proof["selection_sha256"],"old_provenance_sha256":proof["report_sha256"],
            "old_derived_csv_sha256":proof["derived_csv_sha256"],"change":copy.deepcopy(change),
            "target":{"source_row":proof["cell_provenance"][index]["source_row"],"source_coordinate":coord["source_coordinate"],
                       "stored_kind":coord["stored_kind"],"old_value_sha256":coord["value_sha256"],"new_value_sha256":closure.sha(change["new"].encode())},
            "selected_cells":proof["selected_cells"],"selected_controls":proof["selected_cells"]-1,
            "unit_evidence":"selected_literal_unit_checked" if unit is not None else "fixed_unit_user_declared_not_source_verified",
            "source_modified":False,"native_writeback_performed":False,"professional_approval_authenticated":False,"whole_source_fidelity_verified":False,
            "limitations":["Manual instruction only for a user-declared change in one exact selected literal cell; no file edited.",
                           "Uniqueness, controls and coordinate are limited to declared selection; no whole-source/header meaning, engineering, authority or professional approval verified.",
                           "Outside-selection formulas, merges, values, relationships and formatting are not verified for preservation. Fixed unit is a user declaration only."]}
    report["instruction_sha256"]=closure.digest(report)
    return report

def verify(old_name,old_blob,new_name,new_blob,instruction_blob):
    instruction=replay.strict_decode(instruction_blob)
    require(isinstance(instruction,dict),"Invalid manual instruction.")
    require("selection" in instruction and "change" in instruction,"Missing declared instruction scope.")
    expected=propose(old_name,old_blob,instruction["selection"],instruction["change"])
    require(replay.canonical(instruction)==replay.canonical(expected),"Instruction does not exactly reproduce from original source.")
    require(file_format(old_name)==file_format(new_name),"Different native source format; no equivalent scope inferred.")
    old_values,old_proof=data(old_name,old_blob,expected["selection"])
    new_values,new_proof=data(new_name,new_blob,expected["selection"])
    target=expected["target"]["source_coordinate"];change=expected["change"]
    require(len(old_values)==len(new_values),"Selected rows changed.")
    changed=[];controls=0
    for old_row,new_row,op,np in zip(old_values,new_values,old_proof["cell_provenance"],new_proof["cell_provenance"]):
        require(op["source_row"]==np["source_row"] and len(old_row)==len(new_row),"Selected coordinates changed.")
        for old,new,oc,nc in zip(old_row,new_row,op["cells"],np["cells"]):
            require(oc["source_coordinate"]==nc["source_coordinate"] and oc["stored_kind"]==nc["stored_kind"],"Selected coordinate or stored kind changed.")
            if oc["source_coordinate"]==target:
                require(old==change["old"] and new==change["new"],"Manual target value not observed at exact original coordinate.")
                changed.append(target)
            else:
                require(old==new and oc["value_sha256"]==nc["value_sha256"],"Unrelated selected control changed; review required.")
                controls+=1
    require(changed==[target] and controls==expected["selected_controls"],"Exact selected target/control count mismatch.")
    report={"schema":"manual-literal-observation/v1","status":"selected_manual_change_observed_review_required",
            "instruction_sha256":expected["instruction_sha256"],"original_source_sha256":old_proof["source_sha256"],"current_source_sha256":new_proof["source_sha256"],
            "original_source_name":old_name,"current_source_name":new_name,"selection_sha256":expected["selection_sha256"],
            "old_provenance_sha256":old_proof["report_sha256"],"new_provenance_sha256":new_proof["report_sha256"],
            "target":expected["target"],"selected_controls_exactly_unchanged":controls,"selected_target_changes_observed":1,
            "source_modified":False,"native_writeback_performed":False,"professional_approval_authenticated":False,"whole_source_fidelity_verified":False,
            "unit_evidence":expected["unit_evidence"],"limitations":expected["limitations"]}
    report["observation_sha256"]=closure.digest(report)
    return report
