# Oficina de prueba: versión 1 vigente y la ventana del estar por aprobar. Imprime la clave de la socia.
import sys
from pathlib import Path
from datetime import date
repo,folder=Path(sys.argv[1]),Path(sys.argv[2])
sys.path.insert(0,str(repo/'scripts'))
import generate_recorrido as g, ifcopenshell
so,sc,mv=g.shared_office,g.shared_client,g.model_versions
clock={'now':''}; so.now=sc.now=lambda:clock['now']+'+00:00'; so.today=sc.today=lambda:date.fromisoformat(clock['now'][:10])
folder.mkdir(parents=True,exist_ok=True); folder.chmod(0o700)
o=sc.ProjectOffice(str(folder)); clock['now']='2026-11-02T13:00:00'
key=o.create('Estudio Norte','Sofía Rojas','socio'); sofia=o.who(key); ana=o.who(o.join(o.invite(sofia,'Ana Díaz','arquitecto')))
p=o.create_project(sofia,{'name':'Casa Los Robles','stage':'Proyecto de ejecución','lead':ana['id'],'due_title':'Entrega a la constructora','due_date':'2027-01-15'})
m=ifcopenshell.file.from_string(g.HOUSE.read_text()); g.clear_doors(m)
for a,b in g.NAMES.items(): g.named(m,a).Name=b
t=lambda:m.to_string().encode()
def draw():
    while j:=o.undrawn(): o.drawn(j[0],j[1],mv.sheets(j[2]))
o.approve(sofia,o.propose(ana,p,0,'Modelo inicial','Anteproyecto aceptado por el mandante.',t()),0,{},''); draw()
g.wider_window(m); clock['now']='2026-11-09T14:20:00'
o.propose(ana,p,1,'Ventana del estar hasta la esquina','Quiere ver el jardín completo desde el comedor.',t(),'Mandante',1_850_000,6); draw()
print(key); print(p)
