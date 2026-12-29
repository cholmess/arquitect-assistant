import React,{useMemo,useState} from 'react';
import {Alert,Box,Button,Chip,Divider,LinearProgress,MenuItem,Paper,Stack,Tab,Tabs,Table,TableBody,TableCell,TableContainer,TableHead,TableRow,TextField,Typography} from '@mui/material';
import {deriveProject,derivePortfolio,localCivilDate,civilDay,STATUS_LABELS,STATUSES,FRESHNESS_LABELS,DEADLINE_LABELS,projectReportHTML,portfolioReportHTML,calendarMonth,shiftMonth} from './dossierReportModel';

const color={missing:'error',received:'info',review_required:'warning',reviewed:'success',submitted:'success',not_applicable:'default'};
const dueColor={overdue:'error',today:'warning',upcoming:'info'};
const progressText=s=>s.progress===null?'Sin requisitos':s.progress+'%';
const limit=30;
function useCutoff(asOf){
  const [date,setDate]=useState(null);
  return [date??asOf??localCivilDate(),setDate];
}
function saveHTML(text,name){
  const url=URL.createObjectURL(new Blob([text],{type:'text/html;charset=utf-8'}));
  const link=document.createElement('a');link.href=url;link.download=name;link.click();
  setTimeout(()=>URL.revokeObjectURL(url),1000);
}
function Controls({date,setDate,window,setWindow,onExport}){
  return <Stack direction={{xs:'column',md:'row'}} spacing={1} alignItems={{md:'center'}} sx={{mb:1}}>
    <TextField label="Fecha de corte" type="date" size="small" value={date} onChange={e=>setDate(e.target.value)} InputLabelProps={{shrink:true}}/>
    <TextField select label="Horizonte de vencimientos" size="small" value={window} onChange={e=>setWindow(Number(e.target.value))} sx={{minWidth:180}}>
      {[7,14,30].map(n=><MenuItem key={n} value={n}>{n} días</MenuItem>)}
    </TextField>
    <Button variant="outlined" disabled={!onExport} onClick={onExport}>Descargar informe HTML imprimible</Button>
  </Stack>;
}
function Metrics({summary:s}){
  const metrics=[['Documentos requeridos',s.required],['Con evidencia vigente',s.present],['Revisión documental vigente',s.reviewed],['Entrega registrada',s.submitted],['Bloqueos documentales',s.blockers],
    ['Vencidos',s.overdue],['Vencen hoy',s.dueToday],['Próximos a vencer',s.dueUpcoming],['Pendientes sin fecha',s.openWithoutDate],['Aplicabilidad pendiente',s.pendingApplicability]];
  return <Stack spacing={1}>
    <Box><Stack direction="row" justifyContent="space-between"><Typography variant="subtitle2">Progreso documental requerido</Typography><Typography fontWeight={700}>{progressText(s)}</Typography></Stack>
    {s.progress!==null?<LinearProgress variant="determinate" value={s.progress} aria-label="Progreso documental requerido" sx={{height:8,borderRadius:4,mt:1}}/>:
      <Typography variant="caption" color="text.secondary">No hay requerimientos activos; no se calcula porcentaje.</Typography>}</Box>
    <Box sx={{display:'grid',gridTemplateColumns:{xs:'repeat(2,1fr)',md:'repeat(4,1fr)'},gap:1}}>
      {metrics.map(([label,n])=><Box key={label} sx={{border:'1px solid',borderColor:'divider',p:1.2,borderRadius:1}}><Typography fontWeight={700} variant="h5">{n}</Typography><Typography variant="caption">{label}</Typography></Box>)}
    </Box>
    <TableContainer component={Paper} variant="outlined"><Table size="small"><TableHead><TableRow>{['Fecha declarada','Plan requeridos','Evidencia vigente','Revisión vigente','Entrega registrada'].map(h=><TableCell key={h}>{h}</TableCell>)}</TableRow></TableHead><TableBody>
      {[['Hasta corte',s.dueThroughCutoff],['Hasta horizonte',s.dueThroughHorizon]].map(([label,c])=><TableRow key={label}><TableCell>{label}</TableCell><TableCell>{c.planned}</TableCell><TableCell>{c.present}</TableCell><TableCell>{c.reviewed}</TableCell><TableCell>{c.submitted}</TableCell></TableRow>)}
    </TableBody></Table></TableContainer>
    <Typography variant="caption" color="text.secondary">Estado vigente del expediente respecto del corte declarado, no historial de plazos ni avance físico. {s.pendingRequiredApplicability} condicionales requeridos por confirmar permanecen computables hasta justificar N/A. Excluye {s.archived} archivados y {s.notApplicable} N/A declarados del denominador; {s.optional} opcionales se muestran aparte.</Typography>
    {(s.staleEvidence>0||s.mixedEvidence>0||s.inconsistentRecords>0||s.invalidDates>0)&&
      <Alert severity="warning">Evidencia sin revisión vigente: {s.staleEvidence}; mixta/histórica: {s.mixedEvidence}; estados inconsistentes: {s.inconsistentRecords}; fechas inválidas: {s.invalidDates}.</Alert>}
  </Stack>;
}
function Status({status}){return <Chip size="small" label={STATUS_LABELS[status]||status} color={color[status]||'default'} variant="outlined"/>;}
function Milestone({item}){
  if(!item)return <Typography color="text.secondary" variant="body2">Sin hito futuro declarado y pendiente.</Typography>;
  return <Stack direction={{xs:'column',sm:'row'}} alignItems={{sm:'center'}} spacing={1}>
    <Chip size="small" label={item.date} color={dueColor[item.deadline]||'default'}/><Typography fontWeight={600}>{item.title}</Typography>
    {item.projectName&&<Typography variant="caption">{item.projectName}</Typography>}
    <Typography variant="caption">{DEADLINE_LABELS[item.deadline]} · {item.owner||'Sin responsable'}{item.kind==='item'&&item.revision?' · Rev. '+item.revision:''}</Typography>
    {item.pendingApplicability&&<Chip size="small" color="warning" variant="outlined" label="Aplicabilidad pendiente"/>}
  </Stack>;
}
function GroupTable({groups,label}){
  return <TableContainer component={Paper} variant="outlined"><Table size="small"><TableHead><TableRow>
    {[label,'Requeridos','Revisados/entregados','Bloqueos','Vencidos','Avance'].map(h=><TableCell key={h}>{h}</TableCell>)}</TableRow></TableHead>
    <TableBody>{groups.map(g=><TableRow key={g.name}><TableCell>{g.name}</TableCell><TableCell>{g.required}</TableCell><TableCell>{g.reviewed}</TableCell>
      <TableCell>{g.blockers}</TableCell><TableCell>{g.overdue}</TableCell><TableCell>{progressText(g)}</TableCell></TableRow>)}
      {!groups.length&&<TableRow><TableCell colSpan={6}>Sin entregables activos.</TableCell></TableRow>}
    </TableBody></Table></TableContainer>;
}
function Card({item}){
  return <Paper variant="outlined" sx={{p:1.2}}><Stack spacing={.5}>
    <Typography variant="body2" fontWeight={600}>{item.title}</Typography>
    <Typography variant="caption">{item.discipline} · {item.phase} · {item.counted?'Requerido':item.validNA?'No aplica':'Opcional'}</Typography>
    <Typography variant="caption">Rev. {item.revision||'—'} · {FRESHNESS_LABELS[item.freshness]} · {item.currentEvidence}/{item.totalEvidence}</Typography>
    <Typography variant="caption">Responsable: {item.owner||'Sin asignar'}</Typography>
    <Stack direction="row" spacing={.5} alignItems="center" flexWrap="wrap">
      <Chip size="small" variant="outlined" color={item.reviewed?'default':dueColor[item.due.state]||'default'} label={item.dueDate||'Sin fecha'}/>
      {item.pendingApplicability&&<Chip size="small" label="Aplicabilidad pendiente" color="warning" variant="outlined"/>}{item.blocker&&<Chip size="small" label="Bloqueo" color="error" variant="outlined"/>}
    </Stack>
    {(item.blocker||item.pendingApplicability)&&<Typography variant="caption">Acción documental: {item.nextAction}</Typography>}
    {item.reason&&<Typography variant="caption" color="warning.main">{item.reason}</Typography>}
  </Stack></Paper>;
}
function Kanban({report}){
  const [discipline,setDiscipline]=useState('all'),[required,setRequired]=useState('all'),[visible,setVisible]=useState({});
  return <Stack spacing={2}>
    <Alert severity="info">Tablero de solo lectura: los estados salen del checklist y su revisión vigente. Edita el entregable en el expediente, no aquí.</Alert>
    <Stack direction={{xs:'column',sm:'row'}} spacing={1}>
      <TextField select label="Especialidad del tablero" size="small" value={discipline} onChange={e=>{setDiscipline(e.target.value);setVisible({});}} sx={{minWidth:180}}>
        <MenuItem value="all">Todas</MenuItem>{report.disciplines.map(d=><MenuItem key={d.name} value={d.name}>{d.name}</MenuItem>)}
      </TextField>
      <TextField select label="Alcance del tablero" size="small" value={required} onChange={e=>{setRequired(e.target.value);setVisible({});}}>
        <MenuItem value="all">Todos activos</MenuItem><MenuItem value="required">Requeridos computables</MenuItem><MenuItem value="optional">Opcionales / N/A</MenuItem>
      </TextField>
    </Stack>
    <Box sx={{overflowX:'auto',display:'grid',gridTemplateColumns:'repeat(6,minmax(220px,1fr))',gap:1,pb:1}}>
      {STATUSES.map(s=>{
        const lane=report.kanban[s].filter(r=>(discipline==='all'||r.discipline===discipline)&&(required==='all'||(required==='required'?r.counted:!r.counted)));
        const n=visible[s]||limit;
        return <Box key={s} sx={{border:'1px solid',borderColor:'divider',bgcolor:'grey.50',p:1,borderRadius:1,minWidth:220}}>
          <Stack spacing={1}><Stack direction="row" justifyContent="space-between" alignItems="center"><Status status={s}/><Typography fontWeight={700}>{lane.length}</Typography></Stack>
            <Box sx={{maxHeight:520,overflowY:'auto'}}><Stack spacing={.75}>{lane.slice(0,n).map(r=><Card key={r.id} item={r}/>)}
              {!lane.length&&<Typography variant="caption" color="text.secondary">Sin documentos.</Typography>}
              {lane.length>n&&<Button size="small" onClick={()=>setVisible(v=>({...v,[s]:n+limit}))}>Mostrar {Math.min(limit,lane.length-n)} más</Button>}</Stack></Box>
          </Stack></Box>;
      })}
    </Box>
  </Stack>;
}
function Calendar({report}){
  const [show,setShow]=useState('open'),[visible,setVisible]=useState(limit),[month,setMonth]=useState(report.asOf.slice(0,7)),[selected,setSelected]=useState('');
  const events=report.calendar.filter(m=>show==='all'||!m.complete);
  const cells=calendarMonth(month,events),displayed=selected?events.filter(e=>e.date===selected):events;
  function move(delta){setMonth(m=>shiftMonth(m,delta));setSelected('');setVisible(limit);}
  return <Stack spacing={1}>
    <Stack direction={{xs:'column',sm:'row'}} justifyContent="space-between" alignItems={{sm:'center'}}>
      <Typography variant="h6">Calendario de hitos y entregables</Typography>
      <TextField select size="small" label="Mostrar calendario" value={show} onChange={e=>{setShow(e.target.value);setVisible(limit);}}>
        <MenuItem value="open">Pendientes</MenuItem><MenuItem value="all">Todos con fecha</MenuItem>
      </TextField>
    </Stack>
    <Typography variant="body2">Próximo hito requerido o fecha objetivo</Typography><Milestone item={report.nextMilestone}/>
    <Typography variant="caption">{report.overdueMilestones.length} hitos requeridos u objetivo vencidos. {report.summary.openWithoutDate} requeridos abiertos sin fecha.</Typography>
    <Stack direction="row" alignItems="center" justifyContent="space-between">
      <Button size="small" disabled={month==='0001-01'} onClick={()=>move(-1)}>Mes anterior</Button><Typography fontWeight={700}>{month}</Typography>
      <Button size="small" disabled={month==='9999-12'} onClick={()=>move(1)}>Mes siguiente</Button>
    </Stack>
    <Box sx={{overflowX:'auto'}}><Box sx={{display:'grid',gridTemplateColumns:'repeat(7,minmax(82px,1fr))',gap:.5,minWidth:574}}>
      {['Lun','Mar','Mié','Jue','Vie','Sáb','Dom'].map(day=><Typography key={day} textAlign="center" variant="caption" fontWeight={600}>{day}</Typography>)}
      {cells.map(cell=>cell.date?<Button key={cell.key} variant={selected===cell.date?'contained':'outlined'} color={cell.events.some(e=>!e.complete&&e.deadline==='overdue')?'error':'primary'}
        aria-label={cell.date+' · '+cell.events.length+(cell.events.length===1?' evento':' eventos')} aria-pressed={selected===cell.date} onClick={()=>{setSelected(cell.date);setVisible(limit);}}
        sx={{minHeight:62,display:'block',textAlign:'left',textTransform:'none',p:.7,borderColor:cell.date===report.asOf?'primary.main':'divider'}}>
        <Typography variant="body2" fontWeight={cell.date===report.asOf?700:400}>{cell.day}</Typography>
        {cell.events.length>0&&<Typography variant="caption">{cell.events.length} {cell.events.length===1?'hito':'hitos'}</Typography>}
      </Button>:<Box key={cell.key}/>)}
    </Box></Box>
    {selected&&<Stack direction="row" alignItems="center" spacing={1}><Typography variant="caption">Agenda del {selected}</Typography><Button size="small" onClick={()=>{setSelected('');setVisible(limit);}}>Ver todas las fechas</Button></Stack>}
    <TableContainer component={Paper} variant="outlined"><Table size="small"><TableHead><TableRow>{['Fecha','Entregable / objetivo','Responsable','Estado','Vencimiento'].map(h=><TableCell key={h}>{h}</TableCell>)}</TableRow></TableHead>
      <TableBody>{displayed.slice(0,visible).map(e=><TableRow key={e.kind+e.id}><TableCell>{e.date}</TableCell><TableCell>{e.title}{e.kind==='item'&&!e.required?' · Opcional':''}{e.kind==='item'&&e.revision?<Typography variant="caption" display="block">Rev. {e.revision}</Typography>:null}</TableCell><TableCell>{e.owner||'—'}</TableCell>
        <TableCell>{e.kind==='project'?'Objetivo declarado':<Stack spacing={.5} alignItems="flex-start"><Status status={e.status}/>{e.pendingApplicability&&<Chip size="small" label="Aplicabilidad pendiente" color="warning" variant="outlined"/>}</Stack>}</TableCell><TableCell>{e.complete?'Registrado':<Chip size="small" label={DEADLINE_LABELS[e.deadline]} color={dueColor[e.deadline]||'default'} variant="outlined"/>}</TableCell></TableRow>)}
        {!displayed.length&&<TableRow><TableCell colSpan={5}>No hay fechas en este alcance.</TableCell></TableRow>}
      </TableBody></Table></TableContainer>
      {displayed.length>visible&&<Button onClick={()=>setVisible(v=>v+limit)}>Más fechas</Button>}
  </Stack>;
}
export function ProjectReporting({dossier,asOf,onOpenApplicability}){
  const [date,setDate]=useCutoff(asOf),[window,setWindow]=useState(7),[tab,setTab]=useState(0);
  const report=useMemo(()=>civilDay(date)===null?null:deriveProject(dossier,date,window),[dossier,date,window]);
  return <Paper variant="outlined" sx={{p:2}}><Stack spacing={2}>
    <Typography variant="h6">Seguimiento documental del proyecto</Typography>
    <Controls date={date} setDate={setDate} window={window} setWindow={setWindow} onExport={report?()=>saveHTML(projectReportHTML(report),'informe-proyecto.html'):null}/>
    {!report?<Alert severity="error">Selecciona una fecha de corte válida.</Alert>:<>
      {report.project.archivedAt&&<Alert severity="info">Proyecto archivado. No se suma al progreso del portafolio activo.</Alert>}
      <Typography variant="caption" color="text.secondary">Responsable: {report.project.owner||'Sin asignar'} · actualización declarada: {report.project.updatedAt||'Sin fecha'} · revisión documental, no aprobación profesional.</Typography>
      <Metrics summary={report.summary}/>
      {report.summary.pendingApplicability>0&&<Stack direction={{xs:'column',sm:'row'}} alignItems={{sm:'center'}} spacing={1}>
        <Typography variant="body2">Aplicabilidad pendiente: {report.summary.pendingRequiredApplicability} requeridos · {report.summary.pendingApplicability-report.summary.pendingRequiredApplicability} opcionales. La evidencia recibida no resuelve esta decisión.</Typography>
        {onOpenApplicability&&!report.project.archivedAt&&<Button variant="outlined" size="small" onClick={onOpenApplicability}>Abrir decisiones pendientes en checklist</Button>}
      </Stack>}
      <Tabs value={tab} onChange={(_,v)=>setTab(v)} variant="scrollable" scrollButtons="auto" aria-label="Vistas de seguimiento"><Tab label="Resumen"/><Tab label="Kanban"/><Tab label="Calendario"/></Tabs>
      {tab===0&&<Stack spacing={2}>
        <Typography variant="subtitle2">Próximo hito</Typography><Milestone item={report.nextMilestone}/>
        <Divider/><Typography variant="subtitle2">Avance por especialidad</Typography><GroupTable groups={report.disciplines} label="Especialidad"/>
        <Typography variant="subtitle2">Avance por fase</Typography><GroupTable groups={report.phases} label="Fase"/>
        <Typography variant="subtitle2">Bloqueos requeridos ({report.blockers.length})</Typography>
        {report.blockers.slice(0,8).map(r=><Card key={r.id} item={r}/>)}
        {report.blockers.length>8&&<Button onClick={()=>setTab(1)}>Consultar todos en Kanban</Button>}
        {!report.blockers.length&&<Typography variant="body2" color="text.secondary">Sin bloqueos documentales detectados en los requisitos activos; no es aprobación de proyecto.</Typography>}
        <Typography variant="subtitle2">Aplicabilidad opcional pendiente ({report.summary.pendingApplicability-report.summary.pendingRequiredApplicability})</Typography>
        {report.items.filter(r=>!r.archived&&r.pendingApplicability&&!r.counted).slice(0,8).map(r=><Card key={r.id} item={r}/>)}
        {report.summary.pendingRequiredApplicability>0&&<Typography variant="caption">Los {report.summary.pendingRequiredApplicability} condicionales requeridos pendientes figuran también como bloqueos.</Typography>}
      </Stack>}
      {tab===1&&<Kanban key={report.project.id} report={report}/>}
      {tab===2&&<Calendar key={report.project.id} report={report}/>}
    </>}
  </Stack></Paper>;
}
export function PortfolioReporting({dossiers,asOf,onSelectProject,onSelectApplicability}){
  const [date,setDate]=useCutoff(asOf),[window,setWindow]=useState(7),[filter,setFilter]=useState('active');
  const report=useMemo(()=>civilDay(date)===null?null:derivePortfolio(dossiers,date,window),[dossiers,date,window]);
  return <Paper variant="outlined" sx={{p:2}}><Stack spacing={2}>
    <Typography variant="h6">Dashboard maestro del portafolio</Typography>
    <Controls date={date} setDate={setDate} window={window} setWindow={setWindow} onExport={report?()=>saveHTML(portfolioReportHTML(report),'informe-portafolio.html'):null}/>
    {!report?<Alert severity="error">Selecciona una fecha de corte válida.</Alert>:<>
      <Typography variant="body2">{report.activeProjects} proyectos activos · {report.archivedProjects} archivados · {report.projectsWithBlockers} activos con bloqueos · {report.overdueProjects} objetivos vencidos</Typography>
      <Metrics summary={report.summary}/>
      <Typography variant="subtitle2">Siguiente hito requerido del portafolio</Typography><Milestone item={report.nextMilestone}/>
      <TextField select label="Proyectos visibles" value={filter} onChange={e=>setFilter(e.target.value)} size="small" sx={{maxWidth:240}}>
        <MenuItem value="active">Activos</MenuItem><MenuItem value="all">Todos</MenuItem><MenuItem value="archived">Archivados</MenuItem><MenuItem value="blockers">Activos con bloqueos</MenuItem><MenuItem value="overdue">Activos con vencidos</MenuItem>
      </TextField>
      <TableContainer component={Paper} variant="outlined"><Table size="small"><TableHead><TableRow>{['Proyecto','Responsable','Objetivo','Avance requerido','Evidencia / revisión / entrega','Bloqueos / vencidos','Hito próximo','Abrir'].map(h=><TableCell key={h}>{h}</TableCell>)}</TableRow></TableHead>
        <TableBody>{report.projects.filter(p=>filter==='all'||(filter==='archived'?Boolean(p.project.archivedAt):!p.project.archivedAt&&(filter==='active'||(filter==='blockers'?p.summary.blockers>0:p.summary.overdue>0||p.target.state==='overdue'&&(p.summary.required===0||p.summary.reviewed<p.summary.required))))).map(p=><TableRow key={p.project.id}>
          <TableCell><Typography fontWeight={600} variant="body2">{p.project.name}</Typography><Typography variant="caption">{p.project.code} · {p.project.archivedAt?'Archivado':'Activo'}</Typography></TableCell>
          <TableCell>{p.project.owner||'—'}</TableCell><TableCell>{p.project.dueDate||'Sin fecha'}</TableCell><TableCell>{progressText(p.summary)} · {p.summary.reviewed}/{p.summary.required}</TableCell>
          <TableCell>{p.summary.present} / {p.summary.reviewed} / {p.summary.submitted}</TableCell><TableCell>{p.summary.blockers} / {p.summary.overdue}</TableCell><TableCell>{p.nextMilestone?p.nextMilestone.date+' · '+p.nextMilestone.title:'—'}</TableCell>
          <TableCell><Stack spacing={.5} alignItems="flex-start">{onSelectProject&&<Button size="small" onClick={()=>onSelectProject(p.project.id)} aria-label={'Abrir proyecto '+p.project.name}>Abrir</Button>}
            {!p.project.archivedAt&&p.summary.pendingApplicability>0&&<>{onSelectApplicability?<Button size="small" variant="outlined" onClick={()=>onSelectApplicability(p.project.id,p.project.createdAt)} aria-label={'Abrir decisiones de aplicabilidad pendientes de '+p.project.name}>{p.summary.pendingApplicability} decisiones de aplicabilidad</Button>:<Typography variant="caption">{p.summary.pendingApplicability} decisiones de aplicabilidad</Typography>}</>}</Stack></TableCell>
        </TableRow>)}</TableBody></Table></TableContainer>
      <Typography variant="caption">Avance ponderado por documentos requeridos, no promedio de porcentajes. Los proyectos archivados no participan en agregados. El informe imprimible incluye todos los proyectos y separa estados; no certifica aprobación técnica.</Typography>
    </>}
  </Stack></Paper>;
}
