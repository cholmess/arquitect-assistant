"""Independent compatibility QA of actual archived pre-v2 synthetic artifacts."""
import argparse,collections,copy,io,json,sys,zipfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'backend'))
import ezdxf,fitz
from app.core import native_reissue as nr,contract_full_reissue as full
from app.core.native_pdf_vectors import V2,LEGACY
from app.core.cad_revision import sha
from app.core.plan_compiler import PDF_COLORS
PT=72/25.4

def check_vectors(dxf,pdf):
    d=ezdxf.read(io.StringIO(dxf.decode()));layout=d.layouts.get('LAMINA');vp=[v for v in layout.query('VIEWPORT') if v.dxf.id>1][0]
    center=vp.dxf.center;view=vp.dxf.view_center_point;factor=vp.dxf.height*PT/vp.dxf.view_height
    def project(v):return (center.x*PT+(v.x-view.x)*factor,(297-center.y)*PT-(v.y-view.y)*factor)
    left=(center.x-vp.dxf.width/2)*PT;right=(center.x+vp.dxf.width/2)*PT;top=(297-center.y-vp.dxf.height/2)*PT;bottom=(297-center.y+vp.dxf.height/2)*PT
    expected=collections.defaultdict(list);actual=collections.defaultdict(list)
    for e in d.modelspace().query('LINE'):
        disc=next(n for n in PDF_COLORS if e.dxf.layer.startswith(n+'_'));expected[disc].append((project(e.dxf.start),project(e.dxf.end)))
    with fitz.open(stream=pdf,filetype='pdf') as doc:
        page=doc[0];assert abs(page.rect.width-420*PT)<.05 and abs(page.rect.height-297*PT)<.05
        for path in page.get_drawings():
            r=path['rect'];tol=.002
            if r.x1<left-tol or r.x0>right+tol or r.y1<top-tol or r.y0>bottom+tol:continue
            assert r.x0>=left-tol and r.x1<=right+tol and r.y0>=top-tol and r.y1<=bottom+tol
            c=path['color'];disc=next(n for n,rgb in PDF_COLORS.items() if c and max(abs(a-b) for a,b in zip(c,rgb))<.001)
            for item in path['items']:
                if item[0]=='l':actual[disc].append((tuple(item[1]),tuple(item[2])))
                elif item[0]=='re':
                    q=item[1];points=[q.tl,q.tr,q.br,q.bl];actual[disc].extend((tuple(a),tuple(b)) for a,b in zip(points,points[1:]+points[:1]))
                else:raise AssertionError('Unexpected model command')
    assert set(actual)==set(expected);maxerr=0;count=0
    # Independent O(n^2) matching sufficient for small synthetic fixture.
    for disc,lines in expected.items():
        rem=list(actual[disc]);assert len(lines)==len(rem)
        for a,b in lines:
            def dist(item):
                c,d=item;return min(max(abs(x-y) for x,y in zip((*a,*b),(*c,*d))),max(abs(x-y) for x,y in zip((*a,*b),(*d,*c))))
            i=min(range(len(rem)),key=lambda i:dist(rem[i]));err=dist(rem.pop(i));assert err<=.002;maxerr=max(maxerr,err);count+=1
        assert not rem
    return {'lines':count,'max_endpoint_error_pt':maxerr}

def changed(config,disc,revision):
    c=copy.deepcopy(config);next(r for r in c['sheet_profile']['sheets'] if r['discipline']==disc)['revision']=revision;return c

def tamper_manifest(raw,edit):
    with zipfile.ZipFile(io.BytesIO(raw)) as z:parts={n:z.read(n) for n in z.namelist()}
    m=json.loads(parts['manifest.json']);edit(m);parts['manifest.json']=json.dumps(m).encode();out=io.BytesIO()
    with zipfile.ZipFile(out,'w',zipfile.ZIP_DEFLATED) as z:
        for n,b in parts.items():z.writestr(n,b)
    return out.getvalue()

def refuses(raw):
    try:nr.inspect_package(raw)
    except ValueError:return
    raise AssertionError('Contradictory policy accepted')

def main(p):
    prior=(p/'native-prior.zip').read_bytes();t=(p/'template.dxf').read_bytes();cfg=json.loads((p/'native-config.json').read_bytes());files=[(n,(p/n).read_bytes()) for n in cfg['disciplines']];before=nr.inspect_package(prior)
    assert 'native_pdf_emission_policy' not in before['manifest'] and all('native_pdf_emission' not in s for s in before['sheets'].values())
    if (p/'native-legacy-reissue.zip').is_file():
        historical=nr.inspect_package((p/'native-legacy-reissue.zip').read_bytes());assert 'native_pdf_review_policy' not in historical['manifest'] and all('native_pdf_emission' not in s for s in historical['sheets'].values())
        hist_cfg=historical['manifest']['config'];hist_review=nr.preview_reissue((p/'native-legacy-reissue.zip').read_bytes(),files,files,t,changed(hist_cfg,'arquitectura','R3'))
        assert all(a['before_native_pdf_endpoint_status']=='legacy_unverified' for a in hist_review['actions'])
    c2=changed(cfg,'alcantarillado','R2');r2=nr.preview_reissue(prior,files,files,t,c2);mixed=nr.export_reissue(prior,files,files,t,c2,r2['confirmation_sha256']);m=nr.inspect_package(mixed)
    a=('Nivel 1','arquitectura');b=('Nivel 1','alcantarillado')
    assert m['sheets'][a]['native_pdf_emission']=={'schema':LEGACY,'endpoint_multiset_rechecked':False}
    assert m['sheets'][a]['content_sha256']==before['sheets'][a]['content_sha256'] and all(m['files'][path]==before['files'][path] for path in before['sheets'][a]['files'])
    assert r2['native_pdf_review_policy']==m['manifest']['native_pdf_review_policy'] and next(a for a in r2['actions'] if a['discipline']=='arquitectura')['after_native_pdf_endpoint_status']=='legacy_copy_unverified'
    assert m['sheets'][b]['native_pdf_emission']['schema']==V2 and m['sheets'][b]['sheet_metadata']['revision']=='R2'
    c3=changed(c2,'arquitectura','R3');r3=nr.preview_reissue(mixed,files,files,t,c3);new=nr.export_reissue(mixed,files,files,t,c3,r3['confirmation_sha256']);n=nr.inspect_package(new)
    assert n['sheets'][b]['content_sha256']==m['sheets'][b]['content_sha256'] and all(n['files'][path]==m['files'][path] for path in m['sheets'][b]['files']) and n['sheets'][b]['artifact_origin']==m['sheets'][b]['artifact_origin']
    assert all(n['sheets'][sid]['native_pdf_emission']['schema']==V2 for sid in (a,b))
    results={sid[1]:check_vectors(n['files'][s['file_prefix']+'/'+sid[1]+'.dxf'],n['files'][s['file_prefix']+'/'+sid[1]+'.pdf']) for sid,s in n['sheets'].items()}
    def set_on_all(manifest,disc,edit):
        for s in [*manifest['sheets'],*(s for l in manifest['levels'] for s in l['sheets'])]:
            if s['discipline']==disc:edit(s)
    refuses(tamper_manifest(mixed,lambda m:m.update(native_pdf_emission_policy='unknown')))
    refuses(tamper_manifest(mixed,lambda m:m.pop('native_pdf_emission_policy')))
    refuses(tamper_manifest(mixed,lambda m:set_on_all(m,'alcantarillado',lambda s:s.update(native_pdf_emission={'schema':LEGACY,'endpoint_multiset_rechecked':False}))))
    refuses(tamper_manifest(new,lambda m:set_on_all(m,'arquitectura',lambda s:s['native_pdf_emission'].update(pixel_visibility_verified=True))))
    refuses(tamper_manifest(new,lambda m:set_on_all(m,'arquitectura',lambda s:s['native_pdf_emission'].update(line_occurrences=s['segments']+1))))
    old=(p/'contract-prior.zip').read_bytes();delta=(p/'contract-delta.zip').read_bytes();contract=json.loads((p/'contract-b.json').read_bytes());prev_full=(p/'contract-full.zip').read_bytes()
    review=full.preview(old,contract,delta,[]);assert review['can_export'];reissued=full.export(old,contract,delta,[],review['confirmation_sha256']);oldparts,oldcurrent,oldorigins,oldactive=full.inspect_prior(prev_full);newparts,newcurrent,neworigins,newactive=full.inspect_prior(reissued)
    assert oldcurrent==newcurrent==contract and oldorigins==neworigins and oldactive==newactive
    plans=lambda parts:{k:v for k,v in parts.items() if k.startswith('planos/')};assert plans(oldparts)==plans(newparts)
    assert len(oldactive)==20 and len(plans(oldparts))==40
    assert (p/'native-prior.zip').read_bytes()==prior and (p/'contract-full.zip').read_bytes()==prev_full
    print(json.dumps({'legacy_archive_sha256':sha(prior),'legacy_copied_exact':True,'mixed_to_v2_exact':True,'vectors':results,'contradictory_markers_rejected':5,'prior_contract_active_sheets':len(oldactive),'prior_contract_members_exact':len(plans(oldparts)),'contract_prior_archive_sha256':sha(old)},indent=2))
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('legacy_dir',type=Path);main(p.parse_args().legacy_dir)
