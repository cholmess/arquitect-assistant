"""Actual local HTTPS V2 browser with synthetic technical principal grants."""
import hashlib,json,os,secrets,ssl,subprocess,sys,tempfile
from pathlib import Path
from playwright.sync_api import sync_playwright
from smoke_server_workspace_v2_https import server,new_page,create,connect,save,load,prepare,raw,API,V1
from smoke_server_workspace_https import get
ROOT=Path(__file__).resolve().parents[1]


def run():
    with tempfile.TemporaryDirectory(prefix='server-v2-principal-') as td:
        d=Path(td)
        tokens={k:secrets.token_urlsafe(32) for k in ('a','b','read')}
        config={'version':2,'principals':{
            'pilot-writer-a':{'credential_id':'a-generation-1','token_sha256':hashlib.sha256(tokens['a'].encode()).hexdigest(),'workspaces':{'smoke-local-v2':'write'}},
            'pilot-writer-b':{'credential_id':'b-generation-1','token_sha256':hashlib.sha256(tokens['b'].encode()).hexdigest(),'workspaces':{'smoke-local-v2':'write'}},
            'pilot-reader':{'credential_id':'read-generation-1','token_sha256':hashlib.sha256(tokens['read'].encode()).hexdigest(),'workspaces':{'smoke-local-v2':'read'}}}}
        f=d/'credentials.json';f.write_text(json.dumps(config));f.chmod(0o600)
        subprocess.run(['openssl','req','-x509','-newkey','rsa:2048','-nodes','-days','1','-subj','/CN=127.0.0.1','-addext','subjectAltName=IP:127.0.0.1','-keyout',str(d/'key.pem'),'-out',str(d/'cert.pem')],check=True,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        tls=ssl.create_default_context(cafile=str(d/'cert.pem'))
        with server(d,tls,principal_mode=True) as base,sync_playwright() as p:
            opts={'headless':True}
            if os.environ.get('CHROMIUM_PATH'):opts['executable_path']=os.environ['CHROMIUM_PATH']
            browser=p.chromium.launch(**opts)
            a_ctx,a=new_page(browser,base);create(a,'Proyecto Uno',True);a_panel=connect(a,tokens['a'],404);save(a,a_panel,0,200)
            a_initial=raw(a)
            b_ctx,b=new_page(browser,base);b_panel=connect(b,tokens['b'],200);load(b,b_panel,1)
            assert raw(b)==a_initial
            create(b,'Proyecto Dos');save(b,b_panel,1,200);b_final=raw(b)
            create(a,'Divergente');save(a,a_panel,1,409)
            c_ctx,c=new_page(browser,base);c_panel=connect(c,tokens['read'],200);load(c,c_panel,2)
            assert raw(c)==b_final
            create(c,'Intento de escritura sólo lectura')
            before=raw(c)
            confirm=prepare(c,c_panel,'Guardar copia local v2 en servidor',2)
            with c.expect_response(lambda r:r.url.endswith(API) and r.request.method=='PUT') as event:confirm.click()
            assert event.value.status==403 and raw(c)==before
            assert get(base,API+'/export',tokens['read'],tls)[1].decode()==b_final
            for page,token in ((a,tokens['a']),(b,tokens['b']),(c,tokens['read'])):
                assert token not in page.evaluate('JSON.stringify(localStorage)+JSON.stringify(sessionStorage)')
                assert raw(page,V1) is None
            browser.close()
        # Verify exact atomic audit from the private local DB, not a browser assertion.
        sys.path.insert(0,str(ROOT/'backend'))
        from app.core.server_workspace_v2_principal import PrincipalSnapshotStore
        store=PrincipalSnapshotStore(d/'workspace.sqlite')
        events=store.audit_events('smoke-local-v2')
        assert len(events)==2 and [e['principal_id'] for e in events]==['pilot-writer-a','pilot-writer-b']
        assert [e['credential_id'] for e in events]==['a-generation-1','b-generation-1']
        assert events[1]['prior_event_sha256']==events[0]['event_sha256']
        assert events[1]['prior_snapshot_sha256']==events[0]['snapshot_sha256']
        assert events[-1]['snapshot_sha256']==json.loads(b_final)['sha256']
        for token in tokens.values():
            assert token.encode() not in (d/'workspace.sqlite').read_bytes() and token.encode() not in (d/'server.log').read_bytes()
        print('PASS: actual loopback HTTPS principal browser create/load/write, second principal attribution, stale/readonly refused, exact CAS audit and no stored bearer')

if __name__=='__main__':run()
