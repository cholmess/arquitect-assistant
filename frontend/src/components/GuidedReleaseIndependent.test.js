import React from 'react';
import {act,fireEvent,render,screen,waitFor,within} from '@testing-library/react';
import {MemoryRouter} from 'react-router-dom';
import {createHash} from 'crypto';
import {TextEncoder} from 'util';
import ReleaseClosure from './ReleaseClosure';
import IssueGate from './IssueGate';
import NativeMappingGuide from './NativeMappingGuide';
import ReleaseLedger from './ReleaseLedger';
import {ReleaseSessionProvider,useReleaseSession} from './ReleaseSession';
import {createDossier} from './dossierModel';

const sha=s=>createHash('sha256').update(s).digest('hex');
beforeAll(()=>{
 Object.defineProperty(globalThis,'TextEncoder',{configurable:true,value:TextEncoder});
 Object.defineProperty(globalThis,'crypto',{configurable:true,value:{subtle:{digest:async(_,b)=>Uint8Array.from(createHash('sha256').update(Buffer.from(b)).digest()).buffer}}});
});
test('import full configuration may not collapse duplicate escaped alias keys',()=>{
 global.fetch=jest.fn();
 render(<MemoryRouter><ReleaseClosure/></MemoryRouter>);
 fireEvent.click(screen.getByText('Importar contrato y mapeos JSON'));
 fireEvent.click(screen.getByRole('button',{name:'Rellenar JSON de ejemplo'}));
 const input=screen.getByLabelText('JSON de contrato y mapeos');
 const duplicate=input.value.replace('"FX-01": "P-01"','"FX-01": "P-01", "\\u0046X-01": "P-02"');
 expect(duplicate).not.toBe(input.value);
 fireEvent.change(input,{target:{value:duplicate}});
 fireEvent.click(screen.getByRole('button',{name:'Importar configuración'}));
 expect(screen.getByText(/Clave JSON duplicada/)).toBeTruthy();
 expect(screen.getByLabelText('Responsable que autorizó el cambio').value).toBe('');
 expect(global.fetch).not.toHaveBeenCalled();
});

test('a rejected duplicate import revokes the prior contract approval without submitting',()=>{
 global.fetch=jest.fn();
 render(<MemoryRouter><ReleaseClosure/></MemoryRouter>);
 fireEvent.click(screen.getByRole('button',{name:'Cargar ejemplo sintético completo'}));
 const confirm=screen.getByLabelText(/Declaro que estos cambios/),preview=screen.getByRole('button',{name:'Verificar dependencias'});
 fireEvent.click(confirm);expect(confirm.checked).toBe(true);expect(preview.disabled).toBe(false);
 fireEvent.click(screen.getByText('Importar contrato y mapeos JSON'));
 fireEvent.click(screen.getByRole('button',{name:'Rellenar JSON de ejemplo'}));
 const input=screen.getByLabelText('JSON de contrato y mapeos');
 const duplicate=input.value.replace('"FX-01": "P-01"','"FX-01": "P-01", "\\u0046X-01": "P-02"');
 expect(duplicate).not.toBe(input.value);
 fireEvent.change(input,{target:{value:duplicate}});
 fireEvent.click(screen.getByRole('button',{name:'Importar configuración'}));
 expect(screen.getByText(/Clave JSON duplicada/)).toBeTruthy();
 expect(confirm.checked).toBe(false);expect(preview.disabled).toBe(true);
 expect(screen.getByLabelText('Responsable que autorizó el cambio').value).toBe('Profesional DEMO');
 expect(global.fetch).not.toHaveBeenCalled();
});

test('revoking explicit generated sheet binding confirmation removes active CSV and stale verification',async()=>{
 const registry='registry';
 global.fetch=jest.fn(async()=>({ok:true,json:async()=>({register_sha256:sha(registry),sheets:[{sheet_id:'A101',revision:'B',discipline:'arquitectura'}],binding_template_csv:'unused'})}));
 render(<MemoryRouter><IssueGate/></MemoryRouter>);
 fireEvent.change(screen.getByLabelText('Registro externo de láminas'),{target:{files:[new File([registry],'reg.csv')]}});
 fireEvent.click(screen.getByRole('button',{name:'Leer códigos esperados'}));await screen.findByText(/1 láminas esperadas/);
 fireEvent.change(screen.getByLabelText('Planos externos PDF DXF'),{target:{files:[new File(['p'],'a.pdf'),new File(['d'],'a.dxf')]}});
 fireEvent.change(screen.getByLabelText('Caja de código PDF [x0,y0,x1,y1]'),{target:{value:'[0.1,0.1,0.2,0.2]'}});
 fireEvent.change(screen.getByLabelText('Caja de revisión PDF [x0,y0,x1,y1]'),{target:{value:'[0.3,0.3,0.4,0.4]'}});
 fireEvent.change(screen.getByLabelText('Nombre exacto de bloque CAD'),{target:{value:'TITLE'}});
 fireEvent.change(screen.getByLabelText('Tag de código CAD'),{target:{value:'SHEET'}});
 fireEvent.change(screen.getByLabelText('Tag de revisión CAD'),{target:{value:'REV'}});
 fireEvent.click(screen.getByRole('button',{name:'Abrir tabla guiada de vínculos'}));
 const confirm=screen.getByRole('checkbox',{name:'Confirmo estos vínculos explícitos, incluidos los pendientes. No es revisión del contenido.'});
 fireEvent.click(confirm);
 fireEvent.click(screen.getByRole('button',{name:'Usar tabla guiada en el control'}));
 await screen.findByText(/CSV generado activo/);
 const verify=screen.getByRole('button',{name:'Verificar coherencia de código y revisión'});
 await waitFor(()=>expect(verify.disabled).toBe(false));
 fireEvent.click(confirm);
 expect(screen.queryByText(/CSV generado activo/)).toBeNull();
 expect(screen.queryByText('vinculos-laminas-guiados.csv')).toBeNull();
 expect(verify.disabled).toBe(true);
});

test('native mapping same source but mismatched exact locator may not populate options',async()=>{
 const contents='ID;Model;Unit\nA;X;u\n',f=new File([contents],'source.csv'),onUse=jest.fn();
 global.fetch=jest.fn(async()=>({ok:true,json:async()=>({
   schema:'office-format-triage/v1',format:'csv',source_sha256:sha(contents),source_bytes:f.size,
   selected_locator:{delimiter:','},read_only:true,approval_inferred:false,role_inferred:false,source_modified:false,
   inventory:{},issues:[],selected_header_or_tags:{cells:['ID','Model','Unit'].map((label,i)=>({label,coordinate:String.fromCharCode(65+i)+'1',kind:'text'})),omitted_cells:0,non_literal_or_empty:0,duplicate_labels:0}
 })}));
 render(<NativeMappingGuide file={f} roleLabel="Cuadro" onUse={onUse}/>);
 fireEvent.click(screen.getByRole('button',{name:'Elegir encabezados o tags observados · Cuadro'}));
 fireEvent.click(within(screen.getByRole('radiogroup',{name:'Separador de guía CSV'})).getByRole('radio',{name:'Punto y coma (;)'}));
 fireEvent.click(screen.getByRole('button',{name:'Leer etiquetas y elegir campos'}));
 await screen.findByText(/localizador solicitado/);
 expect(onUse).not.toHaveBeenCalled();
});

const V2KEY='arquitect-assistant:project-workspace:v2';
let session;
function Capture(){session=useReleaseSession();return null;}
async function v2Context(child){
 localStorage.clear();localStorage.setItem(V2KEY,'validated v2 original');
 render(<MemoryRouter><ReleaseSessionProvider><Capture/>{child}</ReleaseSessionProvider></MemoryRouter>);
 const dossier=createDossier({id:'foodservice-demo',name:'Proyecto guía sintético'},'QA');
 await act(async()=>session.startProject(dossier,{mode:'v2',raw:'validated v2 original'}));
}
test('native guide result cannot publish after V2 exact local scope changes before storage event',async()=>{
 const contents='ID;Model;Unit\nA;X;u\n',f=new File([contents],'source.csv'),onUse=jest.fn();
 let resolve;global.fetch=jest.fn(()=>new Promise(r=>{resolve=r;}));
 await v2Context(<NativeMappingGuide file={f} roleLabel="Cuadro" onUse={onUse}/>);
 fireEvent.click(screen.getByRole('button',{name:'Elegir encabezados o tags observados · Cuadro'}));
 fireEvent.click(within(screen.getByRole('radiogroup',{name:'Separador de guía CSV'})).getByRole('radio',{name:'Punto y coma (;)'}));
 fireEvent.click(screen.getByRole('button',{name:'Leer etiquetas y elegir campos'}));
 await waitFor(()=>expect(resolve).toBeDefined());
 localStorage.setItem(V2KEY,'external v2 scope replacement');
 await act(async()=>resolve({ok:true,json:async()=>({
   schema:'office-format-triage/v1',format:'csv',source_sha256:sha(contents),source_bytes:f.size,selected_locator:{delimiter:';'},
   read_only:true,approval_inferred:false,role_inferred:false,source_modified:false,inventory:{},issues:[],
   selected_header_or_tags:{cells:['ID','Model','Unit'].map((label,i)=>({label,coordinate:String.fromCharCode(65+i)+'1',kind:'text'})),omitted_cells:0,non_literal_or_empty:0,duplicate_labels:0}
 })}));
 await screen.findByText(/La sesión o sus fuentes cambiaron/);
 expect(onUse).not.toHaveBeenCalled();expect(session.current().session).toBeNull();
 localStorage.clear();
});

test('ledger guided template response does not request register or activate guide after V2 scope invalidation',async()=>{
 const registry='synthetic register',closure='synthetic archive';
 const gate=JSON.stringify({status:'document_metadata_verified',pdf_identity_policy:'strict-native-literal/v2',register_sha256:sha(registry),report_sha256:'a'.repeat(64)});
 let resolve;global.fetch=jest.fn(()=>new Promise(r=>{resolve=r;}));
 await v2Context(<ReleaseLedger/>);
 for(const [label,text,name] of [['ZIP de cierre de cambios',closure,'closure.zip'],['JSON de control de entrega',gate,'gate.json'],['Registro actual de láminas',registry,'reg.csv']]){
  fireEvent.change(screen.getByLabelText(label),{target:{files:[new File([text],name)]}});
 }
 const button=screen.getByRole('button',{name:'Elegir láminas del registro actual'});
 fireEvent.click(button);await waitFor(()=>expect(resolve).toBeDefined());
 expect(global.fetch).toHaveBeenCalledTimes(1);
 localStorage.setItem(V2KEY,'external project selection');
 await act(async()=>resolve({ok:true,json:async()=>({changes:1,receipt_sha256:'b'.repeat(64),closure_archive_sha256:sha(closure),
    change_rows:[{canonical_id:'FS-1',field:'model',old:'A',new:'B',unit:'text'}],mapping_template_csv:'canonical_id,field,sheet_id,sheet_revision\nFS-1,model,,\n'})}));
 await waitFor(()=>expect(button.disabled).toBe(false));
 expect(global.fetch).toHaveBeenCalledTimes(1);
 expect(screen.queryByText('Vinculación guiada · selección explícita')).toBeNull();
 expect(screen.getByRole('button',{name:'Preparar expediente de cambio',exact:true}).disabled).toBe(true);
 localStorage.clear();
});

test('guided ledger refuses duplicate JSON gate keys before any template request',async()=>{
 const registry='registry',gate='{"status":"document_metadata_verified","pdf_identity_policy":"legacy","pdf_identity_policy":"strict-native-literal/v2","register_sha256":"'+sha(registry)+'","report_sha256":"'+'a'.repeat(64)+'"}';
 global.fetch=jest.fn();
 render(<MemoryRouter><ReleaseLedger/></MemoryRouter>);
 for(const [label,text,name] of [['ZIP de cierre de cambios','archive','closure.zip'],['JSON de control de entrega',gate,'gate.json'],['Registro actual de láminas',registry,'reg.csv']]){
  fireEvent.change(screen.getByLabelText(label),{target:{files:[new File([text],name)]}});
 }
 fireEvent.click(screen.getByRole('button',{name:'Elegir láminas del registro actual'}));
 await screen.findByText(/Clave JSON duplicada/);
 expect(global.fetch).not.toHaveBeenCalled();
 expect(screen.queryByText('Vinculación guiada · selección explícita')).toBeNull();
});
