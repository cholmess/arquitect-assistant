'use strict';
// Explicit form-first mixed-source composition. No inferred choices, no
// geometry planner or derivative writer. The separate runner owns execution.
window.setupMixedComposer=({access,token,enc,decode,hash,hex,check,readBounded,dParse,dKeys,dEq,dCount,dTuple,download,validateSource,validateTemplateInventory,validateNativeTemplate,otherBusy,setBusy,useCandidate,invalidateHandoff})=>{
 const $=id=>document.getElementById(id),M=1024*1024,MAX=8*M,CHOICES=512*1024,OCC_PAGE=50,OCC_MAX=3500;
 const LIM=[
  "One exact original IFC and template. No automatically selected storey, occurrence, view, palette role, context, plane, sheet, Tag, label position or template entity.",
  "Fill only measured source identities and explicitly repeated fields from reviewed source-view and template catalogues. Literal Tag text only from an explicitly chosen eligible authored occurrence.",
  "Read-only composition review is not a geometry/placement/overlap proof or permission to produce drafts. Separate exact labelled or unlabelled source-plan review and confirmation are required.",
  "Candidate bundle integrity/digest is not identity/authorship authentication or evidence of professional approval, issue, submission or design."
 ];
 const TLIM=[
  "Only exact existing authored occurrence Tag attributes from the selected original IFC; not names, types, inferred equipment/system identifiers or new labels.",
  "Explicit operator anchor or emitted-bounding-box midpoint plus explicit offset, exact text height, neutral presentation layer. No source coordinate transformation or geometry modification.",
  "Conservative label-label footprint and viewport checks; not a guarantee of no overlap with drawing lines, physical objects, typography/plot equivalence, or label suitability."
 ];
 const MODE={block:'office-native-titleblock/v1',flat:'office-native-titleblock-flat/v1',combined:'office-native-titleblock-combined/v1'};
 const COLORS={arquitectura:[.15,.15,.15],estructura:[.8,.1,.1],electricidad:[.8,.45,0],alcantarillado:[.1,.2,.8],agua_potable:[0,.5,.7],hvac:[.1,.5,.1],calefaccion:[.7,.25,.05],ventilacion:[0,.45,.35],gas:[.55,.35,.08],telecomunicaciones:[.35,.15,.65],residuos:[.6,.1,.6],aguas_lluvias:[.1,.4,.6],incendios:[.8,.1,.1],otra:[.3,.3,.3]};
 const ROLES=['project_code','project_title','office','sheet_id','title','revision','date','prepared_by','discipline','level','scale','purpose'];
 let source=null,template=null,base=null,inventory=null,preview=null,bundle=null,epoch=0,abort=null,busy=false,views=[],uid=0,templateControls=null,project=null,profileBusy=false,pendingProfile=null,readinessPins=null,manualGrantRequired=false;
 const profiles=window.nativeStationeryProfile({dParse,hash,enc});
 const need=(v,m='Decisiones, catálogo o evidencia no coinciden con la selección exacta.')=>check(v,m),keys=(o,s)=>dKeys(o,s.split(' ')),eq=dEq,unique=a=>new Set(a).size===a.length;
 const tokenId=x=>typeof x==='string'&&/^[A-Za-z0-9][A-Za-z0-9_.-]{0,79}$/.test(x),recipeId=x=>typeof x==='string'&&/^[A-Za-z0-9][A-Za-z0-9_.-]{0,120}$/.test(x),sheetId=x=>typeof x==='string'&&/^[A-Za-z0-9_.-]{1,48}$/.test(x)&&!['.','..'].includes(x);
 const literal=x=>typeof x==='string'&&/^[A-Za-z0-9][A-Za-z0-9_.-]{0,39}(?![\s\S])/.test(x),guid=x=>typeof x==='string'&&/^[0-3][0-9A-Za-z_$]{21}$/.test(x),step=x=>Number.isSafeInteger(x)&&x>0&&x<=2147483647;
 const text=(x,n=250)=>typeof x==='string'&&x.length>0&&x.length<=n&&x===x.trim()&&!/[\p{Cc}\p{Cf}\p{Cs}]/u.test(x);
 const authority=/firm[aa]|signatur|signed|aprob|approv|certific|timbre|sello|seal|revisad[oa]|reviewed|checked|verificad[oa]|verified|autorizad[oa]|authorized|vistobueno|visto[ _-]+bueno|(?<![A-Za-z0-9])v[º°o.]?\s*b[º°o.]?(?![A-Za-z0-9])/iu;
 const ident=x=>({step_id:x.step_id,guid:x.guid,type:x.type}),sid=x=>({step_id:x.step_id,guid:x.guid});
 const canon=x=>Array.isArray(x)?'['+x.map(canon).join(',')+']':x!==null&&typeof x==='object'?'{'+Object.keys(x).sort().map(k=>JSON.stringify(k)+':'+canon(x[k])).join(',')+'}':JSON.stringify(x);
 const fields=m=>'{'+[...m.keys()].sort().map(k=>JSON.stringify(k)+':'+m.get(k)).join(',')+'}',arr=a=>'['+a.join(',')+']',raw=x=>enc.encode(JSON.stringify(x)),pin=async x=>({bytes:x.byteLength,sha256:await hash(x)}),shaText=x=>hash(enc.encode(x));
 const files=()=>[source,template],pickedLayers=()=>[...$('mc-layers').querySelectorAll('input:checked')].map(x=>x.value),mode=()=>$('mc-mode').value;
 function manualAllowed(){return !manualGrantRequired||$('mc-manual-permission').checked;}
 function refresh(){
  const lock=!access||busy||profileBusy||otherBusy();$('mc-read').disabled=lock||!source||!template||!$('mc-tags').value||!manualAllowed();
  $('mc-read-paper').disabled=lock||!base||!['flat','combined'].includes(mode())||!$('mc-layout').value||!pickedLayers().length||pickedLayers().length>8||mode()==='flat'&&pickedLayers().length!==1;
  const guidedFrameMissing=!!(inventory&&mode()&&!$('mc-advanced').checked&&!project?.frameConfirm.checked);
  $('mc-export-current').disabled=lock||!inventory||!mode()||guidedFrameMissing;
  $('mc-export-current-status').textContent=guidedFrameMissing?'Para descargar las decisiones del formulario, declara expresamente el marco SI en «Proyecto y marco». El perfil de papelería neutra es independiente; aún faltan las demás decisiones y validaciones que correspondan.':'';
  $('mc-preview').disabled=lock||!inventory||inventory.report.status!=='explicit_choices_required'||!mode();
  $('mc-compose').disabled=lock||!preview||!$('mc-confirm').checked;$('mc-use-bundle').disabled=lock||!bundle;
  $('mc-download-inventory').disabled=!inventory;$('mc-download-bundle').disabled=!bundle;
  const profileLock=lock||!inventory||!templateControls||$('mc-advanced').checked;
  $('mc-profile-panel').hidden=!templateControls||$('mc-advanced').checked;$('mc-profile-export').disabled=profileLock;$('mc-profile-import').disabled=profileLock;$('mc-profile-apply').disabled=profileLock||!pendingProfile;for(const v of views){occurrenceControls(v);tagHeightControls(v);tagOffsetControls(v);}summaries();
 }
 function clearReview(){invalidateHandoff();preview=bundle=null;$('mc-confirm').checked=false;$('mc-review-section').hidden=true;$('mc-result').hidden=true;$('mc-review-json').textContent='';$('mc-diagnostics').textContent='';$('mc-summary').textContent='';$('mc-confirm-sha').textContent='';}
 function clearProfile(){profileBusy=false;pendingProfile=null;$('mc-profile-preview').hidden=true;$('mc-profile-json').textContent='';$('mc-profile-status').textContent='';}
 function invalidate(){epoch++;abort?.abort();abort=null;busy=false;setBusy(false);clearProfile();clearReview();$('mc-error').textContent='';$('mc-operation').textContent='';refresh();}
 function resetDecisions(){clearProfile();views=[];project=templateControls=null;$('mc-project').replaceChildren();$('mc-views').replaceChildren();$('mc-template-form').replaceChildren();$('mc-decisions').hidden=true;$('mc-advanced').checked=false;$('mc-form').hidden=false;$('mc-choices').value='';}
 function fullReset(){invalidate();base=inventory=null;resetDecisions();$('mc-observed').hidden=true;$('mc-mode').value='';$('mc-layout').replaceChildren();$('mc-layers').replaceChildren();$('mc-paper-scope').hidden=true;$('mc-inventory-json').textContent='';refresh();}
 function modeReset(){invalidate();resetDecisions();inventory=mode()==='block'?base:null;if(inventory&&inventory.report.status==='explicit_choices_required')makeForm();$('mc-inventory-json').textContent=inventory?.text||base?.text||'';refresh();}
 const node=(tag,props={})=>Object.assign(document.createElement(tag),props);
 function label(parent,name,el){const l=node('label');el.setAttribute('aria-label',name);l.append(document.createTextNode(name+' '),el);parent.append(l);return el;}
 function input(parent,name,kind='text',opts={}){const e=node('input',{type:kind,...opts});return label(parent,name,e);}
 function select(parent,name,options){const e=node('select');setOptions(e,options);return label(parent,name,e);}
 function setOptions(e,values,old=''){e.replaceChildren(new Option('Elige explícitamente',''));for(const v of values){const a=Array.isArray(v)?v:[v,v];e.add(new Option(a[1],String(a[0])));}if([...e.options].some(o=>o.value===old))e.value=old;}
 function button(parent,name,fn){const b=node('button',{type:'button',textContent:name});b.addEventListener('click',fn);parent.append(b);return b;}
 function legend(parent,name){const f=node('fieldset'),l=node('legend',{textContent:name});f.append(l);parent.append(f);return f;}
 function invalid(e,message){
  for(let d=e?.closest('details');d;d=d.parentElement?.closest('details'))d.open=true;
  if(e&&e.getClientRects().length)e.focus({preventScroll:false});
  throw Error(message);
 }
 function numeric(e,name){const raw=e.value,v=Number(raw),title=e.getAttribute('aria-label')||name;if(raw==='')invalid(e,'Completa '+title+'.');if(!Number.isFinite(v)||v===0&&/[1-9]/.test(raw.split(/[eE]/)[0]))invalid(e,'Número no válido: '+title+'.');return v;}
 function required(e,name){if(!e.value.trim()||e.value!==e.value.trim())invalid(e,'Completa '+(e.getAttribute('aria-label')||name)+'.');return e.value;}
 function group(parent,title){
  const detail=node('details',{open:true,className:'mc-group'}),summary=node('summary',{textContent:title}),body=node('div');detail.append(summary,body);parent.append(detail);return {detail,summary,body,title};
 }
 function closeGroup(g,label){button(g.body,label,()=>{g.detail.open=false;g.summary.focus();});}
 const filled=e=>Boolean(e?.value?.trim());
 function summary(g,description,pending){if(!g)return;g.summary.textContent=g.title+' · '+description+(pending?' · '+pending:' · sin verificar');g.summary.classList.toggle('mc-pending',!!pending);}
 function summaries(){
  if(project?.group){const p=project,missing=[p.recipe,p.frame,p.paper,p.scale,p.code,p.title,p.office,p.purpose].filter(e=>!filled(e)).length+(!p.frameConfirm.checked?1:0);summary(p.group,(p.recipe.value||'sin ID')+' · '+(p.paper.value||'formato pendiente')+' / '+(p.scale.value?'1:'+p.scale.value:'escala pendiente'),missing?missing+' decisiones pendientes':'');}
  for(const v of views){if(!v.group)continue;const n=v.selected.size,labels=[...v.tagsMap.values()].filter(x=>x.choose.checked).length,cm=v.contextMode.value,lm=v.labelMode.value;let missing=[v.id,v.role,v.storey,v.mode,v.z,v.lo,v.hi,v.palette,v.contextMode,v.labelMode,...Object.values(v.sheet)].filter(e=>!filled(e)).length+(n?0:1);if(cm==='some'&&!ticks(v.context).length)missing++;if(lm==='some'){if(!labels)missing++;for(const a of v.tagsMap.values())if(a.choose.checked)missing+=[a.p,a.x,a.y,a.h].filter(e=>!filled(e)).length;}
   summary(v.group,(v.id.value||'sin ID')+' · '+n+' ocurrencia'+(n===1?'':'s')+' · '+(cm==='none'?'sin contexto':cm==='some'?ticks(v.context).length+' contextos':'contexto pendiente')+' · '+(lm==='none'?'sin Tags':lm==='some'?labels+' Tags':'Tags pendientes'),missing?missing+' decisiones pendientes':'');
  }
  const t=templateControls;if(!t?.groups)return;const fieldCount=t.mode==='flat'?t.paperRows.filter(x=>x.choose.value==='field'&&filled(x.tag)&&filled(x.role)).length:t.fields.filter(x=>filled(x.role)).length,paperChosen=t.paperRows.filter(x=>filled(x.choose)).length;
  const roles=t.mode==='flat'?t.paperRows.filter(x=>x.choose.value==='field').map(x=>x.role.value):t.fields.map(x=>x.role.value),requiredRoles=['sheet_id','revision','scale'].filter(k=>!roles.includes(k));
  const choicesPending=requiredRoles.length+(!filled(t.sample)?1:0)+(t.mode!=='flat'&&!filled(t.insert)?1:0)+(t.paperRows.length-paperChosen)+t.paperRows.filter(x=>x.choose.value==='field'&&(!filled(x.tag)||!filled(x.role))).length;
  summary(t.groups.choice,(t.insert?.value?'INSERT '+t.insert.value:t.mode==='flat'?'papel plano':'INSERT pendiente')+' · '+fieldCount+' roles · '+paperChosen+'/'+t.paperRows.length+' entidades',choicesPending?choicesPending+' decisiones pendientes':'');
  const values=[...(t.res||[]),...(t.vp||[]),...(t.warning||[]),...t.regions.flatMap(x=>x.a)],regionMissing=values.filter(e=>!filled(e)).length+(t.mode==='combined'&&!t.regions.length?1:0);
  summary(t.groups.regions,(t.mode==='combined'?t.regions.length+' regiones · ':'')+'viñeta y viewport',regionMissing?regionMissing+' valores pendientes':'');
  const confirms=[t.blank,t.mm,t.reserve].filter(x=>x?.checked).length;summary(t.groups.extras,confirms+'/3 declaraciones explícitas',confirms===3?'':(3-confirms)+' declaraciones pendientes');
 }
 function checkList(parent,items){parent.replaceChildren();for(const [v,caption] of items)input(parent,caption,'checkbox',{value:String(v)});}
 const ticks=parent=>[...parent.querySelectorAll('input:checked')].map(x=>x.value);
 function renderLayers(){const l=base?.report.template.catalog?.flat_layouts.find(x=>x.layout===$('mc-layout').value);checkList($('mc-layers'),Object.entries(l?.eligible_layers||{}).map(([k,n])=>[k,k+' · '+n+' entidades']));}
 function showInventory(r,first){
  inventory=r;$('mc-observed').hidden=false;$('mc-inventory-json').textContent=r.text;
  const i=r.report.source_inventory;
  $('mc-inventory-status').textContent='Inventario '+r.report.status+' · '+i.storeys.length+' niveles · '+i.nonopening_elements.length+' ocurrencias · '+(r.report.include_tag_catalog?(r.report.tag_catalogue?.rows.filter(x=>x.status==='explicit_choice_required').length||0)+' Tags elegibles sin seleccionar':'sin consultar Tags')+' · SHA '+r.report.inventory_sha256+(r.report.blockers.length?' · '+r.report.blockers.map(x=>x.reason).join(' | '):'');
  if(first){base=r;$('mc-mode').value='';$('mc-paper-scope').hidden=true;setOptions($('mc-layout'),(r.report.template.catalog?.flat_layouts||[]).map(x=>x.layout));$('mc-layers').replaceChildren();}else if(r.report.status==='explicit_choices_required')makeForm();
 }
 async function selectedPins(fs,v){need(fs.every((f,i)=>f&&f.size>0&&f.size<=(i===0?16:15)*M&&recipeId(f.name)&&f.name.toLowerCase().endsWith(i===0?'.ifc':'.dxf'))&&fs.reduce((n,f)=>n+f.size,0)<=32*M,'Originales IFC/DXF fuera de límites.');const ids=[];for(const f of fs){need(v===epoch,'Selección cambió.');const b=await f.arrayBuffer();need(v===epoch&&b.byteLength===f.size,'Selección cambió.');ids.push({name:f.name,...await pin(b)});}need(v===epoch&&ids[0].sha256!==ids[1].sha256&&ids[0].name.toLowerCase()!==ids[1].name.toLowerCase());need(!readinessPins||eq(ids,readinessPins),'Originales distintos del diagnóstico; repite diagnóstico o selecciona manualmente ambos originales.');return ids;}
 async function post(path,a,b,fs,confirm,signal){const inv=path==='mixed-inventory',h={'Authorization':'Bearer '+token,'Content-Type':'application/octet-stream',[inv?'X-Mixed-Compose-Spec-Length':'X-Mixed-Compose-Inventory-Length']:String(a.byteLength),[inv?'X-Mixed-Compose-Pins-Length':'X-Mixed-Compose-Choices-Length']:String(b.byteLength)};if(confirm)h['X-Confirmation-SHA256']=confirm;
  const resp=await fetch('/'+path,{method:'POST',headers:h,body:new Blob([a,b,...fs],{type:'application/octet-stream'}),signal,cache:'no-store',credentials:'omit',mode:'same-origin',redirect:'error',referrerPolicy:'no-referrer'});const bytes=await readBounded(resp,resp.ok?MAX:65536,signal);if(!resp.ok){let m='Composición mixta no verificable.';try{m=JSON.parse(decode(bytes)).detail||m;}catch{}throw Error(m);}return bytes;
 }
 async function validateInventory(bytes,ids,spec){
  const parsed=dParse(decode(bytes),true),r=parsed.value;
  need(keys(r,'schema status source_inventory source_inventory_raw template include_tag_catalog tag_catalogue blockers selection_inferred geometry_evaluated professional_approval limitations inventory_sha256')&&r.schema==='mixed-native-composer-inventory/v1'&&hex(r.inventory_sha256)&&await shaText(parsed.without('inventory_sha256'))===r.inventory_sha256&&eq(r.limitations,LIM)&&['selection_inferred','geometry_evaluated','professional_approval'].every(k=>r[k]===false)&&r.include_tag_catalog===spec.include_tag_catalog&&Array.isArray(r.blockers)&&r.blockers.length<=3&&r.blockers.every(x=>keys(x,'source reason')&&ids.some(p=>p.name===x.source)&&text(x.reason,240))&&r.status===(r.blockers.length?'blocked':'explicit_choices_required'));
  const sourceRaw=enc.encode(parsed.fields.get('source_inventory'));need(eq(r.source_inventory_raw,await pin(sourceRaw)));const {members,floors}=await validateSource(sourceRaw,ids[0]);validateTemplateInventory(r.template,ids[1],spec,r.blockers);
  const tagrows=new Map();if(r.tag_catalogue!==null){
   const tag=r.tag_catalogue,tp=dParse(parsed.fields.get('tag_catalogue'),true);
   need(r.include_tag_catalog&&keys(tag,'schema status source authored_register_sha256 global_exact_tag_index_sha256 rows selection_inferred professional_approval limitations catalog_sha256')&&tag.schema==='declared-ifc-occurrence-tag-catalog/v1'&&tag.status==='explicit_literal_tag_choices_required'&&eq(tag.source,ids[0])&&hex(tag.authored_register_sha256)&&hex(tag.global_exact_tag_index_sha256)&&hex(tag.catalog_sha256)&&await shaText(tp.without('catalog_sha256'))===tag.catalog_sha256&&tag.selection_inferred===false&&tag.professional_approval===false&&eq(tag.limitations,TLIM)&&Array.isArray(tag.rows)&&tag.rows.length<=3500&&unique(tag.rows.map(x=>x.step_id)));
   const folds=new Map();for(const row of tag.rows)if(literal(row.tag)){const k=row.tag.toLowerCase();folds.set(k,(folds.get(k)||0)+1);}
   for(const row of tag.rows){const tagged=Object.hasOwn(row,'tag');need(keys(row,'step_id guid type status'+(tagged?' tag tag_utf8_sha256 global_exact_occurrences':''))&&step(row.step_id)&&(row.guid===null||typeof row.guid==='string')&&text(row.type,128)&&['missing_or_unsupported_literal','occurrence_identity_unverified','ambiguous_occurrence_tag','tag_index_identity_mismatch','explicit_choice_required'].includes(row.status)&&(!tagged||literal(row.tag)&&row.tag_utf8_sha256===await shaText(row.tag)&&dCount(row.global_exact_occurrences))&& (row.status!=='explicit_choice_required'||tagged&&row.global_exact_occurrences===1&&guid(row.guid)));
    const member=members.get(row.step_id);
    need(member&&eq(ident(member),ident(row))&&tagged===(row.status!=='missing_or_unsupported_literal')&&
       (row.status!=='explicit_choice_required'||member.identity_unique===true&&folds.get(row.tag.toLowerCase())===1),
       'Catálogo Tag contiene identidad, estado o unicidad contradictoria con el inventario exacto.');
    tagrows.set(row.step_id,row);
   }
  }
  need(r.status==='blocked'||(r.tag_catalogue!==null)===r.include_tag_catalog);
  return {raw:bytes,text:decode(bytes),parsed,report:r,ids,sourceRaw,members,floors,tagrows};
 }
 async function inventoryRun(scoped=false){
  if(!access||busy||profileBusy||otherBusy()||!manualAllowed())return;const v=++epoch,c=new AbortController();abort=c;busy=true;setBusy(true);clearReview();resetDecisions();$('mc-error').textContent='';$('mc-operation').textContent='Leyendo inventario exacto, sin geometría ni selección automática…';if(!scoped){base=inventory=null;$('mc-observed').hidden=true;}refresh();
  try{const fs=files(),ids=await selectedPins(fs,v),sel=scoped?{layout:$('mc-layout').value,layers:pickedLayers()}:null,spec={source:ids[0].name,template:ids[1].name,include_tag_catalog:$('mc-tags').value==='yes',flat_selection:sel&&mode()==='flat'?{layout:sel.layout,layer:sel.layers[0]}:null,combined_selection:sel&&mode()==='combined'?sel:null};
   const bytes=await post('mixed-inventory',raw(spec),raw(ids),fs,null,c.signal),r=await validateInventory(bytes,ids,spec);if(v!==epoch)return;showInventory(r,!scoped);
  }catch(e){if(v===epoch&&!c.signal.aborted)$('mc-error').textContent=e.message;}finally{if(v===epoch){busy=false;abort=null;$('mc-operation').textContent='';setBusy(false);refresh();}}
 }
 function makeForm(){
  resetDecisions();$('mc-decisions').hidden=false;const pg=group($('mc-project'),'Proyecto y marco'),p=pg.body;
  project={group:pg,recipe:input(p,'ID de receta'),frame:input(p,'Referencia de marco SI'),frameConfirm:input(p,'Declaro marco SI común sin transformar coordenadas','checkbox'),paper:select(p,'Formato de papel',['A3','A2','A1']),scale:select(p,'Escala 1:n',[20,25,50,75,100,150,200,250,500]),code:input(p,'Código de proyecto'),title:input(p,'Título del proyecto'),office:input(p,'Oficina'),purpose:input(p,'Propósito documental')};
  closeGroup(pg,'Contraer proyecto y marco');renderTemplate();refresh();
 }
 function contextOptions(){
  for(const v of views){const old=new Set(ticks(v.context)),ids=views.filter(x=>x!==v&&x.id.value&&unique(views.map(y=>y.id.value).filter(Boolean))).map(x=>x.id.value);checkList(v.context,ids.map(x=>[x,x]));for(const e of v.context.querySelectorAll('input'))e.checked=old.has(e.value);}
  if(templateControls) setOptions(templateControls.sample,views.filter(v=>v.sheet.sheet_id.value).map(v=>v.sheet.sheet_id.value),templateControls.sample.value);
 }
 function labelRows(v){
  const selected=new Set(selectedIds(v));
  for(const [k,row] of v.tagsMap)if(!selected.has(k)){row.box.remove();v.tagsMap.delete(k);}
  for(const k of selected){const t=inventory.tagrows.get(k),m=inventory.members.get(k);if(!t||t.status!=='explicit_choice_required'||!eq(ident(t),ident(m))||v.tagsMap.has(k))continue;
   const box=legend(v.tags,'STEP '+k+' · Tag '+t.tag),choose=input(box,'Incluir este Tag literal','checkbox'),body=node('div',{hidden:true});box.append(body);const p=select(body,'Modo de colocación',[['absolute_xy','Ancla absoluta XY (m)'],['bbox_center_offset','Centro de caja emitida + desplazamiento XY (m)']]),x=input(body,'X (m)','number',{step:'any'}),y=input(body,'Y (m)','number',{step:'any'}),h=input(body,'Altura de texto (m)','number',{step:'any'});choose.addEventListener('change',()=>body.hidden=!choose.checked);v.tagsMap.set(k,{box,choose,p,x,y,h});}
 }
 function eligibleOccurrences(v){
  const st=Number(v.storey.value),floor=inventory?.floors.get(st);
  return floor?.eligible_explicit_direct_storey?[...inventory.members.values()].filter(m=>m.identity_unique&&m.membership==='unique_direct_storey'&&eq(m.storey,sid(floor))):[];
 }
 function selectedIds(v){
  // Exact inventory ordering, not page or button click order.
  const ids=eligibleOccurrences(v).filter(m=>v.selected.has(m.step_id)).map(m=>m.step_id);
  need(ids.length===v.selected.size,'La selección de esta vista dejó de coincidir con el inventario exacto.');
  return ids;
 }
 function occurrenceRows(v){
  const all=eligibleOccurrences(v),filter=v.filter.value,query=filter.trim().toLowerCase();
  return {all,filter,rows:all.filter(m=>[m.step_id,m.guid,m.type].some(x=>String(x).toLowerCase().includes(query)))};
 }
 function occurrenceScope(v,rows,filter){
  const f=inventory?.floors.get(Number(v.storey.value)),slice=rows.slice(v.occPage*OCC_PAGE,(v.occPage+1)*OCC_PAGE);
  return {inventory,view:v,rows:slice,filtered:rows.length,filter,
   fingerprint:canon({source:inventory?.report.source_inventory.source??null,inventory_sha256:inventory?.report.inventory_sha256??null,view:v.key,storey:f?sid(f):null,filter,page:v.occPage,filtered:rows.length,rows:slice.map(ident)}),
   selection:canon([...v.selected].sort((a,b)=>a-b))};
 }
 const occurrenceLock=()=>!access||busy||profileBusy||otherBusy()||!manualAllowed();
 function occurrenceControls(v){
  if(!v.occAdd)return;
  const scope=v.occScope,visible=scope?.rows||[],included=visible.filter(m=>v.selected.has(m.step_id)).length,missing=visible.length-included;
  const enabled=!!(inventory&&scope?.inventory===inventory&&views.includes(v)&&visible.length&&!occurrenceLock());
  v.occAdd.textContent='Añadir '+missing+' de esta página a esta vista';
  v.occRemove.textContent='Quitar '+included+' de esta página de esta vista';
  v.occAdd.disabled=!enabled||missing===0||v.selected.size+missing>OCC_MAX;v.occRemove.disabled=!enabled||included===0;
  v.occScopeText.textContent=visible.length?'Vista '+(v.id.value||v.key)+' · rol '+(v.role.value||'por declarar')+' · nivel STEP #'+v.storey.value+' · '+visible.length+' filas en esta página · '+included+' seleccionadas aquí; '+v.selected.size+' en esta vista. Filtro: '+(scope.filter.trim()||'sin filtro')+'.':'Sin ocurrencias elegibles visibles.';
  v.occLimit.textContent=(v.selected.size+missing>OCC_MAX&&missing?'Límite 3500 de esta vista: quita otras ocurrencias o elige individualmente. ':'')+'Sólo filas visibles de esta vista (máx. 50). Se conservan las selecciones de otras páginas/filtros y otras vistas. No añade contexto ni Tags automáticamente.';
  v.occPrev.disabled=!inventory||v.occPage===0;v.occNext.disabled=!scope||(v.occPage+1)*OCC_PAGE>=scope.filtered;
 }
 function occurrenceDisplayMatches(v,changed=null){
  if(!inventory||!v.occScope||!views.includes(v))return false;
  const {rows,filter}=occurrenceRows(v),s=occurrenceScope(v,rows,filter),old=v.occScope,shown=[...v.occ.querySelectorAll('input[data-occ-step]')];
  return old.inventory===inventory&&old.view===v&&old.fingerprint===s.fingerprint&&old.selection===s.selection&&(!changed||shown.includes(changed))&&shown.length===s.rows.length&&shown.every((el,i)=>el.dataset.occStep===String(s.rows[i].step_id)&&el.value===String(s.rows[i].step_id)&&(el===changed||el.checked===v.selected.has(s.rows[i].step_id)));
 }
 function occurrenceStale(v){renderOccurrences(v);$('mc-error').textContent='La página o las identidades mostradas de esta vista cambiaron. Revisa las filas actuales y vuelve a elegir; no se cambió la selección.';}
 function occurrenceUpdated(v){
  // Only an actual explicit selection mutation affects composition.
  labelRows(v);renderOccurrences(v);invalidate();
 }
 function bulkOccurrence(v,adding){
  const control=adding?v.occAdd:v.occRemove;if(control.disabled||occurrenceLock())return;
  if(!occurrenceDisplayMatches(v)){occurrenceStale(v);return;}
  const delta=v.occScope.rows.filter(m=>v.selected.has(m.step_id)!==adding).map(m=>m.step_id);
  if(!delta.length)return;
  if(adding&&v.selected.size+delta.length>OCC_MAX){$('mc-error').textContent='La página supera el límite de 3500 de esta vista. No se añadió ninguna.';return;}
  const focused=document.activeElement===control;
  for(const k of delta){if(adding)v.selected.add(k);else v.selected.delete(k);}
  occurrenceUpdated(v);
  if(focused&&control.disabled){const other=adding?v.occRemove:v.occAdd;if(!other.disabled)other.focus();}
 }
 function selectedText(v){return selectedIds(v).map(k=>{const t=inventory.members.get(k);return 'STEP '+k+' · '+t.type+' · '+t.guid;}).join('\n');}
 function renderOccurrences(v){
  const {all,filter,rows}=occurrenceRows(v);
  v.occPage=Math.max(0,Math.min(v.occPage,Math.max(0,Math.ceil(rows.length/OCC_PAGE)-1)));
  v.occScope=occurrenceScope(v,rows,filter);v.occ.replaceChildren();
  for(const m of v.occScope.rows){
   const el=input(v.occ,'STEP '+m.step_id+' · '+m.type+' · '+m.guid+(m.representation_declared?'':' · sin representación declarada'),'checkbox',{value:String(m.step_id),checked:v.selected.has(m.step_id)});
   el.dataset.occStep=String(m.step_id);
   el.addEventListener('input',e=>e.stopPropagation());
   el.addEventListener('change',e=>{
    e.stopPropagation();
    if(!inventory||!views.includes(v)||!el.isConnected)return;
    if(!occurrenceDisplayMatches(v,el)){occurrenceStale(v);return;}
    const was=v.selected.has(m.step_id);
    if(el.checked===was)return;
    if(el.checked&&v.selected.size>=OCC_MAX){el.checked=false;$('mc-error').textContent='Máximo 3500 ocurrencias de esta vista.';return;}
    if(el.checked)v.selected.add(m.step_id);else v.selected.delete(m.step_id);
    // Preserve keyboard focus instead of replacing the clicked row.
    labelRows(v);v.occScope.selection=canon([...v.selected].sort((a,b)=>a-b));v.occSelected.textContent=selectedText(v);invalidate();
   });
  }
  v.occCount.textContent=all.length+' ocurrencias directas elegibles; las demás no se seleccionan. '+(rows.length?((v.occPage*OCC_PAGE+1)+'–'+Math.min(rows.length,(v.occPage+1)*OCC_PAGE)+' de '+rows.length+' filas filtradas.'):'Sin filas visibles.');
  v.occSelected.textContent=selectedText(v);occurrenceControls(v);
 }
 // Shared text height only. Placement coordinates/mode, Tag literal, inclusion,
 // role, frame, context and geometry are never set by this action.
 function tagHeightBasis(v){
  const chosen=[];
  if(inventory&&views.includes(v)&&v.labelMode?.value==='some')for(const [k,a] of v.tagsMap){
   const t=inventory.tagrows.get(k),m=inventory.members.get(k);
   if(a.choose.checked&&v.selected.has(k)&&t?.status==='explicit_choice_required'&&m&&eq(ident(t),ident(m)))chosen.push({k,tag:t.tag,a,height:a.h.value});
  }
  const scaleRaw=project?.scale.value||'',scale=Number(scaleRaw),basis=canon({inventory_sha256:inventory?.report.inventory_sha256??null,view:v.key,mode:v.labelMode?.value||'',scope:[...v.selected].sort((a,b)=>a-b),scale:scaleRaw,chosen:chosen.map(x=>({step_id:x.k,tag:x.tag,height:x.height}))});
  return {inventory,view:v,chosen,targets:chosen.filter(x=>x.height===''),scaleRaw,scale,basis};
 }
 function tagHeightScope(v){
  const b=tagHeightBasis(v),raw=v.heightInput.value,height=Number(raw),nominal=height*1000/b.scale;
  const valid=raw!==''&&[20,25,50,75,100,150,200,250,500].includes(b.scale)&&Number.isFinite(height)&&height>0&&height<=1&&nominal>=1.5&&nominal<=6;
  return {...b,raw,height,nominal,valid,fingerprint:canon({basis:b.basis,height:raw})};
 }
 function tagHeightControls(v){
  if(!v.heightInput)return;
  const basis=tagHeightBasis(v);
  // Scope or scale changes require a fresh typed batch value, even if the
  // previous numeric value would still satisfy the nominal mm bounds.
  if(v.heightScope&&v.heightScope.basis!==basis.basis)v.heightInput.value='';
  const s=tagHeightScope(v);v.heightScope=s;
  v.heightBatch.hidden=v.labelMode.value!=='some';
  v.heightApply.textContent='Aplicar altura a '+s.targets.length+' Tags elegidos sin altura';
  v.heightApply.disabled=occurrenceLock()||!s.inventory||!s.targets.length||!s.valid;
  v.heightStatus.textContent=s.targets.length+' Tags elegidos de esta vista sin altura · '+(s.chosen.length-s.targets.length)+' con altura ya declarada (no cambian). '+(s.valid?'Altura nominal en papel: '+s.nominal.toLocaleString('es-CL',{maximumFractionDigits:4})+' mm.':'Declara escala y altura positiva hasta 1 m, entre 1,5 y 6 mm nominales en papel.');
  v.heightTargets.textContent=s.targets.map(x=>'STEP '+x.k+' · '+x.tag).join('\n')||'Ningún Tag elegido sin altura.';
 }
 function applyTagHeight(v){
  if(v.heightApply.disabled||occurrenceLock())return;
  const old=v.heightScope,s=tagHeightScope(v);
  if(!old||old.inventory!==inventory||old.view!==v||old.fingerprint!==s.fingerprint||!s.valid||!s.targets.length){
   tagHeightControls(v);$('mc-error').textContent='La altura, escala o lista de Tags cambió. Revisa la selección actual; no se aplicó ninguna altura.';return;
  }
  // All targets remain explicitly selected, exactly identified and blank.
  // No per-field event dispatch or partial application.
  for(const t of s.targets)t.a.h.value=s.raw;
  invalidate();v.heightStatus.textContent='Altura aplicada a '+s.targets.length+' Tags ya elegidos de esta vista. Se conservaron las demás alturas y decisiones; la colocación y altura final se revisan en el plan exacto.';
 }
 // Optional common relative displacement only. No absolute anchor,
 // coordinate inference or previously selected source placement is reused.
 function tagOffsetBasis(v){
  const chosen=[];
  if(inventory&&views.includes(v)&&v.labelMode?.value==='some')for(const [k,a] of v.tagsMap){
   const t=inventory.tagrows.get(k),m=inventory.members.get(k);
   if(a.box.isConnected&&a.choose.checked&&v.selected.has(k)&&t?.status==='explicit_choice_required'&&m&&eq(ident(t),ident(m)))chosen.push({k,tag:t.tag,identity:ident(t),a,mode:a.p.value,x:a.x.value,y:a.y.value,badX:a.x.validity.badInput,badY:a.y.validity.badInput});
  }
  const basis=canon({epoch,inventory_sha256:inventory?.report.inventory_sha256??null,view:v.key,view_id:v.id?.value||'',storey:v.storey?.value||'',view_mode:v.mode?.value||'',plane:v.z?.value||'',bottom:v.lo?.value||'',top:v.hi?.value||'',label_mode:v.labelMode?.value||'',scope:[...v.selected].sort((a,b)=>a-b),chosen:chosen.map(({identity,tag,mode,x,y,badX,badY})=>({identity,tag,mode,x,y,badX,badY}))});
  return {inventory,source,view:v,epoch,chosen,targets:chosen.filter(t=>t.mode===''&&t.x===''&&t.y===''&&!t.badX&&!t.badY),basis};
 }
 const validOffsetText=(el)=>{const raw=el.value,n=Number(raw);return raw!==''&&!el.validity.badInput&&Number.isFinite(n)&&Math.abs(n)<=5&&!(n===0&&/[1-9]/.test(raw.split(/[eE]/)[0]));};
 function tagOffsetScope(v){
  const b=tagOffsetBasis(v),x=v.offsetX.value,y=v.offsetY.value;
  return {...b,x,y,valid:validOffsetText(v.offsetX)&&validOffsetText(v.offsetY),fingerprint:canon({basis:b.basis,x,y})};
 }
 function tagOffsetControls(v){
  if(!v.offsetX)return;
  const basis=tagOffsetBasis(v);
  if(v.offsetScope&&v.offsetScope.basis!==basis.basis){v.offsetX.value='';v.offsetY.value='';}
  const s=tagOffsetScope(v);v.offsetScope=s;
  v.offsetBatch.hidden=v.labelMode.value!=='some';
  v.offsetApply.textContent='Aplicar desplazamiento relativo a '+s.targets.length+' Tags elegidos sin colocación';
  v.offsetApply.disabled=occurrenceLock()||!s.inventory||!s.targets.length||!s.valid;
  v.offsetStatus.textContent=s.targets.length+' Tags elegidos de esta vista con modo, X e Y vacíos · '+(s.chosen.length-s.targets.length)+' con colocación total o parcial (no cambian). '+(s.valid?'Desplazamiento declarado: X '+s.x+' m · Y '+s.y+' m, respecto del centro de la caja emitida de cada Tag.':'Declara X e Y en metros, cada uno entre −5 y 5.');
  v.offsetTargets.textContent=s.targets.map(t=>'STEP '+t.k+' · '+t.tag+' · '+t.identity.guid).join('\n')||'Ningún Tag elegido con colocación completamente vacía.';
 }
 function applyTagOffset(v){
  if(v.offsetApply.disabled||occurrenceLock())return;
  const old=v.offsetScope,s=tagOffsetScope(v);
  if(!old||old.inventory!==inventory||old.source!==source||old.view!==v||old.epoch!==epoch||old.fingerprint!==s.fingerprint||!s.valid||!s.targets.length){
   tagOffsetControls(v);$('mc-error').textContent='El desplazamiento o la lista de Tags cambió. Revisa la selección actual; no se aplicó ninguna colocación.';return;
  }
  // Exactly the blank placements explicitly selected in this current view.
  // Preserve all partial, absolute, relative and height decisions.
  for(const t of s.targets){t.a.p.value='bbox_center_offset';t.a.x.value=s.x;t.a.y.value=s.y;}
  invalidate();v.offsetStatus.textContent='Desplazamiento relativo aplicado a '+s.targets.length+' Tags ya elegidos. Se conservaron las demás colocaciones y alturas. La caja emitida y el ancla final sólo se evalúan en el plan exacto; puede bloquear.';
 }
 function occurrenceList(v){
  v.selected.clear();v.tagsMap.clear();v.tags.replaceChildren();if(v.heightInput){v.heightInput.value='';v.heightScope=null;}if(v.offsetX){v.offsetX.value='';v.offsetY.value='';v.offsetScope=null;}
  v.occPage=0;v.filter.value='';renderOccurrences(v);
 }
 function addView(){
  if(!inventory||views.length>=8)return;invalidate();const box=legend($('mc-views'),'Vista '+(++uid)),groupView=group(box,'Editar vista '+uid),editor=groupView.body,v={box,key:uid,group:groupView,tagsMap:new Map(),selected:new Set(),occPage:0,occScope:null};views.push(v);
  v.id=input(editor,'ID de vista');v.role=input(editor,'ID de rol declarado, sin espacios (ej. arquitectura-corte)');v.storey=select(editor,'Nivel exacto STEP/GUID',[...inventory.floors.values()].filter(x=>x.eligible_explicit_direct_storey).map(f=>[f.step_id,(f.name||'Sin nombre')+' · STEP '+f.step_id+' · '+f.guid]));
  v.mode=select(editor,'Tipo de vista',[['section','Corte horizontal'],['projection','Proyección en banda']]);v.z=input(editor,'Plano Z (m)','number',{step:'any'});v.lo=input(editor,'Banda inferior (m)','number',{step:'any'});v.hi=input(editor,'Banda superior (m)','number',{step:'any'});
  const oc=legend(editor,'Ocurrencias primarias explícitas');v.occCount=node('p',{textContent:'Elige un nivel primero.'});oc.append(v.occCount);
  v.filter=input(oc,'Filtrar ocurrencias visibles por STEP, GUID o clase (no selecciona)','search',{maxLength:160});
  v.filter.addEventListener('input',e=>{e.stopPropagation();v.occPage=0;renderOccurrences(v);});v.filter.addEventListener('change',e=>e.stopPropagation());
  const pagination=node('div',{className:'mc-occ-actions'});oc.append(pagination);
  v.occPrev=button(pagination,'Página anterior de ocurrencias',()=>{if(v.occPage>0){v.occPage--;renderOccurrences(v);}});
  v.occNext=button(pagination,'Página siguiente de ocurrencias',()=>{if(v.occScope&&(v.occPage+1)*OCC_PAGE<v.occScope.filtered){v.occPage++;renderOccurrences(v);}});
  const bulk=node('div',{className:'mc-occ-bulk'});bulk.setAttribute('role','region');bulk.setAttribute('aria-label','Selección explícita de la página de esta vista');oc.append(bulk);
  v.occScopeText=node('p');v.occScopeText.setAttribute('role','status');bulk.append(v.occScopeText);
  v.occAdd=button(bulk,'Añadir filas de esta página a esta vista',()=>bulkOccurrence(v,true));v.occRemove=button(bulk,'Quitar filas de esta página de esta vista',()=>bulkOccurrence(v,false));v.occLimit=node('p');bulk.append(v.occLimit);
  v.occ=node('div');v.occ.className='mc-occ-visible';oc.append(v.occ);
  const chosen=node('details'),chosenSummary=node('summary',{textContent:'Revisar todas las identidades seleccionadas de esta vista'});v.occSelected=node('pre');v.occSelected.className='mc-occ-selected';chosen.append(chosenSummary,v.occSelected);oc.append(chosen);
  v.storey.addEventListener('change',()=>occurrenceList(v));
  v.palette=select(editor,'Rol de presentación (no clasifica IFC)',Object.keys(COLORS));v.contextMode=select(editor,'Contexto explícito',[['none','Ningún contexto'],['some','Seleccionar otras vistas']]);v.context=node('div',{hidden:true});editor.append(v.context);v.contextMode.addEventListener('change',()=>{v.context.hidden=v.contextMode.value!=='some';if(v.context.hidden)for(const e of v.context.querySelectorAll('input'))e.checked=false;});
  const sh=legend(editor,'Datos de lámina');v.sheet={level:input(sh,'Alias de nivel de lámina'),sheet_id:input(sh,'Código de lámina'),title:input(sh,'Título de lámina'),revision:input(sh,'Revisión de lámina'),date:input(sh,'Fecha de lámina','date'),prepared_by:input(sh,'Preparado por')};
  v.id.addEventListener('input',contextOptions);v.sheet.sheet_id.addEventListener('input',contextOptions);
  v.labelMode=select(editor,'Etiquetas en esta vista',[['none','No elegir etiquetas'],...(inventory.report.include_tag_catalog?[['some','Elegir Tags literales']]:[])]);
  v.heightBatch=legend(editor,'Altura común opcional · sólo Tags ya elegidos');v.heightBatch.hidden=true;v.heightBatch.className='mc-tag-height';
  v.heightInput=input(v.heightBatch,'Altura común de texto para Tags sin altura (m)','number',{step:'any'});
  v.heightInput.addEventListener('input',e=>{e.stopPropagation();tagHeightControls(v);});v.heightInput.addEventListener('change',e=>e.stopPropagation());
  v.heightStatus=node('p');v.heightStatus.setAttribute('role','status');v.heightBatch.append(v.heightStatus);
  const heightList=node('details'),heightSummary=node('summary',{textContent:'Ver identidades exactas de Tags sin altura'});v.heightTargets=node('pre');heightList.append(heightSummary,v.heightTargets);v.heightBatch.append(heightList);
  v.heightApply=button(v.heightBatch,'Aplicar altura a Tags elegidos sin altura',()=>applyTagHeight(v));v.heightApply.disabled=true;
  v.heightBatch.append(node('p',{textContent:'Sólo rellena la altura vacía de Tags que ya elegiste en esta vista. No cambia literal, inclusión, modo ni X/Y de colocación; no selecciona otros Tags, ni copia roles ni confirma el plan.'}));
  v.offsetBatch=legend(editor,'Desplazamiento relativo común opcional · sólo Tags ya elegidos');v.offsetBatch.hidden=true;v.offsetBatch.className='mc-tag-offset';
  v.offsetX=input(v.offsetBatch,'Desplazamiento común X respecto del centro de caja emitida (m)','number',{step:'any'});
  v.offsetY=input(v.offsetBatch,'Desplazamiento común Y respecto del centro de caja emitida (m)','number',{step:'any'});
  for(const e of [v.offsetX,v.offsetY]){e.addEventListener('input',ev=>{ev.stopPropagation();tagOffsetControls(v);});e.addEventListener('change',ev=>ev.stopPropagation());}
  v.offsetStatus=node('p');v.offsetStatus.setAttribute('role','status');v.offsetBatch.append(v.offsetStatus);
  const offsetList=node('details'),offsetSummary=node('summary',{textContent:'Ver identidades exactas de Tags sin colocación'});v.offsetTargets=node('pre');offsetList.append(offsetSummary,v.offsetTargets);v.offsetBatch.append(offsetList);
  v.offsetApply=button(v.offsetBatch,'Aplicar desplazamiento relativo a Tags elegidos sin colocación',()=>applyTagOffset(v));v.offsetApply.disabled=true;
  v.offsetBatch.append(node('p',{textContent:'Declara tú el mismo modo relativo al centro de la caja emitida, X e Y, sólo para Tags ya elegidos con los tres campos vacíos. No mueve objetos, no selecciona Tags ni cambia colocaciones parciales, absolutas, relativas o alturas. No calcula la caja ni el ancla final: se evalúan en el plan exacto y pueden bloquear.'}));
  v.tags=node('div',{hidden:true});editor.append(v.tags);v.labelMode.addEventListener('change',()=>{v.tags.hidden=v.labelMode.value!=='some';v.heightBatch.hidden=v.offsetBatch.hidden=v.tags.hidden;if(v.tags.hidden){v.heightInput.value='';v.heightScope=null;v.offsetX.value='';v.offsetY.value='';v.offsetScope=null;for(const a of v.tagsMap.values()){a.choose.checked=false;a.choose.dispatchEvent(new Event('change'));}}});
  button(editor,'Quitar esta vista',()=>{views=views.filter(x=>x!==v);box.remove();contextOptions();invalidate();});closeGroup(groupView,'Contraer edición de esta vista');contextOptions();refresh();
 }
 const coords=(parent,name,n)=>{const f=legend(parent,name);f.className='mc-coords';return Array.from({length:n},(_,j)=>input(f,name+' '+['X mínima / X','Y mínima / Y','X máxima','Y máxima'][j]||'', 'number',{step:'any'}));};
 function renderTemplate(){
  const root=$('mc-template-form'),t=inventory.report.template,m=mode();root.replaceChildren();const choiceGroup=group(root,'Bloque, campos y entidades de papel'),regionsGroup=group(root,'Regiones y viewport'),extrasGroup=group(root,'Opciones y confirmaciones'),choiceRoot=choiceGroup.body,regionsRoot=regionsGroup.body,extrasRoot=extrasGroup.body,c={mode:m,fields:[],statics:null,paperRows:[],regions:[],groups:{choice:choiceGroup,regions:regionsGroup,extras:extrasGroup}};templateControls=c;
  c.sample=select(choiceRoot,'Lámina de muestra para valores de viñeta',[]);
  if(m!=='flat'){
   const candidates=(t.catalog?.candidates||[]).filter(x=>x.candidate_flat_block&&(m!=='combined'||x.layout===t.combined_selection?.layout));
   c.insert=select(choiceRoot,'INSERT de bloque observado',candidates.map(x=>[x.insert_handle,x.layout+' · '+x.block_name+' · handle '+x.insert_handle]));const d=node('div');choiceRoot.append(d);
   c.insert.addEventListener('change',()=>{d.replaceChildren();c.fields=[];const b=candidates.find(x=>x.insert_handle===c.insert.value);if(!b)return;
    const fieldset=legend(d,'Textos estáticos del bloque');c.statics=node('div');fieldset.append(c.statics);checkList(c.statics,b.text_labels.map(x=>[x.handle,x.handle+' · '+x.text]));
    const fields=legend(d,'Vincula roles de campos editables (deja en blanco los no elegidos)');for(const f of b.field_tags)c.fields.push({tag:f.tag,role:select(fields,f.tag+' · '+f.handle,[...(m==='combined'?[...ROLES,'paper']:ROLES)])});
   });
  }
  if(m==='combined'||m==='flat'){
   const cat=m==='combined'?t.combined_catalogs:t.flat_catalog?[t.flat_catalog]:[],fd=legend(choiceRoot,'Entidades directas observadas');
   for(const layer of cat||[]){for(const e of layer.entities){
    const row=node('div');fd.append(row);row.append(node('p',{textContent:layer.layer+' · '+e.kind+' · handle '+e.handle+(e.text?' · '+e.text:'')+(e.unsupported_geometry?' · geometría no admitida':'')}));const choices=[['exclude','Excluir / no incluir']];if(!e.unsupported_geometry)choices.push(...(e.kind==='TEXT'?[['static','Texto estático'],...(m==='flat'?[['field','Campo editable']]:[])]:[['geometry','Geometría']]));
    const choose=select(row,'Decisión '+e.handle,choices),tagBody=node('div',{hidden:true});row.append(tagBody);const tag=input(tagBody,'Tag nuevo de campo '+e.handle),role=select(tagBody,'Rol de campo '+e.handle,ROLES);choose.addEventListener('change',()=>tagBody.hidden=choose.value!=='field');c.paperRows.push({e,choose,tag,role});
   }}
   c.font=input(extrasRoot,'Confirmo sustitución explícita de fuente Standard cuando sea necesaria','checkbox');c.xdata=input(extrasRoot,'Confirmo descarte explícito de XDATA cuando sea necesario','checkbox');
  }
  c.blank=input(extrasRoot,'Confirmo que la selección es papelería documental neutra, no aprobada','checkbox');c.mm=input(extrasRoot,'Confirmo papel en milímetros sin transformación','checkbox');
  c.res=coords(regionsRoot,'Área reservada de viñeta (mm)',4);c.vp=coords(regionsRoot,'Viewport de modelo (mm)',4);
  if(m==='combined'){
   const reg=legend(regionsRoot,'Regiones reservadas de papel');const rows=node('div');reg.append(rows);
   c.addRegion=()=>{if(c.regions.length>=12)return null;const one=node('div');rows.append(one);const a=coords(one,'Región '+(c.regions.length+1)+' (mm)',4);c.regions.push({one,a});button(one,'Quitar región',()=>{c.regions=c.regions.filter(x=>x.one!==one);one.remove();invalidate();});return a;};
   button(reg,'Agregar región reservada',()=>{if(c.addRegion())invalidate();});
   c.warning=coords(regionsRoot,'Inserción del aviso borrador (mm)',2);
  }
  c.reserve=input(extrasRoot,'Confirmo áreas reservadas y viewport declarados','checkbox');closeGroup(choiceGroup,'Contraer selección de papelería');closeGroup(regionsGroup,'Contraer regiones y viewport');closeGroup(extrasGroup,'Contraer opciones y confirmaciones');contextOptions();
 }
 function readStationery(){
  const t=templateControls,m=mode(),r=inventory?.report;need(t&&r&&m,'Completa inventario y modo de papelería.');
  const req={schema:MODE[m],layout:m==='flat'?r.template.flat_selection.layout:m==='combined'?r.template.combined_selection.layout:r.template.catalog.candidates.find(x=>x.insert_handle===required(t.insert,'INSERT')).layout,static_text_handles:m==='flat'?[]:ticks(t.statics),fields:m==='flat'?[]:t.fields.filter(x=>x.role.value).map(x=>({tag:x.tag,role:x.role.value}))};
  if(m!=='flat')req.insert_handle=t.insert.value;
  if(m==='combined'||m==='flat'){
   if(m==='combined')Object.assign(req,{paper_geometry_handles:[],paper_static_text_handles:[],excluded_paper_handles:[]});else req.geometry_handles=[];
   for(const row of t.paperRows){const decision=required(row.choose,'entidad '+row.e.handle);if(m==='combined')req[decision==='geometry'?'paper_geometry_handles':decision==='static'?'paper_static_text_handles':'excluded_paper_handles'].push(row.e.handle);
    else if(decision==='geometry')req.geometry_handles.push(row.e.handle);else if(decision==='static')req.static_text_handles.push(row.e.handle);else if(decision==='field')req.fields.push({source_handle:row.e.handle,tag:required(row.tag,'Tag de campo'),role:required(row.role,'rol de campo')});
   }
  }
  const missingRoles=['sheet_id','revision','scale'].filter(k=>!req.fields.some(f=>f.role===k));
  if(missingRoles.length)invalid(t.fields.find(f=>!f.role.value)?.role||t.fields[0]?.role||t.paperRows.find(x=>x.choose.value==='field')?.role||t.insert||t.paperRows[0]?.choose,'Faltan roles obligatorios de viñeta: '+missingRoles.join(', ')+'.');
  if(!unique(req.fields.map(f=>f.role)))invalid(t.fields[0]?.role||t.paperRows.find(x=>x.choose.value==='field')?.role,'Roles de viñeta repetidos.');
  if(m==='combined'&&!t.regions.length)invalid(t.groups.regions.body.querySelector('button'),'Agrega al menos una región reservada de papel.');
  const place={schema:m==='combined'?'office-sheet-placement-combined/v1':'office-sheet-placement/v1',reserved_rect_mm:t.res.map(e=>numeric(e,'región viñeta')),viewport_rect_mm:t.vp.map(e=>numeric(e,'viewport'))};
  if(m==='combined'){place.paper_reserved_rects_mm=t.regions.map(r=>r.a.map(e=>numeric(e,'región de papel')));place.draft_warning_insert_mm=t.warning.map(e=>numeric(e,'aviso de borrador'));}
  return {request:req,placement:place};
 }
 function applyStationery({request:r,placement:p},neutral){
  // The helper already matched every current catalogue handle, exact scope
  // and neutral key. Recreate template controls rather than retaining any
  // previous field, sample sheet, region or permission from this session.
  renderTemplate();const t=templateControls,m=mode(),fill=(a,values)=>a.forEach((e,i)=>{e.value=String(values[i]);});
  if(m!=='flat'){
   t.insert.value=r.insert_handle;t.insert.dispatchEvent(new Event('change'));
   for(const e of t.statics.querySelectorAll('input'))e.checked=r.static_text_handles.includes(e.value);
   for(const f of t.fields)f.role.value=r.fields.find(x=>x.tag===f.tag)?.role||'';
  }
  for(const row of t.paperRows){const h=row.e.handle,f=m==='flat'?r.fields.find(x=>x.source_handle===h):null;
   row.choose.value=m==='combined'?(r.paper_geometry_handles.includes(h)?'geometry':r.paper_static_text_handles.includes(h)?'static':'exclude'):(r.geometry_handles.includes(h)?'geometry':r.static_text_handles.includes(h)?'static':f?'field':'exclude');
   row.choose.dispatchEvent(new Event('change'));if(f){row.tag.value=f.tag;row.role.value=f.role;}
  }
  fill(t.res,p.reserved_rect_mm);fill(t.vp,p.viewport_rect_mm);
  if(m==='combined'){for(const rect of p.paper_reserved_rects_mm)fill(t.addRegion(),rect);fill(t.warning,p.draft_warning_insert_mm);}
  // No authority/consent or sheet identity carries forward. Even the
  // current project frame is a decision requiring fresh acknowledgement.
  t.sample.value='';t.blank.checked=t.mm.checked=t.reserve.checked=false;
  if(t.font)t.font.checked=t.xdata.checked=false;project.frameConfirm.checked=false;
  $('mc-choices').value='';
  try{need(eq(readStationery(),neutral),'Los controles de papelería no reproducen exactamente el perfil.');}
  catch(e){renderTemplate();invalidate();$('mc-error').textContent=e.message;return false;}
  invalidate();return true;
 }
 function formChoices(){
  need(project&&templateControls,'Completa el inventario y modo de papelería.');const p=project,t=templateControls,m=mode(),r=inventory.report;
  const q={schema:'mixed-native-composer-choices/v1',inventory_sha256:r.inventory_sha256,recipe_id:required(p.recipe,'ID de receta'),frame_declaration:{reference:required(p.frame,'referencia SI'),confirm_project_si_coordinates_no_transform:p.frameConfirm.checked},paper:required(p.paper,'formato'),scale:numeric(p.scale,'escala'),project:{project_code:required(p.code,'código de proyecto'),project_title:required(p.title,'título'),office:required(p.office,'oficina'),purpose:required(p.purpose,'propósito')},views:[]};
  if(!recipeId(q.recipe_id))invalid(p.recipe,'Usa un ID de receta sin espacios (letras, números, punto, guion o guion bajo).');
  if(!p.frameConfirm.checked)invalid(p.frameConfirm,'Declara explícitamente el marco SI antes de revisar.');
  if(!views.length)invalid($('mc-add-view'),'Añade al menos una vista explícita.');
  for(const v of views){const selected=selectedIds(v),cm=required(v.contextMode,'elección de contexto'),lm=required(v.labelMode,'elección de etiquetas'),contexts=cm==='some'?ticks(v.context):[],labels=[];
   if(!selected.length)invalid(v.occ.querySelector('input')||v.storey,'Selecciona ocurrencias primarias explícitas.');if(cm==='some'&&!contexts.length)invalid(v.context.querySelector('input')||v.contextMode,'Selecciona el contexto declarado o elige ninguno.');
   if(lm==='some'){for(const [k,a] of v.tagsMap)if(a.choose.checked){const place=required(a.p,'colocación de Tag'),xy=[numeric(a.x,'X'),numeric(a.y,'Y')];labels.push({step_id:k,placement:{mode:place,[place==='absolute_xy'?'anchor_m':'offset_m']:xy},height_m:numeric(a.h,'altura de Tag')});}if(!labels.length)invalid(v.tagsMap.values().next().value?.choose||v.labelMode,'Selecciona al menos un Tag o declara sin etiquetas.');}
   q.views.push({view_id:required(v.id,'ID de vista'),declared_role:required(v.role,'rol declarado'),storey_step_id:numeric(v.storey,'nivel STEP'),mode:required(v.mode,'tipo de vista'),plane_z:numeric(v.z,'plano Z'),band_bottom:numeric(v.lo,'banda inferior'),band_top:numeric(v.hi,'banda superior'),selected_step_ids:selected,palette_role:required(v.palette,'rol presentación'),context_view_ids:contexts,sheet:Object.fromEntries(Object.entries(v.sheet).map(([k,e])=>[k,required(e,k)])),literal_tag_labels:labels});
  }
  for(const [i,v] of q.views.entries()){
   const form=views[i];
   if(!tokenId(v.view_id))invalid(form.id,'Usa un ID de vista sin espacios, por ejemplo AR o EQ.');
   if(!tokenId(v.declared_role))invalid(form.role,'Usa un ID de rol declarado sin espacios ni tildes (letras, números, punto, guion o guion bajo), por ejemplo arquitectura-corte.');
   if(!sheetId(v.sheet.sheet_id))invalid(form.sheet.sheet_id,'Declara un código de lámina válido sin espacios.');
   if(!sheetId(v.sheet.revision))invalid(form.sheet.revision,'Declara una revisión válida sin espacios.');
   if(!validDate(v.sheet.date))invalid(form.sheet.date,'Fecha de lámina inválida.');
   if(!(v.band_bottom<v.band_top&&v.band_top-v.band_bottom<=20&&(v.mode==='section'?v.band_bottom<v.plane_z&&v.plane_z<v.band_top:v.plane_z===v.band_top)))invalid(form.z,'Revisa el plano y banda en metros: corte dentro de banda; proyección con plano igual al límite superior.');
   if(q.views.some((x,j)=>j!==i&&x.view_id.toLowerCase()===v.view_id.toLowerCase()))invalid(form.id,'ID de vista duplicado.');
   if(q.views.some((x,j)=>j!==i&&x.palette_role===v.palette_role))invalid(form.palette,'Rol de presentación repetido; elige uno distinto.');
   if(q.views.some((x,j)=>j!==i&&x.sheet.sheet_id.toLowerCase()===v.sheet.sheet_id.toLowerCase()))invalid(form.sheet.sheet_id,'Código de lámina duplicado.');
   if(v.context_view_ids.some(k=>!q.views.some(x=>x.view_id===k&&x!==v&&x.storey_step_id===v.storey_step_id&&x.plane_z===v.plane_z)))invalid(form.context.querySelector('input:checked')||form.contextMode,'El contexto requiere otra vista del mismo nivel y plano de referencia.');
   for(const l of v.literal_tag_labels){const a=form.tagsMap.get(l.step_id),xy=l.placement.anchor_m||l.placement.offset_m;if(xy.some(n=>Math.abs(n)>(l.placement.mode==='absolute_xy'?1e7:5)))invalid(a.x,'Coordenada o desplazamiento de Tag fuera de los límites explícitos.');if(!(l.height_m>0&&l.height_m<=1&&l.height_m*1000/q.scale>=1.5&&l.height_m*1000/q.scale<=6))invalid(a.h,'Altura nominal de Tag: entre 1,5 y 6 mm en papel a la escala declarada.');}
  }
  const {request:req,placement:place}=readStationery();
  for(const [el,msg] of [[t.blank,'Confirma expresamente la selección de papelería neutra.'],[t.mm,'Confirma expresamente el papel en milímetros.'],[t.reserve,'Confirma expresamente las regiones y viewport.']])if(!el.checked)invalid(el,msg);
  req.confirm_blank_stationery=t.blank.checked;req.confirm_paper_mm=t.mm.checked;place.confirm_reserved_area=t.reserve.checked;
  if(m!=='block'){req.confirm_standard_font_substitution=t.font.checked;req.confirm_discard_xdata=t.xdata.checked;}
  const wh={A3:[420,297],A2:[594,420],A1:[841,594]}[q.paper],rect=a=>a[0]>=0&&a[1]>=0&&a[0]<a[2]&&a[1]<a[3]&&a[2]<=wh[0]&&a[3]<=wh[1],sep=(a,b)=>Math.hypot(Math.max(0,a[0]-b[2],b[0]-a[2]),Math.max(0,a[1]-b[3],b[1]-a[3]))>=1;
  if(!rect(place.reserved_rect_mm))invalid(t.res[0],'Área reservada fuera del formato o rectángulo inválido.');
  if(!rect(place.viewport_rect_mm)||!sep(place.reserved_rect_mm,place.viewport_rect_mm))invalid(t.vp[0],'Viewport fuera del formato o sin separación de la viñeta.');
  if(m==='combined'){for(const [i,a] of place.paper_reserved_rects_mm.entries())if(!rect(a)||!sep(a,place.viewport_rect_mm))invalid(t.regions[i].a[0],'Región de papel fuera del formato o sin separación del viewport.');if(place.draft_warning_insert_mm.some((n,i)=>n<0||n>wh[i]))invalid(t.warning[0],'Aviso de borrador fuera del formato declarado.');}
  q.template_selection={name:r.template.identity.name,sample_sheet_id:required(t.sample,'lámina de muestra'),request:req,placement:place};return q;
 }
 function validDate(v){if(typeof v!=='string'||!/^\d{4}-\d{2}-\d{2}$/.test(v))return false;const d=new Date(v+'T00:00:00Z');return Number.isFinite(d.getTime())&&d.toISOString().slice(0,10)===v;}
 async function expectedCandidate(choiceBytes,inv,nativePreview,layouts){
  const cp=dParse(decode(choiceBytes)),q=cp.value,t=q.template_selection,source=inv.ids[0],template=inv.ids[1];
  need(keys(q,'schema inventory_sha256 recipe_id frame_declaration paper scale project views template_selection')&&q.schema==='mixed-native-composer-choices/v1'&&q.inventory_sha256===inv.report.inventory_sha256&&recipeId(q.recipe_id)&&keys(q.frame_declaration,'reference confirm_project_si_coordinates_no_transform')&&text(q.frame_declaration.reference)&&q.frame_declaration.confirm_project_si_coordinates_no_transform===true&&['A3','A2','A1'].includes(q.paper)&&[20,25,50,75,100,150,200,250,500].includes(q.scale)&&keys(q.project,'project_code project_title office purpose')&&sheetId(q.project.project_code)&&text(q.project.project_title,90)&&text(q.project.office,60)&&text(q.project.purpose,50)&&Array.isArray(q.views)&&q.views.length>=1&&q.views.length<=8&&unique(q.views.map(v=>v.view_id.toLowerCase()))&&unique(q.views.map(v=>v.palette_role))&&unique(q.views.map(v=>v.sheet.sheet_id.toLowerCase()))&&keys(t,'name sample_sheet_id request placement')&&t.name===template.name&&t.request.schema===MODE[mode()]);
  const viewsById=new Map(q.views.map(v=>[v.view_id,v])),alias=new Map(),reverse=new Map(),declared=[],bindings=[],sheets=[],labels=[];
  for(const [index,v] of q.views.entries()){
   const vp=dParse(cp.viewReports.get(index)),floor=inv.floors.get(v.storey_step_id),m=v.sheet;
   need(keys(v,'view_id declared_role storey_step_id mode plane_z band_bottom band_top selected_step_ids palette_role context_view_ids sheet literal_tag_labels')&&tokenId(v.view_id)&&tokenId(v.declared_role)&&step(v.storey_step_id)&&floor?.eligible_explicit_direct_storey===true&&[v.plane_z,v.band_bottom,v.band_top].every(Number.isFinite)&&v.band_bottom<v.band_top&&v.band_top-v.band_bottom<=20&&(v.mode==='section'?v.plane_z>v.band_bottom&&v.plane_z<v.band_top:v.mode==='projection'&&Object.is(v.plane_z,v.band_top))&&Array.isArray(v.selected_step_ids)&&v.selected_step_ids.length>0&&v.selected_step_ids.every(step)&&unique(v.selected_step_ids)&&vp.fields.get('selected_step_ids')===canon(v.selected_step_ids)&&Object.hasOwn(COLORS,v.palette_role)&&Array.isArray(v.context_view_ids)&&unique(v.context_view_ids)&&v.context_view_ids.every(x=>x!==v.view_id&&viewsById.has(x)&&viewsById.get(x).storey_step_id===v.storey_step_id&&Object.is(viewsById.get(x).plane_z,v.plane_z))&&keys(m,'level sheet_id title revision date prepared_by')&&text(m.level,40)&&sheetId(m.sheet_id)&&text(m.title,95)&&sheetId(m.revision)&&validDate(m.date)&&text(m.prepared_by,60)&&Array.isArray(v.literal_tag_labels)&&v.literal_tag_labels.length<=100);
   need([m.level,m.sheet_id,m.title,m.revision,m.prepared_by,...Object.values(q.project)].every(x=>!authority.test(x)),'No se admiten declaraciones de firma/aprobación en la lámina.');
   need((!alias.has(floor.step_id)||alias.get(floor.step_id)===m.level)&&(!reverse.has(m.level.toLowerCase())||reverse.get(m.level.toLowerCase())===floor.step_id));alias.set(floor.step_id,m.level);reverse.set(m.level.toLowerCase(),floor.step_id);
   const colors=[v.palette_role,...v.context_view_ids.map(x=>viewsById.get(x).palette_role)].map(x=>COLORS[x]);need(colors.every((a,i)=>colors.slice(i+1).every(b=>a&&b&&a.some((n,j)=>Math.abs(n-b[j])>=.002))),'Paletas no distinguibles en una misma lámina.');
   const occurrences=v.selected_step_ids.map(k=>{const x=inv.members.get(k);need(x&&x.identity_unique===true&&x.membership==='unique_direct_storey'&&eq(x.storey,sid(floor))&&guid(x.guid));return ident(x);});
   const df=new Map(['view_id','declared_role','mode','plane_z','band_bottom','band_top'].map(k=>[k,vp.fields.get(k)]));df.set('storey',canon(sid(floor)));df.set('selected_occurrences',canon(occurrences));declared.push(fields(df));
   bindings.push({view_id:v.view_id,palette_role:v.palette_role,context_view_ids:v.context_view_ids,sheet_id:m.sheet_id});sheets.push({...m,discipline:v.palette_role});
   need(unique(v.literal_tag_labels.map(x=>x.step_id)));for(const [j,l] of v.literal_tag_labels.entries()){
    const lp=dParse(vp.labelReports.get(j)),row=inv.tagrows.get(l.step_id),member=inv.members.get(l.step_id),place=l.placement,xy=place?.mode==='absolute_xy'?place.anchor_m:place?.offset_m;
    need(keys(l,'step_id placement height_m')&&step(l.step_id)&&v.selected_step_ids.includes(l.step_id)&&row?.status==='explicit_choice_required'&&row.global_exact_occurrences===1&&literal(row.tag)&&eq(ident(row),ident(member))&&row.tag_utf8_sha256===await shaText(row.tag)&&((keys(place,'mode anchor_m')&&place.mode==='absolute_xy')||(keys(place,'mode offset_m')&&place.mode==='bbox_center_offset'))&&dTuple(xy,2)&&xy.every(x=>Math.abs(x)<=(place.mode==='absolute_xy'?1e7:5))&&Number.isFinite(l.height_m)&&l.height_m>0&&l.height_m<=1&&l.height_m*1000/q.scale>=1.5&&l.height_m*1000/q.scale<=6,'Tag no elegible o colocación/altura no declarada.');
    labels.push(fields(new Map([['view_id',canon(v.view_id)],['occurrence',canon(ident(row))],['tag',canon(row.tag)],['placement',lp.fields.get('placement')],['height_m',lp.fields.get('height_m')]])));
   }
  }
  need(labels.length<=100);
  const profile={schema:'office-sheet-profile/v1',...q.project,sheets};
  need(Array.isArray(layouts)&&layouts.length===profile.sheets.length&&layouts.every((l,i)=>l.sheet_id===profile.sheets[i].sheet_id),'Orden de láminas de composición distinto a elecciones.');
  const specRaw=await validateNativeTemplate(cp,inv,nativePreview,layouts,{t,profile,scale:q.scale,paper:q.paper});
  const declarationRaw=fields(new Map([['schema',canon('declared-ifc-source-views/v1')],['source',canon(source)],['inventory_sha256',canon(inv.report.source_inventory.inventory_sha256)],['frame_declaration',cp.fields.get('frame_declaration')],['views',arr(declared)]]));
  const recipe=new Map([['schema',canon('declared-ifc-native-recipe/v1')],['recipe_id',canon(q.recipe_id)],['source',canon(source)],['inventory_raw',canon(await pin(inv.sourceRaw))],['declaration_raw',canon(await pin(enc.encode(declarationRaw)))],['native_template',canon(template)],['paper',canon(q.paper)],['scale',cp.fields.get('scale')],['native_titleblock',specRaw],['sheet_profile',canon(profile)],['view_bindings',canon(bindings)]]);
  if(labels.length)recipe.set('literal_tag_labels',fields(new Map([['schema',canon('declared-ifc-literal-tag-labels/v1')],['tag_catalog_sha256',canon(inv.report.tag_catalogue.catalog_sha256)],['labels',arr(labels)]])));
  const candidate={source_inventory:inv.parsed.fields.get('source_inventory'),view_declaration:declarationRaw,recipe:fields(recipe)};
  need(enc.encode(candidate.recipe).byteLength<=CHOICES&&enc.encode(candidate.view_declaration).byteLength<=CHOICES);
  for(const x of Object.values(candidate))dParse(x,true);return candidate;
 }
 async function validateReview(bytes,inv,choiceBytes){
  const p=dParse(decode(bytes),true),r=p.value,base='schema inventory_raw choices_raw professional_approval composition_confirmed candidate_bundle_emitted geometry_evaluated drawing_execution_performed limitations status';
  need(r.schema==='mixed-native-composer-review/v1'&&['inventory_blocked','choices_required','composition_review_required'].includes(r.status)&&eq(r.inventory_raw,await pin(inv.raw))&&eq(r.choices_raw,await pin(choiceBytes))&&eq(r.limitations,LIM)&&['professional_approval','composition_confirmed','candidate_bundle_emitted','geometry_evaluated','drawing_execution_performed'].every(k=>r[k]===false));
  if(r.status!=='composition_review_required'){
   need(keys(r,base+' blockers missing_choices')&&eq(r.blockers,inv.report.blockers)&&Array.isArray(r.missing_choices)&&r.missing_choices.length<=5000&&r.missing_choices.every(x=>text(x,300))&&r.status===(inv.report.blockers.length?'inventory_blocked':'choices_required'));
   return {r,text:decode(bytes)};
  }
  need(inv.report.status==='explicit_choices_required'&&keys(r,base+' candidate review required_composition_confirmation_sha256 native_template_preview_confirmation_sha256 label_geometry_placement_verified')&&r.label_geometry_placement_verified===false&&hex(r.required_composition_confirmation_sha256)&&hex(r.native_template_preview_confirmation_sha256));
  const rp=dParse(p.fields.get('review'),true),review=rp.value,cp=dParse(p.fields.get('candidate'),true);
  need(keys(review,'inventory_raw inventory_sha256 choices_raw choices_text inventory_context candidate_identities native_preview native_layouts')&&eq(review.inventory_raw,r.inventory_raw)&&review.inventory_sha256===inv.report.inventory_sha256&&eq(review.choices_raw,r.choices_raw)&&review.choices_text===decode(choiceBytes)&&rp.fields.get('inventory_context')===inv.parsed.without('source_inventory')&&keys(cp.value,'source_inventory view_declaration recipe')&&keys(review.candidate_identities,'source_inventory view_declaration recipe'));
  const native=dParse(rp.fields.get('native_preview'),true);need(native.value.confirmation_sha256===r.native_template_preview_confirmation_sha256&&await shaText(native.without('confirmation_sha256'))===native.value.confirmation_sha256);
  const expected=await expectedCandidate(choiceBytes,inv,native,review.native_layouts);
  for(const k of Object.keys(expected))need(cp.fields.get(k)===expected[k]&&eq(review.candidate_identities[k],await pin(enc.encode(expected[k]))),'Candidata resuelta no conserva las decisiones exactas.');
  const confirm=new Map(rp.fields);confirm.set('schema',canon('mixed-native-composition-confirmation/v1'));need(await shaText(fields(confirm))===r.required_composition_confirmation_sha256);
  return {r,p,rp,cp,expected,choiceBytes,text:decode(bytes)};
 }
 async function validateBundle(bytes,old,inv){
  const p=dParse(decode(bytes),true),r=p.value;need(keys(r,'schema status candidate review composition_confirmation_sha256 professional_approval geometry_evaluated drawing_execution_performed limitations bundle_sha256')&&r.schema==='mixed-native-candidate-bundle/v1'&&r.status==='candidate_ready_for_separate_source_plan'&&[ 'professional_approval','geometry_evaluated','drawing_execution_performed'].every(k=>r[k]===false)&&eq(r.limitations,LIM)&&r.composition_confirmation_sha256===old.r.required_composition_confirmation_sha256&&hex(r.bundle_sha256)&&await shaText(p.without('bundle_sha256'))===r.bundle_sha256&&p.fields.get('candidate')===old.p.fields.get('candidate')&&p.fields.get('review')===old.p.fields.get('review')&&eq(r.review.inventory_raw,await pin(inv.raw)));
  return {raw:bytes,report:r,parts:Object.fromEntries(Object.entries(old.expected).map(([k,v])=>[k,enc.encode(v)])),files:files()};
 }
 function showReview(p){
  $('mc-review-section').hidden=false;$('mc-review-json').textContent=p.text;$('mc-confirm-sha').textContent='SHA-256 de composición exacta: '+p.r.required_composition_confirmation_sha256;
  const c=p.r.candidate,labels=c.recipe.literal_tag_labels?.labels||[]; $('mc-summary').textContent=c.view_declaration.views.length+' vistas · '+labels.length+' etiquetas literales declaradas · '+p.r.review.native_layouts.length+' disposiciones de lámina revisables. No se han evaluado geometría, omisiones ni ajuste de etiquetas.';
  $('mc-review-views').replaceChildren();for(const v of c.view_declaration.views){const b=c.recipe.view_bindings.find(x=>x.view_id===v.view_id),txt=node('p',{textContent:v.view_id+' · '+b.sheet_id+' · nivel STEP '+v.storey.step_id+' / '+v.storey.guid+' · '+v.selected_occurrences.length+' ocurrencias explícitas · contexto '+(b.context_view_ids.join(', ')||'ninguno')});$('mc-review-views').append(txt);
   for(const l of labels.filter(x=>x.view_id===v.view_id))$('mc-review-views').append(node('p',{textContent:'Tag '+l.tag+' · STEP '+l.occurrence.step_id+' · '+l.placement.mode+' '+(l.placement.anchor_m||l.placement.offset_m).join(', ')+' m · altura '+l.height_m+' m; ubicación final pendiente del plan.'}));
  }
  refresh();
 }
 async function composeRun(confirmed=false){
  if(!access||busy||profileBusy||otherBusy()||!inventory||confirmed&&(!preview||!$('mc-confirm').checked))return;
  const old=preview,v=++epoch,c=new AbortController();abort=c;busy=true;setBusy(true);clearReview();$('mc-error').textContent='';$('mc-operation').textContent=confirmed?'Reproduciendo composición exacta; no se planifica…':'Revisando decisiones y papelería sin generar geometría…';refresh();
  try{const inv=inventory,fs=files(),choiceBytes=$('mc-advanced').checked?enc.encode($('mc-choices').value):raw(formChoices());need(choiceBytes.byteLength>0&&choiceBytes.byteLength<=CHOICES,'Decisiones fuera de 512 KiB.');const cp=dParse(decode(choiceBytes));
   need(cp.value.schema==='mixed-native-composer-choices/v1'&&cp.value.inventory_sha256===inv.report.inventory_sha256,'Decisiones no vinculadas al inventario exacto.');
   if(confirmed)need(eq(await pin(choiceBytes),old.r.choices_raw),'Decisiones cambiaron; revisa otra candidata.');
   const ids=await selectedPins(fs,v);need(eq(ids,inv.ids),'Originales cambiaron; repite inventario.');
   const bytes=await post(confirmed?'mixed-compose':'mixed-compose-preview',inv.raw,choiceBytes,fs,confirmed?old.r.required_composition_confirmation_sha256:null,c.signal);if(v!==epoch)return;
   if(!confirmed){const p=await validateReview(bytes,inv,choiceBytes);if(v!==epoch)return;if(p.r.status==='composition_review_required'){preview=p;showReview(p);}else $('mc-diagnostics').textContent=[...p.r.missing_choices,...p.r.blockers.map(x=>x.reason)].join(' · ');}
   else{const checked=await validateBundle(bytes,old,inv);if(v!==epoch)return;bundle=checked;$('mc-result').hidden=false;$('mc-bundle-sha').textContent='Candidata SHA-256: '+checked.report.bundle_sha256+' · sin plan ni borradores.';}
  }catch(e){if(v===epoch&&!c.signal.aborted){$('mc-error').textContent=e.message;$('mc-diagnostics').textContent=e.message;}}finally{if(v===epoch){busy=false;abort=null;$('mc-operation').textContent='';setBusy(false);refresh();}}
 }
 async function profileContext(inv,fs,m,v){
  need(inv&&fs[0]&&fs[1]&&templateControls&&!$('mc-advanced').checked&&v===epoch,'Completa inventario exacto y formulario guiado.');
  const ids=await selectedPins(fs,v);
  need(v===epoch&&inventory===inv&&source===fs[0]&&template===fs[1]&&mode()===m&&eq(ids,inv.ids)&&!otherBusy(),'Fuentes, modo o inventario cambiaron. Vuelve a inventariar.');
  return {templateRaw:inv.parsed.fields.get('template'),mode:m};
 }
 function profileAvailable(){return access&&!busy&&!profileBusy&&!otherBusy()&&inventory&&templateControls&&!$('mc-advanced').checked;}
 async function profileExport(){
  if(!profileAvailable())return;const v=epoch,inv=inventory,fs=files(),m=mode();profileBusy=true;refresh();$('mc-error').textContent='';
  try{const decisions=readStationery(),ctx=await profileContext(inv,fs,m,v),result=await profiles.create({...ctx,...decisions});
   if(v!==epoch||otherBusy())return;download(result.raw,'perfil-papeleria-sin-confirmar.json','application/json');$('mc-profile-status').textContent='Perfil exportado sin permisos ni confirmaciones: '+result.profile.profile_sha256+'.';
  }catch(e){if(v===epoch)$('mc-error').textContent=e.message;}finally{if(v===epoch){profileBusy=false;refresh();}}
 }
 async function profileImport(file){
  if(!profileAvailable())return;invalidate();const v=epoch,inv=inventory,fs=files(),m=mode();profileBusy=true;refresh();
  try{need(file&&file.size>0&&file.size<=profiles.MAX,'Perfil fuera de 128 KiB.');const bytes=await file.arrayBuffer();need(v===epoch&&bytes.byteLength===file.size,'Selección de perfil cambió.');
   const ctx=await profileContext(inv,fs,m,v),result=await profiles.inspect(bytes,ctx);if(v!==epoch||otherBusy())return;
   pendingProfile={...result,inv,fs,m};$('mc-profile-preview').hidden=false;$('mc-profile-json').textContent=JSON.stringify(result.profile,null,2);
   const t=inv.report.template,layers=m==='flat'?[t.flat_selection.layer]:m==='combined'?t.combined_selection.layers:[];
   $('mc-profile-status').textContent='Coinciden plantilla exacta '+result.profile.template_identity.sha256+' · '+result.profile.template_identity.bytes+' bytes · modo '+m+' · layout '+result.profile.request.layout+' · capas '+(layers.join(', ')||'sin selección directa')+' · catálogo '+result.profile.catalog_sha256+'. Huella interna '+result.profile.profile_sha256+'; no acredita autoría, permiso ni aprobación. Revisa las decisiones antes de aplicar.';
  }catch(e){if(v===epoch)$('mc-error').textContent=e.message;}finally{if(v===epoch){profileBusy=false;refresh();}}
 }
 async function profileApply(){
  if(!profileAvailable()||!pendingProfile)return;const v=epoch,old=pendingProfile;profileBusy=true;refresh();$('mc-error').textContent='';
  try{const ctx=await profileContext(old.inv,old.fs,old.m,v),result=await profiles.inspect(old.raw,ctx);need(v===epoch&&pendingProfile===old&&!otherBusy(),'Perfil o selección cambió.');
   if(!applyStationery(profiles.decisions(result.profile),{request:result.profile.request,placement:result.profile.placement}))return;$('mc-profile-status').textContent='Decisiones aplicadas SIN CONFIRMAR. Elige nuevamente la lámina de muestra y declara marco SI, papelería neutra, unidades, regiones y opciones de sustitución/descarte. Las vistas, Tags y datos de proyecto siguen siendo decisiones actuales; no se importaron. Revisa una nueva candidata y plan.';
  }catch(e){if(v===epoch)$('mc-error').textContent=e.message;}finally{if(v===epoch){profileBusy=false;refresh();}}
 }
 $('mc-profile-export').addEventListener('click',profileExport);
 $('mc-profile-import').addEventListener('input',e=>e.stopPropagation());
 $('mc-profile-import').addEventListener('change',e=>{e.stopPropagation();const f=e.target.files[0];e.target.value='';profileImport(f);});
 $('mc-profile-apply').addEventListener('click',profileApply);
 function clearReadiness(){if(!readinessPins)return false;readinessPins=null;manualGrantRequired=true;$('mc-manual-permission-label').hidden=false;$('mc-manual-permission').checked=false;source=template=null;$('mc-readiness-origin').textContent='Transferencia revocada. Repite el diagnóstico o selecciona una nueva pareja completa y declara permiso.';$('mc-tags').value='';fullReset();return true;}
 function manualSourceChanged(){if(clearReadiness())manualGrantRequired=true;$('mc-readiness-origin').textContent='';if(manualGrantRequired){$('mc-manual-permission-label').hidden=false;$('mc-manual-permission').checked=false;}}
 $('mc-manual-permission').addEventListener('change',()=>{fullReset();});
 function receiveReadiness(fs,ids){if(!access||busy||profileBusy||otherBusy())return false;manualGrantRequired=false;$('mc-manual-permission-label').hidden=true;$('mc-manual-permission').checked=false;readinessPins=ids;[source,template]=fs;$('mc-source').value='';$('mc-template').value='';$('mc-tags').value='';fullReset();$('mc-readiness-origin').textContent='Selección del diagnóstico, sin inventariar: '+ids.map(x=>x.name+' · '+x.bytes+' bytes · SHA-256 '+x.sha256).join(' | ');$('mixed-compose-panel').open=true;return true;}
 $('mc-source').addEventListener('change',e=>{const chosen=e.target.files[0]||null;manualSourceChanged();source=chosen;e.target.value='';fullReset();});$('mc-template').addEventListener('change',e=>{const chosen=e.target.files[0]||null;manualSourceChanged();template=chosen;e.target.value='';fullReset();});$('mc-tags').addEventListener('change',fullReset);
 $('mc-read').addEventListener('click',()=>inventoryRun());$('mc-read-paper').addEventListener('click',()=>inventoryRun(true));
 $('mc-mode').addEventListener('change',()=>{$('mc-paper-scope').hidden=!['combined','flat'].includes(mode());$('mc-layout').value='';renderLayers();modeReset();});
 $('mc-layout').addEventListener('change',()=>{renderLayers();modeReset();});$('mc-layers').addEventListener('change',modeReset);
 $('mc-add-view').addEventListener('click',addView);
 $('mc-decisions').addEventListener('input',()=>invalidate());$('mc-decisions').addEventListener('change',()=>invalidate());
 $('mc-advanced').addEventListener('change',()=>{$('mc-form').hidden=$('mc-advanced').checked;invalidate();});
 $('mc-form-to-json').addEventListener('click',()=>{try{$('mc-choices').value=JSON.stringify(formChoices(),null,2);$('mc-advanced').checked=true;$('mc-form').hidden=true;invalidate();}catch(e){$('mc-error').textContent=e.message;}refresh();});
 $('mc-choices-file').addEventListener('change',async e=>{e.stopPropagation();const f=e.target.files[0];e.target.value='';invalidate();const v=epoch;try{need(f&&f.size>0&&f.size<=CHOICES,'Decisiones fuera de 512 KiB.');const value=decode(await f.arrayBuffer());dParse(value);if(v!==epoch)return;$('mc-choices').value=value;$('mc-advanced').checked=true;$('mc-form').hidden=true;}catch(e){if(v===epoch)$('mc-error').textContent=e.message;}refresh();});
 $('mc-export-current').addEventListener('click',()=>{if(!access||busy||profileBusy||otherBusy()||!inventory||!mode()||(!$('mc-advanced').checked&&!project?.frameConfirm.checked))return;try{const bytes=$('mc-advanced').checked?enc.encode($('mc-choices').value):raw(formChoices());need(bytes.byteLength>0&&bytes.byteLength<=CHOICES&&dParse(decode(bytes)).value.inventory_sha256===inventory.report.inventory_sha256,'Decisiones no vinculadas al inventario actual.');download(bytes,'decisiones-mixtas-sin-confirmar.json','application/json');}catch(e){$('mc-error').textContent=e.message;$('mc-diagnostics').textContent=e.message;}});
 $('mc-preview').addEventListener('click',()=>composeRun());$('mc-confirm').addEventListener('change',refresh);$('mc-compose').addEventListener('click',()=>composeRun(true));
 $('mc-download-inventory').addEventListener('click',()=>download(inventory?.raw,'inventario-mixto.json','application/json'));$('mc-download-choices').addEventListener('click',()=>download(preview?.choiceBytes,'decisiones-mixtas.json','application/json'));$('mc-download-review').addEventListener('click',()=>download(preview?enc.encode(preview.text):null,'revision-composicion-mixta.json','application/json'));$('mc-download-bundle').addEventListener('click',()=>download(bundle?.raw,'candidata-mixta.json','application/json'));
 $('mc-use-bundle').addEventListener('click',()=>{if(bundle&&!busy&&!profileBusy&&!otherBusy()){useCandidate(bundle.parts,bundle.files);$('mixed-compose-panel').open=false;}});
 refresh();return {refresh,receiveReadiness,clearReadiness};
};
