import {createPlanarRequest} from './CabidaPlanarCuts';

const values={width:'30',depth:'40',street:'20',front:'0',angle:'70',setback:'0',cuts:'3;6;9',
 openings:'without_openings',parcelRef:'Terreno sintético',parcelDate:'2026-10-02',ruleRef:'Regla sintética',ruleDate:'2026-10-02'};
test('requires explicit scope and does not infer missing conditions',()=>{
 expect(()=>createPlanarRequest(values,false)).toThrow();
 expect(()=>createPlanarRequest({...values,openings:''},true)).toThrow();
 expect(()=>createPlanarRequest({...values,cuts:'3;2'},true)).toThrow();
 expect(createPlanarRequest(values,true)).toMatchObject({scope_confirmed:true,front_setback_m:0,parcel_width_m:30,height_cuts_m:[3,6,9],left:{openings:'without_openings',local_min_setback_m:0}});
});
