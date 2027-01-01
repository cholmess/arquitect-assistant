import React,{useRef} from 'react';
import {Button} from '@mui/material';

// Native button + deliberate trusted keyboard activation opens one file input.
// Open on keydown while transient user activation is present, and suppress the
// native duplicate click on keyup/default Enter. Mouse/AT click remains native.
// The existing input label remains usable by assistive tooling and smoke tests.
export default function WorkspaceImportButton({label,onFile,disabled=false,variant="outlined",size="medium"}){
 const input=useRef(null);
 const open=()=>{if(!disabled&&input.current&&!input.current.disabled)input.current.click();};
 function keyboard(e){
  if(e.key!==' '&&e.key!=='Enter')return;
  e.preventDefault();
  if(!e.repeat)open();
 }
 return <>
  <Button component="button" type="button" variant={variant} size={size} color="inherit" disabled={disabled} onKeyDown={keyboard} onClick={open}>{label}</Button>
  <input ref={input} hidden type="file" accept=".json" aria-label={label} disabled={disabled}
   onChange={e=>{const f=e.target.files?.[0];e.target.value='';onFile(f);}}/>
 </>;
}
