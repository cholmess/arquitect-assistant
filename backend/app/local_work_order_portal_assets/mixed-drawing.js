'use strict';
// Separate typed first-draft format. The browser independently binds source
// declarations, exact raw digests and archive members, never parses CAD.
window.installMixedDrawingPortal=({$,access,token,enc,decode,hash,hex,check,readBounded,download,dParse,dKeys,dEq,dCount,dString,dTuple,dHandle,dCombined,dCombinedDeclaration,dReadZipMembers,dUnit,otherBusy,setBusy,canPrepareCurrentRevision,prepareCurrentRevision})=>{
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
 const TAG_SCHEMA='declared-ifc-literal-tag-labels/v1',TAG_PLAN='declared-ifc-native-literal-tags-plan/v1',TAG_ARCHIVE='declared-ifc-native-literal-tags-draft/v1',TAG_RECEIPT='declared-ifc-native-literal-tags-receipt/v1';
 const TAG_LIMITS=[
  "Only exact existing authored occurrence Tag attributes from the selected original IFC; not names, types, inferred equipment/system identifiers or new labels.",
  "Explicit operator anchor or emitted-bounding-box midpoint plus explicit offset, exact text height, neutral presentation layer. No source coordinate transformation or geometry modification.",
  "Conservative label-label footprint and viewport checks; not a guarantee of no overlap with drawing lines, physical objects, typography/plot equivalence, or label suitability."
 ];
 const isLabelled=r=>Object.hasOwn(r,'literal_tag_labels'),literal=x=>typeof x==='string'&&/^[A-Za-z0-9][A-Za-z0-9_.-]{0,39}(?![\s\S])/.test(x);
 const pair=(x,max)=>dTuple(x,2)&&x.every(n=>Math.abs(n)<=max);
 // Python round(binary64,9), exactly: rational mantissa/exponent and
 // ties-to-even decimal rounding; no tolerance or JS Math.round on x*1e9.
 function nativeRound(x){
  if(x===0)return 0;
  const bits=new DataView(new ArrayBuffer(8));bits.setFloat64(0,Math.abs(x));const raw=bits.getBigUint64(0),exponent=Number((raw>>52n)&2047n),mantissa=(raw&((1n<<52n)-1n))|(exponent?1n<<52n:0n),power=(exponent||1)-1023-52;
  let n=mantissa*1000000000n;
  if(power>=0)n<<=BigInt(power);
  else{const den=1n<<BigInt(-power),q=n/den,r=n%den;n=q+(r*2n>den||r*2n===den&&q%2n===1n?1n:0n);}
  if(n===0n)return 0;
  const a=n.toString().padStart(10,'0');return Number((x<0?'-':'')+a.slice(0,-9)+'.'+a.slice(-9));
 }
 function labelChoices(r,viewMap,parsed){
  const tag=r.literal_tag_labels,byView=new Map(),seen=new Set();
  need(keys(tag,'schema tag_catalog_sha256 labels')&&tag.schema===TAG_SCHEMA&&hex(tag.tag_catalog_sha256)&&Array.isArray(tag.labels)&&tag.labels.length>=1&&tag.labels.length<=100,'Declara entre una y cien etiquetas literales y el catálogo exacto.');
  const tagRaw=dParse(parsed.fields.get('literal_tag_labels'));
  for(const [index,row] of tag.labels.entries()){
   const v=viewMap.get(row.view_id),o=row.occurrence,k=row.view_id+'|'+o?.step_id,p=row.placement;
   need(keys(row,'view_id occurrence tag placement height_m')&&v&&keys(o,'step_id guid type')&&v.selected_occurrences.some(x=>same(x,o))&&literal(row.tag)&&!seen.has(k)&&typeof row.height_m==='number'&&Number.isFinite(row.height_m)&&row.height_m>0&&row.height_m<=1&&(keys(p,'mode anchor_m')&&p.mode==='absolute_xy'&&pair(p.anchor_m,1e7)||keys(p,'mode offset_m')&&p.mode==='bbox_center_offset'&&pair(p.offset_m,5)),'Etiqueta literal requiere ocurrencia primaria seleccionada, Tag admitido y colocación explícita.');
   seen.add(k);const a=byView.get(row.view_id)||[];a.push({row,placementRaw:dParse(tagRaw.labelReports.get(index)).fields.get('placement')});byView.set(row.view_id,a);
  }
  return byView;
 }
 function labelEvidence(e,s){
  need(keys(e,'schema tag_catalog_sha256 authored_register_sha256 global_exact_tag_index_sha256 selected_labels limitations')&&e.schema===TAG_SCHEMA&&e.tag_catalog_sha256===s.r.literal_tag_labels.tag_catalog_sha256&&hex(e.authored_register_sha256)&&hex(e.global_exact_tag_index_sha256)&&e.selected_labels===s.r.literal_tag_labels.labels.length&&same(e.limitations,TAG_LIMITS),'Evidencia de catálogo o cantidad de etiquetas no coincide con la receta explícita.');
 }
 async function sheetLabels(sh,s,proof,rawSheet){
  const wanted=s.tagChoices.get(sh.view_id)||[],actual=sh.literal_tag_labels,component=sh.native_component,extent=sh.extent_m;
  need(Array.isArray(actual)&&actual.length===wanted.length,'Inventario de etiquetas de la vista primaria no coincide.');
  const [x1,y1,x2,y2]=component.viewport_rect_mm,[cx,cy]=component.view_center_m,scale=component.scale,w=(x2-x1)*scale/1000,h=(y2-y1)*scale/1000,vp=[cx-w/2,cy-h/2,cx+w/2,cy+h/2];
  const boxes=[],shown=new Set();
  for(const [index,row] of actual.entries()){
   const {row:choice,placementRaw}=wanted[index],b=row.emitted_bbox_m,a=row.anchor_m,ph=row.height_m;
   need(keys(row,'view_id occurrence tag tag_utf8_sha256 source_sha256 placement emitted_bbox_m anchor_m height_m')&&row.view_id===sh.view_id&&same(row.occurrence,choice.occurrence)&&proof.selected.some(x=>x.result==='emitted'&&same(ident(x),row.occurrence))&&row.tag===choice.tag&&literal(row.tag)&&row.tag_utf8_sha256===await hash(enc.encode(row.tag))&&row.source_sha256===s.r.source.sha256&&same(row.placement,choice.placement)&&dParse(rawSheet.labelReports.get(index)).fields.get('placement')===placementRaw&&dTuple(b,4)&&b.every(x=>Math.abs(x)<=1e7)&&b[0]<=b[2]&&b[1]<=b[3]&&(b[0]<b[2]||b[1]<b[3])&&extent[0]<=b[0]&&extent[1]<=b[1]&&b[2]<=extent[2]&&b[3]<=extent[3]&&pair(a,1e7)&&Object.is(ph,nativeRound(choice.height_m))&&ph*1000/scale>=1.5&&ph*1000/scale<=6,'Etiqueta literal, identidad, huella, caja o altura no coincide con selección exacta.');
   const mid=[(b[0]+b[2])/2,(b[1]+b[3])/2],anchor=choice.placement.mode==='absolute_xy'?choice.placement.anchor_m:mid.map((n,i)=>n+choice.placement.offset_m[i]);
   need(anchor.every((n,i)=>Math.abs(n-mid[i])<=5)&&same(a,anchor.map(nativeRound))&&!shown.has(row.tag.toLowerCase()),'Ancla de etiqueta literal no coincide con colocación declarada.');
   shown.add(row.tag.toLowerCase());const box=[a[0]-.1*ph,a[1]-.5*ph,a[0]+(row.tag.length*1.5+.1)*ph,a[1]+1.5*ph];
   need(vp[0]<=box[0]&&vp[1]<=box[1]&&box[2]<=vp[2]&&box[3]<=vp[3]&&boxes.every(b=>box[2]<b[0]||b[2]<box[0]||box[3]<b[1]||b[3]<box[1]),'Envolvente declarada de etiqueta fuera de viewport o en conflicto.');
   boxes.push(box);
  }
 }
 // Labelled transport sanity: scan generated text DXF ENTITIES group
 // pairs, not a general CAD reader. Independently bind actual modelspace
 // TEXT and its literal source XDATA to the confirmed label rows. Original
 // source, rendered PDF and drawing semantics remain worker-only evidence.
 function labelDxf(bytes,expected){
  const body=new TextDecoder('windows-1252').decode(bytes);
  const fail=v=>need(v,'DXF no conserva inventario literal, coordenadas y XDATA de etiquetas confirmadas.');
  let at=0,section='',awaitSection=false,entity=null,found=new Set(),entitiesSections=0;
  const read=()=>{const end=body.indexOf('\n',at);fail(end>=at);let v=body.slice(at,end);at=end+1;if(v.endsWith('\r'))v=v.slice(0,-1);return v;};
  const number=x=>typeof x==='string'&&/^[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?$/.test(x)&&Number.isFinite(Number(x));
  function finish(){
   if(!entity)return;
   const {kind,groups}=entity,all=k=>groups.filter(x=>x[0]===k).map(x=>x[1]),one=k=>{const a=all(k);fail(a.length===1);return a[0];},optional=(k,v)=>{const a=all(k);fail(a.length<=1);return a.length?a[0]:v;};
   const layer=optional(8,''),paper=optional(67,'0');
   if(layer.toUpperCase()==='IFC_AUTHORED_TAGS'||section==='ENTITIES'&&kind==='TEXT'&&paper==='0'){
    fail(section==='ENTITIES'&&kind==='TEXT'&&paper==='0'&&layer==='IFC_AUTHORED_TAGS');
    const strings=all(1000),step=one(1071),apps=all(1001);
    fail(strings.length===2&&apps.length===1&&apps[0]==='ARQUITECT'&&/^[1-9]\d*$/.test(step));
    const row=expected.find(x=>x.occurrence.guid===strings[1]&&String(x.occurrence.step_id)===step);
    fail(row&&!found.has(step)&&strings[0]===row.source_sha256&&one(1)===row.tag);
    const coords=[one(10),one(20),one(40)];fail(coords.every(number)&&same(coords.map(Number),[...row.anchor_m,row.height_m])&&number(optional(30,'0'))&&Number(optional(30,'0'))===0);
    for(const [k,value] of [[60,0],[70,0],[71,0],[72,0],[73,0],[50,0],[51,0],[41,1],[62,256],[370,-1],[48,1]]){const v=optional(k,String(value));fail(number(v)&&Number(v)===value);}
    fail(optional(7,'Standard').toLowerCase()==='standard'&&optional(6,'BYLAYER').toLowerCase()==='bylayer'&&all(420).length===0&&all(440).length===0);
    found.add(step);
   }
   entity=null;
  }
  while(at<body.length){
   const a=read().trim(),v=read();fail(/^\d{1,4}$/.test(a));const k=Number(a);
   if(awaitSection){fail(k===2);section=v;awaitSection=false;if(section==='ENTITIES')entitiesSections++;continue;}
   if(k===0){
    finish();
    if(v==='SECTION'){fail(!section);awaitSection=true;}
    else if(v==='ENDSEC'){fail(section);section='';}
    else if(section==='ENTITIES'||section==='BLOCKS')entity={kind:v,groups:[]};
   }else if(entity){
    // Ordinary LINE groups are small; retain only fields needed to detect
    // unexpected Tag layer use and literal TEXT. Bound per-entity work.
    if(entity.kind==='TEXT'||[8,67].includes(k)){fail(entity.groups.length<256);entity.groups.push([k,v]);}
   }
  }
  fail(!section&&!awaitSection&&entitiesSections===1&&found.size===expected.length);
 }
 const files={recipe:null,inventory:null,declaration:null,source:null,template:null};let epoch=0,selection=null,plan=null,result=null,busy=false,abort=null,fromComposer=false;
 const inputDownloads={inventory:'inventario-fuente-vistas.json',declaration:'declaracion-vistas.json',recipe:'receta-vistas.json'};
 function currentPlanInputs(){return !!(access&&selection&&plan&&!busy&&!otherBusy()&&plan.report.status===GOOD&&inputMatch(plan.report,selection));}
 function buttons(){const ready=access&&selection&&!busy&&!otherBusy();$('mixed-prepare').disabled=!ready;$('mixed-execute').disabled=!ready||!plan||plan.report.status!==GOOD||!$('mixed-confirm').checked;for(const k of Object.keys(inputDownloads))$('mixed-download-input-'+k).disabled=!currentPlanInputs();$('mixed-prepare-current-revision').disabled=!currentPlanInputs()||!canPrepareCurrentRevision();}
 function invalidate(){epoch++;abort?.abort();abort=null;busy=false;selection=plan=result=null;setBusy(false);$('mixed-plan-section').hidden=true;$('mixed-input-downloads').hidden=true;$('mixed-input-download-pins').textContent='';$('mixed-current-revision-status').textContent='';$('mixed-result-section').hidden=true;$('mixed-confirm').checked=false;$('mixed-source-status').textContent='';$('mixed-error').textContent='';$('mixed-operation').textContent='';$('mixed-pins').textContent='';for(const id of ['mixed-recipe-json','mixed-declaration-json','mixed-plan-json','mixed-confirm-hash','mixed-plan-status'])$(id).textContent='';$('mixed-steps').replaceChildren();buttons();}
 async function validateInventory(parsed,source){
  const i=parsed.value;
   need(keys(i,'schema status source ifc_schema source_step_entities unit_evidence membership_worklist_sha256 storeys nonopening_elements counts geometry_evaluated selection_inferred professional_approval limitations inventory_sha256')&&i.schema==='declared-ifc-source-view-inventory/v1'&&i.status==='explicit_occurrence_choices_required'&&same(i.source,source)&&hex(i.inventory_sha256)&&await hash(enc.encode(parsed.without('inventory_sha256')))===i.inventory_sha256&&['geometry_evaluated','selection_inferred','professional_approval'].every(k=>i[k]===false)&&same(i.limitations,VIEW_LIMITS));
   need(dString(i.ifc_schema)&&stepId(i.source_step_entities)&&hex(i.membership_worklist_sha256)&&dUnit(i.unit_evidence)&&Array.isArray(i.storeys)&&i.storeys.length>=1&&i.storeys.length<=100&&Array.isArray(i.nonopening_elements)&&i.nonopening_elements.length<=3500&&unique(i.nonopening_elements.map(x=>x.step_id))&&unique(i.storeys.map(x=>x.step_id))&&keys(i.counts,'nonopening_elements opening_elements_excluded membership')&&i.counts.nonopening_elements===i.nonopening_elements.length&&dCount(i.counts.opening_elements_excluded)&&same(i.counts.membership,tally(i.nonopening_elements,'membership')));
   const members=new Map(i.nonopening_elements.map(x=>[x.step_id,x])),floors=new Map(i.storeys.map(x=>[x.step_id,x]));
   const allGuids=tally([...i.nonopening_elements,...i.storeys],'guid'),floorGuids=allGuids;
   need(i.storeys.every(x=>!members.has(x.step_id)),'Identidades STEP de nivel y ocurrencia contradictorias.');
   const relationSteps=new Map(),relationGuids=new Map();
   for(const floor of i.storeys){
    need(keys(floor,'step_id guid name placement_origin_m raw_elevation eligible_explicit_direct_storey direct_members')&&stepId(floor.step_id)&&(floor.guid===null||typeof floor.guid==='string')&&(floor.name===null||typeof floor.name==='string')&&(floor.raw_elevation===null||Number.isFinite(floor.raw_elevation))&&(floor.placement_origin_m===null||dTuple(floor.placement_origin_m,3))&&typeof floor.eligible_explicit_direct_storey==='boolean'&&(!floor.eligible_explicit_direct_storey||guid(floor.guid)&&floorGuids[floor.guid]===1&&dTuple(floor.placement_origin_m,3))&&dCount(floor.direct_members)&&floor.direct_members===i.nonopening_elements.filter(x=>x.membership==='unique_direct_storey'&&x.storey?.step_id===floor.step_id).length);
   }
   for(const member of i.nonopening_elements){
    const unresolved=member.membership==='unresolved',direct=member.membership==='unique_direct_storey',room=member.membership==='space_member_not_admitted';
    need((unresolved||direct||room)&&keys(member,'step_id guid type identity_unique representation_declared membership storey'+(unresolved?' reason':' containment_relationship'))&&stepId(member.step_id)&&(member.guid===null||typeof member.guid==='string')&&dString(member.type)&&typeof member.identity_unique==='boolean'&&typeof member.representation_declared==='boolean'&&(!member.identity_unique||guid(member.guid)&&allGuids[member.guid]===1));
    if(unresolved)need(member.storey===null&&dString(member.reason));
    else {const floor=floors.get(member.storey?.step_id),rel=member.containment_relationship;need(member.identity_unique&&floor&&same(member.storey,{step_id:floor.step_id,guid:floor.guid})&&keys(rel,'step_id guid type')&&stepId(rel.step_id)&&guid(rel.guid)&&rel.type==='IfcRelContainedInSpatialStructure');
     const link={guid:rel.guid,membership:member.membership,storey:member.storey};
     need(!members.has(rel.step_id)&&!floors.has(rel.step_id)&&!allGuids[rel.guid]&&(!relationSteps.has(rel.step_id)||same(relationSteps.get(rel.step_id),link))&&(!relationGuids.has(rel.guid)||relationGuids.get(rel.guid)===rel.step_id),'Identidades de relación espacial contradictorias.');
     relationSteps.set(rel.step_id,link);relationGuids.set(rel.guid,rel.step_id);
    }
   }

  return {i,members,floors};
 }
 async function readSelection(){
  const now=epoch,f={...files};if(!access||Object.values(f).some(x=>!x))return;
  try{
   const limits={recipe:512*1024,inventory:2*M,declaration:512*1024};for(const [k,n] of Object.entries(limits))need(f[k].size>0&&f[k].size<=n,'Declaración JSON fuera de límites.');
   need(f.source.size>0&&f.source.size<=16*M&&f.template.size>0&&f.template.size<=15*M&&f.source.size+f.template.size<=CAP,'Originales IFC/DXF superan 32 MiB o están vacíos.');
   const raw={},parsed={},pins={};for(const k of Object.keys(limits)){raw[k]=await f[k].arrayBuffer();need(raw[k].byteLength===f[k].size);parsed[k]=dParse(decode(raw[k]),k==='inventory');pins[k]=await bytePin(raw[k]);if(now!==epoch)return;}
   const r=parsed.recipe.value,i=parsed.inventory.value,d=parsed.declaration.value;
   need(keys(r,'schema recipe_id source inventory_raw declaration_raw native_template paper scale native_titleblock sheet_profile view_bindings'+(isLabelled(r)?' literal_tag_labels':''))&&r.schema==='declared-ifc-native-recipe/v1'&&safeName(r.recipe_id)&&pin(r.source,'.ifc')&&pin(r.native_template,'.dxf')&&r.source.name===f.source.name&&r.native_template.name===f.template.name&&r.source.bytes===f.source.size&&r.native_template.bytes===f.template.size&&r.source.sha256!==r.native_template.sha256&&same(r.inventory_raw,pins.inventory)&&same(r.declaration_raw,pins.declaration)&&['A3','A2','A1'].includes(r.paper)&&[20,25,50,75,100,150,200,250,500].includes(r.scale));
   for(const [k,p] of [['source',r.source],['template',r.native_template]]){const b=await f[k].arrayBuffer();need(b.byteLength===p.bytes&&await hash(b)===p.sha256,'Original IFC/DXF exacto no coincide con SHA declarado.');if(now!==epoch)return;}
   const {members,floors}=await validateInventory(parsed.inventory,r.source);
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
    need(keys(x,'view_id palette_role sheet_id context_view_ids')&&v&&typeof x.sheet_id==='string'&&/^[A-Za-z0-9_.-]{1,48}$/.test(x.sheet_id)&&!['.','..'].includes(x.sheet_id)&&['arquitectura','estructura','electricidad','alcantarillado','agua_potable','hvac','calefaccion','ventilacion','gas','telecomunicaciones','residuos','aguas_lluvias','incendios','otra'].includes(x.palette_role)&&m&&keys(m,'level discipline sheet_id title revision date prepared_by')&&m.discipline===x.palette_role&&Array.isArray(x.context_view_ids)&&unique(x.context_view_ids)&&x.context_view_ids.every(k=>k!==x.view_id&&viewMap.has(k)&&same(viewMap.get(k).storey,v.storey)&&Object.is(viewMap.get(k).plane_z,v.plane_z)));
    const sid=v.storey.step_id,label=m.level;need(dString(label)&&label.length<=40&&(!aliasByStorey.has(sid)||aliasByStorey.get(sid)===label)&&(!storeyByAlias.has(label.toLowerCase())||storeyByAlias.get(label.toLowerCase())===sid));aliasByStorey.set(sid,label);storeyByAlias.set(label.toLowerCase(),sid);

   }
   const tagChoices=isLabelled(r)?labelChoices(r,viewMap,parsed.recipe):null;
   const requestRaw=dParse(parsed.recipe.fields.get('native_titleblock')).fields.get('request'),requestSha=await hash(enc.encode(requestRaw));if(now!==epoch)return;
   selection={f,raw,parsed,pins,r,i,d,members,viewMap,requestSha,tagChoices};
   $('mixed-pins').textContent=[...Object.entries(pins).map(([k,v])=>k+' · '+v.bytes+' bytes · SHA '+v.sha256),r.source.name+' · SHA '+r.source.sha256,r.native_template.name+' · SHA '+r.native_template.sha256].join('\n');
   $('mixed-source-status').textContent='Cinco archivos exactos seleccionados · '+d.views.length+' vistas declaradas. Sin análisis todavía.';buttons();
  }catch(e){if(now===epoch){selection=null;$('mixed-error').textContent=e.message;buttons();}}
 }
 for(const k of Object.keys(files))$('mixed-'+k).addEventListener('change',e=>{
  const next=e.target.files[0]||null;
  // A single manual replacement cannot silently detach the remaining
  // composer-derived files. Start a fresh explicit five-file selection.
  if(fromComposer){for(const key of Object.keys(files)){files[key]=null;$('mixed-'+key).value='';}}
  fromComposer=false;files[k]=next;e.target.value='';invalidate();readSelection();
 });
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
  const text=decode(raw),parsed=dParse(text,true),r=parsed.value,c=s.r,ready=r.status===GOOD,labelled=isLabelled(c);
  need(keys(r,'schema status recipe_id recipe_raw source inventory_raw declaration_raw native_template paper scale native_titleblock geometry_proof sheets blockers professional_approval design_inferred alignment_verified drawing_written limitations confirmation_sha256'+(labelled?' literal_tag_label_evidence':''))&&r.schema===(labelled?TAG_PLAN:'declared-ifc-native-plan/v1')&&r.recipe_id===c.recipe_id&&inputMatch(r,s)&&r.paper===c.paper&&r.scale===c.scale&&same(r.native_titleblock,c.native_titleblock)&&[...FLAGS,'drawing_written'].every(k=>r[k]===false)&&same(r.limitations,LIMITS)&&hex(r.confirmation_sha256)&&await hash(enc.encode(parsed.without('confirmation_sha256')))===r.confirmation_sha256&&[GOOD,'blocked'].includes(r.status));
  if(labelled)labelEvidence(r.literal_tag_label_evidence,s);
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
   need(keys(sh,'view_id context_view_ids palette_role sheet_metadata storey primary_view extent_m view_occurrence_evidence segments element_occurrences native_component native_model_sha256 source_tagged_endpoint_sha256 paths'+(labelled?' literal_tag_labels':''))&&sh.view_id===b.view_id&&same(sh.context_view_ids,b.context_view_ids)&&sh.palette_role===b.palette_role&&same(sh.sheet_metadata,meta)&&same(sh.storey,v.storey)&&same(sh.primary_view,v)&&dTuple(sh.extent_m,4)&&sh.extent_m.every(x=>Math.abs(x)<=1e7)&&sh.extent_m[0]<=sh.extent_m[2]&&sh.extent_m[1]<=sh.extent_m[3]&&same(sh.view_occurrence_evidence,evidence)&&sh.segments===ids.reduce((n,x)=>n+perView.get(x).count.selected_segments,0)&&sh.element_occurrences===ids.reduce((n,x)=>n+perView.get(x).count.emitted_occurrences,0)&&step(sh.segments)&&hex(sh.native_model_sha256)&&hex(sh.source_tagged_endpoint_sha256)&&same(sh.paths,['views/'+b.view_id+'/'+b.sheet_id+'.dxf','views/'+b.view_id+'/'+b.sheet_id+'.pdf']));
   need(!extentByStorey.has(v.storey.step_id)||same(extentByStorey.get(v.storey.step_id),sh.extent_m));extentByStorey.set(v.storey.step_id,sh.extent_m);
   nativeComponent(sh.native_component,s,meta,sh.extent_m);const rect=sh.native_component.viewport_rect_mm;need((sh.extent_m[2]-sh.extent_m[0])*1000/c.scale<=rect[2]-rect[0]-1&&(sh.extent_m[3]-sh.extent_m[1])*1000/c.scale<=rect[3]-rect[1]-1);
   if(labelled)await sheetLabels(sh,s,proof.views.find(x=>x.view.view_id===sh.view_id),dParse(parsed.sheetReports.get(j)));
  }
  need(r.sheets.reduce((n,x)=>n+x.segments,0)<=250000);
  if(labelled&&ready)need(r.sheets.reduce((n,x)=>n+x.literal_tag_labels.length,0)===r.literal_tag_label_evidence.selected_labels);
  return {raw,text,report:r,parsed,sha:await hash(raw)};
 }
 async function validateResult(raw,s,p,current){
  need(raw.byteLength>4);const n=new DataView(raw.buffer,raw.byteOffset,4).getUint32(0);need(n>0&&n<=RECEIPT&&raw.byteLength>4+n&&raw.byteLength-4-n<=CAP);
  const receipt=raw.slice(4,4+n),zip=raw.slice(4+n),parsed=dParse(decode(receipt),true),r=parsed.value,q=p.report,labelled=isLabelled(s.r);
  need(keys(r,'schema status source native_template recipe_raw inventory_raw declaration_raw plan_raw archive confirmation_sha256 manifest_sha256 geometry_proof_sha256 sheets counts source_tagged_endpoints_rechecked native_artifacts_semantically_rechecked source_plan_reproduced pre_titleblock_source_dxf_hash_reproduced archive_bytes_reproduced professional_approval authorship_authenticated alignment_verified design_inferred legacy_reissue_compatible submission_performed limitations receipt_sha256'+(labelled?' literal_tag_label_evidence literal_tags_rechecked':''))&&r.schema===(labelled?TAG_RECEIPT:'declared-ifc-native-receipt/v1')&&r.status==='received_documentary_review_required'&&inputMatch(r,s)&&same(r.plan_raw,{bytes:p.raw.byteLength,sha256:p.sha})&&same(r.archive,await bytePin(zip))&&r.confirmation_sha256===q.confirmation_sha256&&r.geometry_proof_sha256===q.geometry_proof.proof_sha256&&hex(r.manifest_sha256)&&hex(r.receipt_sha256)&&await hash(enc.encode(parsed.without('receipt_sha256')))===r.receipt_sha256&&['source_tagged_endpoints_rechecked','native_artifacts_semantically_rechecked','source_plan_reproduced'].every(k=>r[k]===true)&&[...FLAGS,'pre_titleblock_source_dxf_hash_reproduced','archive_bytes_reproduced','authorship_authenticated','legacy_reissue_compatible','submission_performed'].every(k=>r[k]===false)&&same(r.limitations,LIMITS)&&Array.isArray(r.sheets)&&r.sheets.length===q.sheets.length);
  if(labelled)need(r.literal_tags_rechecked===true&&same(r.literal_tag_label_evidence,q.literal_tag_label_evidence)&&parsed.fields.get('literal_tag_label_evidence')===p.parsed.fields.get('literal_tag_label_evidence'));
  const paths=new Map([['manifest.json',r.manifest_sha256]]);
  for(const [i,a] of r.sheets.entries()){const sh=q.sheets[i],proof=a.native_pdf_emission;
   need(keys(a,'view_id context_view_ids sheet_id source_tagged_endpoint_sha256 segments files native_pdf_emission'+(labelled?' literal_tag_labels':''))&&a.view_id===sh.view_id&&same(a.context_view_ids,sh.context_view_ids)&&a.sheet_id===sh.sheet_metadata.sheet_id&&a.source_tagged_endpoint_sha256===sh.source_tagged_endpoint_sha256&&a.segments===sh.segments&&dKeys(a.files,sh.paths)&&sh.paths.every(k=>hex(a.files[k])&&!paths.has(k))&&keys(proof,'endpoint_multiset_rechecked endpoint_tolerance_pt line_occurrences pixel_visibility_verified schema')&&proof.schema==='native-ifc-pdf-vector-emission/v2'&&proof.endpoint_multiset_rechecked===true&&proof.pixel_visibility_verified===false&&proof.endpoint_tolerance_pt===0.002&&proof.line_occurrences===sh.segments);
   if(labelled)need(same(a.literal_tag_labels,sh.literal_tag_labels)&&dParse(parsed.sheetReports.get(i)).fields.get('literal_tag_labels')===dParse(p.parsed.sheetReports.get(i)).fields.get('literal_tag_labels'));
   sh.paths.forEach(k=>paths.set(k,a.files[k]));
  }
  need(same(r.counts,{verified_sheets:q.sheets.length,verified_artifacts:q.sheets.length*2,source_tagged_segments:q.sheets.reduce((n,x)=>n+x.segments,0),...(labelled?{verified_literal_tag_labels:q.literal_tag_label_evidence.selected_labels}:{})}));
  const labelByDxf=labelled?new Map(q.sheets.map(sh=>[sh.paths[0],sh.literal_tag_labels])):null;
  const {manifest}=await dReadZipMembers(zip,paths,current,{nativeEnvelope:true,inspectMember:labelled?(name,bytes)=>{if(labelByDxf.has(name))labelDxf(bytes,labelByDxf.get(name));}:null}),m=manifest.value;
  need(keys(m,'schema status recipe_raw plan_raw confirmation_sha256 source inventory_raw declaration_raw native_template geometry_proof_sha256 paper scale professional_approval design_inferred alignment_verified legacy_reissue_compatible limitations sheets'+(labelled?' literal_tag_label_evidence':''))&&m.schema===(labelled?TAG_ARCHIVE:'declared-ifc-native-draft/v1')&&m.status===r.status&&inputMatch(m,s)&&same(m.plan_raw,r.plan_raw)&&m.confirmation_sha256===r.confirmation_sha256&&m.geometry_proof_sha256===r.geometry_proof_sha256&&m.paper===q.paper&&m.scale===q.scale&&[...FLAGS,'legacy_reissue_compatible'].every(k=>m[k]===false)&&same(m.limitations,LIMITS)&&Array.isArray(m.sheets)&&m.sheets.length===q.sheets.length);
  if(labelled)need(same(m.literal_tag_label_evidence,q.literal_tag_label_evidence)&&manifest.fields.get('literal_tag_label_evidence')===p.parsed.fields.get('literal_tag_label_evidence'));
  for(const [i,a] of m.sheets.entries()){const sh=q.sheets[i],proof=r.sheets[i],{files,native_titleblock:t,native_pdf_emission,...scope}=a;
   need(same(scope,sh)&&same(files,proof.files)&&same(native_pdf_emission,proof.native_pdf_emission)&&keys(t,'source_dxf_sha256 output_sha256 original_entities_verified viewport_handle native_insert_handle editable_attributes content_signature_component template_confirmation_sha256 limitations')&&hex(t.source_dxf_sha256)&&t.output_sha256===files[sh.paths[0]]&&t.original_entities_verified===sh.segments+3+(labelled?sh.literal_tag_labels.length:0)&&t.editable_attributes===s.r.native_titleblock.request.fields.length&&dHandle(t.viewport_handle)&&dHandle(t.native_insert_handle)&&t.viewport_handle.toUpperCase()!==t.native_insert_handle.toUpperCase()&&same(t.content_signature_component,sh.native_component)&&t.template_confirmation_sha256===s.r.native_titleblock.confirmation_sha256&&same(t.limitations,['Validación de coordenadas y relectura, no ajuste preciso de texto, apariencia/CTB, impresión, equivalencia visual con PDF, normativa o aprobación.']));
   if(labelled)need(dParse(manifest.sheetReports.get(i)).fields.get('literal_tag_labels')===dParse(p.parsed.sheetReports.get(i)).fields.get('literal_tag_labels'));
  }
  need(current());return {receipt,zip,r};
 }
 function show(p,s){
  const r=p.report,ready=r.status===GOOD;$('mixed-plan-section').hidden=false;$('mixed-confirm-label').hidden=!ready;
  $('mixed-input-downloads').hidden=!ready;
  $('mixed-input-download-pins').textContent=ready?Object.keys(inputDownloads).map(k=>inputDownloads[k]+' · '+s.pins[k].bytes+' bytes · SHA-256 '+s.pins[k].sha256).join('\n'):'';
  $('mixed-plan-status').textContent=ready?'Plan de vistas listo para revisión explícita. No se ha escrito ningún borrador.':'Plan de vistas bloqueado; no se genera paquete parcial.';
  $('mixed-plan-status').className=ready?'':'warning';$('mixed-recipe-json').textContent=decode(s.raw.recipe);$('mixed-declaration-json').textContent=decode(s.raw.declaration);$('mixed-plan-json').textContent=p.text;$('mixed-confirm-hash').textContent='Confirmación exacta SHA-256: '+r.confirmation_sha256;
  const steps=$('mixed-steps');steps.replaceChildren();const line=(text,warn=false)=>{const e=document.createElement('p');e.textContent=text;if(warn)e.className='warning';steps.append(e);};
  for(const v of r.geometry_proof.views){const b=s.r.view_bindings.find(x=>x.view_id===v.view.view_id),c=v.counts;line(v.view.view_id+' · '+v.view.declared_role+' · '+v.view.mode+' · nivel STEP '+v.view.storey.step_id+' / '+v.view.storey.guid+' · '+b.sheet_id+' · contexto '+(b.context_view_ids.join(', ')||'ninguno declarado'));line(c.selected_occurrences+' seleccionados · '+c.emitted_occurrences+' con trazos · '+c.omitted_occurrences+' omitidos · '+c.excluded_nonopening_occurrences+' excluidos · '+c.selected_segments+' trazos',c.omitted_occurrences>0);for(const o of v.selected.filter(x=>x.result==='omitted').slice(0,10))line('Omisión STEP '+o.step_id+' · '+o.type+' · '+o.reason,true);if(c.omitted_occurrences>10)line('Más omisiones en el plan JSON exacto.',true);}
  if(isLabelled(s.r)){
   const n=r.literal_tag_label_evidence.selected_labels;
   line(n+' etiqueta'+(n===1?' literal declarada':'s literales declaradas')+' · catálogo SHA '+r.literal_tag_label_evidence.tag_catalog_sha256+'. El operador relee el Tag del IFC; el navegador no interpreta geometría ni verifica visibilidad.',true);
   for(const sh of r.sheets)for(const a of sh.literal_tag_labels)line(sh.sheet_metadata.sheet_id+' / '+sh.view_id+' · Tag '+a.tag+' · STEP '+a.occurrence.step_id+' · ancla '+a.anchor_m.join(', ')+' m · altura '+a.height_m+' m · '+(a.placement.mode==='absolute_xy'?'posición absoluta explícita':'centro de caja emitida + desplazamiento explícito '+a.placement.offset_m.join(', ')+' m'));
   if(!ready)line('Etiquetas declaradas sin borrador: el plan completo permanece bloqueado.',true);
  }
  for(const b of r.blockers)line('Bloqueo '+b.view_id+' · '+b.reason,true);
  line('Una sola fuente IFC, sin inferir clasificación o transformar coordenadas. Las etiquetas de equipos no se generan automáticamente. La revisión técnica y profesional sigue pendiente.',true);buttons();
 }
 async function run(execute){
  if(!access||!selection||busy||otherBusy()||execute&&(!plan||plan.report.status!==GOOD||!$('mixed-confirm').checked))return;
  const s=selection,p=execute?plan:null,v=++epoch,c=new AbortController();abort=c;busy=true;result=null;setBusy(true);$('mixed-result-section').hidden=true;$('mixed-error').textContent='';$('mixed-operation').textContent=execute?'Reproduciendo el plan y verificando borradores de vistas…':'Preparando plan de vistas de sólo lectura…';$('mixed-confirm').checked=false;if(!execute){plan=null;$('mixed-plan-section').hidden=true;}buttons();
  try{const raw=await post(s,p,c.signal);if(v!==epoch)return;if(!execute){const checked=await validatePlan(raw,s);if(v!==epoch)return;plan=checked;show(plan,s);}else{const verified=await validateResult(raw,s,p,()=>v===epoch&&!c.signal.aborted);if(v!==epoch)return;result=verified;$('mixed-result-section').hidden=false;$('mixed-result-summary').textContent=verified.r.counts.verified_sheets+' vistas · '+verified.r.counts.verified_artifacts+' artefactos · '+verified.r.counts.source_tagged_segments+' trazos verificados por el operador.'+(isLabelled(s.r)?' · '+verified.r.counts.verified_literal_tag_labels+' etiqueta'+(verified.r.counts.verified_literal_tag_labels===1?' literal':'s literales')+' releída por el operador.':'')+'\nZIP SHA-256: '+verified.r.archive.sha256+'\nRecibo SHA-256: '+verified.r.receipt_sha256+'\nRevisión humana pendiente. No reemisión histórica ni aprobación.';}}
  catch(e){if(v===epoch&&!c.signal.aborted)$('mixed-error').textContent=e.message;}finally{if(v===epoch){busy=false;abort=null;setBusy(false);$('mixed-operation').textContent='';buttons();}}
 }
 $('mixed-prepare').addEventListener('click',()=>run(false));$('mixed-execute').addEventListener('click',()=>run(true));
 for(const [key,name] of Object.entries(inputDownloads))$('mixed-download-input-'+key).addEventListener('click',()=>{
  // The exact same in-memory bytes were submitted and bound by the verified
  // plan. No serialization, source reread, candidate reassembly or network.
  if(currentPlanInputs())download(selection.raw[key],name,'application/json');
 });
 $('mixed-prepare-current-revision').addEventListener('click',()=>{
  if(!currentPlanInputs()||!canPrepareCurrentRevision())return;
  const s=selection,p=plan,v=epoch,current=()=>access&&selection===s&&plan===p&&epoch===v&&!busy;
  // Reuse the two already authorized File objects. The only new Files
  // are the four exact JSON byte streams already held by the ready plan.
  const selected={source:s.f.source,template:s.f.template,plan:new File([p.raw],'plan-vistas.json',{type:'application/json'})};
  const pins={source:s.r.source,template:s.r.native_template,plan:{name:selected.plan.name,bytes:p.raw.byteLength,sha256:p.sha}};
  for(const key of Object.keys(inputDownloads)){selected[key]=new File([s.raw[key]],s.f[key].name,{type:'application/json'});pins[key]={name:selected[key].name,...s.pins[key]};}
  if(!current()||!prepareCurrentRevision({files:selected,pins,current}))return;
  $('mixed-current-revision-status').textContent='Lote vigente preparado en memoria para revisión explícita. No se aplicó, no se comparó ni se confirmó relación con el proyecto.';
 });
 $('mixed-download-plan').addEventListener('click',()=>download(plan?.raw,'plan-vistas.json','application/json'));$('mixed-download-package').addEventListener('click',()=>download(result?.zip,'borradores-vistas.zip','application/zip'));$('mixed-download-receipt').addEventListener('click',()=>download(result?.receipt,'recibo-vistas.json','application/json'));
 buttons.validateInventory=(raw,source)=>validateInventory(dParse(decode(raw),true),source);
 buttons.useCandidate=(candidate,originals)=>{
  fromComposer=true;
  files.recipe=new File([candidate.recipe],'receta-vistas-compuesta.json',{type:'application/json'});
  files.inventory=new File([candidate.source_inventory],'inventario-vistas-compuesto.json',{type:'application/json'});
  files.declaration=new File([candidate.view_declaration],'vistas-compuestas.json',{type:'application/json'});
  files.source=originals[0];files.template=originals[1];invalidate();$('mixed-panel').open=true;readSelection();
 };
 buttons.invalidateHandoff=()=>{if(fromComposer){fromComposer=false;for(const k of Object.keys(files)){files[k]=null;$('mixed-'+k).value='';}invalidate();}};
 return buttons;
};
