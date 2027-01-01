import React,{useCallback,useState} from 'react';
import {fireEvent,render,screen} from '@testing-library/react';
import SiteForm from './SiteForm';
import {BLANK,newSide,siteOptions} from './studio/siteOptions';
import {keepForSite,readForSite} from './studio/siteHandoff';

const context={angle_deg:0,building:[[[0,0],[10,0],[10,7],[0,7]]],ground_level:-.15,walls_box:[0,0,10,7],terrain:null};
const sides=[newSide('calle'),newSide('vecino'),newSide('vecino'),newSide('vecino')];
const rectangle={...BLANK,width:'19',depth:'20,5',left:'4',below:'7',ground:'0'};
beforeEach(()=>sessionStorage.clear());

test('a rectangle is placed from the walls, also when the building is turned',()=>{
  expect(siteOptions(rectangle,sides,context).site.lot).toEqual([[-4,-7],[15,-7],[15,13.5],[-4,13.5]]);
  expect(siteOptions(rectangle,sides,{...context,angle_deg:90}).site.lot[1]).toEqual([7,15]);
  expect(siteOptions(rectangle,sides,{...context,walls_box:null}).error).toMatch('por vértices');
});

test('corners keep decimal commas and carry their level',()=>{
  const form={...BLANK,shape:'points',points:'0; 0; 0,5\n20,5\t0\t0\n20 30 1\n'};
  expect(siteOptions(form,sides,context).site).toMatchObject({ground:'vertices',lot:[[0,0,.5],[20.5,0,0],[20,30,1]]});
  expect(siteOptions({...form,points:'0; 0\n1; 1; 2\n3; 3'},sides,context).error).toMatch('tres vértices');
});

test('nothing is assumed: only what was written is sent, and mistakes are named',()=>{
  const {site}=siteOptions(rectangle,sides,context);
  expect(site).toEqual({lot:site.lot,ground:0,single_family:false,edges:[{kind:'calle'},{kind:'vecino'},{kind:'vecino'},{kind:'vecino'}]});
  expect(siteOptions({...rectangle,ground:''},sides,context).error).toBe('Falta el nivel de suelo natural.');
  expect(siteOptions({...rectangle,angle:'95'},sides,context).error).toBe('Revisa la rasante.');
  expect(siteOptions(rectangle,[{...sides[0],width:'doce'},...sides.slice(1)],context).error).toMatch('lado 1-2');
  // A width written before the side stopped being a street is not sent.
  expect(siteOptions(rectangle,[{...sides[0],kind:'vecino',width:'12',walk:'3'},...sides.slice(1)],context).site).toEqual({...site,edges:site.edges.map(()=>({kind:'vecino'}))});
});

let last;
function Page(props){const [,set]=useState(null);return <SiteForm context={context} onChange={useCallback(v=>{last=v;set(v);},[])} {...props}/>;}

test('values reviewed in Cabidas fill the form and can be corrected',()=>{
  keepForSite({width:19,depth:20,street:12,front:3,angle:70,setback:4,source:'CIP 12'});keepForSite({height_m:7.5,far:.8,occupancy_pct:40});
  render(<Page/>);
  expect(last).toEqual({site:null,error:''});
  fireEvent.click(screen.getByRole('button',{name:'Agregar terreno'}));
  expect(last.error).toBe('Completa las medidas del terreno.');
  ['Retiro izquierdo (m)','Retiro inferior (m)','Nivel de suelo natural (m)'].forEach(l=>fireEvent.change(screen.getByLabelText(l),{target:{value:'2'}}));
  expect(last.site).toMatchObject({angle_deg:70,source:'CIP 12',limits:{height_m:7.5,far:.8,occupancy_pct:40},edges:[{kind:'calle',width_m:12,setback_m:3},{kind:'vecino',setback_m:4},{},{}]});
  fireEvent.change(screen.getByLabelText('Acceso peatonal a (m), lado 1-2'),{target:{value:'1,5'}});
  expect(last.site.accesses).toEqual([{edge:0,at_m:1.5,kind:'peatonal'}]);
  fireEvent.click(screen.getByRole('button',{name:'Quitar terreno'}));
  expect(last).toEqual({site:null,error:''});
});

test('damaged storage is ignored',()=>{
  sessionStorage.setItem('edivetra:terreno','{"width":"x","source":5');expect(readForSite()).toEqual({});
  sessionStorage.setItem('edivetra:terreno','{"width":"x","source":5}');expect(readForSite()).toEqual({});
});
