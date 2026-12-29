import copy
import io
import json
import zipfile

import pytest

from app.core.cad_revision import sha
from app.core.plan_compiler import compile_plans
from app.core.native_reissue import inspect_package,preview_reissue,export_reissue
from test_native_ifc_compiler import fixture


def initial():
    files,cfg,template=fixture()
    package=compile_plans(files,cfg,native_template_blob=template)
    return package,files,cfg,template


def changed(cfg,rev='R2',disc='alcantarillado'):
    current=copy.deepcopy(cfg)
    next(s for s in current['sheet_profile']['sheets'] if s['discipline']==disc)['revision']=rev
    return current


def test_selective_native_reissue_and_second_generation():
    prior,files,cfg,template=initial()
    next_cfg=changed(cfg);r=preview_reissue(prior,files,files,template,next_cfg)
    actions={a['discipline']:a for a in r['actions']}
    assert {k:a['action'] for k,a in actions.items()}=={'arquitectura':'copied_unchanged','alcantarillado':'regenerated'}
    new=export_reissue(prior,files,files,template,next_cfg,r['confirmation_sha256'])
    a=inspect_package(prior);b=inspect_package(new)
    old_s=a['sheets'][('Nivel 1','arquitectura')];unchanged=b['sheets'][('Nivel 1','arquitectura')]
    assert old_s['files']==unchanged['files']
    assert all(a['files'][p]==b['files'][p] for p in old_s['files'])
    assert unchanged['artifact_origin']['reference_sha256']==sha(prior)
    regenerated=b['sheets'][('Nivel 1','alcantarillado')]
    assert regenerated['sheet_metadata']['revision']=='R2'
    assert regenerated['artifact_origin']['reference_sha256']==r['confirmation_sha256']
    assert regenerated['artifact_origin']['source_bindings']==a['source_bindings']
    # Repeat from already reissued package; original architecture source
    # is kept, and previous generated plumbing bytes remain unchanged.
    cfg3=changed(next_cfg,rev='R3',disc='arquitectura')
    r3=preview_reissue(new,files,files,template,cfg3)
    out=export_reissue(new,files,files,template,cfg3,r3['confirmation_sha256'])
    c=inspect_package(out);kept=c['sheets'][('Nivel 1','alcantarillado')]
    assert kept['artifact_origin']==regenerated['artifact_origin'] and kept['files']==regenerated['files']
    assert all(b['files'][p]==c['files'][p] for p in kept['files'])
    assert template not in c['files'].values()


def test_blocks_wrong_template_prior_models_changed_mapping_and_stale_confirmation():
    prior,files,cfg,template=initial();new=changed(cfg)
    with pytest.raises(ValueError,match='DXF fuente exacto'):preview_reissue(prior,files,files,template+b'\n',new)
    with pytest.raises(ValueError,match='IFC anteriores exactos'):preview_reissue(prior,[(files[0][0],files[0][1]+b'\n'),files[1]],files,template,new)
    altered=copy.deepcopy(new);altered['native_titleblock']['placement']['viewport_rect_mm']=[20,60,405,250]
    with pytest.raises(ValueError,match='cambiar plantilla'):preview_reissue(prior,files,files,template,altered)
    with pytest.raises(ValueError,match='Confirma'):export_reissue(prior,files,files,template,new,'0'*64)


def test_changed_content_requires_per_sheet_revision_and_identity_stable():
    prior,files,cfg,template=initial()
    new=copy.deepcopy(cfg);new['sheet_profile']['sheets'][0]['title']='Changed title'
    with pytest.raises(ValueError,match='Actualiza explícitamente la revisión'):preview_reissue(prior,files,files,template,new)
    new=changed(cfg);new['sheet_profile']['sheets'][0]['sheet_id']='NEW1'
    with pytest.raises(ValueError,match='reasignar el código'):preview_reissue(prior,files,files,template,new)


def mutate_zip(prior,fn):
    with zipfile.ZipFile(io.BytesIO(prior)) as z:fs={n:z.read(n) for n in z.namelist()}
    fn(fs)
    out=io.BytesIO()
    with zipfile.ZipFile(out,'w',zipfile.ZIP_DEFLATED) as z:
        for n,b in fs.items():z.writestr(n,b)
    return out.getvalue()


def test_tampered_hash_and_unexpected_archive_path_fail():
    prior,files,cfg,template=initial()
    bad=mutate_zip(prior,lambda fs:fs.__setitem__('planos/arquitectura.dxf',b'alt'))
    with pytest.raises(ValueError,match='hash alterado'):inspect_package(bad)
    bad=mutate_zip(prior,lambda fs:fs.__setitem__('../template.dxf',template))
    with pytest.raises(ValueError,match='Solo emisión'):inspect_package(bad)


def test_retirement_requires_explicit_confirmed_review():
    prior,files,cfg,template=initial()
    new=copy.deepcopy(cfg);new['disciplines']={'arq.ifc':'arquitectura'}
    new['sheet_profile']['sheets']=[s for s in new['sheet_profile']['sheets'] if s['discipline']=='arquitectura']
    # Model extent was identical; architecture can remain unchanged or require
    # revision if source changes alter the common envelope. This fixture fits.
    r=preview_reissue(prior,files,files[:1],template,new)
    retired=[a for a in r['actions'] if a['action']=='retired_review_required']
    assert len(retired)==1 and retired[0]['sheet_id']=='S01'
    out=export_reissue(prior,files,files[:1],template,new,r['confirmation_sha256'])
    assert ('Nivel 1','alcantarillado') not in inspect_package(out)['sheets']


@pytest.mark.asyncio
async def test_native_reissue_api_preview_and_export():
    import httpx
    from main import app
    prior,files,cfg,template=initial();new=changed(cfg)
    multipart=[('previous',('prior.zip',prior)),('native_template',('template.dxf',template))]
    multipart += [(label,(n,b)) for label in ('old_files','new_files') for n,b in files]
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url='http://test') as client:
        inspect=await client.post('/api/v1/plan-compiler/native-reissue/inspect',files=[multipart[0]])
        assert inspect.status_code==200 and inspect.json()['package_sha256']==sha(prior)
        review=await client.post('/api/v1/plan-compiler/native-reissue/preview',files=multipart,data={'manifest':json.dumps(new)})
        assert review.status_code==200,review.text
        result=await client.post('/api/v1/plan-compiler/native-reissue/export',files=multipart,data={'manifest':json.dumps(new),'confirmed_sha256':review.json()['confirmation_sha256']})
        assert result.status_code==200,result.text
        assert inspect_package(result.content)['manifest']['config']==new


def test_prior_attribute_tamper_even_with_updated_self_declared_file_hash_fails():
    import ezdxf
    prior,files,cfg,template=initial()
    def edit(fs):
        path='planos/arquitectura.dxf'
        doc=ezdxf.read(io.StringIO(fs[path].decode()))
        i=doc.layouts.get('LAMINA').query('INSERT')[0]
        i.attribs[0].dxf.text='OTHER'
        stream=io.StringIO();doc.write(stream);fs[path]=stream.getvalue().encode(doc.output_encoding)
        manifest=json.loads(fs['manifest.json'])
        for sheet in [*manifest['sheets'],*manifest['levels'][0]['sheets']]:
            if sheet['discipline']=='arquitectura':
                sheet['files'][path]=sha(fs[path]);sheet['native_titleblock']['output_sha256']=sha(fs[path])
        fs['manifest.json']=json.dumps(manifest).encode()
    bad=mutate_zip(prior,edit)
    inspect_package(bad) # hashes internally consistent; worker must still reject
    with pytest.raises(ValueError,match='campos editables|atributos|Campos|posición'):
        preview_reissue(bad,files,files,template,changed(cfg))


def test_prior_modelspace_line_tampered_with_updated_hash_fails_independent_evidence():
    import ezdxf
    prior,files,cfg,template=initial()
    def edit(fs):
        path='planos/arquitectura.dxf'
        doc=ezdxf.read(io.StringIO(fs[path].decode()))
        line=doc.modelspace().query('LINE')[0]
        line.dxf.end=line.dxf.end+(0.01,0,0)
        stream=io.StringIO();doc.write(stream);fs[path]=stream.getvalue().encode(doc.output_encoding)
        manifest=json.loads(fs['manifest.json'])
        for sheet in [*manifest['sheets'],*manifest['levels'][0]['sheets']]:
            if sheet['discipline']=='arquitectura':
                sheet['files'][path]=sha(fs[path]);sheet['native_titleblock']['output_sha256']=sha(fs[path])
        fs['manifest.json']=json.dumps(manifest).encode()
    bad=mutate_zip(prior,edit)
    inspect_package(bad)
    with pytest.raises(ValueError,match='Geometría o etiquetas de modelo IFC previo'):
        preview_reissue(bad,files,files,template,changed(cfg))
