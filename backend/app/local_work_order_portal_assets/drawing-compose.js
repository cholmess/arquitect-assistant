'use strict';
// Shared browser-only profile contract. Inputs are a *currently verified*
// canonical template catalogue (from either native composer) and explicit
// reusable mapping/placement decisions. No source/plan/approval inference.
window.nativeStationeryProfile=function({dParse,hash,enc}){
 const SCHEMA='office-native-stationery-profile/v1',MAX=128*1024;
 const modes={block:'office-native-titleblock/v1',flat:'office-native-titleblock-flat/v1',combined:'office-native-titleblock-combined/v1'};
 const baseRoles=['project_code','project_title','office','sheet_id','title','revision','date','prepared_by','discipline','level','scale','purpose'];
 const approval=/(?:firm[aa]|signatur|signed|aprob|approv|certific|timbre|sello|seal|revisad[oa]|reviewed|checked|verificad[oa]|verified|autorizad[oa]|authorized|vistobueno|visto[ _-]+bueno|(?:^|[^A-Za-z0-9])v[º°o.]?\s*b[º°o.]?(?![A-Za-z0-9]))/i;
 const need=(v,msg='Perfil de papelería no verificable.')=>{if(!v)throw Error(msg);};
 const exact=(x,keys)=>x!==null&&typeof x==='object'&&!Array.isArray(x)&&Object.keys(x).length===keys.length&&keys.every(k=>Object.hasOwn(x,k));
 // Profile numbers must round-trip through the existing strict
 // Python-compatible JSON parser, including very small finite coordinates.
 // An integer-valued coordinate has one profile representation (integer).
 const number=x=>{need(Number.isFinite(x),'Número de perfil no finito.');if(Number.isSafeInteger(x))return String(x);const a=Math.abs(x);return a<1e-4||a>=1e16?x.toExponential().replace(/e([+-])(\d)$/,(m,sign,exp)=>'e'+sign+'0'+exp):String(x);};
 const canon=x=>typeof x==='number'?number(x):Array.isArray(x)?'['+x.map(canon).join(',')+']':x!==null&&typeof x==='object'?'{'+Object.keys(x).sort().map(k=>JSON.stringify(k)+':'+canon(x[k])).join(',')+'}':JSON.stringify(x);
 const sha=v=>typeof v==='string'&&/^[a-f0-9]{64}$/.test(v);
 const handle=v=>typeof v==='string'&&/^[0-9A-Fa-f]{1,16}$/.test(v);
 const unique=a=>new Set(a).size===a.length,clone=x=>JSON.parse(JSON.stringify(x));
 const ordered=(selected,observed)=>canon(selected)===canon(observed.filter(x=>selected.includes(x)));
 async function catalogue({templateRaw,mode}){
  need(typeof templateRaw==='string'&&Object.hasOwn(modes,mode),'Elige un modo de papelería y su inventario exacto.');
  const p=dParse(templateRaw,true),t=p.value,i=t.identity;
  need(i&&Number.isSafeInteger(i.bytes)&&i.bytes>0&&i.bytes<=15*1024*1024&&sha(i.sha256)&&t.catalog?.source_sha256===i.sha256,'Inventario de plantilla no verificable.');
  // The catalogue's canonical lexical representation is independently
  // hashed, omitting only the identity field (the profile binds SHA+size).
  const scoped=mode==='flat'?t.flat_selection&&t.flat_catalog&&!t.combined_selection:mode==='combined'?t.combined_selection&&Array.isArray(t.combined_catalogs)&&!t.flat_selection:!t.flat_selection&&!t.combined_selection;
  need(scoped,'Modo y catálogo de papelería no coinciden.');
  return {t,identity:{bytes:i.bytes,sha256:i.sha256},catalog_sha256:await hash(enc.encode(p.without('identity')))};
 }
 function validate(t,mode,request,placement){
  const combined=mode==='combined',flat=mode==='flat';
  const rkeys=['schema','layout','static_text_handles','fields',...(flat?['geometry_handles']:['insert_handle']),...(combined?['paper_geometry_handles','paper_static_text_handles','excluded_paper_handles']:[])];
  const pkeys=['schema','reserved_rect_mm','viewport_rect_mm',...(combined?['paper_reserved_rects_mm','draft_warning_insert_mm']:[])];
  need(exact(request,rkeys)&&request.schema===modes[mode]&&typeof request.layout==='string'&&exact(placement,pkeys)&&placement.schema===(combined?'office-sheet-placement-combined/v1':'office-sheet-placement/v1'),'El perfil contiene campos ajenos, permisos, modo o decisiones no admitidas.');
  const hs=a=>Array.isArray(a)&&a.length<=1500&&a.every(handle)&&unique(a.map(x=>x.toUpperCase()));
  const validRoles=combined?[...baseRoles,'paper']:baseRoles;
  need(hs(request.static_text_handles)&&Array.isArray(request.fields)&&request.fields.length>=3&&request.fields.length<=48&&request.fields.every(f=>exact(f,flat?['source_handle','tag','role']:['tag','role'])&&typeof f.tag==='string'&&/^[A-Za-z0-9_.-]{1,64}(?![\s\S])/.test(f.tag)&&!approval.test(f.tag)&&validRoles.includes(f.role)&&(!flat||handle(f.source_handle)))&&unique(request.fields.map(f=>f.tag.toUpperCase()))&&unique(request.fields.map(f=>f.role))&&['sheet_id','revision','scale'].every(role=>request.fields.some(f=>f.role===role)),'Roles, tags o handles del perfil inválidos/repetidos.');
  let selected,wh;
  if(!flat){
   const candidates=t.catalog.candidates.filter(x=>x.candidate_flat_block&&x.layout===request.layout&&x.insert_handle===request.insert_handle);
   need(candidates.length===1&&handle(request.insert_handle),'INSERT/layout no observado en la plantilla actual.');
   selected=candidates[0];wh=t.catalog.flat_layouts.find(x=>x.layout===request.layout)?.paper_mm;
   need(ordered(request.static_text_handles,selected.text_labels.map(x=>x.handle))&&ordered(request.fields.map(f=>f.tag),selected.field_tags.map(x=>x.tag)),'Campo o texto estático no observado exactamente o fuera del orden del catálogo.');
  }
  if(flat||combined){
   const sel=flat?t.flat_selection:t.combined_selection,cats=flat?[t.flat_catalog]:t.combined_catalogs;
   need(sel.layout===request.layout&&Array.isArray(cats)&&cats.length>0&&cats.every(x=>x.layout===request.layout&&x.source_sha256===t.identity.sha256),'Layout/capas de papel no corresponden al catálogo actual.');
   const entities=cats.flatMap(x=>x.entities);need(unique(entities.map(x=>x.handle.toUpperCase())),'Catálogo con handles ambiguos.');
   const by=new Map(entities.map(e=>[e.handle,e])),geom=flat?request.geometry_handles:request.paper_geometry_handles,labels=flat?request.static_text_handles:request.paper_static_text_handles;
   need(hs(geom)&&geom.length>0&&hs(labels),'Selección de geometría de papel inválida.');
   need(geom.every(h=>by.has(h)&&!by.get(h).unsupported_geometry&&['LINE','LWPOLYLINE','CIRCLE','ARC'].includes(by.get(h).kind))&&labels.every(h=>by.has(h)&&!by.get(h).unsupported_geometry&&by.get(h).kind==='TEXT'),'Handle o clase de papel no observada/admitida.');
   const observed=entities.map(e=>e.handle);need(ordered(geom,observed)&&ordered(labels,observed),'Orden de handles de papel no coincide con catálogo.');
   const selectedHandles=[...geom,...labels];
   if(flat){need(request.fields.every(f=>by.has(f.source_handle)&&by.get(f.source_handle).kind==='TEXT'&&!by.get(f.source_handle).unsupported_geometry),'Campo plano no observado.');need(ordered(request.fields.map(f=>f.source_handle),observed),'Orden de campos planos no coincide con catálogo.');selectedHandles.push(...request.fields.map(f=>f.source_handle));}
   else{need(hs(request.excluded_paper_handles)&&ordered(request.excluded_paper_handles,observed),'Exclusiones de papel no observadas o fuera de orden.');selectedHandles.push(...request.excluded_paper_handles);need(selectedHandles.length===entities.length,'Decide explícitamente todos los handles del catálogo combinado.');}
   need(unique(selectedHandles.map(h=>h.toUpperCase())),'Selección de papel superpuesta.');
   wh=cats[0].paper_mm;need(cats.every(x=>canon(x.paper_mm)===canon(wh)),'Formato de papel contradictorio.');
  }
  need(Array.isArray(wh)&&wh.length===2&&wh.every(v=>Number.isFinite(v)&&v>0&&v<=2000),'Formato observado no verificable.');
  const rect=a=>Array.isArray(a)&&a.length===4&&a.every(Number.isFinite)&&a[0]>=0&&a[1]>=0&&a[0]<a[2]&&a[1]<a[3]&&a[2]<=wh[0]&&a[3]<=wh[1],sep=(a,b)=>Math.hypot(Math.max(0,a[0]-b[2],b[0]-a[2]),Math.max(0,a[1]-b[3],b[1]-a[3]))>=1;
  need(rect(placement.reserved_rect_mm)&&rect(placement.viewport_rect_mm)&&sep(placement.reserved_rect_mm,placement.viewport_rect_mm),'Áreas inválidas o sin separación de 1 mm respecto del viewport.');
  if(combined)need(Array.isArray(placement.paper_reserved_rects_mm)&&placement.paper_reserved_rects_mm.length>=1&&placement.paper_reserved_rects_mm.length<=12&&placement.paper_reserved_rects_mm.every(a=>rect(a)&&sep(a,placement.viewport_rect_mm))&&unique(placement.paper_reserved_rects_mm.map(canon))&&Array.isArray(placement.draft_warning_insert_mm)&&placement.draft_warning_insert_mm.length===2&&placement.draft_warning_insert_mm.every((v,i)=>Number.isFinite(v)&&v>=0&&v<=wh[i]),'Regiones reservadas o aviso de borrador inválidos.');
 }
 async function create({templateRaw,mode,request,placement}){
  const c=await catalogue({templateRaw,mode});validate(c.t,mode,request,placement);
  const value={schema:SCHEMA,template_identity:c.identity,mode,catalog_sha256:c.catalog_sha256,request:clone(request),placement:clone(placement)};
  value.profile_sha256=await hash(enc.encode(canon(value)));const raw=enc.encode(canon(value));need(raw.byteLength<=MAX,'Perfil de papelería fuera de 128 KiB.');
  // A profile we emit must itself be admissible without lexical changes.
  dParse(new TextDecoder('utf-8',{fatal:true}).decode(raw),true);return {raw,profile:value};
 }
 async function inspect(raw,{templateRaw,mode}){
  const bytes=typeof raw==='string'?enc.encode(raw):new Uint8Array(raw);need(bytes.byteLength>0&&bytes.byteLength<=MAX,'Perfil de papelería fuera de 128 KiB.');
  const p=dParse(new TextDecoder('utf-8',{fatal:true,ignoreBOM:true}).decode(bytes)),v=p.value,c=await catalogue({templateRaw,mode});
  need(exact(v,['schema','template_identity','mode','catalog_sha256','request','placement','profile_sha256'])&&v.schema===SCHEMA&&v.mode===mode&&exact(v.template_identity,['bytes','sha256'])&&canon(v.template_identity)===canon(c.identity)&&v.catalog_sha256===c.catalog_sha256&&sha(v.profile_sha256),'Perfil no corresponde a los bytes, modo y catálogo actuales.');
  need(p.canonical===canon(v),'Perfil contiene números o decisiones con representación distinta; usa el perfil exacto exportado.');
  need(await hash(enc.encode(p.without('profile_sha256')))===v.profile_sha256,'Huella interna del perfil no coincide.');
  validate(c.t,mode,v.request,v.placement);return {raw:bytes,profile:v};
 }
 function decisions(profile){
  const r=clone(profile.request),p=clone(profile.placement);
  r.confirm_blank_stationery=false;r.confirm_paper_mm=false;p.confirm_reserved_area=false;
  if(profile.mode!=='block'){r.confirm_standard_font_substitution=false;r.confirm_discard_xdata=false;}
  return {request:r,placement:p};
 }
 return {MAX,create,inspect,decisions};
};
// Pure UI composer of explicit choices. The ordinary server and exact
// response validator remain the only native/template/plan authority.
// Describes only the unit evidence in the already validated inventory; this
// is not an independent geometry read or common-coordinate verification.
function observedUnitText(source){
 const u=source.unit_evidence;
 if(!u||u.status!=='explicit'||!Number.isFinite(u.metres_per_unit)||u.metres_per_unit<=0)return 'Unidad IFC no verificable en este inventario.';
 const raw=[u.prefix,u.name].filter(x=>typeof x==='string'&&x).join(' ')||'nombre no informado';
 const kind=typeof u.ifc_class==='string'?u.ifc_class:'clase no informada';
 return 'Unidad IFC observada: '+raw+' ('+kind+') · factor informado: 1 unidad = '+String(u.metres_per_unit)+' m.';
}
function ordinaryGuidedChoices(root,report,mode,changed){
 const ROLES=['project_code','project_title','office','sheet_id','title','revision','date','prepared_by','discipline','level','scale','purpose'];
 const DISC=['arquitectura','estructura','electricidad','alcantarillado','agua_potable','hvac','calefaccion','ventilacion','gas','telecomunicaciones','residuos','aguas_lluvias','incendios','otra'];
 const schemas={block:'office-native-titleblock/v1',flat:'office-native-titleblock-flat/v1',combined:'office-native-titleblock-combined/v1'};
 const make=(tag,attrs={})=>Object.assign(document.createElement(tag),attrs);
 const group=(parent,title)=>{const e=make('details',{open:true,className:'dc-guide-group'});e.dataset.title=title;e.append(make('summary',{textContent:title}));const b=make('div');e.append(b);parent.append(e);return b;};
 const missing=items=>items.filter(e=>!e?.value?.trim()).length;
 const summarize=(body,description,pending)=>{const d=body?.parentElement,head=d?.querySelector(':scope > summary');if(!head)return;head.textContent=d.dataset.title+' · '+description+(pending?' · '+pending+' decisiones pendientes':' · sin verificar');head.classList.toggle('dc-pending',!!pending);};
 const closeGroup=(body,title)=>button(body,title,()=>{const d=body.parentElement;d.open=false;d.querySelector(':scope > summary').focus();});
 const legend=(p,title)=>{const f=make('fieldset');f.append(make('legend',{textContent:title}));p.append(f);return f;};
 const label=(p,title,e,key)=>{const l=make('label',{textContent:title+' '});e.dataset.key=key;l.append(e);p.append(l);return e;};
 const input=(p,title,key,type='text')=>label(p,title,make('input',{type,...(type==='number'?{step:'any'}:{})}),key);
 function options(e,rows,prior=''){e.replaceChildren(new Option('Elige explícitamente',''));for(const row of rows){const a=Array.isArray(row)?row:[row,row];e.add(new Option(String(a[1]),String(a[0])));}if(rows.some(r=>String(Array.isArray(r)?r[0]:r)===prior))e.value=prior;}
 const select=(p,title,key,rows)=>{const e=label(p,title,make('select'),key);options(e,rows);return e;};
 const button=(p,title,fn,key)=>{const b=make('button',{type:'button',textContent:title});if(key)b.dataset.key=key;b.addEventListener('click',fn);p.append(b);return b;};
 const fail=(e,msg)=>{if(e){for(let p=e.parentElement;p;p=p.parentElement)if(p.tagName==='DETAILS')p.open=true;e.focus();}throw Error(msg);};
 const req=(e,title)=>e?.value?.trim()?e.value:fail(e,'Completa '+title+'.');
 const num=(e,title)=>{const text=req(e,title),v=Number(text);if(!Number.isFinite(v)||v===0&&/[1-9]/.test(text.split(/[eE]/)[0]))fail(e,'Número no válido: '+title+'.');return v;};
 const yes=(e,title)=>{if(!e.checked)fail(e,'Confirma '+title+'.');return true;};
 const token=v=>/^[A-Za-z0-9_.-]{1,48}$/.test(v)&&v!=='.'&&v!=='..';
 const unique=a=>new Set(a).size===a.length;
 const coords=(p,title,key,count)=>{const f=legend(p,title);f.className='dc-coords';return Array.from({length:count},(_,i)=>input(f,['X mínima / X','Y mínima / Y','X máxima','Y máxima'][i],key+i,'number'));};
 root.replaceChildren();let seq=0,levels=[],tc=null,applying=false;const signal=()=>{if(!applying){summaries();changed();}};
 const p=group(root,'1. Proyecto, marco y formato');
 const project={id:input(p,'ID de orden','work_order_id'),reference:input(p,'Referencia de coordenadas comunes','reference'),common:input(p,'Declaro expresamente que las fuentes comparten coordenadas del proyecto','confirm_common','checkbox'),
  paper:select(p,'Papel','paper',['A3','A2','A1']),scale:select(p,'Escala 1:n','scale',[20,25,50,75,100,150,200,250,500]),rooms:select(p,'Etiquetas de recintos','room_tags',[['yes','Incluir etiquetas de recintos del IFC'],['no','No incluir etiquetas de recintos']]),
  code:input(p,'Código de proyecto','project_code'),title:input(p,'Título del proyecto','project_title'),office:input(p,'Oficina','office'),purpose:input(p,'Propósito documental','purpose')};
 closeGroup(p,'Contraer proyecto y marco');
 const sp=group(root,'2. Especialidad explícita de cada original IFC');
 const sources=report.sources.map((s,i)=>{const f=legend(sp,s.identity.name);f.append(make('p',{textContent:s.identity.sha256}),make('p',{textContent:observedUnitText(s),className:'dc-unit-note'}));const role=select(f,'Especialidad declarada','discipline',DISC);role.dataset.source=String(i);return {source:s,role};});
 closeGroup(sp,'Contraer selección de especialidades');
 const lp=group(root,'3. Niveles, cortes, vínculos exactos y registro de láminas'),levelRows=make('div');lp.append(make('p',{textContent:'Un alias de nivel por corte/banda. Para cada fuente elige expresamente el nivel STEP/GUID observado. Cada combinación requiere sus datos de lámina propios.'}),levelRows);
 const add=button(lp,'Agregar nivel explícito',addLevel,'add-level');closeGroup(lp,'Contraer niveles y registro');
 function sampleOptions(){if(!tc)return;const ids=levels.flatMap(l=>l.sheets.map(s=>s.sheet_id.value)).filter(Boolean);options(tc.sample,[...new Set(ids)],tc.sample.value);}
 function showSheetHeadings(){for(const l of levels)for(const [i,s] of l.sheets.entries())s.heading.textContent=(l.level.value||'Nivel pendiente')+' · '+(sources[i].role.value||'Especialidad pendiente')+' · '+sources[i].source.identity.name;sampleOptions();}
 for(const source of sources)source.role.addEventListener('change',showSheetHeadings);
 function addLevel(){
  if(levels.length>=8)return;
  const uid=++seq,body=group(levelRows,'Nivel '+uid),box=legend(body,'Decisiones del nivel '+uid);box.dataset.level=String(uid);
  const l={box,body,level:input(box,'Alias exacto del nivel','level'),z:input(box,'Plano de corte Z (m)','section_z','number'),lo:input(box,'Banda inferior (m)','band_bottom','number'),hi:input(box,'Banda superior (m)','band_top','number'),bindings:[],sheets:[]};levels.push(l);
  const bind=legend(box,'Vínculos entre este nivel y cada IFC');
  for(const [i,src] of sources.entries()){
   const choices=src.source.storeys.filter(x=>x.selectable_identity).map(x=>[x.step_id,(x.name||'Sin nombre')+' · STEP '+x.step_id+' · '+x.guid+' · origen m '+(x.placement_origin_m?.join(', ')||'')]);
   const e=select(bind,src.source.identity.name,'storey',choices);e.dataset.source=String(i);l.bindings.push(e);
  }
  const sh=legend(box,'Registro de láminas para este nivel');
  for(const [i,src] of sources.entries()){
   const f=legend(sh,'');f.dataset.source=String(i);f.dataset.sheet='true';const sheet={heading:f.querySelector('legend'),sheet_id:input(f,'Código de lámina','sheet_id'),title:input(f,'Título de lámina','title'),revision:input(f,'Revisión','revision'),date:input(f,'Fecha de lámina','date','date'),prepared_by:input(f,'Preparado por','prepared_by')};
   sheet.sheet_id.addEventListener('input',sampleOptions);l.sheets.push(sheet);
  }
  l.level.addEventListener('input',showSheetHeadings);
  button(box,'Quitar este nivel',()=>{levels=levels.filter(x=>x!==l);body.parentElement.remove();add.disabled=levels.length>=8;showSheetHeadings();signal();},'remove-level');
  closeGroup(body,'Contraer edición de este nivel');add.disabled=levels.length>=8;showSheetHeadings();signal();
 }
 const tp=group(root,'4. Papelería, campos y región reservada'),catalog=report.template,tcChoice=group(tp,'Campos y entidades de papel'),tcRegions=group(tp,'Regiones y viewport'),tcConfirm=group(tp,'Opciones y confirmaciones');
 tc={sample:select(tcChoice,'Lámina de muestra para valores de viñeta','sample_sheet_id',[]),fields:[],statics:[],paperRows:[],regions:[]};
 if(mode!=='flat'){
  const eligible=catalog.catalog.candidates.filter(x=>x.candidate_flat_block&&(mode!=='combined'||x.layout===catalog.combined_selection?.layout));
  tc.insert=select(tcChoice,'INSERT observado','insert_handle',eligible.map(x=>[x.insert_handle,x.layout+' · '+x.block_name+' · handle '+x.insert_handle]));
  const dest=make('div');tcChoice.append(dest);
  tc.insert.addEventListener('change',()=>{
   dest.replaceChildren();tc.fields=[];tc.statics=[];const row=eligible.find(x=>x.insert_handle===tc.insert.value);if(!row)return;
   const f=legend(dest,'Textos estáticos del bloque (selección expresa)');
   for(const x of row.text_labels){const e=input(f,'Incluir '+x.handle+' · '+x.text,'static_text_handle','checkbox');e.value=x.handle;tc.statics.push(e);}
   const g=legend(dest,'Roles de campos editables (deja en blanco los no elegidos)');
   for(const x of row.field_tags){const e=select(g,x.tag+' · '+x.handle,'field_role',mode==='combined'?[...ROLES,'paper']:ROLES);e.dataset.tag=x.tag;tc.fields.push({tag:x.tag,role:e});}
  });
 }
 if(mode==='flat'||mode==='combined'){
  const cats=mode==='flat'?[catalog.flat_catalog]:catalog.combined_catalogs;
  const f=legend(tcChoice,'Entidades directas observadas (decide cada handle expresamente)');
  for(const layer of cats||[])for(const e of layer.entities){
   const row=legend(f,layer.layer+' · '+e.kind+' · '+e.handle+(e.text?' · '+e.text:'')+(e.unsupported_geometry?' · no admitido':''));
   const choices=[['exclude','Excluir / no incluir']];
   if(!e.unsupported_geometry)choices.push(...(e.kind==='TEXT'?[['static','Texto estático'],...(mode==='flat'?[['field','Campo editable']]:[])]:[['geometry','Geometría']]));
   const decision=select(row,'Decisión '+e.handle,'paper_decision',choices);decision.dataset.handle=e.handle;
   const fields=make('div',{hidden:true});row.append(fields);const tag=input(fields,'Tag nuevo de campo','flat_tag'),role=select(fields,'Rol de campo','flat_role',ROLES);
   tag.dataset.handle=role.dataset.handle=e.handle;decision.addEventListener('change',()=>fields.hidden=decision.value!=='field');tc.paperRows.push({e,decision,tag,role});
  }
  tc.font=input(tcConfirm,'Confirmo sustitución explícita de fuente Standard cuando sea necesaria','font_substitution','checkbox');
  tc.xdata=input(tcConfirm,'Confirmo descarte explícito de XDATA cuando sea necesario','discard_xdata','checkbox');
 }
 tc.reserved=coords(tcRegions,'Área reservada de viñeta (mm)','reserved',4);tc.viewport=coords(tcRegions,'Viewport de modelo (mm)','viewport',4);
 if(mode==='combined'){
  const rg=legend(tcRegions,'Regiones reservadas de papel');const rr=make('div');rg.append(rr);
  button(rg,'Agregar región reservada',()=>{if(tc.regions.length>=12)return;const r=legend(rr,'Región '+(tc.regions.length+1));const a=coords(r,'Rectángulo de papel (mm)','paper_rect',4);tc.regions.push({r,a});button(r,'Quitar región',()=>{tc.regions=tc.regions.filter(x=>x.r!==r);r.remove();signal();});signal();},'add-paper-region');
  tc.warning=coords(tcRegions,'Inserción del aviso de borrador (mm)','warning',2);
 }
 tc.blank=input(tcConfirm,'Confirmo que la selección es papelería neutra autorizada, no aprobada','blank_stationery','checkbox');
 tc.mm=input(tcConfirm,'Confirmo papel en milímetros sin transformación','paper_mm','checkbox');
 tc.reserve=input(tcConfirm,'Confirmo áreas reservadas y viewport declarados','confirm_reserved_area','checkbox');
 closeGroup(tcChoice,'Contraer campos y entidades');closeGroup(tcRegions,'Contraer regiones y viewport');closeGroup(tcConfirm,'Contraer opciones y confirmaciones');closeGroup(tp,'Contraer papelería');
 function summaries(){
  const pMissing=missing([project.id,project.reference,project.paper,project.scale,project.rooms,project.code,project.title,project.office,project.purpose])+(!project.common.checked?1:0);
  summarize(p,(project.id.value||'sin ID')+' · '+(project.paper.value||'papel pendiente')+' / '+(project.scale.value?'1:'+project.scale.value:'escala pendiente'),pMissing);
  const roles=sources.map(s=>s.role.value),roleMissing=roles.filter(x=>!x).length+(roles.every(Boolean)&&(!unique(roles)||!roles.includes('arquitectura'))?1:0);
  summarize(sp,roles.filter(Boolean).length+'/'+sources.length+' especialidades declaradas',roleMissing);
  let levelMissing=levels.length?0:1;
  for(const l of levels){
   const sheets=l.sheets.flatMap(({heading,...s})=>Object.values(s)),pending=missing([l.level,l.z,l.lo,l.hi,...l.bindings,...sheets]);levelMissing+=pending;
   summarize(l.body,(l.level.value||'sin alias')+' · '+l.bindings.filter(e=>e.value).length+'/'+sources.length+' vínculos · '+l.sheets.filter(x=>x.sheet_id.value&&x.revision.value).length+'/'+sources.length+' láminas con código/rev',pending);
  }
  summarize(lp,levels.length+' niveles · '+levels.length*sources.length+' láminas declarables',levelMissing);
  const rolesChosen=mode==='flat'?tc.paperRows.filter(x=>x.decision.value==='field').map(x=>x.role.value):tc.fields.map(x=>x.role.value);
  const mandatory=['sheet_id','revision','scale'].filter(x=>!rolesChosen.includes(x)).length;
  const choiceMissing=mandatory+missing([tc.sample,...(mode==='flat'?[]:[tc.insert])])+tc.paperRows.filter(x=>!x.decision.value).length+tc.paperRows.filter(x=>x.decision.value==='field'&&(!x.tag.value||!x.role.value)).length;
  const regionMissing=missing([...tc.reserved,...tc.viewport,...(tc.warning||[]),...tc.regions.flatMap(x=>x.a)])+(mode==='combined'&&!tc.regions.length?1:0);
  const confirms=[tc.blank,tc.mm,tc.reserve].filter(x=>x.checked).length;
  summarize(tcChoice,(tc.insert?.value?'INSERT '+tc.insert.value:mode==='flat'?'papel plano':'INSERT pendiente')+' · '+rolesChosen.filter(Boolean).length+' roles · '+tc.paperRows.filter(x=>x.decision.value).length+'/'+tc.paperRows.length+' entidades',choiceMissing);
  summarize(tcRegions,(mode==='combined'?tc.regions.length+' regiones · ':'')+'viñeta y viewport',regionMissing);
  summarize(tcConfirm,confirms+'/3 declaraciones explícitas',3-confirms);
  summarize(tp,mode+' · '+rolesChosen.filter(Boolean).length+' roles · '+confirms+'/3 declaraciones',choiceMissing+regionMissing+3-confirms);
 }
 root.addEventListener('input',signal);root.addEventListener('change',signal);summaries();
 function readStationery(){
  const reqt={schema:schemas[mode],static_text_handles:[],fields:[]};
  if(mode!=='flat'){
   const h=req(tc.insert,'INSERT observado'),c=catalog.catalog.candidates.find(x=>x.insert_handle===h&&x.candidate_flat_block);
   if(!c)fail(tc.insert,'INSERT no observado.');reqt.layout=c.layout;reqt.insert_handle=h;reqt.static_text_handles=tc.statics.filter(x=>x.checked).map(x=>x.value);
   reqt.fields=tc.fields.filter(x=>x.role.value).map(x=>({tag:x.tag,role:x.role.value}));
  }
  if(mode==='flat'||mode==='combined'){
   if(mode==='flat'){reqt.layout=catalog.flat_selection.layout;reqt.geometry_handles=[];}
   else Object.assign(reqt,{paper_geometry_handles:[],paper_static_text_handles:[],excluded_paper_handles:[]});
   for(const row of tc.paperRows){const decision=req(row.decision,'decisión para handle '+row.e.handle);
    if(mode==='combined')reqt[decision==='geometry'?'paper_geometry_handles':decision==='static'?'paper_static_text_handles':'excluded_paper_handles'].push(row.e.handle);
    else if(decision==='geometry')reqt.geometry_handles.push(row.e.handle);
    else if(decision==='static')reqt.static_text_handles.push(row.e.handle);
    else if(decision==='field')reqt.fields.push({source_handle:row.e.handle,tag:req(row.tag,'tag de campo'),role:req(row.role,'rol de campo')});
   }
  }
  const mandatory=['sheet_id','revision','scale'].filter(x=>!reqt.fields.some(f=>f.role===x));
  const focus=tc.fields[0]?.role||tc.paperRows[0]?.decision||tc.insert;
  if(mandatory.length)fail(focus,'Faltan roles obligatorios de viñeta: '+mandatory.join(', ')+'.');
  if(!unique(reqt.fields.map(f=>f.role))||!unique(reqt.fields.map(f=>f.tag.toLowerCase())))fail(focus,'Roles o tags de viñeta repetidos.');
  const placement={schema:mode==='combined'?'office-sheet-placement-combined/v1':'office-sheet-placement/v1',reserved_rect_mm:tc.reserved.map(e=>num(e,'región viñeta')),viewport_rect_mm:tc.viewport.map(e=>num(e,'viewport'))};
  if(mode==='combined'){if(!tc.regions.length)fail(tp.querySelector('[data-key=add-paper-region]'),'Agrega una región reservada de papel.');placement.paper_reserved_rects_mm=tc.regions.map(r=>r.a.map(e=>num(e,'región papel')));placement.draft_warning_insert_mm=tc.warning.map(e=>num(e,'aviso de borrador'));}
  return {request:reqt,placement};
 }
 function applyStationery(profile){
  const r=profile.request,p=profile.placement;applying=true;
  // Clear current consent first, even if an unexpected control fails during
  // application. Project/frame values remain unmodified.
  tc.sample.value='';tc.blank.checked=false;tc.mm.checked=false;tc.reserve.checked=false;project.common.checked=false;
  if(tc.font)tc.font.checked=false;if(tc.xdata)tc.xdata.checked=false;
  try{
   if(mode!=='flat'){
    tc.insert.value=r.insert_handle;tc.insert.dispatchEvent(new Event('change',{bubbles:true}));
    for(const e of tc.statics)e.checked=r.static_text_handles.includes(e.value);
    for(const x of tc.fields)x.role.value=r.fields.find(f=>f.tag===x.tag)?.role||'';
   }
   for(const row of tc.paperRows){
    const h=row.e.handle;let decision='exclude';
    if((mode==='combined'?r.paper_geometry_handles:r.geometry_handles).includes(h))decision='geometry';
    else if((mode==='combined'?r.paper_static_text_handles:r.static_text_handles).includes(h))decision='static';
    const f=mode==='flat'?r.fields.find(x=>x.source_handle===h):null;if(f)decision='field';
    row.decision.value=decision;row.decision.dispatchEvent(new Event('change',{bubbles:true}));row.tag.value=f?.tag||'';row.role.value=f?.role||'';
   }
   for(const [i,e] of tc.reserved.entries())e.value=String(p.reserved_rect_mm[i]);
   for(const [i,e] of tc.viewport.entries())e.value=String(p.viewport_rect_mm[i]);
   if(mode==='combined'){
    for(const row of tc.regions)row.r.remove();tc.regions=[];
    for(const rect of p.paper_reserved_rects_mm){tp.querySelector('[data-key=add-paper-region]').click();const row=tc.regions.at(-1);for(const [i,e] of row.a.entries())e.value=String(rect[i]);}
    for(const [i,e] of tc.warning.entries())e.value=String(p.draft_warning_insert_mm[i]);
   }
  }finally{applying=false;signal();}
 }
 function read(){
  const workId=req(project.id,'ID de orden');if(!/^[A-Za-z0-9][A-Za-z0-9_.-]{0,120}$/.test(workId))fail(project.id,'ID de orden ASCII inválido.');
  const roles=sources.map(s=>req(s.role,'especialidad para '+s.source.identity.name));
  if(!unique(roles)||!roles.includes('arquitectura'))fail(sources[0].role,'Declara especialidades distintas, una de arquitectura.');
  if(!levels.length)fail(add,'Agrega al menos un nivel explícito.');
  const ls=levels.map(l=>{const name=req(l.level,'alias de nivel');if(!/^[A-Za-z0-9 _.-]{1,40}$/.test(name))fail(l.level,'Alias de nivel breve simple requerido.');
   const z=num(l.z,'corte'),lo=num(l.lo,'banda inferior'),hi=num(l.hi,'banda superior');
   if([z,lo,hi].some(v=>Math.abs(v)>1e6)||!(lo<z&&z<hi&&hi-lo<=20))fail(l.z,'Define corte dentro de banda vertical explícita de máximo 20 m.');
   return {level:name,section_z:z,band_bottom:lo,band_top:hi};});
  if(!unique(ls.map(l=>l.level.toLowerCase())))fail(levels[0].level,'Alias de nivel repetido.');
  const src=sources.map((s,i)=>{const rows=levels.map((l,j)=>{const v=Number(req(l.bindings[i],'nivel IFC exacto'));const hit=s.source.storeys.find(x=>x.selectable_identity&&x.step_id===v);if(!hit)fail(l.bindings[i],'Nivel IFC no observado.');
    return {level:ls[j].level,storey_guid:hit.guid,storey_step_id:hit.step_id};});
   if(!unique(rows.map(x=>x.storey_step_id)))fail(levels[0].bindings[i],'No reutilices un mismo nivel IFC en dos alias declarados.');
   return {name:s.source.identity.name,discipline:roles[i],level_bindings:rows};});
  const sheets=[];
  for(const [j,l] of levels.entries())for(const [i,s] of l.sheets.entries()){
   const sheet_id=req(s.sheet_id,'código de lámina'),revision=req(s.revision,'revisión de lámina');
   if(!token(sheet_id))fail(s.sheet_id,'Código de lámina sin espacios, máximo 48 caracteres.');
   if(!token(revision))fail(s.revision,'Revisión de lámina sin espacios, máximo 48 caracteres.');
   sheets.push({level:ls[j].level,discipline:roles[i],sheet_id,title:req(s.title,'título de lámina'),revision,date:req(s.date,'fecha de lámina'),prepared_by:req(s.prepared_by,'preparado por')});
  }
  if(!unique(sheets.map(s=>s.sheet_id.toLowerCase())))fail(levels[0].sheets[0].sheet_id,'Código de lámina repetido.');
  const code=req(project.code,'código de proyecto');if(!token(code))fail(project.code,'Código de proyecto inválido.');
  const paper=req(project.paper,'papel'),scale=num(project.scale,'escala'),sample=req(tc.sample,'lámina de muestra');
  if(!sheets.some(s=>s.sheet_id===sample))fail(tc.sample,'Selecciona una lámina declarada.');
  const q={schema:'drawing-production-choices/v1',inventory_sha256:report.inventory_sha256,work_order_id:workId,
   frame_declaration:{reference:req(project.reference,'referencia de coordenadas'),confirm_common_project_coordinates:yes(project.common,'coordenadas comunes')},
   sources:src,levels:ls,scale,paper,room_tags:req(project.rooms,'elección de etiquetas de recintos')==='yes',
   sheet_profile:{schema:'office-sheet-profile/v1',project_code:code,project_title:req(project.title,'título del proyecto'),office:req(project.office,'oficina'),purpose:req(project.purpose,'propósito'),sheets}};
  const {request:reqt,placement}=readStationery();
  reqt.confirm_blank_stationery=yes(tc.blank,'papelería neutra autorizada');reqt.confirm_paper_mm=yes(tc.mm,'papel mm');
  if(mode!=='block'){reqt.confirm_standard_font_substitution=tc.font.checked;reqt.confirm_discard_xdata=tc.xdata.checked;}
  placement.confirm_reserved_area=yes(tc.reserve,'regiones reservadas y viewport');
  const wh={A3:[420,297],A2:[594,420],A1:[841,594]}[paper],rect=a=>a[0]>=0&&a[1]>=0&&a[0]<a[2]&&a[1]<a[3]&&a[2]<=wh[0]&&a[3]<=wh[1],sep=(a,b)=>Math.hypot(Math.max(0,a[0]-b[2],b[0]-a[2]),Math.max(0,a[1]-b[3],b[1]-a[3]))>=1;
  if(!rect(placement.reserved_rect_mm))fail(tc.reserved[0],'Área reservada inválida o fuera del papel.');
  if(!rect(placement.viewport_rect_mm)||!sep(placement.reserved_rect_mm,placement.viewport_rect_mm))fail(tc.viewport[0],'Viewport inválido o sin separación de 1 mm respecto de la viñeta.');
  if(mode==='combined'){
   for(const [i,a] of placement.paper_reserved_rects_mm.entries())if(!rect(a)||!sep(a,placement.viewport_rect_mm))fail(tc.regions[i].a[0],'Región de papel inválida o sin separación de viewport.');
   if(placement.draft_warning_insert_mm.some((n,i)=>n<0||n>wh[i]))fail(tc.warning[0],'Aviso de borrador fuera de papel.');
  }
  q.template_selection={name:catalog.identity.name,sample_sheet_id:sample,request:reqt,placement};return q;
 }
 return {read,readStationery,applyStationery};
}
// Local-only UI. Every source, cut, role and native handle remains explicit;
// no model/template inference, no plan/execute inside this module.
window.setupDrawingComposer=function({access,token,hash,decode,enc,check,hex,readBounded,dParse,dEntries,dEq,dUnit,download,externalBusy,setBusy,useOrder,invalidateHandoff=()=>{}}){
 const $=id=>document.getElementById(id),M=1024*1024,CAP=32*M,INV=2*M,CHOICES=512*1024;
 let models=[],template=null,base=null,inventory=null,preview=null,order=null,epoch=0,abort=null,busy=false,guide=null,profileBusy=false,pendingProfile=null,readinessPins=null,manualGrantRequired=false;
 const profiles=window.nativeStationeryProfile({dParse,hash,enc});
 const json=v=>JSON.stringify(v,null,2),raw=v=>enc.encode(JSON.stringify(v)),ordinary=['office-native-titleblock/v1','office-native-titleblock-flat/v1','office-native-titleblock-combined/v1'];
 const schema=()=>ordinary[['block','flat','combined'].indexOf($('dc-mode').value)],names=()=>[...models.map(f=>f.name),template?.name],files=()=>[...models,template];
 const id=async b=>({bytes:b.byteLength,sha256:await hash(b)}),sameKeys=(a,b)=>a.length===b.length&&new Set(a).size===a.length&&new Set(b).size===b.length&&a.every(x=>b.includes(x));
 function manualAllowed(){return !manualGrantRequired||$('dc-manual-permission').checked;}
 function refresh(){const lock=!access||busy||profileBusy||externalBusy();$('dc-read').disabled=lock||!models.length||!template||!manualAllowed();$('dc-paper').disabled=lock||!base||!['flat','combined'].includes($('dc-mode').value)||!$('dc-layout').value||!pickedLayers().length||$('dc-mode').value==='flat'&&pickedLayers().length!==1||pickedLayers().length>8;$('dc-preview').disabled=lock||!inventory||inventory.report.status!=='explicit_choices_required'||!schema()||($('dc-advanced').checked?!$('dc-choices').value.trim():!guide);$('dc-compose').disabled=lock||!preview||!$('dc-confirm').checked;$('dc-use-order').disabled=lock||!order;$('dc-download-order').disabled=!order;$('dc-download-preview').disabled=lock||!preview;$('dc-download-inventory').disabled=!inventory;$('dc-seed').disabled=lock||!inventory||!schema();$('dc-form-to-json').disabled=lock||!guide;$('dc-form-to-json').hidden=$('dc-advanced').checked;const profileLock=lock||!guide||!inventory||$('dc-advanced').checked;$('dc-profile-panel').hidden=!guide||$('dc-advanced').checked;$('dc-profile-export').disabled=profileLock;$('dc-profile-import').disabled=profileLock;$('dc-profile-apply').disabled=profileLock||!pendingProfile;}
 function clearResult(){invalidateHandoff();preview=null;order=null;$('dc-confirm').checked=false;$('dc-confirm-section').hidden=true;$('dc-result').hidden=true;$('dc-preview-json').textContent='';$('dc-review-summary').replaceChildren();$('dc-confirm-hash').textContent='';$('dc-diagnostics').textContent='';}
 function clearProfile(){profileBusy=false;pendingProfile=null;$('dc-profile-preview').hidden=true;$('dc-profile-json').textContent='';$('dc-profile-status').textContent='';}
 function invalidate(whole=false){epoch++;abort?.abort();abort=null;busy=false;clearProfile();setBusy(false);clearResult();$('dc-error').textContent='';$('dc-operation').textContent='';if(whole){base=null;inventory=null;guide=null;$('dc-guided-form').replaceChildren();$('dc-advanced').checked=false;$('dc-advanced-wrap').hidden=true;$('dc-guided-form').hidden=false;$('dc-observed').hidden=true;$('dc-unit-summary').replaceChildren();$('dc-mode').value='';$('dc-layout').replaceChildren();$('dc-layers').replaceChildren();$('dc-choices-section').hidden=true;$('dc-choices').value='';$('dc-paper-entities').textContent='';$('dc-inventory-json').textContent='';$('dc-storeys').textContent='';$('dc-blocks').textContent='';$('dc-source-summary').textContent='';}refresh();}
 function paperChanged(){invalidate();guide=null;$('dc-guided-form').replaceChildren();inventory=$('dc-mode').value==='block'?base:null;$('dc-choices-section').hidden=!inventory;$('dc-choices').value='';$('dc-inventory-json').textContent=inventory?.text||'';$('dc-paper-entities').textContent='';if(inventory)seed();refresh();}
 function pickedLayers(){return [...$('dc-layers').querySelectorAll('input:checked')].map(x=>x.value);}
 function options(el,list){el.replaceChildren(new Option('Elige explícitamente',''));for(const v of list)el.add(new Option(v,v));}
 function showLayers(){const x=base?.report.template.catalog.flat_layouts.find(x=>x.layout===$('dc-layout').value);$('dc-layers').replaceChildren();for(const name of Object.keys(x?.eligible_layers||{})){const l=document.createElement('label'),c=document.createElement('input');c.type='checkbox';c.value=name;c.addEventListener('change',paperChanged);l.append(c,document.createTextNode(' '+name+' · '+x.eligible_layers[name]+' entidades'));$('dc-layers').append(l);}}
 function renderUnits(sources){
  const root=$('dc-unit-summary');root.replaceChildren();
  for(const s of sources){const row=document.createElement('p');row.className='dc-unit-note';row.textContent=s.identity.name+' · '+observedUnitText(s);root.append(row);}
  const note=document.createElement('p');note.textContent='Niveles, corte y banda se declaran en metros (m), aunque el IFC original declare otra unidad. Las regiones de papel DXF se declaran en milímetros (mm). No se cambian los originales ni se acredita alineación o marco común.';root.append(note);
 }
 function showBase(){const r=base.report;renderUnits(r.sources);$('dc-observed').hidden=false;$('dc-source-summary').textContent='Inventario exacto: '+r.status+' · SHA-256 '+r.inventory_sha256+(r.blockers.length?' · Bloqueos: '+r.blockers.map(x=>x.source+': '+x.reason).join(' | '):'');$('dc-storeys').textContent=json(r.sources.map(s=>({identity:s.identity,ifc_schema:s.ifc_schema,unit_evidence:s.unit_evidence,storeys:s.storeys})));$('dc-blocks').textContent=json(r.template.catalog||{});$('dc-diagnostics').textContent=json(r.blockers);options($('dc-layout'),(r.template.catalog?.flat_layouts||[]).map(x=>x.layout));$('dc-layout-label').hidden=true;$('dc-layers-wrap').hidden=true;$('dc-mode').value='';inventory=base;$('dc-inventory-json').textContent=base.text;}
 function seed(resetForm=true){if(!inventory||!schema())return;clearResult();const r=inventory.report,m=$('dc-mode').value,sel=m==='flat'?r.template.flat_selection:m==='combined'?r.template.combined_selection:null;
  const request={schema:schema(),...(sel?{layout:sel.layout}:{}),static_text_handles:[],fields:[],confirm_blank_stationery:false,confirm_paper_mm:false};
  if(m==='flat')Object.assign(request,{geometry_handles:[],confirm_standard_font_substitution:false,confirm_discard_xdata:false});
  if(m==='combined')Object.assign(request,{paper_geometry_handles:[],paper_static_text_handles:[],excluded_paper_handles:[],confirm_standard_font_substitution:false,confirm_discard_xdata:false});
  const placement={schema:m==='combined'?'office-sheet-placement-combined/v1':'office-sheet-placement/v1',confirm_reserved_area:false};
  $('dc-choices').value=json({schema:'drawing-production-choices/v1',inventory_sha256:r.inventory_sha256,frame_declaration:{confirm_common_project_coordinates:false},sources:r.sources.map(s=>({name:s.identity.name,level_bindings:[]})),levels:[],sheet_profile:{schema:'office-sheet-profile/v1',sheets:[]},template_selection:{name:r.template.identity.name,request,placement}});if(resetForm){$('dc-advanced').checked=false;$('dc-advanced-wrap').hidden=true;$('dc-guided-form').hidden=false;const root=$('dc-guided-form');const fresh=document.createElement('div');root.replaceChildren(fresh);guide=r.status==='explicit_choices_required'?ordinaryGuidedChoices(fresh,r,m,()=>invalidate()):null;}refresh();}
 async function post(path,a,b,fs,confirmation,signal){const h={'Authorization':'Bearer '+token,'Content-Type':'application/octet-stream'},inv=path==='drawing-inventory';h[inv?'X-Drawing-Spec-Length':'X-Drawing-Inventory-Length']=String(a.byteLength);h[inv?'X-Pins-Length':'X-Drawing-Choices-Length']=String(b.byteLength);if(confirmation)h['X-Confirmation-SHA256']=confirmation;
  const response=await fetch('/'+path,{method:'POST',headers:h,body:new Blob([a,b,...fs]),signal,cache:'no-store',credentials:'omit',mode:'same-origin',redirect:'error',referrerPolicy:'no-referrer'});const bytes=await readBounded(response,response.ok?INV:64*1024,signal);if(!response.ok){let m='Composición de dibujo no verificable.';try{m=JSON.parse(decode(bytes)).detail||m;}catch{}throw Error(m);}return bytes;}
 async function pin(fs,v){check(fs.length>=2&&fs.length<=7&&fs.every((f,i)=>f&&f.size>0&&f.size<=(i===fs.length-1?15:16)*M)&&fs.reduce((n,f)=>n+f.size,0)<=CAP,'Fuentes superan límites ordinarios / 32 MiB del portal.');check(fs.slice(0,-1).every(f=>/^[A-Za-z0-9][A-Za-z0-9_.-]{0,120}\.ifc$/i.test(f.name))&&/^[A-Za-z0-9][A-Za-z0-9_.-]{0,120}\.dxf$/i.test(fs.at(-1).name)&&new Set(fs.map(f=>f.name.toLowerCase())).size===fs.length,'Nombres IFC/DXF inválidos o repetidos.');const ids=[];for(const f of fs){check(v===epoch,'Selección cambió.');const b=await f.arrayBuffer();check(v===epoch&&b.byteLength===f.size,'Selección cambió.');ids.push({name:f.name,...await id(b)});}check(v===epoch&&new Set(ids.map(i=>i.sha256)).size===ids.length,'Fuentes duplicadas o selección cambió.');check(!readinessPins||dEq(ids,readinessPins),'Originales distintos del diagnóstico; repite diagnóstico o selecciona manualmente ambos originales.');return ids;}
 const limits=["Exact selected source and template metadata only; no automatic source, discipline, room, level, frame or titleblock selection.","Storey placement evidence is not frame alignment, containment coverage or a geometry plan.","Composer fills measured byte IDs and explicit repeated declarations only. Template preview confirmation is not a drawing plan confirmation or permission to execute.","Candidate work order requires separate source/geometry plan, human confirmation and verified derivative execution; no issue, approval or submission."];
 const tbLimits=["Un INSERT plano o entidades de papel seleccionadas explícitamente en layout milimétrico 1:1, sin márgenes/desplazamiento ni rotación; no se importa el dibujo fuente ni sus configuraciones de impresión.","Subset nativo: líneas, polilíneas rectas sin ancho, círculos, arcos, TEXT y ATTDEF seleccionados. Solo estilo Standard/txt, o sustitución de fuente explícitamente confirmada para entidades planas; sin MTEXT, HATCH, logos raster, XREF, bloques anidados o dinámicos.","Los valores de atributos/campos fuente nunca se trasladan; se construyen atributos editables exclusivamente de las vinculaciones declaradas. XDATA de entidades planas solo se descarta con confirmación explícita, sin transportar datos ocultos.","Fidelidad de coordenadas del subset y relectura verificadas; no se verifica ajuste de texto en celdas, apariencia, fuentes/CTB, impresión CAD, DWG, normativa o firma profesional.","El usuario debe confirmar que la geometría es papelería neutra autorizada y revisar visualmente la salida en su CAD. No contiene firmas ni aprobación generada."];
 const combinedLimit="Modo combinado explícito: se reconstruye el bloque editable junto con las entidades de papel elegidas en coordenadas exactas del layout. No se trasladan viewports, guías no imprimibles, otros objetos o valores anteriores. Las entidades de papel seleccionadas quedan dentro del bloque editable de destino; fuente sin cambios.";
 const obj=(v,k)=>v&&typeof v==='object'&&!Array.isArray(v)&&sameKeys(Object.keys(v),k);
 const canon=x=>Array.isArray(x)?'['+x.map(canon).join(',')+']':x!==null&&typeof x==='object'?'{'+Object.keys(x).sort().map(k=>JSON.stringify(k)+':'+canon(x[k])).join(',')+'}':JSON.stringify(x);
 const canonicalFields=fields=>'{'+[...fields.keys()].sort().map(k=>JSON.stringify(k)+':'+fields.get(k)).join(',')+'}';
 const int=(v,min,max)=>Number.isSafeInteger(v)&&min<=v&&v<=max;
 const str=(v,n=200)=>typeof v==='string'&&v.length>0&&v.length<=n;
 const guid=v=>typeof v==='string'&&/^[0-3][0-9A-Za-z_$]{21}$/.test(v);
 const handle=v=>typeof v==='string'&&/^[0-9a-fA-F]{1,16}$/.test(v);
 const coord=(v,n)=>Array.isArray(v)&&v.length===n&&v.every(x=>Number.isFinite(x));
 const boundedList=(v,n)=>Array.isArray(v)&&v.length<=n;
 function validCatalog(c,identity){
  check(obj(c,['source_sha256','schema','flat_schema','candidates','flat_layouts','limitations'])&&c.source_sha256===identity.sha256&&c.schema===ordinary[0]&&c.flat_schema===ordinary[1]&&dEq(c.limitations,tbLimits)&&boundedList(c.candidates,300)&&boundedList(c.flat_layouts,1500),'Catálogo de plantilla no corresponde a fuente exacta.');
  check(new Set(c.candidates.map(x=>x.insert_handle?.toUpperCase())).size===c.candidates.length&&new Set(c.flat_layouts.map(x=>x.layout)).size===c.flat_layouts.length,'Catálogo de plantilla contiene identidades repetidas.');
  for(const x of c.candidates){
   const keys=['layout','insert_handle','block_name','candidate_flat_block','reason'];check((obj(x,keys)||obj(x,[...keys,'types','field_tags','text_labels']))&&str(x.layout,160)&&handle(x.insert_handle)&&str(x.block_name,160)&&typeof x.candidate_flat_block==='boolean'&&(x.reason===null||str(x.reason,1024))&&(!x.candidate_flat_block||x.reason===null&&boundedList(x.field_tags,49)&&boundedList(x.text_labels,1500)),'Candidato de plantilla inválido.');
   if(x.field_tags)check(x.field_tags.every(z=>obj(z,['handle','tag'])&&handle(z.handle)&&str(z.tag,64))&&x.text_labels.every(z=>obj(z,['handle','text'])&&handle(z.handle)&&typeof z.text==='string'&&z.text.length<=160),'Campos observados de plantilla inválidos.');
  }
  for(const x of c.flat_layouts)check(obj(x,['layout','paper_mm','types','eligible_layers'])&&str(x.layout,160)&&(x.paper_mm===null||coord(x.paper_mm,2))&&x.types&&x.eligible_layers&&[...Object.values(x.types),...Object.values(x.eligible_layers)].every(v=>int(v,0,1000000)),'Inventario de layout inválido.');
 }
 function validPaper(c,identity,layout,layer){check(obj(c,['source_sha256','schema','layout','paper_mm','layer','entities','limitations'])&&c.source_sha256===identity.sha256&&c.schema===ordinary[1]&&c.layout===layout&&c.layer===layer&&coord(c.paper_mm,2)&&dEq(c.limitations,tbLimits)&&boundedList(c.entities,1500)&&new Set(c.entities.map(x=>x.handle?.toUpperCase())).size===c.entities.length,'Inventario de papel no corresponde a capa/layout/archivo exactos.');
  for(const x of c.entities){const keys={LINE:['start','end'],LWPOLYLINE:['points','closed'],CIRCLE:['center','radius'],ARC:['center','radius'],TEXT:['insert','text','style']}[x.kind];check(keys&&handle(x.handle)&&(obj(x,['handle','kind',...keys])||x.unsupported_geometry===true&&Object.keys(x).every(k=>['handle','kind','unsupported_geometry',...keys].includes(k))),'Registro de papel fuera de alcance.');}
 }
 function validateTemplateInventory(t,identity,spec,blockers){
  check(dEq(t.identity,identity)&&dEq(t.flat_selection,spec.flat_selection)&&dEq(t.combined_selection??null,spec.combined_selection),'Catálogo de plantilla no coincide con fuente/modo exacto.');
  const tkeys=['identity','flat_selection'];if(spec.combined_selection)tkeys.push('combined_selection');
  if(t.catalog){validCatalog(t.catalog,t.identity);tkeys.push('catalog');}else check(blockers.some(b=>b.source===t.identity.name),'Inventario listo sin catálogo de plantilla.');
  if(t.flat_catalog){check(!!spec.flat_selection,'Catálogo plano no seleccionado.');validPaper(t.flat_catalog,t.identity,spec.flat_selection.layout,spec.flat_selection.layer);tkeys.push('flat_catalog');}
  if(t.combined_catalogs){check(spec.combined_selection&&Array.isArray(t.combined_catalogs)&&dEq(t.combined_catalogs.map(x=>x.layer),spec.combined_selection.layers),'Capas combinadas no coinciden con selección.');for(const c of t.combined_catalogs)validPaper(c,t.identity,spec.combined_selection.layout,c.layer);tkeys.push('combined_catalogs');}
  check(obj(t,tkeys)&&(!spec.flat_selection||t.flat_catalog||blockers.some(b=>b.source===t.identity.name))&&(!spec.combined_selection||t.combined_catalogs||blockers.some(b=>b.source===t.identity.name)),'Inventario de plantilla contiene alcance no declarado.');
 }
 async function validInventory(bytes,ids,spec){const text=decode(bytes),p=dParse(text,true),r=p.value;
  check(obj(r,['schema','status','sources','template','blockers','source_selection_inferred','alignment_verified','design_inferred','professional_approval','limitations','inventory_sha256'])&&r.schema==='drawing-production-inventory/v1'&&['blocked','explicit_choices_required'].includes(r.status)&&Array.isArray(r.sources)&&boundedList(r.blockers,7)&&r.blockers.every(x=>obj(x,['source','reason'])&&ids.some(i=>i.name===x.source)&&str(x.reason,200))&&r.status===(r.blockers.length?'blocked':'explicit_choices_required')&&['source_selection_inferred','alignment_verified','design_inferred','professional_approval'].every(k=>r[k]===false)&&dEq(r.limitations,limits)&&hex(r.inventory_sha256)&&await hash(enc.encode(p.without('inventory_sha256')))===r.inventory_sha256&&dEq(r.sources.map(s=>s.identity),ids.slice(0,-1))&&dEq(r.template.identity,ids.at(-1))&&dEq(r.template.flat_selection,spec.flat_selection)&&dEq(r.template.combined_selection??null,spec.combined_selection),'Inventario no corresponde a selección exacta o atribuye aprobación.');
  for(const src of r.sources){
   const good=obj(src,['identity','ifc_schema','source_step_entities','unit_evidence','storeys','catalog_sha256']);
   check(good||obj(src,['identity','storeys'])&&src.storeys.length===0&&r.blockers.some(b=>b.source===src.identity.name),'Inventario de fuente IFC incompleto o inesperado.');
   if(!good)continue;
   check(str(src.ifc_schema,80)&&int(src.source_step_entities,1,2147483647)&&hex(src.catalog_sha256)&&dUnit(src.unit_evidence)&&boundedList(src.storeys,100)&&new Set(src.storeys.map(s=>s.step_id)).size===src.storeys.length,'Identidades de nivel o unidad IFC inválidas.');
   const rootsByStep=new Map(),rootsByGuid=new Map(),relationParents=new Map();
   function root(x,uniqueGuid){
    const prior=rootsByStep.get(x.step_id),byGuid=rootsByGuid.get(x.guid);
    check((!prior||dEq(prior,x))&&(!uniqueGuid||!byGuid||dEq(byGuid,x)),'Identidades STEP/GUID de nivel y ancestría contradictorias.');
    rootsByStep.set(x.step_id,x);if(uniqueGuid)rootsByGuid.set(x.guid,x);
   }
   for(const st of src.storeys)root({step_id:st.step_id,guid:st.guid,type:'IfcBuildingStorey'},st.guid_unique===true);
   for(const st of src.storeys){
    const eligible=st.guid_unique===true&&st.terminal_storey_guard?.status==='unique_terminal_storey_boundary'&&coord(st.placement_origin_m,3);
    check(obj(st,['step_id','guid','name','raw_elevation','placement_origin_m','guid_unique','terminal_storey_guard','selectable_identity'])&&int(st.step_id,1,2147483647)&&typeof st.guid_unique==='boolean'&&(!st.guid_unique||guid(st.guid))&&(st.name===null||typeof st.name==='string')&&(st.raw_elevation===null||Number.isFinite(st.raw_elevation))&&(st.placement_origin_m===null||coord(st.placement_origin_m,3))&&obj(st.terminal_storey_guard,['status','aggregation_chain'])&&str(st.terminal_storey_guard.status,128)&&boundedList(st.terminal_storey_guard.aggregation_chain,128)&&st.selectable_identity===eligible&&(!eligible||src.storeys.filter(x=>x.guid===st.guid).length===1),'Identidad de nivel no verificable o contradice elegibilidad.');
    let current={step_id:st.step_id,guid:st.guid,type:'IfcBuildingStorey'};const visited=new Set([current.step_id]),visitedGuids=new Set([current.guid]);
    for(const hop of st.terminal_storey_guard.aggregation_chain){const shape=x=>obj(x,['step_id','guid','type'])&&int(x.step_id,1,2147483647)&&str(x.type,128)&&(x.guid===null||typeof x.guid==='string');check(obj(hop,['child','aggregation_relationship','parent'])&&[hop.child,hop.aggregation_relationship,hop.parent].every(shape)&&dEq(hop.child,current)&&hop.aggregation_relationship.type==='IfcRelAggregates','Cadena de nivel no reproduce identidad declarada.');
     if(eligible){for(const x of [hop.aggregation_relationship,hop.parent]){check(guid(x.guid)&&!visited.has(x.step_id)&&!visitedGuids.has(x.guid),'Cadena de nivel elegible repetida o ambigua.');visited.add(x.step_id);visitedGuids.add(x.guid);root(x,true);}
      const rel=hop.aggregation_relationship.step_id,prior=relationParents.get(rel);check(!prior||dEq(prior,hop.parent),'Relación de agregación con padres contradictorios.');relationParents.set(rel,hop.parent);}
     current=hop.parent;
    }

   }
   check(src.storeys.some(s=>s.selectable_identity)||r.blockers.some(b=>b.source===src.identity.name),'Inventario listo sin nivel elegible.');
  }
  validateTemplateInventory(r.template,ids.at(-1),spec,r.blockers);
  return {raw:bytes,text,report:r,ids};
 }
 async function inventoryRun(paper=false){if(!access||busy||profileBusy||externalBusy()||!manualAllowed())return;clearProfile();const v=++epoch,c=new AbortController();abort=c;busy=true;setBusy(true);clearResult();$('dc-error').textContent='';$('dc-operation').textContent='Leyendo inventario exacto; no se planifica ni se genera geometría…';if(!paper){base=null;inventory=null;guide=null;$('dc-unit-summary').replaceChildren();$('dc-guided-form').replaceChildren();$('dc-observed').hidden=true;$('dc-choices-section').hidden=true;}refresh();try{
   const fs=files(),ids=await pin(fs,v);check(v===epoch&&!c.signal.aborted,'Selección cambió.');const mode=$('dc-mode').value,sel=paper?{layout:$('dc-layout').value,layers:pickedLayers()}:null,spec={models:ids.slice(0,-1).map(x=>x.name),template:ids.at(-1).name,flat_selection:paper&&mode==='flat'?{layout:sel.layout,layer:sel.layers[0]}:null,combined_selection:paper&&mode==='combined'?sel:null};
   const bytes=await post('drawing-inventory',raw(spec),raw(ids),fs,null,c.signal),r=await validInventory(bytes,ids,spec);if(v!==epoch)return;inventory=r;
   if(!paper){base=r;showBase();}else{renderUnits(r.report.sources);$('dc-paper-entities').textContent=json(r.report.template.flat_catalog||r.report.template.combined_catalogs||{});$('dc-inventory-json').textContent=r.text;$('dc-choices-section').hidden=false;seed();$('dc-diagnostics').textContent=json(r.report.blockers);}
  }catch(e){if(v===epoch&&!c.signal.aborted)$('dc-error').textContent=e.message;}finally{if(v===epoch){busy=false;abort=null;$('dc-operation').textContent='';setBusy(false);refresh();}}}
 function splitArray(text){
  check(text.startsWith('[')&&text.endsWith(']'),'Lista canónica inválida.');if(text==='[]')return [];
  const parts=[];let depth=0,quoted=false,escaped=false,start=1;
  for(let i=1;i<text.length-1;i++){const c=text[i];if(quoted){if(escaped)escaped=false;else if(c==='\\')escaped=true;else if(c==='"')quoted=false;}else if(c==='"')quoted=true;else if(c==='{'||c==='[')depth++;else if(c==='}'||c===']')depth--;else if(c===','&&depth===0){parts.push(text.slice(start,i));start=i+1;}}
  parts.push(text.slice(start,-1));return parts;
 }
 async function validateNativeTemplate(choice,inv,native,layouts,{t,profile,scale,paper}){
  const q={scale,paper},request=t.request,mode=request.schema,combined=mode===ordinary[2],flat=mode===ordinary[1];
  const reqKeys=['schema','layout','static_text_handles','fields','confirm_blank_stationery','confirm_paper_mm',...(flat?['geometry_handles','confirm_standard_font_substitution','confirm_discard_xdata']:['insert_handle',...(combined?['paper_geometry_handles','paper_static_text_handles','excluded_paper_handles','confirm_standard_font_substitution','confirm_discard_xdata']:[])])];
  check(ordinary.includes(mode)&&obj(t,['name','sample_sheet_id','request','placement'])&&t.name===inv.ids.at(-1).name&&obj(request,reqKeys)&&int(scale,1,10000)&&['A3','A2','A1'].includes(paper)&&obj(profile,['schema','project_code','project_title','office','purpose','sheets'])&&profile.schema==='office-sheet-profile/v1'&&boundedList(profile.sheets,72)&&profile.sheets.every(x=>obj(x,['level','discipline','sheet_id','title','revision','date','prepared_by']))&&Array.isArray(request.fields)&&request.fields.every(x=>obj(x,flat?['source_handle','tag','role']:['tag','role'])),'Campos de viñeta no admitidos.');
  const place=t.placement,wh={A3:[420,297],A2:[594,420],A1:[841,594]}[paper],rect=x=>coord(x,4)&&x[0]>=0&&x[1]>=0&&x[0]<x[2]&&x[1]<x[3]&&x[2]<=wh[0]&&x[3]<=wh[1],sep=(a,b)=>Math.hypot(Math.max(0,a[0]-b[2],b[0]-a[2]),Math.max(0,a[1]-b[3],b[1]-a[3]))>=1;
  check(obj(place,['schema','reserved_rect_mm','viewport_rect_mm','confirm_reserved_area',...(combined?['paper_reserved_rects_mm','draft_warning_insert_mm']:[])])&&place.schema===(combined?'office-sheet-placement-combined/v1':'office-sheet-placement/v1')&&place.confirm_reserved_area===true&&rect(place.reserved_rect_mm)&&rect(place.viewport_rect_mm)&&sep(place.reserved_rect_mm,place.viewport_rect_mm),'Confirma regiones y viewport exactos del formato declarado.');
  if(flat||combined)check(typeof request.confirm_standard_font_substitution==='boolean'&&typeof request.confirm_discard_xdata==='boolean'&&request.layout===(flat?inv.report.template.flat_selection?.layout:inv.report.template.combined_selection?.layout),'Modo/capa de papelería y opciones de sustitución no coinciden con inventario.');
  if(combined)check(Array.isArray(place.paper_reserved_rects_mm)&&place.paper_reserved_rects_mm.length>=1&&place.paper_reserved_rects_mm.length<=12&&new Set(place.paper_reserved_rects_mm.map(x=>JSON.stringify(x))).size===place.paper_reserved_rects_mm.length&&place.paper_reserved_rects_mm.every(x=>rect(x)&&sep(x,place.viewport_rect_mm))&&coord(place.draft_warning_insert_mm,2)&&place.draft_warning_insert_mm.every((x,i)=>x>=0&&x<=wh[i]),'Regiones combinadas o aviso de borrador no coinciden con formato.');
  const sample=profile.sheets.filter(s=>s.sheet_id===t.sample_sheet_id);check(sample.length===1,'Falta lámina de muestra explícita.');
  const meta=sh=>({...sh,project_code:profile.project_code,project_title:profile.project_title,office:profile.office,purpose:profile.purpose});
  const values=sh=>Object.fromEntries(request.fields.map(f=>[f.role,f.role==='scale'?'1:'+q.scale:f.role==='paper'?q.paper:meta(sh)[f.role]]));
  const tp=dParse(choice.fields.get('template_selection')),rp=dParse(tp.fields.get('request')),rf=new Map(rp.fields);
  check(request.confirm_blank_stationery===true&&request.confirm_paper_mm===true&&Array.isArray(request.fields)&&request.fields.length>=1&&request.fields.length<=48&&new Set(request.fields.map(x=>x.role)).size===request.fields.length,'Vinculación explícita de viñeta incompleta.');
  rf.set('source_sha256',canon(inv.ids.at(-1).sha256));rf.set('fields',canon(request.fields.map(f=>({...f,value:values(sample[0])[f.role]}))));if(combined)rf.set('declared_paper',canon(q.paper));
  const reqRaw=canonicalFields(rf),req=dParse(reqRaw,true).value;
  const ir=native.value.template,nh=native.value.confirmation_sha256,nKeys=['schema','source_sha256','layout','insert_handle','source_block','paper_mm','block_base','insertion_mm','entities'];
  if(flat)nKeys.push('font_substitutions','discarded_entity_xdata','unselected_layout_entities');else nKeys.push('omitted_unselected_text','omitted_unbound_fields');
  if(combined)nKeys.push('declared_paper','selected_paper_geometry_count','selected_paper_label_count','excluded_paper_entities','unselected_unsupported_layout_entities','paper_font_substitutions','paper_discarded_entity_xdata');
  check(obj(native.value,['status','source_sha256','template','selected_geometry','selected_labels','selected_fields','limitations','confirmation_sha256'])&&native.value.status==='office_titleblock_review_required'&&native.value.source_sha256===inv.ids.at(-1).sha256&&obj(ir,nKeys)&&ir.schema===mode&&ir.source_sha256===req.source_sha256&&ir.layout===req.layout&&ir.insert_handle===(flat?null:req.insert_handle)&&dEq(ir.paper_mm,{A3:[420,297],A2:[594,420],A1:[841,594]}[q.paper])&&boundedList(ir.entities,1500)&&dEq(native.value.limitations,combined?[...tbLimits,combinedLimit]:tbLimits),'Viñeta propuesta no corresponde a plantilla/modo o alcance exacto.');
  const block=flat?null:inv.report.template.catalog?.candidates.find(x=>x.layout===req.layout&&x.insert_handle===req.insert_handle);
  check(flat?ir.source_block===null&&ir.insert_handle===null:block?.candidate_flat_block===true&&ir.source_block===block.block_name,'Bloque/INSERT de plantilla no corresponde al catálogo exacto.');
  const geometryKeys={LINE:['start','end'],LWPOLYLINE:['points','closed'],CIRCLE:['center','radius'],ARC:['center','radius','start_angle','end_angle'],TEXT:['insert','height','rotation','width','oblique','halign','valign','text'],ATTDEF:['insert','height','rotation','width','oblique','halign','valign','tag','role','value']};
  const paperCatalog=flat?inv.report.template.flat_catalog?.entities:combined?inv.report.template.combined_catalogs.flatMap(c=>c.entities):[];
  for(const e of ir.entities){
   const k=geometryKeys[e.kind];check(k&&obj(e.style,Object.hasOwn(e.style||{},'true_color')?['color','lineweight','true_color']:['color','lineweight']),'Entidad de viñeta inválida.');
   const keys=['kind','style','source_handle',...k];
   if(['TEXT','ATTDEF'].includes(e.kind)&&(e.halign||e.valign))keys.push('align_point');
   if(Object.hasOwn(e,'source_style')){check((flat||e.source_scope==='paper')&&req.confirm_standard_font_substitution===true&&str(e.source_style,160),'Sustitución no declarada.');keys.push('source_style');}
   if(Object.hasOwn(e,'source_xdata_discarded')){check((flat||e.source_scope==='paper')&&req.confirm_discard_xdata===true&&e.source_xdata_discarded===true,'Descarte de XDATA no declarado.');keys.push('source_xdata_discarded');}
   if(e.source_scope==='paper'){check(combined&&e.kind!=='ATTDEF','Origen de papel no admitido.');keys.push('source_scope','source_paper_geometry');const xyz=k.filter(x=>['start','end','insert','center','points'].includes(x));if(e.align_point)xyz.push('align_point');check(obj(e.source_paper_geometry,xyz),'Coordenadas de papel de origen incompletas.');}
   check(obj(e,keys),'Entidad contiene campos de autoridad o geometría ajenos a esquema.');
   if(flat||e.source_scope==='paper'){
    const o=paperCatalog?.find(x=>x.handle.toUpperCase()===e.source_handle.toUpperCase());check(o&&o.kind===(flat&&e.kind==='ATTDEF'?'TEXT':e.kind),'Handle o tipo de papel no observado.');
    for(const key of ['start','end','insert','points','center','radius','closed'])if(Object.hasOwn(o,key)&&Object.hasOwn(e,key)){const actual=e.source_scope==='paper'&&Object.hasOwn(e.source_paper_geometry,key)?e.source_paper_geometry[key]:e[key];check(dEq(actual,o[key]),'Coordenadas de papel no reproducen inventario.');}
    if(e.kind==='TEXT'&&Object.hasOwn(o,'text'))check(e.text===o.text,'Texto estático no reproduce inventario.');
   }else if(e.kind==='ATTDEF')check(block.field_tags.some(x=>x.handle.toUpperCase()===e.source_handle.toUpperCase()&&x.tag===e.tag),'Definición de atributo no observada.');
   else if(e.kind==='TEXT')check(block.text_labels.some(x=>x.handle.toUpperCase()===e.source_handle.toUpperCase()&&x.text===e.text),'Texto de bloque no observado.');
  }
  const handles=ir.entities.map(x=>x.source_handle?.toUpperCase());check(handles.every(handle)&&new Set(handles).size===handles.length,'Handles de viñeta duplicados.');
  const fields=ir.entities.filter(e=>e.kind==='ATTDEF'),labels=ir.entities.filter(e=>e.kind==='TEXT'),geometry=ir.entities.filter(e=>!['ATTDEF','TEXT'].includes(e.kind));
  check(fields.length===req.fields.length&&fields.every(e=>req.fields.some(f=>e.tag===f.tag&&e.role===f.role&&e.value===f.value&&(!flat||e.source_handle===f.source_handle)))&&native.value.selected_fields===fields.length&&native.value.selected_labels===labels.length&&native.value.selected_geometry===geometry.length,'Campos de viñeta no corresponden a muestra declarada.');
  const hset=(rows,declared)=>sameKeys(rows.map(e=>e.source_handle.toUpperCase()),declared.map(h=>h.toUpperCase()));
  check(hset(labels.filter(e=>e.source_scope!=='paper'),req.static_text_handles)&&geometry.every(e=>['LINE','LWPOLYLINE','CIRCLE','ARC'].includes(e.kind)),'Etiquetas o geometría no admitidas.');
  if(flat)check(hset(geometry,req.geometry_handles),'Geometría plana diferente a selección.');
  else for(const kind of ['LINE','LWPOLYLINE','CIRCLE','ARC'])check(geometry.filter(e=>e.source_scope!=='paper'&&e.kind===kind).length===(block.types[kind]||0),'Inventario de geometría de bloque no reproduce catálogo.');
  if(combined){
   const catalogs=inv.report.template.combined_catalogs,layoutCatalog=inv.report.template.catalog.flat_layouts.find(x=>x.layout===req.layout),allHandles=[...req.paper_geometry_handles,...req.paper_static_text_handles,...req.excluded_paper_handles];
   check(layoutCatalog&&sameKeys(catalogs.map(x=>x.layer),Object.keys(layoutCatalog.eligible_layers))&&sameKeys(allHandles.map(h=>h.toUpperCase()),paperCatalog.map(e=>e.handle.toUpperCase()))&&ir.excluded_paper_entities.every(e=>catalogs.some(c=>c.layer===e.layer&&c.entities.some(x=>x.handle.toUpperCase()===e.handle.toUpperCase()&&x.kind===e.kind))),'Partición de todas las capas/entidades de papel no coincide con inventario.');
   check(ir.declared_paper===q.paper&&hset(geometry.filter(e=>e.source_scope==='paper'),req.paper_geometry_handles)&&hset(labels.filter(e=>e.source_scope==='paper'),req.paper_static_text_handles)&&sameKeys(ir.excluded_paper_entities.map(e=>e.handle.toUpperCase()),req.excluded_paper_handles.map(h=>h.toUpperCase()))&&ir.selected_paper_geometry_count===req.paper_geometry_handles.length&&ir.selected_paper_label_count===req.paper_static_text_handles.length&&ir.excluded_paper_entities.every(e=>obj(e,['handle','kind','layer']))&&ir.unselected_unsupported_layout_entities.every(e=>obj(e,['handle','kind','layer'])),'Selección/exclusión de papel no coincide.');
  }else check(ir.entities.every(e=>e.source_scope===undefined),'Geometría de modo distinto.');
  const irParsed=dParse(native.fields.get('template'),true),irFields=new Map(irParsed.fields);
  irFields.set('entities','['+splitArray(irFields.get('entities')).map(x=>dParse(x,true).without('value')).join(',')+']');
  const templateGeo=await hash(enc.encode(canonicalFields(irFields))),requestSha=await hash(enc.encode(reqRaw));
  check(Array.isArray(layouts)&&layouts.length===profile.sheets.length&&new Set(layouts.map(x=>x.sheet_id)).size===layouts.length,'Inventario de láminas contradictorio.');
  const layoutKeys=['schema','source_sha256','template_geometry_sha256','reserved_rect_mm','viewport_rect_mm','scale','values','template_request_sha256','template_confirmation_sha256'];if(combined)layoutKeys.push('paper_reserved_rects_mm','draft_warning_insert_mm');
  for(const row of layouts){const sh=profile.sheets.find(x=>x.sheet_id===row.sheet_id),l=row.layout;
   check(sh&&obj(row,['sheet_id','level','discipline','layout'])&&row.level===sh.level&&row.discipline===sh.discipline&&obj(l,layoutKeys)&&l.schema===t.placement.schema&&l.source_sha256===req.source_sha256&&l.template_geometry_sha256===templateGeo&&l.template_request_sha256===requestSha&&l.template_confirmation_sha256===nh&&l.scale===q.scale&&dEq(l.values,values(sh))&&['reserved_rect_mm','viewport_rect_mm',...(combined?['paper_reserved_rects_mm','draft_warning_insert_mm']:[])].every(k=>dEq(l[k],t.placement[k])),'Vinculación de lámina/viñeta no reproduce decisiones exactas.');
  }
  return canonicalFields(new Map([['schema',canon('ifc-office-template/v1')],['request',reqRaw],['confirmation_sha256',canon(nh)],['placement',tp.fields.get('placement')]]));
 }
 async function explicitCandidate(choiceBytes,inv,native,layouts){
  const choice=dParse(decode(choiceBytes)),q=choice.value,t=q.template_selection,profile=q.sheet_profile,request=t.request,mode=request.schema,combined=mode===ordinary[2],flat=mode===ordinary[1];
  check(obj(q,['schema','inventory_sha256','work_order_id','frame_declaration','sources','levels','scale','paper','room_tags','sheet_profile','template_selection'])&&obj(t,['name','sample_sheet_id','request','placement'])&&t.name===inv.ids.at(-1).name&&q.frame_declaration.confirm_common_project_coordinates===true&&int(q.scale,1,10000)&&['A3','A2','A1'].includes(q.paper)&&typeof q.room_tags==='boolean','Decisiones completas explícitas requeridas.');
  const reqKeys=['schema','layout','static_text_handles','fields','confirm_blank_stationery','confirm_paper_mm',...(flat?['geometry_handles','confirm_standard_font_substitution','confirm_discard_xdata']:['insert_handle',...(combined?['paper_geometry_handles','paper_static_text_handles','excluded_paper_handles','confirm_standard_font_substitution','confirm_discard_xdata']:[])])];
  check(obj(request,reqKeys)&&obj(q.frame_declaration,['reference','confirm_common_project_coordinates'])&&str(q.frame_declaration.reference,250)&&boundedList(q.levels,8)&&q.levels.length>0&&q.levels.every(l=>obj(l,['level','section_z','band_bottom','band_top'])&&str(l.level,40)&&[l.section_z,l.band_bottom,l.band_top].every(Number.isFinite)&&l.band_bottom<l.section_z&&l.section_z<l.band_top&&l.band_top-l.band_bottom<=20)&&obj(profile,['schema','project_code','project_title','office','purpose','sheets'])&&profile.schema==='office-sheet-profile/v1'&&boundedList(profile.sheets,72)&&profile.sheets.every(x=>obj(x,['level','discipline','sheet_id','title','revision','date','prepared_by']))&&request.fields.every(x=>obj(x,flat?['source_handle','tag','role']:['tag','role'])),'Campos de decisión no admitidos.');
  const specRaw=await validateNativeTemplate(choice,inv,native,layouts,{t,profile,scale:q.scale,paper:q.paper});
  check(Array.isArray(q.sources),'Declara fuentes IFC explícitas.');
  const labels=q.levels.map(l=>l.level),rolesList=q.sources.map(x=>x.discipline),allowed=['arquitectura','estructura','electricidad','alcantarillado','agua_potable','hvac','calefaccion','ventilacion','gas','telecomunicaciones','residuos','aguas_lluvias','incendios','otra'];
  check(typeof q.work_order_id==='string'&&/^[A-Za-z0-9][A-Za-z0-9_.-]{0,120}(?![\s\S])/.test(q.work_order_id)&&labels.every(l=>/^[A-Za-z0-9 _.-]{1,40}(?![\s\S])/.test(l))&&new Set(labels.map(l=>l.toLowerCase())).size===labels.length
       &&q.levels.every(l=>[l.section_z,l.band_bottom,l.band_top].every(x=>Math.abs(x)<=1e6))&&[20,25,50,75,100,150,200,250,500].includes(q.scale),
       'Cortes, escala o alias de nivel no admitidos.');
  const sourceIds=new Map(inv.ids.slice(0,-1).map(x=>[x.name,x]));check(Array.isArray(q.sources)&&q.sources.length===sourceIds.size&&sameKeys(q.sources.map(x=>x.name),[...sourceIds.keys()])&&new Set(rolesList).size===q.sources.length&&rolesList.every(r=>allowed.includes(r))&&rolesList.includes('arquitectura'),'Fuentes/especialidades explícitas diferentes a inventario.');
  for(const src of q.sources){const observed=inv.report.sources.find(x=>x.identity.name===src.name),bindings=src.level_bindings;
   check(obj(src,['name','discipline','level_bindings'])&&Array.isArray(bindings)&&sameKeys(bindings.map(b=>b.level),labels)&&new Set(bindings.map(b=>b.storey_step_id)).size===bindings.length&&new Set(bindings.map(b=>b.storey_guid)).size===bindings.length
        &&bindings.every(b=>obj(b,['level','storey_step_id','storey_guid'])&&int(b.storey_step_id,1,2147483647)&&guid(b.storey_guid)&&observed.storeys.some(x=>x.selectable_identity&&x.guid===b.storey_guid&&x.step_id===b.storey_step_id)),
        'Cada fuente necesita exactamente un vínculo STEP/GUID observado y distinto por alias declarado.');
  }
  const sheetKey=(level,role)=>level+'|'+role,sheetId=x=>typeof x==='string'&&/^[A-Za-z0-9_.-]{1,48}(?![\s\S])/.test(x)&&!['.','..'].includes(x);
  const validDate=x=>typeof x==='string'&&/^[0-9]{4}-[0-9]{2}-[0-9]{2}(?![\s\S])/.test(x)&&Number(x.slice(0,4))>0&&Number.isFinite(Date.parse(x+'T00:00:00Z'))&&new Date(x+'T00:00:00Z').toISOString().slice(0,10)===x;
  const plain=(x,n)=>typeof x==='string'&&x.length>=1&&x.length<=n&&x===x.trim()&&!/[\p{Cc}\p{Cf}\p{Cs}]/u.test(x);
  check(sheetId(profile.project_code)&&plain(profile.project_title,90)&&plain(profile.office,60)&&plain(profile.purpose,50)
       &&sameKeys(profile.sheets.map(s=>sheetKey(s.level,s.discipline)),labels.flatMap(l=>rolesList.map(r=>sheetKey(l,r))))
       &&profile.sheets.every(s=>typeof s.level==='string'&&typeof s.discipline==='string'&&sheetId(s.sheet_id)&&sheetId(s.revision)&&plain(s.title,95)&&plain(s.prepared_by,60)&&validDate(s.date))
       &&new Set(profile.sheets.map(s=>s.sheet_id.toLowerCase())).size===profile.sheets.length,
       'Registro de láminas debe cubrir exactamente cada combinación nivel/especialidad sin duplicaciones.');
  const sources=q.sources.map(x=>({identity:sourceIds.get(x.name),discipline:x.discipline,level_bindings:x.level_bindings})),roles=Object.fromEntries(q.sources.map(x=>[x.name,x.discipline]));
  const cfg=new Map([['levels',choice.fields.get('levels')],['scale',choice.fields.get('scale')],['paper',choice.fields.get('paper')],['room_tags',choice.fields.get('room_tags')],['confirm_common_coordinates','true'],['sheet_profile',choice.fields.get('sheet_profile')],['disciplines',canon(roles)],['native_titleblock',specRaw]]);
  const candidate=canonicalFields(new Map([['schema',canon('drawing-production-work-order/v1')],['work_order_id',choice.fields.get('work_order_id')],['frame_declaration',choice.fields.get('frame_declaration')],['sources',canon(sources)],['native_template',canon(inv.ids.at(-1))],['compiler_manifest',canonicalFields(cfg)]]));
  dEntries(dParse(candidate,true).value);return enc.encode(candidate);
 }
 async function validateDiagnostic(bytes,inv,choiceBytes){const text=decode(bytes),p=dParse(text,true),r=p.value,keys=['schema','status','inventory_sha256','choices_raw','professional_approval','candidate_order_emitted','drawing_execution_performed','limitations'];
  check(r.schema==='drawing-production-composer-result/v1'&&['inventory_blocked','choices_required','template_preview_required'].includes(r.status)&&r.inventory_sha256===inv.report.inventory_sha256&&dEq(r.choices_raw,await id(choiceBytes))&&dEq(r.limitations,limits)&&['professional_approval','candidate_order_emitted','drawing_execution_performed'].every(k=>r[k]===false),'Candidata no corresponde a decisiones exactas o atribuye ejecución/aprobación.');
  if(r.status!=='template_preview_required'){check(obj(r,[...keys,'missing_choices',...(r.status==='inventory_blocked'?['blockers']:[])])&&boundedList(r.missing_choices,5000)&&r.missing_choices.every(x=>str(x,300))&&(r.status!=='inventory_blocked'||dEq(r.blockers,inv.report.blockers)),'Diagnóstico contradictorio.');return {r,text};}
  check(obj(r,[...keys,'inventory_raw','template_preview','native_layouts','candidate_order_raw','required_template_confirmation_sha256','native_template_preview_confirmation_sha256','template_confirmation_performed'])&&r.template_confirmation_performed===false&&hex(r.required_template_confirmation_sha256)&&hex(r.native_template_preview_confirmation_sha256)&&dEq(r.inventory_raw,await id(inv.raw))&&int(r.candidate_order_raw?.bytes,1,CHOICES)&&hex(r.candidate_order_raw.sha256)&&Array.isArray(r.native_layouts)&&r.native_layouts.length>0&&r.native_layouts.length<=72,'Confirmación de plantilla contradictoria.');
  const native=dParse(p.fields.get('template_preview'),true);check(native.value.confirmation_sha256===r.native_template_preview_confirmation_sha256&&await hash(enc.encode(native.without('confirmation_sha256')))===native.value.confirmation_sha256,'Vista previa de viñeta no conserva huella exacta.');
  const expected=await explicitCandidate(choiceBytes,inv,native,r.native_layouts);
  check(dEq(r.candidate_order_raw,await id(expected)),'Candidata de orden no reproduce decisiones exactas.');
  const outer='{'+['candidate_order_raw','choices_raw','inventory_raw','native_layouts','native_preview','schema'].map(k=>JSON.stringify(k)+':'+(k==='schema'?'"drawing-production-composition-confirmation/v1"':p.fields.get(k==='native_preview'?'template_preview':k))).join(',')+'}';check(await hash(enc.encode(outer))===r.required_template_confirmation_sha256,'Huella de confirmación de composición no coincide.');return {r,text,choiceBytes,expected};}
 function showReviewSummary(p,inv){
  const root=$('dc-review-summary'),order=dParse(decode(p.expected),true).value,cfg=order.compiler_manifest,req=cfg.native_titleblock.request,place=cfg.native_titleblock.placement;
  root.replaceChildren();
  const add=(parent,tag,text,cls)=>{const e=document.createElement(tag);e.textContent=text;if(cls)e.className=cls;parent.append(e);return e;};
  add(root,'h3','Composición declarada · '+cfg.sheet_profile.project_code+' · '+cfg.sheet_profile.sheets.length+' láminas');
  add(root,'p',order.sources.length+' IFC explícitos · '+cfg.levels.length+' niveles · '+cfg.paper+' · escala 1:'+cfg.scale+' · '+(cfg.room_tags?'etiquetas de recintos solicitadas':'sin etiquetas de recintos solicitadas'));
  for(const src of order.sources){
   const card=document.createElement('div');card.className='dc-review-card';root.append(card);
   add(card,'h4',src.discipline+' · '+src.identity.name);
   add(card,'p','SHA-256 '+src.identity.sha256,'dc-evidence-line');
   const observed=inv.report.sources.find(x=>x.identity.name===src.identity.name);if(observed)add(card,'p',observedUnitText(observed),'dc-unit-note');
   for(const b of src.level_bindings){
    const level=cfg.levels.find(x=>x.level===b.level),sheet=cfg.sheet_profile.sheets.find(x=>x.level===b.level&&x.discipline===src.discipline);
    add(card,'p','Lámina '+sheet.sheet_id+' · REV '+sheet.revision+' · '+sheet.title);
    add(card,'p',b.level+' · STEP '+b.storey_step_id+' · GUID '+b.storey_guid,'dc-evidence-line');
    add(card,'p','Corte '+level.section_z+' m · banda ['+level.band_bottom+', '+level.band_top+'] m');
   }
  }
  const card=document.createElement('div');card.className='dc-review-card';root.append(card);
  const label=req.schema===ordinary[2]?'bloque + papel':req.schema===ordinary[1]?'papel plano':'bloque INSERT';
  add(card,'h4','Papelería declarada · '+label+' · '+req.layout+(req.insert_handle?' · INSERT '+req.insert_handle:''));
  add(card,'p',order.native_template.name+' · SHA-256 '+order.native_template.sha256,'dc-evidence-line');
  add(card,'p',req.fields.length+' campos editables · '+req.fields.map(x=>x.tag+' → '+x.role).join(' · '));
  add(card,'p','Área reservada (mm): ['+place.reserved_rect_mm.join(', ')+'] · viewport (mm): ['+place.viewport_rect_mm.join(', ')+']');
  if(place.paper_reserved_rects_mm)add(card,'p',place.paper_reserved_rects_mm.length+' regiones de papel declaradas · aviso borrador (mm): ['+place.draft_warning_insert_mm.join(', ')+']. Los límites exactos de todas las regiones están en el JSON.');
  add(root,'p','Pendiente: plan de geometría y alcance real, omisiones, ajuste de etiquetas/viñeta, impresión y revisión humana. La composición no verifica alineación, diseño, normativa ni aprobación. Revisa también el JSON exacto antes de confirmar.','warning');
 }
 async function composeRun(confirm=false){if(!access||busy||profileBusy||externalBusy()||!inventory||confirm&&(!preview||!$('dc-confirm').checked))return;const old=preview,v=++epoch,c=new AbortController();abort=c;busy=true;setBusy(true);clearResult();$('dc-error').textContent='';$('dc-operation').textContent=confirm?'Reproduciendo candidata exacta confirmada…':'Comprobando decisiones y papelería sin planificar…';refresh();try{
   const inv=inventory,selectedFiles=files(),choiceBytes=$('dc-advanced').checked?enc.encode($('dc-choices').value):raw(guide.read());check(choiceBytes.byteLength>0&&choiceBytes.byteLength<=CHOICES,'Decisiones fuera de límite 512 KiB.');const q=dParse(decode(choiceBytes)).value;check(q.inventory_sha256===inv.report.inventory_sha256&&q.schema==='drawing-production-choices/v1'&&q.template_selection?.request?.schema===schema(),'Decisiones no vinculadas al inventario y modo actual.');if(confirm)check(dEq(await id(choiceBytes),old.r.choices_raw),'Decisiones cambiaron; repite candidata.');
   const selectedIds=await pin(selectedFiles,v);check(v===epoch&&!c.signal.aborted&&dEq(selectedIds,inv.ids),'Fuentes cambiaron; vuelve a inventariar.');
   const bytes=await post(confirm?'drawing-compose':'drawing-compose-preview',inv.raw,choiceBytes,selectedFiles,confirm?old.r.required_template_confirmation_sha256:null,c.signal);if(v!==epoch)return;
   if(!confirm){const p=await validateDiagnostic(bytes,inv,choiceBytes);if(v!==epoch)return;if(p.r.status==='template_preview_required'){showReviewSummary(p,inv);preview=p;$('dc-confirm-section').hidden=false;$('dc-preview-json').textContent=p.text;$('dc-confirm-hash').textContent='SHA-256 de composición exacta: '+p.r.required_template_confirmation_sha256;}else $('dc-diagnostics').textContent=json({status:p.r.status,missing_choices:p.r.missing_choices,blockers:p.r.blockers});}
   else{check(dEq(await id(bytes),old.r.candidate_order_raw)&&bytes.byteLength===old.expected.byteLength&&bytes.every((x,i)=>x===old.expected[i]),'Orden compuesta no coincide con candidata confirmada.');const p=dParse(decode(bytes),true),entries=dEntries(p.value);check(sameKeys(entries.map(x=>x.name),inv.ids.map(x=>x.name))&&entries.every(x=>dEq(x,inv.ids.find(y=>y.name===x.name))),'Orden no corresponde a originales exactos.');if(v!==epoch)return;order={raw:bytes,files:selectedFiles};$('dc-order-sha').textContent='Orden compuesta, sin plan ni ejecución. SHA-256 '+old.r.candidate_order_raw.sha256;$('dc-result').hidden=false;}
  }catch(e){if(v===epoch&&!c.signal.aborted)$('dc-error').textContent=e.message;}finally{if(v===epoch){busy=false;abort=null;$('dc-operation').textContent='';setBusy(false);refresh();}}}
 async function profileContext(inv,selected,mode,v){
  check(inv&&selected&&guide&&!$('dc-advanced').checked&&v===epoch,'Completa inventario exacto y formulario guiado.');
  const templateRaw=dParse(inv.text,true).fields.get('template'),expected=inv.ids.at(-1),buffer=await selected.arrayBuffer();
  check(v===epoch&&inventory===inv&&template===selected&&$('dc-mode').value===mode&&buffer.byteLength===expected.bytes&&selected.size===expected.bytes&&await hash(buffer)===expected.sha256,'Plantilla actual cambió; vuelve a inventariar.');
  check(v===epoch&&inventory===inv&&template===selected&&!externalBusy(),'Selección cambió u operador ocupado.');return {templateRaw,mode};
 }
 async function profileExport(){
  if(!access||busy||profileBusy||externalBusy()||!guide||!inventory||$('dc-advanced').checked)return;
  const v=epoch,inv=inventory,selected=template,mode=$('dc-mode').value;profileBusy=true;refresh();$('dc-error').textContent='';
  try{const decisions=guide.readStationery(),ctx=await profileContext(inv,selected,mode,v),result=await profiles.create({...ctx,...decisions});
   if(v!==epoch)return;download(result.raw,'perfil-papeleria-sin-confirmar.json','application/json');$('dc-profile-status').textContent='Perfil exportado sin permisos ni confirmaciones: '+result.profile.profile_sha256+'.';
  }catch(e){if(v===epoch)$('dc-error').textContent=e.message;}finally{if(v===epoch){profileBusy=false;refresh();}}
 }
 async function profileImport(f){
  if(!access||busy||profileBusy||externalBusy()||!guide||!inventory||$('dc-advanced').checked)return;
  // Reading a new profile revokes old composition consent even if it fails.
  invalidate();const v=epoch,inv=inventory,selected=template,mode=$('dc-mode').value;profileBusy=true;refresh();
  try{check(f&&f.size>0&&f.size<=profiles.MAX,'Perfil fuera de 128 KiB.');const bytes=await f.arrayBuffer();check(v===epoch&&bytes.byteLength===f.size,'Selección de perfil cambió.');
   const ctx=await profileContext(inv,selected,mode,v),result=await profiles.inspect(bytes,ctx);if(v!==epoch)return;
   pendingProfile={...result,inv,selected,mode};
   $('dc-profile-preview').hidden=false;$('dc-profile-json').textContent=json(result.profile);
   const scope=inv.report.template,layers=mode==='flat'?[scope.flat_selection.layer]:mode==='combined'?scope.combined_selection.layers:[];
   $('dc-profile-status').textContent='Coinciden plantilla exacta '+result.profile.template_identity.sha256+' · '+result.profile.template_identity.bytes+' bytes · modo '+mode+' · layout '+result.profile.request.layout+' · capas '+(layers.join(', ')||'sin selección directa')+' · catálogo '+result.profile.catalog_sha256+'. Huella interna del perfil '+result.profile.profile_sha256+'; no acredita autoría, permiso ni aprobación. Revisa las decisiones antes de aplicar.';
  }catch(e){if(v===epoch)$('dc-error').textContent=e.message;}finally{if(v===epoch){profileBusy=false;refresh();}}
 }
 async function profileApply(){
  if(!access||busy||profileBusy||externalBusy()||!pendingProfile||!guide||$('dc-advanced').checked)return;
  const v=epoch,old=pendingProfile;profileBusy=true;refresh();$('dc-error').textContent='';
  try{const ctx=await profileContext(old.inv,old.selected,old.mode,v),result=await profiles.inspect(old.raw,ctx);check(v===epoch&&pendingProfile===old&&!externalBusy(),'Perfil o selección cambió u operador ocupado.');
   if(v!==epoch)return;profileBusy=false;
   // Applying synchronously revokes the old epoch and every permission.
   // Compare the actual form roundtrip; never claim success if a control
   // sanitized, dropped or reordered any reusable decision.
   const target=guide;
   try{target.applyStationery(profiles.decisions(result.profile));const actual=target.readStationery();check(dEq(actual.request,result.profile.request)&&dEq(actual.placement,result.profile.placement),'El formulario no conserva todas las decisiones exactas. Revisa los campos sin confirmar.');}
   catch(e){$('dc-error').textContent=e.message||'No se aplicó el perfil exacto. Revisa los campos sin confirmar.';refresh();return;}
   $('dc-profile-status').textContent='Decisiones aplicadas SIN CONFIRMAR. Elige nuevamente la lámina de muestra y reafirma coordenadas comunes, papelería, unidades, regiones y opciones de sustitución/descarte. La orden y el plan requieren revisiones nuevas.';refresh();
  }catch(e){if(v===epoch)$('dc-error').textContent=e.message;}finally{if(v===epoch){profileBusy=false;refresh();}}
 }
 $('dc-profile-export').addEventListener('click',profileExport);
 $('dc-profile-import').addEventListener('change',e=>{const f=e.target.files[0];e.target.value='';profileImport(f);});
 $('dc-profile-apply').addEventListener('click',profileApply);
 function clearReadiness(){if(!readinessPins)return false;readinessPins=null;manualGrantRequired=true;$('dc-manual-permission-label').hidden=false;$('dc-manual-permission').checked=false;models=[];template=null;$('dc-readiness-origin').textContent='Transferencia revocada. Repite el diagnóstico o selecciona una nueva pareja completa y declara permiso.';invalidate(true);return true;}
 function manualSourceChanged(){if(clearReadiness())manualGrantRequired=true;$('dc-readiness-origin').textContent='';if(manualGrantRequired){$('dc-manual-permission-label').hidden=false;$('dc-manual-permission').checked=false;}}
 $('dc-manual-permission').addEventListener('change',()=>{invalidate(true);});
 function receiveReadiness(fs,ids){if(!access||busy||profileBusy||externalBusy())return false;manualGrantRequired=false;$('dc-manual-permission-label').hidden=true;$('dc-manual-permission').checked=false;readinessPins=ids;models=fs.slice(0,-1);template=fs.at(-1);$('dc-models').value='';$('dc-template').value='';invalidate(true);$('dc-readiness-origin').textContent='Selección del diagnóstico, sin inventariar: '+ids.map(x=>x.name+' · '+x.bytes+' bytes · SHA-256 '+x.sha256).join(' | ');$('drawing-panel').open=true;$('drawing-compose-panel').open=true;return true;}
 $('dc-models').addEventListener('change',e=>{const chosen=[...e.target.files];manualSourceChanged();models=chosen;e.target.value='';invalidate(true);});$('dc-template').addEventListener('change',e=>{const chosen=e.target.files[0]||null;manualSourceChanged();template=chosen;e.target.value='';invalidate(true);});
 $('dc-mode').addEventListener('change',()=>{const paper=['flat','combined'].includes($('dc-mode').value);$('dc-layout-label').hidden=!paper;$('dc-layers-wrap').hidden=!paper;$('dc-layout').value='';showLayers();paperChanged();});$('dc-layout').addEventListener('change',()=>{showLayers();paperChanged();});
 $('dc-read').addEventListener('click',()=>inventoryRun());$('dc-paper').addEventListener('click',()=>inventoryRun(true));$('dc-seed').addEventListener('click',()=>{invalidate();seed(false);});$('dc-choices').addEventListener('input',()=>invalidate());
 $('dc-choices-file').addEventListener('change',async e=>{const f=e.target.files[0];e.target.value='';invalidate();const v=epoch;try{check(f&&f.size>0&&f.size<=CHOICES,'Decisiones fuera de 512 KiB.');const text=decode(await f.arrayBuffer());dParse(text);if(v===epoch){$('dc-choices').value=text;$('dc-advanced').checked=true;$('dc-advanced-wrap').hidden=false;$('dc-guided-form').hidden=true;}}catch(e){if(v===epoch)$('dc-error').textContent=e.message;}refresh();});
 $('dc-advanced').addEventListener('change',()=>{$('dc-advanced-wrap').hidden=!$('dc-advanced').checked;$('dc-guided-form').hidden=$('dc-advanced').checked;invalidate();});
 $('dc-form-to-json').addEventListener('click',()=>{try{check(!!guide,'Completa inventario.');$('dc-choices').value=json(guide.read());$('dc-advanced').checked=true;$('dc-advanced-wrap').hidden=false;$('dc-guided-form').hidden=true;invalidate();}catch(e){$('dc-error').textContent=e.message;}refresh();});
 $('dc-preview').addEventListener('click',()=>composeRun());$('dc-confirm').addEventListener('change',refresh);$('dc-compose').addEventListener('click',()=>composeRun(true));$('dc-download-inventory').addEventListener('click',()=>download(inventory?.raw,'inventario-dibujo.json','application/json'));$('dc-download-preview').addEventListener('click',()=>{if(preview&&!busy&&!profileBusy&&!externalBusy())download(enc.encode(preview.text),'revision-composicion-dibujo-sin-confirmar.json','application/json');});$('dc-download-order').addEventListener('click',()=>download(order?.raw,'orden-dibujo-compuesta.json','application/json'));$('dc-use-order').addEventListener('click',()=>{if(order&&!busy&&!externalBusy())useOrder(order.raw,order.files);});refresh();return {refresh,validateTemplateInventory,validateNativeTemplate,receiveReadiness,clearReadiness};
};
