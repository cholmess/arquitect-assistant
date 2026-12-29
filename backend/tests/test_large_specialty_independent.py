"""Independent exact-source IFC identity and unit regression controls."""
import hashlib
import io
import json
import zipfile

import ifcopenshell
import pytest
from app.core.large_specialty import run
from app.core.large_specialty_worker import declared_step_ids
from test_large_specialty import fixture, head, BASE
from test_large_ifc import client, DIGEST
from large_ifc_main import create_app
from test_plan_compiler import box_ifc
from test_ifc_conversion_length_units import conversion,install_project


def sha(b):return hashlib.sha256(b).hexdigest()
def result(b,config=None):return run('source.ifc',b,sha(b),config)
def manifest(raw,cfg):
    with zipfile.ZipFile(io.BytesIO(result(raw,cfg))) as z:return json.loads(z.read('manifest.json'))

@pytest.mark.parametrize('kind',['IFCBUILDINGSTOREY','IFCBEAM','IFCCARTESIANPOINT','IFCEXTRUDEDAREASOLID'])
def test_duplicate_step_root_or_mesh_identity_rejected_before_parser(kind):
    b,cfg,_=fixture();text=b.decode()
    line=next(l for l in text.splitlines() if '='+kind+'(' in l)
    duplicate=line
    if kind=='IFCBUILDINGSTOREY':duplicate=line.replace(cfg['storey_guid'],ifcopenshell.guid.new())
    malformed=text.replace(line,line+'\n'+duplicate,1).encode()
    with pytest.raises(ValueError,match='STEP duplicada'):result(malformed)
    with pytest.raises(ValueError,match='STEP duplicada'):result(malformed,cfg)

def test_step_lexical_guard_ignores_strings_comments_and_escaped_quotes():
    assert declared_step_ids("""ISO-10303-21;HEADER;FILE_NAME('quoted ''#1='' embedded', "ABCD",/* #2= */'abc');ENDSEC;DATA;#1=IFCPROJECT('str #2='); #2=IFCCARTESIANPOINT((0.,0.));ENDSEC;END-ISO-10303-21;""")=={1,2}
    with pytest.raises(ValueError,match='STEP duplicada'):declared_step_ids('#1=FOO();#01=BAR();')
    with pytest.raises(ValueError,match='STEP duplicada'):declared_step_ids('#0=FOO();')
    with pytest.raises(ValueError,match='STEP excede'):declared_step_ids('#123456789012=FOO();')

def test_declared_but_parser_omitted_record_cannot_be_inventoried():
    b,_,_=fixture()
    malformed=b.replace(b'ENDSEC;\nEND-ISO-10303-21;',b'#99999=NOT_A_REAL_IFC_ENTITY();\nENDSEC;\nEND-ISO-10303-21;')
    assert malformed!=b
    with pytest.raises(ValueError):result(malformed)

def test_openings_explicitly_counted_but_not_in_accounted_population():
    b,cfg,_=fixture()
    m=ifcopenshell.file.from_string(b.decode())
    opening=m.create_entity('IfcOpeningElement',GlobalId=ifcopenshell.guid.new(),Name='Opening')
    raw=m.to_string().encode()
    r=manifest(raw,cfg);scope=r['model_scope'];c=r['coverage']
    assert scope['model_ifc_elements_total']==4 and scope['excluded_opening_elements']==1
    assert scope['model_elements']==3 and scope['model_elements']+scope['excluded_opening_elements']==scope['model_ifc_elements_total']
    assert c['included_elements']+c['selected_omitted']+c['unselected_elements']==scope['model_elements']
    assert opening.id() not in {x['step_id'] for field in ('included','selected_omitted','unselected') for x in r[field]}
    assert r['source_step_identity_inventory_verified'] is True and r['whole_level_coverage_verified'] is False
    assert r['source_step_entities']==len(m.wrapped_data.entity_names())

def test_exact_storey_guid_global_collision_even_with_distinct_step_rejected():
    b,cfg,_=fixture();m=ifcopenshell.file.from_string(b.decode())
    other=next(s for s in m.by_type('IfcBuildingStorey') if s.id()!=cfg['storey_step_id'])
    other.GlobalId=cfg['storey_guid'];raw=m.to_string().encode()
    catalog=result(raw)
    assert not any(s['guid_unique'] for s in catalog['storeys'])
    with pytest.raises(ValueError,match='Nivel IFC exacto'):result(raw,cfg)

def test_nested_conversion_geometry_does_not_accept_false_scale():
    # Before this fix native geometry kernel reported 5m for this 0.005m
    # beam: nested ratio chain metadata correctly said 0.001m/model unit,
    # but kernel mesh used 1m/model unit and still fit the output page.
    m=ifcopenshell.file.from_string(box_ifc('IfcBeam',length=.005,width=.0004,height=.0006).decode())
    beam=m.by_type('IfcBeam')[0]
    s=m.create_entity('IfcBuildingStorey',GlobalId=ifcopenshell.guid.new(),Name='L1',Elevation=0.,CompositionType='ELEMENT')
    m.create_entity('IfcRelContainedInSpatialStructure',GlobalId=ifcopenshell.guid.new(),RelatedElements=[beam],RelatingStructure=s)
    orig=m.by_type('IfcProject')[0].UnitsInContext.Units[0]
    install_project(m,conversion(m,conversion(m,orig,value=2.0),value=.5))
    _,cfg,_=fixture();cfg={**cfg,'storey_guid':s.GlobalId,'storey_step_id':s.id(),'section_z':.0003}
    raw=m.to_string().encode()
    with pytest.raises(ValueError,match='conversión anidada'):result(raw)
    with pytest.raises(ValueError,match='conversión anidada'):result(raw,cfg)

def test_direct_si_and_single_conversion_to_prefixed_si_preserve_metric_extent():
    b,cfg,_=fixture();m=ifcopenshell.file.from_string(b.decode())
    r=manifest(b,cfg)
    assert r['extent_m']==pytest.approx([0,0,5,.4]) and r['unit_evidence']['metres_per_unit']==.001
    orig=m.by_type('IfcProject')[0].UnitsInContext.Units[0]
    install_project(m,conversion(m,orig,value=1.0))
    r=manifest(m.to_string().encode(),cfg)
    assert r['extent_m']==pytest.approx([0,0,5,.4])
    assert r['geometry_unit_policy']=='explicit_si_or_single_conversion_to_si'

@pytest.mark.asyncio
async def test_proxy_origin_duplicate_header_and_exact_source_hash_fail_before_result():
    b,cfg,_=fixture()
    async with client(create_app(DIGEST,enable_specialty=True)) as c:
        for extra in ({'X-Forwarded-Host':'localhost'},{'Origin':'http://localhost'},{'Forwarded':'for=127.0.0.1'},{'Via':'proxy'}):
            response=await c.post(BASE+'/generate',headers=head(b,cfg,**extra),content=b)
            assert response.status_code==403
        # A second source hash is not an alternative credential.
        headers=list(head(b,cfg).items())+[('X-IFC-SHA256',sha(b))]
        response=await c.post(BASE+'/generate',headers=headers,content=b)
        assert response.status_code==400
        response=await c.post(BASE+'/generate',headers=head(b,cfg,**{'X-IFC-SHA256':'0'*64}),content=b)
        assert response.status_code==422
