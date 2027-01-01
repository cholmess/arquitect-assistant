import React from 'react';
import {Button,Checkbox,FormControlLabel,TextField,Typography} from '@mui/material';

// The corrections of one problem. Approving one leaves out its alternatives.
export default function PermitProposal({proposals,picked,values,busy,onPick,onValue,onForm,onModel}){
  return <div className="permit-proposals">{proposals.map(p=>{
    if(p.kind==='form')return <Button key={p.id} size="small" variant="outlined" disabled={busy} onClick={()=>onForm(p.target)}>{p.label}</Button>;
    if(p.kind==='manual')return <div key={p.label} className="permit-manual"><p><strong>{p.label}.</strong> {p.detail}</p>{onModel&&<Button component="label" size="small" disabled={busy}>Subir el modelo corregido<input type="file" hidden accept=".ifc" aria-label="Modelo corregido" onChange={e=>{const f=e.target.files[0];e.target.value='';if(f)onModel(f);}}/></Button>}</div>;
    if(p.kind==='input')return <TextField key={p.id} size="small" label={p.label} value={values[p.id]||''} disabled={busy} InputLabelProps={{shrink:true}} inputProps={{maxLength:p.ops[0].op==='detail'?80:60}} onChange={e=>onValue(p,e.target.value)}/>;
    return <div key={p.id}><FormControlLabel control={<Checkbox size="small" checked={!!picked[p.id]} disabled={busy} onChange={e=>onPick(p,e.target.checked,proposals)}/>} label={p.label}/>{p.detail&&<Typography variant="body2" color="text.secondary" className="permit-why">{p.detail}</Typography>}</div>;
  })}</div>;
}
