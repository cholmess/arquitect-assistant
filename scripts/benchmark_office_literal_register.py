"""Offline real CTR literal-slice falsification, no source/output row publication.

OpeningDesign CTR, entire project team attribution, CC BY-SA 4.0:
https://github.com/OpeningDesign/CTR/blob/8bd6f2a27715c863ff729457a2dc433de75b5005/README.md
Only authorized local files with exact pinned digests; no network access.
"""
import csv,hashlib,io,json,sys,time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/"backend"))
from app.core.cad_execution import run
from app.core import release_closure as closure
from openpyxl import load_workbook

PIN={
 "footing.xlsx":("a7c4daf07dda0a7b8eee6d7841b2290c46a4185a95abb5346586f808a87d0204","Transfer/20191007_1800 - from STRUCT - schedules/footing_schedule_grp.xlsx"),
 "doors-before.csv":("cadfd61735706dddde83c1a15a55d808cc31610574ee6f2422a8cf3dfdfa2db8","Transfer/20190815 - from Hardward Consultant/CTR - Door Hardware Index - Sheet1.csv"),
 "doors-markup.csv":("a634c86ae18e3ed978662096ee1c6256e339acfe50c7adc91893bff9334f0b0b","Transfer/20190815 - from Hardward Consultant/CTR - Door Hardware Index - Sheet1 markup done.csv"),
}
FOOTING={"worksheet":"footing_schedule","row_ranges":[[4,15]],"columns":[{"column":"A","label":"MARK","kind":"id"},{"column":"B","label":"W literal","kind":"literal"},{"column":"C","label":"L literal","kind":"literal"},{"column":"D","label":"D literal","kind":"literal"}]}
DOORS={"delimiter":",","row_ranges":[[2,48],[50,64]],"columns":[{"column":"A","label":"Door Numbers","kind":"id"},{"column":"B","label":"HwSet#","kind":"literal"}]}

def data(directory,name):
    b=(directory/name).read_bytes();assert hashlib.sha256(b).hexdigest()==PIN[name][0]
    return b

def extract(name,b,req):
    t=time.perf_counter();r=run("office_literal_register",{"name":name,"selection":req},[b]);seconds=time.perf_counter()-t
    e=r["evidence"];out=r["csv_utf8"].encode()
    assert e["source_sha256"]==closure.sha(b) and e["derived_csv_sha256"]==closure.sha(out)
    assert e["report_sha256"]==closure.digest({k:v for k,v in e.items() if k!="report_sha256"})
    parsed=list(csv.reader(io.StringIO(out.decode(),newline="")))
    assert not e["source_modified"] and not e["derived_register_approved"]
    independent=[]
    if name.endswith(".xlsx"):
        w=load_workbook(io.BytesIO(b),data_only=False,keep_links=False);s=w[req["worksheet"]]
        selected_rows=[i for a,z in req["row_ranges"] for i in range(a,z+1)]
        for i,row in enumerate(e["cell_provenance"]):
            assert row["source_row"]==selected_rows[i]
            values=[]
            for j,v in enumerate(row["cells"]):
                coordinate=req["columns"][j]["column"]+str(selected_rows[i]);assert v["source_coordinate"]==coordinate
                cell=s[coordinate]
                assert cell.data_type=="s" and not any(coordinate in m for m in s.merged_cells.ranges) and not s.row_dimensions[cell.row].hidden
                assert closure.sha(cell.value.encode())==v["value_sha256"]
                values.append(cell.value)
            independent.append(values)
        assert all(__import__("re").fullmatch(r"\d+'-\d+\.\d+\"",v) for row in independent for v in row[1:])
    else:
        source=list(csv.reader(io.StringIO(b.decode("utf-8-sig"),newline=""),delimiter=req["delimiter"],strict=True))
        selected_rows=[i for a,z in req["row_ranges"] for i in range(a,z+1)]
        for i,row in enumerate(e["cell_provenance"]):
            assert row["source_row"]==selected_rows[i]
            values=[]
            for j,v in enumerate(row["cells"],1):
                assert v["source_coordinate"]==f"R{selected_rows[i]}C{j}"
                value=source[selected_rows[i]-1][j-1];assert closure.sha(value.encode())==v["value_sha256"];values.append(value)
            independent.append(values)
    assert parsed[1:]==independent and len({r[0] for r in independent})==len(independent)
    return out,{"source":name,"source_sha256":e["source_sha256"],"derived_csv_sha256":e["derived_csv_sha256"],"selected_rows":e["selected_rows"],
                "selected_cells":e["selected_cells"],"independent_cell_matches":sum(map(len,independent)),"source_inventory":e["inventory"],
                "selection_decisions":{"source":1,"sheet_or_separator":1,"row_intervals":len(req["row_ranges"]),"column_label_bindings":len(req["columns"]),"id_designation":1,"explicit_scope_confirmation":1},
                "machine_seconds":round(seconds,3),"approval_inherited":False}

def run_all(directory):
    sources={k:data(directory,k) for k in PIN}
    results=[];f,r=extract("footing.xlsx",sources["footing.xlsx"],FOOTING);results.append(r)
    before,r=extract("doors-before.csv",sources["doors-before.csv"],DOORS);results.append(r)
    after,r=extract("doors-markup.csv",sources["doors-markup.csv"],DOORS);results.append(r)
    a=list(csv.reader(io.StringIO(sources["doors-before.csv"].decode("utf-8-sig"))))[1:]
    b=list(csv.reader(io.StringIO(sources["doors-markup.csv"].decode("utf-8-sig"))))[1:]
    assert len(a)==len(b)==63 and all(x[:2]==y[:2] for x,y in zip(a,b)) and before==after
    markup_diffs=sum(x[2:]!=y[2:] for x,y in zip(a,b));assert markup_diffs==13
    checks={}
    for label,name,req in [
        ("including_non_token_door","doors-before.csv",{**DOORS,"row_ranges":[[2,64]]}),
        ("including_formula","footing.xlsx",{**FOOTING,"columns":[FOOTING["columns"][0],{"column":"F","label":"Formula not authorized","kind":"literal"}]}),
        ("including_merged_header","footing.xlsx",{**FOOTING,"row_ranges":[[2,3]]})]:
        try:run("office_literal_register",{"name":name,"selection":req},[sources[name]]);raise AssertionError("unexpected derivative")
        except ValueError:checks[label]="whole_selected_scope_blocked"
    assert all(closure.sha(b)==PIN[n][0] for n,b in sources.items())
    return {"scope":"Real project sources from one project, limited literal copying only. User-selected row spans and labels are not professional approval, no numerical conversions or design evaluation. Machine timings not human ROI.",
            "project":"OpeningDesign/CTR@8bd6f2a27715c863ff729457a2dc433de75b5005","license":"CC BY-SA 4.0, entire project team attribution",
            "sources":results,"door_pair":{"source_records":63,"selected_records_per_file":62,"selected_values_unchanged":True,"excluded_non_token_row":49,"markup_only_differences_outside_selected_columns":markup_diffs,"derived_csv_identical":True},"negative_checks":checks}
if __name__=="__main__":print(json.dumps(run_all(Path(sys.argv[1])),indent=2))
