import React from 'react';
import {Typography} from '@mui/material';

const Few=({title,rows})=>!!rows.length&&<><dt>{title}</dt><dd>{rows.slice(0,8).map(t=><span key={t}>{t}</span>)}{rows.length>8&&<span>y {rows.length-8} más</span>}</dd></>;

// What a correction or a new model moved, against the last download or the version before.
export default function PermitChanges({changes,issued}){
  if(!changes)return null;
  const {sheets,gone,same,none}=changes,name=s=>`${s.code} ${s.title}`;
  return <section aria-label="Qué cambió"><h2>Qué cambió {issued?'desde tu última descarga':'desde la versión anterior'}</h2>
    {none?<Typography variant="body2" color="text.secondary">{issued?'Nada. Las láminas que descargaste siguen vigentes.':'Nada. Las láminas son las mismas.'}</Typography>:<>
      <Typography variant="body2">{sheets.length?`${sheets.length===1?'Cambió 1 lámina':`Cambiaron ${sheets.length} láminas`}${same?` y ${same===1?'1 sigue igual':`${same} siguen iguales`}`:''}.${issued?' Reemplaza las que ya entregaste.':''}`:'Las láminas siguen iguales.'}</Typography>
      <dl className="permit-changes"><Few title="Láminas" rows={sheets.map(s=>name(s)+(s.added?', nueva':''))}/><Few title="Ya no están" rows={gone.map(name)}/><Few title="Superficies" rows={changes.figures}/><Few title="Resuelto" rows={changes.solved}/><Few title="Apareció" rows={changes.fresh}/></dl>
    </>}
  </section>;
}
