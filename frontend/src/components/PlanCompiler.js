import React,{useEffect,useRef,useState} from 'react';
import {useLocation} from 'react-router-dom';
import {DISCIPLINES,disciplineColor,disciplineLabel} from './studio/disciplines';
import {PlanSheet} from './studio/PlanDrawing';
import {readPlanPackage} from './studio/planGeometry';
import './PlanCompiler.css';
import SheetProfileInput from './SheetProfileInput';
import OfficeNativeTitleblock from './OfficeNativeTitleblock';
import NativeOfficeReissue from './NativeOfficeReissue';
import {Alert,Box,Button,Checkbox,FormControlLabel,LinearProgress,MenuItem,Paper,Stack,TextField,Typography} from '@mui/material';
const EXAMPLE={path:'/examples/casa-patio/',scale:75,models:{'casa-patio-arquitectura.ifc':'arquitectura','casa-patio-alcantarillado.ifc':'alcantarillado','casa-patio-mobiliario.ifc':'otra'},
  levels:[{level:'Nivel 1',section_z:'1.2',band_bottom:'0',band_top:'2.6'}]};
const LEVEL_FIELDS=[['level','Nombre'],['section_z','Corte (m)'],['band_bottom','Desde (m)'],['band_top','Hasta (m)']];
const filled=v=>v.trim()!==''&&Number.isFinite(Number(v));
const levelReady=l=>l.level.trim()&&[l.section_z,l.band_bottom,l.band_top].every(filled)&&Number(l.band_bottom)<Number(l.section_z)&&Number(l.section_z)<Number(l.band_top);
// A proxy or a stopped server answers with HTML; say what happened, not "Unexpected token".
async function failure(r,fallback){
  let detail=null;
  try{detail=(await r.json()).detail;}catch{}
  return new Error(typeof detail==='string'?detail:r.status>=502&&r.status<=504?'El motor de planos no responde. Comprueba que el servicio local esté iniciado y vuelve a intentar.':fallback);
}
async function request(url,options){
  try{return await fetch(url,options);}
  catch{throw new Error('No hay conexión con el motor de planos. Comprueba que el servicio local esté iniciado y vuelve a intentar.');}
}

export default function PlanCompiler(){
  const wantsExample=new URLSearchParams(useLocation().search).get('ejemplo')==='casa-patio';
  const [files,setFiles]=useState([]),[disc,setDisc]=useState({}),[levels,setLevels]=useState([{level:'Nivel 1',section_z:'1.2',band_bottom:'0',band_top:'3'}]),[scale,setScale]=useState(100),[paper,setPaper]=useState('A3'),[confirmed,setConfirmed]=useState(false),[busy,setBusy]=useState(false),[error,setError]=useState(''),[done,setDone]=useState(false);
  const [example,setExample]=useState(false),[result,setResult]=useState(null),[shown,setShown]=useState(0),mounted=useRef(true),resultRef=useRef(null);
  const [profile,setProfile]=useState(null),[profileDirty,setProfileDirty]=useState(false);
  const [overlay,setOverlay]=useState(null),[overlayReview,setOverlayReview]=useState(null),[overlayConfirmed,setOverlayConfirmed]=useState(false);
  const [nativeEnabled,setNativeEnabled]=useState(false),[native,setNative]=useState(null);
  const [regions,setRegions]=useState({reserved_rect_mm:['','','',''],viewport_rect_mm:['','','','']}),[nativeConfirmed,setNativeConfirmed]=useState(false);
  const wh={A3:[420,297],A2:[594,420],A1:[841,594]}[paper];
  const rectValid=arr=>arr.every(v=>v!==''&&Number.isFinite(Number(v)))&&Number(arr[0])>=0&&Number(arr[1])>=0&&Number(arr[2])<=wh[0]&&Number(arr[3])<=wh[1]&&Number(arr[0])<Number(arr[2])&&Number(arr[1])<Number(arr[3]);
  const regionsValid=Object.values(regions).every(rectValid);
  const validNative=!nativeEnabled||(!!profile&&native&&native.paper_mm.join(',')===wh.join(',')&&regionsValid&&nativeConfirmed);
  const roles=files.map(f=>disc[f.name]).filter(Boolean);
  const missing=[
    !files.length&&'cargar los modelos IFC',
    files.length>0&&roles.length<files.length&&'indicar la especialidad de cada modelo',
    files.length>0&&roles.length===files.length&&!roles.includes('arquitectura')&&'incluir un modelo de arquitectura',
    (new Set(roles).size<roles.length||Object.keys(disc).length<files.length)&&'usar una especialidad y un nombre distinto por modelo',
    files.length>0&&!confirmed&&'confirmar las coordenadas comunes',
    !levels.every(levelReady)&&'completar los niveles, con el corte entre desde y hasta',
    profileDirty&&'aplicar o descartar el registro de láminas',
    !validNative&&'confirmar la viñeta de oficina y sus áreas',
    overlay&&!(overlayReview&&overlayConfirmed)&&'revisar y confirmar el contrato de operaciones',
  ].filter(Boolean);
  const valid=missing.length===0;
  useEffect(()=>{mounted.current=true;return()=>{mounted.current=false;};},[]);
  // Any edit makes the drawing on screen out of date.
  useEffect(()=>{setDone(false);setResult(null);},[files,disc,levels,scale,paper,profile,overlay,nativeEnabled,native,regions]);
  const loading=useRef(false);
  async function loadExample(){
    if(loading.current)return;
    loading.current=true;setBusy(true);setError('');
    try{
      const models=await Promise.all(Object.keys(EXAMPLE.models).map(async name=>{
        const r=await fetch(EXAMPLE.path+name),blob=r.ok?await r.arrayBuffer():new ArrayBuffer(0);
        if(new TextDecoder().decode(blob.slice(0,12))!=='ISO-10303-21')throw new Error('No se pudo cargar la casa de ejemplo.');
        return new File([blob],name);
      }));
      if(!mounted.current)return;
      setFiles(models);setDisc({...EXAMPLE.models});setLevels(EXAMPLE.levels.map(l=>({...l})));setScale(EXAMPLE.scale);setPaper('A3');setConfirmed(true);setExample(true);
    }catch(e){if(mounted.current)setError(e.message);}finally{loading.current=false;if(mounted.current)setBusy(false);}
  }
  useEffect(()=>{if(wantsExample)loadExample();},[wantsExample]);
  function save(blob){const u=URL.createObjectURL(blob),a=document.createElement('a');a.href=u;a.download='planos-borrador.zip';a.click();setTimeout(()=>URL.revokeObjectURL(u),1000);}
  async function generate(){
    setBusy(true);setError('');setDone(false);setResult(null);
    try{
      const f=new FormData();files.forEach(x=>f.append('files',x));
      if(nativeEnabled)f.append('native_template',native.file);
      f.append('manifest',JSON.stringify({levels:levels.map(l=>({...l,section_z:Number(l.section_z),band_bottom:Number(l.band_bottom),band_top:Number(l.band_top)})),scale,paper,disciplines:disc,confirm_common_coordinates:confirmed,...(profile?{sheet_profile:profile}:{}),...(nativeEnabled?{native_titleblock:{schema:'ifc-office-template/v1',request:native.request,confirmation_sha256:native.confirmation_sha256,placement:{schema:'office-sheet-placement/v1',...Object.fromEntries(Object.entries(regions).map(([k,v])=>[k,v.map(Number)])),confirm_reserved_area:nativeConfirmed}}}:{})}));
      if(overlay){f.append('spec',overlay);f.append('confirmed_sha256',overlayReview.spec_sha256);}
      const r=await request('/api/v1/plan-compiler/'+(overlay?'generate-hybrid':'generate'),{method:'POST',body:f});
      if(!r.ok)throw await failure(r,'No se pudo generar el paquete.');
      const blob=await r.blob();
      let plans=null;
      try{plans=await readPlanPackage(blob);}catch{/* the ZIP is still delivered when this browser cannot preview it */}
      if(!mounted.current)return;
      if(!example)save(blob);
      setShown(0);setResult({blob,plans});setDone(true);
      requestAnimationFrame(()=>{const box=resultRef.current?.getBoundingClientRect?.();if(box&&(box.top<0||box.top>window.innerHeight*.6))resultRef.current.scrollIntoView?.({block:'start'});});
    }catch(e){if(mounted.current)setError(e.message);}finally{if(mounted.current)setBusy(false);}
  }
  async function previewOverlay(){
    setBusy(true);setError('');setOverlayConfirmed(false);
    try{
      const f=new FormData();f.append('spec',overlay);const r=await request('/api/v1/plan-compiler/overlay/preview',{method:'POST',body:f});
      if(!r.ok)throw await failure(r,'Contrato inválido.');
      setOverlayReview(await r.json());
    }catch(e){setError(e.message);setOverlayReview(null);}finally{setBusy(false);}
  }
  const sheets=result?.plans?.sheets||[],sheet=sheets[shown]||null;
  const heading=[sheet?disciplineLabel(sheet.discipline):'Arquitectura',(sheet||levels[0]).level,'1:'+scale].filter(Boolean).join('  |  ');
  return <Stack spacing={4}>
    <Box className="tool-head"><Typography component="h1" variant="h4">Planos desde el modelo</Typography><Typography color="text.secondary">Carga los IFC, define a qué altura cortar y recibe una planta por especialidad, en DXF editable y PDF a escala.</Typography></Box>
    <div className="compiler">
      <div className="compiler-form">
        <section><h2>Modelos</h2><Stack spacing={2}>
          <Stack direction="row" flexWrap="wrap" useFlexGap spacing={1.5}>
            <Button component="label" variant={files.length?'outlined':'contained'} disabled={busy}>{files.length?'Cambiar modelos IFC':'Cargar modelos IFC'}<input aria-label="Modelos IFC para planos" type="file" hidden multiple accept=".ifc" onChange={e=>{const fs=Array.from(e.target.files);e.target.value='';if(!fs.length)return;setFiles(fs);setDisc(Object.fromEntries(fs.map(f=>[f.name,''])));setConfirmed(false);setExample(false);}}/></Button>
            {!files.length&&<Button disabled={busy} onClick={loadExample}>Usar la casa de ejemplo</Button>}
          </Stack>
          {example&&<Typography variant="body2" color="text.secondary">Casa Patio, tres modelos ficticios con las coordenadas ya confirmadas. Sólo falta generar.</Typography>}
          {files.map((f,i)=><div className="compiler-model" key={i}><span>{f.name}</span><TextField select size="small" label={<>Especialidad{" "}<span className="visually-hidden">{f.name}</span></>} value={disc[f.name]||''} disabled={busy} onChange={e=>{setDisc(p=>({...p,[f.name]:e.target.value}));setConfirmed(false);}}>
            <MenuItem value="">Seleccionar</MenuItem>{DISCIPLINES.map(d=><MenuItem key={d.id} value={d.id}>{d.label}</MenuItem>)}
          </TextField></div>)}
          {!!files.length&&<FormControlLabel control={<Checkbox disabled={busy} checked={confirmed} onChange={e=>setConfirmed(e.target.checked)}/>} label="Confirmo que los IFC comparten las coordenadas del proyecto y que puedo usar su geometría."/>}
        </Stack></section>

        <section><h2>Niveles</h2><Stack spacing={1.5}>
          <Typography variant="body2" color="text.secondary">Muros y estructura se cortan a la altura indicada. Las demás especialidades se proyectan completas entre «desde» y «hasta».</Typography>
          {levels.map((l,i)=><div className="compiler-level" key={i}>
            {LEVEL_FIELDS.map(([key,label])=><TextField key={key} size="small" label={label} type={key==='level'?'text':'number'} inputProps={{step:'any','aria-label':label+', nivel '+(i+1)}} value={l[key]} disabled={busy} onChange={e=>setLevels(prev=>prev.map((v,n)=>n===i?{...v,[key]:e.target.value}:v))}/>)}
            {levels.length>1&&<Button size="small" disabled={busy} aria-label={'Quitar nivel '+(i+1)} onClick={()=>setLevels(prev=>prev.filter((_,n)=>n!==i))}>Quitar</Button>}
          </div>)}
          {levels.length<8&&<Button disabled={busy} onClick={()=>setLevels(prev=>[...prev,{level:'Nivel '+(prev.length+1),section_z:'',band_bottom:'',band_top:''}])}>Agregar nivel</Button>}
        </Stack></section>

        <section><h2>Lámina</h2><div className="compiler-pair">
          <TextField select size="small" label="Formato de lámina" value={paper} disabled={busy} onChange={e=>{setPaper(e.target.value);setNativeConfirmed(false);}}>{['A3','A2','A1'].map(n=><MenuItem key={n} value={n}>{n}</MenuItem>)}</TextField>
          <TextField select size="small" label="Escala" value={scale} disabled={busy} onChange={e=>setScale(Number(e.target.value))}>{[20,25,50,75,100,150,200,250,500].map(n=><MenuItem key={n} value={n}>1:{n}</MenuItem>)}</TextField>
        </div></section>

        <details className="compiler-more"><summary>Viñeta y registro de tu oficina (opcional)</summary><Stack spacing={2}>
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
      <Typography variant="h6">Operaciones documentales adicionales</Typography>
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
        </Stack></details>

        <div className="compiler-go">
          <Button variant="contained" size="large" disabled={!valid||busy} onClick={generate} aria-describedby="compiler-missing">Generar paquete de planos PDF + DXF</Button>
          <Typography id="compiler-missing" variant="body2" color="text.secondary">{busy?'Trabajando…':missing.length?'Falta '+missing[0]+'.':'Todo listo.'}</Typography>
        </div>
        {busy&&<LinearProgress/>}{error&&<Alert severity="error">{error}</Alert>}
      </div>

      <div className="compiler-view" ref={resultRef}>
        {sheets.length>1&&<div className="compiler-tabs" role="group" aria-label="Láminas generadas">{sheets.map((s,i)=><button type="button" key={s.id} aria-pressed={i===shown} onClick={()=>setShown(i)}><i style={{background:disciplineColor(s.discipline)}}/>{s.code||disciplineLabel(s.discipline)}{levels.length>1&&' '+s.level}</button>)}</div>}
        <PlanSheet paper={paper} scale={scale} sheet={sheet} heading={heading} label={sheet?'Lámina generada: '+heading:'Lámina en blanco, formato '+paper}/>
        {!done&&<Typography variant="body2" color="text.secondary">{paper}, {wh[0]} × {wh[1]} mm. Aquí verás las plantas al generarlas.</Typography>}
        {done&&<Stack spacing={1.5}>
          <Alert severity="success">ZIP generado{sheets.length?' con '+sheets.length+(sheets.length===1?' lámina':' láminas'):''}. Es un borrador para revisión profesional; manifest.json enumera lo que quedó fuera.</Alert>
          <Button variant={example?'contained':'outlined'} onClick={()=>save(result.blob)}>{example?'Descargar DXF y PDF':'Descargar otra vez'}</Button>
          {sheet?<Typography variant="body2" color="text.secondary">Vista de las líneas y textos del DXF generado, con los muros rellenos para leerlos mejor.{sheet.other>0&&' Esta lámina tiene además '+sheet.other+' entidades que esta vista no dibuja.'}</Typography>
            :<Typography variant="body2" color="text.secondary">Este navegador no pudo mostrar la vista previa. Los archivos del ZIP están completos.</Typography>}
        </Stack>}
      </div>
    </div>

    <section className="compiler-scope"><Typography component="h2" variant="h6">Qué revisar antes de usar estos planos</Typography>
      <Typography color="text.secondary">Son borradores documentales, no diseño de ingeniería ni aprobación. El DXF está en metros del proyecto y el PDF a escala nominal; no se genera DWG. Los modelos deben compartir coordenadas, porque el solapamiento no comprueba su registro.</Typography></section>
    <NativeOfficeReissue/>
  </Stack>;
}
