import copy,hashlib,io,json,struct,zipfile
from pathlib import Path
import pytest
from fastapi.testclient import TestClient
from main import app
from app.core import imported_change_order as op,contract_full_reissue as full

F=Path(__file__).resolve().parents[2]/'frontend/src/components/fixtures/importedChangeOrder.json'
FIX=json.loads(F.read_text());A=FIX['baseline'].encode();B=FIX['order'].encode();PREVIEW=json.loads(FIX['response'])
sha=lambda b:hashlib.sha256(b).hexdigest()
PATH='/api/v1/plan-compiler/order/import-export'

def fields():return {'baseline_sha256':sha(A),'order_sha256':sha(B),'preview_sha256':FIX['sha256'],'confirmation_sha256':PREVIEW['review']['confirmation_sha256'],'confirm_documentary_copy':'true'}

def call(a=A,b=B,**kwargs):
    with TestClient(app) as c:return c.post(PATH,files={'baseline':('baseline.json',a),'order_file':('order.json',b)},data={**fields(),**kwargs})

@pytest.fixture(scope='module')
def exported():
    r=call();assert r.status_code==200,r.text
    assert r.headers['x-order-export-sha256']==sha(r.content)
    n=struct.unpack('>I',r.content[:4])[0];receipt=json.loads(r.content[4:4+n]);archive=r.content[4+n:]
    assert receipt['archive']==op.ident(archive) and receipt['receipt_sha256']==sha(op.canonical({k:v for k,v in receipt.items() if k!='receipt_sha256'}))
    return receipt,archive

def test_real_worker_verified_stored_delta_exact_scope(exported):
    receipt,archive=exported
    assert receipt['native_delta_replayed'] and all(receipt[k] is False for k in ('complete_issue','prior_sheet_bytes_verified','professional_approval','originals_modified','submission_performed'))
    assert receipt['baseline_raw']==op.ident(A) and receipt['order_raw']==op.ident(B) and receipt['preview_raw']==op.ident(FIX['response'].encode())
    with pytest.raises(ValueError):full.read_zip(archive) # default strict whitelist not broadened
    parts,report=op.verify_archive(archive,json.loads(A),PREVIEW['review']);assert receipt['members']=={k:op.ident(v) for k,v in parts.items()}
    assert receipt['sheet_actions']==[{k:s[k] for k in ('level','discipline','status')} for s in report['sheets']]
    with zipfile.ZipFile(io.BytesIO(archive)) as z:assert all(i.compress_type==zipfile.ZIP_STORED for i in z.infolist())

@pytest.mark.parametrize('case',['consent','preview','semantic','raw_base','raw_order','approval','mixed'])
def test_explicit_fresh_confirmation_no_output_for_bad_scope(case):
    a,b=A,B;opts={}
    if case=='consent':opts['confirm_documentary_copy']='false'
    if case=='preview':opts['preview_sha256']='0'*64
    if case=='semantic':opts['confirmation_sha256']='0'*64
    if case=='raw_base':a+=b' ';opts['baseline_sha256']=sha(a)
    if case=='raw_order':b+=b' ';opts['order_sha256']=sha(b)
    if case=='approval':opts['approved']='true'
    if case=='mixed':opts['commands']='MOVE E-1 DX 1 DY 1'
    r=call(a,b,**opts);assert r.status_code==422 and r.headers['content-type'].startswith('application/json')

@pytest.mark.parametrize('kind',['dxf','pdf','review','extra'])
def test_exact_native_oracle_rejects_resealed_member_tamper(exported,kind):
    _,archive=exported;parts=full.read_zip(archive,allow_change_order_review=True)
    if kind=='dxf':
        import ezdxf
        name=next(n for n in parts if n.endswith('.dxf'));doc=ezdxf.read(io.StringIO(parts[name].decode()));ent=next(iter(doc.modelspace()));ent.dxf.layer='ALTERED';f=io.StringIO();doc.write(f);parts[name]=f.getvalue().encode()
    elif kind=='pdf':
        import fitz
        name=next(n for n in parts if n.endswith('.pdf'))
        with fitz.open(stream=parts[name],filetype='pdf') as d:d[0].insert_text((30,30),'ALTERED');parts[name]=d.tobytes()
    elif kind=='review':v=json.loads(parts[op.REVIEW_MEMBER]);v['status']='approved';parts[op.REVIEW_MEMBER]=op.canonical(v)
    else:parts['origins/'+'0'*64+'.json']=b'{}'
    # Recompute ZIP CRC and all revision-review declared member hashes; native
    # source replay still rejects the altered bytes, not only stale digests.
    if kind in ('dxf','pdf'):
        rev=json.loads(parts['revision-review.json']);next(s for s in rev['sheets'] if name in s.get('files',{}))['files'][name]=sha(parts[name]);parts['revision-review.json']=op.canonical(rev)
    x=io.BytesIO()
    with zipfile.ZipFile(x,'w',compression=zipfile.ZIP_STORED) as z:
        for n,v in sorted(parts.items()):z.writestr(n,v)
    with pytest.raises(ValueError):op.verify_archive(x.getvalue(),json.loads(A),PREVIEW['review'])
