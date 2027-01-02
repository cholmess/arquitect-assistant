import React,{useState} from 'react';
import {Button,MenuItem,TextField,Typography} from '@mui/material';
import {COMPASS,GROUNDS,levelled,number,place as read} from './siteDesignState';

const FIELD={size:'small',InputLabelProps:{shrink:true}},one=v=>v.toLocaleString('es-CL',{maximumFractionDigits:1});

// The ground of the lot: what is known of it and the three ways to tell its slope.
export default function Ground({brief,soil,away,place,busy,onLevels,onFlat}){
  const [slope,setSlope]=useState(''),[toward,setToward]=useState(''),[where,setWhere]=useState('');
  const has=levelled(brief),pct=number(slope),at=read(where),zoned=!!away&&Math.abs(away[1])>3.5e6;
  const state=!has?'sin niveles, se supone plano':`${GROUNDS[brief.relief_kind]||'según los niveles de los vértices'}${soil?`, ${one(soil.slope_pct)} % en promedio y ${one(soil.high_m-soil.low_m)} m de desnivel`:''}`;
  return <details className="design-data"><summary>Suelo: {state}</summary>
    <div className="design-ways">
      <div><p><strong>Topografía.</strong> Carga el plano DWG o DXF con sus curvas de nivel o puntos con cota. Es lo más preciso. Un KML o KMZ de Google Earth ubica el terreno, pero casi nunca trae alturas.</p></div>
      <div><p><strong>Pendiente pareja.</strong> Si sólo conoces la pendiente general.</p>
        <div className="design-controls"><TextField {...FIELD} label="Pendiente (%)" value={slope} disabled={busy} error={Number.isNaN(pct)||pct>100} inputProps={{inputMode:'decimal',maxLength:5}} onChange={e=>setSlope(e.target.value)}/>
          <TextField {...FIELD} select label="Baja hacia el" value={toward} disabled={busy} onChange={e=>setToward(e.target.value)}>{COMPASS.map(c=><MenuItem key={c} value={c}>{c}</MenuItem>)}</TextField>
          <Button variant="outlined" disabled={busy||!(pct>=0&&pct<=100)||pct===null||!toward} onClick={()=>onLevels({slope_pct:pct,toward})}>Usar esta pendiente</Button></div></div>
      <div><p><strong>Estimar con datos públicos.</strong> Una medida cada 30 m aproximadamente: sirve para una primera idea, no para proyectar.</p>
        <div className="design-controls">
          {place&&<Button variant="outlined" disabled={busy} onClick={()=>onLevels(place)}>Estimar en el lugar del archivo</Button>}
          {zoned&&[19,18].map(z=><Button key={z} variant="outlined" disabled={busy} onClick={()=>onLevels({zone:z,away})}>Coordenadas del plano, huso {z}</Button>)}
          {!place&&<><TextField {...FIELD} className="is-wide" label="Latitud y longitud del centro" placeholder="-33.0153, -71.5500" value={where} disabled={busy} error={!!where.trim()&&!at} inputProps={{maxLength:60}} onChange={e=>setWhere(e.target.value)}/>
          <Button variant="outlined" disabled={busy||!at} onClick={()=>onLevels(at)}>Estimar</Button></>}</div>
        <Typography variant="caption" color="text.secondary">Al estimar, la zona del terreno se consulta en un servicio público de mapas alojado en Amazon. No se envían el contorno ni el proyecto.</Typography></div>
      {has&&<div><Button disabled={busy} onClick={onFlat}>Suponer el terreno plano</Button></div>}
    </div></details>;
}
