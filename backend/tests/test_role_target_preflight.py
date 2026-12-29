"""Selected XLSX target kind only; reuse existing isolated triage, no source write."""
import io,json
import pytest
from openpyxl import Workbook
from fastapi import FastAPI
from fastapi.testclient import TestClient
from app.api.office_format_triage import router
from app.core import office_format_triage as triage,release_closure as closure

M={"role":"schedule","worksheet":"Equipos","header_row":2,"id_column":"Código interno","aliases":{"EQ-DOS-04":"DOS-Q4"},"fields":{"referencia_catalogo":{"value_column":"Referencia catálogo","unit_column":"Unidad dato"}}}
T=[{"id":"EQ-DOS-04","field":"referencia_catalogo"}]
def workbook(mode='formula'):
    w=Workbook();s=w.active;s.title='Equipos';s.append(['Título']);s.append(['Código interno','Referencia catálogo','Unidad dato']);s.append(['DOS-Q4','=Catalogo!B2' if mode=='formula' else 'PRIVATE-OLD','texto']);s.append(['DOS-Q8','PRIVATE-OTHER','texto']);other=w.create_sheet('Catalogo');other.append(['ref','name']);other.append(['x','PRIVATE-CACHE'])
    if mode=='other_formula':other['B2']='=1+1'
    if mode=='duplicate':s['A4']='DOS-Q4'
    if mode=='both':s['A4']='EQ-DOS-04'
    if mode=='hidden':s.row_dimensions[3].hidden=True
    if mode=='hidden_col':s.column_dimensions['B'].hidden=True
    if mode=='merged':s.merge_cells('B3:B4')
    b=io.BytesIO();w.save(b);return b.getvalue()

def check(raw,m=M,t=T):return triage.inspect('source.xlsx',raw,{'mapping':m,'targets':t})

def test_actual_formula_readback_no_formula_or_cache_value_leak():
    raw=workbook();r=check(raw);report=r['selected_target_observations']
    assert report['observations']==[{**T[0],'local_id':'DOS-Q4','status':'formula_observed','coordinate':'B3'}]
    assert r['selected_mapping_check']['status']=='mapped_structure_blocked' and 'non_scalar_dependencies' in {i['code'] for i in r['issues']}
    assert r['source_sha256']==closure.sha(raw) and r['selected_mapping_sha256']==closure.digest(M) and report['request_sha256']==closure.digest(T)
    assert report['cell_kind_only'] is True and all(report[k] is False for k in ['formula_evaluated','writeability_verified','required_role_removed'])
    assert 'Catalogo!B2' not in json.dumps(r) and 'PRIVATE-' not in json.dumps(r)

@pytest.mark.parametrize('mode,status,mapped', [('literal','literal_scalar_observed','mapped_structure_verified'),('other_formula','literal_scalar_observed','mapped_structure_blocked'),('duplicate','target_scope_unverified','mapped_structure_blocked'),('both','target_scope_unverified','mapped_structure_blocked'),('hidden','target_scope_unverified','mapped_structure_blocked'),('hidden_col','target_scope_unverified','mapped_structure_blocked'),('merged','target_scope_unverified','mapped_structure_blocked')])
def test_selected_target_does_not_prove_writeability(mode,status,mapped):
    r=check(workbook(mode));o=r['selected_target_observations']['observations'][0];assert o['status']==status;assert o['coordinate']==('B3' if status=='literal_scalar_observed' else None)
    assert r['selected_mapping_check']['status']==mapped

@pytest.mark.parametrize('targets',[[],T*2,[{'id':'EQ-DOS-04','field':'unknown'}],[{'id':'EQ-DOS-04','field':'referencia_catalogo','old':'x'}],[{'id':'EQ DOS','field':'referencia_catalogo'}]])
def test_malformed_targets_rejected(targets):
    with pytest.raises(ValueError):check(workbook(),t=targets)

def test_alias_collision_and_legacy_report_unchanged():
    with pytest.raises(ValueError):check(workbook(),t=T+[{'id':'DOS-Q4','field':'referencia_catalogo'}])
    r=triage.inspect('source.xlsx',workbook(),{'mapping':M});assert 'selected_target_observations' not in r
    csv=b'ID;Value;Unit\nP;OLD;text\n';mapping={'role':'boq','delimiter':';','id_column':'ID','aliases':{},'fields':{'ref':{'value_column':'Value','unit_column':'Unit'}}}
    assert triage.inspect('x.csv',csv,{'mapping':mapping})['selected_mapping_check']['status']=='mapped_structure_verified'
    with pytest.raises(ValueError):triage.inspect('x.csv',csv,{'mapping':mapping,'targets':[{'id':'P','field':'ref'}]})

def test_actual_api_transport_is_bounded_existing_worker():
    app=FastAPI();app.include_router(router);client=TestClient(app);raw=workbook();r=client.post('/inspect',files={'source':('source.xlsx',raw)},data={'selection':json.dumps({'mapping':M,'targets':T})})
    assert r.status_code==200 and r.headers['cache-control']=='no-store' and r.json()==check(raw)


def rewrite_sheet(blob,replace):
    import zipfile
    out=io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(blob)) as z,zipfile.ZipFile(out,'w',zipfile.ZIP_DEFLATED) as w:
        for name in z.namelist():
            original=z.read(name);changed=replace(original) if name=='xl/worksheets/sheet1.xml' else original
            if name=='xl/worksheets/sheet1.xml':assert changed!=original
            w.writestr(name,changed)
    return out.getvalue()

@pytest.mark.parametrize('old,new',[
 (b'<row r="3">',b'<row r="3" ht="0">'),
 (b'<row r="2">',b'<row r="2" hidden="1">'),
 (b'<row r="3">',b'<row r="3" hidden="yes">'),
 (b'<sheetFormatPr baseColWidth="8" defaultRowHeight="15"/>',b'<sheetFormatPr baseColWidth="8" defaultRowHeight="0"/>'),
])
def test_hidden_presentation_never_produces_concrete_target(old,new):
    r=check(rewrite_sheet(workbook('literal'),lambda b:b.replace(old,new)))
    assert r['selected_target_observations']['observations'][0]['status']=='target_scope_unverified'
    assert r['selected_mapping_check']['status']=='mapped_structure_blocked'

@pytest.mark.parametrize('kind',['array','shared','dataTable'])
def test_formula_range_companion_never_reported_literal(kind):
    raw=rewrite_sheet(workbook('formula'),lambda b:b.replace(b'<f>Catalogo!B2</f>',('<f t="'+kind+'" ref="B3:B4"'+(' si="0"' if kind=='shared' else '')+'>Catalogo!B2</f>').encode()))
    m=dict(M,aliases={'EQ-DOS-04':'DOS-Q8'})
    report=check(raw,m)
    assert report['selected_target_observations']['observations'][0]['status']=='target_scope_unverified'
    assert report['selected_target_observations']['observations'][0]['coordinate'] is None
    assert check(raw)['selected_target_observations']['observations'][0]['status']=='formula_observed'

def test_malformed_numeric_not_reported_literal_and_no_value_leaked():
    raw=rewrite_sheet(workbook('literal'),lambda b:b.replace(b'<c r="B3" t="inlineStr"><is><t>PRIVATE-OLD</t></is></c>',b'<c r="B3" t="n"><v>NOTNUM</v></c>'))
    r=check(raw);assert r['selected_target_observations']['observations'][0]['status']=='nonliteral_or_empty_observed'
    assert 'NOTNUM' not in json.dumps(r) and r['selected_mapping_check']['status']=='mapped_structure_blocked'

def test_formula_without_valid_range_master_abstains():
    for replacement in (b'<f t="array">Catalogo!B2</f>',b'<f t="shared" si="3"/>',b'<f>Catalogo!B2</f><f>1+1</f>'):
        raw=rewrite_sheet(workbook('formula'),lambda b:b.replace(b'<f>Catalogo!B2</f>',replacement))
        assert check(raw)['selected_target_observations']['observations'][0]['status']=='target_scope_unverified'
