// What the plans screen draws from one model, in the order of the package. A new
// engine that answers with the same kind of package only needs an entry here.
export const PLAN_SETS=[
  {id:'arquitectura',name:'arquitectura',url:'/api/v1/drawing-set/generate',pdf:'juego-completo.pdf',table:'superficies.csv',
    working:'Dibujando la arquitectura. Una casa tarda segundos; un edificio, un par de minutos.',fallback:'No se pudo dibujar la arquitectura.',options:({propose,...own})=>own},
  {id:'especialidades',name:'especialidades',url:'/api/v1/specialty-set/generate',pdf:'especialidades.pdf',table:'cubicacion.csv',model:'instalaciones-propuestas.ifc',
    working:'Dibujando la estructura y las instalaciones.',fallback:'No se pudieron dibujar las especialidades.',options:({sections,dimensions,occupancy,site,...shared})=>shared},
];
export const optionsFor=(set,options)=>JSON.stringify(set.options(options));

// Every sheet of every finished set, in reading order, under the title it is listed by.
export function sheetGroups(sets){
  const groups=[];
  for(const {id} of PLAN_SETS){
    const pack=sets[id]?.pack;
    for(const sheet of pack?.sheets||[]){
      const title=sheet.specialty_title||'Arquitectura',last=groups[groups.length-1],item={...sheet,set:id,key:`${id}/${sheet.code}`,manifest:pack.manifest};
      if(last?.title===title)last.sheets.push(item);else groups.push({title,sheets:[item]});
    }
  }
  return groups;
}
