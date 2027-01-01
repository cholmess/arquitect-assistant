import {fireEvent,render,screen,waitFor} from '@testing-library/react';
import {MemoryRouter} from 'react-router-dom';
import PlanSource from './PlanSource';

vi.mock('./DrawingSet',()=>({default:({model,onBack})=><div><p>Juego desde {model.from}</p><p>{model.file.name}</p><button onClick={onBack}>Volver al plano</button></div>}));

const walls=[[[0,0],[6,0]],[[6,0],[6,4]],[[6,4],[0,4]],[[0,4],[0,0]]].map(([a,b])=>({a,b,t:.2}));
const floor=(name,more={})=>({name,title:name,use:true,fit:1,walls,openings:[{kind:'window',p:[3,0],width:1.2,wall:0}],gaps:[],stairs:[],stairs_known:false,labels:[],background:[],background_cut:false,...more});
const reading={kind:'dwg',file:'casa.dwg',sha256:'a'.repeat(64),unit:'cm',unit_evidence:{declared:'mm',suggested:'cm',agrees:false,dimensions:[{shown:620,measures_m:6.2}],clear:true},
  layers:[{name:'A-MUROS',count:40,role:'muros',by:'nombre'}],notes:[{code:'muros_curvos'}],floors:[floor('Primer piso'),floor('Segundo piso')]};
const reply=body=>({ok:true,json:async()=>body});
beforeEach(()=>{global.fetch=jest.fn(async url=>reply(url.endsWith('/read')?reading:{ifc:'ISO-10303-21;',basis:[],warnings:[],levels:[]}));window.scrollTo=jest.fn();});
const load=async()=>{
  render(<MemoryRouter><PlanSource/></MemoryRouter>);
  fireEvent.change(screen.getByLabelText('Plano DWG o DXF'),{target:{files:[new File(['AC1015'],'casa.dwg')]}});
  await screen.findByRole('heading',{name:'Escala'});
};
const go=()=>screen.getByRole('button',{name:'Dibujar juego de planos'});
const text=blob=>new Promise(done=>{const r=new FileReader();r.onload=()=>done(r.result);r.readAsText(blob);});

test('nothing is drawn until the scale is confirmed, and the rest travels as unconfirmed',async()=>{
  await load();
  expect(screen.getByText('6,20 × 4,20 m')).toBeTruthy();
  expect(screen.getByText(/declara otra unidad \(milímetros\)/)).toBeTruthy();
  expect(screen.getByText(/Hay muros curvos/)).toBeTruthy();
  expect(go().disabled).toBe(true);expect(screen.getByText('Falta confirmar la escala.')).toBeTruthy();
  fireEvent.click(screen.getByLabelText('Comparé una medida que conozco y es correcta'));
  fireEvent.click(screen.getByLabelText('Confirmo estas alturas'));
  expect(screen.getByText('Quedan 3 datos sin confirmar: saldrán como supuestos.')).toBeTruthy();
  fireEvent.click(go());
  expect(await screen.findByText('Juego desde casa.dwg')).toBeTruthy();expect(screen.getByText('casa.ifc')).toBeTruthy();
  const [url,{body}]=global.fetch.mock.calls[1];
  expect(url).toBe('/api/v1/plan-source/model');
  const draft=JSON.parse(await text(body.get('draft')));
  expect(draft).toMatchObject({scale_confirmed:true,confirmed:['heights'],source:{kind:'dwg',unit:'cm'}});expect(draft.levels).toHaveLength(2);
  fireEvent.click(screen.getByRole('button',{name:'Volver al plano'}));
  expect(screen.getByLabelText('Confirmo estas alturas').checked).toBe(true);
});

test('another unit is read again and asks for the scale again',async()=>{
  await load();
  fireEvent.click(screen.getByLabelText('Comparé una medida que conozco y es correcta'));
  fireEvent.mouseDown(screen.getByLabelText('Unidad del dibujo'));
  fireEvent.click(await screen.findByRole('option',{name:'Metros'}));
  await waitFor(()=>expect(global.fetch).toHaveBeenCalledTimes(2));
  expect(JSON.parse(global.fetch.mock.calls[1][1].body.get('options'))).toEqual({unit:'m'});
  await waitFor(()=>expect(screen.getByLabelText('Comparé una medida que conozco y es correcta').checked).toBe(false));
});

test('a drawing that cannot be read says why',async()=>{
  global.fetch=jest.fn(async()=>({ok:false,status:422,json:async()=>({detail:'El archivo no es un DWG ni un DXF.'})}));
  render(<MemoryRouter><PlanSource/></MemoryRouter>);
  fireEvent.change(screen.getByLabelText('Plano DWG o DXF'),{target:{files:[new File(['x'],'casa.dwg')]}});
  expect(await screen.findByText('El archivo no es un DWG ni un DXF.')).toBeTruthy();
});
