"""Generate or independently replay a small PRECOMPUTED synthetic partial draft.

Uses only already public mixed training IFC and neutral starter DXF originals.
No real/source upload, network, deployment, archive overwrite or live demo API.
"""
import argparse
import hashlib
import io
import json
import os
from pathlib import Path
import runpy
import sys
import zipfile

ROOT=Path(__file__).resolve().parents[1]
PUBLIC=ROOT/'frontend/public'
DEST=PUBLIC/'demo/assets/native'
SCHEMA='edivetra-static-native-witness/v1'
SOURCE_ZIP='examples/native-training/vistas-mixtas-fuentes.zip'
SOURCE='training-mixed.ifc'
TEMPLATE_ZIP='examples/neutral-stationery/edivetra-papeleria-neutra.zip'
TEMPLATE='edivetra-neutral-a3-block.dxf'
FILES=(SOURCE,TEMPLATE,'plan.json','receipt.json','partial-selected-draft.zip','P-A01.dxf','P-A01.pdf','P-A01.png')
CAP=2*1024*1024
# Exact reviewed static witness, not a promise that new writer output is byte-identical.
MANIFEST_PIN=(3699,"220ed45b2f8ee118eaeadcd4860ef30c362291efc9e131f1dea136a8ef61b65a")


def require(ok,msg):
    if not ok:raise ValueError(msg)


def sha(raw):return hashlib.sha256(raw).hexdigest()
def ident(raw):return {'bytes':len(raw),'sha256':sha(raw)}
def canonical(data):return (json.dumps(data,sort_keys=True,ensure_ascii=False,indent=2)+'\n').encode('utf-8')


def public_originals():
    """Rebind all raw originals to the already reviewed public ZIPs."""
    training=runpy.run_path(str(ROOT/'scripts/check_native_training_downloads.py'))
    starter=runpy.run_path(str(ROOT/'scripts/check_neutral_stationery_download.py'))
    a=(PUBLIC/SOURCE_ZIP).read_bytes();training['verify'](training['MIXED'],a)
    b=(PUBLIC/TEMPLATE_ZIP).read_bytes();starter['verify'](b)
    with zipfile.ZipFile(io.BytesIO(a)) as z:
        source=z.read(SOURCE);index=json.loads(z.read('SOURCE-INDEX.json'))
    with zipfile.ZipFile(io.BytesIO(b)) as z:
        template=z.read(TEMPLATE);entry=next(t for t in json.loads(z.read('manifest.json'))['templates'] if t['name']==TEMPLATE)
    require(index['source']=={'name':SOURCE,**ident(source)} and entry['sha256']==sha(template),'Public synthetic originals changed')
    return source,template,index,entry,{
        'source':{'file':SOURCE,'public_fixture_path':SOURCE_ZIP,'fixture_sha256':sha(a),'member':SOURCE,**ident(source)},
        'template':{'file':TEMPLATE,'public_fixture_path':TEMPLATE_ZIP,'fixture_sha256':sha(b),'member':TEMPLATE,**ident(template)},
    }


def inputs():
    sys.path[:0]=[str(ROOT/'backend'),str(ROOT/'scripts')]
    from app.core import large_selected_ifc_native as native,large_selected_ifc_views as views,office_titleblock as tb
    source,template,index,entry,provenance=public_originals()
    inventory=views.inventory(SOURCE,source);i=json.loads(inventory)
    # Actual authored mixed-source synthetic occurrences. Deliberately choose
    # a section through the wall, not through the low furnishing; the third
    # authored terminal remains unselected. No source classification inferred.
    view={'view_id':'AR','declared_role':'synthetic-selected-section','palette_role':'arquitectura','storey':index['storey'],
          'mode':'section','plane_z':1.2,'band_bottom':0,'band_top':3,
          'selected_occurrences':[{**x,'membership':'unique_direct_storey'} for x in [index['wall'],index['equipment'][0]]]}
    declaration=native.work.canonical({'schema':views.DECLARATION,'source':i['source'],'inventory_sha256':i['inventory_sha256'],
                     'frame_declaration':{'reference':'Synthetic declared SI training frame, no transform','confirm_project_si_coordinates_no_transform':True},'view':view})
    profile={'schema':'office-sheet-profile/v1','project_code':'SYN-DEMO','project_title':'Entrenamiento sintético','office':'Papelería neutra Edivetra','purpose':native.PARTIAL_SCOPE,
             'sheets':[{'level':'Nivel 1','discipline':'arquitectura','sheet_id':'P-A01','title':'Corte parcial de muro','revision':'R1','date':'2000-01-01','prepared_by':'Operador sintético'}]}
    vals={**{k:profile[k] for k in ('project_code','project_title','office','purpose')},**profile['sheets'][0],'scale':'1:50'}
    request={**entry['selection_candidate'],'confirm_blank_stationery':True,'confirm_paper_mm':True,
             'fields':[{**f,'value':vals[f['role']]} for f in entry['selection_candidate']['fields']]}
    preview=tb.preview(template,request);place={**entry['placement_candidate'],'confirm_reserved_area':True}
    # Test-only synthetic confirmation, never an authorization for an office
    # drawing. The recipe is reconstructed here, not served from the demo.
    recipe={'schema':native.RECIPE,'recipe_id':'SYN-STATIC-PARTIAL','source':i['source'],'inventory_raw':ident(inventory),'declaration_raw':ident(declaration),
            'native_template':{'name':TEMPLATE,**ident(template)},'paper':'A3','scale':50,'view_id':'AR','sheet_profile':profile,
            'native_titleblock':{'schema':'ifc-office-template/v1','request':request,'confirmation_sha256':preview['confirmation_sha256'],'placement':place}}
    return native,(SOURCE,source,inventory,declaration,template,native.work.canonical(recipe)),provenance


def render_pdf(pdf):
    import fitz
    with fitz.open(stream=pdf,filetype='pdf') as doc:
        require(len(doc)==1,'Synthetic witness must be one PDF page')
        page=doc[0];scale=1200/page.rect.width;pix=page.get_pixmap(matrix=fitz.Matrix(scale,scale),alpha=False)
        require(1199<=pix.width<=1201 and pix.height>0,'Unexpected full-sheet visualization size')
        return pix.tobytes('png'),pix.width,pix.height


def summarize(files,provenance):
    plan=json.loads(files['plan.json']);r=json.loads(files['receipt.json']);proof=plan['geometry_proof'];s,=plan['sheets']
    counts={k:proof['counts'][k] for k in ('selected','emitted','selected_omitted','unselected','segments')}
    require(counts=={'selected':2,'emitted':1,'selected_omitted':1,'unselected':1,'segments':8},'Unexpected selected synthetic witness counts')
    omitted,=[x for x in proof['selected'] if x['result']=='omitted']
    require(omitted['reason']=='outside_declared_cut_or_band','Unexpected synthetic omission diagnostic')
    with zipfile.ZipFile(io.BytesIO(files['partial-selected-draft.zip'])) as z:
        require(set(z.namelist())=={'manifest.json','views/AR/P-A01.dxf','views/AR/P-A01.pdf'},'Unexpected synthetic archive inventory')
        require(z.read('views/AR/P-A01.dxf')==files['P-A01.dxf'] and z.read('views/AR/P-A01.pdf')==files['P-A01.pdf'],'Static pair differs from actual archive')
        m=json.loads(z.read('manifest.json'));require(r['manifest_sha256']==sha(z.read('manifest.json')) and m['professional_approval'] is False,'Archive manifest identity/scope differs')
    require(r['archive']==ident(files['partial-selected-draft.zip']) and r['plan_raw']==ident(files['plan.json']) and r['source']['sha256']==provenance['source']['sha256'] and r['native_template']['sha256']==provenance['template']['sha256'],'Exact receipt binding differs')
    true_flags=('source_plan_reproduced','source_tagged_endpoints_rechecked','native_artifacts_semantically_rechecked')
    false_flags=('professional_approval','design_inferred','alignment_verified','submission_performed','legacy_reissue_compatible','archive_bytes_reproduced','authorship_authenticated')
    require(all(r[k] is True for k in true_flags) and all(r[k] is False for k in false_flags),'Native receipt does not attest bounded independent replay')
    require(r['counts']=={'verified_sheets':1,'verified_artifacts':2,'source_tagged_segments':8},'Unexpected verification counts')
    # PNG dimensions are part of the static witness, not a new native artifact.
    png=files['P-A01.png'];require(png[:8]==b'\x89PNG\r\n\x1a\n' and png[12:16]==b'IHDR','Invalid visualization')
    width,height=int.from_bytes(png[16:20],'big'),int.from_bytes(png[20:24],'big')
    return {'schema':SCHEMA,'kind':'precomputed_synthetic_partial_native','precomputed':True,'synthetic':True,'live_execution':False,'professional_approval':False,
            **provenance,'scope':r['partial_scope'],'source_size_class':'small_synthetic_not_large_performance_test',
            'view_id':s['view_id'],'declared_role':proof['view']['declared_role'],'palette_role':s['palette_role'],'sheet_id':s['sheet_metadata']['sheet_id'],'paper':plan['paper'],'scale':plan['scale'],
            'counts':counts,'omission_reason':omitted['reason'],'verification':{k:r[k] for k in (*true_flags,*false_flags)},
            'visualization':{'file':'P-A01.png','derived_from':'P-A01.pdf','pdf_sha256':sha(files['P-A01.pdf']),'width_px':width,'height_px':height,'full_page':True,'native_artifact':False},
            'files':{name:ident(raw) for name,raw in sorted(files.items())},
            'limitations':['Precomputed actual synthetic native draft, not execution of a browser request or a real site. Small original IFC; no claim of large-model capacity.',
                           'Selected source occurrences only, with explicit omission and unselected count. No whole-level/model/design verification, alignment, quantities, BOM or engineering approval.',
                           'Verified artifact and exact received-only receipt; raster is full-page visualization only, not added native proof or CAD plotting equivalence.']}


def generate():
    native,args,provenance=inputs();plan=native.plan(*args);p=json.loads(plan);require(p['status']=='ready_for_exact_selected_native_confirmation','Synthetic native plan blocked')
    archive,receipt=native.execute_with_receipt(*args,plan,p['confirmation_sha256'])
    require(native.verify(*args,plan,p['confirmation_sha256'],archive)==receipt,'Independent exact receipt replay differs')
    with zipfile.ZipFile(io.BytesIO(archive)) as z:
        dxf=z.read('views/AR/P-A01.dxf');pdf=z.read('views/AR/P-A01.pdf')
    png,_,_=render_pdf(pdf)
    files={SOURCE:args[1],TEMPLATE:args[4],'plan.json':plan,'receipt.json':receipt,'partial-selected-draft.zip':archive,'P-A01.dxf':dxf,'P-A01.pdf':pdf,'P-A01.png':png}
    files['manifest.json']=canonical(summarize(files,provenance));require(sum(map(len,files.values()))<CAP,'Static witness cap exceeded');return files


def read(directory):
    require(directory.is_dir() and not directory.is_symlink() and {p.name for p in directory.iterdir()}==set(FILES)|{'manifest.json'},'Unexpected static witness folder inventory')
    files={};total=0
    for n in (*FILES,'manifest.json'):
        p=directory/n;require(p.is_file() and not p.is_symlink() and 0<p.stat().st_size<=CAP,'Invalid witness file');raw=p.read_bytes();total+=len(raw);require(total<CAP,'Static witness cap exceeded');files[n]=raw
    return files


def check(directory,*,replay=False,pinned=True):
    data=read(directory);manifest=data.pop('manifest.json');source,template,index,_,provenance=public_originals()
    if pinned:require((len(manifest),sha(manifest))==MANIFEST_PIN,"Static witness differs from exact reviewed manifest pin")
    require(data[SOURCE]==source and data[TEMPLATE]==template,'Static copied originals changed')
    require(manifest==canonical(summarize(data,provenance)),'Static witness manifest or bytes differ')
    if replay:
        native,args,_=inputs();plan=data['plan.json'];p=json.loads(plan)
        require(native.plan(*args)==plan,'Original synthetic declaration/plan changed')
        require(native.verify(*args,plan,p['confirmation_sha256'],data['partial-selected-draft.zip'])==data['receipt.json'],'Independent exact native receipt replay differs')
        png,_,_=render_pdf(data['P-A01.pdf']);require(png==data['P-A01.png'],'PDF visualization differs')
        import ezdxf,fitz
        dxf=ezdxf.read(io.StringIO(data['P-A01.dxf'].decode()));lines=list(dxf.modelspace().query('LINE'))
        require(len(lines)==8 and len(dxf.modelspace())==8 and all(e.dxf.layer=='arquitectura_IFCWALL' and [t.value for t in e.get_xdata('ARQUITECT')]==[sha(source),index['wall']['guid'],index['wall']['step_id']] for e in lines),'Independent editable DXF source identities differ')
        ins,=dxf.layouts.get('LAMINA').query('INSERT');attrs={a.dxf.tag:a.dxf.text for a in ins.attribs}
        require(len(attrs)==12 and attrs['PURPOSE']==native.PARTIAL_SCOPE and attrs['SHEET_ID']=='P-A01' and attrs['SCALE']=='1:50','Independent editable title/partial scope differs')
        with fitz.open(stream=data['P-A01.pdf'],filetype='pdf') as doc:
            page=doc[0];text=page.get_text();require(all(t in text for t in (native.PARTIAL_SCOPE,'P-A01','BORRADOR DOCUMENTAL','1:50')) and abs(page.rect.width-420*72/25.4)<.01 and abs(page.rect.height-297*72/25.4)<.01,'Independent PDF text/physical sheet differs')
    return {'manifest':ident(manifest),'files':{n:ident(b) for n,b in data.items()},'replayed':replay}


def main():
    p=argparse.ArgumentParser(description=__doc__);group=p.add_mutually_exclusive_group(required=True);group.add_argument('--generate',type=Path,help='Create a new private folder of precomputed synthetic outputs');group.add_argument('--check-static',action='store_true');group.add_argument('--check-replay',action='store_true');a=p.parse_args()
    if a.generate:
        # Exclusive output directory, no overwrite. All bytes produced and
        # independently verified before output publication to the new folder.
        files=generate();os.mkdir(a.generate,0o700)
        for name,raw in files.items():
            fd=os.open(a.generate/name,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
            with os.fdopen(fd,'wb') as f:f.write(raw)
        print(json.dumps(check(a.generate,pinned=False),indent=2));return
    print(json.dumps(check(DEST,replay=a.check_replay),indent=2))


if __name__=='__main__':main()
