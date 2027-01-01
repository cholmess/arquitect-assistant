import {fireEvent,render,screen,waitFor} from '@testing-library/react';
import {MemoryRouter} from 'react-router-dom';
import {TextDecoder,TextEncoder} from 'util';
import DrawingSet from './DrawingSet';
import {readZipEntries} from './studio/planGeometry';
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
  skipped_levels:[{level:'Cubierta',reason:'sin recintos'}],omitted_elements:[],omitted_services:0,areas:{gross_m2:149.76,floors:[]},occupancy:{mode:'vivienda',persons:5,pending:[],proposed:{},uses:[]},omitted_labels:[],sheets:[sheet('A-01','Planta Primer piso'),sheet('A-02','Cortes')]};
const special=(code,title,specialty,specialty_title)=>({...sheet(code,title),specialty,specialty_title});
const specialties={project:'Casa',scale:50,paper:'A2',paper_mm:[594,420],omitted_elements:[],omitted_labels:[],absent_specialties:['Gas','Climatización'],unclassified_elements:3,
  sheets:[special('E-01','Fundaciones','estructura','Estructura'),special('E-02','Estructura, cielo de Piso 1','estructura','Estructura'),special('EL-01','Electricidad, Piso 1','electricidad','Electricidad')]};
const pack=(m,...extra)=>zip({'manifest.json':JSON.stringify(m),...Object.fromEntries([...extra,...m.sheets.flatMap(s=>[s.pdf,s.dxf,s.preview])].map(k=>[k,k]))});
const good=data=>({ok:true,status:200,blob:async()=>({arrayBuffer:async()=>data})}),bad=(status,detail)=>({ok:false,status,json:async()=>({detail})});
const onlyArchitecture=bad(422,'El modelo sólo trae arquitectura: no tiene vigas.');
const engine=(architecture,services)=>{global.fetch=jest.fn(async url=>url.includes('specialty')?services:architecture);};
const first=()=>good(pack(manifest,'juego-completo.pdf','superficies.csv')),second=()=>good(pack(specialties,'especialidades.pdf','cubicacion.csv'));
let live,blobs;
beforeEach(()=>{
  live=new Set();blobs=new Map();let n=0;
  URL.createObjectURL=jest.fn(b=>{const u='blob:'+n++;live.add(u);blobs.set(u,b);return u;});URL.revokeObjectURL=jest.fn(u=>live.delete(u));
  engine(first(),second());
});
const open=()=>render(<MemoryRouter><DrawingSet/></MemoryRouter>);
const load=()=>fireEvent.change(screen.getByLabelText('Modelo IFC'),{target:{files:[new File(['a'],'mi-casa.ifc')]}});
const go=(name='Dibujar los planos')=>fireEvent.click(screen.getByRole('button',{name}));
const calls=()=>global.fetch.mock.calls.map(([url,o])=>[url.split('/')[3],JSON.parse(o.body.get('options'))]);
const bytes=blob=>new Promise(done=>{const r=new FileReader();r.onload=()=>done(r.result);r.readAsArrayBuffer(blob);});

test('one model gives architecture and specialties, reviewed together and downloaded once',async()=>{
  const page=open();
  expect(screen.getByRole('button',{name:'Dibujar los planos'}).disabled).toBe(true);
  load();go();
  await screen.findByRole('img',{name:'Lámina A-01: Planta Primer piso'});
  await screen.findByRole('button',{name:'Descargar todo'});
  expect(calls()).toEqual([['drawing-set',{scale:'auto',paper:'auto',dimensions:true,sections:{}}],['specialty-set',{scale:'auto',paper:'auto',propose:{energy:'gas'}}]]);
  expect(screen.getAllByRole('group').map(g=>g.getAttribute('aria-label')).filter(Boolean)).toEqual(['Arquitectura','Estructura','Electricidad']);
  expect(screen.getByText('149,76 m²')).toBeTruthy();
  expect(screen.getByText(/nivel «Cubierta» \(sin recintos\)/)).toBeTruthy();
  expect(screen.getByText('El modelo no trae gas ni climatización.')).toBeTruthy();
  expect(screen.getByText(/3 elementos no dicen a qué sistema pertenecen/)).toBeTruthy();
  // Paging crosses from one set to the next.
  fireEvent.click(screen.getByRole('button',{name:'Siguiente'}));fireEvent.click(screen.getByRole('button',{name:'Siguiente'}));
  expect(screen.getByRole('img',{name:'Lámina E-01: Fundaciones'})).toBeTruthy();
  expect(screen.getByText('Lámina 3 de 5')).toBeTruthy();
  const click=jest.spyOn(HTMLAnchorElement.prototype,'click').mockImplementation(()=>{});
  fireEvent.click(screen.getByRole('button',{name:'Descargar todo'}));click.mockRestore();
  const files=await readZipEntries(await bytes([...blobs.values()].pop()));
  expect(files.size).toBe(3*5+2*3);
  expect(new TextDecoder().decode(files.get('especialidades/pdf/E-01.pdf'))).toBe('pdf/E-01.pdf');
  expect(JSON.parse(new TextDecoder().decode(files.get('arquitectura/manifest.json')))).toEqual(manifest);
  page.unmount();expect(live.size).toBe(1); // The download itself, released a minute later.
});

test('moving a section redraws the architecture only, and old files are not offered',async()=>{
  const page=open();load();go();await screen.findByRole('button',{name:'Descargar todo'});
  const cut=screen.getByLabelText("Corte A-A'");
  fireEvent.change(cut,{target:{value:'12'}});
  expect(screen.getByRole('button',{name:'Actualizar láminas'}).disabled).toBe(true);
  fireEvent.change(cut,{target:{value:'3,5'}});
  expect(screen.queryByRole('button',{name:'Descargar todo'})).toBeNull();
  go('Actualizar láminas');await screen.findByRole('button',{name:'Descargar todo'});
  expect(calls().slice(2)).toEqual([['drawing-set',{scale:'auto',paper:'auto',dimensions:true,sections:{A:3.5}}]]);
  // The occupancy load belongs to the architecture alone.
  fireEvent.change(screen.getByLabelText('Superficie útil de cada vivienda, en m²'),{target:{value:'60'}});
  go('Actualizar láminas');await screen.findByRole('button',{name:'Descargar todo'});
  expect(calls().slice(3)).toEqual([['drawing-set',{scale:'auto',paper:'auto',dimensions:true,occupancy:{mode:'vivienda',units:[60]},sections:{A:3.5}}]]);
  fireEvent.change(screen.getByLabelText('Propietario'),{target:{value:' Ana '}});
  go('Actualizar láminas');await screen.findByRole('button',{name:'Descargar todo'});
  expect(calls().slice(4).map(c=>c[0])).toEqual(['drawing-set','specialty-set']);
  expect(calls()[5][1]).toEqual({scale:'auto',paper:'auto',owner:'Ana',propose:{energy:'gas'}});
  page.unmount();expect(live.size).toBe(0);
});

test('a model with architecture only is complete, and says so',async()=>{
  engine(first(),onlyArchitecture);open();load();go();
  await screen.findByText(/Sin láminas de especialidades\. El modelo sólo trae arquitectura/);
  expect(screen.getByRole('button',{name:'Descargar todo'})).toBeTruthy();
  expect(screen.queryByRole('button',{name:'Reintentar'})).toBeNull();
});

test('a model whose architecture is refused still gives its specialties',async()=>{
  engine(bad(422,'Motor IFC ocupado.'),second());open();load();go();
  await screen.findByText(/Sin láminas de arquitectura\. Motor IFC ocupado\./);
  expect(screen.getByRole('img',{name:'Lámina E-01: Fundaciones'})).toBeTruthy();
  engine(first(),second());go('Reintentar');
  await screen.findByText('149,76 m²');expect(calls().map(c=>c[0])).toEqual(['drawing-set']);
});

test('a stopped engine keeps what was drawn and offers to finish',async()=>{
  engine(first(),{ok:false,status:503,json:async()=>{throw new Error();}});open();load();go();
  await screen.findByText(/El motor de planos no responde/);
  expect(screen.getByRole('img',{name:'Lámina A-01: Planta Primer piso'})).toBeTruthy();
  expect(screen.queryByRole('button',{name:'Descargar todo'})).toBeNull();
  engine(first(),second());go('Completar las láminas');
  await screen.findByRole('button',{name:'Descargar todo'});expect(calls().map(c=>c[0])).toEqual(['specialty-set']);
});

test('a refused model keeps the form and explains why',async()=>{
  engine(bad(422,'El modelo no declara niveles.'),bad(422,'Otro motivo.'));
  open();load();go();
  await screen.findByText('El modelo no declara niveles.');
  await waitFor(()=>expect(screen.getByRole('button',{name:'Dibujar los planos'}).disabled).toBe(false));
  expect(screen.getByText('mi-casa.ifc')).toBeTruthy();
});

test('a floor that cannot be measured is said, not hidden',async()=>{
  const areas={gross_m2:null,floors:[{level:'Piso 1',gross_m2:null,rooms:[],notes:['el contorno de muros no cierra']}]};
  engine(good(pack({...manifest,areas},'juego-completo.pdf','superficies.csv')),onlyArchitecture);
  open();load();go();
  await screen.findByText(/no se pudo calcular: en Piso 1, el contorno de muros no cierra\./);
});

test('a declared lot is sent with the architecture alone, and an unfinished one holds it back',async()=>{
  const site_context={angle_deg:0,building:[[[0,0],[10,0],[10,7],[0,7]]],ground_level:0,walls_box:[0,0,10,7],terrain:null};
  engine(good(pack({...manifest,site_context},'juego-completo.pdf','superficies.csv')),second());
  open();load();go();
  // The form stays closed until every set is drawn.
  await screen.findByRole('button',{name:'Descargar todo'});
  fireEvent.click(screen.getByRole('button',{name:'Agregar terreno'}));
  fireEvent.click(screen.getByLabelText('Con cotas'));
  expect(screen.getByRole('button',{name:'Actualizar láminas'}).disabled).toBe(true);
  [['Ancho (m)','20'],['Fondo (m)','30'],['Retiro izquierdo (m)','4'],['Retiro inferior (m)','7'],['Nivel de suelo natural (m)','0']].forEach(([l,value])=>fireEvent.change(screen.getByLabelText(l),{target:{value}}));
  go('Actualizar láminas');await screen.findByRole('button',{name:'Descargar todo'});
  expect(calls().slice(2).map(c=>c[0])).toEqual(['drawing-set']);
  expect(calls()[2][1].site.lot).toEqual([[-4,-7],[16,-7],[16,23],[-4,23]]);
});

test('a model made from a plan is drawn at once with proposed installations and lists what nobody confirmed',async()=>{
  const origin={source:'dwg',statements:[{text:'Altura de piso a cielo: 2,40 m',confirmed:false},{text:'Cubierta plana',confirmed:true}]};
  engine(good(pack({...manifest,origin},'juego-completo.pdf','superficies.csv')),second());
  const back=jest.fn();
  render(<MemoryRouter><DrawingSet model={{file:new File(['a'],'casa.ifc'),from:'casa.dwg',warnings:['Revisa la escalera.']}} onBack={back}/></MemoryRouter>);
  expect(await screen.findByText('Altura de piso a cielo: 2,40 m')).toBeTruthy();
  await screen.findByRole('button',{name:'Descargar todo'});expect(calls().map(c=>c[0])).toEqual(['drawing-set','specialty-set']);
  // Without a proposal such a model has nothing but architecture.
  fireEvent.click(screen.getByLabelText('Proponer las que el modelo no trae'));
  expect(screen.queryByRole('group',{name:'Estructura'})).toBeNull();expect(screen.getByRole('button',{name:'Descargar todo'})).toBeTruthy();expect(calls()).toHaveLength(2);
  expect(screen.queryByText('Cubierta plana')).toBeNull();expect(screen.queryByLabelText('Modelo IFC')).toBeNull();
  expect(screen.getByText('Construido desde casa.dwg.')).toBeTruthy();expect(screen.getByText('Revisa la escalera.')).toBeTruthy();
  fireEvent.click(screen.getByRole('button',{name:'Volver al plano'}));expect(back).toHaveBeenCalled();
});

test('proposed installations say what is left to the specialist, and a room without a known use can be told',async()=>{
  const rooms=[{id:'g1',number:'101',name:'Cocina',m2:9},{id:'g2',number:'102',name:'Sala X',m2:12}];
  const proposal={families:['agua_potable','electricidad'],energy:'gas',pending:{agua_potable:['Presión disponible.'],electricidad:['Puesta a tierra.','Caída de tensión.']},placed_fixtures:2,
    rooms:[{id:'g1',kinds:['cocina'],chosen:false},{id:'g2',kinds:[],chosen:false}]};
  engine(good(pack({...manifest,areas:{gross_m2:30,floors:[{level:'Piso 1',gross_m2:30,rooms,notes:[]}]}},'juego-completo.pdf','superficies.csv')),
    good(pack({...specialties,proposal},'especialidades.pdf','cubicacion.csv','instalaciones-propuestas.ifc')));
  open();load();go();await screen.findByRole('button',{name:'Descargar todo'});
  expect(screen.getByText(/Se trazaron agua potable y electricidad\. Nadie las ha calculado todavía\. 2 artefactos/)).toBeTruthy();
  expect(screen.getByText('Electricidad, 2 puntos')).toBeTruthy();expect(screen.getByText('Presión disponible.')).toBeTruthy();
  expect(screen.getByRole('link',{name:'Descargar la propuesta en IFC'}).getAttribute('download')).toBe('instalaciones-propuestas.ifc');
  const unknown=screen.getByLabelText('Qué es 102 Sala X');expect(unknown.getAttribute('aria-invalid')).toBe('true');
  fireEvent.change(unknown,{target:{value:'estar'}});go('Actualizar láminas');await screen.findByRole('button',{name:'Descargar todo'});
  expect(calls().slice(2)).toEqual([['specialty-set',{scale:'auto',paper:'auto',propose:{energy:'gas',rooms:{g2:'estar'}}}]]);
});

test('names that do not read as a dwelling can be corrected from the refusal',async()=>{
  const rooms=[{id:'g1',number:'',name:'Recinto 1',m2:9}];
  engine(good(pack({...manifest,areas:{gross_m2:30,floors:[{level:'Piso 1',gross_m2:30,rooms,notes:[]}]}},'juego-completo.pdf','superficies.csv')),bad(422,'La propuesta automática sirve para viviendas.'));
  open();load();go();await screen.findByText(/Sin láminas de especialidades\. La propuesta automática/);
  expect(screen.queryByRole('button',{name:'Reintentar'})).toBeNull();
  fireEvent.change(screen.getByLabelText('Qué es Recinto 1'),{target:{value:'cocina'}});
  engine(first(),second());go('Actualizar láminas');await screen.findByRole('button',{name:'Descargar todo'});
  expect(calls()).toEqual([['specialty-set',{scale:'auto',paper:'auto',propose:{energy:'gas',rooms:{g1:'cocina'}}}]]);
});
