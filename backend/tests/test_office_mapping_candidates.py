import copy,json,io,sys
from pathlib import Path
import pytest
from fastapi.testclient import TestClient
from app.core import office_mapping_candidates as core,release_closure as closure
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT/'scripts'))
from demo_foodservice_substitution import config,generate_inputs

@pytest.fixture(scope='module')
def specimens(tmp_path_factory):
    p=tmp_path_factory.mktemp('candidates')/'inputs';generate_inputs(p);cfg=config();out={}
    for n,m in cfg['mappings'].items():
        b=(p/n).read_bytes();s={'schema':'office-mapping-candidate-request/v1','source_sha256':closure.sha(b),'role':m['role'],'locator':{k:v for k,v in m.items() if k in ('delimiter','worksheet','header_row','table_index')},'contract':cfg['contract'],'aliases':m['aliases'],'units':{f:{k:v for k,v in x.items() if k!='value_column'} for f,x in m['fields'].items()}}
        out[n]=(b,s,m)
    return out

def test_exact_unique_all_three_native_formats_and_actual_ordinary_preview(specimens):
    mappings={};files=[]
    for n,(b,s,m) in specimens.items():
        r=core.inspect(n,b,s);assert r['status']=='unique_literal_candidate_review_required',r
        assert r['candidate']=={'id_column':m['id_column'],'fields':m['fields'],'aliases':m['aliases'],'matched_changes':2}
        assert r['report_sha256']==closure.digest({k:v for k,v in r.items() if k!='report_sha256'})
        assert all(r[k] is False for k in ('authority_inferred','writeability_inferred','mapping_applied'))
        mappings[n]={**s['locator'],'role':s['role'],**{k:v for k,v in r['candidate'].items() if k!='matched_changes'}};files.append((n,b))
    preview=closure.preview(files,s['contract'],mappings);assert len(preview['proposals'])==5 and not preview['blockers']

def csv_case(raw):
    s={'schema':'office-mapping-candidate-request/v1','source_sha256':closure.sha(raw),'role':'schedule','locator':{'delimiter':','},'contract':{'approved':True,'approved_by':'Synthetic','approval_ref':'D-1','changes':[{'id':'A','field':'model','old':'X','new':'Y','unit':'text','required_roles':['schedule']},{'id':'B','field':'model','old':'P','new':'Q','unit':'text','required_roles':['schedule']}]},'aliases':{},'units':{'model':{'fixed_unit':'text'}}}
    return s
@pytest.mark.parametrize('raw',[
 b'ID,AlternID,Model\nA,A,X\nB,B,Q\n', # duplicate viable ID cols
 b'ID,Model,Other\nA,X,X\nB,Q,Q\n', # duplicate viable value cols
 b'ID,Model\nA,X\nA,Y\nB,Q\n', # duplicate ID
 b'ID,Model\nA,X\nC,Q\n', # missing B
 b'ID,Model\nA,WRONG\nB,Q\n', # wrong old/new
 b'ID,Model,Note\nA,X,=1+1\nB,Q,no\n', # formula-like unrelated field
 b'ID,MODEL,model\nA,X,X\nB,Q,Q\n', # duplicate case-insensitive header
])
def test_no_candidate_on_ambiguity_or_unsupported(raw):
    r=core.inspect('input.csv',raw,csv_case(raw));assert r['status']=='review_required' and r['candidate'] is None

def test_explicit_alias_and_fixed_or_column_units():
    b=b'ID,Model,Unit\nALIAS,X,text\nB,Q,text\n';s=csv_case(b);s['aliases']={'A':'ALIAS'};s['units']={'model':{'unit_column':'Unit'}}
    assert core.inspect('input.csv',b,s)['candidate']['fields']['model']=={'value_column':'Model','unit_column':'Unit'}
    s['units']={'model':{'fixed_unit':'mm'}};assert core.inspect('input.csv',b,s)['candidate'] is None
    s['units']={'model':{'fixed_unit':'text'}};s['aliases']={'A':'B'}
    with pytest.raises(ValueError):core.inspect('input.csv',b,s)
    s['aliases']={'C':'ALIAS'}
    with pytest.raises(ValueError):core.inspect('input.csv',b,s)

def test_hidden_formula_and_unknown_change_unit_abstain(specimens):
    from openpyxl import load_workbook
    n='consultant-equipment.xlsx';raw,selection,_=specimens[n]
    for mut in (lambda ws:setattr(ws.row_dimensions[3],'hidden',True),lambda ws:setattr(ws['B3'],'value','=1+1')):
        w=load_workbook(io.BytesIO(raw));mut(w['Equipment']);out=io.BytesIO();w.save(out);b=out.getvalue();s=copy.deepcopy(selection);s['source_sha256']=closure.sha(b)
        assert core.inspect(n,b,s)['candidate'] is None
    bad=copy.deepcopy(selection);bad['units']['unknown']={'fixed_unit':'text'}
    with pytest.raises(ValueError):core.inspect(n,raw,bad)
    bad=copy.deepcopy(selection);bad['source_sha256']='0'*64
    with pytest.raises(ValueError):core.inspect(n,raw,bad)

def test_isolated_route_and_bad_multipart(specimens,monkeypatch):
    from main import app
    n='dealer-quote-export.csv';b,s,_=specimens[n];expected=core.inspect(n,b,s)
    monkeypatch.setattr(core,'inspect',lambda *a:pytest.fail('Parsed source in web process'))
    c=TestClient(app);path='/api/v1/office-format-triage/mapping-candidates'
    r=c.post(path,files={'source':(n,b)},data={'selection':json.dumps(s)});assert r.status_code==200,r.text;assert r.json()==expected
    assert c.post(path,files=[('source',(n,b)),('source',(n,b))],data={'selection':json.dumps(s)}).status_code==422

@pytest.mark.parametrize("mutation",["row_zero","column_zero","default_zero","unlabelled"])
def test_candidate_and_preview_no_hidden_dimension_green(specimens,mutation):
    import zipfile
    from openpyxl import load_workbook
    name="consultant-equipment.xlsx";original,selection,mapping=specimens[name]
    if mutation=="unlabelled":
        w=load_workbook(io.BytesIO(original));s=w["Equipment"];s["F3"]="EXTRA-ID";out=io.BytesIO();w.save(out);raw=out.getvalue()
    else:
        out=io.BytesIO()
        with zipfile.ZipFile(io.BytesIO(original)) as zin,zipfile.ZipFile(out,"w") as zout:
            for info in zin.infolist():
                b=zin.read(info)
                if info.filename=="xl/worksheets/sheet1.xml":
                    if mutation=="row_zero":b=b.replace(b'<row r="3">',b'<row r="3" ht="0" customHeight="1">');assert b'ht="0"' in b
                    elif mutation=="column_zero":b=b.replace(b'<sheetData>',b'<cols><col min="2" max="2" width="0" customWidth="1"/></cols><sheetData>');assert b'width="0"' in b
                    else:b=b.replace(b'<sheetFormatPr ',b'<sheetFormatPr zeroHeight="1" ');assert b'zeroHeight="1"' in b
                zout.writestr(info,b)
        raw=out.getvalue()
    s=copy.deepcopy(selection);s["source_sha256"]=closure.sha(raw)
    r=core.inspect(name,raw,s);assert r["candidate"] is None,r
    if mutation!="unlabelled":
        files=[(n,raw if n==name else b) for n,(b,_,_) in specimens.items()]
        mappings={n:m for n,(_,_,m) in specimens.items()}
        preview=closure.preview(files,s["contract"],mappings)
        assert preview["blockers"],preview


def test_proxy_mapping_candidate_cap_precedes_generic():
    import re
    from app.core.upload_admission import ROUTE_LIMITS,MIB
    config=(ROOT/"deploy/pilot/nginx.conf").read_text()
    path="/api/v1/office-format-triage/mapping-candidates"
    routes=re.findall(r"location ~ (\S+) \{ client_max_body_size (\d+)m;",config)
    assert next(int(cap) for pattern,cap in routes if re.search(pattern,path))==2
    assert ROUTE_LIMITS[path]==2*MIB
