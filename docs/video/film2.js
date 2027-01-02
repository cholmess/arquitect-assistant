// Segundo video: del terreno a los planos, con el lote de Viña. Todo número de la aplicación sale de la grabación.
const V=new URLSearchParams(location.search).get('f')==='v',W=V?1080:1920,H=V?1920:1080,M=V?80:120;
const INK='#1b1d1f',RED='#d8321f',YEL='#f2c200',YL='#a37a00';
const $=(tag,css={},html='',parent=stage)=>{const e=document.createElement(tag);Object.assign(e.style,css);if(html)e.innerHTML=html;parent.append(e);return e};
const stage=document.getElementById('stage'),px=v=>v+'px',pick=(h,v)=>V?v:h;
const json=u=>fetch(u).then(r=>r.json()),cl=(x,a=0,b=1)=>Math.min(b,Math.max(a,x));
// Curvas
const bez=(x1,y1,x2,y2)=>x=>{if(x<=0)return 0;if(x>=1)return 1;let a=0,b=1,t=x;const f=(t,p,q)=>3*(1-t)*(1-t)*t*p+3*(1-t)*t*t*q+t*t*t;for(let i=0;i<22;i++){t=(a+b)/2;f(t,x1,x2)<x?a=t:b=t}return f(t,y1,y2)};
const out=bez(.16,1,.3,1),io=bez(.76,0,.18,1),inn=bez(.6,0,.9,.3),soft=bez(.45,0,.2,1),lin=x=>x;
const k=(t,a,b,e=io)=>e(cl((t-a)/(b-a))),mix=(a,b,p)=>a+(b-a)*p;
const [brand,site,rec]=await Promise.all(['assets/brand.json','assets/vina/sitio.json',`assets/vina/${V?'v':'h'}/log.json`].map(json));
// Texto que sube desde su línea de base y se va hacia arriba.
const texts=[];let D=0,wait=[];const add=f=>{const d=D;texts.push(t=>f(t-d))}; // D corre en el tiempo cada escena
function txt(lines,{x=M,y,size,cls='',a,b=1e9,step=.09,dur=.85,parent=stage,right=false,style={}}){
  const e=$('div',{top:px(y),fontSize:px(size),...(right?{right:px(W-x),textAlign:'right'}:{left:px(x)}),...style},[].concat(lines).map(l=>`<span class="l"><span>${l}</span></span>`).join(''),parent);e.className='t '+cls;
  const sp=[...e.querySelectorAll('.l>span')];add(t=>{const on=t>a-.02&&t<b+.6;e.style.display=on?'':'none';if(on)sp.forEach((s,i)=>{const p=k(t,a+i*step,a+i*step+dur,out),q=k(t,b+i*.04,b+i*.04+.42,inn);s.style.transform=`translateY(${(1-p)*125-q*125}%)`})});return e}
const scene=(a,b,css={})=>{const e=$('div',css);e.className='sc';add(t=>e.style.display=t>=a&&t<b?'':'none');return e};

const cover=(a,color)=>{const e=$('div',{inset:0,background:color});add(t=>{e.style.display=t>=a?'':'none';e.style.clipPath=`inset(${100-100*k(t,a,a+.75,io)}% 0 0 0)`});return e};

const arrow=V?`<div style="width:84px;height:84px;margin:-42px;border-radius:50%;background:rgba(27,29,31,.28);border:3px solid rgba(27,29,31,.55)"></div>`:`<svg width="44" height="52" viewBox="0 0 22 26"><path d="M1 1v19l5-4.6 3.3 7.8 3.6-1.5-3.3-7.6H17z" fill="#1b1d1f" stroke="#fff" stroke-width="1.6"/></svg>`;
const press=(t,at)=>1-.18*(k(t,at-.1,at,lin)-k(t,at,at+.18,lin));

const num=(x,d=0)=>x.toLocaleString('es-CL',{minimumFractionDigits:d,maximumFractionDigits:d});
const lot=site.lot,mid=[38.5,72.4],pts=(l,z,c)=>l.map(([x,y])=>`${z.sx+(x-c[0])*z.p} ${z.sy-(y-c[1])*z.p}`);
const svg=(parent,html)=>{const d=$('div',{inset:0},`<svg width="${W}" height="${H}" viewBox="0 0 ${W} ${H}" xmlns="http://www.w3.org/2000/svg">${html}</svg>`,parent);d.className='abs';return d.firstChild};
// Línea del antejardín: los lados con calle, corridos 3 m hacia adentro.
const inset=m=>{const out=[],n=lot.length;let run=[];for(let i=0;i<n;i++)if(site.streets[i])run.push(i);
  const nrm=i=>{const a=lot[i],b=lot[(i+1)%n],l=Math.hypot(b[0]-a[0],b[1]-a[1]);return[-(b[1]-a[1])/l,(b[0]-a[0])/l]};
  run.forEach((i,k)=>{const a=lot[i],q=nrm(i),p=k?nrm(run[k-1]):q,v=[q[0]+p[0],q[1]+p[1]],d=2/(v[0]**2+v[1]**2);out.push([a[0]+v[0]*d*m,a[1]+v[1]*d*m]);if(k===run.length-1){const b=lot[(i+1)%n];out.push([b[0]+q[0]*m,b[1]+q[1]*m])}});return out};

// ========== 1. El terreno ==========
const Z1=pick({sx:1390,sy:540,p:6.1},{sx:540,sy:1300,p:7.1}),s1=scene(0,10.6);
const g1=svg(s1,`<path d="M${pts(lot,Z1,mid).join('L')}Z" fill="rgba(255,255,255,.05)" stroke="none" class="fl"/><path d="M${pts(lot,Z1,mid).join('L')}Z" fill="none" stroke="#fff" stroke-width="3" stroke-linejoin="round" pathLength="1" stroke-dasharray="1.001" class="ln"/>`);
txt(['Todo parte','con un terreno.'],{y:pick(236,250),size:pick(118,138),cls:'w',a:.35,b:4.5,parent:s1});
txt(['6.406 m²','en Viña del Mar.'],{y:pick(236,250),size:pick(118,128),cls:'w',a:5,b:9.5,parent:s1});
txt(pick('Un concurso público pide 120 departamentos.',['Un concurso público pide','120 departamentos.']),{y:pick(540,540),size:pick(36,46),cls:'w',a:5.8,b:9.5,parent:s1,style:{letterSpacing:'-.015em',opacity:.72,lineHeight:1.2}});
add(t=>{if(t>10.6)return;g1.querySelector('.ln').setAttribute('stroke-dashoffset',1-k(t,.1,3,soft));g1.querySelector('.fl').style.opacity=k(t,2.4,3.6,lin)});

// ========== 2. Lo que tiene que calzar ==========
D=9.8;cover(0,'#fff');const s2=scene(0,9.4),Z2=pick(Z1,{sx:540,sy:1480,p:5.1});
const g2=svg(s2,`<path d="M${pts(lot,Z2,mid).join('L')}Z" fill="#f6f7f5" stroke="${INK}" stroke-width="3" stroke-linejoin="round"/><path class="set" d="M${pts(inset(3),Z2,mid).join('L')}" fill="none" stroke="#1f3fbf" stroke-width="2.5" pathLength="1" stroke-dasharray="1.001"/>`);
txt(pick('Todo tiene que calzar.',['Todo tiene','que calzar.']),{y:pick(150,210),size:pick(104,128),a:.5,b:7.9,parent:s2});
[['Departamentos','120'],['Pisos','De 5 a 8'],['Estacionamientos','120'],['Antejardín','3 m']].forEach(([a,b],i)=>{const y=pick(370,580)+i*pick(128,112),at=1.1+i*.55,w=pick(760,920),r=$('div',{left:px(M),top:px(y),width:px(w),transformOrigin:'0 0'},'',s2);r.className='row';add(t=>{r.style.transform=`scaleX(${k(t,at,at+.7,out)*(1-k(t,8,8.3,lin))})`});
  txt(a,{y:y+pick(34,30),size:pick(32,38),cls:'muted',a:at+.1,b:7.9,parent:s2,style:{letterSpacing:'-.012em'}});txt(b,{x:M+w,right:true,y:y+pick(16,14),size:pick(64,66),a:at+.15,b:7.9,parent:s2})});
add(t=>{if(t<0||t>9.4)return;g2.style.opacity=k(t,.35,.9,lin);g2.querySelector('.set').setAttribute('stroke-dashoffset',1-k(t,2.9,4.6,soft))});

// ========== 3. El giro ==========
const Tt=18.1,Ta=22.3;D=Tt;cover(0,INK);const sT=scene(0,4.9);
txt(pick('Tú decides.',['Tú decides.']),{y:pick(300,620),size:pick(168,176),cls:'w',a:.45,b:3.75,parent:sT});
txt(pick(['Trazavera hace','las cuentas.'],['Trazavera','hace','las cuentas.']),{y:pick(500,850),size:pick(168,160),cls:'w',a:1.35,b:3.8,parent:sT});

// ========== 4. La aplicación en uso ==========
// Tomas: [desde, hasta, velocidad]. Solo el dibujo de las láminas va acelerado, y el video lo dice.
const ev=n=>rec.acts.find(a=>a.name===n).t,FAST=(ev('laminas')-ev('planos')-1.6)/3.6;
const shots=[[ev('encargo')-1.1,ev('medido 2')+2.3,1],[ev('elegir')-.75,ev('planos')+1.6,1],[ev('planos')+1.6,ev('laminas'),FAST],[ev('laminas'),ev('ver A-01')-.1,1]];
let T=Ta+.75;for(const s of shots){s.push(T);T+=(s[1]-s[0])/s[2]}const B1=T;
const toRec=t=>{const s=[...shots].reverse().find(s=>t>=s[3])||shots[0];return Math.min(s[1],s[0]+Math.max(0,t-s[3])*s[2])};
const Fm=r=>{const s=shots.find(s=>r<=s[1]&&r>=s[0]);return s[3]+(r-s[0])/s[2]},F=n=>Fm(ev(n));
const WX=pick(640,0),WY=pick(0,690),WW=W-WX,WH=H-WY;D=0;cover(Ta,'#fff');const sA=scene(Ta,B1+.9);
const win=$('div',{left:px(WX),top:px(WY),width:px(WW),height:px(WH),overflow:'hidden',...(V?{borderTop:`2px solid ${INK}`}:{borderLeft:`2px solid ${INK}`})},'',sA);win.className='abs';
const cv=$('canvas',{display:'block',width:px(WW),height:px(WH)},'',win);cv.width=WW;cv.height=WH;const cx=cv.getContext('2d');cx.imageSmoothingQuality='high';
const files=new Map(),frame=f=>{if(!files.has(f)){files.set(f,fetch(`assets/vina/${V?'v':'h'}/${f}`).then(r=>r.blob()).then(createImageBitmap));if(files.size>3){const o=files.keys().next().value;files.get(o).then(b=>b.close());files.delete(o)}}return files.get(f)};
const X=rec.boxes,cams=V?[[0,0,X.talk[1]-30,390],[ev('encargo')+.5,0,X.talk[1]-30,390],[ev('encargo')+1.3,-30,X.plan0[1]+40,450],[ev('propuestas')-.01,-30,X.plan0[1]+40,450],[ev('propuestas'),0,X.tabs[1]-14,390],[ev('tomar 1')-.8,0,X.tabs[1]-14,390],[ev('tomar 1')-.1,-30,X.plan[1]+40,450],[ev('elegir')-.8,-30,X.plan[1]+40,450],[ev('elegir')-.75,0,X.go[1]-250,390],[ev('planos')+.8,0,X.go[1]-250,390],[ev('planos')+.81,0,0,390],[ev('laminas')+.3,0,0,390],[ev('laminas')+1.1,-20,352,430]]
 :[[0,258,30,900],[ev('encargo')+.4,258,30,900],[ev('encargo')+1.4,X.plan0[0]-180,X.plan0[1]-40,980],[ev('propuestas'),X.plan0[0]-180,X.plan0[1]-40,980],[ev('propuestas')+.7,X.plan[0]-215,X.tabs[1]-30,1030],[ev('tomar 1')-.7,X.plan[0]-215,X.tabs[1]-30,1030],[ev('tomar 1')-.05,X.plan[0]-190,X.tabs[1]-18,980],[ev('elegir')-.8,X.plan[0]-190,X.tabs[1]-18,980],[ev('elegir')-.75,X.plan[0]-60,X.go[1]-330,740],[ev('planos')+.6,X.plan[0]-60,X.go[1]-330,740],[ev('planos')+.8,250,0,1190],[ev('ver A-16')+.35,250,0,1190],[ev('ver A-16')+1.5,545,88,850]];
const camAt=r=>{let i=0;while(i<cams.length-1&&cams[i+1][0]<=r)i++;const a=cams[i],b=cams[i+1]||a,p=b===a?0:k(r,a[0],b[0],io);return[1,2,3].map(j=>mix(a[j],b[j],p))};
const ptr=rec.acts.filter(a=>a.x!=null),curA=$('div',{left:0,top:0},arrow,win);curA.className='abs';const rngA=$('div',{width:'20px',height:'20px',margin:'-10px',border:`3px solid ${INK}`,borderRadius:'50%'},'',win);rngA.className='abs';
add(t=>{if(t<Ta||t>B1+.9)return;const r=toRec(t);let f=rec.frames[0][1];for(const x of rec.frames){if(x[0]>r)break;f=x[1]}
  const [x,y,w]=camAt(r),s=WW/w;wait.push(frame(f).then(b=>{cx.fillStyle='#fff';cx.fillRect(0,0,WW,WH);const d=rec.dsf,x0=Math.max(0,x),y0=Math.max(0,y),vw=Math.min(x+w,rec.view.width)-x0,vh=Math.min(y+WH/s,rec.view.height)-y0;cx.drawImage(b,x0*d,y0*d,vw*d,vh*d,(x0-x)*s,(y0-y)*s,vw*s,vh*s);
    if(!V){const m=k(r,ev('encargo')+.5,ev('encargo')+1.3,lin)*(r<ev('planos')+.7?1:0);if(m){cx.fillStyle=`rgba(255,255,255,${m})`;cx.fillRect(0,0,(X.plan[0]-14-x)*s,WH)}}}));
  let j=-1;while(j<ptr.length-1&&ptr[j+1].t<=r)j++;const a=ptr[j]||{x:ptr[0].x+160,y:ptr[0].y+160,t:0},n=ptr[j+1]||a,q=n===a?0:k(r,Math.max(a.t+.15,n.t-.85),n.t-.05,io);let P=[mix(a.x,n.x,q),mix(a.y,n.y,q)];
  const held=/^tomar/.test(a.name||'');if(held)for(const g of rec.drag)if(g[0]<=r)P=[g[1],g[2]];
  const near=held?0:ptr.reduce((m,p)=>Math.min(m,Math.abs(p.t-r)),9);curA.style.opacity=V?1-k(near,.45,.7,lin):1;const down=held?.82:ptr.reduce((m,p)=>m*(/^(tomar|soltar)/.test(p.name)?1:press(r,p.t)),1);
  curA.style.transform=`translate(${(P[0]-x)*s}px,${(P[1]-y)*s}px) scale(${down})`;const u=r-a.t;rngA.style.transform=`translate(${(a.x-x)*s}px,${(a.y-y)*s}px) scale(${1+k(u,0,.5,out)*4})`;rngA.style.opacity=j>=0&&u>=0&&u<.5&&!/^(tomar|soltar)/.test(a.name)?1-u*2:0;
  win.style.opacity=k(t,Ta+.45,Ta+.95,lin)*(1-k(t,B1+.3,B1+.8,lin))});
const TY=pick(150,210),TS=pick(60,80);
const say=(a,b,l,sub)=>{const ll=[].concat(pick(l[0],l[1]));txt(ll,{y:TY,size:TS,a,b,parent:sA,dur:.7});txt(pick(sub[0],sub[1]),{y:TY+ll.length*TS*1.04+pick(26,24),size:pick(27,34),cls:'muted',a:a+.15,b,parent:sA,dur:.7,style:{letterSpacing:'-.012em',lineHeight:1.2}})};
const park=rec.counts.map(c=>+c.match(/(\d+) autos/)[1]);window.park=park;
say(Ta+.6,F('encargo')-.05,[['Entregas','el encargo.'],'Entregas el encargo.'],[['El terreno y lo que','pide el concurso.'],'El terreno y lo que pide el concurso.']);
say(F('encargo')+.4,F('propuestas')-.1,[['Mide','qué cabe.'],'Mide qué cabe.'],[['Distancias, rasantes','y estacionamientos.'],'Distancias, rasantes y estacionamientos.']);
say(F('propuestas')+.35,F('tomar 1')-.1,[['Tres formas','de ocuparlo.'],['Tres formas','de ocuparlo.']],[['Y avisa cuál','no alcanza.'],'Y avisa cuál no alcanza.']);
say(F('tomar 1')+.3,F('medido 2')-.3,[['Tú mueves','un edificio.'],'Tú mueves un edificio.'],[['La aplicación mide','de nuevo.'],'La aplicación mide de nuevo.']);
say(F('medido 2')+.1,shots[0][3]+(shots[0][1]-shots[0][0])-.35,[['Y encuentras','algo mejor.'],['Y encuentras','algo mejor.']],[[`${park[2]-park[0]} autos más que`,'la propuesta inicial.'],`${park[2]-park[0]} autos más que la propuesta inicial.`]);
say(shots[1][3]+.1,F('planos')-.1,[['Tú eliges.'],'Tú eliges.'],[['Recién entonces','se dibuja.'],'Recién entonces se dibuja.']);
const sheetsN=+rec.total.match(/de (\d+)/)[1];
say(F('planos')+.35,F('laminas')-.1,[['Se dibujan','los planos.'],'Se dibujan los planos.'],[['Edificio B,','64 departamentos.'],'Edificio B, 64 departamentos.']);
say(F('laminas')+.35,B1+.1,[[`${sheetsN} láminas`,'para revisar.'],[`${sheetsN} láminas`,'para revisar.']],[['Terreno aproximado','y dibujado plano.'],'Terreno aproximado y dibujado plano.']);
const fig=(label,a,b,f,noteF)=>{const c=$('div',{left:px(M),top:px(pick(700,488)),whiteSpace:'nowrap'},`<div class="n" style="font-size:${pick(150,132)}px;letter-spacing:-.05em;line-height:1;font-variant-numeric:tabular-nums;font-weight:400"></div><div style="font-size:${pick(24,28)}px;color:#5f6568;margin-top:${pick(16,8)}px">${label}</div>`,sA);c.className='abs';const n=c.querySelector('.n');add(t=>{const o=k(t,a,a+.25,lin)*(1-k(t,b,b+.3,lin));c.style.opacity=o;if(o)f(t,n)})};
const unit='<span style="font-size:.42em;letter-spacing:-.02em;margin-left:.18em">s</span>',w1=ev('propuestas')-ev('encargo'),w2=ev('laminas')-ev('planos');
fig('Tiempo real, video sin acelerar',F('encargo'),F('propuestas')+2.4,(t,n)=>{const e=cl(t-F('encargo'),0,w1);n.innerHTML=num(e,1)+unit;n.style.color=e>=w1?INK:RED});
fig(pick('estacionamientos, de 120 pedidos','estacionamientos, de 120 pedidos'),F('tomar 1')+.1,shots[0][3]+(shots[0][1]-shots[0][0])-.35,(t,n)=>{const v=t<F('medido 1')?park[0]:t<F('medido 2')?park[1]:park[2];n.textContent=v;n.style.color=v<120?RED:INK});
fig(`Tiempo del motor. Esta espera va acelerada.`,F('planos'),F('laminas')+3,(t,n)=>{const e=cl(toRec(t)-ev('planos'),0,w2);n.innerHTML=num(Math.floor(e))+unit;n.style.color=e>=w2?INK:RED});

// ========== 5. Cuánto tomó ==========
const Ts=B1+.5,Tc=Ts+5.4,min=Math.ceil((w1+w2)*1.15/60);window.total=[w1,w2,min,park];D=Ts;cover(0,'#fff');const sS=scene(0,6.2);
txt(pick(['Del terreno a los planos,',`menos de ${min} minutos.`],['Del terreno','a los planos,','menos de',`${min} minutos.`]),{y:pick(300,520),size:pick(144,144),a:.5,b:4.9,parent:sS});
txt(pick(['Tiempo de cálculo para un edificio de 64 departamentos.','Es una base medida, que el arquitecto ajusta y completa.'],['Tiempo de cálculo para un edificio','de 64 departamentos. Es una base medida,','que el arquitecto ajusta y completa.']),{y:pick(650,1180),size:pick(38,42),cls:'muted',a:1.2,b:4.9,parent:sS,style:{letterSpacing:'-.015em',lineHeight:1.25}});

// ========== 6. El conjunto en volumen ==========
D=Tc;cover(0,'#fff');const s8=scene(0,999),iso=svg(s8,''),cz=pick({sx:1350,sy:610,p:8.5},{sx:540,sy:1150,p:9.3});
const S=site.after,prj=(x,y,z,a)=>{const u=x-mid[0],v=y-mid[1],c=Math.cos(a),s=Math.sin(a);return[cz.sx+(u*c-v*s)*cz.p,cz.sy-(u*s+v*c)*cz.p*.56-z*cz.p*.83]};
const poly=(r,z,a,css)=>`<path d="M${r.map(p=>prj(p[0],p[1],z,a).map(n=>n.toFixed(2)).join(' ')).join('L')}Z" ${css}/>`;
add(t=>{if(t<0)return;const a=-.62+.3*k(t,0,9,soft),g=k(t,.5,1.3,lin),f=k(t,1,1.8,lin);
  let h=`<g opacity="${g}">`+poly(lot,0,a,`fill="#f6f7f5" stroke="${INK}" stroke-width="2.4" stroke-linejoin="round"`)+`</g><g opacity="${f}">`+S.parking.lanes.map(r=>poly(r,0,a,'fill="#e3e6e7"')).join('')+S.parking.stalls.map(s=>poly(s.ring,0,a,s.accessible?'fill="#cdd7f6" stroke="#1f3fbf" stroke-width="1"':'fill="#fff" stroke="#8d9497" stroke-width="1"')).join('')+'</g>';
  const deep=b=>{const c=b.ring.reduce((s,p)=>[s[0]+p[0]/b.ring.length,s[1]+p[1]/b.ring.length],[0,0]);return prj(c[0],c[1],0,a)[1]};
  [...S.buildings].sort((p,q)=>deep(p)-deep(q)).forEach((b,bi)=>{const top=b.height_m*k(t,1.5+bi*.35,3.3+bi*.35,io);if(top<.05)return;const r=b.ring,area=r.reduce((s,p,i)=>{const q=r[(i+1)%r.length];return s+p[0]*q[1]-q[0]*p[1]},0),n=r.length,F3=b.height_m/b.floors;
    for(let i=0;i<n;i++){const p=r[i],q=r[(i+1)%n],[x0,y0]=prj(...p,0,a),[x1,y1]=prj(...q,0,a);if((x1-x0)*Math.sign(area)<=0)continue;const len=Math.hypot(q[0]-p[0],q[1]-p[1]);
      h+=`<path d="M${[prj(...p,0,a),prj(...q,0,a),prj(...q,top,a),prj(...p,top,a)].map(v=>v.join(' ')).join('L')}Z" fill="${len>20?'#fff':'#e6e9ea'}" stroke="${INK}" stroke-width="2" stroke-linejoin="round"/>`;
      for(let z=F3;z<top-.1;z+=F3)h+=`<path d="M${prj(...p,z,a).join(' ')}L${prj(...q,z,a).join(' ')}" stroke="${INK}" stroke-width="1" opacity=".55"/>`}
    h+=poly(r,top,a,`fill="#fff" stroke="${INK}" stroke-width="2" stroke-linejoin="round"`)});
  iso.innerHTML=h});
txt(['Más tiempo','para diseñar.'],{y:pick(236,220),size:pick(104,136),a:2.9,parent:s8});
const end=$('div',{left:px(M),top:px(pick(752,1610))},`<div style="display:flex;align-items:center;gap:${pick(20,22)}px;font-size:${pick(84,92)}px;letter-spacing:-.035em;font-weight:560"><span style="width:${pick(68,74)}px;height:${pick(68,74)}px;display:block"><svg viewBox="0 0 32 32">${brand.mark}</svg></span>${brand.name}</div>`,s8);end.className='abs';
add(t=>{const a=k(t,4.2,5.1,out);end.style.opacity=k(t,4.2,4.7,lin);end.style.transform=`translateY(${(1-a)*30}px)`});

D=0;const fic=$('div',{left:px(M),...(V?{top:px(112)}:{bottom:px(44)}),fontSize:px(pick(22,27)),letterSpacing:'-.005em',lineHeight:1.3,zIndex:9},pick('Estudio de prueba sobre un<br>concurso público. No es una oferta.','Estudio de prueba sobre un concurso público. No es una oferta.'));
add(t=>{fic.style.color=t<10.5||t>=Tt+.4&&t<Ta+.4?'rgba(255,255,255,.62)':'#5f6568';fic.style.opacity=k(t,.9,1.4,lin)});

window.layers=window.total;window.DUR=Tc+8.4;window.seek=t=>{wait=[];for(const f of texts)f(t);return Promise.all(wait)};
await document.fonts.ready;const pt=new URLSearchParams(location.search).get('t');await seek(+(pt||0));window.ready=true;
