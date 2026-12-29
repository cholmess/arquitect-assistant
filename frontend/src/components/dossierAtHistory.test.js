import {createDossier,editProject,editItem,editable,addDiscipline,addItem,archiveItem,evidenceMetadata,attachEvidence,transition,setProjectArchived,validateDossier,dossierAtHistory,exportEnvelope} from './dossierModel';
import {createHash} from 'crypto';
import {TextEncoder as NodeTextEncoder} from 'util';
beforeAll(()=>{
 Object.defineProperty(globalThis,'TextEncoder',{configurable:true,value:NodeTextEncoder});
 Object.defineProperty(globalThis,'crypto',{configurable:true,value:{subtle:{digest:async(_,bytes)=>Uint8Array.from(createHash('sha256').update(Buffer.from(bytes)).digest()).buffer}}});
});
const fields=(i,m={})=>({...Object.fromEntries(editable.map(k=>[k,i[k]])),...m});
test('every historical prefix exactly reproduces all state transitions and v1 hash',async()=>{
 let d=createDossier({id:'historic',name:'Inicio'},'Ana');const history=[d];const next=v=>{d=v;history.push(v);};
 next(editProject(d,{name:'Nuevo',code:'A',owner:'Ana',dueDate:'2027-02-01'},'Ana','Cambio de alcance'));
 next(addDiscipline(d,'electricity','Ana'));
 next(editItem(d,'electricity-plans',fields(d.items.find(i=>i.id==='electricity-plans'),{owner:'Ana',revision:'R1'}),'Ana','Asignación'));
 next(transition(d,'electricity-plans','applicable','Ana','Confirmado'));
 next(attachEvidence(d,'electricity-plans',await evidenceMetadata(new File(['plano'],'plano.dxf'),'R1'),'Ana'));
 next(transition(d,'electricity-plans','reviewed','Ana','Cotejado'));
 next(transition(d,'electricity-plans','submitted','Ana','Transmittal'));
 next(addItem(d,fields(d.items[0],{title:'Personalizado'}),'Ana'));
 next(archiveItem(d,d.items.at(-1).id,'Ana','Fuera del alcance'));
 next(setProjectArchived(d,true,'Ana','Archivo'));
 next(setProjectArchived(d,false,'Ana','Restaurado'));
 for(const old of history){
  const rebuilt=dossierAtHistory(d,old.history.length);
  expect(rebuilt).toEqual(old);expect(validateDossier(rebuilt)).toEqual(old);expect((await exportEnvelope(rebuilt)).sha256).toBe((await exportEnvelope(old)).sha256);
  expect(Object.isFrozen(rebuilt)).toBe(true);expect(Object.isFrozen(rebuilt.items[0])).toBe(true);expect(rebuilt.history[0]).not.toBe(d.history[0]);
 }
 expect(()=>dossierAtHistory(d,0)).toThrow();expect(()=>dossierAtHistory(d,d.history.length+1)).toThrow();
 const corrupted={...d,items:d.items.map((i,n)=>n===0?{...i,title:'Forjado'}:i)};
 expect(()=>dossierAtHistory(corrupted,1)).toThrow(/Historial/);
});

test('new retail route creation stays only in created history and replays exact legacy/new shapes',async()=>{
 const routeConfirmation={confirmed:true,professional:'Arquitecta declarada',reference:'Acta ñ y alcance'};
 const initial=createDossier({id:'retail-history',template:'cl_retail_exempt_5121',routeConfirmation},'Registrador');
 const current=editProject(initial,{name:'Retail modificado',code:'R02',owner:'Arquitecta declarada',dueDate:'2027-01-20'},'Registrador','Ajuste');
 const historic=dossierAtHistory(current,1);
 expect(historic).toEqual(initial);expect(historic.history[0].details.data.routeConfirmation).toEqual(routeConfirmation);
 expect(historic.project).not.toHaveProperty('routeConfirmation');
 expect((await exportEnvelope(historic)).sha256).toBe((await exportEnvelope(initial)).sha256);
 const bad=JSON.parse(JSON.stringify(current));bad.history[0].details.data.routeConfirmation.confirmed=false;
 expect(()=>dossierAtHistory(bad,1)).toThrow();
});
