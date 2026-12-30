import {cabidasEnabled,createCabidaRequest,isPreliminaryCabida,reportFromCabidaRequest,initialReview,fieldReview,reportableEvidence,numericValue} from './cabidasExperimental';

const extracted={rol:'DEMO',superficie_terreno:1250.5,altura_maxima:24,coeficiente_constructibilidad:2,porcentaje_ocupacion:60,raw_text:'private document text'};
const scenario={floors:'3',floor_height_m:'3.2',zone_type:'residencial',min_dwelling_area:'40'};
test('no commercial opt-in unless explicit exact build flag',()=>{
 const prev=process.env.REACT_APP_ENABLE_CABIDAS_EXPERIMENTAL;
 try{delete process.env.REACT_APP_ENABLE_CABIDAS_EXPERIMENTAL;expect(cabidasEnabled()).toBe(false);
 process.env.REACT_APP_ENABLE_CABIDAS_EXPERIMENTAL='1';expect(cabidasEnabled()).toBe(false);
 process.env.REACT_APP_ENABLE_CABIDAS_EXPERIMENTAL='true';expect(cabidasEnabled()).toBe(true);}
 finally{if(prev==null)delete process.env.REACT_APP_ENABLE_CABIDAS_EXPERIMENTAL;else process.env.REACT_APP_ENABLE_CABIDAS_EXPERIMENTAL=prev;}
});
test('request includes operator-reviewed actual inputs, provenance, no fabricated defaults or raw text',()=>{
 const req=createCabidaRequest(extracted,{...extracted,altura_maxima:'21',coeficiente_constructibilidad:'1.7',porcentaje_ocupacion:'55'},scenario);
 expect(req.certificate_data).toEqual({rol:'DEMO',superficie_terreno:1250.5,altura_maxima:21,coeficiente_constructibilidad:1.7,porcentaje_ocupacion:55});
 expect(req.input_sources).toEqual({superficie_terreno:'certificate_extracted',altura_maxima:'operator_declared',coeficiente_constructibilidad:'operator_declared',porcentaje_ocupacion:'operator_declared'});
 expect(req).toMatchObject({floors:3,floor_height_m:3.2,zone_type:'residencial',min_dwelling_area:40});
 expect(reportFromCabidaRequest(req)).toEqual({certificate_data:req.certificate_data,parameters:{floors:3,floor_height_m:3.2,zone_type:'residencial',min_dwelling_area:40,input_sources:req.input_sources}});
});
test.each(['','0','-1','NaN','Infinity'] )('fails closed when coefficient is %s',value=>{
 expect(()=>createCabidaRequest(extracted,{...extracted,coeficiente_constructibilidad:value},scenario)).toThrow();
});
test('no fabricated height or floor defaults, valid occupancy and whole floors only',()=>{
 for(const invalid of [{floors:''},{floors:'2.5'},{floor_height_m:''},{zone_type:'inventada'},{min_dwelling_area:''}])expect(()=>createCabidaRequest(extracted,extracted,{...scenario,...invalid})).toThrow();
 expect(()=>createCabidaRequest(extracted,{...extracted,porcentaje_ocupacion:'101'},scenario)).toThrow();
 expect(createCabidaRequest(extracted,extracted,{...scenario,zone_type:'comercial',min_dwelling_area:''})).not.toHaveProperty('min_dwelling_area');
});
test('does not interpret old APROBADO or incomplete disclaimers as valid preliminary result',()=>{
 expect(isPreliminaryCabida({compliance_status:'APROBADO'})).toBe(false);
 expect(isPreliminaryCabida({compliance_status:'ESTIMACION_PRELIMINAR'})).toBe(false);
 expect(isPreliminaryCabida({compliance_status:'ESTIMACION_PRELIMINAR',professional_approval:true,zoning_compliance_verified:false})).toBe(false);
 expect(isPreliminaryCabida({compliance_status:'ESTIMACION_PRELIMINAR',professional_approval:false,zoning_compliance_verified:false})).toBe(true);
});

test('ambiguous evidence abstains even if a stale numeric value was supplied, supports explicit comma decimals',()=>{
 const data={...extracted,additional_data:{numeric_evidence:{altura_maxima:[{page:2,method:'pdf_text',status:'unresolved',literal:'Altura | 30',value:null,candidate_value:30}]}}};
 expect(initialReview(data).altura_maxima).toBe('');
 expect(fieldReview(data,{altura_maxima:'30'},'altura_maxima').source).toBe('operator_declared');
 expect(numericValue('1,75')).toBe(1.75);
 expect(numericValue('1.250,5')).toBeNull();
 expect(numericValue('0x10')).toBeNull();
 const request=createCabidaRequest(data,{...data,altura_maxima:'30'},scenario);
 expect(request.input_sources.altura_maxima).toBe('operator_declared');
 expect(request.certificate_data.additional_data.numeric_evidence.altura_maxima[0].candidate_value).toBe(30);
 expect(request.certificate_data).not.toHaveProperty('raw_text');
});
test('over-limit evidence is explicitly omitted, not selected or truncated',()=>{
 const row={page:1,method:'pdf_text',status:'parsed',value:24,literal:'Altura máxima: 24 m'};
 const data={...extracted,additional_data:{numeric_evidence:{altura_maxima:Array(13).fill(row)},raw_text:'secret',document_sha256:'a'.repeat(64)}};
 expect(reportableEvidence(data)).toEqual({evidence_omitted:{altura_maxima:true},document_sha256:'a'.repeat(64)});
});
