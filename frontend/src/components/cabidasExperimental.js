// Internal test flag only. It never asserts regulatory validity or authorizes API access.
export const cabidasEnabled = () => process.env.REACT_APP_ENABLE_CABIDAS_EXPERIMENTAL === 'true';

export const CERTIFICATE_NUMBERS = [
 ['superficie_terreno','Superficie del terreno (m²)'],
 ['altura_maxima','Altura máxima indicada (m)'],
 ['coeficiente_constructibilidad','Coeficiente de constructibilidad'],
 ['porcentaje_ocupacion','Ocupación de suelo (%)']
];

export function createCabidaRequest(extracted, reviewed, scenario) {
 if (!extracted || !reviewed) throw Error('Revisa los datos del certificado antes de calcular.');
 const numeric = (value,label,integer=false,max=Infinity) => {
  // Empty is not zero. Spanish decimals are entered using the numeric input.
  if (value === '' || value == null || typeof value === 'boolean') throw Error('Falta '+label+'.');
  const n = Number(value);
  if (!Number.isFinite(n) || n<=0 || n>max || (integer&&!Number.isInteger(n))) throw Error('Valor inválido: '+label+'.');
  return n;
 };
 const certificate_data={...extracted};
 // The API only needs reviewed literals and identifying fields, not full raw OCR text.
 delete certificate_data.raw_text; delete certificate_data.additional_data;
 const input_sources={};
 for(const [field,label] of CERTIFICATE_NUMBERS){
  const value=numeric(reviewed[field],label,false,field==='porcentaje_ocupacion'?100:Infinity);
  input_sources[field]=extracted[field]!=null&&Number(extracted[field])===value?'certificate_extracted':'operator_declared';
  certificate_data[field]=value;
 }
 const zone_type=scenario.zone_type;
 if(!['residencial','comercial','industrial','mixto'].includes(zone_type))throw Error('Selecciona el uso de escenario.');
 const request={certificate_data,floors:numeric(scenario.floors,'Número de pisos',true),floor_height_m:numeric(scenario.floor_height_m,'Altura por piso'),zone_type,input_sources};
 if(['residencial','mixto'].includes(zone_type))request.min_dwelling_area=numeric(scenario.min_dwelling_area,'Superficie bruta supuesta por vivienda');
 return request;
}

export const reportFromCabidaRequest=({certificate_data,...parameters})=>({certificate_data,parameters});

export function isPreliminaryCabida(result){
 return result?.compliance_status==='ESTIMACION_PRELIMINAR'&&result.professional_approval===false&&result.zoning_compliance_verified===false;
}
