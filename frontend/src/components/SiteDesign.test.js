import {fireEvent,render,screen,waitFor} from '@testing-library/react';
import {MemoryRouter} from 'react-router-dom';
import SiteDesign from './SiteDesign';
import {applied,EMPTY,level,place,withValue} from './sitedesign/siteDesignState';

vi.mock('./DrawingSet',()=>({default:({model,onBack})=><div><p>{model.file.name}</p><p>{model.many?'varias':'una'}</p><p>Lote {model.site.lot}</p><button onClick={onBack}>{model.back}</button></div>}));

const square=[[0,0],[20,0],[20,30],[0,30]];
const brief={lot:square,edges:[{kind:'calle',width_m:12,setback_m:3},...[1,2,3].map(()=>({kind:'vecino',width_m:null,setback_m:null}))],programme:{kind:'departamentos',units:8},limits:{}};
const option=(id,ok,units)=>({id,name:`Idea ${id}`,units,problems:[],parking:{total:5,accessible:1,stalls:[],strips:[],lanes:[]},
  buildings:[{name:'A',x:5,y:5,angle_deg:0,modules:1,floors:2,units,faces:'norte',issues:[],level_m:1.5,ring:[[5,5],[15,5],[15,15],[5,15]]}],rows:[{key:'parking',label:'Estacionamientos',asked:'8',got:'5',ok,note:''}]});
const said={reply:'Esto es lo que cabe.',brief,found:[{key:'units',label:'Viviendas',value:8,quote:'8 departamentos',shown:'8'}],shapes:null,notes:[],options:[option('a',true,8),option('b',false,6)],info:{type:{},lot:{},notes:['El terreno se supuso plano.']},chosen:null,action:null,mode:'guiado'};
let answer,ai;
const reply=body=>({ok:true,json:async()=>body});
beforeEach(()=>{sessionStorage.clear();answer=said;ai=false;window.scrollTo=jest.fn();
  global.fetch=jest.fn(async url=>reply(url.endsWith('/assistant')?{ai}:url.endsWith('/chat')?answer:url.endsWith('/model')?{ifc:'ISO-10303-21;',warnings:[],levels:[],site:{lot:'propio'}}:url.endsWith('/elevation')?{lot:square.map(([x,y])=>[x,y,(30-y)/10]),relief:[],relief_kind:'declarado'}:url.endsWith('/relief')?{contours:[{z:1,main:true,line:[[0,20],[20,20]]}],low_m:0,high_m:3,slope_pct:10,steep_pct:10}:url.endsWith('/options')?{options:said.options,type:{},lot:{},notes:[]}:{...option('a',false,8)}));});
const open=()=>render(<MemoryRouter><SiteDesign/></MemoryRouter>);
const say=text=>{fireEvent.change(screen.getByLabelText('Tu mensaje'),{target:{value:text}});fireEvent.click(screen.getByRole('button',{name:'Enviar'}));};
const calls=path=>global.fetch.mock.calls.filter(([url])=>url.endsWith(path)).map(([,o])=>JSON.parse(o.body));

test('the architect chooses, and only then the drawings are made',async()=>{
  open();say('8 departamentos');
  expect(await screen.findByText('Esto es lo que cabe.')).toBeTruthy();
  expect(screen.getByText('8 departamentos',{selector:'q'})).toBeTruthy();
  expect(screen.queryByRole('button',{name:'Hacer los planos'})).toBeNull();
  fireEvent.click(screen.getByRole('button',{name:/Idea b/}));expect(screen.getByText('No alcanza')).toBeTruthy();
  fireEvent.click(screen.getByRole('button',{name:'Elegir esta propuesta'}));fireEvent.click(screen.getByRole('button',{name:'Hacer los planos'}));
  expect(await screen.findByText('edificio-A.ifc')).toBeTruthy();expect(screen.getByText('varias')).toBeTruthy();expect(screen.getByText('Lote propio')).toBeTruthy();
  expect(calls('/model')[0]).toMatchObject({chosen:0,buildings:[{x:5,y:5,floors:2}]});
  fireEvent.click(screen.getByRole('button',{name:'Volver a la propuesta'}));expect(screen.getByRole('button',{name:'Hacer los planos'})).toBeTruthy();
});

test('a moved building is measured again',async()=>{
  open();say('8 departamentos');await screen.findByText('Esto es lo que cabe.');
  await waitFor(()=>expect(screen.queryByRole('status')).toBeNull());
  fireEvent.keyDown(screen.getByRole('button',{name:/Edificio A/}),{key:'ArrowRight'});
  expect(await screen.findByText('No alcanza')).toBeTruthy();expect(calls('/evaluate')[0].buildings[0].x).toBe(5.5);
});

test('a changed side drops the proposals, which no longer fit it',async()=>{
  open();say('8 departamentos');await screen.findByText('Esto es lo que cabe.');
  await waitFor(()=>expect(screen.queryByRole('status')).toBeNull());
  fireEvent.click(screen.getByRole('button',{name:/^Lado 1-2/}));
  fireEvent.change(screen.getByLabelText('Antejardín (m)'),{target:{value:'5'}});fireEvent.blur(screen.getByLabelText('Antejardín (m)'));
  expect(screen.queryByRole('button',{name:'Elegir esta propuesta'})).toBeNull();
  await waitFor(()=>expect(screen.queryByRole('status')).toBeNull());fireEvent.click(screen.getByRole('button',{name:'Ver qué cabe'}));
  await screen.findByRole('button',{name:'Elegir esta propuesta'});expect(calls('/options')[0].brief.edges[0].setback_m).toBe(5);
});

test('a failed answer gives the message back',async()=>{
  global.fetch.mockImplementation(async url=>url.endsWith('/chat')?{ok:false,status:422,json:async()=>({detail:'No se entiende.'})}:reply({ai}));
  open();say('algo');await screen.findByRole('alert');
  expect(screen.getByLabelText('Tu mensaje').value).toBe('algo');expect(screen.getAllByRole('listitem')).toHaveLength(1);
});

test('the page says where the text goes',async()=>{
  const first=open();expect(screen.getByText(/sin servicios de terceros/)).toBeTruthy();first.unmount();
  ai=true;open();expect(await screen.findByText(/se envían a ese servicio/)).toBeTruthy();
});

test('fields reject what is not a number, and a new brief leaves old proposals behind',()=>{
  expect(withValue({},'units','programme','doce')).toBeNull();expect(withValue({},'units','programme','1,5')).toBeNull();
  expect(withValue({},'far','limits','1,5')).toEqual({limits:{far:1.5}});expect(withValue({limits:{far:2}},'far','limits','')).toEqual({limits:{}});
  expect(applied({...EMPTY,brief,options:said.options},{...said,brief:{...brief,region:'Maule'},options:null,info:null}).options).toEqual([]);
});

test('a slope told by the architect changes the ground, and a building can have its own level',async()=>{
  open();say('8 departamentos');await screen.findByText('Esto es lo que cabe.');
  await waitFor(()=>expect(screen.queryByRole('status')).toBeNull());
  expect(screen.getByText(/se supone plano$/)).toBeTruthy();
  fireEvent.change(screen.getByLabelText('Pendiente (%)'),{target:{value:'10'}});
  fireEvent.mouseDown(screen.getByLabelText('Baja hacia el'));fireEvent.click(await screen.findByRole('option',{name:'norte'}));
  fireEvent.click(screen.getByRole('button',{name:'Usar esta pendiente'}));
  expect(await screen.findByText(/10 % en promedio y 3 m de desnivel/)).toBeTruthy();
  expect(calls('/elevation')[0]).toMatchObject({slope_pct:10,toward:'norte'});expect(calls('/relief')[0].brief.programme).toBeUndefined();
  await waitFor(()=>expect(screen.queryByRole('status')).toBeNull());fireEvent.click(screen.getByRole('button',{name:'Ver qué cabe'}));
  await screen.findByRole('button',{name:'Elegir esta propuesta'});await waitFor(()=>expect(screen.queryByRole('status')).toBeNull());
  fireEvent.pointerDown(screen.getByRole('button',{name:/Edificio A/}));
  const field=screen.getByLabelText('Nivel del primer piso (m)');fireEvent.change(field,{target:{value:'-0,5'}});fireEvent.blur(field);
  await waitFor(()=>expect(calls('/evaluate')).toHaveLength(1));expect(calls('/evaluate')[0].buildings[0].own_level_m).toBe(-.5);expect(calls('/evaluate')[0].brief).toMatchObject({ground:'vertices',relief_kind:'declarado'});
});

test('places and levels are read as people write them',()=>{
  expect(place('-33.0153, -71.5500')).toEqual({latitude:-33.0153,longitude:-71.55});expect(place('-33,0153, -71,55')).toEqual({latitude:-33.0153,longitude:-71.55});
  expect(place('-33,0153 -71,55')).toEqual({latitude:-33.0153,longitude:-71.55});expect(place('33.01, 71.5')).toBeNull();expect(place('Viña')).toBeNull();
  expect(level('-1,2')).toBe(-1.2);expect(level('')).toBeNull();expect(level('alto')).toBeNaN();
});
