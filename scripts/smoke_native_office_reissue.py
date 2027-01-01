"""Real Chromium smoke: selected native stationery → IFC issue → two local reissues.

Run from repo root after frontend npm run build:
  CHROMIUM_PATH=/path/to/chromium python scripts/smoke_native_office_reissue.py
Uses only synthetic IFC/DXF, private loopback HTTP, no external deployment.
"""
import copy
import io
import json
import os
from pathlib import Path
import re
import socket
import sys
import tempfile
import threading
import time
import zipfile

import fitz
import uvicorn
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from playwright.sync_api import sync_playwright

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'backend'))
sys.path.insert(0,str(ROOT/'backend'/'tests'))
from main import app
from app.core.cad_base import read_document
from app.core.cad_revision import sha,parse
from app.core.native_reissue import inspect_package
from test_plan_compiler import box_ifc
from test_native_ifc_compiler import fixture

BUILD=ROOT/'frontend'/'build'
DISCIPLINE_LABELS={'arquitectura':'Arquitectura','alcantarillado':'Alcantarillado','agua_potable':'Agua potable','electricidad':'Electricidad','estructura':'Estructura','hvac':'Climatización (HVAC)'}


def configure_frontend():
    app.mount('/static',StaticFiles(directory=BUILD/'static'),name='native-smoke-static')
    app.mount('/examples',StaticFiles(directory=BUILD/'examples'),name='native-smoke-examples')
    @app.get('/produccion')
    def frontend():
        return FileResponse(BUILD/'index.html')


def select(page,label,option):
    page.get_by_role('combobox',name=re.compile(r'^'+re.escape(label)+r'(?:$| )')).click(timeout=15000)
    page.get_by_role('option',name=option,exact=isinstance(option,str)).click()


def write_models(parent,files):
    parent.mkdir()
    paths=[]
    for name,blob in files:
        p=parent/name;p.write_bytes(blob);paths.append(str(p))
    return paths


def download(page,label,path,timeout=150000):
    with page.expect_download(timeout=timeout) as d:
        page.get_by_role('button',name=label,exact=True).click()
    assert d.value.failure() is None
    d.value.save_as(path)
    return path.read_bytes()


def artifacts(raw):
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        files={name:z.read(name) for name in z.namelist()}
    manifest=json.loads(files['manifest.json'])
    assert manifest['status']=='documentary_draft_review_required'
    assert manifest.get('professional_approval') is not True
    return manifest,files,{s['discipline']:s for s in manifest['sheets']}


def verify_sheet(sheet,files,template_sha,revision):
    dxf=next(p for p in sheet['files'] if p.endswith('.dxf'))
    pdf=next(p for p in sheet['files'] if p.endswith('.pdf'))
    assert all(sha(files[p])==h for p,h in sheet['files'].items())
    d=read_document(files[dxf]);layout=d.layouts.get('LAMINA')
    assert d.units==6
    assert layout.dxf_layout.dxf.limmin.isclose((0,0,0)) and layout.dxf_layout.dxf.limmax.isclose((420,297,0))
    assert layout.dxf_layout.dxf.left_margin==layout.dxf_layout.dxf.bottom_margin==0
    ins=layout.query('INSERT')[0]
    assert {a.dxf.tag:a.dxf.text for a in ins.attribs}=={
        'ID':sheet['sheet_metadata']['sheet_id'],'REV':revision,'SCALE':'1:50'}
    vp=[v for v in layout.query('VIEWPORT') if v.dxf.id>1][0]
    assert vp.dxf.center.isclose((210,155,0)) and abs(vp.dxf.view_height-9.5)<1e-8 and vp.dxf.flags&16384
    native=sheet['native_titleblock'];component=native['content_signature_component']
    assert component['source_sha256']==template_sha and native['output_sha256']==sha(files[dxf])
    assert sheet['native_model_sha256']
    assert vp.dxf.view_center_point.isclose((*component['view_center_m'],0))
    assert any('BORRADOR DOCUMENTAL' in e.dxf.text for e in layout.query('TEXT'))
    assert all(e.has_xdata('ARQUITECT') for e in d.modelspace().query('LINE'))
    assert b'PRIVATE_MODEL' not in files[dxf] and b'PRIVATE_OLD' not in files[dxf]
    with fitz.open(stream=files[pdf],filetype='pdf') as doc:
        text=doc[0].get_text()
        assert all(t in text for t in (sheet['sheet_metadata']['sheet_id'],revision,'1:50','BORRADOR DOCUMENTAL'))
        assert 'PRIVATE' not in text


def first_issue(page,url,paths,template_path,cfg,first_path):
    page.goto(url)
    page.get_by_label('Modelos IFC para planos').set_input_files(paths)
    for name,disc in cfg['disciplines'].items():
        select(page,'Especialidad '+name,DISCIPLINE_LABELS[disc])
    page.get_by_role('checkbox',name=re.compile('Confirmo que los IFC comparten')).check()
    select(page,'Escala','1:50')
    page.get_by_text('Viñeta y registro de tu oficina (opcional)',exact=True).click()
    page.get_by_role('button',name='Preparar plantilla editable',exact=True).click()
    page.get_by_label('Registro y viñeta JSON').fill(json.dumps(cfg['sheet_profile'],ensure_ascii=False))
    page.get_by_role('button',name='Aplicar registro de oficina').click()
    page.get_by_role('checkbox',name='Usar viñeta DXF nativa de oficina (opcional)').check()
    page.get_by_label('DXF para viñeta nativa').set_input_files(str(template_path))
    page.get_by_role('button',name='Inventariar viñetas de papel').click()
    page.get_by_text('1 INSERT de papel',exact=False).wait_for(timeout=30000)
    req=cfg['native_titleblock']['request']
    select(page,'INSERT de viñeta',re.compile(r'A3 · OFFICE · '+req['insert_handle']+r'$'))
    page.get_by_role('checkbox',name=req['static_text_handles'][0]+' · DOCUMENT',exact=True).check()
    for field,role in zip(req['fields'],['Código lámina','Revisión','Escala']):
        select(page,'Rol explícito '+field['tag'],role)
        page.get_by_label('Nuevo valor '+field['tag']).fill(field['value'])
    page.get_by_role('checkbox',name='Confirmo que el layout usa mm de papel y escala nominal 1:1.').check()
    page.get_by_role('checkbox',name='Confirmo que las entidades seleccionadas son papelería neutra autorizada, sin firmas ni sellos.').check()
    page.get_by_role('button',name='Preparar viñeta editable').click()
    page.get_by_label('Vista aproximada de viñeta confirmable').wait_for(timeout=30000)
    page.get_by_role('checkbox',name='Confirmo esta propuesta y revisaré en CAD antes de usarla.').check()
    page.get_by_role('button',name='Usar viñeta confirmada en planos IFC').click()
    for key,label in [('reserved_rect_mm','Área de viñeta'),('viewport_rect_mm','Ventana del modelo')]:
        for coord,value in zip(['X mín','Y mín','X máx','Y máx'],cfg['native_titleblock']['placement'][key]):
            page.get_by_label(label+' '+coord).fill(str(value))
    page.get_by_label('Áreas de papel propuestas').wait_for()
    page.get_by_role('checkbox',name='Confirmo estas áreas explícitas de papel, reservadas sin superposición.').check()
    raw=download(page,'Generar paquete de planos PDF + DXF',first_path)
    m,f,s=artifacts(raw)
    assert m['config']['native_titleblock']['request']==req
    assert m['config']['native_titleblock']['confirmation_sha256']==cfg['native_titleblock']['confirmation_sha256']
    assert set(s)=={'arquitectura','alcantarillado'} and template_path.read_bytes() not in f.values()
    for sheet in s.values():verify_sheet(sheet,f,req['source_sha256'],'R1')
    print('PASS: exact native titleblock inventory/fields/confirmation + paper/viewport → real browser IFC first issue')


def find_review(page,previous_path,previous_raw,old_paths,new_paths,template_path,new_profile):
    page.get_by_label('ZIP previo para reemisión nativa').set_input_files(str(previous_path))
    page.get_by_role('button',name='Inventariar emisión anterior').click()
    page.get_by_text('SHA paquete: '+sha(previous_raw),exact=True).wait_for(timeout=30000)
    previous_config=artifacts(previous_raw)[0]['config']
    page.get_by_text('SHA plantilla exacta: '+previous_config['native_titleblock']['request']['source_sha256'],exact=True).wait_for()
    page.get_by_label('IFC anteriores para reemisión nativa').set_input_files(old_paths)
    page.get_by_label('IFC nuevos para reemisión nativa').set_input_files(new_paths)
    page.get_by_label('Plantilla original para reemisión nativa').set_input_files(str(template_path))
    editable={k:copy.deepcopy(v) for k,v in previous_config.items() if k!='native_titleblock'}
    editable['sheet_profile']=copy.deepcopy(new_profile)
    page.get_by_label('Configuración y registro actual de reemisión (JSON)').fill(json.dumps(editable,ensure_ascii=False))


def preview_error(page,message):
    page.get_by_role('button',name='Verificar fuentes y comparar láminas').click()
    page.get_by_role('alert').filter(has_text=re.compile(message)).wait_for(timeout=150000)
    assert page.get_by_role('button',name='Descargar reemisión nativa confirmada').count()==0


def finish_reissue(page,out_path,unchanged_rev,new_rev):
    page.get_by_role('button',name='Verificar fuentes y comparar láminas').click()
    page.get_by_text('Conservar bytes · '+unchanged_rev+' → '+unchanged_rev,exact=True).wait_for(timeout=150000)
    page.get_by_text(re.compile('Regenerar · .* → '+new_rev+r'$')).wait_for()
    page.get_by_text('Tras confirmar: conservar bytes v2 re-leídos, no verificar píxeles.',exact=True).wait_for()
    page.get_by_text('Tras confirmar: exigir verificación v2 de extremos al generar; todavía no generado.',exact=True).wait_for()
    page.get_by_role('checkbox',name='Confirmo estas acciones exactas, incluidas las láminas retiradas y las que se conservan byte por byte.').check()
    out=download(page,'Descargar reemisión nativa confirmada',out_path)
    inspect_package(out)
    _,_,verified_sheets=artifacts(out)
    assert all(x['native_pdf_emission']['schema']=='native-ifc-pdf-vector-emission/v2' and x['native_pdf_emission']['endpoint_multiset_rechecked'] is True and x['native_pdf_emission']['pixel_visibility_verified'] is False for x in verified_sheets.values())
    return out


def tamper_previous(raw):
    m,parts,s=artifacts(raw);key='planos/arquitectura.dxf'
    # Change actual LINE geometry with self-consistent file/manifest hashes:
    # source geometry evidence must still reject.
    _,lines,pairs=parse(parts[key])
    handle=read_document(parts[key]).modelspace().query('LINE')[0].dxf.handle
    index=None
    for start,pair in enumerate(pairs):
        if pair!=(0,'LINE'):continue
        end=start+1
        while end<len(pairs) and pairs[end][0]!=0:end+=1
        if (5,handle) in pairs[start:end]:
            index=next(i for i in range(start+1,end) if pairs[i][0]==10);break
    assert index is not None
    line=lines[2*index+1];ending=line[len(line.rstrip('\r\n')):]
    lines[2*index+1]='99.0'+ending
    parts[key]=''.join(lines).encode()
    for sheet in [*m['sheets'],*m['levels'][0]['sheets']]:
        if sheet['discipline']=='arquitectura':
            sheet['files'][key]=sha(parts[key]);sheet['native_titleblock']['output_sha256']=sha(parts[key])
    parts['manifest.json']=json.dumps(m,ensure_ascii=False).encode()
    out=io.BytesIO()
    with zipfile.ZipFile(out,'w',zipfile.ZIP_DEFLATED) as z:
        for n,b in parts.items():z.writestr(n,b)
    return out.getvalue()


def run():
    assert (BUILD/'index.html').is_file(),'Run frontend npm run build first.'
    configure_frontend()
    sock=socket.socket();sock.bind(('127.0.0.1',0));port=sock.getsockname()[1]
    server=uvicorn.Server(uvicorn.Config(app,log_level='warning'))
    thread=threading.Thread(target=lambda:server.run(sockets=[sock]),daemon=True);thread.start()
    for _ in range(100):
        if server.started:break
        time.sleep(.05)
    assert server.started
    try:
        with tempfile.TemporaryDirectory() as tmp,sync_playwright() as p:
            base=Path(tmp)
            old_files,cfg,template=fixture()
            # Change only sanitary geometry inside unchanged architecture bounds.
            current_files=[old_files[0],(old_files[1][0],box_ifc('IfcPipeSegment',(1.,0.,2.),length=2.2,width=.1,height=.1))]
            old_paths=write_models(base/'prior',old_files)
            current_paths=write_models(base/'current',current_files)
            stale_paths=write_models(base/'stale',[old_files[0],(old_files[1][0],old_files[1][1]+b'\n')])
            source=base/'template.dxf';source.write_bytes(template)
            wrong_dir=base/'wrong';wrong_dir.mkdir();wrong_template=wrong_dir/'template.dxf';wrong_template.write_bytes(template+b'\n')
            options={'headless':True}
            if os.environ.get('CHROMIUM_PATH'):options['executable_path']=os.environ['CHROMIUM_PATH']
            browser=p.chromium.launch(**options)
            page=browser.new_page(viewport={'width':1440,'height':1100})
            page.set_default_timeout(15000)
            first_path=base/'first.zip'
            first_issue(page,f'http://127.0.0.1:{port}/produccion',old_paths,source,cfg,first_path)
            first=first_path.read_bytes();_,first_files,first_sheets=artifacts(first)
            profile2=copy.deepcopy(cfg['sheet_profile']);profile2['sheets'][1]['revision']='R2'
            page.get_by_role('button',name='Abrir reemisión nativa local').click()
            find_review(page,first_path,first,old_paths,current_paths,wrong_template,profile2)
            preview_error(page,'DXF fuente exacto')
            page.get_by_label('Plantilla original para reemisión nativa').set_input_files(str(source))
            page.get_by_label('IFC anteriores para reemisión nativa').set_input_files(stale_paths)
            preview_error(page,'IFC anteriores exactos')
            print('PASS: wrong exact template SHA and stale prior IFC bytes rejected in browser')
            bad=base/'tampered.zip';bad_raw=tamper_previous(first);bad.write_bytes(bad_raw)
            find_review(page,bad,bad_raw,old_paths,current_paths,source,profile2)
            preview_error(page,'Geometría o etiquetas de modelo IFC previo|Geometría.*previo|No se reproduce firma')
            print('PASS: self-rehashed tampered prior native modelspace rejected by independent source evidence')
            find_review(page,first_path,first,old_paths,current_paths,source,profile2)
            second_path=base/'second.zip';second=finish_reissue(page,second_path,'R1','R2')
            _,second_files,second_sheets=artifacts(second)
            a=second_sheets['arquitectura'];b=second_sheets['alcantarillado']
            assert a['files']==first_sheets['arquitectura']['files']
            assert all(first_files[n]==second_files[n] for n in a['files'])
            assert a['artifact_origin']['reference_sha256']==sha(first)
            assert b['native_model_sha256']!=first_sheets['alcantarillado']['native_model_sha256']
            verify_sheet(a,second_files,sha(template),'R1');verify_sheet(b,second_files,sha(template),'R2')
            first_origin=b['artifact_origin']
            print('PASS: changed specialty geometry/revision regenerated; architecture members byte-identical')
            profile3=copy.deepcopy(profile2);profile3['sheets'][0]['revision']='R3'
            find_review(page,second_path,second,current_paths,current_paths,source,profile3)
            third=finish_reissue(page,base/'third.zip','R2','R3')
            _,third_files,third_sheets=artifacts(third)
            kept=third_sheets['alcantarillado']
            assert kept['artifact_origin']==first_origin and kept['files']==b['files']
            assert all(second_files[n]==third_files[n] for n in kept['files'])
            verify_sheet(kept,third_files,sha(template),'R2');verify_sheet(third_sheets['arquitectura'],third_files,sha(template),'R3')
            assert source.read_bytes()==template
            print('PASS: repeated native reissue preserves historical specialty bytes/provenance; documentary draft only')
            browser.close()
    finally:
        server.should_exit=True;thread.join(timeout=5)


if __name__=='__main__':run()
