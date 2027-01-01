// Labels for people, ids for the API. Colours match the PDF the compiler prints
// (PDF_COLORS in backend/app/core/plan_compiler.py), so screen and sheet agree.
export const DISCIPLINES=[
  ['arquitectura','Arquitectura','#1b1d1f'],['estructura','Estructura','#cc1a1a'],['electricidad','Electricidad','#b86800'],
  ['alcantarillado','Alcantarillado','#1f3fbf'],['agua_potable','Agua potable','#007a9e'],['hvac','Climatización (HVAC)','#1a801a'],
  ['calefaccion','Calefacción','#b3400d'],['ventilacion','Ventilación','#007359'],['gas','Gas','#8c5914'],
  ['telecomunicaciones','Telecomunicaciones','#5926a6'],['residuos','Residuos','#991a99'],['aguas_lluvias','Aguas lluvias','#1a6699'],
  ['incendios','Protección contra incendios','#cc1a1a'],['otra','Otra','#8b9093'],
].map(([id,label,color])=>({id,label,color}));
const byId=new Map(DISCIPLINES.map(d=>[d.id,d]));
export const disciplineLabel=id=>byId.get(id)?.label||id;
export const disciplineColor=id=>byId.get(id)?.color||'#1b1d1f';
