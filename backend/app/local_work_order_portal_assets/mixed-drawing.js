'use strict';
// Separate typed first-draft format. The browser independently binds source
// declarations, exact raw digests and archive members, never parses CAD.
window.installMixedDrawingPortal=({$,access,token,enc,decode,hash,hex,check,readBounded,download,dParse,dKeys,dEq,dCount,dString,dTuple,dHandle,dCombined,dCombinedDeclaration,dReadZipMembers,dUnit,otherBusy,setBusy})=>{
 const M=1024*1024,CAP=32*M,PLAN=2*M,RECEIPT=128*1024;
 const LIMITS=[
  "One exact source, separately declared view scopes and explicit presentation palette roles; no classification, duplicate source, discipline inference, or automatic context.",
  "Whole-source bounded extraction is filtered against independent original direct-storey identity inventory. Explicit section or clipped-band silhouettes are not whole-object coverage, installation design, engineering, alignment or quantities.",
  "Sheets of each storey use the same selected-geometry presentation extent and declared scale. Original coordinates remain SI with no source transforms. Context is explicitly declared and must share storey and reference plane.",
  "Independent actual DXF source-tagged endpoint/model, paper/titleblock/viewport and PDF endpoint/stationery proof; not CAD plot/pixel equivalence, raw writer byte reproduction, authorship or professional approval.",
  "Typed first draft only; not an ordinary native IFC package or supported historical reissue input. No submission, issue or original mutation."
 ];
 const VIEW_LIMITS=[
  "One exact ordinary-size IFC source; explicit unique direct-storey membership only. No inferred classes, discipline, source selection, room membership or level by name.",
  "The existing bounded ordinary worker extracts the whole source for all declared cuts/bands once; this prototype filters the returned identities, not native iterator input. Excluded objects may still consume worker resources.",
  "Section = mesh/plane intersection; projection = clipped mesh silhouette inside the declared SI Z band ending at the reference plane. Neither proves whole object below plane, visibility, design, installations, dimensions, alignment or full-level coverage.",
  "Read-only evidence of selected endpoint sets and omissions. No editable drawing/PDF, titleblock, issue, professional approval, authorship authentication or submission."
 ];
 const FLAGS=['professional_approval','design_inferred','alignment_verified'],GOOD='ready_for_exact_native_draft_confirmation';
 const fail='Receta, vista o evidencia no coincide con la selección exacta.';
 const need=(v,m=fail)=>check(v,m),keys=(x,s)=>dKeys(x,s.split(' '));
 const txt=x=>typeof x==='string'&&/^[A-Za-z0-9][A-Za-z0-9_.-]{0,79}$/.test(x),guid=x=>typeof x==='string'&&/^[0-3][0-9A-Za-z_$]{21}$/.test(x),step=x=>Number.isSafeInteger(x)&&x>0;
 const safeName=x=>typeof x==='string'&&/^[A-Za-z0-9][A-Za-z0-9_.-]{0,120}$/.test(x),pin=(x,ext)=>keys(x,'name bytes sha256')&&safeName(x.name)&&x.name.toLowerCase().endsWith(ext)&&step(x.bytes)&&hex(x.sha256);
 const ident=x=>({step_id:x.step_id,guid:x.guid,type:x.type}),stepId=x=>step(x)&&x<=2147483647,storey=x=>keys(x,'step_id guid')&&stepId(x.step_id)&&guid(x.guid);
 const canon=x=>Array.isArray(x)?'['+x.map(canon).join(',')+']':x!==null&&typeof x==='object'?'{'+Object.keys(x).sort().map(k=>JSON.stringify(k)+':'+canon(x[k])).join(',')+'}':JSON.stringify(x);
 const digest=x=>hash(enc.encode(canon(x))),same=dEq,unique=a=>new Set(a).size===a.length;
 const tally=(rows,field)=>{const out=Object.create(null);for(const r of rows)out[r[field]]=(out[r[field]]||0)+1;return out;};
 const bytePin=async b=>({bytes:b.byteLength,sha256:await hash(b)});
 const files={recipe:null,inventory:null,declaration:null,source:null,template:null};let epoch=0,selection=null,plan=null,result=null,busy=false,abort=null;
 function buttons(){const ready=access&&selection&&!busy&&!otherBusy();$('mixed-prepare').disabled=!ready;$('mixed-execute').disabled=!ready||!plan||plan.report.status!==GOOD||!$('mixed-confirm').checked;}
 function invalidate(){epoch++;abort?.abort();abort=null;busy=false;selection=plan=result=null;setBusy(false);$('mixed-plan-section').hidden=true;$('mixed-result-section').hidden=true;$('mixed-confirm').checked=false;$('mixed-source-status').textContent='';$('mixed-error').textContent='';$('mixed-operation').textContent='';$('mixed-pins').textContent='';buttons();}
 async function readSelection(){
  const now=epoch,f={...files};if(!access||Object.values(f).some(x=>!x))return;
  try{
   const limits={recipe:512*1024,inventory:2*M,declaration:512*1024};for(const [k,n] of Object.entries(limits))need(f[k].size>0&&f[k].size<=n,'Declaración JSON fuera de límites.');
   need(f.source.size>0&&f.source.size<=16*M&&f.template.size>0&&f.template.size<=15*M&&f.source.size+f.template.size<=CAP,'Originales IFC/DXF superan 32 MiB o están vacíos.');
   const raw={},parsed={},pins={};for(const k of Object.keys(limits)){raw[k]=await f[k].arrayBuffer();need(raw[k].byteLength===f[k].size);parsed[k]=dParse(decode(raw[k]),k==='inventory');pins[k]=await bytePin(raw[k]);if(now!==epoch)return;}
   const r=parsed.recipe.value,i=parsed.inventory.value,d=parsed.declaration.value;
   need(keys(r,'schema recipe_id source inventory_raw declaration_raw native_template paper scale native_titleblock sheet_profile view_bindings')&&r.schema==='declared-ifc-native-recipe/v1'&&safeName(r.recipe_id)&&pin(r.source,'.ifc')&&pin(r.native_template,'.dxf')&&r.source.name===f.source.name&&r.native_template.name===f.template.name&&r.source.bytes===f.source.size&&r.native_template.bytes===f.template.size&&r.source.sha256!==r.native_template.sha256&&same(r.inventory_raw,pins.inventory)&&same(r.declaration_raw,pins.declaration)&&['A3','A2','A1'].includes(r.paper)&&[20,25,50,75,100,150,200,250,500].includes(r.scale));
   for(const [k,p] of [['source',r.source],['template',r.native_template]]){const b=await f[k].arrayBuffer();need(b.byteLength===p.bytes&&await hash(b)===p.sha256,'Original IFC/DXF exacto no coincide con SHA declarado.');if(now!==epoch)return;}
   need(keys(i,'schema status source ifc_schema source_step_entities unit_evidence membership_worklist_sha256 storeys nonopening_elements counts geometry_evaluated selection_inferred professional_approval limitations inventory_sha256')&&i.schema==='declared-ifc-source-view-inventory/v1'&&i.status==='explicit_occurrence_choices_required'&&same(i.source,r.source)&&hex(i.inventory_sha256)&&await hash(enc.encode(parsed.inventory.without('inventory_sha256')))===i.inventory_sha256&&['geometry_evaluated','selection_inferred','professional_approval'].every(k=>i[k]===false)&&same(i.limitations,VIEW_LIMITS));
   need(dString(i.ifc_schema)&&stepId(i.source_step_entities)&&hex(i.membership_worklist_sha256)&&dUnit(i.unit_evidence)&&Array.isArray(i.storeys)&&i.storeys.length>=1&&i.storeys.length<=100&&Array.isArray(i.nonopening_elements)&&i.nonopening_elements.length<=3500&&unique(i.nonopening_elements.map(x=>x.step_id))&&unique(i.storeys.map(x=>x.step_id))&&keys(i.counts,'nonopening_elements opening_elements_excluded membership')&&i.counts.nonopening_elements===i.nonopening_elements.length&&dCount(i.counts.opening_elements_excluded)&&same(i.counts.membership,tally(i.nonopening_elements,'membership')));
   const members=new Map(i.nonopening_elements.map(x=>[x.step_id,x])),floors=new Map(i.storeys.map(x=>[x.step_id,x]));
   const allGuids=tally(i.nonopening_elements,'guid'),floorGuids=tally(i.storeys,'guid');
   for(const floor of i.storeys){
    need(keys(floor,'step_id guid name placement_origin_m raw_elevation eligible_explicit_direct_storey direct_members')&&stepId(floor.step_id)&&(floor.guid===null||typeof floor.guid==='string')&&(floor.name===null||typeof floor.name==='string')&&(floor.raw_elevation===null||Number.isFinite(floor.raw_elevation))&&(floor.placement_origin_m===null||dTuple(floor.placement_origin_m,3))&&typeof floor.eligible_explicit_direct_storey==='boolean'&&(!floor.eligible_explicit_direct_storey||guid(floor.guid)&&floorGuids[floor.guid]===1&&dTuple(floor.placement_origin_m,3))&&dCount(floor.direct_members)&&floor.direct_members===i.nonopening_elements.filter(x=>x.membership==='unique_direct_storey'&&x.storey?.step_id===floor.step_id).length);
   }
   for(const member of i.nonopening_elements){
    const unresolved=member.membership==='unresolved',direct=member.membership==='unique_direct_storey',room=member.membership==='space_member_not_admitted';
    need((unresolved||direct||room)&&keys(member,'step_id guid type identity_unique representation_declared membership storey'+(unresolved?' reason':' containment_relationship'))&&stepId(member.step_id)&&(member.guid===null||typeof member.guid==='string')&&dString(member.type)&&typeof member.identity_unique==='boolean'&&typeof member.representation_declared==='boolean'&&(!member.identity_unique||guid(member.guid)&&allGuids[member.guid]===1));
    if(unresolved)need(member.storey===null&&dString(member.reason));
    else {const floor=floors.get(member.storey?.step_id),rel=member.containment_relationship;need(member.identity_unique&&floor&&same(member.storey,{step_id:floor.step_id,guid:floor.guid})&&keys(rel,'step_id guid type')&&stepId(rel.step_id)&&guid(rel.guid)&&rel.type==='IfcRelContainedInSpatialStructure');}
   }

   need(keys(d,'schema source inventory_sha256 frame_declaration views')&&d.schema==='declared-ifc-source-views/v1'&&same(d.source,r.source)&&d.inventory_sha256===i.inventory_sha256&&keys(d.frame_declaration,'reference confirm_project_si_coordinates_no_transform')&&d.frame_declaration.confirm_project_si_coordinates_no_transform===true&&dString(d.frame_declaration.reference)&&Array.isArray(d.views)&&d.views.length>=1&&d.views.length<=8&&unique(d.views.map(x=>x.view_id.toLowerCase())));
   const viewMap=new Map(d.views.map(x=>[x.view_id,x]));
   for(const v of d.views){
    const floor=floors.get(v.storey?.step_id);
    need(keys(v,'view_id declared_role storey mode plane_z band_bottom band_top selected_occurrences')&&txt(v.view_id)&&txt(v.declared_role)&&storey(v.storey)&&floor?.guid===v.storey.guid&&floor.eligible_explicit_direct_storey===true&&[v.plane_z,v.band_bottom,v.band_top].every(Number.isFinite)&&v.band_bottom<v.band_top&&v.band_top-v.band_bottom<=20&&(v.mode==='section'?v.plane_z>v.band_bottom&&v.plane_z<v.band_top:v.mode==='projection'&&v.plane_z===v.band_top)&&Array.isArray(v.selected_occurrences)&&v.selected_occurrences.length>0&&unique(v.selected_occurrences.map(x=>x.step_id)));
    for(const x of v.selected_occurrences){const m=members.get(x.step_id);need(keys(x,'step_id guid type')&&stepId(x.step_id)&&guid(x.guid)&&dString(x.type)&&m&&same(ident(m),x)&&m.membership==='unique_direct_storey'&&m.identity_unique===true&&same(m.storey,v.storey));}
   }
   const b=r.view_bindings,p=r.sheet_profile,t=r.native_titleblock;
   need(Array.isArray(b)&&b.length===d.views.length&&unique(b.map(x=>x.view_id))&&unique(b.map(x=>x.palette_role))&&unique(b.map(x=>x.sheet_id.toLowerCase()))&&keys(p,'schema project_code project_title office purpose sheets')&&p.schema==='office-sheet-profile/v1'&&Array.isArray(p.sheets)&&p.sheets.length===b.length&&unique(p.sheets.map(x=>x.sheet_id))&&keys(t,'schema request confirmation_sha256 placement')&&t.schema==='ifc-office-template/v1'&&hex(t.confirmation_sha256)&&t.request?.source_sha256===r.native_template.sha256);
   if(dCombined(r))dCombinedDeclaration(r);
   const aliasByStorey=new Map(),storeyByAlias=new Map(),paperSize={A3:[420,297],A2:[594,420],A1:[841,594]}[r.paper];
   const rect=x=>dTuple(x,4)&&x[0]>=0&&x[1]>=0&&x[0]<x[2]&&x[1]<x[3]&&x[2]<=paperSize[0]&&x[3]<=paperSize[1];
   const vp=t.placement?.viewport_rect_mm,res=t.placement?.reserved_rect_mm;need(t.placement?.confirm_reserved_area===true&&rect(vp)&&rect(res)&&Math.hypot(Math.max(0,vp[0]-res[2],res[0]-vp[2]),Math.max(0,vp[1]-res[3],res[1]-vp[3]))>=1);

   for(const x of b){const v=viewMap.get(x.view_id),m=p.sheets.find(s=>s.sheet_id===x.sheet_id);
    need(keys(x,'view_id palette_role sheet_id context_view_ids')&&v&&typeof x.sheet_id==='string'&&/^[A-Za-z0-9_.-]{1,48}$/.test(x.sheet_id)&&!['.','..'].includes(x.sheet_id)&&['arquitectura','estructura','electricidad','alcantarillado','agua_potable','hvac','residuos','aguas_lluvias','incendios','otra'].includes(x.palette_role)&&m&&keys(m,'level discipline sheet_id title revision date prepared_by')&&m.discipline===x.palette_role&&Array.isArray(x.context_view_ids)&&unique(x.context_view_ids)&&x.context_view_ids.every(k=>k!==x.view_id&&viewMap.has(k)&&same(viewMap.get(k).storey,v.storey)&&Object.is(viewMap.get(k).plane_z,v.plane_z)));
    const sid=v.storey.step_id,label=m.level;need(dString(label)&&label.length<=40&&(!aliasByStorey.has(sid)||aliasByStorey.get(sid)===label)&&(!storeyByAlias.has(label.toLowerCase())||storeyByAlias.get(label.toLowerCase())===sid));aliasByStorey.set(sid,label);storeyByAlias.set(label.toLowerCase(),sid);

   }
   const requestRaw=dParse(parsed.recipe.fields.get('native_titleblock')).fields.get('request'),requestSha=await hash(enc.encode(requestRaw));if(now!==epoch)return;
   selection={f,raw,parsed,pins,r,i,d,members,viewMap,requestSha};
   $('mixed-pins').textContent=[...Object.entries(pins).map(([k,v])=>k+' · '+v.bytes+' bytes · SHA '+v.sha256),r.source.name+' · SHA '+r.source.sha256,r.native_template.name+' · SHA '+r.native_template.sha256].join('\n');
   $('mixed-source-status').textContent='Cinco archivos exactos seleccionados · '+d.views.length+' vistas declaradas. Sin análisis todavía.';buttons();
  }catch(e){if(now===epoch){selection=null;$('mixed-error').textContent=e.message;buttons();}}
 }
 for(const k of Object.keys(files))$('mixed-'+k).addEventListener('change',e=>{files[k]=e.target.files[0]||null;e.target.value='';invalidate();readSelection();});
 $('mixed-confirm').addEventListener('change',buttons);
 async function post(s,p,signal){
  const h={'Authorization':'Bearer '+token,'Content-Type':'application/octet-stream','X-View-Recipe-Length':String(s.raw.recipe.byteLength),'X-View-Inventory-Length':String(s.raw.inventory.byteLength),'X-View-Declaration-Length':String(s.raw.declaration.byteLength)},parts=[s.raw.recipe,s.raw.inventory,s.raw.declaration,s.f.source,s.f.template];
  if(p){h['X-Plan-Length']=String(p.raw.byteLength);h['X-Confirmation-SHA256']=p.report.confirmation_sha256;parts.push(p.raw);}
  const response=await fetch(p?'/mixed-drawing-execute':'/mixed-drawing-plan',{method:'POST',headers:h,body:new Blob(parts,{type:'application/octet-stream'}),signal,cache:'no-store',credentials:'omit',mode:'same-origin',redirect:'error',referrerPolicy:'no-referrer'});
  const raw=await readBounded(response,response.ok?(p?CAP+RECEIPT+4:PLAN):65536,signal);
  if(!response.ok){let detail='Receta nativa no verificable.';try{detail=JSON.parse(decode(raw)).detail||detail;}catch{}throw Error(detail);}return raw;
 }
 const inputMatch=(x,s)=>same(x.source,s.r.source)&&same(x.native_template,s.r.native_template)&&same(x.recipe_raw,s.pins.recipe)&&same(x.inventory_raw,s.pins.inventory)&&same(x.declaration_raw,s.pins.declaration);
 function nativeComponent(layout,s,meta,extent){
  const cfg=s.r,t=cfg.native_titleblock,combined=dCombined(cfg),k='reserved_rect_mm scale schema source_sha256 template_confirmation_sha256 template_geometry_sha256 template_request_sha256 values view_center_m viewport_rect_mm'+(combined?' paper_reserved_rects_mm draft_warning_insert_mm':'');
  const vals=Object.fromEntries(t.request.fields.map(x=>[x.role,x.role==='scale'?'1:'+cfg.scale:combined&&x.role==='paper'?cfg.paper:meta[x.role]]));
  need(keys(layout,k)&&layout.schema===(combined?'office-sheet-placement-combined/v1':'office-sheet-placement/v1')&&layout.source_sha256===cfg.native_template.sha256&&layout.scale===cfg.scale&&layout.template_confirmation_sha256===t.confirmation_sha256&&layout.template_request_sha256===s.requestSha&&hex(layout.template_geometry_sha256)&&same(layout.values,vals)&&same(layout.reserved_rect_mm,t.placement.reserved_rect_mm)&&same(layout.viewport_rect_mm,t.placement.viewport_rect_mm)&&same(layout.view_center_m,[(extent[0]+extent[2])/2,(extent[1]+extent[3])/2]));
  if(combined)need(same(layout.paper_reserved_rects_mm,t.placement.paper_reserved_rects_mm)&&same(layout.draft_warning_insert_mm,t.placement.draft_warning_insert_mm));
 }
 async function validatePlan(raw,s){
  const text=decode(raw),parsed=dParse(text,true),r=parsed.value,c=s.r,ready=r.status===GOOD;
  need(keys(r,'schema status recipe_id recipe_raw source inventory_raw declaration_raw native_template paper scale native_titleblock geometry_proof sheets blockers professional_approval design_inferred alignment_verified drawing_written limitations confirmation_sha256')&&r.schema==='declared-ifc-native-plan/v1'&&r.recipe_id===c.recipe_id&&inputMatch(r,s)&&r.paper===c.paper&&r.scale===c.scale&&same(r.native_titleblock,c.native_titleblock)&&[...FLAGS,'drawing_written'].every(k=>r[k]===false)&&same(r.limitations,LIMITS)&&hex(r.confirmation_sha256)&&await hash(enc.encode(parsed.without('confirmation_sha256')))===r.confirmation_sha256&&[GOOD,'blocked'].includes(r.status));
  const proof=r.geometry_proof,pp=dParse(parsed.fields.get('geometry_proof'),true);
  need(keys(proof,'schema status source source_inventory_raw declaration_raw frame_declaration views worker_scope source_identities_rechecked selection_inferred drawing_written professional_approval alignment_verified limitations proof_sha256')&&proof.schema==='declared-ifc-source-view-proof/v1'&&proof.status==='selected_geometry_evidence_review_required'&&same(proof.source,c.source)&&same(proof.source_inventory_raw,s.pins.inventory)&&same(proof.declaration_raw,s.pins.declaration)&&same(proof.frame_declaration,s.d.frame_declaration)&&proof.source_identities_rechecked===true&&['selection_inferred','drawing_written','professional_approval','alignment_verified'].every(k=>proof[k]===false)&&same(proof.limitations,VIEW_LIMITS)&&hex(proof.proof_sha256)&&await hash(enc.encode(pp.without('proof_sha256')))===proof.proof_sha256&&Array.isArray(proof.views)&&proof.views.length===s.d.views.length);
  const scope=proof.worker_scope;
  need(keys(scope,'whole_source_nonopening_elements whole_source_triangles aggregate_whole_source_segments opening_elements_excluded selected_only_native_extraction')&&scope.whole_source_nonopening_elements===s.members.size&&scope.opening_elements_excluded===s.i.counts.opening_elements_excluded&&dCount(scope.whole_source_triangles)&&scope.whole_source_triangles<=500000&&dCount(scope.aggregate_whole_source_segments)&&scope.aggregate_whole_source_segments<=100000&&scope.selected_only_native_extraction===false);
  const perView=new Map(),blockers=[];let wholeSegments=0;
  for(const [index,q] of proof.views.entries()){
   const v=s.d.views[index],wanted=new Set(v.selected_occurrences.map(x=>x.step_id));
   need(keys(q,'view status counts selected excluded_identity_sha256 worker_view_result_sha256 worker_view_binding_sha256')&&same(q.view,v)&&Array.isArray(q.selected)&&q.selected.length===wanted.size&&unique(q.selected.map(x=>x.step_id))&&hex(q.worker_view_result_sha256)&&hex(q.worker_view_binding_sha256)&&hex(q.excluded_identity_sha256));
   const sourceView=dParse(s.parsed.declaration.viewReports.get(index));const request='{"bottom":'+sourceView.fields.get('band_bottom')+',"mode":'+sourceView.fields.get('mode')+',"top":'+sourceView.fields.get('band_top')+',"z":'+sourceView.fields.get('plane_z')+'}';
   const worker='{"index":'+index+',"request":'+request+',"result_sha256":'+JSON.stringify(q.worker_view_result_sha256)+',"source_sha256":'+JSON.stringify(c.source.sha256)+'}';
   need(await hash(enc.encode(worker))===q.worker_view_binding_sha256);
   let emitted=0,segments=0,coplanar=0;for(const row of q.selected){
    const m=s.members.get(row.step_id);
    const base='step_id guid type containment_relationship result source_sha256 segment_count';
    need(m&&wanted.has(row.step_id)&&same(ident(row),ident(m))&&same(row.containment_relationship,m.containment_relationship)&&row.source_sha256===c.source.sha256);
    if(row.result==='emitted'){need(keys(row,base+' endpoint_multiset_sha256 coplanar_faces_skipped')&&m.representation_declared===true&&step(row.segment_count)&&hex(row.endpoint_multiset_sha256)&&dCount(row.coplanar_faces_skipped)&&row.coplanar_faces_skipped<=scope.whole_source_triangles&&(v.mode==='section'||row.coplanar_faces_skipped===0));emitted++;segments+=row.segment_count;coplanar+=row.coplanar_faces_skipped;}
    else need(row.result==='omitted'&&keys(row,base+' reason')&&row.segment_count===0&&['no_representation','unsupported_geometry','coplanar_or_outside_cut','outside_or_no_section','kernel_no_output'].includes(row.reason)&&(v.mode==='section'||row.reason!=='coplanar_or_outside_cut')&&((row.reason==='no_representation')===(m.representation_declared===false)));
   }
   const excluded=[...s.members.values()].filter(x=>!wanted.has(x.step_id)).sort((a,b)=>a.step_id-b.step_id).map(m=>({...ident(m),reason:m.membership==='unique_direct_storey'?(same(m.storey,v.storey)?'not_explicitly_selected':'other_direct_storey'):m.membership}));
   const count=q.counts,omitted=q.selected.length-emitted;
   need(keys(count,'selected_occurrences emitted_occurrences omitted_occurrences excluded_nonopening_occurrences selected_segments worker_whole_source_segments excluded_by_reason excluded_by_class')&&count.selected_occurrences===wanted.size&&count.emitted_occurrences===emitted&&count.omitted_occurrences===omitted&&count.excluded_nonopening_occurrences===excluded.length&&count.selected_segments===segments&&dCount(count.worker_whole_source_segments)&&count.worker_whole_source_segments>=segments&&same(count.excluded_by_reason,tally(excluded,'reason'))&&same(count.excluded_by_class,tally(excluded,'type'))&&await digest(excluded)===q.excluded_identity_sha256&&q.status===(emitted?(omitted?'some_selected_occurrences_omitted':'each_selected_occurrence_has_segments'):'no_selected_geometry_emitted'));
   need((!count.worker_whole_source_segments||scope.whole_source_triangles>0)&&coplanar<=scope.whole_source_triangles);wholeSegments+=count.worker_whole_source_segments;if(!emitted)blockers.push({view_id:v.view_id,reason:'no_primary_selected_geometry_emitted'});
   perView.set(v.view_id,{count,sha:await hash(enc.encode(pp.viewReports.get(index)))});
  }
  need(wholeSegments===scope.aggregate_whole_source_segments&&same(r.blockers,blockers)&&ready===(blockers.length===0)&&Array.isArray(r.sheets)&&r.sheets.length===(ready?c.view_bindings.length:0));
  const extentByStorey=new Map();
  for(const [j,sh] of r.sheets.entries()){
   const b=c.view_bindings[j],v=s.viewMap.get(b.view_id),profile=c.sheet_profile,meta={...profile.sheets.find(x=>x.sheet_id===b.sheet_id),project_code:profile.project_code,project_title:profile.project_title,office:profile.office,purpose:profile.purpose},ids=[b.view_id,...b.context_view_ids];
   const evidence=ids.map(k=>({view_id:k,palette_role:c.view_bindings.find(b=>b.view_id===k).palette_role,counts:perView.get(k).count,view_proof_sha256:perView.get(k).sha}));
   need(keys(sh,'view_id context_view_ids palette_role sheet_metadata storey primary_view extent_m view_occurrence_evidence segments element_occurrences native_component native_model_sha256 source_tagged_endpoint_sha256 paths')&&sh.view_id===b.view_id&&same(sh.context_view_ids,b.context_view_ids)&&sh.palette_role===b.palette_role&&same(sh.sheet_metadata,meta)&&same(sh.storey,v.storey)&&same(sh.primary_view,v)&&dTuple(sh.extent_m,4)&&sh.extent_m.every(x=>Math.abs(x)<=1e7)&&sh.extent_m[0]<=sh.extent_m[2]&&sh.extent_m[1]<=sh.extent_m[3]&&same(sh.view_occurrence_evidence,evidence)&&sh.segments===ids.reduce((n,x)=>n+perView.get(x).count.selected_segments,0)&&sh.element_occurrences===ids.reduce((n,x)=>n+perView.get(x).count.emitted_occurrences,0)&&step(sh.segments)&&hex(sh.native_model_sha256)&&hex(sh.source_tagged_endpoint_sha256)&&same(sh.paths,['views/'+b.view_id+'/'+b.sheet_id+'.dxf','views/'+b.view_id+'/'+b.sheet_id+'.pdf']));
   need(!extentByStorey.has(v.storey.step_id)||same(extentByStorey.get(v.storey.step_id),sh.extent_m));extentByStorey.set(v.storey.step_id,sh.extent_m);
   nativeComponent(sh.native_component,s,meta,sh.extent_m);const rect=sh.native_component.viewport_rect_mm;need((sh.extent_m[2]-sh.extent_m[0])*1000/c.scale<=rect[2]-rect[0]-1&&(sh.extent_m[3]-sh.extent_m[1])*1000/c.scale<=rect[3]-rect[1]-1);
  }
  need(r.sheets.reduce((n,x)=>n+x.segments,0)<=250000);
  return {raw,text,report:r,sha:await hash(raw)};
 }
 async function validateResult(raw,s,p,current){
  need(raw.byteLength>4);const n=new DataView(raw.buffer,raw.byteOffset,4).getUint32(0);need(n>0&&n<=RECEIPT&&raw.byteLength>4+n&&raw.byteLength-4-n<=CAP);
  const receipt=raw.slice(4,4+n),zip=raw.slice(4+n),parsed=dParse(decode(receipt),true),r=parsed.value,q=p.report;
  need(keys(r,'schema status source native_template recipe_raw inventory_raw declaration_raw plan_raw archive confirmation_sha256 manifest_sha256 geometry_proof_sha256 sheets counts source_tagged_endpoints_rechecked native_artifacts_semantically_rechecked source_plan_reproduced pre_titleblock_source_dxf_hash_reproduced archive_bytes_reproduced professional_approval authorship_authenticated alignment_verified design_inferred legacy_reissue_compatible submission_performed limitations receipt_sha256')&&r.schema==='declared-ifc-native-receipt/v1'&&r.status==='received_documentary_review_required'&&inputMatch(r,s)&&same(r.plan_raw,{bytes:p.raw.byteLength,sha256:p.sha})&&same(r.archive,await bytePin(zip))&&r.confirmation_sha256===q.confirmation_sha256&&r.geometry_proof_sha256===q.geometry_proof.proof_sha256&&hex(r.manifest_sha256)&&hex(r.receipt_sha256)&&await hash(enc.encode(parsed.without('receipt_sha256')))===r.receipt_sha256&&['source_tagged_endpoints_rechecked','native_artifacts_semantically_rechecked','source_plan_reproduced'].every(k=>r[k]===true)&&[...FLAGS,'pre_titleblock_source_dxf_hash_reproduced','archive_bytes_reproduced','authorship_authenticated','legacy_reissue_compatible','submission_performed'].every(k=>r[k]===false)&&same(r.limitations,LIMITS)&&Array.isArray(r.sheets)&&r.sheets.length===q.sheets.length);
  const paths=new Map([['manifest.json',r.manifest_sha256]]);
  for(const [i,a] of r.sheets.entries()){const sh=q.sheets[i],proof=a.native_pdf_emission;
   need(keys(a,'view_id context_view_ids sheet_id source_tagged_endpoint_sha256 segments files native_pdf_emission')&&a.view_id===sh.view_id&&same(a.context_view_ids,sh.context_view_ids)&&a.sheet_id===sh.sheet_metadata.sheet_id&&a.source_tagged_endpoint_sha256===sh.source_tagged_endpoint_sha256&&a.segments===sh.segments&&dKeys(a.files,sh.paths)&&sh.paths.every(k=>hex(a.files[k])&&!paths.has(k))&&keys(proof,'endpoint_multiset_rechecked endpoint_tolerance_pt line_occurrences pixel_visibility_verified schema')&&proof.schema==='native-ifc-pdf-vector-emission/v2'&&proof.endpoint_multiset_rechecked===true&&proof.pixel_visibility_verified===false&&proof.endpoint_tolerance_pt===0.002&&proof.line_occurrences===sh.segments);
   sh.paths.forEach(k=>paths.set(k,a.files[k]));
  }
  need(same(r.counts,{verified_sheets:q.sheets.length,verified_artifacts:q.sheets.length*2,source_tagged_segments:q.sheets.reduce((n,x)=>n+x.segments,0)}));
  const {manifest}=await dReadZipMembers(zip,paths,current,{nativeEnvelope:true}),m=manifest.value;
  need(keys(m,'schema status recipe_raw plan_raw confirmation_sha256 source inventory_raw declaration_raw native_template geometry_proof_sha256 paper scale professional_approval design_inferred alignment_verified legacy_reissue_compatible limitations sheets')&&m.schema==='declared-ifc-native-draft/v1'&&m.status===r.status&&inputMatch(m,s)&&same(m.plan_raw,r.plan_raw)&&m.confirmation_sha256===r.confirmation_sha256&&m.geometry_proof_sha256===r.geometry_proof_sha256&&m.paper===q.paper&&m.scale===q.scale&&[...FLAGS,'legacy_reissue_compatible'].every(k=>m[k]===false)&&same(m.limitations,LIMITS)&&Array.isArray(m.sheets)&&m.sheets.length===q.sheets.length);
  for(const [i,a] of m.sheets.entries()){const sh=q.sheets[i],proof=r.sheets[i],{files,native_titleblock:t,native_pdf_emission,...scope}=a;
   need(same(scope,sh)&&same(files,proof.files)&&same(native_pdf_emission,proof.native_pdf_emission)&&keys(t,'source_dxf_sha256 output_sha256 original_entities_verified viewport_handle native_insert_handle editable_attributes content_signature_component template_confirmation_sha256 limitations')&&hex(t.source_dxf_sha256)&&t.output_sha256===files[sh.paths[0]]&&t.original_entities_verified===sh.segments+3&&t.editable_attributes===s.r.native_titleblock.request.fields.length&&dHandle(t.viewport_handle)&&dHandle(t.native_insert_handle)&&t.viewport_handle.toUpperCase()!==t.native_insert_handle.toUpperCase()&&same(t.content_signature_component,sh.native_component)&&t.template_confirmation_sha256===s.r.native_titleblock.confirmation_sha256&&same(t.limitations,['Validación de coordenadas y relectura, no ajuste preciso de texto, apariencia/CTB, impresión, equivalencia visual con PDF, normativa o aprobación.']));
  }
  need(current());return {receipt,zip,r};
 }
 function show(p,s){
  const r=p.report,ready=r.status===GOOD;$('mixed-plan-section').hidden=false;$('mixed-confirm-label').hidden=!ready;
  $('mixed-plan-status').textContent=ready?'Plan de vistas listo para revisión explícita. No se ha escrito ningún borrador.':'Plan de vistas bloqueado; no se genera paquete parcial.';
  $('mixed-plan-status').className=ready?'':'warning';$('mixed-recipe-json').textContent=decode(s.raw.recipe);$('mixed-declaration-json').textContent=decode(s.raw.declaration);$('mixed-plan-json').textContent=p.text;$('mixed-confirm-hash').textContent='Confirmación exacta SHA-256: '+r.confirmation_sha256;
  const steps=$('mixed-steps');steps.replaceChildren();const line=(text,warn=false)=>{const e=document.createElement('p');e.textContent=text;if(warn)e.className='warning';steps.append(e);};
  for(const v of r.geometry_proof.views){const b=s.r.view_bindings.find(x=>x.view_id===v.view.view_id),c=v.counts;line(v.view.view_id+' · '+v.view.declared_role+' · '+v.view.mode+' · nivel STEP '+v.view.storey.step_id+' / '+v.view.storey.guid+' · '+b.sheet_id+' · contexto '+(b.context_view_ids.join(', ')||'ninguno declarado'));line(c.selected_occurrences+' seleccionados · '+c.emitted_occurrences+' con trazos · '+c.omitted_occurrences+' omitidos · '+c.excluded_nonopening_occurrences+' excluidos · '+c.selected_segments+' trazos',c.omitted_occurrences>0);for(const o of v.selected.filter(x=>x.result==='omitted').slice(0,10))line('Omisión STEP '+o.step_id+' · '+o.type+' · '+o.reason,true);if(c.omitted_occurrences>10)line('Más omisiones en el plan JSON exacto.',true);}
  for(const b of r.blockers)line('Bloqueo '+b.view_id+' · '+b.reason,true);
  line('Una sola fuente IFC, sin inferir clasificación o transformar coordenadas. Las etiquetas de equipos no se generan automáticamente. La revisión técnica y profesional sigue pendiente.',true);buttons();
 }
 async function run(execute){
  if(!access||!selection||busy||otherBusy()||execute&&(!plan||plan.report.status!==GOOD||!$('mixed-confirm').checked))return;
  const s=selection,p=execute?plan:null,v=++epoch,c=new AbortController();abort=c;busy=true;result=null;setBusy(true);$('mixed-result-section').hidden=true;$('mixed-error').textContent='';$('mixed-operation').textContent=execute?'Reproduciendo el plan y verificando borradores de vistas…':'Preparando plan de vistas de sólo lectura…';$('mixed-confirm').checked=false;if(!execute){plan=null;$('mixed-plan-section').hidden=true;}buttons();
  try{const raw=await post(s,p,c.signal);if(v!==epoch)return;if(!execute){const checked=await validatePlan(raw,s);if(v!==epoch)return;plan=checked;show(plan,s);}else{const verified=await validateResult(raw,s,p,()=>v===epoch&&!c.signal.aborted);if(v!==epoch)return;result=verified;$('mixed-result-section').hidden=false;$('mixed-result-summary').textContent=verified.r.counts.verified_sheets+' vistas · '+verified.r.counts.verified_artifacts+' artefactos · '+verified.r.counts.source_tagged_segments+' trazos verificados por el operador.\nZIP SHA-256: '+verified.r.archive.sha256+'\nRecibo SHA-256: '+verified.r.receipt_sha256+'\nRevisión humana pendiente. No reemisión histórica ni aprobación.';}}
  catch(e){if(v===epoch&&!c.signal.aborted)$('mixed-error').textContent=e.message;}finally{if(v===epoch){busy=false;abort=null;setBusy(false);$('mixed-operation').textContent='';buttons();}}
 }
 $('mixed-prepare').addEventListener('click',()=>run(false));$('mixed-execute').addEventListener('click',()=>run(true));
 $('mixed-download-plan').addEventListener('click',()=>download(plan?.raw,'plan-vistas.json','application/json'));$('mixed-download-package').addEventListener('click',()=>download(result?.zip,'borradores-vistas.zip','application/zip'));$('mixed-download-receipt').addEventListener('click',()=>download(result?.receipt,'recibo-vistas.json','application/json'));
 return buttons;
};
