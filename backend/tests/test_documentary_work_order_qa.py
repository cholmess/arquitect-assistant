"""Independent exact work-order handoff and resource adversarial regressions."""
import copy,csv,io,json,os,sys,time
from pathlib import Path
import pytest
from app.core import documentary_work_order as op,cad_execution,ifc_runtime,release_closure as closure,release_ledger as ledger
from test_documentary_work_order import lumen
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT/'scripts'))
import documentary_work_order as cli

@pytest.fixture(scope='module')
def prepared():
    raw,files=lumen();p=op.plan(raw,files);r=json.loads(p);assert r['status']=='ready_for_exact_derivative_confirmation';return raw,files,p,r

@pytest.mark.parametrize('variant',['unconfirmed_value','unconfirmed_alias','unconfirmed_source'])
def test_actual_different_valid_closure_never_passes_original_confirmation(prepared,monkeypatch,variant):
    raw,files,p,r=prepared;order=json.loads(raw);opts,blobs=op._closure_inputs(order,files);alt=copy.deepcopy(opts)
    if variant=='unconfirmed_value':alt['contract']['changes'][0]['new']='DEMO-UNCONFIRMED'
    elif variant=='unconfirmed_alias':
        # A reserve row has genuinely the same old value; a wrong valid map
        # can still produce an internally valid receipt for the same change.
        rows=list(csv.DictReader(io.StringIO(files['cotizacion-lumen.csv'].decode()),delimiter=';'))
        alternate=next(row['Linea proveedor'] for row in rows if row['Referencia ofertada']=='DEMO-PRISMA-4' and row['Linea proveedor']!='COM-81')
        alt['mappings']['cotizacion-lumen.csv']['aliases']['LUM-CTRL-08']=alternate
    else:
        # Same decision/map, different exact source with a harmless control
        # changed outside the selected target. It is not this plan's file.
        blobs=list(blobs);i=alt['names'].index('cotizacion-lumen.csv');blobs[i]=blobs[i].replace(b'DEMO-NEBLINA-2',b'DEMO-NEBLINA-X');assert blobs[i]!=files['cotizacion-lumen.csv']
    c=op._tool('release_closure_preview',alt,blobs);assert c['status']=='review_required' and c['preview_sha256']!=r['steps']['literal_closure']['report']['preview_sha256']
    alt['confirmation']={'preview_sha256':c['preview_sha256'],'approved_proposal_ids':[x['proposal_id'] for x in c['proposals']]};wrong=op._tool('release_closure_export',alt,blobs)
    # Independent real ledger sees this alternate closure as internally valid.
    actual=op._tool('release_ledger_build',{},[wrong,op.canonical(r['steps']['drawing_metadata']['report']),files['registro-emision.csv'],files['mapping.csv']]);assert actual['manifest']['status']=='human_drawing_review_required'
    real=op._tool;calls=[]
    def substituted(action,options,blobs):
        calls.append(action)
        if action=='release_closure_export':return wrong
        if action.startswith('release_ledger'):pytest.fail('Wrong confirmed handoff must fail before ledger.')
        return real(action,options,blobs)
    monkeypatch.setattr(op,'_tool',substituted)
    with pytest.raises(ValueError,match='Copia de cierre no corresponde'):op.execute(raw,files,p,r['confirmation_sha256'])
    assert calls==['release_closure_preview','issue_gate','release_closure_export']


def test_substituted_ledger_cannot_claim_drawing_source_replay(prepared,monkeypatch):
    raw,files,p,r=prepared;real=op._tool;calls=[]
    def substituted(action,options,blobs):
        calls.append(action);result=real(action,options,blobs)
        if action=='release_ledger_build':
            m=result['manifest'];m['verification_boundaries']['drawing_artifact_bytes_rechecked']=True
            m['manifest_sha256']=ledger.digest({k:v for k,v in m.items() if k!='manifest_sha256'});result['manifest_json']=json.dumps(m,ensure_ascii=False)
        return result
    monkeypatch.setattr(op,'_tool',substituted)
    with pytest.raises(ValueError,match='verificación no realizada'):op.execute(raw,files,p,r['confirmation_sha256'])
    assert calls[-1]=='release_ledger_build'


def test_substituted_archive_replay_member_hash_rejected(prepared,monkeypatch):
    raw,files,p,r=prepared;real=op._tool
    def substituted(action,options,blobs):
        result=real(action,options,blobs)
        if action=='release_review_archive_replay':
            result['members'][0]['sha256']='f'*64;result['replay_sha256']=ledger.digest({k:v for k,v in result.items() if k!='replay_sha256'})
        return result
    monkeypatch.setattr(op,'_tool',substituted)
    with pytest.raises(ValueError,match='cinco archivos confirmados'):op.execute(raw,files,p,r['confirmation_sha256'])


def test_gate_stdout_actual_bounded_and_permit_released(prepared):
    raw,files,p,r=prepared;order=json.loads(raw);opts,blobs=op._gate_inputs(order,files)
    # The actual gate worker emits far more than 16 bytes; streaming limit
    # terminates it before buffering a full response, no transport fallback.
    with pytest.raises(ValueError,match='Motor documental aislado excedió límites'):
        cad_execution.run('issue_gate',opts,blobs,gate_output_limit=16)
    assert cad_execution._WORKER_SLOTS.acquire(False) and cad_execution._WORKER_SLOTS.acquire(False)
    cad_execution._WORKER_SLOTS.release();cad_execution._WORKER_SLOTS.release()
    with pytest.raises(ValueError):cad_execution.run('release_closure_preview',{},[b'x'],gate_output_limit=16)


def test_work_order_gate_timeout_actual_child_reap_and_normal_cap(prepared,monkeypatch):
    raw,files,p,r=prepared;order=json.loads(raw);opts,blobs=op._gate_inputs(order,files);capture=ifc_runtime._capture_worker
    observed=[]
    def shorten(command,payload,wall,max_output,**kwargs):
        observed.append((wall,max_output))
        # Run controlled actual sleeping child under same pipe transport
        # with test-shortened deadline; no mocked successful timeout result.
        return capture([sys.executable,'-c','import time;time.sleep(10)'],payload,.1,max_output)
    monkeypatch.setattr(ifc_runtime,'_capture_worker',shorten)
    start=time.monotonic()
    with pytest.raises(ValueError,match='Motor documental aislado excedió límites'):op._tool('issue_gate',opts,blobs)
    assert time.monotonic()-start<2 and observed==[(120,ledger.MAX_JSON+1)]
    assert cad_execution._WORKER_SLOTS.acquire(False) and cad_execution._WORKER_SLOTS.acquire(False)
    cad_execution._WORKER_SLOTS.release();cad_execution._WORKER_SLOTS.release()


def test_atomic_private_publish_cleanup_on_link_failure(tmp_path,monkeypatch):
    dest=tmp_path/'package.zip';dest.write_bytes(b'prior')
    with pytest.raises(FileExistsError):cli.publish(dest,b'not-overwrite')
    assert dest.read_bytes()==b'prior' and not list(tmp_path.glob('.work-order-*'))
    dest.unlink()
    def failed(*args,**kwargs):raise OSError('synthetic publish failure')
    monkeypatch.setattr(cli.os,'link',failed)
    with pytest.raises(OSError):cli.publish(dest,b'new')
    assert not dest.exists() and not list(tmp_path.glob('.work-order-*'))


@pytest.mark.parametrize('mutate',[
 lambda o:o['sources']['closure'][0].update(bytes=True),
 lambda o:o['sources']['closure'][0].update(bytes=closure.MAX_BYTES+1),
 lambda o:o['sources']['closure'][0].update(sha256='f'*63),
 lambda o:o['sources']['closure'][0].update(name='A/../x.xlsx'),
 lambda o:o['sources']['closure'][1].update(sha256=o['sources']['closure'][0]['sha256']),
 lambda o:o['sources']['closure'][1].update(name=o['sources']['closure'][0]['name'].upper()),
 lambda o:o.update(manual_obligations=[{'role':'native_dxf','source':{'name':'other.dxf','bytes':1,'sha256':'f'*64},'declaration_reference':'ref','reason':'pending'}]),
])
def test_order_pins_limits_fail_before_worker(prepared,monkeypatch,mutate):
    raw,files,p,r=prepared;o=json.loads(raw);mutate(o);monkeypatch.setattr(op,'_tool',lambda *_:pytest.fail('Invalid order must fail before worker.'))
    with pytest.raises((ValueError,TypeError)):op.plan(op.canonical(o),files)

@pytest.mark.parametrize('native_only',[False,True])
def test_actual_lumen_with_native_attribute_role_readback(native_only):
    from test_release_dxf import dxf_fixture
    import zipfile
    raw,files=lumen();o=json.loads(raw);c=o['contract']['changes'][0];cid=c['id'];field=c['field']
    if native_only:
        for e in o['sources']['closure']:files.pop(e['name'])
        o['sources']['closure']=[];o['mappings']={};c['required_roles']=[]
    def adapt(doc,layout,block,insert):insert.attribs[1].dxf.text=c['old'];insert.attribs[2].dxf.text=c['unit']
    src=dxf_fixture(adapt);name='equipment-lumen.dxf';files[name]=src
    o['sources']['closure'].append({'name':name,**op.ident(src)});c['required_roles'].append('native_dxf')
    o['mappings'][name]={'role':'native_dxf','layout':'Model','block':'EQUIP','id_tag':'ID','aliases':{cid:'P-01'},'fields':{field:{'attribute_tag':'MAT','unit_tag':'UNIT'}}}
    raw=op.canonical(o);p=op.plan(raw,files);r=json.loads(p);assert r['status']=='ready_for_exact_derivative_confirmation',r
    artifact,receipt=op.execute(raw,files,p,r['confirmation_sha256']);assert receipt['status']=='human_drawing_review_required' and not receipt['professional_approval'] and not receipt['drawing_content_reviewed'] and files[name]==src
    with zipfile.ZipFile(io.BytesIO(artifact)) as z:
        manifest=json.loads(z.read('expediente-cambio.json'));assert manifest['verification_boundaries']['native_dxf_source_output_bytes_rechecked'] is True
        assert manifest['verification_boundaries']['tabular_output_bytes_rechecked'] is not native_only
        with zipfile.ZipFile(io.BytesIO(z.read('cierre-documental.zip'))) as nested:
            assert nested.read('sources/'+name)==src and nested.read('copies/'+name)!=src
