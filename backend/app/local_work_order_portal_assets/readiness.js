'use strict';
window.installSourceReadiness=({$,access,token,enc,decode,hash,hex,check,readBounded,download,stable,otherBusy,setBusy,transfer,invalidateTransfer})=>{
 const MiB=1024*1024,MAX=32*MiB,ROOT='office-source-readiness/v1',REPORT='office-source-readiness-report/v1';
 const purposes={native_register:'Registro nativo editable',paper_template:'Plantilla de papel DXF',ifc_model:'Modelo IFC',pdf_issue:'PDF de emisión',other:'Otro / sin adaptador declarado'};
 const limits=['Only explicit named sources and roles. No directory discovery, network or raw content export.',
 'Shape inventory and declared permission are not a mapping, authorization, native writeability or pilot eligibility decision.',
 'Source-count denominator is not D/E/M/P obligation coverage. Independently declare obligations, evidence and author permission.',
 'Missing, blocked and unsupported sources remain obligations; no substitution, automated approval or scope reduction.'];
 const actions={
 permission_pending:['Permiso pendiente','Declara autorización del titular antes de leer la fuente.'],
 missing_source:['Fuente no seleccionada','Solicita el original exacto declarado.'],
 observed_shape_mapping_pending:['Forma observada; falta mapeo','Declara mapeos exactos y compara valores/contrato en vista previa estricta.'],
 locator_pending:['Falta localizador','Declara localizador exacto y después mapeo ID/campo/unidad; no se ha probado escritura.'],
 observed_template_selection_pending:['Plantilla observada; falta selección','Selecciona layout/capas/campos y confirma vista previa; falta verificar viñeta y fidelidad de trazado.'],
 observed_ifc_scope_pending:['IFC observado; falta alcance','Declara GUID/STEP, vista/disciplinas, marco y corte; geometría/cobertura no comprobadas.'],
 pdf_identity_review_pending:['PDF pendiente de identidad','Declara registro, revisión, página y cajas; PDF no inspeccionado en este lote.'],
 unsupported_format:['Formato no admitido','No hay adaptador para formato y propósito declarado; revisar con autor o mantener obligación manual.','Conserva DWG; solicita DXF y PDF trazado desde CAD autorizado con cotejo de oficina.'],
 manual_or_author_export_review:['Revisión manual / exportación del autor','Revisar diagnóstico estricto; solicitar registro literal autorizado o declarar obligación manual, sin sustituir original.','Solicita plantilla papel de CAD autorizado; no se deduce viñeta.','Solicita IFC con identidad y ubicación explícitas; no se presume cobertura.'],
 inventory_blocked:['Inventario bloqueado','Inventario estricto no completado; revisar localmente el diagnóstico o solicitar exportación autorizada.']};
 const issues=new Set(['binary_or_active_part','external_relationship','defined_names','unsupported_relationship','non_scalar_dependencies','no_direct_tables','merged_or_omitted_table','no_attributed_inserts','unsupported_dxf_native','filename_not_admitted','header_ambiguous','scope_not_verified','choose_delimiter','row_identity_not_token','formula_merge_or_hidden_observed','ragged_rows','selected_scope_has_no_attributed_inserts','selected_scope_has_no_usable_tags']);
 const issueLabels={non_scalar_dependencies:'Fórmulas o dependencias no escalares',formula_merge_or_hidden_observed:'Fórmulas, combinaciones o elementos ocultos',scope_not_verified:'Alcance no verificable',choose_delimiter:'Falta delimitador',no_attributed_inserts:'Sin INSERT con ATTRIB',unsupported_dxf_native:'DXF no admitido',ragged_rows:'Filas irregulares',header_ambiguous:'Encabezado ambiguo'};
 const countLabels={worksheets:'hojas',formula_cells:'celdas con fórmula',merged_ranges:'rangos combinados',hidden_worksheets:'hojas ocultas',hidden_rows:'filas ocultas',row_records:'filas',header_width:'columnas',ragged_rows:'filas irregulares',tables:'tablas directas',layouts:'layouts',attributed_instances:'instancias con atributos',paper_layouts:'layouts de papel',block_candidates_with_tags:'bloques candidatos con tags',paper_layouts_with_direct_layers_and_size:'layouts con capas y tamaño',storeys:'niveles IFC',selectable_storey_identities:'identidades de nivel seleccionables'};
 const countsNative={xlsx:['worksheets','formula_cells','merged_ranges','hidden_worksheets','hidden_rows'],csv:['row_records','header_width','ragged_rows'],docx:['tables'],dxf:['layouts','attributed_instances']};
 const keys=(x,k)=>x!==null&&typeof x==='object'&&!Array.isArray(x)&&Object.keys(x).length===k.length&&k.every(key=>Object.hasOwn(x,key));
 const equal=(a,b)=>stable(a)===stable(b), tokenName=v=>typeof v==='string'&&/^[A-Za-z0-9][A-Za-z0-9_.-]{0,135}$/.test(v)&&!v.endsWith('\n');
 const format=e=>e.name.split('.').pop().toLowerCase();
 const literalLocator=(v,max)=>typeof v==='string'&&Array.from(v).length>0&&Array.from(v).length<=max&&v.trim()===v&&!/[\p{Cc}\p{Cf}\p{Cs}]/u.test(v)&&(!/^[=+@-]/.test(v.normalize('NFKC').replace(/^[\s\p{Cc}\p{Cf}]+/u,''))||/^-?\p{Nd}+(?:[.,]\p{Nd}+)?$/u.test(v));
 const cap=e=>e.purpose==='native_register'?MiB:e.purpose==='paper_template'?15*MiB:16*MiB;
 let rows=[],epoch=0,controller=null,busy=false,result=null,verified=null,eligible=[];
 function refresh(){$('readiness-run').disabled=!access||otherBusy()||busy||rows.length===0;$('readiness-add').disabled=!access||rows.length>=12;$('readiness-download').disabled=!result;$('readiness-handoff-use').disabled=!access||busy||otherBusy()||!selectionValid();}
 function invalidate(){invalidateTransfer();verified=null;eligible=[];$('readiness-handoff').hidden=true;$('readiness-handoff-files').replaceChildren();$('readiness-handoff-mode').value='';$('readiness-handoff-status').textContent='';epoch++;controller?.abort();controller=null;busy=false;result=null;$('readiness-result').hidden=true;$('readiness-json').textContent='';$('readiness-rows-result').replaceChildren();$('readiness-error').textContent='';$('readiness-operation').textContent='';setBusy(false);refresh();}
 function element(tag,text){const x=document.createElement(tag);if(text!==undefined)x.textContent=text;return x;}
 function label(parent,text,control){const l=element('label',text+' ');l.append(control);parent.append(l);return control;}
 function input(parent,key,text,type='text'){const x=element('input');x.type=type;x.dataset.key=key;if(type==='text')x.maxLength=136;label(parent,text,x);return x;}
 function select(parent,key,text,values){const x=element('select');x.dataset.key=key;const blank=element('option','Elige explícitamente');blank.value='';x.append(blank);for(const [v,t] of Object.entries(values)){const o=element('option',t);o.value=v;x.append(o);}label(parent,text,x);return x;}
 function redrawLocator(r){
  r.locWrap.replaceChildren();r.loc={};
  const fmt=r.name.value.split('.').pop().toLowerCase(),can=r.purpose.value==='native_register'&&Object.hasOwn(countsNative,fmt);
  r.locLabel.hidden=!can;if(!can)r.useLocator.checked=false;r.locWrap.hidden=!r.useLocator.checked||!can;
  if(r.locWrap.hidden)return;
  if(fmt==='csv')r.loc.delimiter=select(r.locWrap,'delimiter','Separador explícito',{',':'Coma', ';':'Punto y coma'});
  if(fmt==='xlsx'){r.loc.worksheet=input(r.locWrap,'worksheet','Hoja exacta');r.loc.header_row=input(r.locWrap,'header_row','Fila de encabezado','number');}
  if(fmt==='docx'){r.loc.table_index=input(r.locWrap,'table_index','Número de tabla directa','number');r.loc.header_row=input(r.locWrap,'header_row','Fila de encabezado','number');}
  if(fmt==='dxf'){r.loc.layout=input(r.locWrap,'layout','Layout exacto');r.loc.block=input(r.locWrap,'block','Bloque exacto');}
 }
 function add(){
  if(!access||rows.length>=12)return;
  const box=element('fieldset'),r={box};box.append(element('legend','Fuente declarada'));
  r.name=input(box,'name','Nombre exacto (incluye extensión)');r.role=input(box,'role','Rol declarado (etiqueta ASCII)');
  r.purpose=select(box,'purpose','Propósito declarado',purposes);
  r.permission=input(box,'permission','Declaro que tengo permiso del titular para leer esta fuente','checkbox');
  r.file=input(box,'file','Original autorizado (opcional)','file');r.file.disabled=true;
  r.useLocator=input(box,'useLocator','Declaro localizador exacto del registro','checkbox');r.locLabel=r.useLocator.parentElement;r.locWrap=element('div');box.append(r.locWrap);redrawLocator(r);
  const remove=element('button','Quitar declaración');remove.type='button';box.append(remove);
  remove.addEventListener('click',()=>{rows=rows.filter(x=>x!==r);box.remove();invalidate();});
  r.permission.addEventListener('change',()=>{if(!r.permission.checked)r.file.value='';r.file.disabled=!r.permission.checked;});
  // A declaration names a particular source, role and purpose, not a sticky
  // permission grant for a later changed declaration. A same-name replacement
  // selected explicitly under this unchanged declaration still invalidates
  // every result via the file change event below.
  const revokeDeclaration=()=>{r.permission.checked=false;r.file.value='';r.file.disabled=true;};
  r.name.addEventListener('input',revokeDeclaration);r.role.addEventListener('input',revokeDeclaration);
  r.name.addEventListener('change',()=>redrawLocator(r));
  r.purpose.addEventListener('change',()=>{revokeDeclaration();redrawLocator(r);});r.useLocator.addEventListener('change',()=>redrawLocator(r));
  box.addEventListener('input',invalidate);box.addEventListener('change',invalidate);
  rows.push(r);$('readiness-inputs').append(box);invalidate();
 }
 function declare(){
  const entries=[],files=[],names=new Set();
  for(const r of rows){
   const e={name:r.name.value,role:r.role.value,purpose:r.purpose.value,permission_declared:r.permission.checked,locator:null};
   check(tokenName(e.name)&&e.name.includes('.')&&!names.has(e.name.toLowerCase())&&tokenName(e.role)&&Object.hasOwn(purposes,e.purpose),'Completa nombre único, rol ASCII y propósito explícito.');
   names.add(e.name.toLowerCase());
   if(r.useLocator.checked){e.locator={};check(Object.keys(r.loc).length>0,'Localizador no admitido.');
    for(const [k,x] of Object.entries(r.loc)){let v=x.value;check(v.length>0,'Completa el localizador declarado.');if(x.type==='number'){check(/^[1-9][0-9]*$/.test(v)&&Number.isSafeInteger(Number(v))&&Number(v)<=(k==='table_index'?100:5000),'Número de localizador inválido.');v=Number(v);}
     else if(k==='delimiter')check(v===','||v===';','Separador no admitido.');
     else check(literalLocator(v,k==='worksheet'?31:64),'Localizador textual no admitido.');
     e.locator[k]=v;}}
   const f=r.file.files[0];if(f){check(e.permission_declared,'No se puede leer una fuente sin permiso declarado.');check(f.name===e.name,'El archivo seleccionado no coincide con el nombre declarado.');check(f.size>0&&f.size<=cap(e),'Fuente vacía o supera el límite de su propósito; solicita exportación autorizada o quita el archivo para registrar pendiente.');files.push({e,f});}
   entries.push(e);
  }
  check(files.reduce((n,x)=>n+x.f.size,0)<=MAX,'Fuentes superan 32 MiB de lectura total.');
  return {entries,files,raw:enc.encode(stable({schema:ROOT,sources:entries}))};
 }
 async function validate(raw,s,pins){
  const text=decode(raw),r=JSON.parse(text),id={bytes:s.raw.byteLength,sha256:await hash(s.raw)};
  check(stable(r)===text,'Informe JSON no canónico o ambiguo.');
  const falseFlags=['eligibility_denominator_assessed','permission_authenticated','mapping_verified','coverage_verified','professional_approval','source_modified'];
  check(keys(r,['schema','manifest','sources','declared_sources','status_counts','exact_source_hashes_observed','limitations','report_sha256',...falseFlags])&&r.schema===REPORT&&equal(r.manifest,id)&&falseFlags.every(k=>r[k]===false)&&equal(r.limitations,limits)&&r.declared_sources===s.entries.length&&Array.isArray(r.sources)&&r.sources.length===s.entries.length&&r.exact_source_hashes_observed===pins.length&&hex(r.report_sha256),'Informe no coincide con las declaraciones exactas.');
  const base={...r};delete base.report_sha256;check(await hash(enc.encode(stable(base)))===r.report_sha256,'Huella del informe incorrecta.');
  const pinMap=new Map(pins.map(x=>[x.name,{bytes:x.bytes,sha256:x.sha256}])),statuses={};
  for(let i=0;i<s.entries.length;i++){
   const e=s.entries[i],row=r.sources[i],identity=pinMap.get(e.name)||null,fmt=format(e),native=e.purpose==='native_register'&&Object.hasOwn(countsNative,fmt),paper=e.purpose==='paper_template'&&fmt==='dxf',ifc=e.purpose==='ifc_model'&&fmt==='ifc',pdf=e.purpose==='pdf_issue'&&fmt==='pdf';
   const common=['name','role','purpose','permission_declared','locator_declared','identity','status','next_action'];
   check(row&&['name','role','purpose','permission_declared'].every(k=>row[k]===e[k])&&row.locator_declared===(e.locator!==null)&&equal(row.identity,identity)&&Object.hasOwn(actions,row.status)&&actions[row.status].slice(1).includes(row.next_action),'Fila no corresponde a fuente exacta.');
   const allowed=!e.permission_declared?['permission_pending']:!identity?['missing_source']:native?['inventory_blocked','manual_or_author_export_review',e.locator?'observed_shape_mapping_pending':'locator_pending']:paper?['inventory_blocked','manual_or_author_export_review','observed_template_selection_pending']:ifc?['inventory_blocked','manual_or_author_export_review','observed_ifc_scope_pending']:pdf?['pdf_identity_review_pending']:['unsupported_format'];
   check(allowed.includes(row.status),'Estado contradictorio con selección de fuente.');
   if(!identity)check(keys(row,[...common,'observed_size_without_hash'])&&row.observed_size_without_hash===null,'Fuente no leída con metadatos inesperados.');
   else if(native&&row.status!=='inventory_blocked'){
    check(keys(row,[...common,'counts','issue_codes'])&&Array.isArray(row.issue_codes)&&row.issue_codes.length<=issues.size&&equal(row.issue_codes,[...new Set(row.issue_codes)].sort())&&row.issue_codes.every(k=>issues.has(k)),'Diagnóstico de registro contiene datos no admitidos.');
    const names=countsNative[fmt],actual=Object.keys(row.counts||{});
    if(row.status==='manual_or_author_export_review')check(row.next_action===actions.manual_or_author_export_review[1],'Acción de registro contradictoria.');
    check(keys(row.counts,actual)&&actual.every(k=>names.includes(k))&&(fmt==='csv'?actual.length===0||actual.length===3:actual.length===names.length),'Conteos de registro inesperados.');
    check(row.status==='manual_or_author_export_review'?row.issue_codes.some(k=>k!=='choose_delimiter'):row.status==='locator_pending'?row.issue_codes.every(k=>k==='choose_delimiter'):row.issue_codes.length===0,'Estado de registro no coincide con códigos.');
    const c=row.counts,has=k=>row.issue_codes.includes(k),manual=row.status==='manual_or_author_export_review';
    const commonIssues=['filename_not_admitted','scope_not_verified'],formatIssues={
     csv:['choose_delimiter','header_ambiguous','ragged_rows'],
     xlsx:['binary_or_active_part','external_relationship','defined_names','unsupported_relationship','non_scalar_dependencies','header_ambiguous','formula_merge_or_hidden_observed'],
     docx:['binary_or_active_part','external_relationship','unsupported_relationship','non_scalar_dependencies','no_direct_tables','merged_or_omitted_table','header_ambiguous'],
     dxf:['no_attributed_inserts','unsupported_dxf_native','selected_scope_has_no_attributed_inserts','selected_scope_has_no_usable_tags']};
    check(row.issue_codes.every(k=>commonIssues.includes(k)||formatIssues[fmt].includes(k)),'Código no corresponde al formato declarado.');
    if(fmt==='csv'){
     if(!e.locator)check(actual.length===0&&has('choose_delimiter'),'CSV sin separador no debe declarar conteos de filas.');
     else{check(!has('choose_delimiter')&&(actual.length===3||manual&&has('scope_not_verified')),'CSV seleccionado sin conteos observados.');
      if(actual.length===3)check(c.row_records<=5000&&c.header_width<=100&&c.ragged_rows<=c.row_records&&(c.header_width>0||manual)&&has('ragged_rows')===(c.ragged_rows>0),'Conteos de CSV contradictorios.');}
    }else if(fmt==='xlsx'){
     check(c.worksheets<=64&&c.hidden_worksheets<=c.worksheets&&(c.worksheets>0||manual)
      &&has('formula_merge_or_hidden_observed')===['formula_cells','merged_ranges','hidden_worksheets','hidden_rows'].some(k=>c[k]>0),'Conteos de XLSX contradictorios.');
    }else if(fmt==='docx')check(c.tables<=100&&(c.tables>0||manual),'Conteos de tablas contradictorios.');
    else check(c.layouts<=64&&(c.layouts>0||c.attributed_instances===0)&&(manual||c.layouts>0&&c.attributed_instances>0)
      &&(!has('selected_scope_has_no_attributed_inserts')&&!has('selected_scope_has_no_usable_tags')||e.locator!==null),'Conteos de DXF contradictorios.');
   }else if((paper||ifc)&&row.status!=='inventory_blocked'){
    const names=paper?['paper_layouts','block_candidates_with_tags','paper_layouts_with_direct_layers_and_size']:['storeys','selectable_storey_identities'];
    check(keys(row,[...common,'counts'])&&keys(row.counts,names),'Conteos de catálogo inesperados.');
    check(paper?row.counts.paper_layouts_with_direct_layers_and_size<=row.counts.paper_layouts&&(row.counts.paper_layouts>0||row.counts.block_candidates_with_tags===0):row.counts.selectable_storey_identities<=row.counts.storeys,'Conteos contradictorios.');
    if(row.status==='manual_or_author_export_review')check(row.next_action===actions.manual_or_author_export_review[paper?2:3],'Acción de catálogo contradictoria.');
    const candidate=paper?row.counts.block_candidates_with_tags>0||row.counts.paper_layouts_with_direct_layers_and_size>0:row.counts.selectable_storey_identities>0;
    check(candidate===(row.status!=='manual_or_author_export_review'),'Candidato de catálogo contradictorio.');
   }else {check(keys(row,common),'Campos no admitidos en informe.');if(row.status==='unsupported_format')check(row.next_action===actions.unsupported_format[fmt==='dwg'?2:1],'Acción de formato contradictoria.');}
   if(row.counts)check(Object.values(row.counts).every(v=>Number.isSafeInteger(v)&&0<=v&&v<=1e9),'Conteo no numérico.');
   if(native&&fmt==='xlsx'&&row.counts&&['formula_cells','merged_ranges','hidden_worksheets','hidden_rows'].some(k=>row.counts[k]>0))check(row.status==='manual_or_author_export_review'&&row.issue_codes.includes('formula_merge_or_hidden_observed'),'Dependencia nativa no declarada.');
   if(native&&fmt==='csv'&&row.counts?.ragged_rows>0)check(row.status==='manual_or_author_export_review'&&row.issue_codes.includes('ragged_rows'),'Filas irregulares no declaradas.');
   statuses[row.status]=(statuses[row.status]||0)+1;
  }
  check(equal(r.status_counts,statuses),'Resumen de conteos contradictorio.');return r;
 }
 function selection(){const checked=eligible.filter(x=>x.control.checked),models=checked.filter(x=>x.entry.purpose==='ifc_model'),templates=checked.filter(x=>x.entry.purpose==='paper_template');return {models,templates,mode:$('readiness-handoff-mode').value};}
 function selectionValid(){const {models,templates,mode}=selection();return !!verified&&templates.length===1&&models.length>0&&models.length<=(mode==='mixed'?1:6)&&['ordinary','mixed'].includes(mode)&&[...models,...templates].every(x=>mode==='mixed'?/^[A-Za-z0-9][A-Za-z0-9_.-]{0,120}$/.test(x.file.name):/^[A-Za-z0-9][A-Za-z0-9_.-]{0,120}\.(ifc|dxf)$/i.test(x.file.name))&&new Set([...models,...templates].map(x=>x.identity.sha256)).size===models.length+1;}
 function transferSelection(){
  if(!access||busy||otherBusy()||!selectionValid())return;
  try{const current=declare(),s=verified;check(equal(current.entries,s.entries)&&current.files.length===s.files.length&&current.files.every((x,i)=>x.f===s.files[i].f),'Declaraciones o originales cambiaron; vuelve a diagnosticar.');
   const {models,templates,mode}=selection(),selected=[...models,...templates],files=selected.map(x=>x.file),ids=selected.map(x=>x.identity);
   check(transfer(mode,files,ids),'Compositor ocupado; vuelve a intentar.');$('readiness-handoff-status').textContent='Selección transferida en memoria. Abre el compositor y realiza su inventario independiente. No se ha leído ni enviado ningún archivo en este paso.';
  }catch(e){$('readiness-handoff-status').textContent=e.message;}refresh();
 }
 function show(raw,r,s){
  verified=s;eligible=[];$('readiness-handoff-files').replaceChildren();
  for(const row of r.sources){if(!row.permission_declared||!row.identity||!['observed_ifc_scope_pending','observed_template_selection_pending'].includes(row.status))continue;
   const original=s.files.find(x=>x.e.name===row.name);if(!original)continue;
   const control=element('input');control.type='checkbox';control.dataset.source=row.name;const identity={name:row.name,...row.identity};
   label($('readiness-handoff-files'),row.name+' · '+row.role+' · '+row.identity.bytes+' bytes · SHA-256 '+row.identity.sha256,control);
   eligible.push({control,identity,file:original.f,entry:original.e});control.addEventListener('change',changeSelection);
  }
  $('readiness-handoff').hidden=!eligible.some(x=>x.entry.purpose==='ifc_model')||!eligible.some(x=>x.entry.purpose==='paper_template');

  result=raw;$('readiness-result').hidden=false;$('readiness-summary').textContent=r.declared_sources+' fuentes declaradas · '+r.exact_source_hashes_observed+' huellas exactas · '+r.sources.reduce((n,x)=>n+(x.identity?.bytes||0),0)+' bytes leídos · sin evaluación de cobertura ni aprobación. Manifest SHA-256 '+r.manifest.sha256+' · informe SHA-256 '+r.report_sha256+'.';
  $('readiness-json').textContent=decode(raw);
  for(const row of r.sources){const box=element('section');box.append(element('h3',row.name+' · '+row.role),element('p',actions[row.status][0]),element('p',row.identity?row.identity.bytes+' bytes · SHA-256 '+row.identity.sha256:'No leído; sin SHA-256.'),element('p',row.next_action));
   if(row.issue_codes?.length)box.append(element('p',row.issue_codes.map(k=>issueLabels[k]||k).join(' · ')));
   if(row.counts)box.append(element('p',Object.entries(row.counts).map(([k,v])=>countLabels[k]+': '+v).join(' · ')));
   $('readiness-rows-result').append(box);}
  refresh();
 }
 async function run(){
  if(!access||busy||otherBusy())return;invalidate();const v=epoch,c=new AbortController();controller=c;busy=true;setBusy(true);refresh();$('readiness-operation').textContent='Leyendo sólo los originales autorizados y comprobando formas…';
  try{const s=declare(),pins=[],parts=[s.raw];for(const {e,f} of s.files){if(v!==epoch)return;const raw=await f.arrayBuffer();if(v!==epoch)return;check(raw.byteLength===f.size,'Fuente cambió durante lectura.');const sha=await hash(raw);if(v!==epoch)return;pins.push({name:e.name,bytes:raw.byteLength,sha256:sha});parts.push(raw);}
   const pinsRaw=enc.encode(stable(pins)),body=new Blob([parts[0],pinsRaw,...parts.slice(1)]);
   const response=await fetch('/source-readiness',{method:'POST',headers:{Authorization:'Bearer '+token,'Content-Type':'application/octet-stream','X-Readiness-Manifest-Length':String(s.raw.byteLength),'X-Readiness-Pins-Length':String(pinsRaw.byteLength)},body,signal:c.signal,cache:'no-store',credentials:'omit',mode:'same-origin',redirect:'error',referrerPolicy:'no-referrer'});
   check(response.ok,'Diagnóstico rechazado o operador ocupado. Revisa declaraciones y límites.');check(response.headers.get('content-type')==='application/json','Formato de informe local inesperado.');const raw=await readBounded(response,128*1024,c.signal);if(v!==epoch)return;const r=await validate(raw,s,pins);if(v!==epoch)return;show(raw,r,s);
  }catch(e){if(v===epoch&&!c.signal.aborted)$('readiness-error').textContent=e.message;}finally{if(v===epoch){busy=false;controller=null;setBusy(false);$('readiness-operation').textContent='';refresh();}}
 }
 function changeSelection(){invalidateTransfer();$('readiness-handoff-status').textContent='';refresh();}
 $('readiness-handoff-mode').addEventListener('change',changeSelection);$('readiness-handoff-use').addEventListener('click',transferSelection);
 $('readiness-add').addEventListener('click',add);$('readiness-run').addEventListener('click',run);$('readiness-download').addEventListener('click',()=>download(result,'diagnostico-fuentes.json','application/json'));
 refresh();return refresh;
};
