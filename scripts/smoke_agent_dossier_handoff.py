"""Actual local agent runner archive+receipt manually handed to project requirement."""
import copy,io,json,os,socket,threading,time,sys,zipfile
from pathlib import Path
import uvicorn
from playwright.sync_api import sync_playwright
from smoke_receipt_inspector import app
from smoke_exact_response import ControlledResponse
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'backend/tests'))
from test_documentary_work_order import lumen
from app.core import documentary_work_order as runner,release_review_archive as replay,release_ledger as ledger,release_closure as closure
PATH='/api/v1/release-ledger/review-archive-replay'

def stale_inner_ledger(archive,receipt,proof):
    # Rehash all outer identities around one changed actual native evidence
    # bbox, intentionally retaining its stale declared inner ledger digest.
    with zipfile.ZipFile(io.BytesIO(archive)) as z:
        pieces={n:z.read(n) for n in z.namelist()}
    name='expediente-cambio.json';l=json.loads(pieces[name]);l['cases'][0]['sheet_links'][0]['evidence']['pdf']['code']['bbox_pt'][0]+=0.001
    pieces[name]=runner.canonical(l)
    m=json.loads(pieces['paquete-revision.json']);m['ledger_file_sha256']=runner.raw_sha(pieces[name])
    for member in m['members']:
        if member['name']==name:member.update(runner.ident(pieces[name]))
    m.pop('package_manifest_sha256');m['package_manifest_sha256']=runner.digest(m);pieces['paquete-revision.json']=runner.canonical(m)
    buffer=io.BytesIO()
    with zipfile.ZipFile(buffer,'w',compression=zipfile.ZIP_STORED) as z:
        for n,data in pieces.items():
            i=zipfile.ZipInfo(n,date_time=(1980,1,1,0,0,0));i.create_system=3;i.external_attr=0o100644<<16;z.writestr(i,data)
    changed=buffer.getvalue();r=copy.deepcopy(proof);r['archive_sha256']=runner.raw_sha(changed);r['archive_bytes']=len(changed);r['package_manifest_sha256']=m['package_manifest_sha256'];r['members']=[{'name':n,**runner.ident(data)} for n,data in pieces.items()]
    r.pop('replay_sha256');r['replay_sha256']=runner.digest(r)
    q=copy.deepcopy(receipt);q['package']=runner.ident(changed);q['archive_replay_sha256']=r['replay_sha256'];q.pop('run_sha256');q['run_sha256']=runner.digest(q)
    return changed,runner.canonical(q)

def run():
    order,files=lumen();plan=runner.plan(order,files);confirm=json.loads(plan)['confirmation_sha256'];archive,receipt=runner.execute(order,files,plan,confirm);raw=runner.canonical(receipt);proof=replay.replay(archive)
    assert receipt['archive_replay_sha256']==proof['replay_sha256'] and receipt['package']==runner.ident(archive)
    sock=socket.socket();sock.bind(('127.0.0.1',0));port=sock.getsockname()[1];controlled=ControlledResponse(app,PATH);server=uvicorn.Server(uvicorn.Config(controlled,log_level='warning'));thread=threading.Thread(target=lambda:server.run(sockets=[sock]),daemon=True);thread.start()
    try:
        for _ in range(120):
            if server.started:break
            time.sleep(.05)
        assert server.started
        with sync_playwright() as p:
            opts={'headless':True}
            if os.getenv('CHROMIUM_PATH'):opts['executable_path']=os.environ['CHROMIUM_PATH']
            browser=p.chromium.launch(**opts);page=browser.new_page(accept_downloads=True);page.set_default_timeout(30000);posts=[];page.on('request',lambda r:posts.append(r.url) if r.method=='POST' else None);page.goto(f'http://127.0.0.1:{port}/proyectos')
            page.get_by_role('button',name='Crear primer proyecto').click();d=page.get_by_role('dialog');d.get_by_label('Nombre del proyecto').fill('DEMO entrega agente');d.get_by_role('button',name='Crear proyecto',exact=True).click();item=page.get_by_role('region',name='Registro de documentos y láminas');item.get_by_role('button',name='Editar requisito').click();d=page.get_by_role('dialog');d.get_by_label('Revisión esperada').fill('A');d.get_by_label('Motivo de edición').fill('Preparar revisión documental');d.get_by_role('button',name='Guardar requisito').click()
            item.get_by_role('button',name='Inspeccionar recibo JSON').click();d=page.get_by_role('dialog');d.get_by_role('button',name='Verificar paquete del agente (ZIP + recibo)').click();d=page.get_by_role('dialog')
            def choose_archive(b):d.get_by_label('ZIP de revisión del agente').set_input_files({'name':'paquete-revision-documental.zip','mimeType':'application/zip','buffer':b})
            def choose_receipt(b):d.get_by_label('Recibo de ejecución del agente').set_input_files({'name':'recibo-orden-documental.json','mimeType':'application/json','buffer':b})
            def forged(edit):
                x=copy.deepcopy(receipt);edit(x);x.pop('run_sha256');x['run_sha256']=runner.digest(x);return runner.canonical(x)
            inspect=d.get_by_role('button',name='Reproducir ZIP y cotejar recibo del agente');attach=d.get_by_role('button',name='Adjuntar recibo del agente como recibido');choose_archive(archive)
            for bad in [forged(lambda r:r.update(professional_approval=True)),forged(lambda r:r['package'].update(sha256='f'*64))]:
                count=len(posts);choose_receipt(bad);inspect.click();d.get_by_text('El recibo del agente y el paquete exacto no coinciden o declaran un alcance contradictorio.',exact=True).wait_for();assert attach.is_disabled() and len(posts)==count
            # The same raw run digest must not admit a lexically fractional
            # exact byte count or an exponent-normalized count.
            for invalid in (raw.replace(b'"changes":1',b'"changes":1e0'),raw.replace(b'"changes":1',b'"changes":1.00000000000000000001')):
                assert invalid!=raw
                before=len(posts);choose_receipt(invalid);inspect.click();d.get_by_text('El recibo del agente y el paquete exacto no coinciden o declaran un alcance contradictorio.',exact=True).wait_for();assert attach.is_disabled() and len(posts)==before
            altered_archive,altered_run=stale_inner_ledger(archive,receipt,proof)
            before=len(posts);choose_archive(altered_archive);choose_receipt(altered_run);inspect.click();d.get_by_text('El recibo del agente y el paquete exacto no coinciden o declaran un alcance contradictorio.',exact=True).wait_for();assert attach.is_disabled() and len(posts)==before
            choose_archive(archive)
            choose_receipt(forged(lambda r:r.update(archive_replay_sha256='f'*64)));inspect.click();d.get_by_text('El recibo del agente y el paquete exacto no coinciden o declaran un alcance contradictorio.',exact=True).wait_for();assert attach.is_disabled()
            choose_receipt(raw)
            # Corrupt a genuine actual successful replay response with correct
            # archive hash and rehash it. Independent ZIP member oracle refuses.
            def altered(actual,headers):
                r=json.loads(actual);r['members'][0]['sha256']='f'*64;r.pop('replay_sha256');r['replay_sha256']=ledger.digest(r);return json.dumps(r,ensure_ascii=False).encode(),headers
            ticket=controlled.arm(altered);inspect.click();d.get_by_text('Respuesta no coincide con el paquete exacto y alcance esperado.',exact=True).wait_for();assert json.loads(ticket.exact())==proof and attach.is_disabled()
            # Hold a genuine response, replace same-name receipt while running;
            # no proof from stale result may survive.
            ticket=controlled.arm(hold=True);inspect.click();ticket.exact();choose_receipt(raw);ticket.release.set();page.wait_for_timeout(300);assert attach.is_disabled() and d.get_by_text('Paquete reproducido y recibo coincidente:',exact=False).count()==0
            # Coherent missing-order hash declaration cannot be authenticated
            # from archive+receipt alone. UI must keep it explicitly declared.
            choose_receipt(forged(lambda r:r['work_order_raw'].update(sha256='f'*64)));inspect.click();d.get_by_text('Paquete reproducido y recibo coincidente: revisión humana de planos pendiente.',exact=True).wait_for();d.get_by_text('SHA declarado de orden: '+'f'*64,exact=True).wait_for();assert attach.is_disabled()
            choose_receipt(raw);ticket=controlled.arm();inspect.click();d.get_by_text('Paquete reproducido y recibo coincidente: revisión humana de planos pendiente.',exact=True).wait_for();assert attach.is_disabled();d.get_by_text('SHA-256 ZIP reproducido: '+closure.sha(archive),exact=True).wait_for();d.get_by_text('SHA-256 recibo seleccionado: '+closure.sha(raw),exact=True).wait_for()
            with page.expect_download() as ev:d.get_by_role('button',name='Descargar constancia JSON de replay actual').click()
            assert ev.value.path().read_bytes()==ticket.exact()
            d.get_by_label('Declaro que este paquete corresponde al requisito y revisión seleccionados.',exact=False).check();assert attach.is_enabled();choose_archive(archive+b'\n');assert attach.is_disabled() and d.get_by_text('Paquete reproducido y recibo coincidente:',exact=False).count()==0
            choose_archive(archive);inspect.click();d.get_by_text('Paquete reproducido y recibo coincidente: revisión humana de planos pendiente.',exact=True).wait_for();assert attach.is_disabled();d.get_by_label('Declaro que este paquete corresponde al requisito y revisión seleccionados.',exact=False).check();attach.click();item.get_by_text('Recibido · sin revisar',exact=True).wait_for()
            state=page.evaluate("JSON.parse(localStorage.getItem('arquitect-assistant:project-workspace:v1'))");record=next(i for i in state['projects'][0]['items'] if i['id']=='register');assert record['status']=='received' and record['review'] is None and record['submission'] is None and len(record['evidence'])==1 and record['evidence'][0]['sha256']==closure.sha(raw) and record['evidence'][0]['bytes']==len(raw)
            assert all(i['status']!='reviewed' and i['status']!='submitted' for i in state['projects'][0]['items']) and all(u.endswith(PATH) for u in posts)
            browser.close()
        print('PASS: actual local agent runner archive+receipt replayed against existing API; rehashed false approval/package/replay mismatch and stale response blocked, explicit attach exact raw agent receipt received-only; no session/approval.')
    finally:server.should_exit=True;thread.join(timeout=5)
if __name__=='__main__':run()
