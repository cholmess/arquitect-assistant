// What the architect declared in Cabidas, kept in this tab for the site plan.
const KEY='edivetra:terreno';
const NUMBERS=['width','depth','street','front','angle','setback','height_m','far','occupancy_pct'];
export function keepForSite(values){
  try{sessionStorage.setItem(KEY,JSON.stringify({...readForSite(),...values}));}catch{/* the form can still be filled in by hand */}
}
export function readForSite(){
  try{
    const saved=JSON.parse(sessionStorage.getItem(KEY))||{};
    const out=Object.fromEntries(NUMBERS.filter(k=>Number.isFinite(saved[k])).map(k=>[k,saved[k]]));
    if(typeof saved.source==='string'&&saved.source)out.source=saved.source.slice(0,120);
    return out;
  }catch{return {};}
}
