import React from 'react';
import {MenuItem,Stack,TextField,Typography} from '@mui/material';

export const EMPTY_OCCUPANCY={mode:'auto',rooms:{},units:''};
const metres=v=>v.toLocaleString('es-CL',{minimumFractionDigits:2,maximumFractionDigits:2});
const areas=text=>text.split(/[;\s]+/).filter(Boolean).map(v=>Number(v.replace(',','.')));

export const badUnits=value=>areas(value.units).some(n=>!(n>=5&&n<=10000));
const badSeats=use=>typeof use==='object'&&!(Number.isInteger(use.seats)&&use.seats>0&&use.seats<=100000);
export const badOccupancy=value=>(value.mode!=='auto'||!!value.units)&&badUnits(value)||Object.values(value.rooms).some(badSeats);

// Only what the person changed travels; the engine proposes the rest.
export function occupancyOptions(value){
  const units=areas(value.units),rooms=value.mode==='vivienda'?{}:value.rooms;
  const data={...(value.mode!=='auto'?{mode:value.mode}:{}),...(Object.keys(rooms).length?{rooms}:{}),...(units.length?{units}:{})};
  return Object.keys(data).length?{occupancy:data}:{};
}

export default function OccupancyLoad({load,areas:schedule,value,onChange,disabled,stale}){
  const mode=value.mode==='auto'?load.mode:value.mode,byRoom=mode==='recintos';
  const groups=[...new Set(load.uses.map(u=>u.group))];
  const used=id=>{const own=value.rooms[id];return typeof own==='object'?'asientos':own||load.proposed[id]||'';};
  function choose(id,use){
    const rooms={...value.rooms};
    if(use==='asientos')rooms[id]={seats:0};else if(!use||use===load.proposed[id])delete rooms[id];else rooms[id]=use;
    onChange({...value,mode:'recintos',rooms});
  }
  const dwelling=schedule.floors.some(f=>f.rooms.some(r=>used(r.id)==='vivienda'));
  return <section><h2>Carga de ocupación</h2><Stack spacing={2}>
    <Typography variant="body2" color="text.secondary">{stale?'Actualiza las láminas para ver el nuevo total.':load.persons===null?`Falta para el total: ${load.pending.join('; ')}.`:<><strong className="load-total">{load.persons===1?'1 persona':`${load.persons.toLocaleString('es-CL')} personas`}</strong>, según la tabla del artículo 4.2.4 de la OGUC. El uso se propuso por el nombre de los recintos: revísalo.</>}</Typography>
    <TextField select size="small" label="Cómo se cuenta" value={mode} disabled={disabled} onChange={e=>onChange({...value,mode:e.target.value})}><MenuItem value="vivienda">Como vivienda</MenuItem><MenuItem value="recintos">Por el uso de cada recinto</MenuItem></TextField>
    {(!byRoom||dwelling||value.units)&&<TextField size="small" label="Superficie útil de cada vivienda, en m²" value={value.units} placeholder={!byRoom&&schedule.gross_m2?metres(schedule.gross_m2):'55; 55; 72,5'} InputLabelProps={{shrink:true}} disabled={disabled} error={badUnits(value)}
      helperText={badUnits(value)?'Escribe superficies de 5 a 10.000 m², separadas por punto y coma.':byRoom?'Sepáralas con punto y coma.':'Si es una sola, se usa la superficie edificada. Si son varias, sepáralas con punto y coma.'} onChange={e=>onChange({...value,mode,units:e.target.value})}/>}
    {byRoom&&<details className="set-details load-rooms" open={load.persons===null||undefined}><summary>Revisar el uso de cada recinto</summary>
      <Typography variant="body2" color="text.secondary">Los m² junto a cada uso son los que la norma asigna por persona. Circulaciones, baños y cocinas no suman.</Typography>
      {schedule.floors.map(f=><div key={f.level} role="group" aria-label={f.level}><h3>{f.level}</h3>{f.rooms.map(r=>{const use=used(r.id),name=[r.number!==r.name&&r.number,r.name].filter(Boolean).join(' ');return <div className="load-room" key={r.id}>
        <span>{name}<small>{metres(r.m2)} m²</small></span>
        <select aria-label={`Uso de ${name}`} value={use} disabled={disabled} aria-invalid={!use} onChange={e=>choose(r.id,e.target.value)}>
          {!use&&<option value="">Elegir uso</option>}
          <option value="no_suma">No suma</option><option value="vivienda">Parte de una vivienda</option><option value="asientos">Asientos fijos</option>
          {groups.map(g=><optgroup key={g} label={g}>{load.uses.filter(u=>u.group===g).map(u=><option key={u.key} value={u.key}>{u.name}, {u.m2_per_person.toLocaleString('es-CL')} m²</option>)}</optgroup>)}
        </select>
        {use==='asientos'&&<input aria-label={`Asientos de ${name}`} inputMode="numeric" placeholder="Número de asientos" disabled={disabled} value={value.rooms[r.id].seats||''} aria-invalid={badSeats(value.rooms[r.id])} onChange={e=>onChange({...value,mode:'recintos',rooms:{...value.rooms,[r.id]:{seats:Number(e.target.value.replace(/\D/g,''))}}})}/>}
      </div>;})}</div>)}
    </details>}
  </Stack></section>;
}
