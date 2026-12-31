import React,{useState} from 'react';
import {Alert,Box,Button,Checkbox,FormControlLabel,LinearProgress,MenuItem,Paper,Stack,TextField,Typography} from '@mui/material';
const API='/api/v1/cad-base/office-titleblock/';
const BLOCK_SCHEMA='office-native-titleblock/v1';
const FLAT_SCHEMA='office-native-titleblock-flat/v1';
const roles={project_code:'Código proyecto',project_title:'Nombre proyecto',office:'Oficina',sheet_id:'Código lámina',title:'Título',revision:'Revisión',date:'Fecha',prepared_by:'Preparado por',discipline:'Disciplina',level:'Nivel',scale:'Escala',purpose:'Propósito'};
const geometries=new Set(['LINE','LWPOLYLINE','CIRCLE','ARC']);

function NativePreview({proposal}){
  const t=proposal.template,[w,h]=t.paper_mm;
  const off=[t.insertion_mm[0]-t.block_base[0],t.insertion_mm[1]-t.block_base[1]];
  const pt=a=>[a[0]+off[0],h-(a[1]+off[1])];
  const points=ps=>ps.map(a=>pt(a).join(',')).join(' ');
  const geom=t.entities.filter(e=>geometries.has(e.kind)),text=t.entities.filter(e=>!geometries.has(e.kind));
  const bounds=geom.flatMap(e=>e.kind==='LINE'?[pt(e.start),pt(e.end)]:e.kind==='LWPOLYLINE'?e.points.map(pt):[pt([e.center[0]-e.radius,e.center[1]-e.radius]),pt([e.center[0]+e.radius,e.center[1]+e.radius])]);
  const xs=bounds.map(a=>a[0]),ys=bounds.map(a=>a[1]);
  const box=bounds.length?[Math.min(...xs)-5,Math.min(...ys)-5,Math.max(...xs)-Math.min(...xs)+10,Math.max(...ys)-Math.min(...ys)+10]:[0,0,w,h];
  const stroke={stroke:'#455a64',strokeWidth:.35,fill:'none'};
  return <Box sx={{border:'1px solid #cfd8dc',borderRadius:1,overflow:'hidden',bgcolor:'#fff'}}>
    <Typography variant="caption" sx={{p:1,display:'block',color:'text.secondary'}}>Mapa documental aproximado · mm · no prueba tipografía o ajuste en celdas</Typography>
    <svg aria-label="Vista aproximada de viñeta confirmable" viewBox={box.join(' ')} width="100%" style={{maxHeight:440}}>
      {geom.map(e=>{
        if(e.kind==='LINE'){const a=pt(e.start),b=pt(e.end);return <line key={e.source_handle} x1={a[0]} y1={a[1]} x2={b[0]} y2={b[1]} {...stroke}/>;}
        if(e.kind==='LWPOLYLINE')return e.closed?<polygon key={e.source_handle} points={points(e.points)} {...stroke}/>:<polyline key={e.source_handle} points={points(e.points)} {...stroke}/>;
        if(e.kind==='CIRCLE'){const a=pt(e.center);return <circle key={e.source_handle} cx={a[0]} cy={a[1]} r={e.radius} {...stroke}/>;}
        const delta=((e.end_angle-e.start_angle)%360+360)%360||360;
        const path=Array.from({length:25},(_,i)=>{const a=(e.start_angle+i*delta/24)*Math.PI/180;return [e.center[0]+e.radius*Math.cos(a),e.center[1]+e.radius*Math.sin(a)];});
        return <polyline key={e.source_handle} points={points(path)} {...stroke}/>;
      })}
      {text.map(e=>{const a=pt(e.align_point||e.insert);
        return <text key={e.source_handle} x={a[0]} y={a[1]} fontSize={e.height} fill={e.kind==='ATTDEF'?'#1976d2':'#263238'}
          textAnchor={['start','middle','end'][e.halign]||'start'} transform={`rotate(${-e.rotation} ${a[0]} ${a[1]})`}>{e.kind==='ATTDEF'?e.value:e.text}</text>;})}
    </svg>
  </Box>;
}

export default function OfficeNativeTitleblock({onUse,onInvalidate,disabled=false}={}){
  const [file,setFile]=useState(null),[catalog,setCatalog]=useState(null),[mode,setMode]=useState('block'),
    [candidate,setCandidate]=useState(''),[layout,setLayout]=useState(''),[layer,setLayer]=useState(''),[flat,setFlat]=useState(null),
    [geom,setGeom]=useState([]),[labels,setLabels]=useState([]),[bindings,setBindings]=useState({}),[query,setQuery]=useState(''),
    [paper,setPaper]=useState(false),[neutral,setNeutral]=useState(false),[fonts,setFonts]=useState(false),[xdata,setXdata]=useState(false),
    [proposal,setProposal]=useState(null),[request,setRequest]=useState(null),[reviewed,setReviewed]=useState(false),
    [busy,setBusy]=useState(false),[error,setError]=useState('');
  const clearPreview=()=>{onInvalidate?.();setProposal(null);setRequest(null);setReviewed(false);setError('');};
  const clearSelection=()=>{setGeom([]);setLabels([]);setBindings({});setQuery('');setPaper(false);setNeutral(false);setFonts(false);setXdata(false);clearPreview();};
  const clearAll=()=>{setCatalog(null);setCandidate('');setLayout('');setLayer('');setFlat(null);clearSelection();};
  const selectedBlock=catalog?.candidates.find(c=>c.insert_handle===candidate);
  const selectedLayout=catalog?.flat_layouts.find(c=>c.layout===layout);
  const eligible=mode==='block'?selectedBlock?.candidate_flat_block:flat?.layout===layout&&flat?.layer===layer;
  const selectedFields=Object.values(bindings).filter(f=>f.role);
  const ready=!!eligible&&paper&&neutral&&(mode==='block'||geom.length>0)&&selectedFields.length>0&&
    selectedFields.every(f=>f.tag.trim()&&f.value.trim())&&new Set(selectedFields.map(f=>f.role)).size===selectedFields.length&&
    new Set(selectedFields.map(f=>f.tag.toUpperCase())).size===selectedFields.length;
  const makeRequest=()=>{
    const base={source_sha256:catalog.source_sha256,layout:mode==='block'?selectedBlock.layout:layout,
      static_text_handles:labels,confirm_blank_stationery:neutral,confirm_paper_mm:paper};
    if(mode==='block')return {...base,schema:BLOCK_SCHEMA,insert_handle:candidate,fields:selectedFields.map(({tag,role,value})=>({tag,role,value}))};
    return {...base,schema:FLAT_SCHEMA,geometry_handles:geom,fields:selectedFields,
      confirm_standard_font_substitution:fonts,confirm_discard_xdata:xdata};
  };
  async function run(action){
    setBusy(true);setError('');if(action!=='export')onInvalidate?.();
    try{
      const f=new FormData();f.append('file',file);
      if(action==='flat-catalog'){f.append('layout',layout);f.append('layer',layer);}
      if(action==='preview'){
        const r=makeRequest();f.append('request',JSON.stringify(r));setRequest(r);setProposal(null);setReviewed(false);
      }
      if(action==='export'){f.append('request',JSON.stringify(request));f.append('confirmation_sha256',proposal.confirmation_sha256);}
      const r=await fetch(API+action,{method:'POST',body:f});
      if(!r.ok){const e=await r.json();throw new Error(typeof e.detail==='string'?e.detail:'No se pudo procesar la viñeta.');}
      if(action==='catalog'){const c=await r.json();clearAll();setCatalog(c);setMode(c.candidates.some(x=>x.candidate_flat_block)?'block':'flat');}
      else if(action==='flat-catalog'){const c=await r.json();clearSelection();setFlat(c);}
      else if(action==='preview')setProposal(await r.json());
      else{const u=URL.createObjectURL(await r.blob()),a=document.createElement('a');a.href=u;a.download='vineta-nativa-documental.zip';a.click();setTimeout(()=>URL.revokeObjectURL(u),1000);}
    }catch(e){setError(e.message);}finally{setBusy(false);}
  }
  const filtered=(rows=[])=>rows.filter(r=>JSON.stringify(r).toLowerCase().includes(query.toLowerCase()));
  const toggle=(set,v)=>{set(old=>old.includes(v)?old.filter(x=>x!==v):[...old,v]);clearPreview();};
  const changeBinding=(handle,patch)=>{
    if(mode==='flat'&&patch.role)setLabels(v=>v.filter(x=>x!==handle));
    setBindings(prev=>({...prev,[handle]:{source_handle:handle,tag:mode==='flat'?'F_'+handle:handle,role:'',value:'',...prev[handle],...patch}}));
    clearPreview();
  };
  function field(handle,tag,sourceText){
    const binding=bindings[handle]||{tag,role:'',value:''};
    return <Paper key={handle} variant="outlined" sx={{p:1.5}}><Stack spacing={1}>
      <Typography variant="body2">{mode==='flat'?handle+' · '+sourceText:tag}</Typography>
      <Stack direction={{xs:'column',sm:'row'}} spacing={1}>
        <TextField select fullWidth label={'Rol explícito '+handle} value={binding.role} disabled={busy} onChange={e=>changeBinding(handle,{role:e.target.value})}>
          <MenuItem value="">No trasladar este campo</MenuItem>{Object.entries(roles).map(([k,v])=><MenuItem value={k} key={k}>{v}</MenuItem>)}
        </TextField>
        {binding.role&&<>{mode==='flat'&&<TextField label={'Tag DXF '+handle} value={binding.tag} disabled={busy} onChange={e=>changeBinding(handle,{tag:e.target.value})}/>}
          <TextField fullWidth label={'Nuevo valor '+handle} value={binding.value} disabled={busy} onChange={e=>changeBinding(handle,{value:e.target.value})}/></>}
      </Stack>
    </Stack></Paper>;
  }
  return <fieldset disabled={disabled} style={{border:0,margin:0,padding:0,minWidth:0}}><Stack spacing={3}>
    <Box className="tool-head"><Typography component="h1" variant="h4">Reutilizar viñeta CAD nativa de oficina</Typography><Typography color="text.secondary">Selecciona un bloque de papel o entidades planas de una plantilla autorizada. Solo reconstruye la geometría y los campos explícitos en un DXF separado, sin transportar valores anteriores.</Typography></Box>
    <Alert severity="warning">No incluye planos de construcción, firmas, aprobación o certificación de impresión. Revísalo en tu CAD antes de incorporar la viñeta al proyecto.</Alert>
    <Paper variant="outlined" sx={{p:2}}><Stack spacing={2}>
      <Button component="label" variant="outlined" disabled={busy}>Cargar plantilla DXF<input hidden type="file" accept=".dxf" aria-label="DXF para viñeta nativa" onChange={e=>{setFile(e.target.files[0]);clearAll();}}/></Button>
      {file&&<Typography>{file.name}</Typography>}
      <Button variant="contained" disabled={!file||busy} onClick={()=>run('catalog')}>Inventariar viñetas de papel</Button>
      {catalog&&<>
        <Typography>{catalog.candidates.length} INSERT de papel · {catalog.flat_layouts.length} layouts</Typography>
        <TextField select label="Método de viñeta" value={mode} disabled={busy} onChange={e=>{setMode(e.target.value);setCandidate('');setFlat(null);setLayout('');setLayer('');clearSelection();}}>
          <MenuItem value="block">Bloque INSERT de papel</MenuItem><MenuItem value="flat">Entidades planas seleccionadas</MenuItem>
        </TextField>
        {mode==='block'?<TextField select label="INSERT de viñeta" value={candidate} disabled={busy} onChange={e=>{setCandidate(e.target.value);clearSelection();}}>
          {catalog.candidates.map(c=><MenuItem key={c.insert_handle} value={c.insert_handle} disabled={!c.candidate_flat_block}>{c.layout} · {c.block_name} · {c.insert_handle}{c.candidate_flat_block?'':' (no compatible)'}</MenuItem>)}
        </TextField>:<>
          <TextField select label="Layout de papel" value={layout} disabled={busy} onChange={e=>{setLayout(e.target.value);setLayer('');setFlat(null);clearSelection();}}>
            {catalog.flat_layouts.map(l=><MenuItem key={l.layout} value={l.layout} disabled={!l.paper_mm}>{l.layout}{l.paper_mm?' · '+l.paper_mm.join(' × ')+' mm':' (no compatible)'}</MenuItem>)}
          </TextField>
          {selectedLayout&&<TextField select label="Capa de viñeta" value={layer} disabled={busy} onChange={e=>{setLayer(e.target.value);setFlat(null);clearSelection();}}>
            {Object.entries(selectedLayout.eligible_layers).map(([k,v])=><MenuItem key={k} value={k}>{k} · {v} candidatos</MenuItem>)}
          </TextField>}
          <Button disabled={!layout||!layer||busy} onClick={()=>run('flat-catalog')}>Inventariar entidades de capa</Button>
        </>}
      </>}
    </Stack></Paper>
    {eligible&&<Paper variant="outlined" sx={{p:2}}><Stack spacing={2}>
      <Typography variant="h6">Selecciona contenido y campos</Typography>
      <Alert severity="info">Nada se selecciona automáticamente. No vincular un campo significa omitirlo; no se reutiliza su valor anterior.</Alert>
      <TextField label="Buscar handle, etiqueta o geometría" value={query} disabled={busy} onChange={e=>setQuery(e.target.value)}/>
      {mode==='flat'&&<><Typography variant="subtitle1">Geometría explícita · {geom.length} seleccionadas</Typography>
        <Box sx={{maxHeight:260,overflow:'auto'}}>{filtered(flat.entities.filter(e=>geometries.has(e.kind))).map(e=><FormControlLabel key={e.handle} sx={{display:'flex'}}
          control={<Checkbox disabled={busy||e.unsupported_geometry} checked={geom.includes(e.handle)} onChange={()=>toggle(setGeom,e.handle)}/>}
          label={e.handle+' · '+e.kind+' · '+JSON.stringify(e.start||e.center||e.points?.[0]||[])}/>)}</Box>
      </>}
      <Typography variant="subtitle1">Rótulos neutros · {labels.length} seleccionados</Typography>
      <Box sx={{maxHeight:240,overflow:'auto'}}>{filtered(mode==='block'?selectedBlock.text_labels:flat.entities.filter(e=>e.kind==='TEXT')).map(e=><FormControlLabel key={e.handle} sx={{display:'flex'}}
        control={<Checkbox checked={labels.includes(e.handle)} disabled={busy||!!bindings[e.handle]?.role} onChange={()=>toggle(setLabels,e.handle)}/>}
        label={e.handle+' · '+e.text}/>)}</Box>
      <Typography variant="subtitle1">Atributos nuevos · {selectedFields.length} vinculados</Typography>
      <Box sx={{maxHeight:400,overflow:'auto'}}><Stack spacing={1}>
        {mode==='block'?filtered(selectedBlock.field_tags).map(f=>field(f.tag,f.tag)):filtered(flat.entities.filter(e=>e.kind==='TEXT'&&!labels.includes(e.handle))).map(e=>field(e.handle,'F_'+e.handle,e.text))}
      </Stack></Box>
      <FormControlLabel control={<Checkbox checked={paper} disabled={busy} onChange={e=>{setPaper(e.target.checked);clearPreview();}}/>} label="Confirmo que el layout usa mm de papel y escala nominal 1:1."/>
      <FormControlLabel control={<Checkbox checked={neutral} disabled={busy} onChange={e=>{setNeutral(e.target.checked);clearPreview();}}/>} label="Confirmo que las entidades seleccionadas son papelería neutra autorizada, sin firmas ni sellos."/>
      {mode==='flat'&&<>
        <FormControlLabel control={<Checkbox checked={fonts} disabled={busy} onChange={e=>{setFonts(e.target.checked);clearPreview();}}/>} label="Autorizo sustituir fuentes de los textos elegidos por Standard/txt, sujeto a revisión visual."/>
        <FormControlLabel control={<Checkbox checked={xdata} disabled={busy} onChange={e=>{setXdata(e.target.checked);clearPreview();}}/>} label="Autorizo no trasladar XDATA de las entidades elegidas al DXF separado."/>
      </>}
      <Button disabled={!ready||busy} variant="contained" onClick={()=>run('preview')}>Preparar viñeta editable</Button>
    </Stack></Paper>}
    {busy&&<LinearProgress/>}{error&&<Alert severity="error">{error}</Alert>}
    {proposal&&<Paper variant="outlined" sx={{p:2}}><Stack spacing={2}>
      <Typography variant="h6">{proposal.selected_geometry} geometrías · {proposal.selected_labels} rótulos · {proposal.selected_fields} campos</Typography>
      <NativePreview proposal={proposal}/>
      {!!proposal.template.font_substitutions&&<Alert severity="warning">{proposal.template.font_substitutions} fuentes sustituidas; comprueba ajuste de texto.</Alert>}
      {!!proposal.template.discarded_entity_xdata&&<Alert severity="warning">{proposal.template.discarded_entity_xdata} entidades sin transportar XDATA.</Alert>}
      <Alert severity="warning">{proposal.limitations.join(' ')}</Alert>
      <FormControlLabel control={<Checkbox checked={reviewed} disabled={busy} onChange={e=>{setReviewed(e.target.checked);if(!e.target.checked)onInvalidate?.();}}/>} label="Confirmo esta propuesta y revisaré en CAD antes de usarla."/>
      {onUse?<><Alert severity="info">Los valores de esta propuesta son de ejemplo. En la generación IFC se sustituyen por los datos del registro de cada lámina. Requiere vincular código de lámina, revisión y escala.</Alert>
      <Button variant="contained" disabled={disabled||!reviewed||busy||!['sheet_id','revision','scale'].every(role=>request?.fields.some(f=>f.role===role))} onClick={()=>onUse({file,request,confirmation_sha256:proposal.confirmation_sha256,paper_mm:proposal.template.paper_mm})}>Usar viñeta confirmada en planos IFC</Button></>:<Button variant="contained" disabled={!reviewed||busy} onClick={()=>run('export')}>Descargar viñeta DXF y auditoría</Button>}
    </Stack></Paper>}
  </Stack></fieldset>;
}
