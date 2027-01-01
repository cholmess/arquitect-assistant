import io,json,math,zipfile
import ezdxf,fitz,httpx,ifcopenshell,ifcopenshell.api,numpy as np,pytest
from app.core.plan_compiler import compile_plans,geometry,sha
from app.core.plan_geometry import cut_triangles,band_outline
from main import app

def box_ifc(kind='IfcWall',origin=(0.,0.,0.),length=5.,width=.2,height=3.):
    f=ifcopenshell.api.run('project.create_file',version='IFC4')
    project=ifcopenshell.api.run('root.create_entity',f,ifc_class='IfcProject',name='Test Project')
    units=[ifcopenshell.api.run('unit.add_si_unit',f,unit_type='LENGTHUNIT',prefix='MILLI')]
    ifcopenshell.api.run('unit.assign_unit',f,units=units)
    context=ifcopenshell.api.run('context.add_context',f,context_type='Model')
    body=ifcopenshell.api.run('context.add_context',f,context_type='Model',context_identifier='Body',target_view='MODEL_VIEW',parent=context)
    elem=ifcopenshell.api.run('root.create_entity',f,ifc_class=kind,name='Element')
    rep=ifcopenshell.api.run('geometry.add_wall_representation',f,context=body,length=length,height=height,thickness=width)
    ifcopenshell.api.run('geometry.assign_representation',f,product=elem,representation=rep)
    matrix=np.eye(4);matrix[:3,3]=origin
    ifcopenshell.api.run('geometry.edit_object_placement',f,product=elem,matrix=matrix,is_si=True)
    return f.to_string().encode()

def inputs():
    a=box_ifc()
    b=box_ifc('IfcPipeSegment',(1.,0.,2.),length=2.,width=.1,height=.1)
    config={'level':'Nivel 1','section_z':1.2,'band_bottom':0.,'band_top':3.,'scale':50,'disciplines':{'arq.ifc':'arquitectura','san.ifc':'alcantarillado'},'confirm_common_coordinates':True}
    return [('arq.ifc',a),('san.ifc',b)],config

def test_cut_and_clipped_projection():
    v=[(0.,0.,0.),(2.,0.,2.),(0.,2.,2.)]
    lines,coplanar=cut_triangles(v,[(0,1,2)],1)
    assert lines==[((0.,1.),(1.,0.))] and coplanar==0
    actual=band_outline(v,[(0,1,2)],.9,1.1)
    assert actual and all(.89999<=sum(p)<=1.10001 for line in actual for p in line)

def test_model_geometry_uses_si_and_package_reloads():
    files,cfg=inputs()
    r=geometry(files[0][1],{'mode':'section','z':1.2})
    assert r['input_elements']==1 and r['elements'],r
    pts=[p for e in r['elements'] for seg in e['segments'] for p in seg]
    assert max(p[0] for p in pts)==5 and max(p[1] for p in pts)==.2
    raw=compile_plans(files,cfg)
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        m=json.loads(z.read('manifest.json'))
        assert m['status']=='documentary_draft_review_required'
        assert len(m['sheets'])==2 and not m['warnings']
        doc=ezdxf.read(io.StringIO(z.read('planos/alcantarillado.dxf').decode()))
        assert doc.units==6 and {l.dxf.layer for l in doc.modelspace().query('LINE')}=={'arquitectura_IFCWALL','alcantarillado_IFCPIPESEGMENT'}
        assert all(l.has_xdata('ARQUITECT') for l in doc.modelspace().query('LINE'))
        for s in m['sheets']:
            for p,h in s['files'].items():assert sha(z.read(p))==h
        with fitz.open(stream=z.read('planos/arquitectura.pdf'),filetype='pdf') as pdf:
            assert math.isclose(pdf[0].rect.width,420*72/25.4,abs_tol=.01)
            assert '1:50' in pdf[0].get_text()

def test_reject_unknown_coordinates_and_outside_cut():
    files,cfg=inputs()
    with pytest.raises(ValueError,match='Confirma'):compile_plans(files,{**cfg,'confirm_common_coordinates':False})
    with pytest.raises(ValueError,match='arquitectura no produjo'):compile_plans(files,{**cfg,'section_z':5,'band_bottom':4,'band_top':6})

@pytest.mark.asyncio
async def test_plan_compiler_api():
    files,cfg=inputs()
    f=[('files',(n,b,'application/octet-stream')) for n,b in files]
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url='http://test') as c:
        r=await c.post('/api/v1/plan-compiler/generate',files=f,data={'manifest':json.dumps(cfg)})
        assert r.status_code==200,r.text
        assert zipfile.is_zipfile(io.BytesIO(r.content))

def test_multi_level_single_model_geometry_and_scope():
    files=[('arq.ifc',box_ifc(height=7))]
    cfg={'levels':[{'level':'Ground','section_z':1.2,'band_bottom':0,'band_top':3},
                   {'level':'Upper','section_z':4.2,'band_bottom':3,'band_top':6},
                   {'level':'Outside','section_z':9,'band_bottom':8,'band_top':10}],
         'scale':100,'paper':'A2','disciplines':{'arq.ifc':'arquitectura'},'confirm_common_coordinates':True}
    with zipfile.ZipFile(io.BytesIO(compile_plans(files,cfg))) as z:
        m=json.loads(z.read('manifest.json'))
        assert len(m['levels'])==3 and len(m['sheets'])==2
        assert m['levels'][2]['warnings']==[{'reason':'architecture_no_section'}]
        assert 'planos/nivel-01/arquitectura.dxf' in z.namelist() and 'planos/nivel-02/arquitectura.pdf' in z.namelist()
        with fitz.open(stream=z.read('planos/nivel-02/arquitectura.pdf'),filetype='pdf') as pdf:
            assert math.isclose(pdf[0].rect.width,594*72/25.4,abs_tol=.01)

def test_room_label_fits_inside_unique_polygon_and_reproduces_in_pdf_dxf():
    from app.core.plan_annotations import place_room_labels
    base={'guid':'G1','step_id':1,'name':'R1','label':'Bodega','source_sha256':'a'*64,'polygon':[(0,0),(5,0),(5,5),(0,5),(0,0)]}
    ok,bad=place_room_labels([base,{**base,'guid':'G2','name':'R2','polygon':[(6,0),(6.01,0),(6.01,.01),(6,.01),(6,0)]}],50)
    assert len(ok)==1 and bad[0]['reason']=='label_does_not_fit_without_overlap'
    # Geometry source with walls plus pre-existing IfcSpace metadata + volume.
    f=ifcopenshell.file.from_string(box_ifc(width=4).decode())
    ctx=f.by_type('IfcGeometricRepresentationSubContext')[0]
    space=ifcopenshell.api.run('root.create_entity',f,ifc_class='IfcSpace',name='R-01')
    space.LongName='Bodega'
    rep=ifcopenshell.api.run('geometry.add_wall_representation',f,context=ctx,length=5,height=3,thickness=4)
    ifcopenshell.api.run('geometry.assign_representation',f,product=space,representation=rep)
    ifcopenshell.api.run('geometry.edit_object_placement',f,product=space,matrix=np.eye(4),is_si=True)
    cfg={'level':'Ground','section_z':1.2,'band_bottom':0,'band_top':3,'scale':50,'disciplines':{'arq.ifc':'arquitectura'},'confirm_common_coordinates':True}
    with zipfile.ZipFile(io.BytesIO(compile_plans([('arq.ifc',f.to_string().encode())],cfg))) as z:
        m=json.loads(z.read('manifest.json'))
        assert m['sheets'][0]['room_labels']==1,m
        d=ezdxf.read(io.StringIO(z.read('planos/arquitectura.dxf').decode()))
        assert {e.dxf.text for e in d.modelspace().query('TEXT')}=={'R-01','Bodega'}
        with fitz.open(stream=z.read('planos/arquitectura.pdf'),filetype='pdf') as pdf:
            assert 'R-01' in pdf[0].get_text() and 'Bodega' in pdf[0].get_text()

def test_hybrid_ifc_base_and_document_overlay_new_specialty():
    from app.core.draft_contract import preview_overlay
    blob=box_ifc(width=4)
    spec={'schema':'draft-contract/v1','project':'Hybrid','revision':'A','units':'m','paper':'A3','scale':50,'levels':['N1'],
          'symbols':{'DEV':[{'kind':'circle','center':[0,0],'radius':.1}]},
          'operations':[{'id':'E1','level':'N1','discipline':'electricidad','kind':'symbol','symbol':'DEV','at':[1,1],'rotation_deg':0,'source_ref':'Approved point'},
                        {'id':'E2','level':'N1','discipline':'electricidad','kind':'route','points':[[1,1],[2,1]],'closed':False,'source_ref':'Approved path'}]}
    cfg={'level':'N1','section_z':1.2,'band_bottom':0,'band_top':3,'scale':50,'disciplines':{'arq.ifc':'arquitectura'},'confirm_common_coordinates':True}
    r=preview_overlay(spec)
    with zipfile.ZipFile(io.BytesIO(compile_plans([('arq.ifc',blob)],cfg,spec,r['spec_sha256']))) as z:
        m=json.loads(z.read('manifest.json'))
        assert m['overlay_spec_sha256']==r['spec_sha256']
        assert len(m['sheets'])==2
        doc=ezdxf.read(io.StringIO(z.read('planos/electricidad.dxf').decode()))
        assert len(doc.modelspace().query('INSERT'))==1 and len(doc.modelspace().query('LWPOLYLINE'))==1
        assert sum(e.has_xdata('ARQUITECT_DRAFT') for e in doc.modelspace())==2
        assert all(e.has_xdata('ARQUITECT') for e in doc.modelspace().query('LINE'))
    with pytest.raises(ValueError,match='Confirma'):compile_plans([('arq.ifc',blob)],cfg,spec,'bad')


@pytest.mark.parametrize('discipline',['arquitectura','estructura'])
def test_pdf_strokes_are_exactly_the_dxf_segments_without_a_closing_line(discipline):
    # Open, disjoint cut outlines: a path closed by the PDF writer would join
    # the last point to an earlier start with a line that no model contains.
    from app.core.plan_compiler import PDF_COLORS,generate_dxf,generate_pdf
    segments=[((0.,0.),(5.,0.)),((5.,0.),(5.,.2)),((1.,2.),(3.,2.)),((3.,2.),(4.,3.5))]
    elements=[{'source':'x.ifc','source_sha256':'0'*64,'guid':'g','step_id':1,'type':'IfcWall','name':'M','discipline':discipline,'segments':segments}]
    extent=(0.,0.,5.,3.5);scale=50
    pdf=generate_pdf(elements,extent,'P1',discipline,scale,1.2,0.,3.)
    dxf=ezdxf.read(io.StringIO(generate_dxf(elements,extent,'P1',discipline,scale).decode()))
    model=sorted(tuple(sorted(((round(e.dxf.start.x,3),round(e.dxf.start.y,3)),(round(e.dxf.end.x,3),round(e.dxf.end.y,3)))))
                 for e in dxf.modelspace().query('LINE'))
    assert len(model)==len(segments)
    with fitz.open(stream=pdf,filetype='pdf') as doc:
        # Width separates model strokes from the legend sample of the same colour.
        strokes=[d for d in doc[0].get_drawings() if d['color']==pytest.approx(PDF_COLORS[discipline]) and d['width']<1]
    assert strokes and not any(d['closePath'] for d in strokes)
    lines=[(a,b) for d in strokes for op,a,b in d['items']]
    x0=min(p.x for ab in lines for p in ab);y1=max(p.y for ab in lines for p in ab);factor=1000*72/25.4/scale
    drawn=sorted(tuple(sorted((round((p.x-x0)/factor,3)+0.,round((y1-p.y)/factor,3)+0.) for p in ab)) for ab in lines)
    assert drawn==[tuple(pytest.approx(p,abs=2e-3) for p in ab) for ab in model]
