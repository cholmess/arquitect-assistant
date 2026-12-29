"""Licensed public IFC register + documentary existing-origin marker benchmark.
BSI (2020) "Medical-Dental Test Files," buildingSMART International, CC BY 4.0.
Source: https://github.com/buildingsmart-community/Community-Sample-Test-Files/tree/main/IFC%202.3.0.1%20(IFC%202x3)/Medical-Dental%20Clinic
Author's README: architectural model is redacted real building; separate specialty
models simulate consultant deliverables. No source or derived plans redistributed.
No change to IFC. Symbols are deliberately illustrative, not engineering.
"""
import csv,io,json,sys,time,zipfile,math
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'backend'))
import ifcopenshell
import ifcopenshell.util.placement
import ezdxf
from app.core.ifc_products import inspect,package,propose_overlay
from app.core.plan_compiler import compile_plans
from app.core.cad_revision import sha

ARCH='2ac970ce065ecac4e0c9e5f453a257169e90d0067f419b7e33533a64ef837880'
ELE='70c436de1f1e8a860acfba61b68da1c9243d18dcbbddb98b88b550a642d95d32'

def run(path,build=False):
    p=Path(path);blob=p.read_bytes();digest=sha(blob);assert digest in (ARCH,ELE)
    name='Clinic_Architectural.ifc' if digest==ARCH else 'Clinic_Electrical.ifc'
    t=time.perf_counter();r=inspect(name,blob);inspect_s=time.perf_counter()-t
    # Separate direct traversal, no extractor helpers for identity or raw-value checks.
    direct=ifcopenshell.file.from_string(blob.decode('utf-8-sig'))
    target_classes=('IfcWindow','IfcDoor','IfcFurnishingElement','IfcTransportElement','IfcDistributionElement')
    expected={e.id():e for c in target_classes for e in direct.by_type(c)}
    assert set(expected)=={e['step_id'] for e in r['products']}
    matching_attrs=matching_facts=matching_origins=matching_direct_rooms=0;max_origin_error=0.
    contained={}
    for rel in direct.by_type('IfcRelContainedInSpatialStructure'):
        for e in rel.RelatedElements:contained.setdefault(e.id(),[]).append(rel.RelatingStructure)
    for row in r['products']:
        entity=expected[row['step_id']]
        assert entity.GlobalId==row['guid'] and entity.Name==row['name']
        assert getattr(entity,'Tag',None)==row['tag']
        matching_attrs+=1
        for fact in row['dimensions']:
            value=direct.by_id(fact['value_step_id'])
            raw=getattr(value,fact['name']) if fact['kind']=='attribute' else value.LengthValue if fact['kind']=='quantity_length' else value.NominalValue.wrappedValue
            assert raw==fact['raw_value']
            matching_facts+=1
        if row['placement']['status']=='explicit_local_chain':
            origin=ifcopenshell.util.placement.get_local_placement(entity.ObjectPlacement)[:3,3]
            error=math.sqrt(sum((float(a)-b)**2 for a,b in zip(origin,row['placement']['origin_m'])))
            assert error<1e-6
            matching_origins+=1;max_origin_error=max(error,max_origin_error)
        direct_rooms=[v for v in contained.get(entity.id(),[]) if v.is_a('IfcSpace')]
        if len(contained.get(entity.id(),[]))==1 and direct_rooms:
            assert row['spatial']['room']['guid']==direct_rooms[0].GlobalId
            matching_direct_rooms+=1
    t=time.perf_counter();z=package(name,blob,r['register_sha256']);export_s=time.perf_counter()-t
    with zipfile.ZipFile(io.BytesIO(z)) as a:
        table_rows={n:sum(1 for _ in csv.DictReader(io.StringIO(a.read(n).decode('utf-8-sig')))) for n in a.namelist() if n.endswith('.csv')}
    assert table_rows['products.csv']==len(expected) and table_rows['dimensions.csv']==matching_facts
    result={'source':name,'source_sha256':digest,'coverage':r['coverage'],'inspect_seconds':round(inspect_s,3),
            'export_seconds':round(export_s,3),'zip_bytes':len(z),'table_rows':table_rows,'identity_tag_direct_matches':matching_attrs,
            'length_raw_direct_matches':matching_facts,'origin_direct_matches':matching_origins,'max_origin_error_vs_local_placement_m':max_origin_error,
            'direct_room_matches':matching_direct_rooms,'scope':'Metadata extraction + documentary symbol markers, no actual user time or engineering validation.'}
    storey='3eM8WbY_59RR5TDWs3wwJP' if digest==ARCH else '1VB9G8xuL3MArqCPoqhS3L'
    selected=[a for a in r['products'] if (a['spatial']['storey'] or {}).get('guid')==storey and a['placement']['status']=='explicit_local_chain'
              and a['ifc_class']==('IfcDoor' if digest==ARCH else 'IfcFlowTerminal')][:12 if digest==ARCH else 100]
    req={'schema':'ifc-product-overlay/v1','register_sha256':r['register_sha256'],'project':'Public source marker test','revision':'A','paper':'A2','scale':200,
         'symbols':{'DEMO':[{'kind':'circle','center':[0.,0.],'radius':.1}]},'storey_levels':{storey:'N1'},'confirm_common_coordinates':True,
         'placements':[{'guid':a['guid'],'symbol':'DEMO','discipline':'arquitectura' if digest==ARCH else 'electricidad',
                       'absolute_rotation_deg':0.,'rotation_source_ref':'Illustrative symmetric marker only'} for a in selected]}
    t=time.perf_counter();q=propose_overlay(name,blob,req);result['proposal_seconds']=round(time.perf_counter()-t,3)
    result['document_marker_placements']=q['proposed'];assert q['proposed']==len(selected) and not q['blocked']
    if build and digest==ARCH:
        config={'levels':[{'level':'N1','section_z':1.2,'band_bottom':0,'band_top':4.57}],'scale':200,'paper':'A2','disciplines':{name:'arquitectura'},'confirm_common_coordinates':True}
        t=time.perf_counter()
        out=compile_plans([(name,blob)],config,q['overlay_contract'],q['overlay_spec_sha256'])
        result['native_build_seconds']=round(time.perf_counter()-t,3)
        with zipfile.ZipFile(io.BytesIO(out)) as a:
            m=json.loads(a.read('manifest.json'));sheet=next(s for s in m['sheets'] if s['discipline']=='arquitectura')
            d=ezdxf.read(io.StringIO(a.read(next(n for n in a.namelist() if n.endswith('.dxf'))).decode('utf-8')))
            inserts=[e for e in d.modelspace().query('INSERT') if e.has_xdata('ARQUITECT_DRAFT')]
            ops={op['id']:op for op in q['overlay_contract']['operations']}
            for e in inserts:
                tags=dict(enumerate([tag.value for tag in e.get_xdata('ARQUITECT_DRAFT')]))
                op=ops[tags[1]]
                assert all(math.isclose(v,w,abs_tol=1e-8) for v,w in zip(tuple(e.dxf.insert)[:2],op['at']))
            assert len(inserts)==q['proposed'] and len(sheet['overlay_operation_ids'])==q['proposed']
            result['native_verified_INserts']=len(inserts)
    print(json.dumps(result,indent=2,ensure_ascii=False))

if __name__=='__main__':run(sys.argv[1],'--build' in sys.argv)
