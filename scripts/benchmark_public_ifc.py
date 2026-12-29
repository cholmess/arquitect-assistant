"""Local-only test of licensed public IFC architecture + synthetic DXF targets.

Obtain Clinic_Architectural.ifc from buildingSMART's Community Sample Test Files.
BSI (2020), "Medical-Dental Test Files," buildingSMART International, CC BY 4.0:
https://github.com/buildingsmart-community/Community-Sample-Test-Files/tree/main/IFC%202.3.0.1%20(IFC%202x3)/Medical-Dental%20Clinic
Modifications: five LongName values in an in-memory copy; no source or derivative
distributed. The corresponding specialty drawings are synthetic.
"""
import hashlib,io,json,sys,time,zipfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/'backend'),str(ROOT/'backend'/'tests')]
import ifcopenshell
from app.core.ifc_source import prepare_ifc,inspect_spaces
from app.core.schedule_revision import preview_schedule,apply_schedule
from test_schedule_revision import drawing

def run(path):
    a=Path(path).read_bytes()
    assert hashlib.sha256(a).hexdigest()=='2ac970ce065ecac4e0c9e5f453a257169e90d0067f419b7e33533a64ef837880'
    inspected=inspect_spaces(a)
    direct=ifcopenshell.open(str(path))
    assert [(x.GlobalId,x.Name,x.LongName,x.id()) for x in direct.by_type('IfcSpace')]==[(x['guid'],x['id'],x['label'],x['step_id']) for x in inspected['spaces']]
    _,_,ctx=prepare_ifc(a,a)
    f=ifcopenshell.file.from_string(a.decode())
    old={x.GlobalId:x for x in f.by_type('IfcSpace')}
    rows=[]
    for i,(k,ident) in enumerate(list(ctx['identities'].items())[:5]):
        s=old[ident['guid']]
        before=s.LongName
        new=f'Demo correccion {i}'
        assert before!=new
        rows.append((k,before,new))
        s.LongName=new
    b=f.to_string().encode()
    t=time.perf_counter();oa,ob,ctx=prepare_ifc(a,b);extract=time.perf_counter()-t
    el=drawing('ELE','KEY','LABEL',[(k,v) for k,v,n in rows])
    sa=drawing('SAN','ID','DESC',[(f'S{i}',v) for i,(k,v,n) in enumerate(rows)])
    cfg={'confirm_ifc_metadata':True,'mappings':{'ele.dxf':{'block':'ELE','id_tag':'KEY','label_tag':'LABEL'},'san.dxf':{'block':'SAN','id_tag':'ID','label_tag':'DESC','aliases':{k:f'S{i}' for i,(k,v,n) in enumerate(rows)}}}}
    files=[('ele.dxf',el),('san.dxf',sa)]
    r=preview_schedule(oa,ob,files,cfg,ctx)
    assert len(r['source_delta']['changes'])==5 and len(r['proposals'])==10
    z=zipfile.ZipFile(io.BytesIO(apply_schedule(oa,ob,files,{**cfg,'approved_ids':[p['proposal_id'] for p in r['proposals']]},ctx)))
    for i,(_,blob) in enumerate(files,1):
        d=[(x,y) for x,y in zip(blob.splitlines(),z.read(f'copies/{i:02}.dxf').splitlines()) if x!=y]
        assert set(d)=={(v.encode(),n.encode()) for _,v,n in rows} and len(d)==5
    print(json.dumps({'public_redacted_ifc_baseline_bytes':len(a),'derived_ifc_bytes':len(b),'original_spaces':len(inspected['spaces']),'eligible_stable_spaces':len(ctx['identities']),'excluded_records':len(ctx['excluded']),'planted_changes':5,'verified_dxf_edits':10,'manual_alias_entries':5,'source_extraction_s':round(extract,3),'limitations':'Real redacted architecture sample; synthetic changed LongName and synthetic specialty DXF; not a real revision or expert review.'},indent=2))

if __name__=='__main__':
    run(sys.argv[1])
