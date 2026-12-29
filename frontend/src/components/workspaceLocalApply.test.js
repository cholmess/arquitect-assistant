import {TextEncoder as NodeTextEncoder} from 'util';
import {emptyWorkspace,createDossier,saveProject,writeLocalWorkspace,readLocalWorkspace,LOCAL_KEY} from './dossierModel';
import {commitRemoteWorkspace} from './workspaceLocalApply';

beforeAll(()=>Object.defineProperty(globalThis,'TextEncoder',{configurable:true,value:NodeTextEncoder}));
beforeEach(()=>localStorage.clear());
const setup=()=>{
 const base=emptyWorkspace(),local=saveProject(base,createDossier({name:'Local',template:'technical_delivery',owner:'',code:'',dueDate:''},'Demo'));
 const remote=saveProject(emptyWorkspace(),createDossier({name:'Remoto',template:'technical_delivery',owner:'',code:'',dueDate:''},'Demo'));
 writeLocalWorkspace(local,localStorage,null);
 return {current:local,expected:JSON.parse(JSON.stringify(local)),next:remote,storage:localStorage,saved:local,persist:true,conflict:false};
};
test('remote replacement applies only after exact current and stored bases',()=>{
 const x=setup();expect(commitRemoteWorkspace(x)).toBe(x.next);
 expect(readLocalWorkspace().projects[0].project.name).toBe('Remoto');
});
test('remote replacement rejects changed memory or disk without writing',()=>{
 const x=setup(),raw=localStorage.getItem(LOCAL_KEY);
 expect(()=>commitRemoteWorkspace({...x,current:x.next})).toThrow(/cambió/);
 expect(localStorage.getItem(LOCAL_KEY)).toBe(raw);
 writeLocalWorkspace(x.next,localStorage,x.saved);
 const changed=localStorage.getItem(LOCAL_KEY);
 expect(()=>commitRemoteWorkspace(x)).toThrow(/cambió/);
 expect(localStorage.getItem(LOCAL_KEY)).toBe(changed);
 expect(()=>commitRemoteWorkspace({...x,persist:false})).toThrow(/guardable/);
});
