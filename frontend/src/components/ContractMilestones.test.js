import React from 'react';
import {fireEvent,render,screen,waitFor} from '@testing-library/react';
import {createHash} from 'crypto';
import {TextEncoder as NodeTextEncoder} from 'util';
import ContractMilestones from './ContractMilestones';
import {createMilestoneRegister,addMilestone,appendMilestoneEvent} from './contractMilestoneModel';
import {createDossier,editItem,editable,attachEvidence,transition} from './dossierModel';

vi.setConfig({testTimeout:20000});
beforeAll(()=>{
 Object.defineProperty(globalThis,'TextEncoder',{configurable:true,value:NodeTextEncoder});
 Object.defineProperty(globalThis,'crypto',{configurable:true,value:{subtle:{digest:async(_,bytes)=>Uint8Array.from(createHash('sha256').update(Buffer.from(bytes)).digest()).buffer}}});
});
const fields=(d,id,patch)=>({...Object.fromEntries(editable.map(k=>[k,d.items.find(i=>i.id===id)[k]])),...patch});
function fixture(){
 let d=createDossier({id:'demo',name:'Tienda'},'PM');
 d=editItem(d,'register',fields(d,'register',{owner:'PM',revision:'A'}),'PM','Asignación');
 d=attachEvidence(d,'register',{name:'registro.csv',sha256:'a'.repeat(64),bytes:1,mime:'text/csv',revision:'A',at:'2026-12-29T10:00:00.000Z'},'PM');
 d=transition(d,'register','reviewed','PM','Revisión documental');
 return transition(d,'register','submitted','PM','Transmittal');
}
const fill=(label,value)=>fireEvent.change(screen.getByLabelText(label),{target:{value}});
function select(label,option){fireEvent.mouseDown(screen.getByRole('combobox',{name:label}));fireEvent.click(screen.getByRole('option',{name:option}));}
function confirm(){fireEvent.click(screen.getByRole('checkbox',{name:/Declaro esta etapa/}));fireEvent.click(screen.getByRole('button',{name:'Registrar declaración del hito'}));}

test('explicit contractual scope, staged declarations, receipt hash and stale version remain visible',async()=>{
 let d=fixture();
 URL.createObjectURL=jest.fn(()=> 'blob:demo');URL.revokeObjectURL=jest.fn();jest.spyOn(HTMLAnchorElement.prototype,'click').mockImplementation(()=>{});
 const {rerender}=render(<ContractMilestones dossier={d} asOf="2026-12-29"/>);
 expect(screen.getByRole('button',{name:'Crear hito con alcance y versiones'}).disabled).toBe(true);
 fill('Nombre del hito','Hito 1');fill('Fecha contractual declarada','2026-12-30');fill('Referencia contractual explícita','Contrato 01');fill('Responsable que define el hito','PM');fill('Justificación del alcance del hito','Registro exigido');
 fireEvent.click(screen.getByRole('checkbox',{name:/Registro de documentos y láminas/}));
 fireEvent.click(screen.getByRole('button',{name:'Crear hito con alcance y versiones'}));
 await screen.findByText('Hito 1 · detalle');
 fill('Responsable que declara','PM');fill('Nota de declaración del hito','Preparado');confirm();
 await screen.findByText(/#1 · Registro de preparación documental/);
 select('Etapa del hito','Presentación del hito');fill('Nota de declaración del hito','Envío');fill('Fecha declarada de presentación o respuesta','2026-12-29');fill('Mandante / destinatario declarado','Mandante');fill('Referencia de transmittal o acta','Transmittal 1');confirm();
 await screen.findByText(/#2 · Presentación del hito/);
 select('Etapa del hito','Decisión externa declarada');fill('Nota de declaración del hito','Respuesta recibida');fill('Fecha declarada de presentación o respuesta','2026-12-30');fill('Mandante / destinatario declarado','Mandante');fill('Referencia de transmittal o acta','Acta 1');
 select('Resultado externo declarado','Aceptado según recibo declarado');
 fireEvent.click(screen.getByRole('checkbox',{name:/Declaro esta etapa/}));
 expect(screen.getByRole('button',{name:'Registrar declaración del hito'}).disabled).toBe(true);
 fill('O SHA-256 de recibo declarado','b'.repeat(64));confirm();
 await screen.findByText(/#3 · Decisión externa declarada/);
 expect(screen.getByText('Aceptación externa declarada vigente')).toBeTruthy();
 fireEvent.click(screen.getByRole('button',{name:'Descargar informe de hitos HTML imprimible'}));
 fireEvent.click(screen.getByRole('button',{name:'Exportar registro de hitos JSON'}));
 await waitFor(()=>expect(URL.createObjectURL).toHaveBeenCalledTimes(2));
 d=editItem(d,'register',fields(d,'register',{revision:'B'}),'PM','Nueva revisión');
 rerender(<ContractMilestones dossier={d} asOf="2026-12-29"/>);
 await screen.findByText(/Referencias anteriores desactualizadas/);
 expect(screen.queryByText('Aceptación externa declarada vigente')).toBeNull();
 expect(screen.getByText(/#3 · Decisión externa declarada/)).toBeTruthy();
});
test('portable prior declaration without session witness displays historical reference and blocks next stage',async()=>{
 const d=fixture(),at=new Date().toISOString(),actor='PM';
 let register=await addMilestone(createMilestoneRegister(d),d,{id:'old',name:'Legado',dueDate:'2027-01-15',contractRef:'Contrato',itemIds:['register'],actor,recordedAt:at,note:'Alcance'});
 register=await appendMilestoneEvent(register,d,'old',{kind:'readiness',actor,recordedAt:at,note:'Declarado',declaredDate:null,externalParty:null,reference:null,receipt:null,decision:null});
 render(<ContractMilestones dossier={d} initialRegister={register} asOf="2026-12-29"/>);
 await screen.findByText(/Referencias anteriores desactualizadas/);
 fireEvent.click(screen.getByRole('button',{name:'Ver hito'}));
 select('Etapa del hito','Presentación del hito');
 expect(screen.getByText(/existir una preparación registrada vigente/)).toBeTruthy();
 expect(screen.getByRole('button',{name:'Registrar declaración del hito'}).disabled).toBe(true);
});
