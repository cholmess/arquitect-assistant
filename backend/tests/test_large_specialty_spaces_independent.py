"""Independent adversaries for exact explicit expanded storey ancestry."""
import io
import json
import zipfile
from collections import Counter

import ifcopenshell
import pytest

from app.core import large_specialty as draft
from app.core.large_specialty_spaces import SpaceAncestry,MAX_DEPTH
from test_large_specialty import fixture,sha
from test_large_specialty_spaces import specimens,unzip


def selection():
    b,cfg,cfg2,beam,spaces=specimens()
    m=ifcopenshell.file.from_string(b.decode())
    child=m.by_guid(next(iter(spaces)))
    relation=next(r for r in m.by_type("IfcRelContainedInSpatialStructure") if child in r.RelatedElements)
    return m,cfg,cfg2,child,relation


def run(m,cfg):
    b=m.to_string().encode()
    return unzip(draft.run('a.ifc',b,sha(b),cfg))[0]


def assert_excluded(m,cfg,child,reason):
    out=run(m,cfg)
    assert child.GlobalId not in {i['guid'] for i in out['included']}
    record=next(i for i in out['unselected'] if i['guid']==child.GlobalId)
    assert record['reason']==reason
    assert not out['whole_level_coverage_verified'] and not out['professional_approval']
    assert sum(out['coverage'][k] for k in ('included_elements','selected_omitted','unselected_elements'))==out['model_scope']['model_elements']
    return out,record


def test_initial_containment_guid_must_be_globally_unique_and_provenanced():
    m,cfg,cfg2,child,rel=selection()
    # Positive: original source identity of the initial containment relation
    # and every subsequent aggregate hop are present, not only STEP.
    valid=run(m,cfg2)
    rec=next(i for i in valid['included'] if i['guid']==child.GlobalId)
    assert rec['containment_relationship']=={'step_id':rel.id(),'guid':rel.GlobalId,'type':'IfcRelContainedInSpatialStructure'}
    assert rec['containment_relation_step_id']==rel.id()
    assert rec['containment_target']==rec['aggregation_chain'][0]['child']
    # Malformed reused GUID on a different root made the baseline still
    # include the child's geometry. It is unbound under expanded policy.
    other=next(r for r in m.by_type('IfcRelContainedInSpatialStructure') if r.id()!=rel.id())
    rel.GlobalId=other.GlobalId
    out,record=assert_excluded(m,cfg2,child,'containment_relationship_guid_unverified')
    assert record['containment_relationship']['step_id']==rel.id()
    b=m.to_string().encode();catalog=draft.run('a.ifc',b,sha(b),space_catalog=True)
    chosen=next(i for i in catalog['storeys'] if i['step_id']==cfg['storey_step_id'])
    # Other nested child remains eligible; this child's invalid initial
    # relation is not counted as a unique space descendant in the catalog.
    assert chosen['explicit_unique_space_descendant_elements']==1
    assert catalog['space_ancestry_inventory']['containment_outcomes']['containment_relationship_guid_unverified']==2
    # Direct-only remains a distinct policy/schema, not silently expanded.
    direct=run(m,cfg)
    assert 'space_ancestry_inventory' not in direct
    assert not any('containment_relationship' in i for i in direct['included'])


def test_valid_plus_missing_target_containment_is_not_unique():
    m,_,cfg2,child,_=selection()
    storey=m.by_id(cfg2['storey_step_id'])
    malformed=m.create_entity('IfcRelContainedInSpatialStructure',GlobalId=ifcopenshell.guid.new(),
                              RelatedElements=[child],RelatingStructure=storey)
    text=m.to_string();line=next(l for l in text.splitlines() if l.startswith('#'+str(malformed.id())+'='))
    assert line.endswith('#'+str(storey.id())+');')
    b=text.replace(line,line[:line.rfind('#')]+'$);').encode()
    broken=ifcopenshell.file.from_string(b.decode())
    assert broken.by_id(malformed.id()).RelatingStructure is None
    target=broken.by_guid(child.GlobalId)
    assert_excluded(broken,cfg2,target,'ambiguous_direct_containment')


def test_cycle_through_terminal_storey_rejects_entire_expanded_request():
    m,cfg,cfg2,_,rel=selection();sid=cfg2['storey_step_id']
    storey=m.by_id(sid)
    m.create_entity('IfcRelAggregates',GlobalId=ifcopenshell.guid.new(),
                    RelatingObject=rel.RelatingStructure,RelatedObjects=[storey])
    b=m.to_string().encode()
    catalog=draft.run('a.ifc',b,sha(b),space_catalog=True)
    selected=next(s for s in catalog['storeys'] if s['step_id']==sid)
    assert selected['terminal_storey_guard']['status']=='terminal_storey_unsupported_spatial_parent'
    assert selected['explicit_unique_space_descendant_elements']==0
    assert selected['explicit_unique_direct_elements']==0
    with pytest.raises(ValueError,match='alcance ampliado rechazado'):draft.run('a.ifc',b,sha(b),cfg2)
    # The legacy direct-only route doesn't infer/inspect aggregation scope.
    assert run(m,cfg)['coverage']['included_elements']==1


def test_terminal_storey_cycle_through_building_and_multirelation_same_parent():
    # Build a tiny model from base direct fixture; no geometry needed for
    # ancestry guard itself.
    raw,cfg,_=fixture();m=ifcopenshell.file.from_string(raw.decode())
    storey=m.by_id(cfg['storey_step_id'])
    building=m.create_entity('IfcBuilding',GlobalId=ifcopenshell.guid.new(),Name='Building',CompositionType='ELEMENT')
    m.create_entity('IfcRelAggregates',GlobalId=ifcopenshell.guid.new(),RelatingObject=building,RelatedObjects=[storey])
    def guard():
        guids=Counter(r.GlobalId for r in m.by_type('IfcRoot'))
        return SpaceAncestry(m,guids,0,1000).storey_guard(storey)
    ok=guard();assert ok['status']=='unique_terminal_storey_boundary'
    assert ok['aggregation_chain'][0]['parent']['step_id']==building.id()
    cycle=m.create_entity('IfcRelAggregates',GlobalId=ifcopenshell.guid.new(),RelatingObject=storey,RelatedObjects=[building])
    assert guard()['status']=='terminal_storey_ancestry_cycle'
    m.remove(cycle)
    m.create_entity('IfcRelAggregates',GlobalId=ifcopenshell.guid.new(),RelatingObject=building,RelatedObjects=[storey])
    assert guard()['status']=='terminal_storey_ambiguous_aggregation'


def test_unrelated_zone_not_a_space_and_depth_and_aggregate_edge_caps():
    raw,cfg,_=fixture();m=ifcopenshell.file.from_string(raw.decode())
    storey=m.by_id(cfg['storey_step_id']);parent=storey
    zone=m.create_entity('IfcSpatialZone',GlobalId=ifcopenshell.guid.new(),Name='Zone')
    m.create_entity('IfcRelAggregates',GlobalId=ifcopenshell.guid.new(),RelatingObject=storey,RelatedObjects=[zone])
    for i in range(MAX_DEPTH+1):
        child=m.create_entity('IfcSpace',GlobalId=ifcopenshell.guid.new(),Name=f'Space{i}',CompositionType='ELEMENT')
        m.create_entity('IfcRelAggregates',GlobalId=ifcopenshell.guid.new(),RelatingObject=parent,RelatedObjects=[child]);parent=child
    guids=Counter(r.GlobalId for r in m.by_type('IfcRoot'))
    ancestry=SpaceAncestry(m,guids,0,1000)
    assert ancestry.resolve(zone)['status']=='not_ifcspace_target'
    assert ancestry.resolve(parent)['status']=='space_ancestry_depth_exceeded'
    with pytest.raises(ValueError,match='Límite agregado'):SpaceAncestry(m,guids,0,10)

def test_uncompressed_archive_budget_includes_full_ancestry_manifest(monkeypatch):
    from app.core import large_specialty_worker as worker
    raw,_,cfg,_,_=specimens()
    # Measure an actual generated synthetic package first, then simulate a
    # smaller budget that only admits both drawing artifacts, not the
    # manifest. A compressed ZIP alone is not a sufficient admission cap.
    package=draft.run("a.ifc",raw,sha(raw),cfg)
    with zipfile.ZipFile(io.BytesIO(package)) as archive:
        drawing_bytes=sum(archive.getinfo(n).file_size for n in ("specialty.dxf","specialty.pdf"))
        evidence_bytes=archive.getinfo("manifest.json").file_size
    assert evidence_bytes>1000
    monkeypatch.setattr(draft,"MAX_PACKAGE",drawing_bytes+evidence_bytes//2)
    model=ifcopenshell.file.from_string(raw.decode())
    with pytest.raises(ValueError,match="descomprimido"):
        worker.extract(model,{"name":"a.ifc","source_sha256":sha(raw),"config":cfg,"space_catalog":False},
                       len(model.wrapped_data.entity_names()))
