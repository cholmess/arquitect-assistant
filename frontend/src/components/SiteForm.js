import React,{useEffect,useMemo,useState} from 'react';
import {Button,Checkbox,FormControlLabel,MenuItem,Stack,TextField,Typography} from '@mui/material';
import {BLANK,KINDS,REGIONS,newSide,side,siteOptions,turned,written} from './studio/siteOptions';
import {readForSite} from './studio/siteHandoff';
import './SiteForm.css';

const EXAMPLE={...BLANK,width:'19',depth:'19',left:'4',below:'7',ground:'-0,15',region:'Metropolitana',single:true};
const EXAMPLE_SIDES=[{...newSide('calle'),width:'12',setback:'3',walk:'11',car:'15,5'},newSide('vecino'),newSide('vecino'),newSide('vecino')];

function Sketch({context,lot,sides}){
  const flat=p=>{const [x,y]=turned(p,-context.angle_deg);return [x,-y];};
  const building=context.building.map(o=>o.map(flat)),ring=(lot||[]).map(flat);
  const all=[...building.flat(),...ring];
  if(!all.length)return null;
  const xs=all.map(p=>p[0]),ys=all.map(p=>p[1]),x=Math.min(...xs),y=Math.min(...ys),w=Math.max(...xs)-x,h=Math.max(...ys)-y,m=Math.max(w,h)*.12,u=Math.max(w,h)/100;
  const cx=ring.reduce((s,p)=>s+p[0],0)/ring.length,cy=ring.reduce((s,p)=>s+p[1],0)/ring.length;
  const path=points=>points.map(p=>p.join(',')).join(' ');
  return <svg className="site-sketch" viewBox={`${x-m} ${y-m} ${w+2*m} ${h+2*m}`} role="img" aria-label={lot?'El edificio en su terreno':'El edificio visto desde arriba'}>
    {building.map((o,i)=><polygon key={i} points={path(o)} className="site-building" strokeWidth={u*.5}/>)}
    {ring.map((p,i)=>{
      const q=ring[(i+1)%ring.length],mx=(p[0]+q[0])/2,my=(p[1]+q[1])/2,far=Math.hypot(mx-cx,my-cy)||1;
      return <g key={i}><line x1={p[0]} y1={p[1]} x2={q[0]} y2={q[1]} className={sides[i]?.kind.startsWith('calle')?'site-street':'site-side'} strokeWidth={u} strokeDasharray={sides[i]?.kind.startsWith('calle')?`${u*5} ${u*2}`:undefined}/>
        <text x={mx+(mx-cx)/far*u*7} y={my+(my-cy)/far*u*7} fontSize={u*5} textAnchor="middle" dominantBaseline="central">{side(i,ring.length)}</text></g>;
    })}
  </svg>;
}

// The lot, declared by the architect. Reports {site, error} for the engine; site is null while it is closed or incomplete.
// initial: {form, sides} written before, to go on from there. What is written is reported with them.
export default function SiteForm({context,example=false,busy,initial=null,onChange}){
  const [open,setOpen]=useState(!!initial),[form,setForm]=useState(initial?.form||BLANK),[sides,setSides]=useState(initial?.sides||[newSide('calle'),newSide('vecino'),newSide('vecino'),newSide('vecino')]);
  const state=useMemo(()=>siteOptions(form,sides,context),[form,sides,context]);
  const count=state.lot?.length||0,terrain=context.terrain;
  useEffect(()=>{onChange(open?{site:state.site,error:state.error,form,sides}:{site:null,error:''});},[open,state,form,sides,onChange]);
  const set=(key,value)=>setForm(f=>({...f,[key]:value}));
  const setSide=(i,key,value)=>setSides(rows=>Array.from({length:Math.max(rows.length,i+1)},(_,n)=>({...(rows[n]||newSide('vecino')),...(n===i?{[key]:value}:{})})));
  const field=(key,label,more={})=><TextField key={key} size="small" label={label} value={form[key]} disabled={busy} InputLabelProps={{shrink:true}} inputProps={{inputMode:'decimal',maxLength:20}} onChange={e=>set(key,e.target.value)} {...more}/>;
  function start(){
    const kept=readForSite(),text=k=>kept[k]===undefined?'':written(kept[k]);
    if(Object.keys(kept).length){
      setForm(f=>({...f,...Object.fromEntries(['width','depth','angle','height_m','far','occupancy_pct'].map(k=>[k,text(k)])),source:kept.source||''}));
      setSides(rows=>rows.map((r,i)=>i?{...r,setback:kept.setback?text('setback'):''}:{...r,width:text('street'),setback:text('front')}));
    }
    setOpen(true);
  }
  if(!open)return <section><h2>Emplazamiento</h2><Stack spacing={2} alignItems="flex-start">
    <Typography variant="body2" color="text.secondary">Indica el terreno y se agregan el plano de emplazamiento y las rasantes, con las distancias a cada deslinde.</Typography>
    <Button variant="outlined" disabled={busy} onClick={start}>Agregar terreno</Button>
  </Stack></section>;
  return <section className="site-form"><h2>Emplazamiento</h2><Stack spacing={2}>
    <Sketch context={context} lot={state.lot} sides={sides}/>
    {example&&<Button size="small" disabled={busy} sx={{alignSelf:'flex-start'}} onClick={()=>{setForm(EXAMPLE);setSides(EXAMPLE_SIDES);}}>Usar un terreno de ejemplo</Button>}
    <TextField select size="small" label="Forma del terreno" value={form.shape} disabled={busy} onChange={e=>set('shape',e.target.value)}><MenuItem value="rectangle">Rectangular, por medidas</MenuItem><MenuItem value="points">Cualquiera, por vértices</MenuItem></TextField>
    {form.shape==='rectangle'?<>
      <div className="compiler-pair">{field('width','Ancho (m)')}{field('depth','Fondo (m)')}</div>
      <div className="compiler-pair">{field('left','Retiro izquierdo (m)')}{field('below','Retiro inferior (m)')}</div>
    </>:<>
      <TextField size="small" multiline minRows={4} maxRows={10} label="Vértices" value={form.points} placeholder={'0; 0\n20; 0\n20; 30\n0; 30'} disabled={busy} InputLabelProps={{shrink:true}} inputProps={{maxLength:2000}} helperText="Uno por línea, en metros y en las coordenadas del modelo: X; Y. Agrega el nivel como tercer dato si el terreno tiene pendiente." onChange={e=>set('points',e.target.value)}/>
      {terrain?.outline&&<Button size="small" disabled={busy} sx={{alignSelf:'flex-start'}} onClick={()=>set('points',terrain.outline.map(p=>p.map(written).join('; ')).join('\n'))}>Copiar el borde del terreno del modelo</Button>}
    </>}
    {!form.fromModel&&!(state.lot?.[0].length===3)&&field('ground','Nivel de suelo natural (m)',{helperText:`En las cotas del modelo. El primer piso está en ${written(context.ground_level.toFixed(2))}.`})}
    {terrain&&<FormControlLabel className="set-dimensions" control={<Checkbox size="small" checked={form.fromModel} disabled={busy} onChange={e=>set('fromModel',e.target.checked)}/>} label="El terreno del modelo es el suelo natural"/>}

    {!!count&&<div className="site-sides">{state.lot.map((_,i)=>{
      const row=sides[i]||newSide('vecino'),name=side(i,count),street=row.kind.startsWith('calle');
      const input=(key,label)=><TextField key={key} size="small" label={label} value={row[key]} disabled={busy} InputLabelProps={{shrink:true}} inputProps={{inputMode:'decimal',maxLength:12,'aria-label':`${label}, lado ${name}`}} onChange={e=>setSide(i,key,e.target.value)}/>;
      return <div key={i} className="site-side-row">
        <TextField select size="small" label={`Lado ${name}`} value={row.kind} disabled={busy} onChange={e=>setSide(i,'kind',e.target.value)}>{KINDS.map(([k,label])=><MenuItem key={k} value={k}>{label}</MenuItem>)}</TextField>
        {row.kind==='calle'&&input('width','Entre líneas oficiales (m)')}
        {input('setback',street?'Antejardín (m)':'Mínimo del plan (m)')}
        {street&&<>{input('walk','Acceso peatonal a (m)')}{input('car','Acceso vehicular a (m)')}</>}
      </div>;
    })}</div>}

    <div className="compiler-pair">
      <TextField select size="small" label="Región" value={form.region} disabled={busy} InputLabelProps={{shrink:true}} SelectProps={{displayEmpty:true}} onChange={e=>set('region',e.target.value)}><MenuItem value="">Sin indicar</MenuItem>{REGIONS.map(([r,a])=><MenuItem key={r} value={r}>{r}, {a}°</MenuItem>)}</TextField>
      {field('angle','Rasante del plan (°)')}
    </div>
    <Typography variant="body2" color="text.secondary">La región da la rasante máxima de la OGUC. Si el plan regulador fija otra, escríbela y se usa esa.</Typography>
    <FormControlLabel className="set-dimensions" control={<Checkbox size="small" checked={form.single} disabled={busy} onChange={e=>set('single',e.target.checked)}/>} label="Es una vivienda unifamiliar"/>
    <details className="set-details"><summary>Otras exigencias del plan regulador</summary><Stack spacing={2}>
      <div className="compiler-pair">{field('height_m','Altura máxima (m)')}{field('far','Constructibilidad')}</div>
      {field('occupancy_pct','Ocupación de suelo (%)')}
      {field('source','Certificado de informaciones previas',{inputProps:{maxLength:120},placeholder:'Número y fecha'})}
    </Stack></details>
    {state.error&&<Typography variant="body2" color="text.secondary" role="status">{state.error}</Typography>}
    <Button size="small" disabled={busy} sx={{alignSelf:'flex-start'}} onClick={()=>setOpen(false)}>Quitar terreno</Button>
  </Stack></section>;
}
