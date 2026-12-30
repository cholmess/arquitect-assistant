import {TextEncoder,TextDecoder} from 'util';
import {parseCandidateCsv,CANDIDATE_CSV_COLUMNS,CANDIDATE_CSV_TEMPLATE,CANDIDATE_CSV_CAP} from './plusCandidateCsv';
beforeAll(()=>{global.TextEncoder=TextEncoder;global.TextDecoder=TextDecoder;});
const encode=s=>Uint8Array.from(new TextEncoder().encode(s));
const row={id:'C-2',label:'Sitio Ñ',commune:'Ñuñoa',latitude:'-33.4',longitude:'-70.5',area_m2:'950.5',availability:'unknown',zoning_status:'unknown',asking_land_price_clp:'0',source_status:'operator_declared',source_note:'Nota, "propia"',source_date:'2024-02-29'};
const quote=v=>'"'+v.replace(/"/g,'""')+'"';
const line=r=>CANDIDATE_CSV_COLUMNS.map(k=>quote(r[k])).join(',');
const raw=(...r)=>encode(CANDIDATE_CSV_TEMPLATE+r.map(line).join('\r\n')+'\r\n');
test('strict quoted UTF-8 and exact values, optional blanks, explicit zero',()=>{
 expect(parseCandidateCsv(raw(row,{...row,id:'otro',label:'Sitio B',latitude:'',longitude:'',source_date:'',asking_land_price_clp:'',commune:''}))).toEqual([row,{...row,id:'otro',label:'Sitio B',latitude:'',longitude:'',source_date:'',asking_land_price_clp:'',commune:''}]);
 expect(parseCandidateCsv(encode(CANDIDATE_CSV_TEMPLATE+line(row)))).toEqual([row]);
 expect(parseCandidateCsv(encode(CANDIDATE_CSV_TEMPLATE.replace('\n','\r\n')+line(row)+'\r\n'))).toEqual([row]);
});
test.each([{id:'bad id'},{id:'=CMD'},{label:''},{label:' =1'},{label:'＝1'},{source_note:'@FORMULA'},{source_note:''},{source_note:'a\nb'},{source_status:'synthetic'},{source_status:''},{latitude:''},{latitude:'-91'},{longitude:'181'},{area_m2:'0'},{area_m2:'1e2'},{asking_land_price_clp:'1.2'},{asking_land_price_clp:'1000000000000001'},{availability:'available'},{zoning_status:'verified'},{source_date:'2023-02-29'},{source_date:'0000-01-01'},{source_date:'2024-04-31'}])('reject invalid literal row %p',change=>expect(()=>parseCandidateCsv(raw({...row,...change}))).toThrow());
test('duplicate labels and IDs including Unicode equivalent and case',()=>{
 for(const change of [{id:'c-2',label:'B'},{id:'B',label:'SITIO N\u0303'},{id:'B',label:'Sitio Ｎ̃'}])expect(()=>parseCandidateCsv(raw(row,{...row,...change}))).toThrow(/duplicado/);
});
test('bounds, malformed structure, invalid UTF8 BOM and extra/missing columns',()=>{
 for(const b of [new Uint8Array(0),new Uint8Array(CANDIDATE_CSV_CAP+1),Uint8Array.from([0xff,0xff]),encode('\uFEFF'+CANDIDATE_CSV_TEMPLATE+line(row)),encode(CANDIDATE_CSV_TEMPLATE),encode(CANDIDATE_CSV_TEMPLATE+line(row)+'\n\n'),encode(CANDIDATE_CSV_TEMPLATE+line(row)+',extra'),encode(CANDIDATE_CSV_TEMPLATE+'"unterminated'),encode(CANDIDATE_CSV_TEMPLATE+'"x"bad'),encode(CANDIDATE_CSV_TEMPLATE.replace('label','id')+line(row)),encode(CANDIDATE_CSV_TEMPLATE+line(row)+'\r'),encode(CANDIDATE_CSV_TEMPLATE+line(row)+'\0'),encode(CANDIDATE_CSV_TEMPLATE.replace('source_date','extra')+line(row))])expect(()=>parseCandidateCsv(b)).toThrow();
 const rows=Array.from({length:31},(_,i)=>({...row,id:`X${i}`,label:`Sitio ${i}`}));expect(parseCandidateCsv(raw(...rows.slice(0,30)))).toHaveLength(30);expect(()=>parseCandidateCsv(raw(...rows))).toThrow();
});
