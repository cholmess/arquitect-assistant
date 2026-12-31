import {fireEvent,render,screen,waitFor} from '@testing-library/react';
import {MemoryRouter} from 'react-router-dom';
import {TextDecoder,TextEncoder} from 'util';
import DrawingSet from './DrawingSet';
Object.assign(global,{TextDecoder,TextEncoder});

// Smallest uncompressed ZIP that the page's own reader accepts.
function zip(files){
  const parts=[],index=[];let at=0;
  const push=(list,bytes)=>{list.push(bytes);return bytes.length;};
  for(const [name,text] of Object.entries(files)){
    const n=new TextEncoder().encode(name),d=new TextEncoder().encode(text);
    const local=new DataView(new ArrayBuffer(30)),entry=new DataView(new ArrayBuffer(46));
    local.setUint32(0,0x04034b50,true);local.setUint16(26,n.length,true);
    entry.setUint32(0,0x02014b50,true);entry.setUint32(20,d.length,true);entry.setUint32(24,d.length,true);entry.setUint16(28,n.length,true);entry.setUint32(42,at,true);
    push(index,new Uint8Array(entry.buffer));push(index,n);
    at+=push(parts,new Uint8Array(local.buffer))+push(parts,n)+push(parts,d);
  }
  const end=new DataView(new ArrayBuffer(22));
  end.setUint32(0,0x06054b50,true);end.setUint16(10,Object.keys(files).length,true);end.setUint32(16,at,true);
  return Uint8Array.from([...parts,...index,new Uint8Array(end.buffer)].flatMap(b=>[...b])).buffer;
}

const sheet=(code,title)=>({code,title,drawings:[title],pdf:`pdf/${code}.pdf`,dxf:`dxf/${code}.dxf`,preview:`vista-previa/${code}.svg`});
const manifest={project:'Casa',scale:50,paper:'A2',paper_mm:[594,420],sections:{A:{offset_m:6.2,range_m:9.9},B:{offset_m:7,range_m:11.2}},
  skipped_levels:[{level:'Cubierta',reason:'sin recintos'}],omitted_elements:[],omitted_services:0,areas:{gross_m2:149.76,floors:[]},omitted_labels:[],sheets:[sheet('A-01','Planta Primer piso'),sheet('A-02','Cortes')]};
let live;
beforeEach(()=>{
  live=new Set();let n=0;
  URL.createObjectURL=jest.fn(()=>{const u='blob:'+n++;live.add(u);return u;});URL.revokeObjectURL=jest.fn(u=>live.delete(u));
  const data=zip({'manifest.json':JSON.stringify(manifest),'juego-completo.pdf':'x','superficies.csv':'x',...Object.fromEntries(manifest.sheets.flatMap(s=>[s.pdf,s.dxf,s.preview].map(k=>[k,'x'])))});
  global.fetch=jest.fn(async()=>({ok:true,blob:async()=>({arrayBuffer:async()=>data})}));
});
const open=()=>render(<MemoryRouter><DrawingSet/></MemoryRouter>);
const load=()=>fireEvent.change(screen.getByLabelText('Modelo IFC de arquitectura'),{target:{files:[new File(['a'],'mi-casa.ifc')]}});
const sent=i=>JSON.parse(global.fetch.mock.calls[i][1].body.get('options'));

test('one file gives every sheet on screen, and moving a section redraws the set',async()=>{
  const page=open();
  expect(screen.getByRole('button',{name:'Dibujar juego de planos'}).disabled).toBe(true);
  load();fireEvent.click(screen.getByRole('button',{name:'Dibujar juego de planos'}));
  await screen.findByRole('img',{name:'Lámina A-01: Planta Primer piso'});
  expect(global.fetch.mock.calls[0][0]).toBe('/api/v1/drawing-set/generate');
  expect(sent(0)).toEqual({scale:'auto',paper:'auto',dimensions:true,sections:{}});
  expect(screen.getByText(/nivel «Cubierta» \(sin recintos\)/)).toBeTruthy();
  expect(screen.getByText('149,76 m²')).toBeTruthy();
  expect(screen.getByRole('link',{name:'Descargar cuadro en CSV'}).download).toBe('superficies.csv');
  fireEvent.click(screen.getByRole('button',{name:'A-02 Cortes'}));
  expect(screen.getByRole('img',{name:'Lámina A-02: Cortes'})).toBeTruthy();
  const cut=screen.getByLabelText("Corte A-A'");
  fireEvent.change(cut,{target:{value:'12'}});
  expect(screen.getByRole('button',{name:'Actualizar láminas'}).disabled).toBe(true);
  fireEvent.change(cut,{target:{value:'3,5'}});
  // Files that lack the last change are not offered.
  expect(screen.queryByRole('button',{name:'Descargar PDF completo'})).toBeNull();
  fireEvent.click(screen.getByLabelText('Con cotas'));
  fireEvent.change(screen.getByLabelText('Propietario'),{target:{value:' Ana '}});
  fireEvent.click(screen.getByRole('button',{name:'Actualizar láminas'}));
  await screen.findByRole('button',{name:'Descargar PDF completo'});
  expect(sent(1)).toEqual({scale:'auto',paper:'auto',dimensions:false,owner:'Ana',sections:{A:3.5}});
  expect(live.size).toBe(9);
  page.unmount();expect(live.size).toBe(0);
});

test('a refused model keeps the form and explains why',async()=>{
  global.fetch=jest.fn(async()=>({ok:false,status:422,json:async()=>({detail:'El modelo no declara niveles.'})}));
  open();load();fireEvent.click(screen.getByRole('button',{name:'Dibujar juego de planos'}));
  await screen.findByText('El modelo no declara niveles.');
  await waitFor(()=>expect(screen.getByRole('button',{name:'Dibujar juego de planos'}).disabled).toBe(false));
  expect(screen.getByText('mi-casa.ifc')).toBeTruthy();
});

test('a floor that cannot be measured is said, not hidden',async()=>{
  const areas={gross_m2:null,floors:[{level:'Piso 1',gross_m2:null,notes:['el contorno de muros no cierra']}]};
  const data=zip({'manifest.json':JSON.stringify({...manifest,areas}),'juego-completo.pdf':'x','superficies.csv':'x',...Object.fromEntries(manifest.sheets.flatMap(s=>[s.pdf,s.dxf,s.preview].map(k=>[k,'x'])))});
  global.fetch=jest.fn(async()=>({ok:true,blob:async()=>({arrayBuffer:async()=>data})}));
  open();load();fireEvent.click(screen.getByRole('button',{name:'Dibujar juego de planos'}));
  await screen.findByText(/no se pudo calcular: en Piso 1, el contorno de muros no cierra\./);
});

test('a model made from a plan is drawn at once and lists what nobody confirmed',async()=>{
  const said={...manifest,origin:{source:'dwg',statements:[{text:'Altura de piso a cielo: 2,40 m',confirmed:false},{text:'Cubierta plana',confirmed:true}]}};
  const data=zip({'manifest.json':JSON.stringify(said),'juego-completo.pdf':'x','superficies.csv':'x',...Object.fromEntries(manifest.sheets.flatMap(s=>[s.pdf,s.dxf,s.preview].map(k=>[k,'x'])))});
  global.fetch=jest.fn(async()=>({ok:true,blob:async()=>({arrayBuffer:async()=>data})}));
  const back=jest.fn();
  render(<MemoryRouter><DrawingSet model={{file:new File(['a'],'casa.ifc'),from:'casa.dwg',warnings:['Revisa la escalera.']}} onBack={back}/></MemoryRouter>);
  expect(await screen.findByText('Altura de piso a cielo: 2,40 m')).toBeTruthy();
  expect(screen.queryByText('Cubierta plana')).toBeNull();expect(screen.queryByLabelText('Modelo IFC de arquitectura')).toBeNull();
  expect(screen.getByText('Construido desde casa.dwg.')).toBeTruthy();expect(screen.getByText('Revisa la escalera.')).toBeTruthy();
  fireEvent.click(screen.getByRole('button',{name:'Volver al plano'}));expect(back).toHaveBeenCalled();
});
