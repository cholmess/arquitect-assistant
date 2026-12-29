"""Synthetic holdout reissue: frozen explicit conventions, no human-time/ROI claim."""
import io,json,sys,time,zipfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/'backend'),str(ROOT/'backend'/'tests')]
import ifcopenshell,ifcopenshell.guid,ezdxf
from test_schedule_revision import drawing
from test_ifc_source import model
from app.core.ifc_source import prepare_ifc
from app.core.schedule_revision import preview_schedule,apply_schedule

def fixture(offset,unexpected=False):
    rows=[(ifcopenshell.guid.compress(f'{offset+i:032x}'),f'R-{offset+i}',f'Sala {offset+i}') for i in range(30)]
    changed=[(g,k,'Archivo '+str(offset+i) if i<10 else v) for i,(g,k,v) in enumerate(rows)]
    files=[]
    for file,block,it,lt,prefix in [('ele.dxf','E_ROOM','KEY','TEXT','R-'),('san.dxf','S_ROOM','COD','NOMBRE','SAN-')]:
        targets=[('ALT-'+k[2:] if unexpected and i==0 and file=='san.dxf' else prefix+k[2:],v) for i,(_,k,v) in enumerate(rows)]
        files.append((file,drawing(block,it,lt,targets)))
    return model(rows),model(changed),files

CFG={'confirm_ifc_metadata':True,'mappings':{'ele.dxf':{'block':'E_ROOM','id_tag':'KEY','label_tag':'TEXT'},
                                            'san.dxf':{'block':'S_ROOM','id_tag':'COD','label_tag':'NOMBRE','prefix':{'from':'R-','to':'SAN-'}}}}
def direct_baseline(a,b,files):
    # Separate straightforward implementation of the same manually declared convention.
    old={s.GlobalId:s for s in ifcopenshell.file.from_string(a.decode()).by_type('IfcSpace')}
    new={s.GlobalId:s for s in ifcopenshell.file.from_string(b.decode()).by_type('IfcSpace')}
    changes={s.Name:(s.LongName,new[g].LongName) for g,s in old.items() if g in new and s.Name==new[g].Name and s.LongName!=new[g].LongName}
    results=set()
    for name,blob in files:
        d=ezdxf.read(io.StringIO(blob.decode()))
        mapping=CFG['mappings'][name]; prefix='SAN-' if name=='san.dxf' else 'R-'
        for ins in d.modelspace().query('INSERT'):
            if ins.dxf.name!=mapping['block']:continue
            local=ins.get_attrib_text(mapping['id_tag'])
            key='R-'+local[len(prefix):] if local.startswith(prefix) else ''
            if key in changes and ins.get_attrib_text(mapping['label_tag'])==changes[key][0]:
                ins.get_attrib(mapping['label_tag']).dxf.text=changes[key][1]
                results.add((name,key))
        out=io.StringIO();d.write(out);ezdxf.read(io.StringIO(out.getvalue()))
    return results

def run_one(offset,unexpected):
    a,b,files=fixture(offset,unexpected)
    truth={(name,f'R-{offset+i}') for name,_ in files for i in range(10)}
    t=time.perf_counter();old,new,ctx=prepare_ifc(a,b);extract=time.perf_counter()-t
    t=time.perf_counter();r=preview_schedule(old,new,files,CFG,ctx);preview=time.perf_counter()-t
    keys={(p['file'],p['canonical_id']) for p in r['proposals']}
    assert keys<=truth
    t=time.perf_counter();z=apply_schedule(old,new,files,{**CFG,'approved_ids':[p['proposal_id'] for p in r['proposals']]},ctx);apply=time.perf_counter()-t
    # Verify all byte changes against independently enumerated fixture truth.
    with zipfile.ZipFile(io.BytesIO(z)) as archive:
        for i,(name,blob) in enumerate(files,1):
            after=archive.read(f'copies/{i:02}.dxf')
            diff=[(x,y) for x,y in zip(blob.splitlines(),after.splitlines()) if x!=y]
            expected={(f'Sala {k[2:]}'.encode(),f'Archivo {k[2:]}'.encode()) for f,k in keys if f==name}
            assert len(diff)==len(expected) and set(diff)==expected
    t=time.perf_counter();baseline=direct_baseline(a,b,files);base_s=time.perf_counter()-t
    assert baseline==keys
    return {'tp':len(keys),'fp':len(keys-truth),'fn':len(truth-keys),'baseline_tp':len(baseline),'baseline_fn':len(truth-baseline),'ifc_extract_s':round(extract,3),'preview_s':round(preview,3),'apply_verify_s':round(apply,3),'direct_script_s':round(base_s,3),'individual_approvals':len(keys),'manual_alias_rows':0}

if __name__=='__main__':
    print(json.dumps({'calibration_A':run_one(100,False),'holdout_B':run_one(200,True),'frozen_configuration':'two schemas + one explicit prefix rule, no aliases; holdout has one unmodeled identity convention','scope':'Synthetic IFC metadata and DXF text blocks, no native DWG, human setup/review not timed; script uses same mapping convention and has equal coverage. No claim of labor savings.'},indent=2))
