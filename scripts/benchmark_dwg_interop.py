"""Offline, synthetic LibreDWG feasibility diagnostic; no DWG support claim.

Supply the official source-built converter programs directory, not a remote
service. No third-party CAD drawing downloaded or customer data processed.
"""
import argparse
from collections import Counter
import hashlib
import json
import math
from pathlib import Path
import resource
import subprocess
import tempfile
import time

import ezdxf


def fixture(path):
    # Wholly original minimal documentary fixture, no external fonts/Xrefs.
    doc=ezdxf.new('R2000');doc.units=4
    for name,color,plot in [('SHEET',7,1),('EQUIP',2,1),('NO_PLOT',8,0)]:
        doc.layers.new(name,dxfattribs={'color':color,'plot':plot})
    model=doc.modelspace()
    model.add_line((0,0),(5000,0),dxfattribs={'layer':'EQUIP'})
    model.add_circle((100,200),50,dxfattribs={'layer':'EQUIP'})
    model.add_text('Equipo revisión A',dxfattribs={'insert':(100,200),'height':20,'layer':'EQUIP'})
    block=doc.blocks.new('EQUIPMENT')
    block.add_line((0,0),(100,0),dxfattribs={'layer':'EQUIP'})
    block.add_attdef('ID',(10,20),height=10)
    block.add_attdef('VALUE',(10,40),height=10)
    ins=model.add_blockref('EQUIPMENT',(300,400),dxfattribs={'rotation':15,'layer':'EQUIP'})
    ins.add_auto_attribs({'ID':'GR-100','VALUE':'25 mm'})
    title=doc.blocks.new('TITLE')
    title.add_lwpolyline([(0,0),(160,0),(160,40),(0,40)],close=True,dxfattribs={'layer':'SHEET'})
    title.add_attdef('SHEET_ID',(10,12),height=3)
    title.add_attdef('REV',(10,22),height=3)
    title.add_attdef('INTERNAL',(10,30),height=3,dxfattribs={'flags':1})
    for name,sheet,revision in [('Plan A101','A101','A'),('Plan M201','M201','B')]:
        layout=doc.layouts.new(name)
        layout.page_setup(size=(420,297),margins=(0,0,0,0),units='mm')
        layout.add_blockref('TITLE',(240,10),dxfattribs={'layer':'SHEET'}).add_auto_attribs({'SHEET_ID':sheet,'REV':revision,'INTERNAL':'REVIEW'})
        layout.add_viewport(center=(150,150),size=(220,220),view_center_point=(2500,500),view_height=11000)
        layout.add_text('Borrador no aprobado',dxfattribs={'insert':(15,12),'height':3,'layer':'SHEET'})
    doc.saveas(path)


def vec(v):return tuple(round(float(x),8) for x in v)
def dxf_inventory(path):
    doc=ezdxf.readfile(path)
    findings=doc.audit()
    facts={k:[] for k in ('layout_names','block_names','layers','geometry','texts','attributes','attribute_definitions','inserts','viewports','paper')}
    facts['layout_names']=sorted(l.name for l in doc.layouts)
    facts['block_names']=sorted(b.name for b in doc.blocks if not b.name.startswith('*'))
    facts['layers']=sorted((l.dxf.name,l.dxf.color,l.dxf.plot,l.is_off(),l.is_frozen()) for l in doc.layers)
    spaces=[('layout:'+l.name,l) for l in doc.layouts]
    spaces.extend(('block:'+b.name,b) for b in doc.blocks if not b.name.startswith('*'))
    for scope,space in spaces:
        for e in space:
            typ=e.dxftype();base=(scope,typ,e.dxf.layer)
            if typ=='LINE':facts['geometry'].append((*base,vec(e.dxf.start),vec(e.dxf.end)))
            elif typ=='CIRCLE':facts['geometry'].append((*base,vec(e.dxf.center),round(e.dxf.radius,8)))
            elif typ=='LWPOLYLINE':facts['geometry'].append((*base,tuple(tuple(round(float(v),8) for v in p) for p in e.get_points('xyb')),e.closed))
            elif typ=='TEXT':facts['texts'].append((*base,e.dxf.text,vec(e.dxf.insert),round(e.dxf.height,8)))
            elif typ=='ATTDEF':facts['attribute_definitions'].append((*base,e.dxf.tag,e.dxf.text,vec(e.dxf.insert),e.dxf.flags,round(e.dxf.height,8)))
            elif typ=='INSERT':
                facts['inserts'].append((*base,e.dxf.name,vec(e.dxf.insert),e.dxf.rotation,e.dxf.xscale,e.dxf.yscale,e.dxf.zscale))
                for a in e.attribs:facts['attributes'].append((*base,e.dxf.name,a.dxf.tag,a.dxf.text,vec(a.dxf.insert),a.dxf.flags,round(a.dxf.height,8)))
            elif typ=='VIEWPORT':facts['viewports'].append((*base,vec(e.dxf.center),round(e.dxf.width,8),round(e.dxf.height,8),vec(e.dxf.view_center_point),round(e.dxf.view_height,8),e.dxf.status))
        if scope.startswith('layout:') and space.name!='Model':
            l=space.dxf_layout.dxf
            facts['paper'].append((scope,l.paper_width,l.paper_height,l.left_margin,l.right_margin,l.top_margin,l.bottom_margin,l.plot_paper_units,l.plot_type,l.plot_rotation))
    return {k:Counter(map(repr,v)) for k,v in facts.items()}, {'unit_code':doc.units,'audit_errors':len(findings.errors),'audit_fixes':len(findings.fixes)}


def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def run_converter(args,folder):
    def limit():
        resource.setrlimit(resource.RLIMIT_AS,(2*1024**3,2*1024**3));resource.setrlimit(resource.RLIMIT_CPU,(20,20));resource.setrlimit(resource.RLIMIT_FSIZE,(20*1024**2,20*1024**2))
    start=time.monotonic();log=folder/(Path(args[0]).name+'.log')
    with log.open('xb') as f:
        result=subprocess.run([str(a) for a in args],cwd=folder,stdout=f,stderr=f,timeout=30,preexec_fn=limit)
    return {'returncode':result.returncode,'wall_s':round(time.monotonic()-start,3),'log_bytes':log.stat().st_size,'warnings':sum('warn' in l.lower() for l in log.read_text(errors='replace').splitlines()),'errors':sum('error' in l.lower() for l in log.read_text(errors='replace').splitlines())}



RACK_DWG="3d657b9cbebb4d3484005c4a83c4f89889c163b3a18370dbeeef06a7054867ff"
RACK_DXF="e0de5e35d630296d125df85042dfe8592e26e8e46f6a4da49695367619be12a9"

def rack_source_check(dwg,reference,bins,folder):
    # Explicit project-authored CC BY-SA 3.0 public specimen only. The
    # upstream DXF predates DraftSight editing/export and is not same-revision truth.
    if sha(dwg)!=RACK_DWG or sha(reference)!=RACK_DXF:raise ValueError("Exact licensed rack specimen hashes required")
    decoded=folder/'rack-decoded.json';converted=folder/'rack-converted.dxf'
    result={'licensed_public_mechanical_holdout':True,'dwg_sha256':sha(dwg),'dwg_bytes':dwg.stat().st_size,'upstream_dxf_sha256':sha(reference),'same_revision_reference_dxf':False}
    result['decode_json']=run_converter([bins['dwgread'],'-O','JSON','-o',decoded,dwg.resolve()],folder)
    result['convert']=run_converter([bins['dwg2dxf'],'-o',converted,dwg.resolve()],folder)
    assert sha(dwg)==RACK_DWG and sha(reference)==RACK_DXF
    if result['decode_json']['returncode'] or result['convert']['returncode'] or not decoded.exists() or not converted.exists():return result
    result['output_dxf_sha256']=sha(converted)
    data=json.loads(decoded.read_text());objects=data['OBJECTS'];source_by_handle={o['handle'][-1]:o for o in objects}
    d=ezdxf.readfile(converted)
    # Separate decoder output from the SAME LibreDWG kernel, compared against
    # independently parsed DXF. This is not a second native DWG implementation.
    def near(a,b):
        if isinstance(a,(tuple,list)) or hasattr(a,'xyz'):
            a,b=list(a),list(b);return len(a)==len(b) and all(near(x,y) for x,y in zip(a,b))
        return abs(float(a)-float(b))<=1e-7
    checks=Counter();matches=Counter();mismatches=Counter()
    entity_types={'LINE','CIRCLE','LWPOLYLINE','INSERT','VIEWPORT'}
    object_types={'LAYOUT','BLOCK_HEADER','LAYER'}
    for o in objects:
        typ=o.get('entity',o.get('object'))
        if typ not in entity_types|object_types:continue
        checks[typ]+=1;handle=format(o['handle'][-1],'X');e=d.entitydb.get(handle)
        expect_typ='BLOCK_RECORD' if typ=='BLOCK_HEADER' else typ
        if e is None or e.dxftype()!=expect_typ:mismatches[typ+':identity']+=1;continue
        fields=[]
        if typ in entity_types:
            layer=source_by_handle[o['layer'][-1]]['name'];fields.append(('layer',e.dxf.layer==layer))
        if typ=='LINE':fields += [('endpoints',near(o['start'],e.dxf.start) and near(o['end'],e.dxf.end))]
        elif typ=='CIRCLE':fields += [('circle',near(o['center'],e.dxf.center) and near(o['radius'],e.dxf.radius))]
        elif typ=='LWPOLYLINE':
            points=e.get_points('xyb');bulges=o.get('bulges') or [0]*len(o['points']);fields += [('vertices',len(points)==len(o['points'])==len(bulges) and all(near(p[:2],q) and near(p[2],b) for p,q,b in zip(points,o['points'],bulges))),('closed',e.closed==bool(o['flag']&512))]
        elif typ=='INSERT':fields += [('block_name',e.dxf.name==source_by_handle[o['block_header'][-1]]['name']),('transform',near(o['ins_pt'],e.dxf.insert) and near(o['scale'],[e.dxf.xscale,e.dxf.yscale,e.dxf.zscale]) and near(math.degrees(o['rotation']),e.dxf.rotation))]
        elif typ=='VIEWPORT':fields += [('viewport',near(o['center'],e.dxf.center) and near(o['width'],e.dxf.width) and near(o['height'],e.dxf.height) and near(o['VIEWCTR'],tuple(e.dxf.view_center_point)[:2]) and near(o['VIEWSIZE'],e.dxf.view_height) and o['status_flag']==e.dxf.flags)]
        elif typ=='LAYOUT':fields += [('layout_name',o['layout_name']==e.dxf.name),('paper',near(o['plotsettings.paper_width'],e.dxf.paper_width) and near(o['plotsettings.paper_height'],e.dxf.paper_height) and o['plotsettings.plot_type']==e.dxf.plot_type and o['plotsettings.plot_paper_unit']==e.dxf.plot_paper_units)]
        elif typ in ('BLOCK_HEADER','LAYER'):fields += [('name',o['name']==e.dxf.name)]
        misses=[key for key,ok in fields if not ok]
        if misses:
            for key in misses:mismatches[typ+':'+key]+=1
        else:matches[typ]+=1
    # Audit only after collecting original parsed facts, never silently repair
    # and treat those bytes as original. Do not save any repaired file.
    audit=d.audit();ref=ezdxf.readfile(reference);ra=ref.audit()
    result.update({'decoded_source_and_independent_dxf_sampled_facts_by_type':dict(checks),'matched_by_type':dict(matches),'mismatch_fields':dict(mismatches),
                   'converted_audit_errors':len(audit.errors),'converted_audit_fixes':len(audit.fixes),'reference_audit_errors':len(ra.errors),'reference_audit_fixes':len(ra.fixes),
                   'converted_layouts':len(d.layouts),'reference_layouts':len(ref.layouts),'source_text_or_attributes':sum(o.get('entity') in ('TEXT','MTEXT','ATTRIB','ATTDEF') for o in objects),
                   'source_bytes_unchanged':True,'independent_native_dwg_decoder':False,'office_dwg_support_verified':False,'native_visual_fidelity_verified':False})
    return result


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('programs',type=Path);parser.add_argument('--rack-dwg',type=Path);parser.add_argument('--rack-reference-dxf',type=Path)
    args=parser.parse_args()
    if bool(args.rack_dwg)!=bool(args.rack_reference_dxf):parser.error('Both exact licensed rack inputs required')
    bins={k:(args.programs/k).resolve(strict=True) for k in ('dxf2dwg','dwgread','dwg2dxf')}
    with tempfile.TemporaryDirectory(prefix='dwg-feasibility-') as work:
        folder=Path(work)
        if args.rack_dwg:
            print(json.dumps(rack_source_check(args.rack_dwg,args.rack_reference_dxf,bins,folder),indent=2,sort_keys=True));return 0
        original=folder/'original.dxf';dwg=folder/'fixture.dwg';converted=folder/'converted.dxf';decoded=folder/'decoded.json'
        fixture(original);before=sha(original)
        report={'synthetic_only':True,'original_dxf_sha256':before,'converter':subprocess.check_output([bins['dwg2dxf'],'--version'],timeout=10,text=True).strip()}
        report['encode']=run_converter([bins['dxf2dwg'],'--as','r2000','-o',dwg,original],folder)
        if report['encode']['returncode']!=0 or not dwg.exists():print(json.dumps(report,indent=2));return 1
        source=sha(dwg);report.update(dwg_sha256=source,dwg_bytes=dwg.stat().st_size,dwg_header=dwg.read_bytes()[:6].decode('ascii',errors='replace'))
        report['decode_json']=run_converter([bins['dwgread'],'-O','JSON','-o',decoded,dwg],folder)
        report['convert']=run_converter([bins['dwg2dxf'],'-o',converted,dwg],folder)
        assert sha(original)==before and sha(dwg)==source
        report['source_bytes_unchanged']=True
        if converted.exists() and report['convert']['returncode']==0:
            report['output_dxf_sha256']=sha(converted)
            try:
                a,meta_a=dxf_inventory(original);b,meta_b=dxf_inventory(converted)
                report['independent_ezdxf_original']=meta_a;report['independent_ezdxf_converted']=meta_b
                report['changed_synthetic_facts']={k:{'original_only':list((a[k]-b[k]).elements()),'converted_only':list((b[k]-a[k]).elements())} for k in a if a[k]!=b[k]}
                report['structure_comparison']={k:{'original':sum(a[k].values()),'converted':sum(b[k].values()),'exact_sampled_facts':a[k]==b[k],'missing':sum((a[k]-b[k]).values()),'added_or_changed':sum((b[k]-a[k]).values())} for k in a}
            except Exception as error:report['independent_ezdxf_failure_type']=type(error).__name__
        if decoded.exists() and report['decode_json']['returncode']==0:
            data=json.loads(decoded.read_text());objects=data.get('OBJECTS',[])
            report['same_library_dwg_decoded_types']=dict(Counter(str(o.get('entity',o.get('object','unknown'))) for o in objects))
            # Decoder and converter share LibreDWG; not an independent decoder.
        report.update(original_native_cad_visual_fidelity_verified=False,certified_cad_reopen_verified=False,independent_native_dwg_decoder=False,office_dwg_support_verified=False)
        print(json.dumps(report,ensure_ascii=False,indent=2,sort_keys=True))
    return 0
if __name__=='__main__':raise SystemExit(main())
