"""Original neutral source-only stationery, test-only confirmations and actual drafts."""
import copy,io,json,subprocess,sys,zipfile
from pathlib import Path
import ezdxf,fitz,pytest
from app.core import office_titleblock as tb,office_sheet_composition as office,plan_compiler as compiler,large_selected_ifc_native as selected
from app.core.cad_revision import sha
from test_native_ifc_compiler import fixture
from test_large_selected_ifc_native import inputs as selected_inputs
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT/'scripts'))
from generate_neutral_stationery import generate,check,PACK,FORMATS


def sample(paper,purpose='Revision documental inicial',meta=None,block_only=False):
    manifest=json.loads((PACK/'manifest.json').read_bytes());entry=next(x for x in manifest['templates'] if x['paper_mm']==list(compiler.PAPERS[paper]) and x['compatible_route']==('block_only' if block_only else 'combined_native_paper'))
    raw=(PACK/entry['name']).read_bytes();assert sha(raw)==entry['sha256'] and len(raw)==entry['bytes']
    meta=meta or {'project_code':'SYN-27','project_title':'Centro de prueba documental','office':'Taller de ejemplo','purpose':purpose,'level':'Nivel 1','discipline':'arquitectura','sheet_id':'A-101','title':'Planta arquitectura de prueba','revision':'R02','date':'2000-01-01','prepared_by':'Equipo documental'}
    values={**meta,'scale':'1:50','paper':paper};rq=copy.deepcopy(entry['selection_candidate'])
    assert not rq['confirm_blank_stationery'] and not rq['confirm_paper_mm'] and all(set(f)=={'tag','role'} for f in rq['fields'])
    with pytest.raises(ValueError):tb.preview(raw,rq)
    rq.update(confirm_blank_stationery=True,confirm_paper_mm=True,fields=[{**f,'value':values[f['role']]} for f in rq['fields']])
    p=tb.preview(raw,rq);place=copy.deepcopy(entry['placement_candidate']);assert not place['confirm_reserved_area'];place['confirm_reserved_area']=True
    spec={'schema':'ifc-office-template/v1','request':rq,'confirmation_sha256':p['confirmation_sha256'],'placement':place}
    return raw,entry,spec,values


def test_pack_matches_generated_bytes_and_no_preapproval(tmp_path):
    assert check(PACK)=={name:{'bytes':len(raw),'sha256':sha(raw)} for name,raw in generate().items()}
    m=json.loads((PACK/'manifest.json').read_bytes());assert m['source_only'] and not m['operator_confirmation_performed'] and not m['plan_performed'] and not m['professional_approval']
    assert set(x.name for x in PACK.iterdir())=={'edivetra-neutral-a3.dxf','edivetra-neutral-a2.dxf','edivetra-neutral-a1.dxf','edivetra-neutral-a3-block.dxf','manifest.json','LEEME.md'}
    assert 'confirmation_sha256' not in (PACK/'manifest.json').read_text()
    out=tmp_path/'new';command=[sys.executable,'-I','-B',str(ROOT/'scripts/generate_neutral_stationery.py'),'--out',str(out)]
    proc=subprocess.run(command,capture_output=True,timeout=30);assert proc.returncode==0,proc.stderr
    assert out.stat().st_mode&0o777==0o700 and all(p.stat().st_mode&0o777==0o600 for p in out.iterdir())
    assert {p.name:p.read_bytes() for p in out.iterdir()}=={p.name:p.read_bytes() for p in PACK.iterdir()}
    assert subprocess.run(command,capture_output=True,timeout=30).returncode!=0


@pytest.mark.parametrize('paper,block_only',[(p,False) for p in FORMATS]+[('A3',True)])
def test_actual_catalog_and_native_draft_with_independent_visible_field_cells(paper,block_only):
    raw,entry,spec,values=sample(paper,block_only=block_only);catalog=tb.catalog(raw);selection=entry['selection_candidate'];candidate,=[c for c in catalog['candidates'] if c['layout']==selection['layout']]
    count=12 if block_only else 13
    assert candidate['candidate_flat_block'] and candidate['insert_handle']==selection['insert_handle'] and len(candidate['field_tags'])==count
    assert {f['role'] for f in selection['fields']}==(tb.ROLES if block_only else tb.ROLES|{'paper'})
    doc=ezdxf.read(io.StringIO(raw.decode()));assert doc.units==4 and not len(doc.modelspace());layout=doc.layouts.get(selection['layout']);assert tb._paper(layout)==list(compiler.PAPERS[paper])
    insert,=layout.query('INSERT');assert all(a.dxf.text=='PENDIENTE' for a in insert.attribs) and len(insert.attribs)==count
    assert any('BORRADOR DOCUMENTAL' in a.dxf.text for a in doc.blocks.get(insert.dxf.name).query('TEXT'))
    assert not doc.layers.get('EDIVETRA_GUIDE').dxf.plot
    if block_only:
        assert selection['schema']==tb.SCHEMA and all(e.dxftype() in ('INSERT','VIEWPORT') for e in layout)
        assert any(e.dxf.text=='A3' for e in doc.blocks.get(insert.dxf.name).query('TEXT'))
    source_models,cfg,_=fixture();cfg['paper']=paper;cfg['native_titleblock']=spec
    # Explicit actual compiler metadata for one representative architecture draft.
    models=[source_models[0]];cfg['disciplines']={'arq.ifc':'arquitectura'};cfg['room_tags']=False
    cfg['sheet_profile'].update({k:values[k] for k in ('project_code','project_title','office','purpose')});cfg['sheet_profile']['sheets']=[{k:values[k] for k in ('level','discipline','sheet_id','title','revision','date','prepared_by')}]
    package=compiler.compile_plans(models,cfg,native_template_blob=raw)
    with zipfile.ZipFile(io.BytesIO(package)) as z:
        m=json.loads(z.read('manifest.json'));s,=m['sheets'];dxf=z.read('planos/arquitectura.dxf');pdf=z.read('planos/arquitectura.pdf')
        assert s['native_pdf_emission']['endpoint_multiset_rechecked'] and s['native_titleblock']['editable_attributes']==count
        native=ezdxf.read(io.StringIO(dxf.decode()));p=native.layouts.get('LAMINA');assert native.units==6 and tb._paper(p)==list(compiler.PAPERS[paper]);i,=p.query('INSERT')
        assert {a.dxf.tag:a.dxf.text for a in i.attribs}=={f['tag']:values[f['role']] for f in selection['fields']}
        vp,=[v for v in p.query('VIEWPORT') if v.dxf.id>1];rect=entry['placement_candidate']['viewport_rect_mm'];assert vp.dxf.center.isclose(((rect[0]+rect[2])/2,(rect[1]+rect[3])/2,0));assert vp.dxf.view_height==pytest.approx((rect[3]-rect[1])*50/1000)
        assert all(e.has_xdata('ARQUITECT') for e in native.modelspace().query('LINE')) and len(native.modelspace().query('LINE'))>0
        assert 'PENDIENTE' not in [a.dxf.text for a in i.attribs]
        with fitz.open(stream=pdf,filetype='pdf') as d:
            page=d[0];pw,ph=compiler.PAPERS[paper];pt=compiler.PT;assert page.rect.width==pytest.approx(pw*pt,abs=.01) and page.rect.height==pytest.approx(ph*pt,abs=.01)
            spans=[span for b in page.get_text('dict')['blocks'] if b['type']==0 for line in b['lines'] for span in line['spans']]
            assert 'BORRADOR DOCUMENTAL' in page.get_text() and office.DRAFT in page.get_text()
            # Independent actual PDF span bounds, not a same-library template
            # envelope assumption. Verify these explicit sample values fit the
            # designed physical cells; arbitrary office input is not certified.
            for role,cell in entry['field_cells_mm'].items():
                box=fitz.Rect(cell[0]*pt,(ph-cell[3])*pt,cell[2]*pt,(ph-cell[1])*pt)
                matching=[fitz.Rect(x['bbox']) for x in spans if x['text']==values[role] and box.contains(fitz.Rect(x['bbox']))]
                assert len(matching)==1,(paper,role,values[role],box,[x['bbox'] for x in spans if x['text']==values[role]])
            # All text spans are visibly painted and disjoint in this sample.
            for t in page.get_texttrace():assert t['opacity']==1 and t['type']==0
            for j,a in enumerate(spans):
                for b in spans[j+1:]:assert (fitz.Rect(a['bbox'])&fitz.Rect(b['bbox'])).get_area()<.01,(paper,a['text'],b['text'])
    assert sha(raw)==entry['sha256'] and (PACK/entry['name']).read_bytes()==raw


@pytest.mark.parametrize("block_only",[False,True],ids=["combined","block-only"])
def test_actual_large_selected_partial_scope_with_starter(block_only):
    args,wall,_=selected_inputs(True);recipe=json.loads(args[-1]);profile=recipe['sheet_profile'];meta={**{k:profile[k] for k in ('project_code','project_title','office','purpose')},**profile['sheets'][0]}
    raw,entry,spec,_=sample('A3',purpose=selected.PARTIAL_SCOPE,meta=meta,block_only=block_only)
    recipe['native_template']={'name':'neutral-a3.dxf',**selected.work.ident(raw)};recipe['native_titleblock']=spec
    updated=(*args[:4],raw,selected.work.canonical(recipe));plan=selected.plan(*updated);p=json.loads(plan);assert p['status']=='ready_for_exact_selected_native_confirmation',p.get('blockers')
    assert len(updated[1])>compiler.MAX_FILE
    archive,receipt=selected.execute_with_receipt(*updated,plan,p['confirmation_sha256']);r=json.loads(receipt)
    assert r['counts']=={'verified_sheets':1,'verified_artifacts':2,'source_tagged_segments':8} and not r['professional_approval']
    with zipfile.ZipFile(io.BytesIO(archive)) as z:
        m=json.loads(z.read('manifest.json'));s,=m['sheets'];doc=ezdxf.read(io.StringIO(z.read(s['paths'][0]).decode()))
        ins,=doc.layouts.get('LAMINA').query('INSERT');attrs={a.dxf.tag:a.dxf.text for a in ins.attribs}
        assert attrs['PURPOSE']==selected.PARTIAL_SCOPE and len(attrs)==(12 if block_only else 13)
        if block_only:assert 'PAPER' not in attrs and any(e.dxf.text=='A3' for e in doc.blocks.get(ins.dxf.name).query('TEXT'))
        else:assert attrs['PAPER']=='A3'
        assert all(e.get_xdata('ARQUITECT')[1].value==wall['guid'] for e in doc.modelspace().query('LINE'))
        with fitz.open(stream=z.read(s['paths'][1]),filetype='pdf') as pdf:
            assert selected.PARTIAL_SCOPE in pdf[0].get_text() and office.DRAFT in pdf[0].get_text()
    assert sha(raw)==entry['sha256']
