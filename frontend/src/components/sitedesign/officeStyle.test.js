import {fireEvent,render,screen,waitFor} from '@testing-library/react';
import {MemoryRouter} from 'react-router-dom';
import SiteDesign from '../SiteDesign';
import {EMPTY} from './siteDesignState';
import {planIn,same,seeded,styleOf,withDetail,withPlan} from './officeStyle';

vi.mock('../DrawingSet',()=>({default:()=>null}));
const plan={name:'Norte',kind:'departamentos',bedrooms:2,living_m:4.2,beds_m:[3,3],depth_m:7};
const view={area_m2:60,length_m:10.2,depth_m:7,rooms:[{name:'Estar',ring:[[0,0],[4,0],[4,7],[0,7]]}]};
const catalog={details:[{key:'sill_m',label:'Antepecho de ventanas',value:.9,low:.3,high:1.5,unit:'m'}],limits:{living_m:{low:3,high:6.5},beds_m:{low:2.4,high:4.5},depth_m:{low:6.2,high:8.5}},plans:[{...plan,name:'',living_m:3.5}]};
const memory={office:'a',can:true,plans:[{...plan,id:'p1',who:'Ana',view}],details:{sill_m:{id:'d1',value:1}},lessons:[],suggestions:[],catalog};
const brief={lot:[[0,0],[20,0],[20,30],[0,30]],edges:[{kind:'calle'},{kind:'vecino'},{kind:'vecino'},{kind:'vecino'}],programme:{kind:'departamentos',units:8}};

test('what one office taught never stays for another one in the same browser',()=>{
  const first=seeded(EMPTY,memory);expect(first.brief.style).toEqual({plans:[plan],details:{sill_m:1}});
  const edited={...first,brief:withDetail(first.brief,'sill_m',1.2),options:[{}]};
  expect(seeded(edited,memory)).toBe(edited);
  const other=seeded(edited,{...memory,office:'b',plans:[],details:{}});expect(other.brief.style).toEqual({plans:[],details:{}});expect(other.options).toEqual([]);
  expect(seeded(edited,null).brief.style).toBeUndefined();expect(seeded(EMPTY,null)).toBe(EMPTY);
});

test('a plan is replaced only for its programme, and compared without its name',()=>{
  const house={...plan,kind:'casas'},b={...brief,style:{plans:[house,plan],details:{}}},next=withPlan(b,{...plan,depth_m:8});
  expect(planIn(next).depth_m).toBe(8);expect(next.style.plans).toHaveLength(2);expect(planIn(withPlan(b,null))).toBeNull();
  expect(same(plan,{...memory.plans[0],name:'Otra'})).toBe(true);expect(same(plan,{...plan,beds_m:[3,2.9]})).toBe(false);
  expect(styleOf({...memory,plans:[{...plan,problem:'x'}]}).plans).toEqual([]);
});

test('the page starts with the plan of the office; a change is kept only when asked',async()=>{
  sessionStorage.clear();localStorage.setItem('edivetra:oficina','k');
  sessionStorage.setItem('trazavera:proyectar',JSON.stringify({...EMPTY,brief}));
  const sent=[];
  global.fetch=jest.fn(async(url,o)=>{if(o?.method==='POST')sent.push([url,JSON.parse(o.body)]);return {ok:true,status:200,headers:{get:()=>'application/json'},json:async()=>url.endsWith('/assistant')?{ai:false,style:catalog}:url.endsWith('/memory')?o.method==='POST'?{id:'x'}:memory:{}};});
  render(<MemoryRouter><SiteDesign/></MemoryRouter>);
  expect(await screen.findByRole('img',{name:/Norte: 10,2 por 7 m/})).toBeTruthy();
  const living=screen.getByLabelText('Ancho del estar (m)');fireEvent.change(living,{target:{value:'9'}});fireEvent.blur(living);expect(living.value).toBe('4,2');
  fireEvent.change(living,{target:{value:'5'}});fireEvent.blur(living);
  expect(await screen.findByText('Norte, con cambios')).toBeTruthy();expect(sent).toEqual([]);
  fireEvent.change(screen.getByLabelText(/Nombre de esta planta/),{target:{value:'Norte ancha'}});fireEvent.click(screen.getByRole('button',{name:'Guardar en la oficina'}));
  await waitFor(()=>expect(sent).toEqual([['/api/v1/shared-office/memory',{kind:'planta',plan:{...plan,name:'Norte ancha',living_m:5}}]]));
  localStorage.clear();
});
