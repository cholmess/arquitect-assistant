"""Explicit literal derivatives are separate, never native edits or approvals."""
import csv,io,json,zipfile
import pytest
from openpyxl import Workbook,load_workbook
from fastapi import FastAPI
from fastapi.testclient import TestClient
from app.api.office_format_triage import router
from app.core import office_literal_register as reg,release_closure as closure


def workbook(case=None):
    w=Workbook();s=w.active;s.title="Tabla"
    s.append(["Título independiente"]);s.merge_cells("A1:D1")
    s.append(["ID","Valor","Unidad","Contexto"])
    s.append(["EQ-1",2,"m","=1+2"]);s.append(["EQ-2",3.5,"m","=1+2"])
    s["B3"].number_format="0.00"
    if case=="formula":s["B3"]="=1+1"
    if case=="merge":s.merge_cells("B3:B4")
    if case=="hidden_row":s.row_dimensions[3].hidden=True
    if case=="hidden_col":s.column_dimensions["B"].hidden=True
    if case=="blank":s["B3"]=None
    if case=="dup":s["A4"]="EQ-1"
    if case=="date":s["B3"].number_format="yyyy-mm-dd"
    if case=="protection":s.protection.sheet=True
    if case=="unicode_formula":s["B3"]="＝2+2"
    b=io.BytesIO();w.save(b);return b.getvalue()

def req():
    return {"worksheet":"Tabla","row_ranges":[[3,4]],"columns":[{"column":"A","label":"Equipo","kind":"id"},{"column":"B","label":"Valor literal","kind":"literal"},{"column":"C","label":"Unidad","kind":"unit"}]}

def test_exact_literal_rectangle_excludes_title_merge_and_formulas_no_rewrite():
    source=workbook();before=closure.sha(source)
    csv_bytes,r=reg.derive("source.xlsx",source,req())
    assert csv_bytes==b"Equipo,Valor literal,Unidad\nEQ-1,2,m\nEQ-2,3.5,m\n"
    assert r["source_sha256"]==closure.sha(source)==before and r["derived_csv_sha256"]==closure.sha(csv_bytes)
    assert r["selection_sha256"]==closure.digest(req()) and r["report_sha256"]==closure.digest({k:v for k,v in r.items() if k!="report_sha256"})
    assert r["inventory"]["formula_cells_outside_selection"]==2 and r["inventory"]["merged_ranges_outside_selection"]==1
    assert not r["source_modified"] and not r["derived_register_approved"] and not r["source_approval_inferred"]
    assert r["selected_rows"]==2 and r["selected_cells"]==6
    rows=list(csv.reader(io.StringIO(csv_bytes.decode())))
    independent=load_workbook(io.BytesIO(source),data_only=False)["Tabla"]
    for row in r["cell_provenance"]:
        for cell in row["cells"]:
            coord=cell["source_coordinate"]; value=rows[row["output_row"]-1][cell["output_column"]-1]
            assert str(independent[coord].value)==value and closure.sha(value.encode())==cell["value_sha256"]
    assert r["cell_provenance"][0]["cells"][1]["stored_kind"]=="raw_numeric_lexical" # no 2.00 display reconstruction


@pytest.mark.parametrize("case",["formula","merge","hidden_row","hidden_col","blank","dup","date","protection","unicode_formula"])
def test_any_selected_nonliteral_hidden_or_duplicate_abstains(case):
    with pytest.raises(ValueError):reg.derive("source.xlsx",workbook(case),req())


def test_csv_disjoint_selection_only_explicit_skipped_row_no_unit_guess():
    src=b"ID;Model;;\nEQ-1;A;;NOTE\nBAD ID;B;;NOTE\nEQ-3;C;;NOTE\n"
    request={"delimiter":";","row_ranges":[[2,2],[4,4]],"columns":[{"column":"A","label":"Equipo","kind":"id"},{"column":"B","label":"Modelo literal","kind":"literal"}]}
    data,r=reg.derive("real-like.csv",src,request)
    assert data==b"Equipo,Modelo literal\nEQ-1,A\nEQ-3,C\n"
    assert r["source_sha256"]==closure.sha(src) and r["no_unit_conversion"]
    assert [x["source_row"] for x in r["cell_provenance"]]==[2,4]
    assert "NOTE" not in json.dumps(r) and "NOTE" not in data.decode()
    with pytest.raises(ValueError,match="fila seleccionada 3"):reg.derive("source.csv",src,{**request,"row_ranges":[[2,4]]})


@pytest.mark.parametrize("request_patch",[
    {"row_ranges":[[4,4],[3,3]]},{"row_ranges":[[3,4],[4,5]]},{"row_ranges":[[0,2]]},{"row_ranges":[[3,5]]},
    {"columns":[{"column":"A","label":"ID","kind":"id"},{"column":"A","label":"Value","kind":"literal"}]},
    {"columns":[{"column":"A","label":"ID","kind":"id"},{"column":"B","label":"id","kind":"literal"}]},
    {"columns":[{"column":"A","label":"=evil","kind":"id"},{"column":"B","label":"Val","kind":"literal"}]},
    {"columns":[{"column":"A","label":"ID","kind":"literal"},{"column":"B","label":"Val","kind":"literal"}]},
])
def test_selection_contract_fail_closed(request_patch):
    with pytest.raises(ValueError):reg.derive("source.xlsx",workbook(),{**req(),**request_patch})


def test_api_worker_isolated_and_no_partial_output(monkeypatch):
    def impossible(*a,**k):raise AssertionError("native decoder called in web process")
    monkeypatch.setattr(reg,"derive",impossible)
    app=FastAPI();app.include_router(router,prefix="/api/v1/office-format-triage")
    client=TestClient(app);url="/api/v1/office-format-triage/derive"
    r=client.post(url,files={"source":("source.xlsx",workbook())},data={"selection":json.dumps(req())})
    assert r.status_code==200 and r.headers["cache-control"]=="no-store",r.text
    assert r.json()["evidence"]["selected_cells"]==6 and r.json()["csv_utf8"].startswith("Equipo,")
    bad=client.post(url,files={"source":("source.xlsx",workbook("formula"))},data={"selection":json.dumps(req())})
    assert bad.status_code==422 and "csv_utf8" not in bad.json()
    assert client.post(url,files={"source":("big.csv",b"a"*(closure.MAX_BYTES+1))},data={"selection":json.dumps({})}).status_code==413
    assert client.post(url,files={"source":("source.xlsx",workbook())},data={"selection":'{"worksheet":"A","worksheet":"B"}'}).status_code==422
