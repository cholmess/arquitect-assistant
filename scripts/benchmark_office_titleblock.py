"""Independent licensed, synthetic complete-sheet holdout.

Source: African-River-Corridors/drawing-format-standard (Apache-2.0)
https://github.com/African-River-Corridors/drawing-format-standard/blob/main/drawings/example/simple-section/out/EXA-CIV-SEC-001.dxf
Supplied path required; never downloads, rewrites or redistributes the specimen.
The picked handles are manual, explicit and frozen for this fixture.
"""
import io,json,sys,time,zipfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'backend'))
from app.core.office_titleblock import catalog,flat_catalog,preview,export
from app.core.cad_revision import sha
from app.core.cad_base import read_document

def benchmark(path):
    blob=Path(path).read_bytes()
    digest=sha(blob)
    assert digest=='c9e2e22a73130b30cdab0b2e8b79176fdb2a566f5429f909554540eed2bc0861'
    request={'schema':'office-native-titleblock-flat/v1','source_sha256':digest,'layout':'SHEET',
        'geometry_handles':['BD','BE','BF','C0','C1','C2','C3','C4','C5','C6','C7','C8','C9','CA','CB','CC','CD'],
        'static_text_handles':['CE','D8','DA','E0','E4','D4'],
        'fields':[{'source_handle':h,'tag':tag,'role':role,'value':value}
            for h,tag,role,value in [('CF','TITLE','title','Borrador de prueba'),('D9','SHEET','sheet_id','PRUEBA-001'),
                ('DB','REV','revision','B'),('E1','DATE','date','2026-12-29'),('E5','SCALE','scale','1:20'),
                ('D5','PREP','prepared_by','Equipo documental')]],
        'confirm_blank_stationery':True,'confirm_paper_mm':True,
        'confirm_standard_font_substitution':True,'confirm_discard_xdata':True}
    t=time.perf_counter();c=catalog(blob);f=flat_catalog(blob,'SHEET','TITLEBLOCK');catalog_s=time.perf_counter()-t
    t=time.perf_counter();p=preview(blob,request);preview_s=time.perf_counter()-t
    t=time.perf_counter();out=export(blob,request,p['confirmation_sha256']);export_s=time.perf_counter()-t
    with zipfile.ZipFile(io.BytesIO(out)) as z:
        d=read_document(z.read('vineta-nativa.dxf'))
        ins=list(d.layouts.get('VIÑETA').query('INSERT'))[0]
        assert len(d.modelspace())==0
        assert {a.dxf.tag:a.dxf.text for a in ins.attribs}=={f['tag']:f['value'] for f in request['fields']}
        review=json.loads(z.read('vineta-revision.json'))
    print(json.dumps({'source_bytes':len(blob),'source_paper_entities':len(read_document(blob).layouts.get('SHEET')),
        'paper_insert_candidates':len(c['candidates']),'titleblock_layer_candidates':len(f['entities']),
        'selected_geometry':p['selected_geometry'],'selected_labels':p['selected_labels'],'editable_fields':p['selected_fields'],
        'font_substitutions_confirmed':p['template']['font_substitutions'],'source_xdata_discarded_confirmed':p['template']['discarded_entity_xdata'],
        'unselected_paper_entities_omitted':p['template']['unselected_layout_entities'],
        'verified_native_entities':review['verification']['native_entities'],
        'catalog_seconds':round(catalog_s,3),'preview_seconds':round(preview_s,3),'export_seconds':round(export_s,3),
        'scope':'Independent Apache-licensed synthetic drawing, explicitly selected subset, no office/plot/human productivity evidence.'},indent=2))
if __name__=='__main__':benchmark(sys.argv[1])
