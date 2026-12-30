"""Synthetic independently authored role sources, not classification/design evidence."""
import copy,io,json,zipfile
from pathlib import Path
import ezdxf,fitz,ifcopenshell,ifcopenshell.api,numpy as np,pytest
from app.core import drawing_production_work_order as work, drawing_order_composer as composer, plan_compiler as compiler
from app.core import native_draft_receipt_inspection as inspector
from app.core import mixed_native_composer as mixed
from test_native_ifc_compiler import fixture as native_fixture
from test_plan_compiler import box_ifc
from test_drawing_order_composer import choices_from_order
from test_declared_ifc_native import data as mixed_data
from test_mixed_native_composer import choice_from_old

NEW={'calefaccion':'IfcPipeSegment','ventilacion':'IfcDuctSegment','gas':'IfcPipeSegment','telecomunicaciones':'IfcCableCarrierSegment'}
ROLES={'arquitectura':'IfcWall','hvac':'IfcDuctSegment',**NEW}


def authored_model(kind,origin,length):
    m=ifcopenshell.file.from_string(box_ifc(kind,origin,length=length,width=.1,height=3 if kind=='IfcWall' else .1).decode())
    floor=ifcopenshell.api.run('root.create_entity',m,ifc_class='IfcBuildingStorey',name='Authored synthetic floor')
    ifcopenshell.api.run('aggregate.assign_object',m,products=[floor],relating_object=m.by_type('IfcProject')[0])
    ifcopenshell.api.run('geometry.edit_object_placement',m,product=floor,matrix=np.eye(4),is_si=True)
    ifcopenshell.api.run('spatial.assign_container',m,products=m.by_type('IfcElement'),relating_structure=floor)
    return m.to_string().encode(),{'level':'Nivel 1','storey_guid':floor.GlobalId,'storey_step_id':floor.id()}


@pytest.fixture(scope='module')
def six_sources():
    _,cfg,template=native_fixture();files={'office.dxf':template};sources=[];sheets=[]
    cfg['levels']=[{k:cfg.pop(k) for k in ('level','section_z','band_bottom','band_top')}];cfg['paper']='A3';cfg['room_tags']=False;cfg['disciplines']={}
    for i,(role,kind) in enumerate(ROLES.items()):
        name=role+'.ifc';blob,binding=authored_model(kind,(0.,0.,0.) if i==0 else (.25*i,.01*i,2.),5. if i==0 else .75+i*.1)
        files[name]=blob;cfg['disciplines'][name]=role;sources.append({'identity':{'name':name,**work.ident(blob)},'discipline':role,'level_bindings':[binding]})
        sheets.append({'level':'Nivel 1','discipline':role,'sheet_id':'A01' if i==0 else f'S{i:02d}','title':role,'revision':'R1','date':'2026-12-29','prepared_by':'Synthetic operator'})
    cfg['sheet_profile']['sheets']=sheets
    order={'schema':work.SCHEMA,'work_order_id':'SYNTHETIC-DISTINCT-ROLES','frame_declaration':{'reference':'Synthetic explicit common-frame declaration; not alignment verification','confirm_common_project_coordinates':True},'sources':sources,'native_template':{'name':'office.dxf',**work.ident(template)},'compiler_manifest':cfg}
    return order,files


def test_actual_six_role_ordinary_composition_plan_output_and_receipt(six_sources):
    order,files=six_sources;original={n:work.sha(b) for n,b in files.items()}
    names=[s['identity']['name'] for s in order['sources']];inventory=composer.inventory(names,'office.dxf',files)
    choices=work.canonical(choices_from_order(order,inventory));review=json.loads(composer.compose(inventory,choices,files))
    assert review['status']=='template_preview_required'
    actual_order=composer.compose(inventory,choices,files,review['required_template_confirmation_sha256'])
    assert json.loads(actual_order)==order
    plan=work.plan(actual_order,files);p=json.loads(plan);assert p['status']=='ready_for_exact_drawing_confirmation',p.get('blockers')
    assert {s['discipline'] for s in p['source_level_evidence']}==set(ROLES)
    assert len({s['level_binding']['storey_guid'] for s in p['source_level_evidence']})==6
    for s in p['source_level_evidence']:
        assert s['source']['sha256']==original[s['source']['name']]
    output,receipt_raw=work.execute_with_receipt(actual_order,files,plan,p['confirmation_sha256']);r=json.loads(receipt_raw)
    assert r['counts']['verified_sheets']==6 and r['counts']['verified_artifacts']==12
    assert {s['discipline'] for s in r['sheets']}==set(ROLES)
    assert r['exact_emitted_source_tags_rechecked'] and not r['alignment_verified'] and not r['design_inferred'] and not r['professional_approval']
    assert inspector.inspect(r)['declared_status']=='received_documentary_review_required'
    with zipfile.ZipFile(io.BytesIO(output)) as z:
        for role,kind in ROLES.items():
            s=next(x for x in r['sheets'] if x['discipline']==role)
            expected={'arquitectura_IFCWALL'}|({f'{role}_{kind.upper()}'} if role!='arquitectura' else set())
            dxf=z.read(f'planos/{role}.dxf');pdf=z.read(f'planos/{role}.pdf');doc=ezdxf.read(io.StringIO(dxf.decode()))
            lines=list(doc.modelspace().query('LINE'));assert {e.dxf.layer for e in lines}==expected
            for line in lines:
                layer=line.dxf.layer;source_role=layer.split('_IFC')[0]
                assert doc.layers.get(layer).dxf.color==compiler.COLORS[source_role]
                assert line.get_xdata('ARQUITECT')[0].value==original[source_role+'.ifc']
            with fitz.open(stream=pdf,filetype='pdf') as d:
                assert s['sheet_id'] in d[0].get_text()
                assert any(x.get('color') and tuple(x['color'])==pytest.approx(compiler.PDF_COLORS[role],abs=1e-6) for x in d[0].get_drawings())
            assert s['files'][f'planos/{role}.dxf']==work.sha(dxf) and s['files'][f'planos/{role}.pdf']==work.sha(pdf)
    assert original=={n:work.sha(b) for n,b in files.items()}


def test_new_roles_do_not_remove_unique_source_frame_and_bounds_guards(six_sources):
    order,files=six_sources;bad=copy.deepcopy(order);bad['frame_declaration']['confirm_common_project_coordinates']=False
    with pytest.raises(ValueError,match='coordenadas'):work.order_inputs(work.canonical(bad))
    bad=copy.deepcopy(order);bad['sources'][-1]['discipline']='calefaccion';bad['compiler_manifest']['disciplines']['telecomunicaciones.ifc']='calefaccion'
    with pytest.raises(ValueError):work.order_inputs(work.canonical(bad))
    bad=copy.deepcopy(order);bad['sources'].append(copy.deepcopy(bad['sources'][0]))
    with pytest.raises(ValueError,match='1–6'):work.order_inputs(work.canonical(bad))
    bad=copy.deepcopy(order);altered=dict(files);blob,binding=authored_model('IfcDuctSegment',(500.,500.,2.),1.)
    name='ventilacion.ifc';altered[name]=blob;s=next(x for x in bad['sources'] if x['discipline']=='ventilacion');s['identity']={'name':name,**work.ident(blob)};s['level_bindings']=[binding]
    p=json.loads(work.plan(work.canonical(bad),altered));assert p['status']=='blocked'
    assert any(['Nivel 1','ventilacion'] in x.get('missing_sheets',[]) for x in p['blockers']),p['blockers']


@pytest.mark.parametrize('role',list(NEW))
def test_mixed_presentation_binding_retains_role_without_classification(role):
    args,_=mixed_data(False);name,blob,inv,decl,template,recipe=args
    bundle=mixed.inventory(name,blob,'office.dxf',template,include_tag_catalog=False);choices=choice_from_old(args,bundle)
    choices['views'][1]['palette_role']=role
    inputs=(name,blob,'office.dxf',template,bundle,work.canonical(choices))
    review=json.loads(mixed.compose(*inputs));assert review['status']=='composition_review_required'
    result=mixed.compose(*inputs,review['required_composition_confirmation_sha256']);i,d,r=mixed.bundle_inputs(result)
    r=json.loads(r);assert r['view_bindings'][1]['palette_role']==role
    assert r['sheet_profile']['sheets'][1]['discipline']==role
    assert not json.loads(result)['geometry_evaluated'] and not json.loads(result)['professional_approval']
    assert json.loads(d)['views'][1]['selected_occurrences']==json.loads(decl)['views'][1]['selected_occurrences']


def test_role_palette_parity_and_legacy_colors():
    assert compiler.COLORS['hvac']==3 and compiler.PDF_COLORS['hvac']==(.1,.5,.1)
    assert set(compiler.COLORS)==set(compiler.PDF_COLORS)==compiler.DISCIPLINES
    assert len({compiler.COLORS[r] for r in ROLES})==6 and len({compiler.PDF_COLORS[r] for r in ROLES})==6
    root=Path(__file__).resolve().parents[2];assets=root/'backend/app/local_work_order_portal_assets'
    # Independent literal synchronization of local browser allowlists/palettes.
    for role in NEW:
        assert (assets/'drawing-compose.js').read_text().count("'"+role+"'")==2
        assert "'"+role+"'" in (assets/'mixed-drawing.js').read_text()
        palette=','.join(str(x).lstrip('0') if x!=0 else '0' for x in compiler.PDF_COLORS[role]);assert role+':['+palette+']' in (assets/'mixed-compose.js').read_text()


def test_native_selective_reissue_keeps_other_independent_specialty_bytes(six_sources):
    from app.core.native_reissue import inspect_package,preview_reissue,export_reissue
    order,files=six_sources;cfg=copy.deepcopy(order['compiler_manifest'])
    roles={'arquitectura','calefaccion','ventilacion'}
    cfg['disciplines']={n:r for n,r in cfg['disciplines'].items() if r in roles}
    cfg['sheet_profile']['sheets']=[s for s in cfg['sheet_profile']['sheets'] if s['discipline'] in roles]
    models=[(n,files[n]) for n in cfg['disciplines']];template=files['office.dxf']
    old=compiler.compile_plans(models,cfg,native_template_blob=template)
    updated=copy.deepcopy(cfg);next(s for s in updated['sheet_profile']['sheets'] if s['discipline']=='calefaccion')['revision']='R2'
    preview=preview_reissue(old,models,models,template,updated);actions={x['discipline']:x['action'] for x in preview['actions']}
    assert actions=={'arquitectura':'copied_unchanged','ventilacion':'copied_unchanged','calefaccion':'regenerated'}
    new=export_reissue(old,models,models,template,updated,preview['confirmation_sha256'])
    a,b=inspect_package(old),inspect_package(new)
    for role in ('arquitectura','ventilacion'):
        paths=a['sheets'][('Nivel 1',role)]['files'];assert paths==b['sheets'][('Nivel 1',role)]['files']
        assert all(a['files'][path]==b['files'][path] for path in paths)
    assert b['sheets'][('Nivel 1','calefaccion')]['sheet_metadata']['revision']=='R2'
