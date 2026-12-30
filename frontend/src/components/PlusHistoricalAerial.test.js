import '@testing-library/jest-dom';
import {render,screen,fireEvent,waitFor,act} from '@testing-library/react';
import {createHash} from 'crypto';
import fs from 'fs';
import path from 'path';
import PlusHistoricalAerial from './PlusHistoricalAerial';

const mounted=path.resolve(__dirname,'../../public/examples/oam-historical-preview/plaza-preview.jpg');
const source=path.resolve(__dirname,'../../../examples/edivetra-plus-public/oam-historical-preview/plaza-preview.jpg');
const original=fs.readFileSync(source);
const exact=new Uint8Array(original);
const expected='d6a8c50490440017439c795d296ee3a64e7e4d5f80930a06b9f5559c9907c66e';
let oldFetch,oldCrypto,oldCreate,oldRevoke;
const open=()=>fireEvent.click(screen.getByRole('button',{name:'Ver referencia histórica local'}));
function response(raw=exact,{length=String(raw.length),type='image/jpeg',ok=true}={}){
  const read=jest.fn().mockResolvedValueOnce({value:raw.slice(0,50000),done:false})
    .mockResolvedValueOnce({value:raw.slice(50000),done:false}).mockResolvedValue({done:true});
  return {ok,headers:{get:k=>k==='content-type'?type:k==='content-length'?length:null},
    body:{getReader:()=>({read,cancel:jest.fn().mockResolvedValue(),releaseLock:jest.fn()})}};
}
beforeEach(()=>{
  oldFetch=global.fetch;oldCrypto=Object.getOwnPropertyDescriptor(global,'crypto');
  oldCreate=URL.createObjectURL;oldRevoke=URL.revokeObjectURL;
  global.fetch=jest.fn().mockImplementation(async()=>response());
  Object.defineProperty(global,'crypto',{configurable:true,value:{subtle:{digest:jest.fn(async(alg,bytes)=>new Uint8Array(createHash('sha256').update(bytes).digest()).buffer)}}});
  URL.createObjectURL=jest.fn(()=> 'blob:historical');
  URL.revokeObjectURL=jest.fn();
});
afterEach(()=>{
  global.fetch=oldFetch;
  if(oldCrypto)Object.defineProperty(global,'crypto',oldCrypto);else delete global.crypto;
  URL.createObjectURL=oldCreate;URL.revokeObjectURL=oldRevoke;
});

test('static copy is byte-exact and pinned publicly attributed derivative',()=>{
  expect(fs.readFileSync(mounted).equals(original)).toBe(true);
  expect(original.length).toBe(204701);
  for(const name of ['README.md','manifest.json'])
    expect(fs.readFileSync(path.join(path.dirname(mounted),name)).equals(fs.readFileSync(path.join(path.dirname(source),name)))).toBe(true);
  expect(createHash('sha256').update(original).digest('hex')).toBe(expected);
});
test('explicit opt-in, same-origin bytes only, date and limitations visible, revoke on hide',async()=>{
  render(<PlusHistoricalAerial/>);
  expect(global.fetch).not.toHaveBeenCalled();
  expect(screen.queryByRole('img')).not.toBeInTheDocument();
  expect(screen.getByText(/No corresponde a un sitio candidato/)).toBeVisible();
  expect(screen.getByText(/22 de octubre de 2023/)).toBeVisible();
  expect(screen.getByRole('link',{name:'CC BY 4.0'})).toHaveAttribute('href','https://creativecommons.org/licenses/by/4.0/');
  open();await screen.findByRole('img');
  expect(global.fetch).toHaveBeenCalledTimes(1);
  expect(global.fetch).toHaveBeenCalledWith('/examples/oam-historical-preview/plaza-preview.jpg',expect.objectContaining({redirect:'error',mode:'same-origin',credentials:'omit',cache:'no-store'}));
  expect(screen.getByRole('img')).toHaveAttribute('src','blob:historical');
  expect(URL.createObjectURL.mock.calls[0][0].size).toBe(204701);
  fireEvent.click(screen.getByRole('button',{name:'Ocultar referencia histórica'}));
  expect(URL.revokeObjectURL).toHaveBeenCalledWith('blob:historical');
  expect(screen.queryByRole('img')).not.toBeInTheDocument();
});
test.each(['modified','short','oversized','mime','status'])('fails closed on %s bytes/transport',async kind=>{
  let raw=exact.slice(),options={};
  if(kind==='modified')raw[0]^=1;
  if(kind==='short')raw=raw.slice(1);
  if(kind==='oversized'){raw=new Uint8Array(exact.length+1);raw.set(exact);options.length=String(exact.length);}
  if(kind==='mime')options.type='text/html';
  if(kind==='status')options.ok=false;
  global.fetch.mockResolvedValueOnce(response(raw,options));
  render(<PlusHistoricalAerial/>);open();
  await screen.findByRole('alert');
  expect(URL.createObjectURL).not.toHaveBeenCalled();
  expect(screen.queryByRole('img')).not.toBeInTheDocument();
});
test('cancel or unmount does not render late response; revoke successful image on unmount',async()=>{
  let finish;
  global.fetch.mockImplementationOnce(()=>new Promise(r=>{finish=r;}));
  const first=render(<PlusHistoricalAerial/>);open();
  fireEvent.click(screen.getByRole('button',{name:'Cancelar carga'}));
  expect(global.fetch.mock.calls[0][1].signal.aborted).toBe(true);
  await act(async()=>finish(response()));
  expect(screen.queryByRole('img')).not.toBeInTheDocument();
  expect(URL.createObjectURL).not.toHaveBeenCalled();
  open();await screen.findByRole('img');first.unmount();
  expect(URL.revokeObjectURL).toHaveBeenCalledWith('blob:historical');
  global.fetch.mockImplementationOnce(()=>new Promise(r=>{finish=r;}));
  const second=render(<PlusHistoricalAerial/>);open();second.unmount();
  expect(global.fetch.mock.calls[2][1].signal.aborted).toBe(true);
  await act(async()=>finish(response()));
  expect(URL.createObjectURL).toHaveBeenCalledTimes(1);
});

test('cannot render without SubtleCrypto and revokes an image decode failure',async()=>{
  const {unmount}=render(<PlusHistoricalAerial/>);
  const crypto=global.crypto;
  Object.defineProperty(global,'crypto',{configurable:true,value:{}});
  open();await screen.findByRole('alert');
  expect(URL.createObjectURL).not.toHaveBeenCalled();
  Object.defineProperty(global,'crypto',{configurable:true,value:crypto});
  open();const img=await screen.findByRole('img');
  fireEvent.error(img);
  await screen.findByRole('alert');
  expect(URL.revokeObjectURL).toHaveBeenCalledWith('blob:historical');
  expect(screen.queryByRole('img')).not.toBeInTheDocument();
  unmount();
});
