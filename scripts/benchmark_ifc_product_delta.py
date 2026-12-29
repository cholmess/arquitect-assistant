"""Synthetic explicit metadata modifications on a licensed/redacted public architecture IFC.
BSI (2020) "Medical-Dental Test Files," buildingSMART International, CC BY 4.0.
Source: https://github.com/buildingsmart-community/Community-Sample-Test-Files/tree/main/IFC%202.3.0.1%20(IFC%202x3)/Medical-Dental%20Clinic
No modified IFC or plans redistributed; 5 synthetic edits are NOT actual project revisions.
"""
import io,json,sys,time,zipfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'backend'))
import ifcopenshell as ifc
from app.core.ifc_product_delta import compare,export
from app.core.cad_revision import sha

def run(path):
    original=Path(path).read_bytes()
    assert sha(original)=='2ac970ce065ecac4e0c9e5f453a257169e90d0067f419b7e33533a64ef837880'
    f=ifc.file.from_string(original.decode('utf-8-sig'))
    a,b,c=f.by_type('IfcDoor')[:3]
    a.OverallWidth=float(a.OverallWidth)+.02
    b.Name=(b.Name or 'Door')+' [synthetic]'
    c.Tag='SYNTHETIC-TAG'
    d=next(x for x in f.by_type('IfcFurnishingElement') if len(x.ContainedInStructure)==1 and x.ContainedInStructure[0].RelatingStructure.is_a('IfcSpace') and len(x.ContainedInStructure[0].RelatedElements)>1)
    relation=d.ContainedInStructure[0];old_room=relation.RelatingStructure
    new_room=next(x for x in f.by_type('IfcSpace') if x.id()!=old_room.id() and x.Name and old_room.Decomposes and x.Decomposes and x.Decomposes[0].RelatingObject==old_room.Decomposes[0].RelatingObject)
    relation.RelatedElements=[x for x in relation.RelatedElements if x.id()!=d.id()]
    f.create_entity('IfcRelContainedInSpatialStructure',GlobalId=ifc.guid.new(),OwnerHistory=relation.OwnerHistory,RelatedElements=[d],RelatingStructure=new_room)
    e=next(x for x in f.by_type('IfcDoor')[3:] if x.ObjectPlacement and x.ObjectPlacement.is_a('IfcLocalPlacement') and x.ObjectPlacement.RelativePlacement.is_a('IfcAxis2Placement3D'))
    old=e.ObjectPlacement;axis=old.RelativePlacement;xyz=list(axis.Location.Coordinates);xyz[0]+=.04
    new_axis=f.create_entity('IfcAxis2Placement3D',Location=f.create_entity('IfcCartesianPoint',Coordinates=tuple(xyz)),Axis=axis.Axis,RefDirection=axis.RefDirection)
    e.ObjectPlacement=f.create_entity('IfcLocalPlacement',PlacementRelTo=old.PlacementRelTo,RelativePlacement=new_axis)
    changed=f.to_string().encode()
    t=time.perf_counter();report=compare('Clinic_Architectural_A.ifc',original,'Clinic_Architectural_synth_B.ifc',changed,True);review_s=time.perf_counter()-t
    by_guid={r['guid']:r for r in report['products']}
    expected={a.GlobalId:'occurrence/attribute//OverallWidth',b.GlobalId:'name',c.GlobalId:'tag',d.GlobalId:'room',e.GlobalId:'origin_m'}
    for guid,field in expected.items():
        assert any(x['field']==field for x in by_guid[guid]['changes']),(guid,field,by_guid[guid]['changes'])
    false=[r for r in report['products'] if r['status']=='matched_changed' and r['guid'] not in expected]
    assert not false,[(r['guid'],[x['field'] for x in r['changes']]) for r in false[:10]]
    t=time.perf_counter();z=export('Clinic_Architectural_A.ifc',original,'Clinic_Architectural_synth_B.ifc',changed,True,report['confirmation_sha256']);export_s=time.perf_counter()-t
    with zipfile.ZipFile(io.BytesIO(z)) as p:
        assert json.loads(p.read('product-revision-review.json'))['confirmation_sha256']==report['confirmation_sha256']
    print(json.dumps({'fixture':'5 synthetic edits on redacted real architectural geometry','baseline_sha256':sha(original),'synthetic_current_sha256':sha(changed),
         'coverage':report['coverage'],'expected_changed_guids':len(expected),'changes_detected':report['changed_facts'],
         'unexpected_changed_guids':len(false),'unresolved_comparisons':report['unresolved_comparisons'],'review_seconds':round(review_s,3),
         'recompute_export_seconds':round(export_s,3),'zip_bytes':len(z),'scope':'Synthetic explicit metadata and origin edits, not real issued revision or engineering validation.'},indent=2))
if __name__=='__main__':run(sys.argv[1])
