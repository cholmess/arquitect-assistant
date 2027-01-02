// Graba el recorrido «Desde el terreno» con el lote de Viña: node record2.js h|v [corto]
// Cada cuadro lleva su hora. Mientras se dibujan las láminas se guardan pocos cuadros, para no frenar el motor.
const {chromium}=require('playwright'),fs=require('fs');const [,,F,SHORT]=process.argv,V=F==='v',B='http://localhost:3000',O=`assets/vina/${F}/`;
fs.rmSync(O,{recursive:true,force:true});fs.mkdirSync(O,{recursive:true});
const view=V?{width:390,height:2700}:{width:1440,height:1800},dsf=V?2.6:2;
(async()=>{const b=await chromium.launch({args:['--font-render-hinting=none','--force-device-scale-factor='+dsf]}),log={frames:[],acts:[],boxes:{},view,dsf};let n=0;
const c=await b.newContext({viewport:null,locale:'es-CL',timezoneId:'America/Santiago'}),p=await c.newPage();p.setDefaultTimeout(60000);const s=await c.newCDPSession(p);await s.send('Emulation.setDeviceMetricsOverride',{...view,deviceScaleFactor:dsf,mobile:V});
const mark=(name,x={})=>log.acts.push({t:Date.now()/1000,name,...x}),wait=ms=>p.waitForTimeout(ms);
const box=async(k,l)=>{const r=await l.boundingBox();log.boxes[k]=r&&[r.x,r.y,r.width,r.height]};
const click=async(l,name)=>{await l.scrollIntoViewIfNeeded();await wait(60);const r=await l.boundingBox();mark(name,{x:r.x+r.width/2,y:r.y+r.height/2});await l.click()};
const save=()=>{const t0=log.acts[0].t,L=structuredClone(log);L.acts.forEach(x=>x.t=+(x.t-t0).toFixed(3));(L.drag||[]).forEach(x=>x[0]=+(x[0]-t0).toFixed(3));L.frames.forEach(x=>x[0]=+(x[0]-t0).toFixed(3));fs.writeFileSync(O+'log.json',JSON.stringify(L));return L};
try{
await p.goto(B+'/desde-terreno',{waitUntil:'networkidle'});await p.evaluate(()=>document.fonts.ready);
s.on('Page.screencastFrame',e=>{const f=`${String(n++).padStart(4,'0')}.jpg`;fs.writeFileSync(O+f,Buffer.from(e.data,'base64'));log.frames.push([e.metadata.timestamp,f]);s.send('Page.screencastFrameAck',{sessionId:e.sessionId}).catch(()=>{})});
const cast=k=>s.send('Page.startScreencast',{format:'jpeg',quality:88,everyNthFrame:k}),cut=()=>s.send('Page.stopScreencast');
await cast(1);await wait(500);mark('inicio');await box('talk',p.locator('.talk'));await wait(1300);
await click(p.getByRole('button',{name:'Concurso real en Viña del Mar'}),'encargo');
await p.locator('.lot-plan').first().waitFor();mark('lote');await box('plan0',p.locator('.lot-plan').first());
await p.locator('.design-tabs button').nth(2).waitFor();mark('propuestas');await box('plan',p.locator('.lot-plan').first());await box('tabs',p.locator('.design-tabs'));await box('list',p.locator('.talk-list'));await wait(2600);
for(const i of [1,2,0]){await click(p.locator('.design-tabs button').nth(i),'propuesta '+(i+1));await wait(i?2000:1400)}
const bl=p.getByRole('button',{name:/^Edificio B/}),ppm=await p.locator('.lot-plan').first().evaluate(e=>e.getScreenCTM().a);log.ppm=ppm;log.counts=[await p.locator('.design-tabs button').first().innerText()];
// Dos intentos del arquitecto, en metros: uno que no alcanza y otro que mejora la propuesta.
for(const [k,mx,my,rest] of [['1',-4,6,2600],['2',5.4,-6.8,2800]]){const r=await bl.locator('polygon').boundingBox(),x=r.x+r.width/2,y=r.y+r.height/2,dx=mx*ppm,dy=-my*ppm;mark('tomar '+k,{x,y});await p.mouse.move(x,y);await p.mouse.down();for(let i=1;i<=30;i++){const q=i/30,e=q*q*(3-2*q);await p.mouse.move(x+dx*e,y+dy*e);log.drag=(log.drag||[]).concat([[Date.now()/1000,x+dx*e,y+dy*e]]);await wait(28)}await p.mouse.up();mark('soltar '+k,{x:x+dx,y:y+dy});
 await p.waitForTimeout(60);await p.getByText('Midiendo de nuevo.').waitFor({state:'hidden'});mark('medido '+k);log.counts.push(await p.locator('.design-tabs button').first().innerText());await wait(rest)}
log.table=await p.locator('.design-table').innerText();await box('table',p.locator('.design-table'));
await click(p.getByRole('button',{name:'Elegir esta propuesta'}),'elegir');await wait(1200);
await click(p.getByLabel('Dibujar',{exact:true}),'lista');await wait(700);await click(p.getByRole('option',{name:/Edificio B/}),'edificio B');await wait(900);await box('go',p.locator('.design-go'));
if(!SHORT){await click(p.getByRole('button',{name:'Hacer los planos'}),'planos');await wait(3500);await cut();await cast(150);
await p.getByText(/Lámina 1 de \d+/).waitFor({timeout:320000});mark('laminas');await cut();await cast(1);log.total=await p.getByText(/Lámina 1 de \d+/).innerText();await wait(1800);await box('list2',p.locator('button:visible',{has:p.locator('b:text-is("A-01")')}).first());
for(const k of ['A-06','A-15','A-16','A-01']){await click(p.locator('button:visible',{has:p.locator(`b:text-is("${k}")`)}).first(),'ver '+k);await wait(2200)}}
}catch(e){console.log('ERR',e.message);await p.screenshot({path:'/tmp/err_'+F+'.png'})}
const L=save();await b.close();console.log(F,L.frames.length);for(const a of L.acts)console.log(a.t,a.name,a.x|0,a.y|0);console.log(L.boxes,L.counts,L.total,L.ppm);console.log(L.table)})()
