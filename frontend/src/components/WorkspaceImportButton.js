import React,{useRef} from 'react';
import {Button} from '@mui/material';

// Native button activation (including Space/Enter) opens a single file input.
// The existing input label remains usable by assistive tooling and smoke tests.
export default function WorkspaceImportButton({label,onFile,disabled=false}){
 const input=useRef(null);
 return <>
  <Button variant="outlined" color="inherit" disabled={disabled} onClick={()=>input.current?.click()}>{label}</Button>
  <input ref={input} hidden type="file" accept=".json" aria-label={label} disabled={disabled}
   onChange={e=>{const f=e.target.files?.[0];e.target.value='';onFile(f);}}/>
 </>;
}
