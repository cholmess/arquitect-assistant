# Láminas reales de la versión 1 y de la 2 (ventana del estar), con el motor de la aplicación.
import sys,io,json,zipfile
from pathlib import Path
repo,out=Path(sys.argv[1]),Path(sys.argv[2])
sys.path.insert(0,str(repo/'scripts'))
import generate_recorrido as g
import ifcopenshell
m=ifcopenshell.file.from_string(g.HOUSE.read_text()); g.clear_doors(m)
for a,b in g.NAMES.items(): g.named(m,a).Name=b
from app.core.specialty_set import compile_specialties
def pack(name):
    d=out/name; d.mkdir(parents=True,exist_ok=True); idx=[]
    for build in (g.compile_set,compile_specialties):
        z=zipfile.ZipFile(io.BytesIO(build('casa-los-robles.ifc',m.to_string().encode(),{'project':'Casa Los Robles (proyecto ficticio)','office':'Estudio Norte'})))
        man=json.loads(z.read('manifest.json'))
        for s in man['sheets']:
            idx.append([s['code'],s['title'],man['files'][s['preview']]])
            (d/f"{s['code']}.svg").write_bytes(z.read(s['preview']))
    (d/'index.json').write_text(json.dumps(idx,ensure_ascii=False)); return dict((a,c) for a,b,c in idx)
a=pack('v1'); g.wider_window(m); b=pack('v2')
print(len(a),[k for k in b if a[k]!=b[k]])
