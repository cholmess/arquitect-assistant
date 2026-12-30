import '@testing-library/jest-dom';
import {render,screen,fireEvent,waitFor} from '@testing-library/react';
import AgentDossierHandoffDialog from './AgentDossierHandoffDialog';
import {verifyAgentDossierPair} from './agentDossierHandoff';
import {evidenceMetadata} from './dossierModel';
jest.mock('./agentDossierHandoff',()=>({AGENT_ARCHIVE_MAX:42*1024*1024,AGENT_RECEIPT_MAX:64*1024,verifyAgentDossierPair:jest.fn()}));
jest.mock('./dossierModel',()=>({evidenceMetadata:jest.fn()}));
const h='a'.repeat(64),proof={run:{work_order_id:'DEMO',counts:{changes:1,role_checks:3,sheet_links:2},work_order_raw:{sha256:h},plan_file:{sha256:h},confirmation_sha256:h},archiveSha:h,receiptSha:h,replay:{ledger_manifest_sha256:h,replay_sha256:h},replayRaw:'{}'};
const a=new File(['zip'],'a.zip'),b=new File(['recibo'],'b.json');
const verify=()=>screen.getByRole('button',{name:'Reproducir ZIP y cotejar recibo del agente'}),attach=()=>screen.getByRole('button',{name:'Adjuntar recibo del agente como recibido'});
function select(){fireEvent.change(screen.getByLabelText('ZIP de revisión del agente'),{target:{files:[a]}});fireEvent.change(screen.getByLabelText('Recibo de ejecución del agente'),{target:{files:[b]}});}
beforeEach(()=>{verifyAgentDossierPair.mockReset();evidenceMetadata.mockReset();evidenceMetadata.mockResolvedValue({name:b.name,sha256:h,revision:'R1',bytes:b.size});});
test('separate user confirmation required, attaches only selected receipt metadata',async()=>{verifyAgentDossierPair.mockResolvedValue(proof);const fn=jest.fn(),close=jest.fn();render(<AgentDossierHandoffDialog item={{title:'Registro',revision:'R1'}} onAttach={fn} onClose={close}/>);select();fireEvent.click(verify());await screen.findByText(/Paquete reproducido y recibo coincidente/);expect(attach()).toBeDisabled();fireEvent.click(screen.getByLabelText(/Declaro que este paquete corresponde/));fireEvent.click(attach());expect(fn).toHaveBeenCalledWith({name:b.name,sha256:h,revision:'R1',bytes:b.size},expect.any(Function));expect(close).toHaveBeenCalled();});
test('same-name replacement clears exact proof and explicit confirmation',async()=>{verifyAgentDossierPair.mockResolvedValue(proof);render(<AgentDossierHandoffDialog item={{title:'Registro',revision:'R1'}} onAttach={jest.fn()}/>);select();fireEvent.click(verify());await screen.findByText(/Paquete reproducido y recibo coincidente/);fireEvent.click(screen.getByLabelText(/Declaro que este paquete corresponde/));expect(attach()).not.toBeDisabled();fireEvent.change(screen.getByLabelText('ZIP de revisión del agente'),{target:{files:[new File(['different'],'a.zip')]}});expect(attach()).toBeDisabled();expect(screen.queryByText(/Paquete reproducido y recibo coincidente/)).not.toBeInTheDocument();});
test('stale pending proof and changed project scope cannot attach',async()=>{let resolve;verifyAgentDossierPair.mockImplementation(()=>new Promise(r=>resolve=r));const fn=jest.fn();const props={item:{title:'Registro',revision:'R1'},onAttach:fn};const {rerender}=render(<AgentDossierHandoffDialog {...props} scopeCurrent={()=>true}/>);select();fireEvent.click(verify());rerender(<AgentDossierHandoffDialog {...props} scopeCurrent={()=>false}/>);resolve(proof);await waitFor(()=>expect(screen.getByText(/El requisito, la selección o la revisión cambiaron/)).toBeInTheDocument());expect(attach()).toBeDisabled();expect(fn).not.toHaveBeenCalled();});

test('workspace becomes read-only while proof is pending, even if dossier object did not change',async()=>{
 let resolve;verifyAgentDossierPair.mockImplementation(()=>new Promise(r=>resolve=r));const fn=jest.fn();
 const props={item:{title:'Registro',revision:'R1'},onAttach:fn,scopeCurrent:()=>true};
 const {rerender}=render(<AgentDossierHandoffDialog {...props}/>);select();fireEvent.click(verify());
 rerender(<AgentDossierHandoffDialog {...props} projectReadOnly/>);resolve(proof);
 await waitFor(()=>expect(screen.getByText(/El requisito, la selección o la revisión cambiaron/)).toBeInTheDocument());
 expect(attach()).toBeDisabled();expect(verify()).toBeDisabled();expect(fn).not.toHaveBeenCalled();
});
test('own asynchronous V2 transaction may lock UI without revoking its exact pre-write guard',async()=>{
 let resolve,guard;verifyAgentDossierPair.mockResolvedValue(proof);
 const onClose=jest.fn(),onAttach=jest.fn((_meta,g)=>{guard=g;return new Promise(r=>resolve=r);});
 const props={item:{title:'Registro',revision:'R1'},onAttach,onClose,scopeCurrent:()=>true};
 const {rerender}=render(<AgentDossierHandoffDialog {...props}/>);select();fireEvent.click(verify());await screen.findByText(/Paquete reproducido y recibo coincidente/);
 fireEvent.click(screen.getByLabelText(/Declaro que este paquete corresponde/));fireEvent.click(attach());
 expect(guard()).toBe(true);
 rerender(<AgentDossierHandoffDialog {...props} projectReadOnly/>);
 expect(guard()).toBe(true);expect(attach()).toBeDisabled();
 resolve({});await waitFor(()=>expect(onClose).toHaveBeenCalled());
});
