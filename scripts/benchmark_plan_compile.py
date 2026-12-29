"""Local-only public IFC drafting benchmark.

Simple-Scene: (C) buildingSMART International, CC BY 4.0.
https://github.com/buildingSMART/Sample-Test-Files/tree/main/IFC%204.0.2.1%20(IFC%204%20ADD2%20TC1)/Simple-Scene
Optional real redacted BSI (2020) Medical-Dental Test Files, CC BY 4.0:
https://github.com/buildingsmart-community/Community-Sample-Test-Files/tree/main/IFC%202.3.0.1%20(IFC%202x3)/Medical-Dental%20Clinic
Outputs are generated cut/projection drafts from the supplied models, not redistributed.
"""
import io,json,sys,time,zipfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'backend'))
from app.core.plan_compiler import compile_plans
import ezdxf,fitz

def run(folder,clinic=False):
    folder=Path(folder)
    if clinic:
        names={'Clinic_Architectural.ifc':'arquitectura','Clinic_Electrical.ifc':'electricidad'}
        levels=[{'level':'First Floor','section_z':1.2,'band_bottom':0,'band_top':4.57},{'level':'Second Floor','section_z':5.77,'band_bottom':4.57,'band_top':9.25}]
        scale,paper=200,'A2'
    else:
        names={'Building-Architecture.ifc':'arquitectura','Building-Hvac.ifc':'hvac','Building-Structural.ifc':'estructura'}
        levels=[{'level':'Ground Floor','section_z':1.2,'band_bottom':-.3,'band_top':3.5}]
        scale,paper=50,'A3'
    cfg={'levels':levels,'scale':scale,'paper':paper,'disciplines':names,'confirm_common_coordinates':True}
    t=time.perf_counter()
    archive=compile_plans([(n,(folder/n).read_bytes()) for n in names],cfg)
    with zipfile.ZipFile(io.BytesIO(archive)) as z:
        report=json.loads(z.read('manifest.json'))
        for sheet in report['sheets']:
            for path in sheet['files']:
                if path.endswith('.dxf'):
                    d=ezdxf.read(io.StringIO(z.read(path).decode()))
                    assert len(d.modelspace().query('LINE'))==sheet['segments']
                    assert len(d.modelspace().query('TEXT'))==2*sheet['room_labels']
                    assert all(e.has_xdata('ARQUITECT') for e in d.modelspace())
                else:
                    with fitz.open(stream=z.read(path),filetype='pdf') as p:
                        assert len(p)==1 and 'BORRADOR DOCUMENTAL' in p[0].get_text()
        print(json.dumps({'seconds':round(time.perf_counter()-t,3),'zip_bytes':len(archive),
              'sheets':[{'discipline':s['discipline'],'level':s['level'],'segments':s['segments'],'room_labels':s['room_labels']} for s in report['sheets']],
              'levels':[{'level':l['level'],'warnings':len(l['warnings']),
                         'sources':[{'file':m['file'],'input_elements':m['input_elements'],'included_elements':m['included_elements'],'segments':m['segments'],'input_rooms':m['input_rooms'],'room_labels':len(m['room_labels']),'room_omissions':len(m['room_omissions'])} for m in l['source_models']]} for l in report['levels']],
              'scope':'Read-only public models, generated DXF/PDF drafts; no expert fidelity, native DWG or labor-time validation.'},indent=2))
if __name__=='__main__':run(sys.argv[1],len(sys.argv)>2 and sys.argv[2]=='clinic')
