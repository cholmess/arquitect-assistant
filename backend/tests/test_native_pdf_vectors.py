import io,json,zipfile
import fitz
import pytest
from app.core.native_pdf_vectors import V2,LEGACY,verify,match_lines
from app.core.native_reissue import inspect_package,preview_reissue,export_reissue
from app.core.cad_revision import sha
from app.core.plan_compiler import generate_dxf,generate_pdf,PT,PAPERS
from app.core.office_sheet_composition import prepare_compiler_template,compiler_sheet
from app.core.cad_base import read_document
from test_native_reissue import initial,changed,mutate_zip
from test_native_ifc_compiler import fixture


def test_precise_vector_occurrences_and_tiny_near_vertical_paths():
    _,cfg,blob=fixture();spec=cfg['native_titleblock']
    prepared=compiler_sheet(spec,prepare_compiler_template(blob,spec,PAPERS['A3']),cfg['sheet_profile']['sheets'][0],50)
    component=prepared['content_signature_component'];component['view_center_m']=[2.5,2.5]
    # Distinct very close segments and repeated identical line occurrences.
    # Adjacent x near rounding ties cannot impose direction assumptions.
    lines=[[[0,0],[5,5]],[[2.50001,2.5],[2.50008,2.50001]],[[2.50008,2.50001],[2.50001,2.5]],
           [[2.500001,2.7],[2.500002,2.8]],[[2.500002,2.8],[2.500001,2.7]]]
    elements=[{'discipline':'arquitectura','type':'IfcWall','guid':'0'+'A'*21,'step_id':1,'segments':lines,'source_sha256':'a'*64}]
    extent=[0,0,5,5]
    dxf=generate_dxf(elements,extent,'Nivel 1','arquitectura',50,'A3',native=prepared)
    pdf=generate_pdf(elements,extent,'Nivel 1','arquitectura',50,1,0,2,'A3',native=prepared,exact_native_vectors=True)
    proof=verify(pdf,read_document(dxf),component,PAPERS['A3'])
    assert proof['schema']==V2 and proof['line_occurrences']==len(lines)
    with pytest.raises(ValueError,match='número'):
        match_lines([((0,0),(1,1))]*2,[((0,0),(1,1))])
    with pytest.raises(ValueError,match='extremos'):
        match_lines([((0,0),(1,1))],[((0,0),(1,2))])


def test_verified_v2_prior_pdf_tamper_with_updated_file_hash_refused():
    archive,files,cfg,template=initial()
    def edit(fs):
        path='planos/arquitectura.pdf'
        with fitz.open(stream=fs[path],filetype='pdf') as doc:
            page=doc[0];contents=page.get_contents();assert len(contents)>1
            doc.xref_set_key(page.xref,'Contents','['+' '.join(f'{x} 0 R' for x in contents[:-1])+']')
            fs[path]=doc.tobytes()
        manifest=json.loads(fs['manifest.json'])
        for sheet in [*manifest['sheets'],*manifest['levels'][0]['sheets']]:
            if sheet['discipline']=='arquitectura':sheet['files'][path]=sha(fs[path])
        fs['manifest.json']=json.dumps(manifest).encode()
    tampered=mutate_zip(archive,edit)
    inspect_package(tampered) # raw hashes resealed, not enough for source replay
    with pytest.raises(ValueError,match='PDF nativ'):
        preview_reissue(tampered,files,files,template,changed(cfg))


def test_legacy_prior_copied_unchanged_bytes_labeled_unverified_and_next_reissue():
    archive,files,cfg,template=initial()
    def legacy(fs):
        m=json.loads(fs['manifest.json']);assert m.pop('native_pdf_emission_policy')==V2
        for s in [*m['sheets'],*m['levels'][0]['sheets']]:s.pop('native_pdf_emission')
        fs['manifest.json']=json.dumps(m).encode()
    old=mutate_zip(archive,legacy);a=inspect_package(old)
    n=changed(cfg,'R2','alcantarillado');review=preview_reissue(old,files,files,template,n)
    out=export_reissue(old,files,files,template,n,review['confirmation_sha256']);b=inspect_package(out)
    akey=('Nivel 1','arquitectura');skey=('Nivel 1','alcantarillado')
    assert b['sheets'][akey]['native_pdf_emission']=={'schema':LEGACY,'endpoint_multiset_rechecked':False}
    assert b['sheets'][skey]['native_pdf_emission']['schema']==V2
    assert b['sheets'][akey]['content_sha256']==a['sheets'][akey]['content_sha256']
    assert all(b['files'][p]==a['files'][p] for p in a['sheets'][akey]['files'])
    n2=changed(n,'R3','arquitectura');review2=preview_reissue(out,files,files,template,n2)
    out2=export_reissue(out,files,files,template,n2,review2['confirmation_sha256']);c=inspect_package(out2)
    assert all(c['sheets'][k]['native_pdf_emission']['schema']==V2 for k in (akey,skey))
    assert all(c['files'][p]==b['files'][p] for p in b['sheets'][skey]['files'])


def test_native_pdf_preserves_model_strokes_before_room_label_text():
    _,cfg,blob=fixture();spec=cfg['native_titleblock']
    prepared=compiler_sheet(spec,prepare_compiler_template(blob,spec,PAPERS['A3']),cfg['sheet_profile']['sheets'][0],50)
    prepared['content_signature_component']['view_center_m']=[2.5,2.5]
    elements=[{'discipline':'arquitectura','type':'IfcWall','guid':'0'+'A'*21,'step_id':1,'segments':[[[0,0],[5,5]]],'source_sha256':'a'*64}]
    room={'anchor_m':[2.5,2.5],'font_pt':8,'name':'ROOMLABEL','label':'ROOMTEXT'}
    pdf=generate_pdf(elements,[0,0,5,5],'Nivel 1','arquitectura',50,1,0,2,'A3',labels=[room],native=prepared,exact_native_vectors=True)
    dxf=generate_dxf(elements,[0,0,5,5],'Nivel 1','arquitectura',50,'A3',native=prepared)
    assert verify(pdf,read_document(dxf),prepared['content_signature_component'],PAPERS['A3'])['line_occurrences']==1
    with fitz.open(stream=pdf,filetype='pdf') as f:
        page=f[0];paths=[p for p in page.get_drawings() if p['color'] and all(abs(c-.15)<.001 for c in p['color'])]
        assert len(paths)==1
        labels=[span for span in page.get_texttrace() if ''.join(chr(c[0]) for c in span['chars']) in ('ROOMLABEL','ROOMTEXT')]
        assert len(labels)==2 and all(s['seqno']>paths[0]['seqno'] for s in labels)


def test_dense_exact_multiplicity_uses_lookup_and_distinct_zero_collapse_refuses(monkeypatch):
    from app.core import native_pdf_vectors as v
    # 3,000 different exact segments share one quantized bucket. Previously
    # scanning every other occupant hit the 2M cap despite exact identical data.
    pairs=[((1e-8*i,0.),(1+1e-8*i,1.)) for i in range(3000)]
    monkeypatch.setattr(v,'MAX_MATCH_COMPARISONS',1)
    match_lines(pairs+pairs,pairs+pairs)
    with pytest.raises(ValueError,match='longitud cero'):
        match_lines([((0.,0.),(.001,0.))],[((0.,0.),(0.,0.))])
    with pytest.raises(ValueError,match='no finito'):
        match_lines([((0.,0.),(1.,1.))],[((float('nan'),0.),(1.,1.))])


def test_nonexact_neighborhood_has_independent_probe_budget(monkeypatch):
    from app.core import native_pdf_vectors as v
    monkeypatch.setattr(v,'MAX_MATCH_PROBES',1)
    with pytest.raises(ValueError,match='búsqueda'):
        match_lines([((0.,0.),(1.,1.))],[((.001,0.),(1.001,1.))])


def _tiny_native_fixture():
    _,cfg,blob=fixture();spec=cfg['native_titleblock']
    prepared=compiler_sheet(spec,prepare_compiler_template(blob,spec,PAPERS['A3']),cfg['sheet_profile']['sheets'][0],50)
    c=prepared['content_signature_component'];c['view_center_m']=[2.5,2.5]
    elements=[{'discipline':'arquitectura','type':'IfcWall','guid':'0'+'A'*21,'step_id':1,
        'segments':[[[0,0],[5,5]],[[2.5,2.5],[2.50001,2.5]]],'source_sha256':'a'*64}]
    extent=[0,0,5,5]
    dxf=generate_dxf(elements,extent,'Nivel 1','arquitectura',50,'A3',native=prepared)
    pdf=generate_pdf(elements,extent,'Nivel 1','arquitectura',50,1,0,2,'A3',native=prepared,exact_native_vectors=True)
    assert verify(pdf,read_document(dxf),c,PAPERS['A3'])['line_occurrences']==2
    return pdf,dxf,c


@pytest.mark.parametrize('alter',[
    lambda text: text.replace(b'0.70 w\n',b'0.70 w 1 J\n'),
    lambda text: text.replace(b'0.70 w\n',b'0.70 w 1 j\n'),
])
def test_actual_pdf_changed_stroke_cap_or_join_refused(alter):
    pdf,dxf,c=_tiny_native_fixture()
    with fitz.open(stream=pdf,filetype='pdf') as doc:
        for xref in doc[0].get_contents():
            text=doc.xref_stream(xref)
            if b'0.70 w\n' in text:
                doc.update_stream(xref,alter(text));break
        else:pytest.fail('native stroke stream not found')
        bad=doc.tobytes()
    with pytest.raises(ValueError,match='Apariencia'):
        verify(bad,read_document(dxf),c,PAPERS['A3'])


def test_actual_pdf_subtolerance_nonzero_collapsed_to_zero_refused():
    import re
    pdf,dxf,c=_tiny_native_fixture()
    with fitz.open(stream=pdf,filetype='pdf') as doc:
        for xref in doc[0].get_contents():
            text=doc.xref_stream(xref)
            if b'0.70 w\n' in text:
                matches=list(re.finditer(rb'([-0-9.]+) ([-0-9.]+) m ([-0-9.]+) ([-0-9.]+) l',text))
                assert len(matches)==2
                m=matches[-1];start=m[1]+b' '+m[2]
                doc.update_stream(xref,text[:m.start()]+start+b' m '+start+b' l'+text[m.end():]);break
        else:pytest.fail('native stroke stream not found')
        bad=doc.tobytes()
    with pytest.raises(ValueError,match='longitud cero'):
        verify(bad,read_document(dxf),c,PAPERS['A3'])


def test_dxf_transparent_layer_refused_in_vector_and_prior_model_evidence():
    from app.core.native_model_evidence import actual_model_sha256
    pdf,dxf,c=_tiny_native_fixture();doc=read_document(dxf)
    bindings={'arquitectura':'a'*64}
    assert actual_model_sha256(doc,bindings)
    doc.layers.get('arquitectura_IFCWALL').transparency=.5
    with pytest.raises(ValueError,match='Apariencia/capa'):
        verify(pdf,doc,c,PAPERS['A3'])
    with pytest.raises(ValueError,match='Apariencia/capa'):
        actual_model_sha256(doc,bindings)
