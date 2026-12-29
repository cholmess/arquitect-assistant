import io,json,copy,zipfile,fitz,ezdxf,pytest
from app.core.anchor_drafting import catalog,make_overlay
from app.api.plan_compiler import anchor_export
from app.core.anchor_revision import reconcile,reissue
from app.core.issue_assembly import preview,assemble,inspect
from app.core.sheet_profile import validate_profile,csv_register
from test_anchor_drafting import room_source,ruleset,LEVELS
from test_anchor_revision import translated
from app.core.cad_revision import sha

def profile():
    return {'schema':'office-sheet-profile/v1','project_code':'DEMO-01','project_title':'Edificio ejemplo','office':'Oficina de prueba','purpose':'Coordinacion',
            'sheets':[{'level':'N1','discipline':d,'sheet_id':code,'title':'Planta '+d,'revision':'A','date':'2026-12-29','prepared_by':'Equipo documental'} for d,code in [('arquitectura','A101'),('electricidad','E101')]]}

def test_explicit_profile_generates_title_block_and_revision_gate():
    blob=room_source();config={**LEVELS,'sheet_profile':profile()};c=catalog('a.ifc',blob,config);r=ruleset(c);p=make_overlay(c,r)
    old=anchor_export('a.ifc',blob,config,r,p['confirmation_sha256'],True)
    with zipfile.ZipFile(io.BytesIO(old)) as z:
        assert 'sheet-register.csv' in z.namelist()
        assert 'A101' in z.read('sheet-register.csv').decode('utf-8-sig')
        with fitz.open(stream=z.read('planos/electricidad.pdf'),filetype='pdf') as pdf: assert 'E101' in pdf[0].get_text() and 'REV A' in pdf[0].get_text()
        drawing=ezdxf.read(io.StringIO(z.read('planos/electricidad.dxf').decode()))
        assert any('E101' in t.dxf.text for t in drawing.layouts.get('LAMINA').query('TEXT'))
        recipe=json.loads(z.read('reissue-recipe.json'))
    new=translated(blob,.3)
    p=reconcile('a.ifc',blob,'b.ifc',new,recipe,config,'B')
    assert not p['can_export'] and p['sheet_revision_conflicts']
    updated=copy.deepcopy(config);changed={(s['level'],s['discipline']) for s in p['sheet_revision_conflicts']}
    for s in updated['sheet_profile']['sheets']:
        if (s['level'],s['discipline']) in changed:s['revision']='B'
    p=reconcile('a.ifc',blob,'b.ifc',new,recipe,updated,'B')
    assert p['can_export'] and not p['sheet_revision_conflicts']
    delta=reissue('a.ifc',blob,'b.ifc',new,recipe,updated,'B',p['confirmation_sha256'])
    a=preview(old,delta);full=assemble(old,delta,a['confirmation_sha256']);m=inspect(full)
    assert m['sheets'][('N1','electricidad')]['sheet_metadata']['revision']=='B'
    with zipfile.ZipFile(io.BytesIO(full)) as z:assert 'E101' in z.read('sheet-register.csv').decode('utf-8-sig')
    with pytest.raises(ValueError,match='retirar'):reconcile('a.ifc',blob,'b.ifc',new,recipe,LEVELS,'B')

def test_profile_rejects_duplicate_id_and_csv_formula():
    p=profile();p['sheets'][1]['sheet_id']='A101'
    with pytest.raises(ValueError,match='repetida'):validate_profile(p,{'N1'},{'arquitectura','electricidad'})
    meta=profile()['sheets'][0];meta.update(project_code='P',prepared_by='=1+1')
    register=csv_register([{'level':'N1','discipline':'arquitectura','sheet_metadata':meta,'files':{},'content_sha256':'hash'}])
    assert "'=1+1" in register.decode('utf-8-sig')
