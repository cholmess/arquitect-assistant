# Arma la oficina ficticia con el mismo generador del recorrido y la sirve con la fecha de esa historia.
# python serve_office.py REPO CARPETA   -> escribe CARPETA/claves.json y atiende en :8000
import sys,os,json,tempfile,shutil
from pathlib import Path
from datetime import date
repo,folder=Path(sys.argv[1]),Path(sys.argv[2])
sys.path.insert(0,str(repo/'scripts'))
import generate_recorrido as g
so,sc,sb=g.shared_office,g.shared_client,g.shared_builder
data=folder/'datos'
if not (folder/'claves.json').exists():
    shutil.rmtree(folder,ignore_errors=True); data.mkdir(parents=True); data.chmod(0o700)
    class Keep:
        def __init__(s,*a,**k):pass
        def __enter__(s):return str(data)
        def __exit__(s,*a):return False
    keys={}
    class Office(sb.SiteOffice):
        def _keep(self,key): keys[self.who(key)['name']]=key; return key
        def create(self,*a,**k): return self._keep(super().create(*a,**k))
        def join(self,*a,**k): return self._keep(super().join(*a,**k))
    was=(g.tempfile.TemporaryDirectory,sb.SiteOffice); g.tempfile.TemporaryDirectory=Keep; sb.SiteOffice=Office
    g.build(); g.tempfile.TemporaryDirectory,sb.SiteOffice=was
    o=sb.SiteOffice(str(data)); keys['proyecto']=o.state(o.who(keys['Sofía Rojas']))['projects'][0]['id']
    (folder/'claves.json').write_text(json.dumps(keys,ensure_ascii=False))
so.today=sc.today=sb.today=lambda:g.TODAY
so.now=sc.now=sb.now=lambda:f'{g.TODAY}T13:00:00+00:00'
os.environ['ARCHITECT_SHARED_OFFICE_DIR']=str(data); os.chdir(repo/'backend')
import uvicorn; uvicorn.run('main:app',port=8000,log_level='error')
