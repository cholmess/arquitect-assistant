import './ReleaseClosure.css';
import {hasUnsubmittedClosureDraft,useUnsubmittedClosureGuard} from './closureDraftGuard';
import {verifyGeneratedClosure} from './closureArchiveSource';
import {closureConfigBytes,downloadConfig} from './agentConfigExport';
import React, { useEffect, useMemo, useRef, useState } from 'react';
import {Link} from 'react-router-dom';
import {readFile,sha256Bytes} from './dossierModel';
import OfficeMappingProfile from './OfficeMappingProfile';
import ExactMappingCandidates from './ExactMappingCandidates';
import RoleTargetPreflight from './RoleTargetPreflight';
import DecisionSourceBinding from './DecisionSourceBinding';
import NativeMappingGuide,{RoleAliases,ObservedField,parseAliasesText} from './NativeMappingGuide';
import {parseReleaseJSON} from './releaseConfigJSON';
import ResidualLiteralWarnings,{parseAdvisoryPreview} from './ResidualLiteralWarnings';
import {ReleaseSessionBanner,useReleaseSession} from './ReleaseSession';
import {
  Accordion, AccordionDetails, AccordionSummary, Alert, Box, Button, Checkbox,
  Dialog, DialogContent, DialogTitle, DialogActions, FormControlLabel, LinearProgress, MenuItem, Paper, Stack, TextField,
  Typography
} from '@mui/material';

const ROLES = {
  schedule: 'Cuadro de equipos / artefactos',
  boq: 'Presupuesto / cubicación',
  spec_register: 'Registro de especificaciones',
  native_dxf: 'Atributos de equipo DXF'
};
const STATUS = {
  proposed: 'Actualizar', already_current: 'Ya coincide',
  missing_artifact: 'Falta archivo requerido', invalid_artifact: 'Archivo inválido',
  missing_field_mapping: 'Falta mapeo del campo', alias_collision: 'Alias en conflicto',
  alias_and_original_present: 'ID y alias simultáneos', missing_id: 'ID ausente',
  duplicate_id: 'ID duplicado', unit_mismatch: 'Unidad inconsistente',
  conflicting_value: 'Valor distinto al autorizado', invalid_csv_or_schema: 'CSV o esquema inválido',
  duplicate_target_cell: 'Celda de destino duplicada',
  invalid_xlsx_or_schema: 'XLSX o esquema inválido',
  xlsx_formula_workbook_read_only: 'Libro XLSX sólo lectura',
  xlsx_read_only_instruction: 'Instrucción manual; no se modifica automáticamente',
  xlsx_ambiguous_target_cell: 'Celda XLSX no verificable',
  xlsx_ambiguous_unit_cell: 'Unidad XLSX no verificable',
  identical_source_artifacts: 'Fuentes idénticas',
  invalid_docx_or_schema: 'DOCX o tabla inválida',
  docx_document_read_only: 'Documento Word sólo lectura',
  docx_read_only_instruction: 'Instrucción manual; no se modifica automáticamente',
  docx_ambiguous_target_cell: 'Celda de EETT no verificable',
  docx_ambiguous_unit_cell: 'Unidad de EETT no verificable',
  invalid_dxf_or_schema: 'DXF o esquema inválido',
  dxf_unsupported_attribute: 'ATTRIB no verificable',
  dxf_read_only_instruction: 'Valor DXF no literal; no se modifica'
};
// Exact backend TOKEN grammar: never normalise, slugify or infer a field.
export const validCanonicalToken = value => typeof value==='string'&&value.trim()===value&&/^[A-Za-z0-9][A-Za-z0-9_.:/-]{0,127}$/.test(value);
const tokenHint='1–128 caracteres: letras sin tildes, números y . _ : / -; empieza con letra o número.';
// Match the backend safe_text contract, without normalizing transmitted data.
// Python counts Unicode code points, not JS UTF-16 code units.
export const validClosureLiteral=value=>{
  if(typeof value!=='string'||!value||Array.from(value).length>256||value.trim()!==value||/[\p{Cc}\p{Cf}\p{Cs}]/u.test(value))return false;
  const first=value.normalize('NFKC').replace(/^[\p{White_Space}\p{Cc}\p{Cf}]+/u,'');
  return !/^[=+@-]/.test(first)||/^-?\p{Nd}+(?:[.,]\p{Nd}+)?$/u.test(value);
};
const literalHint='Texto literal de 1–256 caracteres, sin espacios extremos, controles ni fórmula; los números negativos son válidos.';
const exactFields=(obj,keys)=>obj&&typeof obj==='object'&&!Array.isArray(obj)&&Object.keys(obj).length===keys.length&&keys.every(k=>Object.hasOwn(obj,k));
const contractKeys=['approved','approved_by','approval_ref','changes'];
const changeKeys=['id','field','old','new','unit','required_roles'];
const distinctChanges=changes=>new Set(changes.map(c=>JSON.stringify([c.id,c.field]))).size===changes.length;
const validRoles=roles=>Array.isArray(roles)&&roles.length>0&&roles.every(r=>typeof r==='string'&&Object.hasOwn(ROLES,r))&&new Set(roles).size===roles.length;
const emptyChange = () => ({ id: '', field: '', old: '', new: '', unit: '', required_roles: ['schedule', 'boq', 'spec_register'] });
const emptyArtifact = () => ({ file: null, expectedName: '', id_column: '', delimiter: ',', worksheet: '', layout:'', block:'', id_tag:'', table_index: 1, header_row: 1, aliasesText: '{}', fields: {} });
const blankBinding = role => role==='native_dxf'?({attribute_tag:'',fixed_unit:''}):({ value_column: '', fixed_unit: '' });
const emptyArtifacts = () => Object.fromEntries(Object.keys(ROLES).map(role => [role, emptyArtifact()]));

// Contract units are declarations, never inferred from file contents. An
// absent default binding is fixed-unit mode; existing column/tag or nonempty
// fixed values are never eligible, including intentionally entered whitespace.
export function commonUnitCandidates(changes, artifacts) {
  return [...new Set(changes.map(ch=>ch.field).filter(validCanonicalToken))].flatMap(field=>{
    const rows=changes.filter(ch=>ch.field===field), units=[...new Set(rows.map(ch=>ch.unit))];
    if(units.length!==1||!validClosureLiteral(units[0]))return [];
    const roles=Object.keys(ROLES).filter(role=>{
      if(!artifacts[role]?.file||!rows.some(ch=>ch.required_roles.includes(role)))return false;
      const b=artifacts[role].fields[field]??blankBinding(role);
      return !Object.hasOwn(b,'unit_column')&&!Object.hasOwn(b,'unit_tag')&&b.fixed_unit==='';
    });
    return roles.length?[{field,unit:units[0],roles}]:[];
  });
}


const example = {
  contract: {
    approved: true, approved_by: 'Profesional DEMO', approval_ref: 'DEMO-CO-42',
    changes: [{ id: 'FX-01', field: 'modelo', old: 'MX-100', new: 'MX-200', unit: 'texto',
      required_roles: ['schedule', 'boq', 'spec_register'] }]
  },
  mappings: {
    'demo-cuadro.csv': { role: 'schedule', delimiter: ',', id_column: 'Codigo', aliases: {},
      fields: { modelo: { value_column: 'Modelo', fixed_unit: 'texto' } } },
    'demo-presupuesto.csv': { role: 'boq', delimiter: ';', id_column: 'Item', aliases: { 'FX-01': 'P-01' },
      fields: { modelo: { value_column: 'Descripcion', unit_column: 'Unidad' } } },
    'demo-especificaciones.csv': { role: 'spec_register', delimiter: ',', id_column: 'ID', aliases: {},
      fields: { modelo: { value_column: 'Modelo', unit_column: 'Unidad' } } }
  }
};
const demoCSV = {
  'demo-cuadro.csv': 'Codigo,Modelo,Nota\r\nFX-01,MX-100,Conservar nota\r\nFX-02,MX-100,Sin cambio\r\n',
  'demo-presupuesto.csv': 'Item;Descripcion;Unidad;Cantidad\nP-01;MX-100;texto;2\nP-02;MX-100;texto;1\n',
  'demo-especificaciones.csv': 'ID,Modelo,Unidad\nFX-01,MX-200,texto\n'
};
const exampleJSON = JSON.stringify(example, null, 2);
const isXlsx = a => /\.xlsx$/i.test(a.file?.name || a.expectedName || '');
const isDocx = a => /\.docx$/i.test(a.file?.name || a.expectedName || '');
const OFFICE_DEMO_PATH = '/examples/release-office-demo/';

function hashLabel(label, value) {
  return <Typography variant="caption" color="text.secondary" sx={{ overflowWrap: 'anywhere' }}>{label}: {value || '—'}</Typography>;
}
function validContract(c) {
  return exactFields(c,contractKeys)&&c.approved===true&&validClosureLiteral(c.approved_by)&&validClosureLiteral(c.approval_ref)&&
    Array.isArray(c.changes)&&c.changes.length>=1&&c.changes.length<=100&&c.changes.every(ch=>exactFields(ch,changeKeys)&&
      validCanonicalToken(ch.id)&&validCanonicalToken(ch.field)&&['old','new','unit'].every(k=>validClosureLiteral(ch[k]))&&
      validRoles(ch.required_roles)&&ch.old!==ch.new)&&distinctChanges(c.changes);
}

function fromImported(parsed, withDemoFiles) {
  if (!parsed || !parsed.contract || !parsed.mappings || !Array.isArray(parsed.contract.changes)) {
    throw new Error('El JSON debe contener contract y mappings.');
  }
  const c = parsed.contract;
  if (!exactFields(c,contractKeys) || typeof c.approved!=='boolean' || typeof c.approved_by !== 'string' || typeof c.approval_ref !== 'string' ||
      !c.changes.length || c.changes.length > 100 ||
      c.changes.some(ch => !exactFields(ch,changeKeys) || ['id', 'field', 'old', 'new', 'unit'].some(k => typeof ch[k] !== 'string') ||
        !validRoles(ch.required_roles))) {
    throw new Error('Contrato JSON inválido. Revisa campos y roles.');
  }
  const next = artifactsFromMappings(parsed.mappings,withDemoFiles);
  // Imported approval is intentionally NOT inherited.
  return { contract: { ...c, approved: false }, artifacts: next };
}

function artifactsFromMappings(mappings,withDemoFiles=false){
  if (!mappings || typeof mappings!=='object' || Array.isArray(mappings) || Object.keys(mappings).length>4) throw new Error('Mapeos inválidos.');
  const next = emptyArtifacts();
  for (const [name, mapping] of Object.entries(mappings)) {
    const excel = /\.xlsx$/i.test(name);
    const word = /\.docx$/i.test(name);
    const dxf = /\.dxf$/i.test(name);
    if (!mapping || !Object.hasOwn(ROLES, mapping.role) || next[mapping.role].expectedName ||
        (mapping.role==='native_dxf')!==dxf ||
        (dxf ? typeof mapping.layout!=='string'||typeof mapping.block!=='string'||typeof mapping.id_tag!=='string' : typeof mapping.id_column !== 'string') ||
        (dxf ? false : excel ? typeof mapping.worksheet !== 'string' || !Number.isInteger(mapping.header_row) :
          word ? !Number.isInteger(mapping.table_index) || !Number.isInteger(mapping.header_row) :
          ![',', ';'].includes(mapping.delimiter)) ||
        !mapping.fields || typeof mapping.fields !== 'object' || Array.isArray(mapping.fields) ||
        !mapping.aliases || typeof mapping.aliases !== 'object' || Array.isArray(mapping.aliases) ||
        Object.entries(mapping.fields).some(([key, b]) => !key || !b || (dxf ? typeof b.attribute_tag!=='string'||(typeof b.fixed_unit!=='string'&&typeof b.unit_tag!=='string') : typeof b.value_column !== 'string' ||
          (typeof b.fixed_unit !== 'string' && typeof b.unit_column !== 'string')))) {
      throw new Error('Mapeo JSON inválido o rol duplicado.');
    }
    next[mapping.role] = {
      expectedName: name, file: withDemoFiles ? new File([demoCSV[name]], name, { type: 'text/csv' }) : null,
      id_column: mapping.id_column || '', delimiter: mapping.delimiter || ',', layout:mapping.layout||'',block:mapping.block||'',id_tag:mapping.id_tag||'',
      worksheet: mapping.worksheet || '', table_index: mapping.table_index || 1, header_row: mapping.header_row || 1,
      aliasesText: JSON.stringify(mapping.aliases, null, 2), fields: mapping.fields
    };
  }
  return next;
}

export default function ReleaseClosure() {
  const release=useReleaseSession();
  const sourceEpoch=useRef(0),profileEpoch=useRef(0);
  useEffect(()=>()=>{sourceEpoch.current++;profileEpoch.current++;},[]);
  const [exported,setExported]=useState(null),[handoff,setHandoff]=useState(false);
  const [contract, setContract] = useState({ approved: false, approved_by: '', approval_ref: '', changes: [emptyChange()] });
  const [artifacts, setArtifacts] = useState(emptyArtifacts);
  const [importText, setImportText] = useState('');
  const [demo, setDemo] = useState(false);
  const [sourceClass,setSourceClass]=useState('manual');
  const [profileOpen,setProfileOpen]=useState(false),[profileBinding,setProfileBinding]=useState(null);
  const handoffAllowed=release?.state.session&&(release.state.session.kind==='demo'?sourceClass==='session-demo':sourceClass==='manual');
  const [result, setResult] = useState(null);
  const [residualAdvisory,setResidualAdvisory]=useState(null);
  const [configBasis,setConfigBasis]=useState(null);
  const [confirmed, setConfirmed] = useState(false);
  const [busy, setBusy] = useState('');
  const [error, setError] = useState('');
  const [downloaded, setDownloaded] = useState(false);

  const unsubmittedDraft=hasUnsubmittedClosureDraft({contract,artifacts,importText,result,sourceClass});
  useUnsubmittedClosureGuard(unsubmittedDraft);

  const required = useMemo(() => Object.fromEntries(
    Object.keys(ROLES).map(role => [role, [...new Set(contract.changes
      .filter(ch => ch.required_roles.includes(role) && validCanonicalToken(ch.field)).map(ch => ch.field))]])
  ), [contract.changes]);
  const roles = Object.keys(ROLES).filter(r => required[r].length > 0);
  const clear = () => { sourceEpoch.current++;release?.invalidate('closure');setExported(null);setHandoff(false);setResult(null);setResidualAdvisory(null);setConfigBasis(null); setConfirmed(false); setError(''); setDownloaded(false); };
  function changeContract(patch) { setContract(c => ({ ...c, ...patch, approved: false })); setArtifacts(a=>Object.fromEntries(Object.entries(a).map(([role,old])=>[role,old.candidateBinding?{...old,id_column:'',fields:Object.fromEntries(Object.entries(old.fields).map(([f,b])=>[f,{...b,value_column:''}])),candidateBinding:null}:old]))); clear(); }
  function editChange(index, patch) {
    changeContract({ changes: contract.changes.map((ch, i) => i === index ? { ...ch, ...patch } : ch) });
  }
  function editArtifact(role, patch) {
    // Replacing one of the exact verified profile sources requires re-mapping
    // that role, even if the replacement has exactly the same filename.
    const bound=profileBinding?.roles.includes(role);
    if(bound){
      setProfileBinding(p=>({...p,stale:true}));
      setContract(c=>({...c,approved:false}));
    }
    setArtifacts(a => {
      const old=a[role],replaced=Object.hasOwn(patch,'file'),locatorChanged=['worksheet','header_row','delimiter','table_index','layout','block'].some(k=>Object.hasOwn(patch,k));
      const unitBinding=b=>Object.hasOwn(b||{},'unit_column')?['column',b.unit_column]:['fixed',b?.fixed_unit];
      const unitChanged=Object.hasOwn(patch,'fields')&&[...new Set([...Object.keys(old.fields),...Object.keys(patch.fields)])].some(f=>JSON.stringify(unitBinding(old.fields[f]))!==JSON.stringify(unitBinding(patch.fields[f])));
      const candidateStale=old.candidateBinding&&(replaced||locatorChanged||Object.hasOwn(patch,'aliasesText')||unitChanged);
      const base=(replaced&&(bound||old.guide||old.candidateBinding))?emptyArtifact():old;
      const next={...base,...((replaced||locatorChanged)&&!Object.hasOwn(patch,'guide')?{guide:null}:{}),...patch};
      if(candidateStale){next.id_column='';next.fields=Object.fromEntries(Object.entries(next.fields).map(([f,b])=>[f,{...b,value_column:''}]));next.candidateBinding=null;}
      return {...a,[role]:next};
    });
    clear();
  }
  function closeProfile(){profileEpoch.current++;setProfileOpen(false);}
  async function applyProfileMappings(mappings,{files,report,rawProof}){
    if (busy || !profileOpen || report?.status!=='mapping_proposal_requires_new_approved_contract' ||
        report.proposal_only!==true || report.new_contract_required!==true || report.approval_inherited!==false ||
        report.mappings!==mappings || !Array.isArray(files)||!files.length||files.length!==Object.keys(mappings||{}).length||
        !Array.isArray(report.observations)||report.observations.length!==files.length||typeof rawProof!=='string'||
        !/^[a-f0-9]{64}$/.test(report.profile_sha256)||!/^[a-f0-9]{64}$/.test(report.mapping_proposal_sha256))
      throw new Error('No hay una propuesta de perfil vigente para estas fuentes.');
    const next=artifactsFromMappings(mappings),rolesBound=[],names=new Set();
    const epoch=sourceEpoch.current, dialogEpoch=profileEpoch.current, sessionId=release?.current()?.session?.id??null;
    for(const file of files){
      const name=file?.name;
      if(!(file instanceof File)||names.has(name)||!Object.prototype.hasOwnProperty.call(mappings,name))
        throw new Error('Fuentes propuestas no coinciden.');
      const role=mappings[name].role,o=report.observations.find(x=>x.role===role&&x.file===name);
      if(!o||o.status!=='structural_signature_matches'||next[role].expectedName!==name||
          await sha256Bytes(await readFile(file))!==o.source_sha256)
        throw new Error('Los bytes de la fuente no coinciden con la propuesta verificada.');
      names.add(name);rolesBound.push(role);next[role].file=file;
    }
    if(epoch!==sourceEpoch.current||dialogEpoch!==profileEpoch.current||(release?.current()?.session?.id??null)!==sessionId)
      throw new Error('Cambió la emisión durante la verificación; vuelve a elegir fuentes.');
    // Replace the entire old draft and all approval metadata. The profile is
    // not a contract and may never select required roles or new values.
    clear();
    setArtifacts(next);setContract({approved:false,approved_by:'',approval_ref:'',changes:[{...emptyChange(),required_roles:[]}]});
    setImportText('');setDemo(false);setSourceClass('manual');
    setProfileBinding({profileSha:report.profile_sha256,proposalSha:report.mapping_proposal_sha256,roles:rolesBound,stale:false});
    return true;
  }
  function applyCommonUnit(candidate) {
    if(busy)return;
    // Recompute eligibility immediately at explicit click, not from stored
    // proposals. Apply just this field to currently empty fixed-unit bindings.
    const current=commonUnitCandidates(contract.changes,artifacts).find(x=>x.field===candidate.field&&x.unit===candidate.unit);
    if(!current||current.roles.join()!==candidate.roles.join())return;
    if(profileBinding?.roles.some(role=>current.roles.includes(role))){
      setProfileBinding(p=>({...p,stale:true}));setContract(c=>({...c,approved:false}));
    }
    setArtifacts(a=>{
      const next={...a};
      for(const role of current.roles){
        const old=a[role],b=old.fields[current.field]??blankBinding(role);
        if(old.file===artifacts[role].file&&!Object.hasOwn(b,'unit_column')&&!Object.hasOwn(b,'unit_tag')&&b.fixed_unit==='')
          next[role]={...old,fields:{...old.fields,[current.field]:{...b,fixed_unit:current.unit}}};
      }
      return next;
    });
    clear();
  }
  function editBinding(role, field, patch) {
    const binding = artifacts[role].fields[field] || blankBinding(role);
    editArtifact(role, { fields: { ...artifacts[role].fields, [field]: { ...binding, ...patch } } });
  }
  function loadImport(text, synthetic = false) {
    clear();
    try {
      const parsed = fromImported(parseReleaseJSON(text), synthetic);
      setProfileBinding(null);setContract(parsed.contract); setArtifacts(parsed.artifacts); setDemo(synthetic);setSourceClass(synthetic?'synthetic':'manual');
    } catch (e) {
      // A rejected replacement is not permission to continue submitting
      // the previously approved draft. Keep its editable values, but require
      // explicit reconfirmation after any failed import.
      setContract(c=>({...c,approved:false}));
      setError(e.message);
    }
  }
  async function loadOfficeDemo(includeDxf=false) {
    clear(); setBusy('demo');
    try {
      const configResponse = await fetch(OFFICE_DEMO_PATH + 'configuration.json');
      if (!configResponse.ok) throw new Error('No se pudo abrir la configuración del ejemplo Office.');
      const config = await configResponse.json();
      if(includeDxf){
        config.contract.changes.forEach(ch=>ch.required_roles=[...ch.required_roles,'native_dxf']);
        config.mappings['demo-equipos.dxf']={role:'native_dxf',layout:'Model',block:'DEMO_EQUIPMENT',id_tag:'ID',aliases:{},fields:Object.fromEntries(config.contract.changes.map(ch=>[ch.field,{attribute_tag:'MODEL',unit_tag:'UNIT'}]))};
      }
      const parsed = fromImported(config, false);
      const allowedNames = new Set(['demo-equipos.xlsx', 'demo-presupuesto.csv', 'demo-eett.docx',...(includeDxf?['demo-equipos.dxf']:[])]);
      for (const role of Object.keys(ROLES).filter(r=>parsed.artifacts[r].expectedName)) {
        const a = parsed.artifacts[role];
        if (!allowedNames.has(a.expectedName)) throw new Error('El ejemplo contiene un archivo no reconocido.');
        const r = await fetch(OFFICE_DEMO_PATH + a.expectedName);
        if (!r.ok) throw new Error('No se pudo cargar un archivo de ejemplo.');
        a.file = new File([await r.blob()], a.expectedName);
      }
      setProfileBinding(null);setContract(parsed.contract); setArtifacts(parsed.artifacts); setDemo(true);setSourceClass('synthetic');
    } catch (e) { setError(e.message); }
    finally { setBusy(''); }
  }
  async function loadSessionDemo(){
    const files=release?.state.demoInputs;
    if(!files)return;
    clear();setBusy('demo');
    const epoch=sourceEpoch.current;
    try{
      const parsed=fromImported(parseReleaseJSON(await readFile(files['closure-config.json'],true)),false);
      for(const a of Object.values(parsed.artifacts))if(a.expectedName){
        if(!Object.hasOwn(files,a.expectedName))throw new Error('Archivo del ejemplo no reconocido.');
        a.file=files[a.expectedName];
      }
      if(epoch!==sourceEpoch.current)return;
      setContract(parsed.contract);setArtifacts(parsed.artifacts);setDemo(true);setSourceClass('session-demo');
    }catch(e){if(epoch===sourceEpoch.current)setError(e.message);}
    finally{setBusy('');}
  }
  const ready = validContract(contract) && roles.length > 0 && roles.every(role => {
    const a = artifacts[role];
    if(role==='native_dxf')return a.file&&/\.dxf$/i.test(a.file.name)&&(!a.expectedName||a.expectedName===a.file.name)&&a.layout.trim()&&a.block.trim()&&a.id_tag.trim()&&required[role].every(f=>{const b=a.fields[f];return b?.attribute_tag?.trim()&&(b.unit_tag?.trim()||b.fixed_unit?.trim());});
    return a.file && !/\.dxf$/i.test(a.file.name) && (!a.expectedName || a.expectedName === a.file.name) && a.id_column.trim() &&
      (!isXlsx(a) || a.worksheet.trim()) &&
      (!isDocx(a) || (Number.isInteger(Number(a.table_index)) && Number(a.table_index) >= 1 && Number(a.table_index) <= 100)) &&
      (!(isXlsx(a) || isDocx(a)) || (Number.isInteger(Number(a.header_row)) && Number(a.header_row) >= 1 && Number(a.header_row) <= 5000)) &&
      required[role].every(f => {
        const b = a.fields[f];
        return b?.value_column?.trim() && (b.unit_column?.trim() || b.fixed_unit?.trim());
      });
  });
  const blocked = !result || result.status !== 'review_required' || result.blockers.length > 0;

  function mappingForRole(role,a){
    const aliases=parseAliasesText(a.aliasesText);
    const fields=Object.fromEntries(required[role].map(f=>[f,a.fields[f]]));
    return role==='native_dxf'?{role,layout:a.layout,block:a.block,id_tag:a.id_tag,aliases,fields}:{role,...(isXlsx(a)?{worksheet:a.worksheet,header_row:Number(a.header_row)}:isDocx(a)?{table_index:Number(a.table_index),header_row:Number(a.header_row)}:{delimiter:a.delimiter}),id_column:a.id_column,aliases,fields};
  }
  function buildForm(action) {
    const mappings = {};
    const form = new FormData();
    for (const role of roles) {
      const a = artifacts[role];
      if (Object.hasOwn(mappings, a.file.name)) throw new Error('Cada archivo debe tener un nombre distinto.');
      mappings[a.file.name]=mappingForRole(role,a);
      form.append('files', a.file);
    }
    form.append('contract', JSON.stringify(contract));
    form.append('mappings', JSON.stringify(mappings));
    if(action==='preview')form.append('include_advisory','true');
    if (action === 'export') form.append('confirmation', JSON.stringify({
      preview_sha256: result.preview_sha256, approved_proposal_ids: result.proposals.map(p => p.proposal_id)
    }));
    return form;
  }

  function downloadReview() {
    const url = URL.createObjectURL(new Blob([JSON.stringify(result, null, 2)], { type: 'application/json' }));
    const link = document.createElement('a');
    link.href = url; link.download = 'revision-documental.json'; link.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }

  function downloadClosure(file){
    const url=URL.createObjectURL(file),link=document.createElement('a');
    link.href=url;link.download=file.name;link.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
    setDownloaded(true);
  }
  async function run(action,delivery='download') {
    const keep=delivery==='session'||delivery==='both',getCopy=delivery==='download'||delivery==='both';
    if(busy||!ready||(action==='export'&&(blocked||!confirmed))||(keep&&!handoffAllowed))return;
    if(action==='preview')clear();
    const epoch=sourceEpoch.current,ticket=release?.capture();
    setBusy(action); setError(''); setDownloaded(false);setHandoff(false);
    if (action === 'preview') { setResult(null); setConfirmed(false); }
    try {
      const form=buildForm(action);
      const r = await fetch('/api/v1/release-closure/' + action, { method: 'POST', body: form });
      if (!r.ok) {
        const detail = await r.json().catch(() => ({}));
        throw new Error(typeof detail.detail === 'string' ? detail.detail : 'No se pudo verificar el cierre documental.');
      }
      if (action === 'preview') {
        const rawResponse=typeof r.text==='function'?await r.text():null;
        const {review,rawReport,advisory}=rawResponse===null?{review:await r.json(),rawReport:null,advisory:null}:parseAdvisoryPreview(rawResponse);
        if(epoch!==sourceEpoch.current)return;
        if (!Array.isArray(review.blockers) || !Array.isArray(review.proposals) || !Array.isArray(review.coverage) ||
            !review.preview_sha256 || !review.sources) throw new Error('Respuesta de revisión incompleta.');
        setResult(review);setResidualAdvisory(advisory);setConfigBasis(rawReport===null?null:{form,report:review,rawReport,epoch,ticket});
      } else {
        const blob=await r.blob();
        if(epoch!==sourceEpoch.current)return;
        const file=new File([blob],'cierre-documental.zip',{type:blob.type||'application/zip'});
        const receipt=await verifyGeneratedClosure(file,result,form);
        if(epoch!==sourceEpoch.current||(ticket?.id!=null&&!release.matches(ticket)))return;
        setExported({file,epoch,receiptSha:receipt.receipt_sha256});
        if(keep){
          await release.storeClosure(file,ticket,receipt.receipt_sha256);
          if(epoch!==sourceEpoch.current||release.current()?.session?.id!==ticket.id||release.current()?.entries.closure?.file!==file)return;
          setHandoff(true);
        }
        if(getCopy)downloadClosure(file);
      }
    } catch (e) { if(epoch===sourceEpoch.current){setError(e.message); if (action === 'export') setConfirmed(false);} }
    finally { setBusy(''); }
  }

  const configCurrent=()=>{const current=release?.capture();return configBasis&&configBasis.report===result&&configBasis.epoch===sourceEpoch.current&&
    (configBasis.ticket?.id??null)===(current?.id??null)&&(configBasis.ticket?.version??null)===(current?.version??null);};
  async function saveAgentConfig(){
    if(busy||blocked||!configCurrent())return;
    const basis=configBasis;setBusy('agent-config');setError('');
    try{const raw=await closureConfigBytes(basis.form,basis.report,configCurrent,basis.rawReport);if(configCurrent())downloadConfig(raw,'closure-config.json');}
    catch(e){if(configCurrent())setError(e.message);}finally{setBusy('');}
  }

  async function sendExport(getCopy=false){
    if(!handoffAllowed||!exported||exported.epoch!==sourceEpoch.current||!confirmed||!contract.approved)return;
    const epoch=sourceEpoch.current,ticket=release.capture(),file=exported.file;
    setBusy('handoff');setError('');
    try{
      // Reuse the exact previously generated bytes, never generate a new
      // archive merely to keep the one the user just downloaded.
      if(release.current()?.entries.closure?.file!==file)await release.storeClosure(file,ticket,exported.receiptSha);
      if(epoch!==sourceEpoch.current||release.current()?.session?.id!==ticket.id||release.current()?.entries.closure?.file!==file)return;
      setHandoff(true);if(getCopy)downloadClosure(file);
    }catch(e){if(epoch===sourceEpoch.current)setError(e.message);}finally{setBusy('');}
  }

  return <Stack className="closure-workbench" spacing={3}>
    <Box component="header" className="closure-title">
      <Typography component="p" className="closure-kicker">Integridad de emisiones / Especialidades</Typography>
      <Typography component="h1" variant="h4">Cierra un cambio en todos sus registros</Typography>
      <Typography className="closure-intro">
        Aplica un cambio literal previamente autorizado a registros independientes. Revisa cada dependencia y genera copias verificadas sin alterar las fuentes ni decidir equivalencias técnicas.
      </Typography>
      <ol className="closure-index" aria-label="Etapas del cierre">
        <li aria-current={!contract.approved?'step':undefined}><span>01</span> Decisión autorizada <small>{contract.approved?'Declarada':'Pendiente'}</small></li>
        <li aria-current={contract.approved&&!result?'step':undefined}><span>02</span> Fuentes y mapeos <small>{roles.length?roles.filter(r=>artifacts[r].file).length+'/'+roles.length+' fuentes':'Por definir'}</small></li>
        <li aria-current={result?'step':undefined}><span>03</span> Revisión <small>{result?(blocked?'Bloqueada':'Disponible'):'Sin verificar'}</small></li>
      </ol>
    </Box>
    <ReleaseSessionBanner/>
    {unsubmittedDraft&&<Alert severity="warning">Borrador manual no enviado: estos campos y selecciones no se guardan. Salir, usar el historial o recargar puede perderlos. Los enlaces de navegación internos avisan antes de salir; no se conservan originales ni valores automáticamente.</Alert>}
    <Alert severity="info">Alcance: CSV UTF-8, celdas escalares XLSX y tablas directas EETT DOCX verificables, un archivo por rol. Fórmulas, revisiones, protecciones o dependencias no verificadas producen instrucciones manuales. No se infiere texto libre. DXF nativo: solo atributos de equipo literales declarados, visibles por flags y capa; no modifica geometría, modelos ni PDF, no efectúa cálculos ni certifica aprobación profesional.</Alert>
    <Paper className="closure-office-profile" variant="outlined" sx={{p:2}}><Stack spacing={1}>
      <Typography component="h2" variant="subtitle1">Opcional · reutiliza el mapeo de tu oficina</Typography>
      <Typography variant="body2">Si es tu primer cierre, pasa directamente al paso 1. Si ya tienes un cierre verificado de la misma plantilla, puedes reutilizar sus campos; o inspeccionar una fuente en solo lectura. Aplicar una propuesta reemplaza los mapeos y borra el contrato, la aprobación y la revisión actuales.</Typography>
      <Button variant="outlined" disabled={!!busy} onClick={()=>setProfileOpen(true)}>Abrir perfil reutilizable de oficina</Button>
      {profileBinding&&<Alert severity={profileBinding.stale?'warning':'info'}>
        {profileBinding.stale?'Mapeo posterior modificado: la propuesta estructural anterior ya no representa este borrador. Revalida manualmente o usa otra vez el perfil.':'Mapeos y fuentes nuevos incorporados al borrador; declara un contrato nuevo y sus roles exactos.'}
        {hashLabel('SHA perfil',profileBinding.profileSha)}{hashLabel('SHA propuesta de mapeo',profileBinding.proposalSha)}
      </Alert>}
    </Stack></Paper>
    <Dialog open={profileOpen} onClose={closeProfile} fullWidth maxWidth="lg" aria-labelledby="office-profile-title">
      <DialogTitle id="office-profile-title">Reutilizar esquema de oficina en una emisión nueva</DialogTitle>
      <DialogContent><OfficeMappingProfile disabled={!!busy} sessionClosure={release?.state.entries.closure} onApplyMappings={applyProfileMappings}/></DialogContent>
      <DialogActions><Button onClick={closeProfile}>Cerrar y continuar con el contrato</Button></DialogActions>
    </Dialog>
    <Paper component="section" className="closure-stage" variant="outlined" sx={{ p: 2 }}><Stack spacing={2}>
      <Typography component="h2" variant="h6" className="closure-stage-title">1. Declara el cambio aprobado</Typography>
      <Typography color="text.secondary">Declara los identificadores y valores exactos de la decisión autorizada y todos los registros que deben reflejarla. Si el cambio es técnico, requiere autorización del profesional competente; un cambio sólo documental requiere autorización del responsable de esa documentación. No reemplaza ninguna aprobación técnica exigible.</Typography>
      <Stack direction={{ xs: 'column', md: 'row' }} spacing={1}>
        <TextField fullWidth label="Responsable que autorizó el cambio" error={!!contract.approved_by&&!validClosureLiteral(contract.approved_by)} helperText={contract.approved_by&&!validClosureLiteral(contract.approved_by)?literalHint:"Identidad declarada, no autenticada; usa el responsable competente del alcance."} value={contract.approved_by} disabled={!!busy}
          onChange={e => changeContract({ approved_by: e.target.value })} />
        <TextField fullWidth label="Referencia de aprobación" error={!!contract.approval_ref&&!validClosureLiteral(contract.approval_ref)} helperText={contract.approval_ref&&!validClosureLiteral(contract.approval_ref)?literalHint:"Decisión o instrucción autorizada que define los valores y roles exactos."} value={contract.approval_ref} disabled={!!busy}
          onChange={e => changeContract({ approval_ref: e.target.value })} />
      </Stack>
      {contract.changes.map((ch, i) => <Paper key={i} className="closure-change" variant="outlined" sx={{ p: 2 }}><Stack spacing={1.5}>
        <Stack direction="row" justifyContent="space-between" alignItems="center">
          <Typography variant="subtitle1">Cambio {i + 1}</Typography>
          {contract.changes.length > 1 && <Button disabled={!!busy} color="error"
            onClick={() => changeContract({ changes: contract.changes.filter((_, j) => j !== i) })}>Quitar cambio {i + 1}</Button>}
        </Stack>
        <Stack direction={{ xs: 'column', sm: 'row' }} spacing={1}>
          <TextField fullWidth label={'ID de equipo ' + (i + 1)} error={!!ch.id&&!validCanonicalToken(ch.id)} helperText={ch.id&&!validCanonicalToken(ch.id)?'ID inválido. '+tokenHint:'Identificador canónico literal, por ejemplo EQ-04.'} value={ch.id} disabled={!!busy} onChange={e => editChange(i, { id: e.target.value })} />
          <TextField fullWidth label={'Campo ' + (i + 1)} error={!!ch.field&&!validCanonicalToken(ch.field)} helperText={ch.field&&!validCanonicalToken(ch.field)?'Campo canónico inválido. '+tokenHint+' Escríbelo explícitamente; no se transforma.':'Identificador canónico, por ejemplo referencia_catalogo; el nombre real de columna se elige en el mapeo.'} value={ch.field} disabled={!!busy} onChange={e => editChange(i, { field: e.target.value })} />
        </Stack>
        <Stack className="closure-values" direction={{ xs: 'column', sm: 'row' }} spacing={1}>
          <TextField className="closure-before" fullWidth label={'Valor anterior ' + (i + 1)} error={!!ch.old&&!validClosureLiteral(ch.old)} helperText={ch.old&&!validClosureLiteral(ch.old)?literalHint:undefined} value={ch.old} disabled={!!busy} onChange={e => editChange(i, { old: e.target.value })} />
          <TextField className="closure-after" fullWidth label={'Valor aprobado ' + (i + 1)} error={!!ch.new&&!validClosureLiteral(ch.new)} helperText={ch.new&&!validClosureLiteral(ch.new)?literalHint:undefined} value={ch.new} disabled={!!busy} onChange={e => editChange(i, { new: e.target.value })} />
          <TextField fullWidth label={'Unidad ' + (i + 1)} error={!!ch.unit&&!validClosureLiteral(ch.unit)} helperText={ch.unit&&!validClosureLiteral(ch.unit)?literalHint:undefined} value={ch.unit} disabled={!!busy} onChange={e => editChange(i, { unit: e.target.value })} />
        </Stack>
        <Typography variant="subtitle2">Roles afectados</Typography>
        <Box className="closure-roles">{Object.entries(ROLES).map(([role, label]) => <FormControlLabel key={role} label={label}
          control={<Checkbox disabled={!!busy} checked={ch.required_roles.includes(role)} onChange={e => editChange(i, {
            required_roles: e.target.checked ? [...ch.required_roles, role] : ch.required_roles.filter(r => r !== role)
          })}/>} />)}</Box>
      </Stack></Paper>)}
      {!distinctChanges(contract.changes)&&<Alert severity="warning">No repitas un mismo ID y campo canónico en más de un cambio.</Alert>}
      <Button disabled={!!busy || contract.changes.length >= 100} onClick={() => changeContract({ changes: [...contract.changes, emptyChange()] })}>Añadir cambio</Button>
      <FormControlLabel className="closure-approval" label="Declaro que estos cambios y roles fueron autorizados por el responsable competente para este alcance (no es una firma autenticada)."
        control={<Checkbox checked={contract.approved} disabled={!!busy}
          onChange={e => { setContract(c => ({ ...c, approved: e.target.checked })); clear(); }} />}/>
      <DecisionSourceBinding contract={contract} disabled={!!busy}/>
      <Accordion disableGutters>
        <AccordionSummary expandIcon={<span>▾</span>}>Importar contrato y mapeos JSON</AccordionSummary>
        <AccordionDetails><Stack spacing={1}>
          <Typography variant="body2">Importar no hereda la aprobación ni los archivos. Reconfirma el contrato y carga las fuentes reales.</Typography>
          <TextField fullWidth multiline minRows={4} maxRows={12} label="JSON de contrato y mapeos" value={importText} disabled={!!busy} onChange={e => setImportText(e.target.value)} />
          <Stack direction={{ xs: 'column', sm: 'row' }} spacing={1}>
            <Button disabled={!!busy} onClick={() => setImportText(exampleJSON)}>Rellenar JSON de ejemplo</Button>
            <Button variant="outlined" disabled={!!busy || !importText.trim()} onClick={() => loadImport(importText)}>Importar configuración</Button>
          </Stack>
        </Stack></AccordionDetails>
      </Accordion>
      <Box className="closure-examples"><Typography component="h3" className="closure-kicker">Práctica · archivos sintéticos</Typography><Box className="closure-example-actions">
      <Button variant="outlined" disabled={!!busy} onClick={() => loadImport(exampleJSON, true)}>Cargar ejemplo sintético completo</Button>
      <Button variant="outlined" disabled={!!busy} onClick={()=>loadOfficeDemo(false)}>Cargar ejemplo Office: DOCX + XLSX + CSV</Button>
      <Button variant="outlined" disabled={!!busy} onClick={()=>loadOfficeDemo(true)}>Cargar ejemplo Office + DXF nativo</Button>
      {release?.state.demoInputs&&<Button variant="contained" disabled={!!busy} onClick={loadSessionDemo}>Cargar fuentes del ejemplo de esta sesión</Button>}
      </Box></Box>
      {demo && <Alert severity="warning">Modo ejemplo sintético. No son datos de proyecto ni evidencia de un resultado de producción.</Alert>}
    </Stack></Paper>
    <Paper component="section" className="closure-stage" variant="outlined" sx={{ p: 2 }}><Stack spacing={2}>
      <Typography component="h2" variant="h6" className="closure-stage-title">2. Carga y mapea cada registro</Typography>
      <Typography color="text.secondary">Usa la guía de cada archivo para elegir encabezados o tags, o escribe las etiquetas exactas si ya las conoces. No se infieren mapeos.</Typography>
      <Typography variant="body2" color="text.secondary">Ejemplo: campo del contrato «modelo» → columna local «Descripción»; ID FX-01 → alias local P-01. Si no hay columna de unidad y corresponde al registro, declara la unidad exacta del contrato («texto»). Es sólo un ejemplo de mapeo, no una aprobación.</Typography>
      {commonUnitCandidates(contract.changes,artifacts).map(c=><Box key={c.field}>
        <Typography variant="caption" display="block">{c.field}: unidad declarada «{c.unit}» · sólo campos de unidad fija vacíos en {c.roles.map(r=>ROLES[r]).join('; ')}. Confirma únicamente si corresponde a cada registro.</Typography>
        <Button variant="outlined" disabled={!!busy} onClick={()=>applyCommonUnit(c)}>Confirmar y aplicar unidad «{c.unit}» a {c.roles.length} {c.roles.length===1?'rol':'roles'} · {c.field}</Button>
      </Box>)}
      {!roles.length && <Typography color="text.secondary">Completa un campo canónico válido y selecciona sus roles en el paso anterior. Ningún identificador se transforma automáticamente.</Typography>}
      {roles.map(role => {
        const a = artifacts[role];
        const candidateLocator=role==='native_dxf'?null:isXlsx(a)?(a.worksheet.trim()?{worksheet:a.worksheet,header_row:Number(a.header_row)}:null):isDocx(a)?{table_index:Number(a.table_index),header_row:Number(a.header_row)}:{delimiter:a.delimiter};
        let candidateAliases=null;try{candidateAliases=parseAliasesText(a.aliasesText);}catch{}
        const candidateUnits=Object.fromEntries(required[role].map(f=>{const b=a.fields[f]||blankBinding(role);return [f,Object.hasOwn(b,'unit_column')?{unit_column:b.unit_column}:{fixed_unit:b.fixed_unit}];}));
        const candidateEmpty=!a.id_column&&required[role].every(f=>!(a.fields[f]?.value_column));
        let preflightMapping=null;try{const m=mappingForRole(role,a);if((m.id_tag||m.id_column)?.trim()&&required[role].every(f=>{const b=m.fields[f];return (b?.value_column||b?.attribute_tag)?.trim()&&(b?.unit_column||b?.unit_tag||b?.fixed_unit)?.trim();})&&(role==='native_dxf'?m.layout.trim()&&m.block.trim():!isXlsx(a)||m.worksheet.trim()))preflightMapping=m;}catch{}
        const preflightTargets=contract.changes.filter(ch=>ch.required_roles.includes(role)).map(ch=>({id:ch.id,field:ch.field}));
        return <Paper key={role} className="closure-source" variant="outlined" sx={{ p: 2 }}><Stack spacing={2}>
          <Box className="closure-source-head"><Typography component="h3" variant="subtitle1">{ROLES[role]}</Typography><span className="closure-source-state" data-present={!!a.file}>{a.file?"Fuente seleccionada":"Fuente pendiente"}</span></Box>
          {role==='boq'&&<Typography variant="caption" color="text.secondary">Incluye presupuesto, cubicación o registro tabular de cotización/orden del proveedor si cumple el rol declarado por el contrato.</Typography>}
          <Button variant="outlined" component="label" disabled={!!busy}>{role==='native_dxf'?'Cargar DXF de equipo':'Cargar CSV, XLSX o DOCX'}
            <input hidden type="file" accept={role==='native_dxf'?'.dxf':'.csv,.xlsx,.docx,text/csv,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet,application/vnd.openxmlformats-officedocument.wordprocessingml.document'} aria-label={'Archivo ' + ROLES[role]}
              onChange={e => { const file = e.target.files[0] || null; if(sourceClass!=='manual')setSourceClass('mixed'); editArtifact(role, { file, expectedName: '' }); e.target.value=''; }} />
          </Button>
          {a.file ? <Typography variant="body2">{a.file.name}</Typography> : a.expectedName && <Typography variant="body2">Archivo del mapeo importado: {a.expectedName}</Typography>}
          <NativeMappingGuide file={a.file} roleLabel={ROLES[role]} disabled={!!busy} onUse={guide=>{
            if(guide.file!==a.file)return;
            editArtifact(role,{...guide.locator,id_column:'',id_tag:'',fields:{},aliasesText:'{}',guide});
          }}/>
          {a.guide?.formulaCount>0&&<Alert severity="warning">Libro con {a.guide.formulaCount} fórmula(s) observada(s): no se propone escritura nativa. Comprueba el objetivo mapeado antes de autorizar.</Alert>}
          {a.guide&&<Alert severity="info">Etiquetas observadas de los bytes seleccionados. Elige ID, valor y unidad.<Typography variant="caption" display="block" sx={{overflowWrap:'anywhere'}}>SHA-256 fuente: {a.guide.sourceSha}</Typography> <Button size="small" onClick={()=>editArtifact(role,{guide:null})} disabled={!!busy}>Volver a mapeo manual</Button></Alert>}
          <Stack direction={{ xs: 'column', sm: 'row' }} spacing={1}>
            {role==='native_dxf'?<>
              <TextField fullWidth label="Layout DXF exacto" value={a.layout} disabled={!!busy||!!a.guide} onChange={e=>editArtifact(role,{layout:e.target.value})}/>
              <TextField fullWidth label="Nombre exacto del bloque DXF" value={a.block} disabled={!!busy||!!a.guide} onChange={e=>editArtifact(role,{block:e.target.value})}/>
              <ObservedField guide={a.guide} fullWidth label="Tag de ID estable DXF" value={a.id_tag} disabled={!!busy} onChange={e=>editArtifact(role,{id_tag:e.target.value})}/>
            </>:isXlsx(a) ? <>
              <TextField fullWidth label={'Hoja XLSX · ' + ROLES[role]} value={a.worksheet} disabled={!!busy||!!a.guide}
                onChange={e => editArtifact(role, { worksheet: e.target.value })} />
              <TextField type="number" label={'Fila de encabezados · ' + ROLES[role]} value={a.header_row}
                inputProps={{ min: 1, max: 5000 }} disabled={!!busy||!!a.guide} onChange={e => editArtifact(role, { header_row: e.target.value })} />
            </> : isDocx(a) ? <>
              <TextField type="number" label={'Tabla directa DOCX · ' + ROLES[role]} value={a.table_index}
                inputProps={{ min: 1, max: 100 }} disabled={!!busy||!!a.guide}
                helperText="Cuenta sólo tablas directas en el cuerpo Word, desde 1."
                onChange={e => editArtifact(role, { table_index: e.target.value })} />
              <TextField type="number" label={'Fila de encabezados · ' + ROLES[role]} value={a.header_row}
                inputProps={{ min: 1, max: 5000 }} disabled={!!busy||!!a.guide}
                onChange={e => editArtifact(role, { header_row: e.target.value })} />
            </> : <TextField select label={'Separador · ' + ROLES[role]} value={a.delimiter} disabled={!!busy||!!a.guide}
              onChange={e => editArtifact(role, { delimiter: e.target.value })}>
              <MenuItem value=",">Coma (,)</MenuItem><MenuItem value=";">Punto y coma (;)</MenuItem>
            </TextField>}
            {role!=='native_dxf'&&<ObservedField guide={a.guide} fullWidth label={'Columna ID · ' + ROLES[role]} value={a.id_column} disabled={!!busy}
              onChange={e => editArtifact(role, { id_column: e.target.value })} />}
          </Stack>
          {required[role].map(field => {
            const b = a.fields[field] || blankBinding(role);
            if(role==='native_dxf'){const mode=Object.hasOwn(b,'unit_tag')?'tag':'fixed';return <Stack key={field} spacing={1}>
              <Typography variant="subtitle2">Campo: {field}</Typography>
              <ObservedField guide={a.guide} label={'Tag ATTRIB valor '+field} value={b.attribute_tag} disabled={!!busy} onChange={e=>editBinding(role,field,{attribute_tag:e.target.value})}/>
              <TextField select label={'Tipo unidad DXF '+field} value={mode} disabled={!!busy} onChange={e=>editArtifact(role,{fields:{...a.fields,[field]:{attribute_tag:b.attribute_tag,...(e.target.value==='tag'?{unit_tag:''}:{fixed_unit:''})}}})}>
                <MenuItem value="fixed">Unidad fija declarada</MenuItem><MenuItem value="tag">Tag ATTRIB de unidad</MenuItem>
              </TextField>
              <ObservedField guide={mode==='tag'?a.guide:null} label={(mode==='tag'?'Tag ATTRIB unidad ':'Unidad fija DXF ')+field} value={mode==='tag'?b.unit_tag:b.fixed_unit} disabled={!!busy} onChange={e=>editBinding(role,field,mode==='tag'?{unit_tag:e.target.value}:{fixed_unit:e.target.value})}/>
            </Stack>;}
            const mode = Object.hasOwn(b, 'unit_column') ? 'column' : 'fixed';
            return <Stack key={field} spacing={1}>
              <Typography variant="subtitle2">Campo: {field}</Typography>
              <ObservedField guide={a.guide} label={'Columna valor ' + field + ' · ' + ROLES[role]} value={b.value_column} disabled={!!busy}
                onChange={e => editBinding(role, field, { value_column: e.target.value })} />
              <Stack direction={{ xs: 'column', sm: 'row' }} spacing={1}>
                <TextField select label={'Tipo unidad ' + field + ' · ' + ROLES[role]} value={mode} disabled={!!busy}
                  onChange={e => editArtifact(role, { fields: { ...a.fields, [field]: { value_column: b.value_column,
                    ...(e.target.value === 'column' ? { unit_column: '' } : { fixed_unit: '' }) } } })}>
                  <MenuItem value="fixed">Unidad fija declarada</MenuItem><MenuItem value="column">Columna de unidad</MenuItem>
                </TextField>
                <ObservedField guide={mode==='column'?a.guide:null} fullWidth label={(mode === 'column' ? 'Columna unidad ' : 'Unidad fija ') + field + ' · ' + ROLES[role]}
                  value={mode === 'column' ? b.unit_column : b.fixed_unit} disabled={!!busy}
                  onChange={e => editBinding(role, field, mode === 'column' ? { unit_column: e.target.value } : { fixed_unit: e.target.value })} />
              </Stack>
            </Stack>;
          })}
          <RoleAliases ids={contract.changes.filter(ch=>ch.required_roles.includes(role)).map(ch=>ch.id)} roleLabel={ROLES[role]}
            value={a.aliasesText} disabled={!!busy} onChange={aliasesText=>editArtifact(role,{aliasesText})}/>
          <RoleTargetPreflight key={'preflight-'+sourceEpoch.current+'-'+role} roleLabel={ROLES[role]} file={a.file} mapping={preflightMapping} targets={preflightTargets} disabled={!!busy} sourceEpoch={sourceEpoch.current} currentEpoch={()=>sourceEpoch.current}/>
          {role!=='native_dxf'&&a.file&&<ExactMappingCandidates file={a.file} role={role} roleLabel={ROLES[role]} locator={candidateLocator} contract={contract} aliases={candidateAliases} units={candidateUnits} observedOptions={a.guide?.options} disabled={!!busy||!candidateEmpty||!validContract(contract)} sourceEpoch={sourceEpoch.current} currentEpoch={()=>sourceEpoch.current} onCopy={c=>{if(candidateEmpty)editArtifact(role,{id_column:c.id_column,fields:{...a.fields,...c.fields},candidateBinding:true});}}/>}
        </Stack></Paper>;
      })}
      <Button variant="contained" disabled={!ready || !!busy} onClick={() => run('preview')}>Verificar dependencias</Button>
    </Stack></Paper>
    {busy && <Box><LinearProgress/><Typography variant="caption">{busy === 'demo' ? 'Cargando los archivos sintéticos Office…' : busy === 'preview' ? 'Leyendo las fuentes y verificando cada dependencia…' : 'Verificando y generando las copias…'}</Typography></Box>}
    {error && <Alert severity="error">{error}</Alert>}
    {result && <Paper component="section" className="closure-stage closure-review" variant="outlined" sx={{ p: 2 }}><Stack spacing={2}>
      <Typography component="h2" variant="h6" className="closure-stage-title">3. Revisa la cobertura y confirma</Typography>
      <Box className="closure-statline" aria-label="Resumen de cobertura">
        <span data-state="proposed">{result.proposals.length + ' cambios propuestos'}</span>
        <span data-state="already_current">{result.coverage.filter(c => c.status === 'already_current').length + ' ya coinciden'}</span>
        <span data-state={blocked?'blocked':'neutral'}>{result.blockers.length + ' bloqueos'}</span>
      </Box>
      {blocked && <Alert severity="error">Emisión bloqueada. Resuelve todos los problemas y verifica nuevamente; no se genera un cierre parcial.</Alert>}
      <Box className="closure-coverage" sx={{ maxHeight: 500, overflowY: 'auto' }}>
        {result.coverage.map((c, i) => <Paper key={i} className="closure-entry" variant="outlined" sx={{ p: 1.5, mb: 1 }}><Stack spacing={0.5}>
          <Stack className="closure-entry-head" direction="row" justifyContent="space-between" alignItems="flex-start" spacing={1}>
            <Typography variant="subtitle2">{c.canonical_id} · {c.field} · {ROLES[c.role]}</Typography>
            <span className="closure-status" data-state={c.status}>{STATUS[c.status] || c.status}</span>
          </Stack>
          <Box className="closure-comparison">
            <Box className="closure-comparison-before"><Typography component="span" variant="caption">Anterior</Typography><Typography variant="body1">{c.old}</Typography></Box>
            <span className="closure-arrow" aria-hidden="true">→</span>
            <Box className="closure-comparison-after"><Typography component="span" variant="caption">Autorizado</Typography><Typography variant="body1">{c.new} ({c.unit})</Typography></Box>
            <Box className="closure-comparison-observed"><Typography component="span" variant="caption">Observado en fuente</Typography><Typography variant="body2">{c.observed ?? 'No verificable'}{c.observed_unit ? ' (' + c.observed_unit + ')' : ''}</Typography></Box>
          </Box>
          <Typography className="closure-provenance" variant="caption">{c.file || 'Archivo ausente'}{c.format==='dxf'&&c.attribute_handle?' · Layout '+c.layout+' · INSERT '+c.insert_handle+' · ATTRIB '+c.attribute_tag+' ('+c.attribute_handle+')':c.cell_reference ? ' · ' + (c.worksheet ? c.worksheet + '!' : '') + c.cell_reference : c.record ? ' · Registro ' + c.record + ' · ' + c.column : ''}{c.local_id ? ' · ID local ' + c.local_id : ''}</Typography>
          {c.cell_reason && <Typography variant="caption" color="warning.main">{c.cell_reason}</Typography>}
          {c.proposal_id && hashLabel('Propuesta SHA-256', c.proposal_id)}
        </Stack></Paper>)}
      </Box>
      <ResidualLiteralWarnings scan={residualAdvisory}/>
      {result.warnings?.length > 0 && <Alert severity="warning">Existen advertencias en fuentes originales. Las celdas ajenas al cambio se conservan tal como fueron entregadas.</Alert>}
      {result.blockers.length > 0 && <Box>
        <Typography variant="subtitle2">Bloqueos detallados</Typography>
        {result.blockers.map((b, i) => <Typography variant="body2" color="error" key={i}>{b.file || b.role || 'Paquete'} · {b.canonical_id || ''} · {STATUS[b.reason] || b.reason}{b.detail ? ': ' + b.detail : ''}</Typography>)}
      </Box>}
      <Accordion disableGutters><AccordionSummary expandIcon={<span>▾</span>}>Fuentes, mapeos y huellas verificadas</AccordionSummary>
        <AccordionDetails><Stack spacing={1}>
          {Object.entries(result.sources).map(([name, source]) => <Box key={name}>
            <Typography variant="subtitle2">{name} · {ROLES[source.role]}</Typography>
            {hashLabel('Fuente SHA-256', source.sha256)}<br/>{hashLabel('Mapeo SHA-256', source.mapping_sha256)}
          </Box>)}
          {hashLabel('Contrato SHA-256', result.contract_sha256)}{hashLabel('Revisión SHA-256', result.preview_sha256)}
        </Stack></AccordionDetails>
      </Accordion>
      {roles.includes('native_dxf')&&<Alert severity="warning">La fuente DXF original se incluye sin modificaciones en sources/ del ZIP para que el expediente pueda reproducir los cambios byte por byte. No compartir el ZIP con personas no autorizadas para ver el original. Revisa los atributos en CAD; no hay comprobación de ajuste de texto ni PDF.</Alert>}
      <Alert severity="warning">La verificación sólo cubre roles, IDs, campos y unidades declarados. No prueba que el alcance técnico sea completo ni reemplaza la revisión profesional.</Alert>
      <Button variant="outlined" disabled={!!busy} onClick={downloadReview}>Descargar informe de revisión e instrucciones</Button>
      <Button variant="outlined" disabled={blocked||!!busy||!configCurrent()} onClick={saveAgentConfig}>Descargar configuración de cierre para agente local</Button>
      <Typography variant="caption">Sólo contrato y mapeos exactos de la revisión vigente, sin originales ni confirmación de ejecución. En el portal local opcional selecciona nuevamente los originales, declara responsable y referencia actuales, revisa roles y confirma orden y plan por separado. La autorización declarada no es firma ni identidad autenticada.</Typography>
      <FormControlLabel className="closure-approval" label="Revisé las dependencias, todos los cambios propuestos y la evidencia de esta revisión exacta."
        control={<Checkbox checked={confirmed} disabled={blocked || !!busy} onChange={e => {setConfirmed(e.target.checked);if(!e.target.checked){sourceEpoch.current++;release?.invalidate('closure');setExported(null);setHandoff(false);setDownloaded(false);}}} />}/>
      {handoffAllowed&&<Alert severity="info">Para continuar con el expediente de esta sesión, conserva explícitamente el ZIP exacto. Descargar solamente una copia no la conserva en la sesión y no adjunta ni aprueba ningún requisito.</Alert>}
      {handoffAllowed&&<Button variant="contained" disabled={blocked||!confirmed||!!busy} onClick={()=>exported?sendExport(true):run('export','both')}>Descargar y conservar ZIP exacto en esta sesión</Button>}
      <Button variant={handoffAllowed?'outlined':'contained'} disabled={blocked || !confirmed || !!busy} onClick={() => exported?.epoch===sourceEpoch.current?downloadClosure(exported.file):run('export')}>Descargar copias verificadas y evidencia</Button>
      {release?.state.session&&<Button variant="outlined" disabled={!handoffAllowed||blocked||!confirmed||!!busy} onClick={()=>exported?sendExport():run('export','session')}>Usar ZIP verificado en expediente (sin descargar)</Button>}
      {release?.state.session&&!handoffAllowed&&<Alert severity="info">La sesión del ejemplo admite sus fuentes precargadas; una sesión de proyecto admite fuentes manuales no mezcladas con demostraciones. Carga las fuentes del contexto correcto.</Alert>}
      {handoff&&<Alert severity="success" action={<Button component={Link} to="/control-entrega" color="inherit">Siguiente: control de entrega</Button>}>ZIP exacto conservado en esta sesión. No se ejecutó ni aprobó el expediente.</Alert>}
      {downloaded && <Alert severity="success">ZIP generado. Las fuentes originales no se modificaron.{handoffAllowed&&!handoff?' La copia descargada aún no está conservada en la sesión. Usa la opción de conservar el ZIP exacto antes de continuar.':''}</Alert>}
    </Stack></Paper>}
  </Stack>;
}
