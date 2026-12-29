"""Independent adversarial exact ZIP/DXF scope consistency regressions."""
import io
import struct
import zipfile

import ezdxf
import pytest

from app.core import large_specialty_compare as compare
from test_large_specialty_compare import emit,read,seal,run
from test_large_specialty_spaces import specimens


@pytest.fixture(scope='module')
def expanded():
    raw,_,cfg,*_=specimens()
    return emit(raw,cfg)


def descendant(m):
    return next(x for x in m['included'] if x['selection_scope']=='explicit_space_descendant')


@pytest.mark.parametrize('mutation',[
    lambda m:descendant(m).update(aggregation_chain=[]),
    lambda m:descendant(m)['aggregation_chain'][-1]['parent'].update(step_id=999999),
    lambda m:descendant(m)['aggregation_chain'][0]['aggregation_relationship'].update(type='IfcRelNests'),
    lambda m:descendant(m)['containment_relationship'].update(step_id=m['storey']['step_id']),
    lambda m:descendant(m)['containment_relationship'].update(guid=m['storey']['guid']),
    lambda m:descendant(m).update(containment_relation_step_id=999999),
    lambda m:m['storey']['terminal_storey_guard'].update(aggregation_chain=[{'fake':1}]),
    lambda m:m['unit_evidence'].update(unit_step_id=m['unit_evidence']['assignment_step_id']),
    lambda m:m['unit_evidence'].update(unit_step_id=m['storey']['step_id']),
    lambda m:m['model_scope'].update(model_ifc_elements_total=1,excluded_opening_elements=999),
    lambda m:m['coverage'].update(triangles=0),
    lambda m:m['space_ancestry_inventory']['containment_outcomes'].update(unique_containment=0),
    lambda m:m['storey'].update(explicit_unique_space_descendant_elements=999),
    lambda m:m.update(source_step_entities=1),
    lambda m:m['pdf_emission'].update(pixel_visibility_verified=0),
    lambda m:m['included'][0].update(mesh_z_extent_m=[100,101]),
    lambda m:m['unselected'][0].update(type='IfcSpace'),
    lambda m:m['unselected'][0].update(type='IfcNonexistentEntity'),
])
def test_resealed_internal_lineage_population_and_identity_contradictions(expanded,mutation):
    bad=seal(read(expanded),mutation)
    with pytest.raises(ValueError):run(bad,bad)


def test_valid_unique_invented_containment_guid_not_authentication(expanded):
    # No original is reread: replacing a GUID by a unique valid invented
    # GUID with no contradictory references cannot be detected by hashes.
    bad=seal(read(expanded),lambda m:descendant(m)['containment_relationship'].update(guid='0000000000000000000000'))
    r=run(bad,bad)
    assert r['counts']['emitted_paths_exact_match']==3
    assert not r['source_identity_authenticated'] and not r['original_ifc_bytes_reread']
    assert not r['professional_approval'] and not r['previous_output_automatically_carried_forward']


@pytest.mark.parametrize('field,value',[('scale',75),('paper','A2')])
def test_both_manifest_scope_claims_changed_but_nominal_viewport_unchanged(expanded,field,value):
    bad=seal(read(expanded),lambda m:m['config'].update({field:value}))
    with pytest.raises(ValueError,match='nominal'):run(bad,bad)


def rewrite_dxf(parts,fn):
    doc=ezdxf.read(io.StringIO(parts['specialty.dxf'].decode()))
    fn(doc)
    out=io.StringIO();doc.write(out);parts['specialty.dxf']=out.getvalue().encode()


@pytest.mark.parametrize('mutate',[
    lambda doc:next(v for v in doc.layouts.get('LAMINA').query('VIEWPORT') if v.dxf.id>1).dxf.__setattr__('view_height',100),
    lambda doc:next(v for v in doc.layouts.get('LAMINA').query('VIEWPORT') if v.dxf.id>1).dxf.__setattr__('view_twist_angle',45),
    lambda doc:next(iter(doc.modelspace())).dxf.__setattr__('invisible',1),
    lambda doc:doc.layers.get(next(iter(doc.modelspace())).dxf.layer).off(),
    lambda doc:doc.layers.get(next(iter(doc.modelspace())).dxf.layer).dxf.__setattr__('plot',0),
    lambda doc:setattr(doc,'units',4),
])
def test_resealed_actual_dxf_viewport_or_line_visibility_metadata_refused(expanded,mutate):
    parts=read(expanded);rewrite_dxf(parts,mutate);bad=seal(parts)
    with pytest.raises(ValueError):run(bad,bad)


def eocd(raw):
    end=raw.rfind(b'PK\x05\x06')
    return end,struct.unpack_from('<4H2LH',raw,end+4)[5]


def test_central_three_member_archive_with_hidden_local_file_refused(expanded):
    hidden=io.BytesIO()
    with zipfile.ZipFile(hidden,'w') as z:z.writestr('hidden.txt',b'concealed synthetic data')
    h=hidden.getvalue();_,hoff=eocd(h);local=h[:hoff]
    end,offset=eocd(expanded)
    raw=bytearray(expanded[:offset]+local+expanded[offset:])
    struct.pack_into('<L',raw,end+len(local)+16,offset+len(local))
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        # Standard ZIP metadata still advertises only the original 3 files.
        assert len(z.infolist())==3 and z.read('manifest.json')==read(expanded)['manifest.json']
    with pytest.raises(ValueError,match='hidden local ZIP'):compare.zip_members(bytes(raw))


def test_trailing_bytes_inside_valid_deflate_member_refused(expanded):
    with zipfile.ZipFile(io.BytesIO(expanded)) as z:
        last=max(z.infolist(),key=lambda i:i.header_offset)
    assert last.compress_type==zipfile.ZIP_DEFLATED
    end,offset=eocd(expanded);tail=b'concealed-after-deflate'
    raw=bytearray(expanded[:offset]+tail+expanded[offset:])
    struct.pack_into('<L',raw,last.header_offset+18,last.compress_size+len(tail))
    cursor=offset+len(tail)
    for _ in range(3):
        assert raw[cursor:cursor+4]==b'PK\x01\x02'
        nl,el,cl=struct.unpack_from('<3H',raw,cursor+28)
        name=raw[cursor+46:cursor+46+nl].decode()
        if name==last.filename:struct.pack_into('<L',raw,cursor+20,last.compress_size+len(tail))
        cursor+=46+nl+el+cl
    struct.pack_into('<L',raw,end+len(tail)+16,offset+len(tail))
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        assert z.read(last.filename)==read(expanded)[last.filename]
    with pytest.raises(ValueError,match='DEFLATE'):compare.zip_members(bytes(raw))


def test_uncompressed_bound_rejects_small_compressed_package(expanded,monkeypatch):
    with zipfile.ZipFile(io.BytesIO(expanded)) as z:total=sum(i.file_size for i in z.infolist())
    assert len(expanded)<total
    monkeypatch.setattr(compare,'MAX_PACKAGE',total-1)
    with pytest.raises(ValueError,match='ZIP members'):compare.zip_members(expanded)


def test_fully_rehashed_geometry_change_still_no_source_or_pdf_replay(expanded):
    parts=read(expanded);groups={}
    def change(doc):
        line=next(iter(doc.modelspace()))
        line.dxf.start=(.123,.234,0)
        for e in doc.modelspace():
            tags=e.get_xdata('ARQUITECT');groups.setdefault(tags[2].value,[]).append([[e.dxf.start.x,e.dxf.start.y],[e.dxf.end.x,e.dxf.end.y]])
    rewrite_dxf(parts,change)
    def mutate(m):
        included={r['step_id']:r for r in m['included']}
        m['segment_content_sha256']=compare.digest([{'guid':included[k]['guid'],'step_id':k,'type':included[k]['type'],'segments':v}
                                                   for k,v in groups.items()])
    bad=seal(parts,mutate)
    result=run(expanded,bad)
    assert result['counts']['emitted_paths_differ']==1
    assert result['artifact_byte_hash_matches']['specialty.pdf']  # DOC unchanged; vector mapping not replayed
    assert not result['original_ifc_bytes_reread'] and not result['pdf_vector_geometry_replayed']
    assert result['dxf_nominal_viewport_rechecked'] and not result['cad_plot_verified']
    assert not result['source_identity_authenticated'] and not result['previous_artifacts_identical_to_current_and_same_source']
    assert not result['previous_output_automatically_carried_forward']

def test_actual_same_emitted_paths_space_membership_and_relation_identity_changes():
    import ifcopenshell
    raw,_,cfg,_,spaces=specimens();baseline=emit(raw,cfg)
    model=ifcopenshell.file.from_string(raw.decode());g=next(iter(spaces));child=model.by_guid(g)
    rel=next(r for r in model.by_type("IfcRelContainedInSpatialStructure") if child in r.RelatedElements)
    rel.RelatingStructure=next(s for s in model.by_type("IfcSpace") if s.Name=="Nested")
    moved=emit(model.to_string().encode(),cfg);result=run(baseline,moved)
    row=next(r for r in result["guid_rows"] if r["guid"]==g)
    assert row["status"]=="emitted_paths_exact_match" and row["declared_membership_changed"] is True
    assert row["declared_lineage_relationship_changed"] is True
    assert result["counts"]["declared_membership_changed_among_emitted"]==1
    assert result["counts"]["declared_lineage_relationship_changed_among_emitted"]==1
    assert not result["previous_output_automatically_carried_forward"]

def test_actual_same_membership_path_but_relation_guid_changes_separately():
    import ifcopenshell
    raw,_,cfg,_,spaces=specimens();baseline=emit(raw,cfg)
    model=ifcopenshell.file.from_string(raw.decode());g=next(iter(spaces));child=model.by_guid(g)
    rel=next(r for r in model.by_type("IfcRelContainedInSpatialStructure") if child in r.RelatedElements)
    rel.GlobalId=ifcopenshell.guid.new()
    revised=emit(model.to_string().encode(),cfg);result=run(baseline,revised)
    row=next(r for r in result["guid_rows"] if r["guid"]==g)
    assert row["status"]=="emitted_paths_exact_match" and row["declared_membership_changed"] is False
    assert row["declared_lineage_relationship_changed"] is True
    assert result["counts"]["declared_membership_changed_among_emitted"]==0
