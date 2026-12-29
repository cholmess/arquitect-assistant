"""Local ASGI burst/load benchmark on synthetic Office/CAD + licensed IFC.
No external traffic or deployment; no client data persisted by the benchmark.
Use same interpreter with installed backend requirements. See --help.
"""
import argparse
import asyncio
import collections
import hashlib
import io
import json
import os
from pathlib import Path
import statistics
import subprocess
import sys
import threading
import time
import zipfile

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'backend'))
MIB=1024*1024
ARCH_HASH='2ac970ce065ecac4e0c9e5f453a257169e90d0067f419b7e33533a64ef837880'
ELE_HASH='70c436de1f1e8a860acfba61b68da1c9243d18dcbbddb98b88b550a642d95d32'


def sha(blob):return hashlib.sha256(blob).hexdigest()
def canonical(value):return sha(json.dumps(value,sort_keys=True,separators=(',',':'),ensure_ascii=False).encode())


def descendants(pid):
    # Some sandbox/container procfs mounts hide /task/*/children. Scan visible
    # process status/PPid instead; subprocess children of worker threads still
    # have the web process TGID as PPid.
    processes={};byparent=collections.defaultdict(list)
    for path in Path('/proc').iterdir():
        if not path.name.isdigit():continue
        try:
            info={k:v.strip() for k,v in (l.split(':',1) for l in (path/'status').read_text().splitlines() if ':' in l)}
            child=int(path.name);parent=int(info['PPid']);rss=int(info.get('VmRSS','0').split()[0])*1024
            processes[child]=(rss,path);byparent[parent].append(child)
        except (OSError,ValueError,KeyError):pass
    parent=processes.get(pid,(0,None))[0];total=parent;seen=set();pending=list(byparent[pid]);workers=collections.Counter()
    while pending:
        child=pending.pop()
        if child in seen:continue
        seen.add(child);rss,path=processes[child];total+=rss;pending.extend(byparent[child])
        try:
            cmd=(path/'cmdline').read_bytes().decode(errors='replace')
            kind=next((s for s in ('plan_ifc_worker.py','ifc_worker.py','ifc_products_worker.py','cad_worker.py','cip_worker.py') if s in cmd),'other')
            workers[kind]+=1
        except OSError:pass
    return parent,total,len(seen),workers


class Monitor:
    def __enter__(self):
        self.stop=threading.Event();self.parent_peak=0;self.total_peak=0;self.children_peak=0;self.worker_peaks=collections.Counter()
        self.initial=descendants(os.getpid())[0]
        self.thread=threading.Thread(target=self.sample,daemon=True);self.thread.start();return self
    def sample(self):
        while not self.stop.is_set():
            parent,total,children,workers=descendants(os.getpid())
            self.parent_peak=max(self.parent_peak,parent);self.total_peak=max(self.total_peak,total);self.children_peak=max(self.children_peak,children)
            for key,num in workers.items():self.worker_peaks[key]=max(self.worker_peaks[key],num)
            self.stop.wait(.05)
    def __exit__(self,*args):
        self.stop.set();self.thread.join()
    def summary(self):
        return {'parent_initial_mib':round(self.initial/MIB,1),'parent_peak_mib':round(self.parent_peak/MIB,1),
                'process_tree_peak_rss_mib':round(self.total_peak/MIB,1),'peak_descendants':self.children_peak,
                'peak_by_worker':dict(self.worker_peaks),'remaining_descendants':descendants(os.getpid())[2]}


def cad_fixture():
    import ezdxf
    doc=ezdxf.new('R2000');doc.units=4;doc.layers.new('ROOMS');doc.layers.new('LABELS');doc.layers.new('WALLS');m=doc.modelspace()
    for i in range(500):
        x=(i%25)*4000;y=(i//25)*3500
        m.add_lwpolyline([(x,y),(x+3500,y),(x+3500,y+3000),(x,y+3000)],close=True,dxfattribs={'layer':'ROOMS'})
        m.add_text(f'R{i+1}',dxfattribs={'insert':(x+1000,y+1000),'height':120,'layer':'LABELS'})
    for i in range(5000):
        x=(i%100)*1000;y=(i//100)*1000
        m.add_line((x,y),(x+800,y+500),dxfattribs={'layer':'WALLS'})
    s=io.StringIO();doc.write(s);return s.getvalue().encode(doc.output_encoding)


def office_fixture():
    from openpyxl import Workbook
    from docx import Document
    doc=Document();table=doc.add_table(rows=1,cols=3)
    for i,v in enumerate(('ID','Value','Unit')):table.rows[0].cells[i].text=v
    rows=[];wb=Workbook();sheet=wb.active;sheet.title='Equipos';sheet.append(['ID','Value','Unit'])
    changes=[]
    for i in range(100):
        ident=f'P-{i:03}';values=[ident,'MX-A','texto'];rows.append(','.join(values));sheet.append(values)
        cells=table.add_row().cells
        for j,v in enumerate(values):cells[j].text=v
        if i<20:changes.append({'id':ident,'field':'model','old':'MX-A','new':'MX-B','unit':'texto','required_roles':['schedule','boq','spec_register']})
    a=io.BytesIO();doc.save(a);b=io.BytesIO();wb.save(b)
    files=[('eett.docx',a.getvalue()),('equipos.xlsx',b.getvalue()),('boq.csv',('ID,Value,Unit\n'+'\n'.join(rows)+'\n').encode())]
    contract={'approved':True,'approved_by':'Synthetic benchmark','approval_ref':'LOAD-01','changes':changes}
    base={'id_column':'ID','aliases':{},'fields':{'model':{'value_column':'Value','unit_column':'Unit'}}}
    mappings={'eett.docx':{**base,'role':'spec_register','table_index':1,'header_row':1},'equipos.xlsx':{**base,'role':'schedule','worksheet':'Equipos','header_row':1},'boq.csv':{**base,'role':'boq','delimiter':','}}
    return files,contract,mappings


def generated_signature(blob):
    with zipfile.ZipFile(io.BytesIO(blob)) as z:
        record=json.loads(z.read('manifest.json'))
        for sheet in record['sheets']:
            for name,digest in sheet['files'].items():assert sha(z.read(name))==digest
        # IFC sheet content hashes, source evidence and exact geometry counts
        # are the stable identity; DXF GUIDs and PDF/ZIP timestamps are not.
        def strip(v):
            if isinstance(v,dict):return {k:strip(x) for k,x in v.items() if k!='files'}
            if isinstance(v,list):return [strip(x) for x in v]
            return v
        return canonical(strip(record))


async def main(args):
    import httpx
    from main import app
    from app.core import ifc_runtime
    from app.core.ifc_runtime import MAX_KERNELS
    from app.core.upload_admission import ROUTE_LIMITS
    native_timings=[];native_lock=threading.Lock();original_capture=ifc_runtime._capture_worker
    def measured_capture(command,*a,**kw):
        t=time.perf_counter();success=False
        try:
            result=original_capture(command,*a,**kw);success=True;return result
        finally:
            with native_lock:native_timings.append({'worker':Path(command[-1]).name,'input_bytes':len(a[0]) if a else None,'seconds':round(time.perf_counter()-t,3),'transport_success':success})
    ifc_runtime._capture_worker=measured_capture
    arch=Path(args.clinic).read_bytes();assert sha(arch)==ARCH_HASH
    cad=cad_fixture();office,contract,mappings=office_fixture()
    levels=[{'level':'N1','section_z':1.2,'band_bottom':0,'band_top':4.57},{'level':'N2','section_z':5.77,'band_bottom':4.57,'band_top':9.25}]
    models=[('clinic.ifc',arch)]
    if args.electrical:
        ele=Path(args.electrical).read_bytes();assert sha(ele)==ELE_HASH;models.append(('clinic-ele.ifc',ele))
    manifest={'levels':levels,'scale':200,'paper':'A2','confirm_common_coordinates':True,'disciplines':{n:'arquitectura' if i==0 else 'electricidad' for i,(n,b) in enumerate(models)}}
    configs={
        'ifc_catalog':('/api/v1/plan-compiler/anchors/catalog',{'model':('clinic.ifc',arch,'application/octet-stream')},{'manifest':json.dumps({'levels':levels})}),
        'cad_catalog':('/api/v1/cad-base/catalog',{'file':('synthetic.dxf',cad,'application/dxf')},{'manifest':json.dumps({'level':'N1','unit':'mm','confirm_units':True,'boundary_layer':'ROOMS','boundary_mode':'closed_polylines','tag_mode':'text','tag_layer':'LABELS'})}),
        'office_preview':('/api/v1/release-closure/preview',[('files',(n,b,'application/octet-stream')) for n,b in office],{'contract':json.dumps(contract),'mappings':json.dumps(mappings)}),
        'ifc_generate':('/api/v1/plan-compiler/generate',[('files',(n,b,'application/octet-stream')) for n,b in models],{'manifest':json.dumps(manifest)}),
    }
    expected={};records=[]
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app,raise_app_exceptions=False),base_url='http://local-benchmark',timeout=240) as client:
        async def call(kind,start):
            path,files,data=configs[kind]
            await start.wait();t=time.perf_counter();r=await client.post(path,files=files,data=data);elapsed=time.perf_counter()-t
            row={'kind':kind,'status':r.status_code,'seconds':round(elapsed,3),'bytes':len(r.content)}
            if r.status_code==200:
                digest=generated_signature(r.content) if kind=='ifc_generate' else canonical(r.json())
                if kind in expected:assert digest==expected[kind],(kind,digest,expected[kind])
                else:expected[kind]=digest
                row['result_sha256']=digest
                if kind=='cad_catalog':assert len(r.json()['anchors'])==500
                if kind=='ifc_catalog':assert len(r.json()['anchors'])==262
                if kind=='office_preview':assert r.json()['status']!='blocked' and len(r.json()['proposals'])==60,r.json().get('blockers')
            else:
                row['detail']=r.json().get('detail') if 'json' in r.headers.get('content-type','') else r.text[:200]
                if r.status_code==429:assert r.headers.get('retry-after')=='5'
            return row
        async def burst(label,kinds):
            start=asyncio.Event();tasks=[asyncio.create_task(call(k,start)) for k in kinds]
            await asyncio.sleep(0);t=time.perf_counter();health_samples=[];done=asyncio.Event();native_start=len(native_timings)
            async def probe():
                while not done.is_set():
                    q=time.perf_counter();r=await client.get('/health');assert r.status_code==200
                    health_samples.append(time.perf_counter()-q)
                    try:await asyncio.wait_for(done.wait(),.25)
                    except asyncio.TimeoutError:pass
            with Monitor() as monitor:
                health_task=asyncio.create_task(probe());start.set()
                try:rows=await asyncio.gather(*tasks)
                finally:done.set();await health_task
            elapsed=time.perf_counter()-t;ok=[r['seconds'] for r in rows if r['status']==200]
            summary={'scenario':label,'concurrency':len(kinds),'elapsed_seconds':round(elapsed,3),'statuses':dict(collections.Counter(str(r['status']) for r in rows)),
                     'success_per_minute':round(60*len(ok)/elapsed,2),'success_latency_median':round(statistics.median(ok),3) if ok else None,
                     'max_health_latency_ms':round(max(health_samples,default=0)*1000,2),'bounded_worker_wall_times':native_timings[native_start:],'requests':rows,**monitor.summary()}
            assert summary['remaining_descendants']==0,summary
            records.append(summary);print(json.dumps(summary,ensure_ascii=False),flush=True)
        for name in args.light_workloads:
            for n in (1,2,5):await burst(name,[name]*n)
            assert name in expected,(name,'no successful reference result')
        if not args.skip_mixed:
            await burst('mixed_2',['ifc_catalog','cad_catalog'])
            await burst('mixed_5',['office_preview','ifc_catalog','cad_catalog','ifc_catalog','office_preview'])
        if args.full:
            for n in args.full_concurrency:await burst('ifc_generate',['ifc_generate']*n)
            assert 'ifc_generate' in expected,'no successful generated reference result'
            if not args.skip_mixed:await burst('mixed_full',['ifc_generate','office_preview','cad_catalog','ifc_catalog','office_preview'])
        # Header rejection before body parse; streamed header-less upload exercises real byte cap.
        result=await client.post('/api/v1/release-closure/preview',headers={'Content-Length':str(ROUTE_LIMITS['/api/v1/release-closure']+1),'Content-Type':'multipart/form-data; boundary=load'},content=b'')
        assert result.status_code==413,result.text
        async def streaming():
            yield b'--load\r\nContent-Disposition: form-data; name="file"; filename="f.pdf"\r\n\r\n'
            for _ in range(15):yield b'x'*MIB
            yield b'\r\n--load--\r\n'
        streamed=await client.post('/api/v1/upload/certificate',headers={'Content-Type':'multipart/form-data; boundary=load'},content=streaming())
        assert streamed.status_code==413,streamed.text
        health=await client.get('/health');assert health.status_code==200
    summary={'git_commit':subprocess.check_output(['git','-C',str(ROOT),'rev-parse','HEAD'],text=True).strip(),'document_slots':args.slots,'ifc_kernel_slots':MAX_KERNELS,
             'architecture_sha256':ARCH_HASH,'models_bytes':{n:len(b) for n,b in models},'cad_bytes':len(cad),'cad_source_sha256':sha(cad),'office_bytes':{n:len(b) for n,b in office},'office_source_sha256':{n:sha(b) for n,b in office},
             'exact_reference_signatures':expected,'header_oversize_status':result.status_code,'streamed_oversize_status':streamed.status_code,'health_status':health.status_code,
             'cpu_affinity':len(os.sched_getaffinity(0)), 'host_memtotal_kib':int(next(l.split()[1] for l in Path('/proc/meminfo').read_text().splitlines() if l.startswith('MemTotal:'))),
             'records':records,'scope':'Local in-process HTTPX ASGI transport, real backend and worker subprocesses; no network/proxy or multi-worker production SLA. RSS includes client, fixture builders, parent and children. Sum RSS is approximate and may double count shared pages.'}
    print(json.dumps(summary,ensure_ascii=False,indent=2))
    if args.output:Path(args.output).write_text(json.dumps(summary,ensure_ascii=False,indent=2))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--clinic',required=True);parser.add_argument('--electrical');parser.add_argument('--slots',type=int,choices=(1,2),default=2);parser.add_argument('--kernels',type=int,choices=(1,2),default=2)
    parser.add_argument('--full',action='store_true');parser.add_argument('--full-concurrency',type=int,nargs='+',choices=(1,2,5),default=[1,2,5]);parser.add_argument('--output')
    parser.add_argument('--light-workloads',nargs='*',choices=('ifc_catalog','cad_catalog','office_preview'),default=['ifc_catalog','cad_catalog','office_preview'])
    parser.add_argument('--skip-mixed',action='store_true')
    args=parser.parse_args();os.environ['ARCHITECT_MAX_DOCUMENT_REQUESTS']=str(args.slots);os.environ['ARCHITECT_IFC_MAX_KERNELS']=str(args.kernels);asyncio.run(main(args))
