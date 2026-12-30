import {cabidasEnabled,createCabidaRequest,isPreliminaryCabida,reportFromCabidaRequest} from './cabidasExperimental';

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
