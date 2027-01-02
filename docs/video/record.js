// Graba la aplicación en uso, en tiempo real: node record.js h|v carpeta-de-trabajo
// Guarda cada cuadro con su hora y las acciones (punteros y momentos), sin acelerar nada.
const {chromium}=require('playwright'),fs=require('fs');const [,,F,T]=process.argv,V=F==='v',[S,P,A]=fs.readFileSync(T+'/key','utf8').trim().split('\n'),B='http://localhost:'+(process.env.PORT_WEB||3000),O=`assets/vivo/${F}/`;
fs.rmSync(O,{recursive:true,force:true});fs.mkdirSync(O,{recursive:true});
const view=V?{width:390,height:1900}:{width:1440,height:1800},dsf=V?2.6:2;
(async()=>{const b=await chromium.launch({args:['--font-render-hinting=none','--force-device-scale-factor='+dsf]}),log={frames:[],acts:[],view,dsf};let n=0;
const open=async(k,who)=>{const c=await b.newContext({viewport:null,locale:'es-CL',timezoneId:'America/Santiago'});const p=await c.newPage();p.setDefaultTimeout(40000);const s=await c.newCDPSession(p);await s.send('Emulation.setDeviceMetricsOverride',{...view,deviceScaleFactor:dsf,mobile:V});
 await p.addInitScript(()=>addEventListener('DOMContentLoaded',()=>{const s=document.createElement('style');s.textContent='.change-plan svg{max-height:600px!important}*{caret-color:#1b1d1f}';document.head.append(s)}));
 await p.goto(B);await p.evaluate(k=>localStorage.setItem('edivetra:oficina',k),k);await p.goto(B+'/oficina/proyecto/'+P,{waitUntil:'networkidle'});await p.evaluate(()=>document.fonts.ready);
 s.on('Page.screencastFrame',e=>{const f=`${String(n++).padStart(4,'0')}.jpg`;fs.writeFileSync(O+f,Buffer.from(e.data,'base64'));log.frames.push([e.metadata.timestamp,f,who]);s.send('Page.screencastFrameAck',{sessionId:e.sessionId}).catch(()=>{})});
 await s.send('Page.startScreencast',{format:'jpeg',quality:90,everyNthFrame:1});await p.waitForTimeout(500);return{p,s,c}};
const mark=(name,x={})=>log.acts.push({t:Date.now()/1000,name,...x});
const click=async(p,l,name)=>{await l.scrollIntoViewIfNeeded();await p.waitForTimeout(60);const r=await l.boundingBox();mark(name,{x:r.x+r.width/2,y:r.y+r.height/2+await p.evaluate(()=>scrollY)*0,sy:await p.evaluate(()=>scrollY)});await l.click()};
const wait=(p,ms)=>p.waitForTimeout(ms);
const a=await open(A,'ana'),p=a.p;mark('inicio');await wait(p,900);
await click(p,p.getByRole('button',{name:'Proponer un cambio'}),'proponer');await wait(p,900);
const inp=p.getByLabel('Modelo con tus cambios'),btn=p.locator('.office-file label');{const r=await btn.boundingBox();mark('elegir',{x:r.x+r.width/2,y:r.y+r.height/2,sy:await p.evaluate(()=>scrollY)})}
await wait(p,120);await inp.setInputFiles(T+'/o/casa-los-robles-ventana.ifc');await wait(p,900);
for(const [l,v] of [['Qué cambiaste','Ventana del estar hasta la esquina'],['Por qué','Ver el jardín completo'],['Quién lo pidió','Mandante'],['Días de plazo','6']]){const f=p.getByLabel(l);await click(p,f,'campo');await f.pressSequentially(v,{delay:24});await wait(p,150)}
await wait(p,500);await click(p,p.getByRole('button',{name:'Enviar propuesta'}),'enviar');
await p.getByRole('heading',{name:'1 propuesta por aprobar'}).waitFor();mark('comparado');await p.locator('.change-plan svg').first().waitFor();mark('dibujado');{const r=await p.locator('.change-plan').first().boundingBox();log.plan=[r.x,r.y,r.width,r.height]}
await p.getByText('Cambian las láminas').waitFor();mark('laminas');{const r=await p.locator('.office-sheets').first().boundingBox();log.sheets=[r.x,r.y,r.width,r.height]}await wait(p,1500);await a.s.send('Page.stopScreencast');await wait(p,200);
const q0=await open(S,'sofia'),q=q0.p;mark('socia');await wait(q,700);await click(q,q.getByRole('button',{name:'Revisar y decidir'}),'revisar');const ok=q.getByRole('button',{name:'Aprobar versión 2'});await ok.waitFor();await wait(q,900);await click(q,ok,'aprobar');
await q.getByRole('heading',{name:'Versión vigente: 2'}).waitFor();mark('aprobada');await wait(q,1000);await click(q,q.getByRole('button',{name:'Dibujar sus planos'}),'dibujar');await q.waitForURL('**/juego');
await q.getByText('Lámina 1 de 7').waitFor();mark('siete');await q.getByText('Lámina 1 de 21').waitFor();mark('todas');await wait(q,1500);
for(const c of ['A-04','A-06','EL-01','A-01']){const l=q.locator('button:visible',{has:q.locator(`b:text-is("${c}")`)}).first();await click(q,l,'ver '+c);await wait(q,1300)}
{const r=await q.getByRole('button',{name:'Descargar todo'}).boundingBox();mark('descargar',{x:r.x+r.width/2,y:r.y+r.height/2})}await wait(q,800);await q0.s.send('Page.stopScreencast');
await b.close();const t0=log.acts[0].t;log.acts.forEach(x=>x.t=+(x.t-t0).toFixed(3));log.frames.forEach(x=>x[0]=+(x[0]-t0).toFixed(3));fs.writeFileSync(O+'log.json',JSON.stringify(log));console.log(F,log.frames.length,'cuadros');for(const x of log.acts)console.log(x.t,x.name,x.x|0,x.y|0,x.sy||'');console.log(log.plan,log.sheets)})()
