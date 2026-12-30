"""Actual two-source mixed form reuse of neutral stationery only."""
import copy,hashlib,json,os,secrets,socket,struct,sys,threading,time,uuid
from pathlib import Path
import ifcopenshell,ifcopenshell.guid,uvicorn
from playwright.sync_api import sync_playwright,expect
ROOT=Path(__file__).resolve().parents[1];sys.path[:0]=[str(ROOT/'backend'),str(ROOT/'backend/tests')]
from app.local_work_order_portal import create_app
from app.core import mixed_native_composer as composer,declared_ifc_native as native
from generate_mixed_native_training import files as public_training
from smoke_exact_response import ControlledResponse

def run():
    generated=public_training(False);source=generated['training-mixed.ifc'];template=generated['training-paper.dxf'];idx=json.loads(generated['SOURCE-INDEX.json'])
    other=ifcopenshell.file.from_string(source.decode())
    for root in other.by_type('IfcRoot'):
        root.GlobalId=ifcopenshell.guid.compress(uuid.uuid5(uuid.NAMESPACE_URL,'synthetic-profile-second:'+str(root.id())).hex)
        if hasattr(root,'Tag') and root.Tag in ('DEMO-E01','DEMO-E02'):root.Tag=root.Tag.replace('DEMO','NEXT')
    source2=other.to_string().encode();assert source2!=source
    sock=socket.socket();sock.bind(('127.0.0.1',0));port=sock.getsockname()[1];token=secrets.token_urlsafe(32);base=f'http://127.0.0.1:{port}'
    app=create_app(hashlib.sha256(token.encode()).hexdigest(),port=port)
    inv_control=ControlledResponse(app,'/mixed-inventory');review_control=ControlledResponse(inv_control,'/mixed-compose-preview');compose_control=ControlledResponse(review_control,'/mixed-compose');plan_control=ControlledResponse(compose_control,'/mixed-drawing-plan');exec_control=ControlledResponse(plan_control,'/mixed-drawing-execute')
    server=uvicorn.Server(uvicorn.Config(exec_control,proxy_headers=False,access_log=False,log_level='warning'));thread=threading.Thread(target=lambda:server.run(sockets=[sock]),daemon=True);thread.start()
    try:
        for _ in range(150):
            if server.started:break
            time.sleep(.05)
        assert server.started
        with sync_playwright() as p:
            opts={'headless':True}
            if os.getenv('CHROMIUM_PATH'):opts['executable_path']=os.environ['CHROMIUM_PATH']
            browser=p.chromium.launch(**opts);page=browser.new_page(accept_downloads=True,viewport={'width':390,'height':844});page.set_default_timeout(30000);urls=[]
            page.on('request',lambda r:urls.append(r.url));page.goto(base+'/#'+token);page.locator('#mixed-compose-panel > summary').click()
            btn=lambda title:page.get_by_role('button',name=title,exact=True)
            def dl(label):
                with page.expect_download() as e:btn(label).click()
                return e.value.path().read_bytes()
            def upload(id,name,data):page.locator('#'+id).set_input_files({'name':name,'mimeType':'application/octet-stream','buffer':data})
            def wait(selector):
                try:page.locator(selector).wait_for(timeout=25000)
                except Exception:
                    print('MC ERROR',page.locator('#mc-error').inner_text(),'MIXED ERROR',page.locator('#mixed-error').inner_text(),flush=True);raise
            def inventory(model,paper,paperbytes,mode='combined'):
                upload('mc-source','training-mixed.ifc',model);upload('mc-template',paper,paperbytes);page.locator('#mc-tags').select_option('yes')
                btn('Leer inventario mixto exacto').click();wait('#mc-observed')
                page.locator('#mc-mode').select_option(mode)
                if mode=='combined':
                    page.locator('#mc-layout').select_option(idx['paper_layout'])
                    for layer in idx['paper_layers']:page.locator('#mc-layers input[value="'+layer+'"]').check()
                    ticket=inv_control.arm();btn('Leer entidades del alcance de papel').click();wait('#mc-decisions')
                    raw=dl('Descargar inventario mixto JSON');assert raw==ticket.exact()
                else:
                    wait('#mc-decisions');raw=dl('Descargar inventario mixto JSON')
                return raw
            def profile_panel():
                x=page.locator('#mc-profile-panel')
                if not x.evaluate('e=>e.open'):x.locator(':scope > summary').click()
            def fill_stationery():
                t=page.locator('#mc-template-form');req=idx['template_request_choices'];place=idx['placement_choices']
                t.get_by_label('INSERT de bloque observado').select_option(req['insert_handle'])
                for h in req['static_text_handles']:t.locator('input[type=checkbox][value="'+h+'"]').check()
                for field in req['fields']:
                    f=next(x for x in report['template']['catalog']['candidates'] if x['insert_handle']==req['insert_handle'])
                    tag=next(x for x in f['field_tags'] if x['tag']==field['tag']);t.get_by_label(tag['tag']+' · '+tag['handle'],exact=True).select_option(field['role'])
                for group,decision in [('paper_geometry_handles','geometry'),('paper_static_text_handles','static'),('excluded_paper_handles','exclude')]:
                    for h in req[group]:t.get_by_label('Decisión '+h,exact=True).select_option(decision)
                suffix=['X mínima / X','Y mínima / Y','X máxima','Y máxima']
                def rect(prefix,value):
                    for s,x in zip(suffix,value):t.get_by_label(prefix+' '+s,exact=True).fill(str(x))
                rect('Área reservada de viñeta (mm)',place['reserved_rect_mm']);rect('Viewport de modelo (mm)',place['viewport_rect_mm'])
                for i,a in enumerate(place['paper_reserved_rects_mm']):t.get_by_role('button',name='Agregar región reservada').click();rect('Región '+str(i+1)+' (mm)',a)
                rect('Inserción del aviso borrador (mm)',place['draft_warning_insert_mm'])
            def fill_project(prefix,tag_prefix):
                project=page.locator('#mc-project')
                for k,v in [('ID de receta',prefix+'-RECIPE'),('Referencia de marco SI',prefix+' local SI metre axes'),('Código de proyecto',prefix+'-01'),('Título del proyecto',prefix+' fictional project'),('Oficina','Synthetic office'),('Propósito documental','DEMO ONLY')]:project.get_by_label(k,exact=True).fill(v)
                project.get_by_label('Declaro marco SI común sin transformar coordenadas').check();project.get_by_label('Formato de papel').select_option('A3');project.get_by_label('Escala 1:n').select_option('50')
                for j,(vid,role,mode,palette,selected) in enumerate([('AR','architecture-cut','section','arquitectura',[idx['wall']]),('EQ','equipment-projection','projection','otra',idx['equipment'])]):
                    btn('Añadir vista explícita').click();v=page.locator('#mc-views > fieldset').nth(j)
                    for k,a in [('ID de vista',vid),('ID de rol declarado, sin espacios (ej. arquitectura-corte)',role),('Plano Z (m)','1.2'),('Banda inferior (m)','0'),('Banda superior (m)','3' if j==0 else '1.2'),('Alias de nivel de lámina',prefix+' Level'),('Código de lámina',prefix+'-'+vid),('Título de lámina',prefix+' view '+vid),('Revisión de lámina',prefix+'-R0'),('Fecha de lámina','2000-01-01'),('Preparado por',prefix+' operator')]:v.get_by_label(k,exact=True).fill(a)
                    v.get_by_label('Nivel exacto STEP/GUID').select_option(str(idx['storey']['step_id']));v.get_by_label('Tipo de vista').select_option(mode)
                    for x in selected:v.locator('input[type=checkbox][value="'+str(x['step_id'])+'"]').check()
                    v.get_by_label('Rol de presentación (no clasifica IFC)').select_option(palette);v.get_by_label('Contexto explícito').select_option('none' if j==0 else 'some')
                    if j:v.locator('input[type=checkbox][value="AR"]').check()
                    v.get_by_label('Etiquetas en esta vista').select_option('none' if j==0 else 'some')
                    if j:
                        for i,x in enumerate(selected):
                            tag=v.get_by_role('group',name='STEP '+str(x['step_id'])+' · Tag '+tag_prefix+'-E0'+str(i+1),exact=True)
                            tag.get_by_label('Incluir este Tag literal').check();tag.get_by_label('Modo de colocación').select_option('bbox_center_offset');tag.get_by_label('X (m)',exact=True).fill('0.15');tag.get_by_label('Y (m)',exact=True).fill('0.65');tag.get_by_label('Altura de texto (m)').fill('0.12')
                return project
            confirmations=['Confirmo que la selección es papelería documental neutra, no aprobada','Confirmo papel en milímetros sin transformación','Confirmo áreas reservadas y viewport declarados','Confirmo sustitución explícita de fuente Standard cuando sea necesaria','Confirmo descarte explícito de XDATA cuando sea necesario']
            def confirm_current(prefix,project):
                project.get_by_label('Declaro marco SI común sin transformar coordenadas').check()
                t=page.locator('#mc-template-form');t.get_by_label('Lámina de muestra para valores de viñeta').select_option(prefix+'-AR')
                for name in confirmations[:3]:t.get_by_label(name).check()
                expect(page.locator('#mc-export-current')).to_be_enabled();expect(page.locator('#mc-export-current-status')).to_be_empty()
            def import_profile(raw,accepted=True):
                profile_panel();n=len(urls);upload('mc-profile-import','profile.json',raw)
                if accepted:
                    wait('#mc-profile-preview');expect(page.locator('#mc-profile-apply')).to_be_enabled()
                else:
                    expect(page.locator('#mc-error')).not_to_be_empty();expect(page.locator('#mc-profile-preview')).to_be_hidden();expect(page.locator('#mc-profile-apply')).to_be_disabled()
                assert len(urls)==n
            def apply_profile():
                n=len(urls);btn('Aplicar papelería sin confirmar').click();expect(page.locator('#mc-profile-status')).to_contain_text('SIN CONFIRMAR');assert len(urls)==n
                t=page.locator('#mc-template-form')
                expect(t.get_by_label('Lámina de muestra para valores de viñeta')).to_have_value('')
                for name in confirmations:expect(t.get_by_label(name)).not_to_be_checked()
                expect(page.locator('#mc-project').get_by_label('Declaro marco SI común sin transformar coordenadas')).not_to_be_checked()
                expect(page.locator('#mc-export-current')).to_be_disabled()
                expect(page.locator('#mc-export-current-status')).to_contain_text('declara expresamente el marco SI')
                # The neutral profile has no project, frame or permission;
                # export remains deliberately independent of those decisions.
                expect(page.locator('#mc-profile-export')).to_be_enabled()
            def compose_case(model,paper,inv,prefix,tags):
                ticket=review_control.arm();btn('Revisar candidata de vistas mixtas').click();wait('#mc-review-section')
                review=dl('Descargar revisión de composición');choices=dl('Descargar decisiones exactas');r=json.loads(review);q=json.loads(choices)
                assert review==ticket.exact()==composer.compose('training-mixed.ifc',model,paper,template,inv,choices)
                assert r['status']=='composition_review_required' and not r['professional_approval']
                assert [x['tag'] for x in r['candidate']['recipe']['literal_tag_labels']['labels']]==tags
                assert q['project']['project_code']==prefix+'-01' and q['views'][1]['sheet']['revision']==prefix+'-R0'
                assert q['template_selection']['name']==paper and q['template_selection']['sample_sheet_id']==prefix+'-AR'
                page.locator('#mc-confirm').check();ticket=compose_control.arm();btn('Componer candidata exacta confirmada').click();wait('#mc-result');bundle=dl('Descargar candidata mixta JSON')
                assert bundle==ticket.exact()==composer.compose('training-mixed.ifc',model,paper,template,inv,choices,r['required_composition_confirmation_sha256'])
                btn('Seleccionar candidata y fuentes para el plan de vistas').click();expect(page.locator('#mixed-prepare')).to_be_enabled()
                return q,bundle
            inv=inventory(source,'training-paper.dxf',template);report=json.loads(inv);fill_stationery();profile_panel()
            # Export before any project, source-view, sample or permission choices.
            expect(page.locator('#mc-export-current')).to_be_disabled()
            expect(page.locator('#mc-export-current-status')).to_contain_text('declara expresamente el marco SI')
            expect(page.locator('#mc-profile-export')).to_be_enabled()
            viewport_x=page.locator('#mc-template-form').get_by_label('Viewport de modelo (mm) X mínima / X',exact=True)
            viewport_x.evaluate("e=>{e.value='1e-999';e.dispatchEvent(new Event('input',{bubbles:true}));}")
            before=len(urls);btn('Descargar perfil de papelería sin confirmar').click();expect(page.locator('#mc-error')).to_contain_text('Número no válido');expect(viewport_x).to_be_focused();assert len(urls)==before
            # A small representable coordinate survives exact profile bytes;
            # no exponent normalization or hidden rounding during apply.
            viewport_x.fill(str(idx['placement_choices']['viewport_rect_mm'][0]))
            region_x=page.locator('#mc-template-form').get_by_label('Región 1 (mm) X mínima / X',exact=True)
            region_x.fill('0.0000001');tiny=dl('Descargar perfil de papelería sin confirmar')
            import_profile(tiny);apply_profile();profile_panel();assert dl('Descargar perfil de papelería sin confirmar')==tiny
            region_x.fill(str(idx['placement_choices']['paper_reserved_rects_mm'][0][0]))
            profile_raw=dl('Descargar perfil de papelería sin confirmar');assert len(urls)==before
            profile=json.loads(profile_raw)
            assert set(profile)=={'schema','template_identity','mode','catalog_sha256','request','placement','profile_sha256'}
            assert profile['template_identity']==native.work.ident(template) and profile['mode']=='combined'
            assert profile['request']=={k:v for k,v in idx['template_request_choices'].items() if not k.startswith('confirm_')}
            assert profile['placement']=={k:v for k,v in idx['placement_choices'].items() if not k.startswith('confirm_')}
            project=fill_project('FIRST','DEMO');confirm_current('FIRST',project);q1,b1=compose_case(source,'training-paper.dxf',inv,'FIRST',['DEMO-E01','DEMO-E02'])
            # Profile selection alone revokes actual prior handoff and review.
            page.locator('#mixed-compose-panel > summary').click();import_profile(profile_raw)
            expect(page.locator('#mixed-prepare')).to_be_disabled();expect(page.locator('#mc-result')).to_be_hidden()
            expect(page.locator('#mc-template-form').get_by_label(confirmations[0])).to_be_checked()
            apply_profile()
            assert page.locator('#mc-project').get_by_label('Código de proyecto').input_value()=='FIRST-01'
            assert page.locator('#mc-views > fieldset').count()==2
            assert page.locator('#mc-views input[type=checkbox][aria-label="Incluir este Tag literal"]:checked').count()==2
            profile_panel();assert dl('Descargar perfil de papelería sin confirmar')==profile_raw
            # Rehashed malicious imports must not apply or alter current form.
            def reseal(x):
                x.pop('profile_sha256',None);x['profile_sha256']=native.sha(native.work.canonical(x));return native.work.canonical(x)
            for mutate in [lambda x:x.update(project={'name':'FIRST'}),lambda x:x.update(professional_approval=True),lambda x:x['request'].update(confirm_blank_stationery=True),lambda x:x['request']['fields'][0].update(tag='APPROVED'),lambda x:x['request']['fields'][0].update(role='signed'),lambda x:x['request']['excluded_paper_handles'].clear(),lambda x:x['placement'].update(viewport_rect_mm=[0,0,420,297]),lambda x:x.update(catalog_sha256='0'*64),lambda x:x['template_identity'].update(sha256='0'*64),lambda x:x['placement'].update(label_positions=[1,2])]:
                v=copy.deepcopy(profile);mutate(v);import_profile(reseal(v),False)
                assert page.locator('#mc-project').get_by_label('Código de proyecto').input_value()=='FIRST-01'
                expect(page.locator('#mc-template-form').get_by_label(confirmations[0])).not_to_be_checked()
            # Same template renamed, genuinely distinct IFC root identities and authored Tags.
            inv2=inventory(source2,'renamed-paper.dxf',template);report=json.loads(inv2)
            assert report['source_inventory']['source']['sha256']==native.sha(source2) and report['source_inventory']['source']['sha256']!=json.loads(inv)['source_inventory']['source']['sha256']
            import_profile(profile_raw);expect(page.locator('#mc-template-form').get_by_label('INSERT de bloque observado')).to_have_value('')
            apply_profile();expect(page.locator('#mc-project').get_by_label('Código de proyecto')).to_have_value('');assert page.locator('#mc-views > fieldset').count()==0
            profile_panel();assert dl('Descargar perfil de papelería sin confirmar')==profile_raw
            project=fill_project('SECOND','NEXT');confirm_current('SECOND',project)
            q2,b2=compose_case(source2,'renamed-paper.dxf',inv2,'SECOND',['NEXT-E01','NEXT-E02'])
            assert q1['views']!=q2['views'] and q1['project']!=q2['project']
            assert q1['template_selection']['request']==q2['template_selection']['request'] and q1['template_selection']['placement']==q2['template_selection']['placement']
            i,d,r=composer.bundle_inputs(b2);ticket=plan_control.arm();btn('Preparar plan de vistas de sólo lectura').click();wait('#mixed-plan-section');plan=dl('Descargar plan de vistas JSON exacto')
            assert plan==ticket.exact()==native.plan('training-mixed.ifc',source2,i,d,template,r)
            proof=json.loads(plan);assert proof['status']=='ready_for_exact_native_draft_confirmation';expect(page.locator('#mixed-execute')).to_be_disabled()
            page.locator('#mixed-confirm').check();ticket=exec_control.arm();btn('Generar borradores de vistas confirmados').click();wait('#mixed-result-section')
            archive=dl('Descargar borradores de vistas ZIP');receipt=dl('Descargar recibo de vistas JSON exacto')
            wire=ticket.exact();n=struct.unpack('>I',wire[:4])[0];assert receipt==wire[4:4+n] and archive==wire[4+n:] and receipt==native.verify('training-mixed.ifc',source2,i,d,template,r,plan,proof['confirmation_sha256'],archive)
            assert json.loads(receipt)['counts']=={'verified_sheets':2,'verified_artifacts':4,'source_tagged_segments':24,'verified_literal_tag_labels':2}
            # Fresh source selection clears current profile and handoff; wrong mode and same-name changed template refuse.
            page.locator('#mixed-compose-panel > summary').click();inventory(source2,'renamed-paper.dxf',template,'block');import_profile(profile_raw,False)
            inventory(source2,'renamed-paper.dxf',template+b'\n');import_profile(profile_raw,False)
            expect(page.locator('#mixed-prepare')).to_be_disabled()
            assert page.evaluate('document.documentElement.scrollWidth<=innerWidth&&localStorage.length===0&&sessionStorage.length===0') and all(x.startswith(base+'/') for x in urls) and token not in '\n'.join(urls)
            browser.close()
        print('PASS mixed stationery profile: two distinct source/project cases, same-byte renamed DXF, 6 field mappings/5 paper decisions/34 values reused without source/project/permission, exact second draft 2 sheets/24 lines/2 new Tags; 10 rehashed attacks, wrong mode and changed template refused, stale handoff revoked, no storage/external.')
    finally:server.should_exit=True;thread.join(timeout=5)
if __name__=='__main__':run()
