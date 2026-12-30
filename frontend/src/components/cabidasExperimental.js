// Internal test flag only. It never asserts regulatory validity or authorizes API access.
export const cabidasEnabled = () => process.env.REACT_APP_ENABLE_CABIDAS_EXPERIMENTAL === 'true';

export const CERTIFICATE_NUMBERS = [
 ['superficie_terreno','Superficie del terreno (m²)'],
 ['altura_maxima','Altura máxima indicada (m)'],
 ['coeficiente_constructibilidad','Coeficiente de constructibilidad'],
 ['porcentaje_ocupacion','Ocupación de suelo (%)']
];
export const SCENARIO_ZONES = ['residencial','comercial','industrial','mixto'];
export const HOUSING_ZONES = ['residencial','mixto'];
const unitByField = {superficie_terreno:' m²',altura_maxima:' m',coeficiente_constructibilidad:'',porcentaje_ocupacion:'%'};
export const certificateUnit = field => unitByField[field] || '';
export const sourceLabel = source => ({certificate_extracted:'Extracción revisada',operator_declared:'Declaración del operador',unspecified:'Origen no especificado'})[source] || 'Origen no especificado';

// Human input is an explicit number without grouping. Accept decimal comma
// or point; never guess a thousands grouping or coerce boolean/covert notation.
export function numericValue(value, integer=false, max=Infinity){
 if(typeof value==='string'){
  if(!/^[0-9]+(?:[.,][0-9]+)?$/.test(value))return null;
  value=Number(value.replace(',','.'));
 }
 if(typeof value!=='number'||!Number.isFinite(value)||value<=0||value>max||(integer&&!Number.isSafeInteger(value)))return null;
 return value;
}
export function formatCabida(value,unit=''){
 if(typeof value!=='number'||!Number.isFinite(value))return 'No calculado';
 // Preserve a small nonzero input and distinguish fractions with more than
 // three decimals. No invented zeros in the exact input ledger.
 return new Intl.NumberFormat('es-CL',{maximumSignificantDigits:17}).format(value)+unit;
}

const extractionIssue=(extracted,field)=>{
 const value=extracted?.additional_data?.numeric_extraction_issues?.[field];
 return typeof value==='string'&&value?value:null;
};
export function evidenceFor(extracted,field){
 const records=extracted?.additional_data?.numeric_evidence?.[field];
 if(!Array.isArray(records))return [];
 return records.filter(x=>x&&typeof x==='object'&&typeof x.literal==='string'&&
  ['parsed','unresolved'].includes(x.status)&&['pdf_text','ocr','text'].includes(x.method)&&
  (x.page===null||Number.isSafeInteger(x.page)&&x.page>0));
}
const extractedValue=(extracted,field)=>{
 const max=field==='porcentaje_ocupacion'?100:Infinity;
 const n=numericValue(extracted?.[field],false,max), evidence=evidenceFor(extracted,field);
 if(extractionIssue(extracted,field)||evidence.some(e=>e.status==='unresolved'||numericValue(e.value,false,max)!==n))return null;
 return n;
};
export const initialReview=extracted=>Object.fromEntries(CERTIFICATE_NUMBERS.map(([field])=>[field,extractedValue(extracted,field)??'']));
export function fieldReview(extracted,reviewed,field){
 const max=field==='porcentaje_ocupacion'?100:Infinity;
 const value=numericValue(reviewed?.[field],false,max);
 const original=extractedValue(extracted,field), issue=extractionIssue(extracted,field);
 const evidence=evidenceFor(extracted,field);
 const source=value===null?null:original!==null&&value===original?'certificate_extracted':'operator_declared';
 const error=value!==null?'':reviewed?.[field]===''||reviewed?.[field]==null?'Falta declarar un valor.':field==='porcentaje_ocupacion'?'Debe ser un número superior a 0 y hasta 100.':'Debe ser un número positivo sin separador de miles.';
 return {value,original,issue,evidence,source,error};
}
export function scenarioReview(scenario){
 const floors=numericValue(scenario.floors,true),floorHeight=numericValue(scenario.floor_height_m),zone=scenario.zone_type,
       dwellingArea=HOUSING_ZONES.includes(zone)?numericValue(scenario.min_dwelling_area):null;
 return {
  floors:floors===null?'Ingresa un número entero positivo.':'',
  floor_height_m:floorHeight===null?'Ingresa una altura positiva.':'',
  zone_type:!SCENARIO_ZONES.includes(zone)?'Selecciona el uso del escenario.':'',
  min_dwelling_area:HOUSING_ZONES.includes(zone)&&dwellingArea===null?'Ingresa una superficie positiva por vivienda.':''
 };
}

// Keep bounded, literal numeric evidence only. If the extraction has too many
// observations, record that explicitly rather than silently selecting a subset.
export function reportableEvidence(extracted){
 const source=extracted?.additional_data;
 if(!source||typeof source!=='object')return null;
 const out={}, numeric_evidence={}, evidence_omitted={};
 for(const [field] of CERTIFICATE_NUMBERS){
  const rows=source.numeric_evidence?.[field];
  if(!Array.isArray(rows)||!rows.length)continue;
  const records=evidenceFor(extracted,field);
  if(rows.length>12||records.length!==rows.length||records.some(r=>r.literal.length>512||
    (r.value!==null&&(typeof r.value!=='number'||!Number.isFinite(r.value))))){
   evidence_omitted[field]=true;
   continue;
  }
  numeric_evidence[field]=records.map(({page,method,literal,status,value,candidate_value,candidate_unit})=>({page,method,literal,status,value,
   ...(typeof candidate_value==='number'&&Number.isFinite(candidate_value)?{candidate_value}:{}),
   ...(typeof candidate_unit==='string'&&candidate_unit.length<=64?{candidate_unit}:{})}));
 }
 if(Object.keys(numeric_evidence).length)out.numeric_evidence=numeric_evidence;
 if(Object.keys(evidence_omitted).length)out.evidence_omitted=evidence_omitted;
 if(typeof source.document_sha256==='string'&&/^[a-f0-9]{64}$/.test(source.document_sha256))out.document_sha256=source.document_sha256;
 if(typeof source.extraction_scope==='string'&&source.extraction_scope.length<=512)out.extraction_scope=source.extraction_scope;
 return Object.keys(out).length?out:null;
}

export function createCabidaRequest(extracted, reviewed, scenario) {
 if (!extracted || !reviewed) throw Error('Revisa los datos del certificado antes de calcular.');
 const certificate_data={...extracted};
 // Raw OCR text and other extraction payloads are not sent back to the API.
 delete certificate_data.raw_text; delete certificate_data.additional_data;
 const evidence=reportableEvidence(extracted);
 if(evidence)certificate_data.additional_data=evidence;
 const input_sources={};
 for(const [field,label] of CERTIFICATE_NUMBERS){
  const {value,source,error}=fieldReview(extracted,reviewed,field);
  if(error)throw Error(label+': '+error);
  input_sources[field]=source;
  certificate_data[field]=value;
 }
 const errors=scenarioReview(scenario);
 const first=Object.values(errors).find(Boolean);
 if(first)throw Error(first);
 const zone_type=scenario.zone_type;
 const request={certificate_data,floors:numericValue(scenario.floors,true),floor_height_m:numericValue(scenario.floor_height_m),zone_type,input_sources};
 if(HOUSING_ZONES.includes(zone_type))request.min_dwelling_area=numericValue(scenario.min_dwelling_area);
 return request;
}

export const reportFromCabidaRequest=({certificate_data,...parameters})=>({certificate_data,parameters});

export function isPreliminaryCabida(result){
 return result?.compliance_status==='ESTIMACION_PRELIMINAR'&&result.professional_approval===false&&result.zoning_compliance_verified===false;
}

// The actual response must be complete and tied to the snapshot we sent.
// This checks the contract and internal consistency, not local planning law.
export function matchesCabidaRequest(result,request){
 if(!isPreliminaryCabida(result)||!request)return false;
 const c=request.certificate_data;
 if(!c||result.total_surface!==c.superficie_terreno||result.max_height!==c.altura_maxima||
    result.requested_floors!==request.floors||result.floor_height_m!==request.floor_height_m||
    result.zone_type!==request.zone_type||(result.source_zone??null)!==(c.zona??null)||
    (result.min_dwelling_area??null)!==(request.min_dwelling_area??null))return false;
 if(CERTIFICATE_NUMBERS.some(([field])=>result.input_sources?.[field]!==request.input_sources?.[field]))return false;
 const numericFields=['constructibility_limit_surface','max_occupation_surface','occupation_floor_limit_surface','max_building_surface','constructibility_utilization'];
 if(numericFields.some(key=>typeof result[key]!=='number'||!Number.isFinite(result[key])||result[key]<0))return false;
 if(!Number.isSafeInteger(result.allowed_floors)||result.allowed_floors<0||result.allowed_floors>request.floors)return false;
 if(result.max_building_surface!==Math.min(result.constructibility_limit_surface,result.occupation_floor_limit_surface)||result.constructibility_utilization>100)return false;
 if(HOUSING_ZONES.includes(request.zone_type)){
  if(!Number.isSafeInteger(result.dwelling_units_max)||result.dwelling_units_max<0)return false;
 }else if(result.dwelling_units_max!==null)return false;
 if(!Array.isArray(result.limitations)||!result.limitations.length||result.limitations.some(x=>typeof x!=='string'||!x))return false;
 return true;
}
