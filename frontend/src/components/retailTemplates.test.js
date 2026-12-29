import {TEMPLATES,requiresRouteConfirmation,createDossier,validateDossier,exportEnvelope,importEnvelope} from './dossierModel';
import {TextEncoder} from 'util';
import {createHash} from 'crypto';
beforeAll(()=>{
 Object.defineProperty(globalThis,'TextEncoder',{configurable:true,value:TextEncoder});
 Object.defineProperty(globalThis,'crypto',{configurable:true,value:{subtle:{digest:async(_,bytes)=>Uint8Array.from(createHash('sha256').update(Buffer.from(bytes)).digest()).buffer}}});
});
const templates=Object.keys(TEMPLATES).filter(requiresRouteConfirmation);
const route={confirmed:true,professional:'Profesional declarado',reference:'Acta DEMO y alcance'};
test('five additive templates require explicit declared professional confirmation and preserve pending evidence',async()=>{
 expect(templates).toHaveLength(5);
 for(const template of templates){
  expect(()=>createDossier({template},'Registrador')).toThrow();
  expect(()=>createDossier({template,routeConfirmation:route})).toThrow();
  expect(()=>createDossier({template,routeConfirmation:{...route,confirmed:false}},'Registrador')).toThrow();
  const d=createDossier({template,routeConfirmation:route},'Registrador');
  expect(d.history[0].details.data.routeConfirmation).toEqual(route);
  expect(d.project).not.toHaveProperty('routeConfirmation');
  expect(d.items.every(i=>i.status==='missing'&&i.evidence.length===0&&i.applicabilityDecision===null)).toBe(true);
  expect(d.items.some(i=>i.required&&i.applicability==='conditional')).toBe(true);
  expect(await importEnvelope(JSON.stringify(await exportEnvelope(d)))).toEqual(d);
  const bad=JSON.parse(JSON.stringify(d));delete bad.history[0].details.data.routeConfirmation;
  expect(()=>validateDossier(bad)).toThrow();
 }
});
test('legacy created payload unchanged; refuses accidental new-route metadata',()=>{
 const old=createDossier({template:'technical_delivery'});
 expect(old.history[0].details.data).not.toHaveProperty('routeConfirmation');
 expect(()=>createDossier({template:'technical_delivery',routeConfirmation:route},'Registrador')).toThrow();
});
test('new route cannot use fallback actor or metadata disguised as data URI; old created shape still accepted',()=>{
 const template='cl_retail_exempt_5121';
 for(const actor of ['Usuario local (no autenticado)','édata:text/plain,hello','data:text/plain,hello'])
  expect(()=>createDossier({template,routeConfirmation:route},actor)).toThrow();
 expect(()=>createDossier({template,routeConfirmation:{...route,reference:'édata:text/plain,hello'}},'Registrador')).toThrow();
 const d=createDossier({template,routeConfirmation:route},'Registrador');
 const bad=JSON.parse(JSON.stringify(d));bad.history[0].actor='Usuario local (no autenticado)';
 expect(()=>validateDossier(bad)).toThrow();
 expect(validateDossier(createDossier({template:'technical_delivery'})).history[0].actor).toBe('Usuario local (no autenticado)');
});
