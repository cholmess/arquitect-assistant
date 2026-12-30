import React,{useState} from 'react';
import SheetProfileInput from './SheetProfileInput';
import OfficeNativeTitleblock from './OfficeNativeTitleblock';
import NativeOfficeReissue from './NativeOfficeReissue';
import {Alert,Box,Button,Checkbox,FormControlLabel,LinearProgress,MenuItem,Paper,Stack,TextField,Typography} from '@mui/material';
const disciplines=['arquitectura','estructura','electricidad','alcantarillado','agua_potable','hvac','calefaccion','ventilacion','gas','telecomunicaciones','residuos','aguas_lluvias','incendios','otra'];
export default function PlanCompiler(){
  const [files,setFiles]=useState([]),[disc,setDisc]=useState({}),[levels,setLevels]=useState([{level:'Nivel 1',section_z:'1.2',band_bottom:'0',band_top:'3'}]),[scale,setScale]=useState(100),[paper,setPaper]=useState('A3'),[confirmed,setConfirmed]=useState(false),[busy,setBusy]=useState(false),[error,setError]=useState(''),[done,setDone]=useState(false);
  const [profile,setProfile]=useState(null),[profileDirty,setProfileDirty]=useState(false);
  const [overlay,setOverlay]=useState(null),[overlayReview,setOverlayReview]=useState(null),[overlayConfirmed,setOverlayConfirmed]=useState(false);
  const [nativeEnabled,setNativeEnabled]=useState(false),[native,setNative]=useState(null);
  const [regions,setRegions]=useState({reserved_rect_mm:['','','',''],viewport_rect_mm:['','','','']}),[nativeConfirmed,setNativeConfirmed]=useState(false);
  const wh={A3:[420,297],A2:[594,420],A1:[841,594]}[paper];
  const rectValid=arr=>arr.every(v=>v!==''&&Number.isFinite(Number(v)))&&Number(arr[0])>=0&&Number(arr[1])>=0&&Number(arr[2])<=wh[0]&&Number(arr[3])<=wh[1]&&Number(arr[0])<Number(arr[2])&&Number(arr[1])<Number(arr[3]);
  const regionsValid=Object.values(regions).every(rectValid);
  const validNative=!nativeEnabled||(!!profile&&native&&native.paper_mm.join(',')===wh.join(',')&&regionsValid&&nativeConfirmed);
  const valid=validNative&&!profileDirty&&(!overlay||(overlayReview&&overlayConfirmed))&&files.length>0&&files.every(f=>disc[f.name])&&Object.values(disc).includes('arquitectura')&&new Set(Object.values(disc)).size===files.length&&confirmed&&levels.every(l=>l.level.trim()&&[l.section_z,l.band_bottom,l.band_top].every(v=>v.trim()!==''&&Number.isFinite(Number(v)))&&Number(l.band_bottom)<Number(l.section_z)&&Number(l.section_z)<Number(l.band_top));
  async function generate(){
    setBusy(true);setError('');setDone(false);
    try{
      const f=new FormData();files.forEach(x=>f.append('files',x));
      if(nativeEnabled)f.append('native_template',native.file);
      f.append('manifest',JSON.stringify({levels:levels.map(l=>({...l,section_z:Number(l.section_z),band_bottom:Number(l.band_bottom),band_top:Number(l.band_top)})),scale,paper,disciplines:disc,confirm_common_coordinates:confirmed,...(profile?{sheet_profile:profile}:{}),...(nativeEnabled?{native_titleblock:{schema:'ifc-office-template/v1',request:native.request,confirmation_sha256:native.confirmation_sha256,placement:{schema:'office-sheet-placement/v1',...Object.fromEntries(Object.entries(regions).map(([k,v])=>[k,v.map(Number)])),confirm_reserved_area:nativeConfirmed}}}:{})}));
      if(overlay){f.append('spec',overlay);f.append('confirmed_sha256',overlayReview.spec_sha256);}
      const r=await fetch('/api/v1/plan-compiler/'+(overlay?'generate-hybrid':'generate'),{method:'POST',body:f});
      if(!r.ok){const e=await r.json();throw new Error(typeof e.detail==='string'?e.detail:'No se pudo generar el paquete.');}
      const u=URL.createObjectURL(await r.blob()),a=document.createElement('a');a.href=u;a.download='planos-borrador.zip';a.click();setTimeout(()=>URL.revokeObjectURL(u),1000);setDone(true);
    }catch(e){setError(e.message);}finally{setBusy(false);}
  }
  async function previewOverlay(){
    setBusy(true);setError('');setOverlayConfirmed(false);
    try{
      const f=new FormData();f.append('spec',overlay);const r=await fetch('/api/v1/plan-compiler/overlay/preview',{method:'POST',body:f});
      if(!r.ok){const e=await r.json();throw new Error(typeof e.detail==='string'?e.detail:'Contrato inválido.');}
      setOverlayReview(await r.json());
    }catch(e){setError(e.message);setOverlayReview(null);}finally{setBusy(false);}
  }
  return <Stack spacing={3}>
    <Box><Typography variant="h4">Producción de planos desde modelos IFC</Typography><Typography color="text.secondary">Compila plantas editables por especialidad desde geometría existente: corte horizontal, proyección en banda, base de arquitectura y manifest de procedencia.</Typography></Box>
    <Alert severity="warning">Borradores documentales, no diseño de ingeniería ni aprobación. DXF en metros de proyecto, PDF A3/A2/A1 a escala nominal. No DWG. Los modelos deben compartir coordenadas; el solapamiento no comprueba registro. Los elementos no representados se enumeran en el manifiesto.</Alert>
    <Paper variant="outlined" sx={{p:2}}><Stack spacing={2}>
      <Button component="label" variant="outlined" disabled={busy}>Cargar modelos IFC<input aria-label="Modelos IFC para planos" type="file" hidden multiple accept=".ifc" onChange={e=>{const fs=Array.from(e.target.files);setFiles(fs);setDisc(Object.fromEntries(fs.map(f=>[f.name,''])));setConfirmed(false);setDone(false);}}/></Button>
      {files.map((f,i)=><TextField key={i} select label={'Especialidad '+f.name} value={disc[f.name]||''} disabled={busy} onChange={e=>{setDisc(p=>({...p,[f.name]:e.target.value}));setConfirmed(false);setDone(false);}}>
        <MenuItem value="">Seleccionar</MenuItem>{disciplines.map(d=><MenuItem key={d} value={d}>{d}</MenuItem>)}
      </TextField>)}
      <FormControlLabel control={<Checkbox disabled={busy} checked={confirmed} onChange={e=>setConfirmed(e.target.checked)}/>} label="Confirmo que los IFC comparten las coordenadas del proyecto y que puedo usar su geometría."/>
      <Typography variant="h6">Niveles a producir (máximo ocho)</Typography>
      {levels.map((l,i)=><Paper key={i} variant="outlined" sx={{p:2}}><Stack spacing={2}>
        {Object.entries({level:'Nombre del nivel',section_z:'Corte arquitectura/estructura Z (m)',band_bottom:'Banda inferior Z (m)',band_top:'Banda superior Z (m)'}).map(([key,label])=><TextField key={key} label={label+' '+(i+1)} type={key==='level'?'text':'number'} inputProps={{step:'any'}} value={l[key]} disabled={busy} onChange={e=>setLevels(prev=>prev.map((v,n)=>n===i?{...v,[key]:e.target.value}:v))}/>)}
        <Button disabled={busy||levels.length===1} onClick={()=>setLevels(prev=>prev.filter((_,n)=>n!==i))}>Quitar nivel</Button>
      </Stack></Paper>)}
      <Button disabled={busy||levels.length>=8} onClick={()=>setLevels(prev=>[...prev,{level:'Nivel '+(prev.length+1),section_z:'',band_bottom:'',band_top:''}])}>Agregar nivel</Button>
      <TextField select label="Formato de lámina" value={paper} disabled={busy} onChange={e=>{setPaper(e.target.value);setNativeConfirmed(false);}}>{['A3','A2','A1'].map(n=><MenuItem key={n} value={n}>{n}</MenuItem>)}</TextField>
      <TextField select label="Escala" value={scale} disabled={busy} onChange={e=>setScale(Number(e.target.value))}>{[20,25,50,75,100,150,200,250,500].map(n=><MenuItem key={n} value={n}>1:{n}</MenuItem>)}</TextField>
      <SheetProfileInput levels={levels} disciplines={[...Object.values(disc),...(overlayReview?.operations.map(o=>o.discipline)||[])]} disabled={busy} onDirty={setProfileDirty} onApply={p=>{setProfile(p);setDone(false);}}/>
      <FormControlLabel control={<Checkbox disabled={busy} checked={nativeEnabled} onChange={e=>{setNativeEnabled(e.target.checked);setNative(null);setNativeConfirmed(false);setDone(false);}}/>} label="Usar viñeta DXF nativa de oficina (opcional)"/>
      {nativeEnabled&&<Paper variant="outlined" sx={{p:2}}><Stack spacing={2}>
        <Alert severity="warning">Requiere registro de oficina aplicado. Solo en generación inicial completa, sin reemisión automática. La plantilla fuente no se incluye en el ZIP. PDF vector con fuente sustituta; no prueba de ploteo CAD.</Alert>
        <OfficeNativeTitleblock disabled={busy} onInvalidate={()=>{setNative(null);setNativeConfirmed(false);}} onUse={v=>{setNative(v);setNativeConfirmed(false);}}/>
        {native&&<>
          <Alert severity="success">Viñeta confirmada: {native.file.name}. Asigna el área reservada y la ventana de dibujo en milímetros de papel. El aviso de borrador necesita espacio libre arriba.</Alert>
          {Object.entries({reserved_rect_mm:'Área de viñeta',viewport_rect_mm:'Ventana del modelo'}).map(([key,label])=><Box key={key}>
            <Typography>{label} (origen inferior izquierdo)</Typography>
            <Stack direction={{xs:'column',sm:'row'}} spacing={1}>{['X mín','Y mín','X máx','Y máx'].map((coord,i)=><TextField key={coord} label={label+' '+coord} type="number" inputProps={{step:'any'}} value={regions[key][i]} disabled={busy} onChange={e=>{setRegions(old=>({...old,[key]:old[key].map((v,n)=>n===i?e.target.value:v)}));setNativeConfirmed(false);}}/>)}</Stack>
          </Box>)}
          {regionsValid&&<svg aria-label="Áreas de papel propuestas" viewBox={`0 0 ${wh[0]} ${wh[1]}`} width="100%" style={{maxHeight:320,backgroundColor:'#fafafa',border:'1px solid #bbb'}}>
              {Object.entries(regions).map(([k,v])=><rect key={k} x={Number(v[0])} y={wh[1]-Number(v[3])} width={Number(v[2])-Number(v[0])} height={Number(v[3])-Number(v[1])} fill={k==='reserved_rect_mm'?'#ffd8b5':'#cce2ff'} stroke="#333" strokeWidth=".5"/>)}
            </svg>}
          <FormControlLabel control={<Checkbox disabled={busy||!regionsValid} checked={nativeConfirmed} onChange={e=>setNativeConfirmed(e.target.checked)}/>} label="Confirmo estas áreas explícitas de papel, reservadas sin superposición."/>
        </>}
      </Stack></Paper>}
      <Typography variant="h6">Operaciones documentales adicionales (opcional)</Typography>
      <Button component="label" variant="outlined" disabled={busy}>Añadir contrato de operaciones<input type="file" hidden accept=".json" aria-label="Contrato documental superpuesto" onChange={e=>{setOverlay(e.target.files[0]||null);setOverlayReview(null);setOverlayConfirmed(false);setDone(false);}}/></Button>
      {overlay&&<><Typography variant="body2">{overlay.name}</Typography>
        <Button disabled={busy} onClick={previewOverlay}>Revisar contrato de superposición</Button>
        <Button disabled={busy} onClick={()=>{setOverlay(null);setOverlayReview(null);setOverlayConfirmed(false);}}>Quitar contrato</Button>
      </>}
      {overlayReview&&<>
        <Typography variant="body2">{overlayReview.operations.length} operaciones · niveles {overlayReview.levels.join(', ')} · {overlayReview.paper} 1:{overlayReview.scale}. Deben coincidir con el formulario IFC.</Typography>
        <Paper variant="outlined" sx={{p:1,maxHeight:180,overflow:'auto'}}>{overlayReview.operations.map(o=><Typography key={o.id} variant="caption" display="block">{o.id} · {o.level} · {o.discipline} · {o.kind} · {o.source_ref}</Typography>)}</Paper>
        <FormControlLabel control={<Checkbox checked={overlayConfirmed} disabled={busy} onChange={e=>setOverlayConfirmed(e.target.checked)}/>} label="Confirmo operaciones documentales y sus coordenadas comunes con los IFC."/>
      </>}
      <Button variant="contained" disabled={!valid||busy} onClick={generate}>Generar paquete de planos PDF + DXF</Button>
    </Stack></Paper>
    {busy&&<LinearProgress/>}{error&&<Alert severity="error">{error}</Alert>}
    <NativeOfficeReissue/>
    {done&&<Alert severity="success">ZIP generado. Abre los DXF editables y PDF; consulta manifest.json para omisiones, fuentes y alcance antes de revisar.</Alert>}
  </Stack>;
}
