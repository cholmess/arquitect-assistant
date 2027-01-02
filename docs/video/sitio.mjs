// Mide con el motor la propuesta ya ajustada en la grabación y la guarda para el volumen final. REPO=ruta node sitio.mjs (motor en :8000)
import fs from 'fs';
const src=fs.readFileSync(process.env.REPO+'/frontend/src/components/sitedesign/siteDesignState.js','utf8').replace(/import .*\n/,'');
const {VINA,placed}=await import('data:text/javascript,'+encodeURIComponent(src));
const post=async(path,body)=>{const r=await fetch('http://localhost:8000/api/v1/site-design/'+path,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});if(!r.ok)throw Error(path+' '+r.status);return r.json()};
const a=await post('chat',{messages:[{role:'user',text:VINA.text}],brief:VINA.brief,options:[],chosen:null}),l=placed(a.options[0].buildings);
l[1].x+=1.4;l[1].y-=.8; // suma de los dos movimientos de record2.js
const after=await post('evaluate',{brief:a.brief,buildings:l});
fs.mkdirSync('assets/vina',{recursive:true});fs.writeFileSync('assets/vina/sitio.json',JSON.stringify({lot:a.brief.lot,streets:a.brief.edges.map(e=>e.kind==='calle'),after}));
console.log(after.parking.total,'estacionamientos');
