import React from 'react';
import {Box,Checkbox,FormControlLabel,MenuItem,Stack,TextField,Typography} from '@mui/material';

export const PROPOSE={on:true,energy:'gas',rooms:{}};
const KINDS=[['dormitorio','Dormitorio'],['estar','Estar o comedor'],['estudio','Estudio'],['cocina','Cocina'],['bano','Baño'],['medio_bano','Baño de visitas'],['lavadero','Lavadero o logia'],
  ['circulacion','Circulación'],['guardado','Clóset o bodega'],['garage','Estacionamiento'],['exterior','Exterior']];
const NAMES=Object.fromEntries(KINDS);
const TITLES={agua_potable:'Agua potable',alcantarillado:'Alcantarillado',gas:'Gas',electricidad:'Electricidad',climatizacion:'Climatización'};
const metres=v=>v.toLocaleString('es-CL',{minimumFractionDigits:2,maximumFractionDigits:2});
const list=names=>names.length>1?names.slice(0,-1).join(', ')+' y '+names[names.length-1]:names[0];

export const proposeOptions=({on,energy,rooms})=>on?{propose:{energy,...(Object.keys(rooms).length?{rooms}:{})}}:{};

// floors: the rooms the architecture measured. refused: the engine could not propose, which is often a matter of names.
export default function Installations({value,onChange,floors,proposal,refused,disabled}){
  const read=Object.fromEntries((proposal?.rooms||[]).map(r=>[r.id,r]));
  const unknown=(proposal?.rooms||[]).filter(r=>!r.kinds.length).length;
  const choose=(id,kind)=>{const rooms={...value.rooms};if(kind)rooms[id]=kind;else delete rooms[id];onChange({...value,rooms});};
  const guessed=r=>{
    const own=read[r.id];
    if(!own||own.chosen)return 'Según su nombre';
    return own.kinds.length?`Por su nombre: ${list(own.kinds.map(k=>NAMES[k].toLowerCase()))}`:'Elegir uso';
  };
  return <section><h2>Instalaciones</h2><Stack spacing={2}>
    <FormControlLabel className="set-dimensions" control={<Checkbox size="small" checked={value.on} disabled={disabled} onChange={e=>onChange({...value,on:e.target.checked})}/>} label="Proponer las que el modelo no trae"/>
    {value.on&&<>
      <Typography variant="body2" color="text.secondary">Para viviendas: agua, alcantarillado, gas, electricidad y climatización. Es un primer trazado que cada especialista corrige, calcula y firma.</Typography>
      <TextField select size="small" label="Cocina y agua caliente" value={value.energy} disabled={disabled} onChange={e=>onChange({...value,energy:e.target.value})}><MenuItem value="gas">A gas</MenuItem><MenuItem value="electric">Eléctricas</MenuItem></TextField>
      {!!floors?.some(f=>f.rooms.length)&&(proposal?.rooms||refused)&&<details className="set-details load-rooms" open={!!unknown||refused||undefined}><summary>Revisar qué es cada recinto</summary>
        {!!unknown&&<Typography variant="body2">{unknown===1?'Falta el uso de un recinto: por ahora sólo lleva luz.':`Falta el uso de ${unknown} recintos: por ahora sólo llevan luz.`}</Typography>}
        {floors.map(f=><div key={f.level} role="group" aria-label={`Recintos de ${f.level}`}><h3>{f.level}</h3>{f.rooms.map(r=>{const name=[r.number!==r.name&&r.number,r.name].filter(Boolean).join(' ')||'Sin nombre';return <div className="load-room" key={r.id}>
          <span>{name}<small>{metres(r.m2)} m²</small></span>
          <select aria-label={`Qué es ${name}`} value={value.rooms[r.id]||''} disabled={disabled} aria-invalid={!value.rooms[r.id]&&!!read[r.id]&&!read[r.id].kinds.length} onChange={e=>choose(r.id,e.target.value)}>
            <option value="">{guessed(r)}</option>{KINDS.map(([key,text])=><option key={key} value={key}>{text}</option>)}
          </select>
        </div>;})}</div>)}
      </details>}
    </>}
  </Stack></section>;
}

export function ProposalReview({proposal,model}){
  if(!proposal?.families.length)return null;
  return <section><h2>Instalaciones propuestas</h2><Stack spacing={1.5}>
    <Typography variant="body2">Se trazaron {list(proposal.families.map(f=>TITLES[f].toLowerCase()))}. Nadie las ha calculado todavía.{proposal.placed_fixtures>0&&` ${proposal.placed_fixtures===1?'Un artefacto sanitario no estaba en el modelo y se ubicó solo':`${proposal.placed_fixtures} artefactos sanitarios no estaban en el modelo y se ubicaron solos`}.`}</Typography>
    {model&&<Typography className="set-areas"><a href={model} download="instalaciones-propuestas.ifc">Descargar la propuesta en IFC</a></Typography>}
    <Box><Typography variant="body2"><strong>Lo que le queda al especialista:</strong></Typography>
      {proposal.families.filter(f=>proposal.pending[f]?.length).map(f=><details key={f} className="set-details"><summary>{TITLES[f]}, {proposal.pending[f].length} {proposal.pending[f].length===1?'punto':'puntos'}</summary><ul className="set-assumed">{proposal.pending[f].map(t=><li key={t}>{t}</li>)}</ul></details>)}</Box>
  </Stack></section>;
}
