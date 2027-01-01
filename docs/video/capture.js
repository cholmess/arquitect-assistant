// Graba las pantallas reales. node capture.js claveOficina proyecto
const {chromium}=require('playwright'),fs=require('fs');const K=JSON.parse(fs.readFileSync(process.argv[2]+'/claves.json')),PID=K.proyecto,[KEY,PID1]=fs.readFileSync(process.argv[3],'utf8').split('\n'),B='http://localhost:3000',O='assets/app/';fs.mkdirSync(O,{recursive:true});
const rect=(p,s,n=0)=>p.evaluate(([s,n])=>{const r=document.querySelectorAll(s)[n].getBoundingClientRect();return [r.x,r.y,r.width,r.height]},[s,n]);
(async()=>{const b=await chromium.launch({args:['--font-render-hinting=none']}),R={};
await Promise.all([['h',{width:1440,height:810},2],['v',{width:390,height:693},3]].map(async([f,viewport,dsf])=>{
 const c=await b.newContext({viewport,deviceScaleFactor:dsf,isMobile:f==='v',locale:'es-CL',timezoneId:'America/Santiago'});const p=await c.newPage();const r=R[f]={};
 await p.goto(B+'/recorrido',{waitUntil:'networkidle'});await p.addStyleTag({content:'*{transition:none!important;scrollbar-width:none}'});await p.evaluate(()=>document.fonts.ready);
 await p.evaluate(f=>{const h=document.querySelector('#story-changes');scrollTo(0,h.getBoundingClientRect().top+scrollY-(f==='h'?46:20))},f);await p.waitForTimeout(300);
 r.svg=await rect(p,'.change-plan svg');r.vb=await p.evaluate(()=>document.querySelector('.change-plan svg').getAttribute('viewBox'));r.rail=await rect(p,'.story-rail li');
 for(let i=0;i<3;i++){const t=p.locator('.change-views button').nth(i);await t.click();await p.mouse.move(2,2);await p.waitForTimeout(200);r['tab'+i]=await rect(p,'.change-views button',i);await p.screenshot({path:`${O}${f}_${['antes','cambio','despues'][i]}.png`});}
 const shot=async(s,n,name)=>{const l=p.locator(s).nth(n);await l.screenshot({path:`${O}${f}_${name}.png`});const x=await l.boundingBox();r[name]=[x.width,x.height];};
 await shot('.story-pay article',0,'pago');await shot('.story-note',0,'nota');
 const q=await c.newPage();await q.route('**/api/**',r=>r.continue({url:r.request().url().replace(':3000',':8001')}));await q.goto(B);const store=fs.readFileSync(process.env.REPO+'/frontend/src/components/shared/officeClient.js','utf8').match(/KEY *= *'([^']+)'/)[1];
 await q.evaluate(([k,v])=>localStorage.setItem(k,v),[store,KEY]);await q.goto(B+'/oficina/proyecto/'+PID1,{waitUntil:'networkidle'});await q.addStyleTag({content:'*{transition:none!important}'});
 await q.getByRole('button',{name:'Revisar y decidir'}).click();await q.getByRole('button',{name:/Aprobar versi/}).waitFor();await q.waitForTimeout(500);
 await q.screenshot({path:`${O}${f}_oficina.png`,fullPage:true});const bt=await q.getByRole('button',{name:/Aprobar versi/}).boundingBox();const ar=await q.locator('article.office-row').first().boundingBox();r.boton=[bt.x,bt.y,bt.width,bt.height];r.fila=[ar.x,ar.y,ar.width,ar.height];r.sy=await q.evaluate(()=>scrollY);
 if(f==='v')for(const [who,name,from] of [['Sofía Rojas','arquitecto',/^1 propuesta/],['Marta Vidal','mandante',/^Pagos/],['Pablo Reyes','constructora',/^Lo contratado/]]){const c2=await b.newContext({viewport,deviceScaleFactor:3,isMobile:true,locale:'es-CL',timezoneId:'America/Santiago'}),z=await c2.newPage();await z.goto(B);await z.evaluate(([k,v])=>localStorage.setItem(k,v),[store,K[who]]);await z.goto(B+'/oficina/proyecto/'+PID,{waitUntil:'networkidle'});await z.getByRole('heading',{name:from}).first().waitFor();await z.waitForTimeout(900);
  const y=await z.getByRole('heading',{name:from}).first().evaluate(e=>e.getBoundingClientRect().top+scrollY);await z.screenshot({path:`${O}rol_${name}.png`,fullPage:true,clip:{x:0,y:y-22,width:390,height:1150}});}
}));fs.writeFileSync(O+'rects.json',JSON.stringify(R,null,1));console.log(JSON.stringify(R));await b.close()})()
