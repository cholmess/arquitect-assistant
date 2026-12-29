"""Adversarial regressions for explicitly selected stored-value CSV derivative."""
import csv
import io
from zipfile import ZipFile

import pytest

from app.core import release_closure as closure
from app.core.office_literal_register import derive

# Build a plain native XLSX package with the existing pinned openpyxl dependency.
def workbook():
    from openpyxl import Workbook
    w=Workbook();s=w.active
    s.append(['ID','value']);s.append(['X1',32]);s.append(['X2',33])
    out=io.BytesIO();w.save(out);return out.getvalue()

def rewrite(data,old,new,part='xl/worksheets/sheet1.xml'):
    result=io.BytesIO()
    with ZipFile(io.BytesIO(data)) as source,ZipFile(result,'w') as dest:
        for name in source.namelist():
            b=source.read(name)
            if name==part:
                assert old in b
                b=b.replace(old,new,1)
            dest.writestr(name,b)
    return result.getvalue()

def request(fmt='xlsx',ranges=None):
    return {**({'worksheet':'Sheet'} if fmt=='xlsx' else {'delimiter':','}),
            'row_ranges':ranges or [[2,3]],
            'columns':[{'column':'A','label':'ID','kind':'id'},{'column':'B','label':'Value','kind':'literal'}]}

@pytest.mark.parametrize('old,new',[
    (b'<sheetData>',b'<cols><col min="2" max="2" width="0" customWidth="1"/></cols><sheetData>'),
    (b'<row r="2">',b'<row r="2" ht="0" customHeight="1">'),
    (b'defaultRowHeight="15"',b'defaultRowHeight="15" zeroHeight="1"'),
    (b'defaultRowHeight="15"',b'defaultRowHeight="0"'),
    (b'defaultRowHeight="15"',b'defaultRowHeight="15" defaultColWidth="0"'),
    (b'<row r="2">',b'<row r="2" hidden="TRUE">'),
    (b'<sheetData>',b'<cols><col min="1" max="2"/><col min="2" max="3"/></cols><sheetData>'),
    (b'<sheetData>',b'<cols><col min="2" max="2" width="NaN"/></cols><sheetData>'),
    (b'<row r="2">',b'<row r="2" ht="-1">'),
    (b'<row r="2">',b'<row r="2" hidden="1">'),
    (b'<sheetData>',b'<cols><col min="2" max="2" hidden="1"/></cols><sheetData>'),
])
def test_hidden_or_ambiguous_presentation_refuses_entire_selected_slice(old,new):
    with pytest.raises(ValueError):
        derive('test.xlsx',rewrite(workbook(),old,new),request())

@pytest.mark.parametrize('f',[
    b'<f t="array" ref="B1:B3">ROW(B1:B3)</f>',
    b'<f t="dataTable" ref="B1:B3"/>',
    b'<f t="shared" ref="B1:B3" si="0">1+1</f>',
    b'<f t="array">ROW(B1:B3)</f>',
    b'<f t="shared" si="0">1+1</f>',
    b'<f t="dataTable" ref="B1:B0"/>',
    b'<f t="unknown">1</f>',
])
def test_range_anchor_not_selected_but_companion_cache_not_literal(f):
    b=rewrite(workbook(),b'<c r="B1" t="inlineStr"><is><t>value</t></is></c>',b'<c r="B1">'+f+b'<v>1</v></c>')
    with pytest.raises(ValueError):derive('test.xlsx',b,request())

def test_nonselected_formula_is_not_evaluated_or_copied():
    b=rewrite(workbook(),b'<c r="B1" t="inlineStr"><is><t>value</t></is></c>',b'<c r="B1"><f>1+1</f><v>2</v></c>')
    out,r=derive('test.xlsx',b,request())
    assert out==b'ID,Value\nX1,32\nX2,33\n'
    assert r['inventory']['formula_cells_outside_selection']==1

@pytest.mark.parametrize('raw',[
    b'ID,V\nX1,foo"bar\nX2,safe\n',
    b'ID,V\nX1,"foo"x\nX2,safe\n',
    b'ID,V\nX1,"foo\nX2,safe\n',
    b'ID,V\nX1,=SUM(1)\nX2,safe\n',
    b'ID,V\nX1,+1+2\nX2,safe\n',
    'ID,V\nX1,＝1+2\nX2,safe\n'.encode(),
    b'ID,V\nX1,a\nX1,b\n',
    b'ID,V\nX 1,a\nX2,b\n',
])
def test_malformed_formula_or_ambiguous_csv_rejects_entire_slice(raw):
    with pytest.raises(ValueError):derive('test.csv',raw,request('csv'))

def test_ragged_csv_with_escaped_quotes_nonselected_logical_rows_and_exact_provenance():
    b=b'ID,V,Additional\r\nX1,"foo""bar"\r\n,"multiple\nlines",ignored\r\nX2,-12.5,unused,ragged\r\n'
    req=request('csv',[[2,2],[4,4]])
    out,p=derive('test.csv',b,req)
    assert list(csv.reader(io.StringIO(out.decode())))==[['ID','Value'],['X1','foo"bar'],['X2','-12.5']]
    assert p['source_sha256']==closure.sha(b) and p['derived_csv_sha256']==closure.sha(out)
    assert p['selection']==req and p['selection_sha256']==closure.digest(req)
    assert p['source_modified'] is p['derived_register_approved'] is p['source_approval_inferred'] is False
    assert [(r['source_row'],[c['source_coordinate'] for c in r['cells']]) for r in p['cell_provenance']]==[(2,['R2C1','R2C2']),(4,['R4C1','R4C2'])]
    assert p['report_sha256']==closure.digest({k:v for k,v in p.items() if k!='report_sha256'})

@pytest.mark.parametrize('ranges',[[[2,3],[3,3]],[[3,3],[2,2]],[[2,2],[2,2]]])
def test_overlapping_or_unordered_intervals_rejected(ranges):
    with pytest.raises(ValueError):derive('test.csv',b'ID,V\nX1,a\nX2,b\n',request('csv',ranges))

def test_selected_worksheet_table_with_calculated_columns_refuses_plain_cached_values():
    from openpyxl import Workbook
    from openpyxl.worksheet.table import Table,TableColumn,TableFormula
    w=Workbook();s=w.active
    s.append(['ID','value']);s.append(['X1',32]);s.append(['X2',33])
    t=Table(displayName='CalcTable',ref='A1:B3')
    t.tableColumns=[TableColumn(id=1,name='ID'),TableColumn(id=2,name='value',calculatedColumnFormula=TableFormula(attr_text='1+1'))]
    s.add_table(t);out=io.BytesIO();w.save(out)
    with pytest.raises(ValueError):derive('test.xlsx',out.getvalue(),request())

def test_formula_cache_range_outside_explicit_columns_does_not_block_literal_slice():
    b=rewrite(workbook(),b'<row r="1">',b'<row r="1"><c r="C1"><f t="array" ref="C1:C2">ROW(C1:C2)</f><v>1</v></c>')
    out,p=derive('test.xlsx',b,request())
    assert out==b'ID,Value\nX1,32\nX2,33\n' and p['inventory']['formula_cells_outside_selection']==1
