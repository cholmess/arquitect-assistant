import copy,json
import pytest
from app.core import document_review_declarations as core, release_ledger as ledger,issue_gate
from tests.test_release_review_package import inputs
from tests.test_release_ledger import rehash_json

@pytest.fixture(scope='module')
def original():return inputs()[0]

def declared(blobs,decision='reviewed_content_declared'):
    t=core.template(*blobs)
    for r in t['rows']:
        r.update(reviewer_declared='Synthetic reviewer',date_declared='2026-12-29',decision=decision,note='Synthetic human note, no technical approval',evidence_ref_declared='Reference in local review notebook, row 1',evidence_locators_declared=r['source_locators'][:1])
    return t

@pytest.mark.parametrize('decision',core.DECISIONS)
def test_exact_repeat_and_received_only_decisions(original,decision,monkeypatch):
    monkeypatch.setattr(issue_gate,'verify',lambda *a,**k:pytest.fail('Original gate drawings not supplied'))
    d=core.canonical(declared(original,decision));raw=core.build(*original,declarations_raw=d);r=json.loads(raw)
    assert r['status']=='received_only_human_declarations' and r['counts']=={decision:1}
    assert r['ledger_exactly_reproduced'] is True
    assert all(r[x] is False for x in ('professional_approval','submission_performed','gate_original_source_bytes_reread','drawing_content_independently_verified','project_review_status_changed','reviewer_identity_authenticated','impact_scope_complete_verified'))
    assert core.verify(*original,declarations_raw=d,receipt_raw=raw)
    ledger.checked_hash(r,'receipt_sha256')

@pytest.mark.parametrize('alter',[
 lambda t:t['rows'].clear(),
 lambda t:t['rows'].append(copy.deepcopy(t['rows'][0])),
 lambda t:t['rows'][0].update(row_id='0'*64),
 lambda t:t['rows'][0].update(revision='A'),
 lambda t:t['rows'][0].update(decision='approved'),
 lambda t:t['rows'][0].update(decision='submitted'),
 lambda t:t['rows'][0].update(professional_approval=True),
 lambda t:t['rows'][0].update(reviewer_declared=''),
 lambda t:t['rows'][0].update(date_declared='2026-02-30'),
 lambda t:t['rows'][0].update(note=''),
 lambda t:t['rows'][0].update(evidence_ref_declared=''),
 lambda t:t['rows'][0].update(evidence_locators_declared=[]),
 lambda t:t['rows'][0]['evidence_locators_declared'][0].update(page=2),
 lambda t:t['rows'][0]['evidence_locators_declared'][0].update(page=True),
 lambda t:t['rows'][0]['affected_changes'][0].update(new='Different'),
 lambda t:t['baseline'].update(ledger_manifest_sha256='0'*64),
])
def test_contradictions_rejected(original,alter):
    t=copy.deepcopy(declared(original));alter(t)
    with pytest.raises(ValueError):core.build(*original,declarations_raw=core.canonical(t))

def test_exact_ledger_and_five_inputs_required(original):
    d=core.canonical(declared(original))
    for i in (0,1,2,3,4):
        changed=list(original);changed[i]+=b'\n'
        with pytest.raises(ValueError):core.build(*changed,declarations_raw=d)
    raw=core.build(*original,declarations_raw=d)
    false_receipt=rehash_json(raw,'receipt_sha256',lambda r:r.update(professional_approval=True))
    with pytest.raises(ValueError):core.verify(*original,declarations_raw=d,receipt_raw=false_receipt)

def test_blocked_ledger_refuses_template():
    blobs,_=inputs();c,g,r,m,_=blobs
    blocked,_=inputs((c,g,r,m.replace(b'A101,B',b'A101,A')))
    with pytest.raises(ValueError,match='bloqueado'):core.template(*blocked)

def test_many_to_many_affected_sheets_grouped_and_exact_locators_required():
    import fitz,ezdxf,io
    from tests.test_release_closure import inputs as closure_inputs,confirm
    from tests.test_issue_gate import pdf,CFG
    from app.core import release_closure as closure
    files,contract,mappings=closure_inputs()
    contract['changes'].append({'id':'P-02','field':'material','old':'PVC','new':'HDPE','unit':'texto','required_roles':['schedule']})
    c=closure.export(files,contract,mappings,confirm(closure.preview(files,contract,mappings)))
    register=b'sheet_id,discipline,sheet_revision\nA101,arquitectura,B\nA102,electricidad,C\n'
    binding=b'sheet_id,pdf_file,pdf_page,dxf_file,dxf_layout\nA101,a.pdf,1,a.dxf,SHEET1\nA102,a.pdf,2,a.dxf,SHEET2\n'
    p=fitz.open();d=ezdxf.new('R2018');title=d.blocks.new('TITLE');title.add_attdef('SHEET',(0,0),height=3);title.add_attdef('REV',(0,5),height=3)
    for num,code,rev in ((1,'A101','B'),(2,'A102','C')):
        with fitz.open(stream=pdf(code=code,rev=rev),filetype='pdf') as q:p.insert_pdf(q)
        d.layouts.new('SHEET'+str(num)).add_blockref('TITLE',(0,0)).add_auto_attribs({'SHEET':code,'REV':rev})
    out=io.StringIO();d.write(out);a=p.tobytes();p.close()
    report=issue_gate.verify(register,binding,[('a.pdf',a),('a.dxf',out.getvalue().encode())],CFG)
    mapping=b'canonical_id,field,sheet_id,sheet_revision\nP-01,material,A101,B\nP-01,material,A102,C\nP-02,material,A101,B\n'
    blobs,_=inputs((c,json.dumps(report).encode(),register,mapping));t=declared(blobs)
    assert [(r['sheet_id'],len(r['affected_changes'])) for r in t['rows']]==[('A101',2),('A102',1)]
    t['rows'][1]['decision']='pending'
    rec=json.loads(core.build(*blobs,declarations_raw=core.canonical(t)))
    assert rec['counts']=={'reviewed_content_declared':1,'pending':1}
    t['rows'][1]['evidence_locators_declared']=t['rows'][0]['evidence_locators_declared']
    with pytest.raises(ValueError):core.build(*blobs,declarations_raw=core.canonical(t))


def test_actual_cli_template_build_verify_and_refuse_overwrite(original,tmp_path):
    import subprocess,sys
    from pathlib import Path
    root=Path(__file__).resolve().parents[2];script=root/'scripts/document_review_declarations.py'
    paths=[]
    for i,b in enumerate(original):
        f=tmp_path/str(i);f.write_bytes(b);paths.append(str(f))
    template=tmp_path/'template.json';decl=tmp_path/'declarations.json';receipt=tmp_path/'receipt.json'
    cmd=[sys.executable,str(script)]
    subprocess.run([*cmd,'template',*paths,'--output',str(template)],check=True,capture_output=True,timeout=90)
    assert json.loads(template.read_bytes())==core.template(*original)
    decl.write_bytes(core.canonical(declared(original)))
    build=[*cmd,'build',*paths,'--declarations',str(decl),'--output',str(receipt)]
    subprocess.run(build,check=True,capture_output=True,timeout=90);exact=receipt.read_bytes()
    subprocess.run([*cmd,'verify',*paths,'--declarations',str(decl),'--receipt',str(receipt)],check=True,capture_output=True,timeout=90)
    assert subprocess.run(build,capture_output=True,timeout=90).returncode!=0 and receipt.read_bytes()==exact
