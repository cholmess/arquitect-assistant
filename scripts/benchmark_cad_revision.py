"""Synthetic exact-ID benchmark against simple CAD scripting, not labor savings."""
import io
import json
import sys
import time
import zipfile
from pathlib import Path
import ezdxf

ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/'backend'),str(ROOT/'backend'/'tests')]
from test_cad_revision import drawing
from app.core.cad_revision import preview,apply


def run():
    changes=[{'id':f'R-{i:03}','before':'Bodega','after':'Archivo'} for i in range(20)]
    config={'block':'ROOM','id_tag':'ROOM_ID','label_tag':'ROOM_NAME','changes':changes}
    files=[]; truth=set()
    for n in range(6):
        name=f'discipline-{n}.dxf'
        rooms=[(f'R-{i:03}','Bodega' if i!=0 else 'Otra') for i in range(100)]
        if n==0: rooms.append(('R-001','Bodega'))
        for i in range(1,20):
            if not (n==0 and i==1): truth.add((name,f'R-{i:03}'))
        files.append((name,drawing(rooms)))
    start=time.perf_counter()
    report=preview(files,config)
    scan_seconds=time.perf_counter()-start
    found={(p['file'],p['id']) for p in report['proposals']}
    start=time.perf_counter()
    archive=apply(files,dict(config,approved_ids=[p['proposal_id'] for p in report['proposals']]))
    apply_seconds=time.perf_counter()-start
    with zipfile.ZipFile(io.BytesIO(archive)) as z:
        assert len(json.loads(z.read('review.json'))['applied_ids'])==len(truth)
    # Strong comparison: conventional script with unique IDs and compare-before guard,
    # but no interactive review, version binding, or raw-pair preservation.
    start=time.perf_counter()
    scripted=set()
    for name,blob in files:
        doc=ezdxf.read(io.StringIO(blob.decode()))
        index={}
        for block in doc.modelspace().query('INSERT'):
            index.setdefault(block.get_attrib_text('ROOM_ID'),[]).append(block)
        for c in changes:
            matches=index.get(c['id'],[])
            if len(matches)==1:
                a=matches[0].get_attrib('ROOM_NAME')
                if a.dxf.text==c['before']:
                    a.dxf.text=c['after']
                    scripted.add((name,c['id']))
        doc.write(io.StringIO())
    script_seconds=time.perf_counter()-start
    assert found==truth==scripted
    print(json.dumps({'files':len(files),'rooms':601,'eligible_changes':len(truth),'tp':len(found&truth),'fp':len(found-truth),'fn':len(truth-found),
                      'blockers':len(report['blockers']),'preview_s':round(scan_seconds,3),'apply_verify_zip_s':round(apply_seconds,3),
                      'simple_script_s':round(script_seconds,3),'simple_script_tp':len(scripted),
                      'limitations':'Synthetic structured data; no human timing, drawing diversity, layout visual QA or customer ROI.'},indent=2))


if __name__=='__main__': run()
