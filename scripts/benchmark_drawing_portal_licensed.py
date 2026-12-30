"""Licensed local launcher/browser holdout; OpeningDesign Aalseth A CC BY-SA 4.0. Never publish source/artifacts/token."""
import argparse,hashlib,json,os,socket,subprocess,sys,time
from pathlib import Path
from playwright.sync_api import sync_playwright,expect
ROOT=Path(__file__).resolve().parents[1]
parser=argparse.ArgumentParser(description='Exact licensed first drawing portal holdout; aggregate-only output.')
parser.add_argument('source',type=Path);args=parser.parse_args()
sys.path[:0]=[str(ROOT/'backend'),str(ROOT/'backend/tests')]
from app.core import drawing_production_work_order as op
from test_native_ifc_compiler import template
source=args.source;raw=source.read_bytes();assert op.sha(raw)=='25132df2c591828ba94156e77abe3cdcce85f226324ea7fa3af2e458b973064b' and len(raw)==16_368_508
native,spec=template();name='Aalseth-A.ifc';files={name:raw,'synthetic-office.dxf':native};z=-7.61458333332914*.3048
cfg={'levels':[{'level':'BASEMENT','section_z':z+1.2,'band_bottom':z,'band_top':z+2.4}],'scale':200,'paper':'A3','disciplines':{name:'arquitectura'},'confirm_common_coordinates':True,'room_tags':False,'native_titleblock':spec,'sheet_profile':{'schema':'office-sheet-profile/v1','project_code':'DEMO-AL','project_title':'Licensed source holdout','office':'Synthetic stationery','purpose':'Documentary review only','sheets':[{'level':'BASEMENT','discipline':'arquitectura','sheet_id':'A01','title':'Existing architecture','revision':'A','date':'2026-12-29','prepared_by':'Research operator'}]}}
order={'schema':op.SCHEMA,'work_order_id':'LICENSED-PORTAL-FIRST-ISSUE','frame_declaration':{'reference':'Research operator declared single exact source world frame; no other model alignment','confirm_common_project_coordinates':True},'sources':[{'identity':{'name':name,**op.ident(raw)},'discipline':'arquitectura','level_bindings':[{'level':'BASEMENT','storey_guid':'0fnU52hGXBsOesFaOVJqr6','storey_step_id':139}]}],'native_template':{'name':'synthetic-office.dxf',**op.ident(native)},'compiler_manifest':cfg}
order_raw=op.canonical(order)
with socket.socket() as s:s.bind(('127.0.0.1',0));port=s.getsockname()[1]
proc=subprocess.Popen([sys.executable,str(ROOT/'scripts/documentary_work_order_portal.py'),'--enable-local-portal','--port',str(port)],stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,text=True)
try:
    line=proc.stdout.readline().strip();assert 'http://127.0.0.1:' in line;url=line.split('http://',1)[1];url='http://'+url;base=url.split('/#')[0];assert base==f'http://127.0.0.1:{port}'
    with sync_playwright() as p:
        opts={'headless':True};
        if os.getenv('CHROMIUM_PATH'):opts['executable_path']=os.getenv('CHROMIUM_PATH')
        b=p.chromium.launch(**opts);page=b.new_page(accept_downloads=True,viewport={'width':390,'height':844});page.set_default_timeout(150000);urls=[];page.on('request',lambda r:urls.append(r.url))
        page.goto(url);page.locator('#drawing-panel > summary').press('Space')
        page.locator('#drawing-order').set_input_files({'name':'exact-order.json','mimeType':'application/json','buffer':order_raw})
        page.locator('#drawing-sources').set_input_files([{'name':n,'mimeType':'application/octet-stream','buffer':v} for n,v in files.items()])
        page.get_by_text('Originales de dibujo seleccionados:',exact=False).wait_for();expect(page.locator('#drawing-prepare')).to_be_enabled()
        def next_step(selector,target,deadline=150000):
            start=time.monotonic();page.locator(selector).click()
            page.wait_for_function(f"""() => !document.querySelector('{target}').hidden || document.querySelector('#drawing-error').textContent.trim()""",timeout=deadline)
            err=page.locator('#drawing-error').text_content().strip()
            if err:raise RuntimeError(err[:500])
            page.locator(target).wait_for();return time.monotonic()-start
        def download(label):
            with page.expect_download() as ev:page.get_by_role('button',name=label,exact=True).click()
            return ev.value.path().read_bytes()
        t1=next_step('#drawing-prepare','#drawing-plan-section');plan=download('Descargar plan de dibujo JSON exacto');report=json.loads(plan)
        assert report['status']=='ready_for_exact_drawing_confirmation' and not report['professional_approval'];assert page.locator('#drawing-execute').is_disabled()
        page.locator('#drawing-confirm').check();t2=next_step('#drawing-execute','#drawing-result-section')
        artifact=download('Descargar borradores de dibujo ZIP');receipt=download('Descargar recibo de dibujo JSON exacto');r=json.loads(receipt)
        assert r['archive']==op.ident(artifact) and not r['professional_approval'] and r['counts']['model_line_occurrences']==3417
        assert page.evaluate('localStorage.length===0&&sessionStorage.length===0') and all(x.startswith(base+'/') for x in urls);b.close()
    assert source.read_bytes()==raw
    # Stop local server before independent source/plan/archive replay to free RAM.
    proc.terminate();proc.wait(timeout=20)
    t=time.monotonic();verified=op.verify(order_raw,files,plan,report['confirmation_sha256'],artifact);t3=time.monotonic()-t
    assert verified==receipt
    print(json.dumps({'status':r['status'],'source_bytes':len(raw),'source_sha256':op.sha(raw),'browser_plan_seconds':t1,'browser_execute_seconds':t2,'independent_verify_seconds':t3,'archive_bytes':len(artifact),'receipt_bytes':len(receipt),'counts':r['counts'],'source_plan_reproduced':r['source_plan_reproduced'],'exact_emitted_source_tags_rechecked':r['exact_emitted_source_tags_rechecked'],'professional_approval':False,'local_launcher':True,'browser_no_storage':True,'source_unchanged':True}))
finally:
    if proc.poll() is None:
        proc.terminate();proc.wait(timeout=20)
