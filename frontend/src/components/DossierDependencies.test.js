import '@testing-library/jest-dom';
import React from 'react';
import {render,screen,fireEvent,waitFor} from '@testing-library/react';
import {createHash} from 'crypto';
import {TextEncoder as NodeTextEncoder} from 'util';
import {createDossier,editItem,editable,evidenceMetadata,attachEvidence,transition} from './dossierModel';
import {createGraph,addDependency} from './dependencyGraphModel';
import DossierDependencies from './DossierDependencies';
beforeAll(()=>{
 Object.defineProperty(globalThis,'TextEncoder',{configurable:true,value:NodeTextEncoder});
 Object.defineProperty(globalThis,'crypto',{configurable:true,value:{subtle:{digest:async(_,bytes)=>Uint8Array.from(createHash('sha256').update(Buffer.from(bytes)).digest()).buffer}}});
});
async function reviewed(d,id){
 const item=d.items.find(i=>i.id===id);
 d=editItem(d,id,{...Object.fromEntries(editable.map(k=>[k,item[k]])),owner:'Ana',revision:'A'},'Ana','Asignación');
 if(item.applicability==='conditional')d=transition(d,id,'applicable','Ana','Aplica');
 return transition(attachEvidence(d,id,await evidenceMetadata(new File([id],'archivo.pdf'),'A'),'Ana'),id,'reviewed','Ana','Cotejado');
}
test('explicit dependency confirmation and upstream revision updates leave checklist untouched and readiness stale',async()=>{
 let d=createDossier({id:'ui'});const [a,b]=d.items.slice(0,2).map(i=>i.id);d=await reviewed(await reviewed(d,a),b);
 const g=addDependency(createGraph(d),d,b,a,'Ana','Entrada explícita'),onGraphChange=jest.fn();
 const view=render(<DossierDependencies dossier={d} initialGraph={g} onGraphChange={onGraphChange}/>);
 await screen.findByText('Preparación vigente: 1/2 documentos vinculados');
 fireEvent.change(screen.getByLabelText('Nombre declarado'),{target:{value:'Ana'}});
 fireEvent.change(screen.getByLabelText('Justificación de la acción'),{target:{value:'Revisé versiones'}});
 fireEvent.click(screen.getByRole('button',{name:/Confirmar dependencias vigentes/}));
 await screen.findByText('Preparación vigente: 2/2 documentos vinculados');
 expect(onGraphChange).toHaveBeenCalledTimes(1);
 const child=d.items.find(i=>i.id===b);expect(child.status).toBe('reviewed');
 d=transition(d,a,'reopen','Ana','Cambio aguas arriba');
 view.rerender(<DossierDependencies dossier={d} initialGraph={g} onGraphChange={onGraphChange}/>);
 await screen.findByText('Preparación vigente: 0/2 documentos vinculados');
 expect(screen.getByText(/Confirmación histórica/)).toBeInTheDocument();
 expect(d.items.find(i=>i.id===b)).toEqual(child);
 expect(onGraphChange).toHaveBeenCalledTimes(1);
 await waitFor(()=>expect(screen.queryByRole('button',{name:/Confirmar dependencias vigentes/})).not.toBeInTheDocument());
});
