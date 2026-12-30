"""Actual public source-only form guided composition and separate typed draft."""
import copy,hashlib,json,os,secrets,socket,struct,sys,threading,time
from pathlib import Path
import uvicorn
from playwright.sync_api import sync_playwright,expect
ROOT=Path(__file__).resolve().parents[1];sys.path[:0]=[str(ROOT/'backend'),str(ROOT/'backend/tests')]
from app.local_work_order_portal import create_app
from app.local_mixed_revision_portal import ROUTE as REVISION_ROUTE
from app.core import mixed_native_composer as composer,declared_ifc_native as native
from app.core.cad_revision import proposal_id
from generate_mixed_native_training import files as public_training
from smoke_exact_response import ControlledResponse

def run_bulk_scope(browser,base,token,generated):
    """Actual synthetic multi-page mixed inventory; export declarations only."""
    import ifcopenshell,ifcopenshell.api
    idx=json.loads(generated['SOURCE-INDEX.json']);model=ifcopenshell.file.from_string(generated['training-mixed.ifc'].decode())
    extras=[ifcopenshell.api.run("root.create_entity",model,ifc_class="IfcWall",name="Synthetic unrepresented occurrence %03d"%i) for i in range(104)]
    ifcopenshell.api.run("spatial.assign_container",model,products=extras,relating_structure=model.by_id(idx['storey']['step_id']))
    raw=model.to_string().encode();template=generated['training-paper.dxf']
    page=browser.new_page(accept_downloads=True,viewport={'width':390,'height':844});page.set_default_timeout(30000)
    calls=[];errors=[]
    page.on('request',lambda r:calls.append(r.url) if r.method=='POST' else None)
    page.on('pageerror',lambda e:errors.append(str(e)))
    page.goto(base+'/#'+token);page.locator('#mixed-compose-panel > summary').press('Space')
    def upload(id,name,data):page.locator('#'+id).set_input_files({'name':name,'mimeType':'application/octet-stream','buffer':data})
    def btn(title):return page.get_by_role('button',name=title,exact=True)
    upload('mc-source','synthetic-pages.ifc',raw);upload('mc-template','training-paper.dxf',template)
    page.locator('#mc-tags').select_option('yes');btn('Leer inventario mixto exacto').click();page.locator('#mc-observed').wait_for(timeout=60000)
    page.locator('#mc-mode').select_option('block');page.locator('#mc-decisions').wait_for()
    inventory=json.loads(page.locator('#mc-inventory-json').text_content())
    assert inventory['source_inventory']['source']['sha256']==native.sha(raw)
    project=page.locator('#mc-project')
    for k,val in [('ID de receta','SYN-PAGE'),('Referencia de marco SI','Synthetic explicit local SI'),('Código de proyecto','DEMO-PAGE'),('Título del proyecto','Synthetic page choices'),('Oficina','Training office'),('Propósito documental','DEMO ONLY')]:project.get_by_label(k,exact=True).fill(val)
    project.get_by_label('Declaro marco SI común sin transformar coordenadas').check();project.get_by_label('Formato de papel').select_option('A3');project.get_by_label('Escala 1:n').select_option('50')
    def view(j,vid,role,palette,sid):
        btn('Añadir vista explícita').click();v=page.locator('#mc-views > fieldset').nth(j)
        for k,val in [('ID de vista',vid),('ID de rol declarado, sin espacios (ej. arquitectura-corte)',role),('Plano Z (m)','1.2'),('Banda inferior (m)','0'),('Banda superior (m)','3'),('Alias de nivel de lámina','Training Level'),('Código de lámina',sid),('Título de lámina','Synthetic '+sid),('Revisión de lámina','DEMO-R0'),('Fecha de lámina','2000-01-01'),('Preparado por','Training operator')]:v.get_by_label(k,exact=True).fill(val)
        v.get_by_label('Nivel exacto STEP/GUID').select_option(str(idx['storey']['step_id']));v.get_by_label('Tipo de vista').select_option('section')
        v.get_by_label('Rol de presentación (no clasifica IFC)').select_option(palette);v.get_by_label('Contexto explícito').select_option('none');v.get_by_label('Etiquetas en esta vista').select_option('some')
        return v
    ar=view(0,'AR','synthetic-one','arquitectura','DEMO-A01');eq=view(1,'EQ','synthetic-two','otra','DEMO-E01')
    def filter(v,s):v.get_by_label('Filtrar ocurrencias visibles por STEP, GUID o clase (no selecciona)',exact=True).fill(s)
    def shown(v):return {int(x) for x in v.locator('input[data-occ-step]').evaluate_all("xs=>xs.map(x=>x.value)")}
    def checked(v):return {int(x) for x in v.locator('input[data-occ-step]:checked').evaluate_all("xs=>xs.map(x=>x.value)")}
    def selected(v):return {int(line.split(' · ')[0].split()[1]) for line in v.locator('.mc-occ-selected').text_content().splitlines() if line}
    def bulk(v,add=True):return v.locator('.mc-occ-bulk button').nth(0 if add else 1)
    def choose_tag(v,element,tag):
        filter(v,element['guid']);bulk(v).press('Enter')
        row=v.get_by_role('group',name='STEP '+str(element['step_id'])+' · Tag '+tag,exact=True)
        assert not row.get_by_label('Incluir este Tag literal').is_checked()
        row.get_by_label('Incluir este Tag literal').check();row.get_by_label('Modo de colocación').select_option('bbox_center_offset')
        row.get_by_label('X (m)',exact=True).fill('0.25');row.get_by_label('Y (m)',exact=True).fill('0.55');row.get_by_label('Altura de texto (m)').fill('0.12')
        return row
    gear,other=idx['equipment']
    tag=choose_tag(ar,gear,'DEMO-E01');eqtag=choose_tag(eq,other,'DEMO-E02')
    assert selected(ar)=={gear['step_id']} and selected(eq)=={other['step_id']}
    filter(ar,'');first=shown(ar);assert len(first)==50 and gear['step_id'] in first
    assert '49' in bulk(ar).inner_text();bulk(ar).click();assert selected(ar)==first and checked(ar)==first
    assert tag.get_by_label('X (m)',exact=True).input_value()=='0.25' and selected(eq)=={other['step_id']}
    # Height-only batch: explicitly choose the second literal in this view;
    # existing height and other view must never be overwritten or inferred.
    tag2=ar.get_by_role('group',name='STEP '+str(other['step_id'])+' · Tag DEMO-E02',exact=True)
    assert not tag2.get_by_label('Incluir este Tag literal').is_checked()
    tag2.get_by_label('Incluir este Tag literal').check()
    # Relative offset batch is explicitly entered for this view only. The
    # existing absolute placement and all off-view choices are protected.
    tag.get_by_label('Modo de colocación').select_option('absolute_xy')
    mode2=tag2.get_by_label('Modo de colocación');x2=tag2.get_by_label('X (m)',exact=True);y2=tag2.get_by_label('Y (m)',exact=True)
    assert mode2.input_value()==x2.input_value()==y2.input_value()==''
    ox=ar.get_by_label('Desplazamiento común X respecto del centro de caja emitida (m)',exact=True)
    oy=ar.get_by_label('Desplazamiento común Y respecto del centro de caja emitida (m)',exact=True)
    op=ar.locator('.mc-tag-offset button')
    # Partial coordinate and mode without coordinates both protect a row.
    x2.fill('0.34');ox.fill('0.34');oy.fill('0.66');expect(op).to_be_disabled();assert y2.input_value()=='' and mode2.input_value()==''
    x2.fill('');mode2.select_option('bbox_center_offset');ox.fill('0.34');oy.fill('0.66');expect(op).to_be_disabled();assert x2.input_value()==y2.input_value()==''
    mode2.select_option('')
    # Negative/zero are valid declared offsets; unsafe bound/underflow and
    # missing values are not. Do not apply until both fresh values are valid.
    ox.fill('5.01');oy.fill('0');expect(op).to_be_disabled()
    ox.fill('-5');expect(op).to_be_enabled();ox.fill('1e-999');expect(op).to_be_disabled()
    ox.fill('0.34');oy.fill('');expect(op).to_be_disabled()
    oy.fill('0.66');expect(op).to_be_enabled();expect(op).to_have_text('Aplicar desplazamiento relativo a 1 Tags elegidos sin colocación')
    ox.evaluate("el=>el.value='0.35'");op.click()
    expect(page.locator('#mc-error')).to_contain_text('El desplazamiento o la lista de Tags cambió')
    assert mode2.input_value()==x2.input_value()==y2.input_value()==''
    ox.fill('0.34');oy.fill('0.66');project.get_by_label('Escala 1:n').select_option('100')
    assert ox.input_value()==oy.input_value()=='';expect(op).to_be_disabled()
    project.get_by_label('Escala 1:n').select_option('50')
    ox.fill('0.34');oy.fill('0.66');op.press('Enter')
    assert mode2.input_value()=='bbox_center_offset' and x2.input_value()=='0.34' and y2.input_value()=='0.66'
    assert tag.get_by_label('Modo de colocación').input_value()=='absolute_xy' and tag.get_by_label('X (m)',exact=True).input_value()=='0.25'
    assert tag2.get_by_label('Altura de texto (m)').input_value()=='' and eqtag.get_by_label('Modo de colocación').input_value()=='bbox_center_offset' and eqtag.get_by_label('X (m)',exact=True).input_value()=='0.25'
    expect(op).to_be_disabled();assert ox.input_value()==oy.input_value()==''
    batch=ar.get_by_label('Altura común de texto para Tags sin altura (m)',exact=True)
    apply=ar.locator('.mc-tag-height button')
    batch.fill('0.01');expect(apply).to_be_disabled()
    batch.fill('0.12');expect(apply).to_be_enabled();expect(apply).to_have_text('Aplicar altura a 1 Tags elegidos sin altura')
    batch.evaluate("el=>el.value='0.13'");apply.click()
    expect(page.locator('#mc-error')).to_contain_text('La altura, escala o lista de Tags cambió')
    assert tag2.get_by_label('Altura de texto (m)').input_value()=='' and tag.get_by_label('Altura de texto (m)').input_value()=='0.12'
    batch.fill('0.12');project.get_by_label('Escala 1:n').select_option('100')
    assert batch.input_value()=='';batch.fill('0.12');expect(apply).to_be_disabled()
    project.get_by_label('Escala 1:n').select_option('50');assert batch.input_value()=='';batch.fill('0.12')
    expect(ar.locator('.mc-tag-height')).to_contain_text('2,4 mm')
    apply.press('Enter')
    assert tag2.get_by_label('Altura de texto (m)').input_value()=='0.12'
    assert tag.get_by_label('Altura de texto (m)').input_value()=='0.12' and eqtag.get_by_label('Altura de texto (m)').input_value()=='0.12'
    assert tag2.get_by_label('X (m)',exact=True).input_value()=='0.34' and tag2.get_by_label('Y (m)',exact=True).input_value()=='0.66'
    expect(apply).to_be_disabled();assert batch.input_value()==''
    ar.get_by_role('button',name='Página siguiente de ocurrencias').click();second=shown(ar);assert len(second)==50 and not checked(ar)
    bulk(ar).press('Space');assert selected(ar)==first|second and checked(ar)==second
    ar.get_by_role('button',name='Página siguiente de ocurrencias').click();third=shown(ar);assert len(third)==7
    bulk(ar).click();assert selected(ar)==first|second|third and selected(eq)=={other['step_id']}
    bulk(ar,False).click();assert selected(ar)==first|second and not checked(ar)
    # Filter without dispatching the input event: stale displayed page refuses.
    ar.get_by_label('Filtrar ocurrencias visibles por STEP, GUID o clase (no selecciona)',exact=True).evaluate("el=>el.value='IfcWall'")
    bulk(ar).click();assert selected(ar)==first|second
    expect(page.locator('#mc-error')).to_contain_text('La página o las identidades mostradas')
    # Stale visible row identity cannot change either view.
    ar.locator('input[data-occ-step]').first.evaluate("el=>el.dataset.occStep='999999'")
    (bulk(ar,False) if checked(ar) else bulk(ar)).click();assert selected(ar)==first|second and selected(eq)=={other['step_id']}
    expect(page.locator('#mc-error')).to_contain_text('La página o las identidades mostradas')
    # Remove the selected literal explicitly; only its Tag choice disappears.
    filter(ar,gear['guid']);bulk(ar,False).click();assert selected(ar)==(first|second)-{gear['step_id']} and tag.count()==0
    assert eqtag.get_by_label('X (m)',exact=True).input_value()=='0.25' and eqtag.get_by_label('Incluir este Tag literal').is_checked()
    # Preserve an off-page explicit selection while filtering out all rows.
    filter(ar,'NO-SUCH');assert not shown(ar) and bulk(ar).is_disabled() and selected(ar)
    ar.get_by_label('Etiquetas en esta vista').select_option('none')
    # Actual exact serialized choices include all offpage IDs in inventory order.
    t=page.locator('#mc-template-form');req=idx['template_request_choices'];plac=idx['placement_choices']
    t.get_by_label('Lámina de muestra para valores de viñeta').select_option('DEMO-A01')
    t.get_by_label('INSERT de bloque observado').select_option(req['insert_handle'])
    for handle in req['static_text_handles']:t.locator('input[type=checkbox][value="'+handle+'"]').check()
    record=next(x for x in inventory['template']['catalog']['candidates'] if x['insert_handle']==req['insert_handle'])
    for field in req['fields']:
        if field['role']=='paper':continue  # block mode does not bind paper field
        tag=next(x for x in record['field_tags'] if x['tag']==field['tag']);t.get_by_label(tag['tag']+' · '+tag['handle'],exact=True).select_option(field['role'])
    t.get_by_label('Confirmo que la selección es papelería documental neutra, no aprobada').check();t.get_by_label('Confirmo papel en milímetros sin transformación').check()
    for prefix,value in [('Área reservada de viñeta (mm)',plac['reserved_rect_mm']),('Viewport de modelo (mm)',plac['viewport_rect_mm'])]:
        for suffix,x in zip(['X mínima / X','Y mínima / Y','X máxima','Y máxima'],value):t.get_by_label(prefix+' '+suffix,exact=True).fill(str(x))
    t.get_by_label('Confirmo áreas reservadas y viewport declarados').check()
    # Fresh explicit frame is required even for the full guided decision
    # export. This is not required for neutral stationery profile export.
    frame=project.get_by_label('Declaro marco SI común sin transformar coordenadas');frame.uncheck()
    export=btn('Descargar decisiones actuales sin confirmar');expect(export).to_be_disabled()
    expect(page.locator('#mc-export-current-status')).to_contain_text('declara expresamente el marco SI')
    page.evaluate("()=>{window.__blockedExport=0;const create=URL.createObjectURL;URL.createObjectURL=function(...a){window.__blockedExport++;return create.apply(this,a)};document.querySelector('#mc-export-current').dispatchEvent(new Event('click'));}")
    assert page.evaluate("window.__blockedExport")==0 and len(calls)==1 and not frame.is_checked()
    frame.check();expect(export).to_be_enabled();expect(page.locator('#mc-export-current-status')).to_be_empty()
    with page.expect_download() as event:export.click()
    choices=json.loads(event.value.path().read_bytes())
    assert choices['frame_declaration']['confirm_project_si_coordinates_no_transform'] is True
    assert choices['views'][0]['selected_step_ids']==[m['step_id'] for m in inventory['source_inventory']['nonopening_elements'] if m['step_id'] in selected(ar)]
    assert choices['views'][1]['selected_step_ids']==[other['step_id']] and len(choices['views'][1]['literal_tag_labels'])==1
    assert choices['views'][0]['literal_tag_labels']==[] and choices['views'][0]['context_view_ids']==[] and choices['views'][1]['context_view_ids']==[]
    # Advanced editor deliberately permits saving its exact unconfirmed
    # raw draft, unlike the guided full-choice serializer. No consent or
    # candidate is created by this raw export.
    frame.uncheck();page.get_by_text('Editor avanzado de decisiones JSON (opcional)',exact=True).click();page.locator('#mc-advanced').check()
    choices['frame_declaration']['confirm_project_si_coordinates_no_transform']=False
    draft=native.work.canonical(choices);page.locator('#mc-choices').fill(draft.decode())
    expect(export).to_be_enabled();expect(page.locator('#mc-export-current-status')).to_be_empty()
    with page.expect_download() as event:export.click()
    assert event.value.path().read_bytes()==draft
    expect(page.locator('#mc-result')).to_be_hidden();expect(page.locator('#mc-compose')).to_be_disabled()
    assert len(calls)==1 and calls[0].endswith('/mixed-inventory') and not errors
    assert page.evaluate('document.documentElement.scrollWidth<=innerWidth&&localStorage.length===0&&sessionStorage.length===0')
    upload('mc-source','synthetic-pages.ifc',raw+b' ')
    assert page.locator('#mc-decisions').is_hidden() and page.locator('#mc-views > fieldset').count()==0
    page.close()
    print('PASS mixed per-view page scope, relative-offset and height-only batch: actual 107 eligible, keyboard, offpage ordered serialization, other view/Tags retained, stale display rejected, source reset, no native plan/generation or storage',flush=True)

def run(bulk_only=False):
    generated=public_training(False);source=generated['training-mixed.ifc'];template=generated['training-paper.dxf'];idx=json.loads(generated['SOURCE-INDEX.json'])
    sock=socket.socket();sock.bind(('127.0.0.1',0));port=sock.getsockname()[1];token=secrets.token_urlsafe(32);base=f'http://127.0.0.1:{port}'
    app=create_app(hashlib.sha256(token.encode()).hexdigest(),port=port)
    inv_control=ControlledResponse(app,'/mixed-inventory');review_control=ControlledResponse(inv_control,'/mixed-compose-preview');compose_control=ControlledResponse(review_control,'/mixed-compose');plan_control=ControlledResponse(compose_control,'/mixed-drawing-plan');exec_control=ControlledResponse(plan_control,'/mixed-drawing-execute');revision_control=ControlledResponse(exec_control,REVISION_ROUTE)
    server=uvicorn.Server(uvicorn.Config(revision_control,proxy_headers=False,access_log=False,log_level='warning'));thread=threading.Thread(target=lambda:server.run(sockets=[sock]),daemon=True);thread.start()
    try:
        for _ in range(150):
            if server.started:break
            time.sleep(.05)
        assert server.started
        with sync_playwright() as p:
            opts={'headless':True}
            if os.getenv('CHROMIUM_PATH'):opts['executable_path']=os.environ['CHROMIUM_PATH']
            b=p.chromium.launch(**opts)
            run_bulk_scope(b,base,token,generated)
            if bulk_only:b.close();return
            page=b.new_page(accept_downloads=True,viewport={'width':390,'height':844});page.set_default_timeout(30000);urls=[]
            page.on('request',lambda r:urls.append(r.url));page.goto(base+'/#'+token);page.locator('#mixed-compose-panel > summary').press('Space')
            btn=lambda title:page.get_by_role('button',name=title,exact=True)
            def dl(label):
                with page.expect_download() as e:btn(label).click()
                return e.value.path().read_bytes()
            def upload(id,name,data):page.locator('#'+id).set_input_files({'name':name,'mimeType':'application/octet-stream','buffer':data})
            def wait(selector):
                try:page.locator(selector).wait_for(timeout=25000)
                except Exception:
                    print('MC ERROR',page.locator('#mc-error').inner_text(),'MIXED ERROR',page.locator('#mixed-error').inner_text(),flush=True);raise
            upload('mc-source','training-mixed.ifc',source);upload('mc-template','training-paper.dxf',template)
            page.locator('#mc-tags').select_option('yes');ticket=inv_control.arm();btn('Leer inventario mixto exacto').click();wait('#mc-observed')
            first_inventory=ticket.exact();assert json.loads(first_inventory)['status']=='explicit_choices_required'
            # A source catalogue can be coherently resealed but still
            # contradict its own global exact/unique authored Tag claims.
            original=json.loads(first_inventory)
            def duplicate_tag(x):
                rows=[r for r in x['tag_catalogue']['rows'] if r['status']=='explicit_choice_required']
                assert len(rows)>=2;rows[1]['tag']=rows[0]['tag'].lower();rows[1]['tag_utf8_sha256']=native.sha(rows[1]['tag'].encode())
            def floating_count(x):
                next(r for r in x['tag_catalogue']['rows'] if r['status']=='explicit_choice_required')['global_exact_occurrences']=1.0
            def mismatched_identity(x):
                rows=[r for r in x['tag_catalogue']['rows'] if r['status']=='explicit_choice_required']
                rows[0]['guid']=rows[1]['guid']
            def reseal_source(x):
                src=x['source_inventory'];src.pop('inventory_sha256');src['inventory_sha256']=proposal_id(src);x['source_inventory_raw']=native.work.ident(native.work.canonical(src))
            def floor_identity_collision(x):
                src=x['source_inventory'];old=src['storeys'][0]['step_id'];new=src['nonopening_elements'][0]['step_id']
                src['storeys'][0]['step_id']=new
                for m in src['nonopening_elements']:
                    if m['storey'] and m['storey']['step_id']==old:m['storey']['step_id']=new
                reseal_source(x)
            def relation_identity_collision(x):
                src=x['source_inventory'];m=next(m for m in src['nonopening_elements'] if m['membership']=='unique_direct_storey')
                m['containment_relationship']['step_id']=m['step_id'];reseal_source(x)
            fake_inv={'raw':first_inventory}
            def inv_route(route):route.fulfill(status=200,content_type='application/json',body=fake_inv['raw'])
            page.route('**/mixed-inventory',inv_route)
            for mutation in (duplicate_tag,floating_count,mismatched_identity,floor_identity_collision,relation_identity_collision):
                corrupt=copy.deepcopy(original);mutation(corrupt);cat=corrupt['tag_catalogue'];cat.pop('catalog_sha256');cat['catalog_sha256']=proposal_id(cat)
                corrupt.pop('inventory_sha256');corrupt['inventory_sha256']=proposal_id(corrupt);fake_inv['raw']=native.work.canonical(corrupt)
                btn('Leer inventario mixto exacto').click();expect(page.locator('#mc-operation')).to_be_empty(timeout=30000)
                expect(page.locator('#mc-error')).not_to_be_empty();expect(page.locator('#mc-observed')).to_be_hidden()
            fake_inv['raw']=first_inventory;btn('Leer inventario mixto exacto').click();wait('#mc-observed');page.unroute('**/mixed-inventory',inv_route)
            page.locator('#mc-mode').select_option('combined');page.locator('#mc-layout').select_option(idx['paper_layout'])
            for layer in idx['paper_layers']:page.locator('#mc-layers input[value="'+layer+'"]').check()
            ticket=inv_control.arm();btn('Leer entidades del alcance de papel').click();wait('#mc-decisions')
            inventory=dl('Descargar inventario mixto JSON');assert inventory==ticket.exact()
            inv=json.loads(inventory);assert inv['include_tag_catalog'] is True and inv['source_inventory']['source']['sha256']==native.sha(source)
            project=page.locator('#mc-project')
            for k,value in [('ID de receta','SYNTHETIC-TRAINING'),('Referencia de marco SI','Synthetic local SI metre axes, unchanged'),('Código de proyecto','TRAIN-01'),('Título del proyecto','Synthetic learning'),('Oficina','Training office'),('Propósito documental','DEMO ONLY')]:project.get_by_label(k,exact=True).fill(value)
            project.get_by_label('Declaro marco SI común sin transformar coordenadas').check();project.get_by_label('Formato de papel').select_option('A3');project.get_by_label('Escala 1:n').select_option('50')
            for j,(vid,role,mode,palette,sheet,selected) in enumerate([('AR','architecture-cut','section','arquitectura','TRAIN-A01',[idx['wall']]),('EQ','equipment-projection','projection','otra','TRAIN-E01',idx['equipment'])]):
                btn('Añadir vista explícita').click();v=page.locator('#mc-views > fieldset').nth(j)
                for k,value in [('ID de vista',vid),('ID de rol declarado, sin espacios (ej. arquitectura-corte)',role),('Plano Z (m)','1.2'),('Banda inferior (m)','0'),('Banda superior (m)','3' if j==0 else '1.2'),('Alias de nivel de lámina','Training Level'),('Código de lámina',sheet),('Título de lámina','Training wall cut' if j==0 else 'Training objects projection'),('Revisión de lámina','DEMO-R0'),('Fecha de lámina','2000-01-01'),('Preparado por','Training operator')]:v.get_by_label(k,exact=True).fill(value)
                v.get_by_label('Nivel exacto STEP/GUID').select_option(str(idx['storey']['step_id']));v.get_by_label('Tipo de vista').select_option(mode)
                for x in selected:v.locator('input[type=checkbox][value="'+str(x['step_id'])+'"]').check()
                v.get_by_label('Rol de presentación (no clasifica IFC)').select_option(palette)
                v.get_by_label('Contexto explícito').select_option('none' if j==0 else 'some')
                if j:v.locator('input[type=checkbox][value="AR"]').check()
                v.get_by_label('Etiquetas en esta vista').select_option('none' if j==0 else 'some')
                if j:
                    for i,x in enumerate(selected):
                        tag=v.get_by_role('group',name='STEP '+str(x['step_id'])+' · Tag DEMO-E0'+str(i+1),exact=True)
                        tag.get_by_label('Incluir este Tag literal').check()
                    # Explicit common relative offset, not a copied anchor.
                    # The resulting raw choice values equal the previously
                    # individually declared offsets; height remains separate.
                    v.get_by_label('Desplazamiento común X respecto del centro de caja emitida (m)',exact=True).fill('0.15')
                    v.get_by_label('Desplazamiento común Y respecto del centro de caja emitida (m)',exact=True).fill('0.65')
                    v.get_by_role('button',name='Aplicar desplazamiento relativo a 2 Tags elegidos sin colocación',exact=True).click()
                    for i,x in enumerate(selected):
                        tag=v.get_by_role('group',name='STEP '+str(x['step_id'])+' · Tag DEMO-E0'+str(i+1),exact=True)
                        assert tag.get_by_label('Modo de colocación').input_value()=='bbox_center_offset' and tag.get_by_label('X (m)',exact=True).input_value()=='0.15' and tag.get_by_label('Y (m)',exact=True).input_value()=='0.65'
                        assert tag.get_by_label('Altura de texto (m)').input_value()==''
                    v.get_by_label('Altura común de texto para Tags sin altura (m)',exact=True).fill('0.12')
                    v.get_by_role('button',name='Aplicar altura a 2 Tags elegidos sin altura',exact=True).click()
                    for i,x in enumerate(selected):
                        tag=v.get_by_role('group',name='STEP '+str(x['step_id'])+' · Tag DEMO-E0'+str(i+1),exact=True)
                        assert tag.get_by_label('Altura de texto (m)').input_value()=='0.12'
            t=page.locator('#mc-template-form');req=idx['template_request_choices'];plac=idx['placement_choices']
            t.get_by_label('Lámina de muestra para valores de viñeta').select_option('TRAIN-A01');t.get_by_label('INSERT de bloque observado').select_option(req['insert_handle'])
            for handle in req['static_text_handles']:t.locator('input[type=checkbox][value="'+handle+'"]').check()
            for field in req['fields']:
                record=next(x for x in inv['template']['catalog']['candidates'] if x['insert_handle']==req['insert_handle'])
                tag=next(x for x in record['field_tags'] if x['tag']==field['tag']);t.get_by_label(tag['tag']+' · '+tag['handle'],exact=True).select_option(field['role'])
            for group,decision in [('paper_geometry_handles','geometry'),('paper_static_text_handles','static'),('excluded_paper_handles','exclude')]:
                for handle in req[group]:t.get_by_label('Decisión '+handle,exact=True).select_option(decision)
            t.get_by_label('Confirmo que la selección es papelería documental neutra, no aprobada').check();t.get_by_label('Confirmo papel en milímetros sin transformación').check()
            suffix=['X mínima / X','Y mínima / Y','X máxima','Y máxima']
            def rectangle(prefix,value):
                for s,x in zip(suffix,value):t.get_by_label(prefix+' '+s,exact=True).fill(str(x))
            rectangle('Área reservada de viñeta (mm)',plac['reserved_rect_mm']);rectangle('Viewport de modelo (mm)',plac['viewport_rect_mm'])
            for j,region in enumerate(plac['paper_reserved_rects_mm']):
                t.get_by_role('button',name='Agregar región reservada').click();rectangle('Región '+str(j+1)+' (mm)',region)
            rectangle('Inserción del aviso borrador (mm)',plac['draft_warning_insert_mm']);t.get_by_label('Confirmo áreas reservadas y viewport declarados').check()
            assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
            # Progressive disclosure is presentation-only. Collapsing
            # preserves the exact decisions; missing hidden input reopens and
            # focuses its group rather than pretending readiness.
            ar=page.locator('#mc-views > fieldset').nth(0);eqv=page.locator('#mc-views > fieldset').nth(1)
            ar_group=ar.locator('.mc-group').first;eq_group=eqv.locator('.mc-group').first
            ar_group.locator(':scope > summary').press('Space');assert not ar_group.evaluate('e=>e.open')
            expect(ar_group.locator(':scope > summary')).to_contain_text('AR · 1 ocurrencia')
            ar_group.locator(':scope > summary').press('Enter');assert ar_group.evaluate('e=>e.open')
            expect(ar.locator('input[type=checkbox][value="'+str(idx['wall']['step_id'])+'"]')).to_be_checked()
            ar.get_by_label('Título de lámina',exact=True).fill('');ar_group.locator(':scope > summary').press('Space')
            expect(ar_group.locator(':scope > summary')).to_contain_text('decisiones pendientes')
            before=len([url for url in urls if url.endswith('/mixed-compose-preview')]);btn('Revisar candidata de vistas mixtas').click()
            expect(page.locator('#mc-error')).to_contain_text('Título de lámina');assert ar_group.evaluate('e=>e.open')
            expect(ar.get_by_label('Título de lámina',exact=True)).to_be_focused()
            assert len([url for url in urls if url.endswith('/mixed-compose-preview')])==before
            ar.get_by_label('Título de lámina',exact=True).fill('Training wall cut')
            role_input=ar.get_by_label('ID de rol declarado, sin espacios (ej. arquitectura-corte)',exact=True)
            role_input.fill('Corte de arquitectura');btn('Revisar candidata de vistas mixtas').click()
            expect(page.locator('#mc-error')).to_contain_text('ID de rol declarado sin espacios')
            expect(role_input).to_be_focused();assert len([url for url in urls if url.endswith('/mixed-compose-preview')])==before
            role_input.fill('architecture-cut')
            ar.get_by_role('button',name='Contraer edición de esta vista',exact=True).click();assert not ar_group.evaluate('e=>e.open')
            expect(ar_group.locator(':scope > summary')).to_be_focused()
            eqv.get_by_role('button',name='Contraer edición de esta vista',exact=True).click();expect(eq_group.locator(':scope > summary')).to_contain_text('EQ · 2 ocurrencias')
            project.get_by_role('button',name='Contraer proyecto y marco',exact=True).click()
            for title in ('Contraer selección de papelería','Contraer regiones y viewport','Contraer opciones y confirmaciones'):t.get_by_role('button',name=title,exact=True).click()
            assert page.locator('#mc-form .mc-group[open]').count()==0
            expect(t.locator('summary').last).to_contain_text('3/3 declaraciones explícitas')
            assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
            if os.getenv('MIXED_FORM_SCREENSHOT'):page.screenshot(path=os.environ['MIXED_FORM_SCREENSHOT'],full_page=True)
            ticket=review_control.arm();btn('Revisar candidata de vistas mixtas').click();wait('#mc-review-section')
            assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
            review=dl('Descargar revisión de composición');choices=dl('Descargar decisiones exactas')
            assert review==ticket.exact()==composer.compose('training-mixed.ifc',source,'training-paper.dxf',template,inventory,choices)
            r=json.loads(review);assert r['status']=='composition_review_required' and r['label_geometry_placement_verified'] is False and r['professional_approval'] is False
            assert [l['tag'] for l in r['candidate']['recipe']['literal_tag_labels']['labels']]==['DEMO-E01','DEMO-E02']
            expect(page.locator('#mc-compose')).to_be_disabled()
            # Filter navigation changes display only; exact composition review
            # survives until the explicitly selected occurrence changes.
            ar_group.locator(':scope > summary').press('Enter')
            f=ar.get_by_label('Filtrar ocurrencias visibles por STEP, GUID o clase (no selecciona)',exact=True)
            prior_posts=len([u for u in urls if u.endswith('/mixed-compose-preview')])
            f.fill('NO-SUCH-ROW');expect(page.locator('#mc-review-section')).to_be_visible()
            f.fill(idx['wall']['guid']);expect(page.locator('#mc-review-section')).to_be_visible()
            ar.locator('.mc-occ-bulk button').nth(1).click();expect(page.locator('#mc-review-section')).to_be_hidden()
            assert not page.locator('#mc-confirm').is_checked()
            ar.locator('.mc-occ-bulk button').nth(0).click();assert len([u for u in urls if u.endswith('/mixed-compose-preview')])==prior_posts
            assert ar.locator('input[data-occ-step]:checked').count()==1
            ar.get_by_role('button',name='Contraer edición de esta vista',exact=True).click()
            fake={'raw':review}
            def transport(route):route.fulfill(status=200,content_type='application/json',body=fake['raw'])
            page.route('**/mixed-compose-preview',transport)
            for fn in [lambda x:x['candidate']['recipe']['literal_tag_labels']['labels'][0].update(tag='INVENTED'),
                       lambda x:x['candidate']['recipe']['view_bindings'][1].update(context_view_ids=[]),
                       lambda x:x['candidate']['recipe']['native_titleblock']['request']['fields'][0].update(value='WRONG'),
                       lambda x:x['candidate']['recipe'].update(professional_approval=True)]:
                changed=copy.deepcopy(r);fn(changed);q=changed['review'];q['candidate_identities']=composer._ids(changed['candidate']);changed['required_composition_confirmation_sha256']=composer._confirmation(q);fake['raw']=native.work.canonical(changed)
                btn('Revisar candidata de vistas mixtas').click();expect(page.locator('#mc-error')).not_to_be_empty();expect(page.locator('#mc-review-section')).to_be_hidden();expect(page.locator('#mc-compose')).to_be_disabled()
            fake['raw']=review;btn('Revisar candidata de vistas mixtas').click();wait('#mc-review-section');page.unroute('**/mixed-compose-preview',transport)
            # Advanced exact raw fallback explicitly loaded. No consent
            # inherited; exact same candidate must reproduce.
            page.locator('#mc-confirm').check()
            page.get_by_text('Editor avanzado de decisiones JSON (opcional)',exact=True).click()
            incomplete=native.work.canonical({'schema':'mixed-native-composer-choices/v1','inventory_sha256':inv['inventory_sha256']})
            upload('mc-choices-file','decisiones.json',incomplete);expect(page.locator('#mc-choices')).to_have_value(incomplete.decode())
            btn('Revisar candidata de vistas mixtas').click();expect(page.locator('#mc-diagnostics')).to_contain_text('frame_declaration');expect(page.locator('#mc-review-section')).to_be_hidden();expect(page.locator('#mc-compose')).to_be_disabled()
            upload('mc-choices-file','decisiones.json',choices)
            expect(page.locator('#mc-review-section')).to_be_hidden();expect(page.locator('#mc-confirm')).not_to_be_checked()
            expect(page.locator('#mc-advanced')).to_be_checked()
            ticket=review_control.arm();btn('Revisar candidata de vistas mixtas').click();wait('#mc-review-section');assert ticket.exact()==review
            expected_bundle=composer.compose('training-mixed.ifc',source,'training-paper.dxf',template,inventory,choices,r['required_composition_confirmation_sha256'])
            forged=json.loads(expected_bundle);forged['candidate']['recipe']['view_bindings'][1]['context_view_ids']=[];forged.pop('bundle_sha256');forged['bundle_sha256']=proposal_id(forged)
            def forged_bundle(route):route.fulfill(status=200,content_type='application/json',body=native.work.canonical(forged))
            page.route('**/mixed-compose',forged_bundle);page.locator('#mc-confirm').check();btn('Componer candidata exacta confirmada').click();expect(page.locator('#mc-error')).not_to_be_empty();expect(page.locator('#mc-result')).to_be_hidden()
            page.unroute('**/mixed-compose',forged_bundle);ticket=review_control.arm();btn('Revisar candidata de vistas mixtas').click();wait('#mc-review-section');assert ticket.exact()==review
            page.locator('#mc-confirm').check();ticket=compose_control.arm();btn('Componer candidata exacta confirmada').click();wait('#mc-result');bundle=dl('Descargar candidata mixta JSON')
            assert bundle==ticket.exact()==composer.compose('training-mixed.ifc',source,'training-paper.dxf',template,inventory,choices,r['required_composition_confirmation_sha256'])
            inv_raw,decl_raw,recipe_raw=composer.bundle_inputs(bundle)
            btn('Seleccionar candidata y fuentes para el plan de vistas').click();page.get_by_text('Cinco archivos exactos seleccionados',exact=False).wait_for();expect(page.locator('#mixed-plan-section')).to_be_hidden();expect(page.locator('#mixed-execute')).to_be_disabled()
            # Replacing only an identical source/template must not detach
            # the four still-composer-derived selections from their origin.
            # Manual and composer handoffs are separate scopes.
            upload('mixed-template','training-paper.dxf',template)
            expect(page.locator('#mixed-prepare')).to_be_disabled();expect(page.locator('#mixed-source-status')).to_be_empty()
            page.locator('#mixed-compose-panel > summary').click();btn('Seleccionar candidata y fuentes para el plan de vistas').click()
            page.get_by_text('Cinco archivos exactos seleccionados',exact=False).wait_for();expect(page.locator('#mixed-prepare')).to_be_enabled()
            ticket=plan_control.arm();btn('Preparar plan de vistas de sólo lectura').click();wait('#mixed-plan-section');plan=dl('Descargar plan de vistas JSON exacto')
            assert plan==ticket.exact()==native.plan('training-mixed.ifc',source,inv_raw,decl_raw,template,recipe_raw)
            p_report=json.loads(plan);assert p_report['status']=='ready_for_exact_native_draft_confirmation';expect(page.locator('#mixed-execute')).to_be_disabled()
            # Export the actual three submitted byte streams, not the larger
            # composer inventory or a new JSON serialization. No source reads,
            # network, approval or geometry operation on these downloads.
            input_scope=page.locator('#mixed-input-downloads');expect(input_scope).to_be_visible()
            input_downloads={
                'inventory':('Descargar inventario fuente JSON exacto',inv_raw,'inventario-fuente-vistas.json'),
                'declaration':('Descargar declaración de vistas JSON exacta',decl_raw,'declaracion-vistas.json'),
                'recipe':('Descargar receta de vistas JSON exacta',recipe_raw,'receta-vistas.json')}
            saved_inputs={};before_download_urls=list(urls)
            page.evaluate("()=>{window.__downloadReads=0;const read=File.prototype.arrayBuffer;File.prototype.arrayBuffer=function(){window.__downloadReads++;return read.call(this);};}")
            for k,(label,expected,filename) in input_downloads.items():
                with page.expect_download() as event:btn(label).click()
                assert event.value.suggested_filename==filename
                data=event.value.path().read_bytes();saved_inputs[k]=data
                assert data==expected and p_report[k+'_raw']=={'bytes':len(data),'sha256':native.sha(data)}
                expect(page.locator('#mixed-input-download-pins')).to_contain_text(filename+' · '+str(len(data))+' bytes · SHA-256 '+native.sha(data))
            assert page.evaluate("window.__downloadReads")==0 and urls==before_download_urls
            expect(page.locator('#mixed-confirm')).not_to_be_checked();expect(page.locator('#mixed-execute')).to_be_disabled()

            page.locator('#mixed-confirm').check();ticket=exec_control.arm();btn('Generar borradores de vistas confirmados').click();wait('#mixed-result-section');archive=dl('Descargar borradores de vistas ZIP');receipt=dl('Descargar recibo de vistas JSON exacto')
            wire=ticket.exact();n=struct.unpack('>I',wire[:4])[0];assert receipt==wire[4:4+n] and archive==wire[4+n:] and receipt==native.verify('training-mixed.ifc',source,inv_raw,decl_raw,template,recipe_raw,plan,p_report['confirmation_sha256'],archive)
            assert json.loads(receipt)['counts']=={'verified_sheets':2,'verified_artifacts':4,'source_tagged_segments':24,'verified_literal_tag_labels':2}
            # Feed the three actual downloaded JSONs + exact plan and
            # originals into the existing independent six-file batch UI.
            # Same exact plan on both sides is an intake/replay control, NOT
            # evidence of an independent changed-source revision benchmark.
            page.locator('#mixed-revision-panel > summary').click()
            lot=[{'name':name,'mimeType':'application/octet-stream','buffer':data} for name,data in [
                ('training-mixed.ifc',source),('training-paper.dxf',template),('plan-vistas.json',plan),
                *[(input_downloads[k][2],data) for k,data in saved_inputs.items()]]]
            posts_before=[u for u in urls if u.endswith(REVISION_ROUTE)]
            picker=page.locator('#mr-prior-batch-files')
            picker.locator('xpath=../..').locator('summary').first.click();picker.set_input_files(lot)
            handoff=page.locator('#mixed-prepare-current-revision');expect(handoff).to_be_disabled()
            page.locator('#mr-prior-batch-review').click()
            apply=page.locator('#mr-prior-batch-apply');expect(apply).to_be_enabled()
            apply.click();expect(page.locator('#mr-prior-batch-status')).to_contain_text('Seis archivos aplicados')
            before_prior=page.locator('#mr-prior-assigned li').all_text_contents()
            expect(page.locator('#mr-prior-assigned-title')).to_have_text('6/6 archivos asignados a este lado')
            expect(page.locator('#mr-current-assigned-title')).to_have_text('0/6 archivos asignados a este lado')
            expect(handoff).to_be_enabled();reads=page.evaluate('window.__downloadReads');before=list(urls)
            handoff.click()
            expect(page.locator('#mr-current-batch-status')).to_contain_text('preparados en memoria')
            assert page.evaluate('window.__downloadReads')==reads and urls==before
            expect(page.locator('#mr-current-batch-review')).to_be_enabled()
            expect(page.locator('#mr-current-batch-apply')).to_be_disabled()
            expect(page.locator('#mr-current-assigned-title')).to_have_text('0/6 archivos asignados a este lado')
            assert page.locator('#mr-prior-assigned li').all_text_contents()==before_prior
            page.locator('#mr-current-batch-review').click();apply=page.locator('#mr-current-batch-apply');expect(apply).to_be_enabled()
            expect(page.locator('#mr-current-assigned-title')).to_have_text('0/6 archivos asignados a este lado')
            apply.click();expect(page.locator('#mr-current-batch-status')).to_contain_text('Seis archivos aplicados')
            expect(page.locator('#mr-current-assigned-title')).to_have_text('6/6 archivos asignados a este lado')
            assert page.locator('#mr-prior-assigned li').all_text_contents()==before_prior
            expect(page.locator('#mr-frame')).not_to_be_checked()
            expect(page.locator('#mr-compare')).to_be_disabled()
            assert [u for u in urls if u.endswith(REVISION_ROUTE)]==posts_before
            pairs=page.locator('#mr-pairs')
            for v in [x['view_id'] for x in p_report['sheets']]:
                pairs.locator('select[data-prior="'+v+'"]').select_option(v)
            page.locator('#mr-frame').check();ticket=revision_control.arm();page.locator('#mr-compare').click();wait('#mr-result')
            report=json.loads(ticket.exact())
            assert report['counts']['paired_views']==2 and not report['professional_approval'] and not report['drawing_written']
            for side in ('prior','current'):
                assert report[side]['exact_plan_reproduced'] is True
                for k,data in saved_inputs.items():assert report[side][k]=={'bytes':len(data),'sha256':native.sha(data)}
                assert report[side]['plan']=={'bytes':len(plan),'sha256':native.sha(plan)}
            assert len([u for u in urls if u.endswith(REVISION_ROUTE)])==len(posts_before)+1

            # A second handoff is a pending replacement only. Hold its
            # actual apply read through a composer edit; stale source/plan
            # clears proposal and cannot overwrite explicitly applied sides.
            before_current=page.locator('#mr-current-assigned li').all_text_contents()
            handoff.click();expect(page.locator('#mr-result')).to_be_hidden()
            expect(page.locator('#mr-frame')).not_to_be_checked();expect(page.locator('#mr-pairs select')).to_have_count(0)
            page.locator('#mr-current-batch-review').click();expect(apply).to_be_enabled()
            page.evaluate("()=>{const original=File.prototype.arrayBuffer;window.__holdHandoff=true;File.prototype.arrayBuffer=async function(){const bytes=await original.call(this);if(window.__holdHandoff){window.__holdHandoff=false;await new Promise(resolve=>window.__releaseHandoff=resolve);}return bytes;}}")
            apply.click()
            for _ in range(200):
                if page.evaluate("Boolean(window.__releaseHandoff)"):break
                page.wait_for_timeout(25)
            assert page.evaluate("Boolean(window.__releaseHandoff)")
            expect(page.locator('#mr-current-batch-status')).to_contain_text('Recomprobando')
            page.locator('#mixed-compose-panel > summary').click();page.locator('#mc-choices').fill(choices.decode()+' ')
            expect(page.locator('#mc-result')).to_be_hidden();expect(page.locator('#mixed-plan-section')).to_be_hidden();expect(page.locator('#mixed-result-section')).to_be_hidden();expect(page.locator('#mixed-prepare')).to_be_disabled()
            expect(input_scope).to_be_hidden();expect(page.locator('#mixed-input-download-pins')).to_be_empty()
            for k in input_downloads:expect(page.locator('#mixed-download-input-'+k)).to_be_disabled()
            # Even calling stale handlers directly cannot create a download.
            page.evaluate("()=>{window.__staleDownloads=0;const make=URL.createObjectURL;URL.createObjectURL=function(...a){window.__staleDownloads++;return make.apply(this,a)};for(const k of ['inventory','declaration','recipe'])document.querySelector('#mixed-download-input-'+k).dispatchEvent(new Event('click'));}")
            assert page.evaluate("window.__staleDownloads")==0


            expect(page.locator('#mr-current-batch-status')).to_contain_text('El plan que preparó este lote cambió')
            expect(page.locator('#mr-current-batch-review')).to_be_disabled();expect(apply).to_be_disabled()
            page.evaluate("window.__releaseHandoff();window.__releaseHandoff=null")
            expect(handoff).to_be_disabled()
            handoff.evaluate("el=>el.dispatchEvent(new Event('click'))")
            assert page.locator('#mr-prior-assigned li').all_text_contents()==before_prior
            assert page.locator('#mr-current-assigned li').all_text_contents()==before_current
            expect(page.locator('#mr-compare')).to_be_disabled()
            page.locator('#mr-current-batch-discard').click()
            expect(page.locator('#mr-pairs select')).to_have_count(2)
            expect(page.locator('#mr-frame')).not_to_be_checked();expect(page.locator('#mr-compare')).to_be_disabled()

            # A rehashed inventory false authority cannot become an input.
            forged=json.loads(first_inventory);forged['professional_approval']=True;forged.pop('inventory_sha256');forged['inventory_sha256']=proposal_id(forged)
            def inventory_route(route):route.fulfill(status=200,content_type='application/json',body=native.work.canonical(forged))
            page.route('**/mixed-inventory',inventory_route);btn('Leer inventario mixto exacto').click();expect(page.locator('#mc-error')).not_to_be_empty();expect(page.locator('#mc-observed')).to_be_hidden();page.unroute('**/mixed-inventory',inventory_route)
            # Hold a successful real inventory across same-name source edit.
            held=inv_control.arm(hold=True)
            with page.expect_response(lambda x:x.url==base+'/mixed-inventory') as ev:btn('Leer inventario mixto exacto').click()
            assert ev.value.status==200
            try:upload('mc-source','training-mixed.ifc',b'X'+source[1:]);expect(page.locator('#mc-observed')).to_be_hidden()
            finally:held.release.set()
            assert held.exact()==first_inventory
            expect(page.locator('#mc-decisions')).to_be_hidden()
            assert page.evaluate('document.documentElement.scrollWidth<=innerWidth&&localStorage.length===0&&sessionStorage.length===0') and all(x.startswith(base+'/') for x in urls) and token not in '\n'.join(urls)
            b.close()
        print('PASS guided public synthetic form-only scope→exact candidate→separate typed plan/consent→2 sheets/24 lines/2 literal Tags; advanced exact fallback and missing-decision diagnostics, 11 rehashed attacks, exact original-input downloads/stale revocation and actual in-memory current handoff and comparison intake, stale held response and partial manual/composer handoff isolated, explicit keyboard collapse and missing-hidden-field focus, no storage/external/approval.')
    finally:server.should_exit=True;thread.join(timeout=5)
if __name__=='__main__':run(bulk_only='--bulk-only' in sys.argv)
