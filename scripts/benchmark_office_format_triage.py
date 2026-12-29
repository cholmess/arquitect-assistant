"""Offline exact licensed shape probes; no downloads or source values emitted.

Provide authorized local files named as manifest below. Only aggregate
metadata and literal selected header/ID counts are emitted. None of the
external files is a paired independently approved office release.
"""
import hashlib,json,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/"backend"))
from app.core.cad_execution import run

SOURCES={
 "sports-xlsx.xlsx":("4c08d83a9974b3efb81402730555059d52f20ab949f43b473f08bf64f646d5c4","OpeningDesign/Sports_Complex","c0e96c19005d942e2c42b7099c7074fd51aa7ccd","Transfer/_Archive/20150720 - Door Consultant Markups/Opening Design Intent_Xcel Sports Complex_7-20-15.xlsx"),
 "sports-index.docx":("9868984945c6cae22c0a3316017f2066f9590d485d884d9327e031aed8461b3f","OpeningDesign/Sports_Complex","c0e96c19005d942e2c42b7099c7074fd51aa7ccd","Transfer/_Archive/20150722 - door index and specs from door consultant/7-21-15 Door Index.docx"),
 "sports-spec.docx":("06ad9092bd2f26d06566fe8d0d5f233b6809491479363729f6a238584f7ee51f","OpeningDesign/Sports_Complex","c0e96c19005d942e2c42b7099c7074fd51aa7ccd","Specifications/Division 00/000110OD TABLE OF CONTENTS.docx"),
 "lake-beams.docx":("fb70758d83629a3e49bf3a43527f3ccef5bfb13a0a628ced29e0525407c860ac","OpeningDesign/Lake_Kegonsa_Home","1123f01449659e9a9e42cf83d8f6d9915ba6aa6b","Structural/Beams.docx"),
 "aalseth-dxf.dxf":("7069fd7341982ec1c762024adb6443a87443fb45b6f1ba67ead4715ce025359f","OpeningDesign/Aalseth_Residence","041509c70a5cffc9338f6679d094e98337862902","Models & CAD/BIM/CAD - Linked/impervious_R12.dxf"),
 "reference-csv.csv":("7046ff511089b40b5bc960b18d14de9c169500454ecab1176ef0fb5996b009d7","constructelligence-lab/construction-data","8360338e29f9120f6a71f49dc224581b449e2741","data/measures/waste-factors.csv"),
}
SELECTION={"sports-xlsx.xlsx":{"locator":{"worksheet":"Sheet1","header_row":1}},"sports-index.docx":{"locator":{"table_index":1,"header_row":1}},
           "reference-csv.csv":{"mapping":{"role":"boq","delimiter":",","id_column":"material","fields":{"range_low":{"value_column":"planning_low_percent","fixed_unit":"percent"}},"aliases":{}}}}

def benchmark(directory):
    results=[]
    for name,(sha,repo,commit,path) in SOURCES.items():
        blob=(directory/name).read_bytes()
        assert hashlib.sha256(blob).hexdigest()==sha,name+": source SHA differs"
        r=run("office_format_triage",{"name":name,"selection":SELECTION.get(name,{})},[blob])
        h=r.get("selected_header_or_tags")
        if h:
            # The benchmark does not publish actual header strings or tags.
            h={k:v for k,v in h.items() if k in {"non_literal_or_empty","duplicate_labels","omitted_cells","declared_id_counts"}}
            if "declared_id_counts" in h:h["declared_id_counts"]={k:v for k,v in h["declared_id_counts"].items() if k!="sample_issue_coordinates"}
        results.append({"source":name,"source_sha256":sha,"source_bytes":r["source_bytes"],
                        "license":"CC BY-SA 4.0, attribution entire project team" if repo.startswith("OpeningDesign") else "CC BY 4.0, authored constructelligence-lab reference data",
                        "source_repository":repo,"commit":commit,"path":path,"package":r["package"],"inventory":r["inventory"],
                        "selected_header_summary":h,"mapping_status":r["selected_mapping_check"]["status"],"issues":[x["code"] for x in r["issues"]]})
    return {"scope":"Five real independent project artifacts and one authored construction reference CSV, not a paired authorized package. No actual document reissued. No project artifact demonstrated a reusable native closure mapping.","results":results}
if __name__=="__main__":print(json.dumps(benchmark(Path(sys.argv[1])),indent=2,ensure_ascii=False))
