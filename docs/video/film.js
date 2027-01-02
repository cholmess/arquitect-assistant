// La película completa es una función del tiempo: seek(t) deja el cuadro listo. ?f=h (1920x1080) o ?f=v (1080x1920)
const V=new URLSearchParams(location.search).get('f')==='v',W=V?1080:1920,H=V?1920:1080,M=V?80:120;
const INK='#1b1d1f',RED='#d8321f',YEL='#f2c200',YL='#a37a00';
const $=(tag,css={},html='',parent=stage)=>{const e=document.createElement(tag);Object.assign(e.style,css);if(html)e.innerHTML=html;parent.append(e);return e};
const stage=document.getElementById('stage'),px=v=>v+'px',pick=(h,v)=>V?v:h;
const json=u=>fetch(u).then(r=>r.json()),cl=(x,a=0,b=1)=>Math.min(b,Math.max(a,x));
// Curvas
const bez=(x1,y1,x2,y2)=>x=>{if(x<=0)return 0;if(x>=1)return 1;let a=0,b=1,t=x;const f=(t,p,q)=>3*(1-t)*(1-t)*t*p+3*(1-t)*t*t*q+t*t*t;for(let i=0;i<22;i++){t=(a+b)/2;f(t,x1,x2)<x?a=t:b=t}return f(t,y1,y2)};
const out=bez(.16,1,.3,1),io=bez(.76,0,.18,1),inn=bez(.6,0,.9,.3),soft=bez(.45,0,.2,1),lin=x=>x;
const k=(t,a,b,e=io)=>e(cl((t-a)/(b-a))),mix=(a,b,p)=>a+(b-a)*p;
const [cfg,brand,story,sheets,diff,rec]=await Promise.all(['config.json','assets/brand.json','assets/historia.json','assets/v2/index.json','assets/diff.json',`assets/vivo/${V?'v':'h'}/log.json`].map(json));
// Texto que sube desde su línea de base y se va hacia arriba.
const texts=[];let D=0,wait=[];const add=f=>{const d=D;texts.push(t=>f(t-d))}; // D corre en el tiempo cada escena
function txt(lines,{x=M,y,size,cls='',a,b=1e9,step=.09,dur=.85,parent=stage,right=false,style={}}){
  const e=$('div',{top:px(y),fontSize:px(size),...(right?{right:px(W-x),textAlign:'right'}:{left:px(x)}),...style},[].concat(lines).map(l=>`<span class="l"><span>${l}</span></span>`).join(''),parent);e.className='t '+cls;
  const sp=[...e.querySelectorAll('.l>span')];add(t=>{const on=t>a-.02&&t<b+.6;e.style.display=on?'':'none';if(on)sp.forEach((s,i)=>{const p=k(t,a+i*step,a+i*step+dur,out),q=k(t,b+i*.04,b+i*.04+.42,inn);s.style.transform=`translateY(${(1-p)*125-q*125}%)`})});return e}
const scene=(a,b,css={})=>{const e=$('div',css);e.className='sc';add(t=>e.style.display=t>=a&&t<b?'':'none');return e};

const cover=(a,color)=>{const e=$('div',{inset:0,background:color});add(t=>{e.style.display=t>=a?'':'none';e.style.clipPath=`inset(${100-100*k(t,a,a+.75,io)}% 0 0 0)`});return e};

// ---------- planta: la misma geometría que dibuja la aplicación ----------
const ring=rs=>rs.map(r=>{let d='';for(let i=0;i<r.length;i+=2)d+=(i?'L':'M')+r[i]+' '+-r[i+1];return d+'Z'}).join('');
const line=p=>{let d='';for(let i=0;i<p.length;i+=2)d+=(i?'L':'M')+p[i]+' '+-p[i+1];return d};
const L2=story.versions[1].plan.levels[0],L5=story.waiting.plan.levels[0];
const el=(list,vano)=>list.filter(e=>(e.kind==='vano')===vano).map(e=>ring(e.rings)).join('');
const sw=(l,...s)=>l.swings.filter(x=>s.includes(x.state)).map(x=>line(x.path)).join('');
function cloud([x0,y0,x1,y1],pad=.28,size=.42){const l=x0-pad,r=x1+pad,t=-y1-pad,b=-y0+pad,c=[[l,t],[r,t],[r,b],[l,b],[l,t]];let d=`M${l} ${t}`;for(let i=0;i<4;i++){const [ax,ay]=c[i],[bx,by]=c[i+1],n=Math.max(2,Math.round(Math.hypot(bx-ax,by-ay)/size)),st=Math.hypot(bx-ax,by-ay)/n;for(let j=1;j<=n;j++)d+=`A${st*.56} ${st*.56} 0 0 1 ${ax+(bx-ax)*j/n} ${ay+(by-ay)*j/n}`}return d+'Z'}
const box=L2.marks.reduce((b,m)=>[Math.min(b[0],m.box[0]),Math.min(b[1],m.box[1]),Math.max(b[2],m.box[2]),Math.max(b[3],m.box[3])],[9,9,-9,-9]);
const svg=(html,parent)=>{const d=$('div',{inset:0},`<svg class="plan" xmlns="http://www.w3.org/2000/svg">${html}</svg>`,parent);d.className='abs';return d.firstChild};
// Cámara: el punto (x,y) del modelo queda en (sx,sy) del cuadro, con ppm píxeles por metro.
const aim=(s,c)=>s.setAttribute('viewBox',`${c.x-c.sx/c.p} ${-c.y-c.sy/c.p} ${W/c.p} ${H/c.p}`);
const lerp=(a,b,q)=>{const p=a.p*Math.pow(b.p/a.p,q),w=Math.abs(a.p-b.p)<1e-6?q:(1/a.p-1/p)/(1/a.p-1/b.p);return{x:mix(a.x,b.x,w),y:mix(a.y,b.y,w),sx:mix(a.sx,b.sx,q),sy:mix(a.sy,b.sy,q),p}};
const strokes=(root,p)=>root.querySelectorAll('[data-s]').forEach(e=>e.setAttribute('stroke-width',+e.dataset.s*pick(1,1.15)/p));

// ========== 1. Diseñar es cambiar ==========
const C2={x:5.2,y:2.7,sx:pick(1330,540),sy:pick(560,1200),p:pick(92,86)};
const s1=scene(0,5.7),p1=svg(`<g fill="none" stroke="#fff"><path d="${ring(L2.walls)+ring(L2.walls_gone)}" data-s="2.4" pathLength="1" stroke-dasharray="1.001"/><g class="in" stroke-opacity=".55"><path d="${el([...L2.same,...L2.gone],false)}" data-s="1.3"/><path d="${el([...L2.same,...L2.gone],true)}" data-s="1.3"/><path d="${sw(L2,'same','gone')}" data-s="1.3"/></g></g>`,s1);
txt(['Diseñar','es cambiar.'],{y:pick(236,250),size:pick(138,148),cls:'w',a:.35,b:3.75,parent:s1});
add(t=>{if(t>5.7)return;aim(p1,C2);strokes(p1,C2.p);p1.querySelector('[pathLength]').setAttribute('stroke-dashoffset',1-k(t,.1,2.5,soft));p1.querySelector('.in').style.opacity=k(t,1.5,2.7,lin)});

D=-11.1;
// ========== 3 y 4. Un solo plano: el giro y el cambio ==========
const white=$('div',{inset:0,background:'#fff'});add(t=>{white.style.display=t>15.3?'':'none';const a=k(t,15.35,15.95,io),b=k(t,15.95,16.75,io),h=mix(3/H*50,50,b);white.style.clipPath=`inset(${50-h}% ${50-50*a}% ${50-h}% ${50-50*a}%)`});
const s4=scene(15.3,28.9),p4=svg(`<g class="thing"><path class="th" data-s="1.3" d="${el(L2.same,false)}"/><path class="sw" data-s="1.3" d="${sw(L2,'same')}"/></g><path class="op" data-s="1.5" stroke="${INK}" d="${el(L2.same,true)}"/><path class="wall" d="${ring(L2.walls)}" fill="${INK}"/>
 <g id="old"><path class="wall" d="${ring(L2.walls_gone)}" fill="${INK}"/><path id="oldy" class="wall" fill="${YEL}" data-s="1.2" stroke="${YL}" d="${ring(L2.walls_gone)}"/></g>
 <clipPath id="grow"><rect x="-1" width="3" y="-9" height="0"/></clipPath><g id="new" clip-path="url(#grow)"><path fill="#fff" data-s="2.6" stroke="${RED}" d="${el(L2.new,true)}"/></g>
 <g class="room">${L2.rooms.map(r=>`<g transform="translate(${r.at[0]} ${-r.at[1]})"><text font-size=".232">${r.text}</text><text class="a" y=".29" font-size=".186">${r.area_m2.toLocaleString('es-CL',{minimumFractionDigits:1,maximumFractionDigits:1})} m²</text></g>`).join('')}</g>
 <path id="cloud" d="${cloud(box)}" fill="none" stroke="${RED}" data-s="2.2" pathLength="1" stroke-dasharray="1.002"/>
 <g id="badge" transform="translate(${box[0]-.28} ${-box[3]-.28})"><g><circle r=".244" fill="${RED}"/><text text-anchor="middle" dominant-baseline="central" font-size=".243" font-weight="600" fill="#fff">1</text></g></g>
 <g id="dims"><g class="d1" stroke="${YL}" fill="${YL}"><path data-s="2" d="M-.5 -1.4V-3M-.58 -1.4h.16M-.58 -3h.16"/><text stroke="none" x="-.62" y="-2.2" font-size=".2" font-weight="600" text-anchor="end" dominant-baseline="central">1,60 m</text></g><g class="d2" stroke="${RED}" fill="${RED}"><path data-s="2.6" d=""/><text stroke="none" x="-.62" y="-3.55" font-size=".25" font-weight="600" text-anchor="end" dominant-baseline="central"></text></g></g>`,s4);
const q=(s,r=p4)=>r.querySelector(s),grow=q('#grow rect');
const CW={x:.3,y:2.95,sx:pick(1230,500),sy:pick(560,1230),p:pick(216,160)},CP={x:5.2,y:2.7,sx:pick(1400,545),sy:pick(560,590),p:pick(80,78)};
add(t=>{if(t<15.3||t>=28.9)return;const c=t<22.3?lerp(C2,{...CW,p:CW.p*(1+.03*k(t,19.6,22.3,lin))},k(t,17.5,19.6)):t<26.5?lerp({...CW,p:CW.p*1.03},CP,k(t,22.3,23.7)):CP;
  aim(p4,c);strokes(p4,c.p);s4.style.clipPath=white.style.clipPath;
  const y=k(t,19.6,20,lin),g=k(t,20.5,21.5,io),top=mix(3,4.4,g);q('#oldy').style.opacity=y;q('#old').style.opacity=1;
  grow.setAttribute('y',-(mix(1.38,4.5,g)));grow.setAttribute('height',g?mix(1.38,4.5,g)-1.3:0);
  q('#cloud').style.opacity=t>21.3?1:0;q('#cloud').setAttribute('stroke-dashoffset',1-k(t,21.3,22.2,soft));const bd=k(t,21.9,22.3,out);q('#badge').firstChild?.setAttribute('transform',`scale(${bd})`);
  q('.room').style.opacity=t<22?1-k(t,17.5,18.3,lin):k(t,22.9,23.6,lin);
  q('.d1').style.opacity=k(t,19.8,20.1,lin)*(1-k(t,20.5,20.8,lin));q('.d2').style.opacity=k(t,20.5,20.7,lin)*(1-k(t,22.3,22.6,lin));
  q('.d2 path').setAttribute('d',`M-.5 -1.4V${-top}M-.58 -1.4h.16M-.58 ${-top}h.16`);q('.d2 text').textContent=mix(1.6,3,g).toLocaleString('es-CL',{minimumFractionDigits:2,maximumFractionDigits:2})+' m';q('.d2 text').setAttribute('y',-(1.4+top)/2)});
const H4={y:pick(236,250),size:pick(112,122)};
txt(pick(['El mandante','quiere ver','el jardín.'],['El mandante quiere','ver el jardín.']),{...H4,size:pick(104,104),a:17.3,b:20,parent:s4});txt(pick(['El estudio','abre la','ventana.'],['El estudio','abre la ventana.']),{...H4,size:pick(104,104),a:20.45,b:23,parent:s4});
const arrow=V?`<div style="width:84px;height:84px;margin:-42px;border-radius:50%;background:rgba(27,29,31,.28);border:3px solid rgba(27,29,31,.55)"></div>`:`<svg width="44" height="52" viewBox="0 0 22 26"><path d="M1 1v19l5-4.6 3.3 7.8 3.6-1.5-3.3-7.6H17z" fill="#1b1d1f" stroke="#fff" stroke-width="1.6"/></svg>`;
const path=(t,pts)=>{let [,x,y]=pts[0];for(let i=1;i<pts.length;i++){const [ta,tb,a,b]=pts[i],e=k(t,ta,tb,io);x=mix(x,a,e);y=mix(y,b,e)}return[x,y]};
const press=(t,at)=>1-.18*(k(t,at-.1,at,lin)-k(t,at,at+.18,lin));

D=-35;// ========== 2. El problema: un cambio toca muchas láminas ==========
cover(46.8,'#fff');const s7=scene(46.8,58.2);
// Las 21 láminas
const COL=pick(7,4),SW=pick(222,215),SH=SW*297/420,GX=pick(21,20),GY=pick(58,46),gx=(W-COL*SW-(COL-1)*GX)/2,gy=pick(318,620),grid=$('div',{inset:0,transformOrigin:'0 0'},'',s7);grid.className='abs';
const order=sheets.filter(s=>diff[s[0]]).map(s=>s[0]),cells=sheets.map(([code],i)=>{const x=gx+i%COL*(SW+GX),y=gy+Math.floor(i/COL)*(SH+GY),n=order.indexOf(code);
  const e=$('div',{left:px(x),top:px(y),width:px(SW),height:px(SH)},`<img src="assets/p1/${code}.png"><img class="b" src="assets/p2/${code}.png">${(diff[code]||[]).map(b=>`<i style="position:absolute;left:${b[0]*100-2.2}%;top:${b[1]*100-2.4}%;width:${(b[2]-b[0])*100+4.4}%;height:${(b[3]-b[1])*100+4.8}%;border:1.6px solid ${RED};border-radius:3px"></i>`).join('')}<div class="abs fr" style="inset:0;box-shadow:inset 0 0 0 1px #c3c8ca"></div><div class="abs cd" style="left:0;top:${SH+7}px;font-size:${pick(21,22)}px;letter-spacing:-.01em;font-variant-numeric:tabular-nums">${code}</div>`,grid);e.className='sheet';
  return{e,n,b:e.querySelector('.b'),i:[...e.querySelectorAll('i')],cd:e.querySelector('.cd'),fr:e.querySelector('.fr')}});
const Z0=pick(5.6,4.4),A1={x:gx+SW*.44,y:gy+SH*.42},at=n=>n===0?48:48.6+n*.15;
const cnt=$('div',{left:px(M),top:px(pick(120,210)),fontSize:px(pick(112,112)),background:'#fff'},'',s7);cnt.className='t';cnt.innerHTML=pick('<span class="l"><span>Ese cambio toca <b style="font-weight:420" class="n">0</b> láminas.</span></span>','<span class="l"><span>Ese cambio</span></span><span class="l"><span>toca <b style="font-weight:420" class="n">0</b> láminas.</span></span>');const cn=cnt.querySelector('.n'),cs=[...cnt.querySelectorAll('.l>span')];
txt(pick('Se corrigen a mano, entre varias personas.',['Se corrigen a mano,','entre varias personas.']),{y:pick(140,210),size:pick(84,98),a:52.3,b:54.9,parent:s7});
txt(pick('Y todas tienen que coincidir.',['Y todas tienen','que coincidir.']),{y:pick(120,210),size:pick(112,112),a:55.2,b:57.6,parent:s7});
const GR=[['Arquitectura',/^A-/],['Estructura',/^E-/],['Instalaciones',/^(AP|AL|G|EL|CL|OT)/]].map(([n,re])=>{const i=sheets.findIndex(x=>diff[x[0]]&&re.test(x[0]));return{re,n,i}});
add(t=>{if(t<46.8||t>58.2)return;
  grid.style.opacity=k(t,46.9,47.3,lin);const z=k(t,48.1,50.2,io),s=Z0*Math.pow(1/Z0,z),w=(Z0===s)?0:(1/Z0-1/s)/(1/Z0-1);const fx=mix(A1.x,0,w),fy=mix(A1.y,0,w),sx=mix(W/2,0,w),sy=mix(pick(H*.56,H*.55),0,w);grid.style.transform=`translate(${sx-fx*s}px,${sy-fy*s}px) scale(${s})`;
  let n=0;cells.forEach(c=>{if(c.n<0){c.e.style.opacity=mix(1,.35,k(t,50.6,51.1,lin));return}const gi=GR.findIndex(g=>g.re.test(order[c.n])),T0=52.4+gi*.75,foc=k(t,52.3,52.5,lin)*(1-k(t,54.7,55.1,lin)),me=k(t,T0,T0+.2,lin)*(gi<2?1-k(t,T0+.75,T0+.95,lin):1);c.e.style.opacity=mix(1,mix(.3,1,me),foc);const T=at(c.n);if(t>=T+.15)n++;const p=k(t,T,T+.45,lin);c.b.style.opacity=p;const o=k(t,T-.05,T+.15,lin);c.i.forEach(i=>{i.style.opacity=o;i.style.transform=`scale(${1+(1-k(t,T,T+.5,out))*.5})`;i.style.borderWidth=Math.max(1.6,2.4/s)+'px'});c.fr.style.boxShadow=`inset 0 0 0 ${o>.5?2/Math.max(1,s*.6):1}px ${o>.5?INK:'#c3c8ca'}`;c.cd.style.color=o>.5?INK:'#5f6568';c.cd.style.fontWeight=o>.5?600:400});
  cn.textContent=n;cnt.style.display=t>49?'':'none';cs.forEach((e,i)=>e.style.transform=`translateY(${(1-k(t,49.2+i*.08,50+i*.08,out))*125-k(t,51.8,52.2,inn)*125}%)`);});

// ========== 3. El giro ==========
const Tt=22.9,Ta=27.1;D=Tt;cover(0,INK);const sT=scene(0,4.9);
txt(pick('Tú diseñas.',['Tú','diseñas.']),{y:pick(300,520),size:pick(168,190),cls:'w',a:.45,b:3.75,parent:sT});
txt(pick(['Trazavera actualiza','los planos.'],['Trazavera','actualiza','los planos.']),{y:pick(500,960),size:pick(168,148),cls:'w',a:1.35,b:3.8,parent:sT});

// ========== 4. La aplicación en uso, a su velocidad real ==========
// Dos tomas continuas: proponer el cambio, y aprobarlo y dibujar. Cada segundo de película es un segundo de grabación.
const ev=(n,i=0)=>rec.acts.filter(a=>a.name===n)[i].t,R1=ev('proponer')-.7,R1b=ev('laminas')+2.2,R2=ev('socia')+.35,R2b=ev('descargar')+.75,A0=Ta+.75,A1b=A0+R1b-R1,B0=A1b,B1=B0+R2b-R2;
const toFilm=r=>r<(R1b+R2)/2?A0+r-R1:B0+r-R2,F=(n,i)=>toFilm(ev(n,i)),wait1=ev('laminas')-ev('enviar'),wait2=ev('todas')-ev('dibujar');
const WX=pick(640,0),WY=pick(0,690),WW=W-WX,WH=H-WY;D=0;cover(Ta,'#fff');const sA=scene(Ta,B1+.9);
const win=$('div',{left:px(WX),top:px(WY),width:px(WW),height:px(WH),overflow:'hidden',...(V?{borderTop:'2px solid #1b1d1f'}:{borderLeft:'2px solid #1b1d1f'})},'',sA);win.className='abs';
const cv=$('canvas',{display:'block',width:px(WW),height:px(WH)},'',win);cv.width=WW;cv.height=WH;const cx=cv.getContext('2d');cx.imageSmoothingQuality='high';
const files=new Map(),frame=f=>{if(!files.has(f)){files.set(f,fetch(`assets/vivo/${V?'v':'h'}/${f}`).then(r=>r.blob()).then(createImageBitmap));if(files.size>3){const o=files.keys().next().value;files.get(o).then(b=>b.close());files.delete(o)}}return files.get(f)};
// Cámara en píxeles de la página: centro horizontal, borde superior y ancho visible.
const pl=rec.plan,sh=rec.sheets,cams=V?[[R1,0,0,390],[ev('proponer')+.1,0,0,390],[ev('proponer')+.9,0,500,390],[ev('comparado'),0,560,390],[ev('comparado')+.9,0,pl[1]-20,390],[ev('laminas')-.3,0,pl[1]-20,390],[ev('laminas')+.5,0,sh[1]-290,390],
  [R2-.01,0,sh[1]-290,390],[R2,0,1345,390],[ev('aprobada')-.01,0,1345,390],[ev('aprobada'),0,420,390],[ev('dibujar')+.35,0,420,390],[ev('dibujar')+.9,0,1085,390],[ev('siete')-.02,0,1085,390],[ev('siete'),0,0,390],[ev('todas')+.5,0,0,390],[ev('todas')+1.2,0,250,390],[ev('ver A-01')+.4,0,250,390],[ev('ver A-01')+1,0,0,390]]
 :[[R1,250,20,900],[ev('proponer')+.1,250,20,900],[ev('proponer')+1,250,300,700],[ev('comparado'),250,330,700],[ev('comparado')+.9,252,pl[1]-20,1145],[ev('laminas')-.3,252,pl[1]-10,1145],[ev('laminas')+.5,250,sh[1]-470,720],
  [R2-.01,250,sh[1]-470,720],[R2,250,1130,800],[ev('aprobada')-.01,250,1130,800],[ev('aprobada'),250,230,800],[ev('dibujar')+.35,250,230,800],[ev('dibujar')+1,250,0,1190],[R2b,250,0,1190]];
const camAt=r=>{let i=0;while(i<cams.length-1&&cams[i+1][0]<=r)i++;const a=cams[i],b=cams[i+1]||a,p=b===a?0:k(r,a[0],b[0],io);return[1,2,3].map(j=>mix(a[j],b[j],p))};
const ptr=rec.acts.filter(a=>a.x!=null),curA=$('div',{left:0,top:0},arrow,win);curA.className='abs';const rngA=$('div',{width:'20px',height:'20px',margin:'-10px',border:`3px solid ${INK}`,borderRadius:'50%'},'',win);rngA.className='abs';
let shown=null;
add(t=>{if(t<Ta||t>B1+.9)return;const r=t<A1b?R1+Math.max(0,t-A0):Math.min(R2b,R2+t-B0);let f=rec.frames[0][1];for(const x of rec.frames){if(x[0]>r)break;f=x[1]}
  const [x,y,w]=camAt(r),s=WW/w;wait.push(frame(f).then(b=>{cx.fillStyle='#fff';cx.fillRect(0,0,WW,WH);const d=rec.dsf,vh=Math.min(WH/s,rec.view.height-y),vw=Math.min(w,rec.view.width-x);cx.drawImage(b,x*d,y*d,vw*d,vh*d,0,0,vw*s,vh*s)}));
  let j=-1;while(j<ptr.length-1&&ptr[j+1].t<=r)j++;const a=ptr[j]||{x:ptr[0].x+160,y:ptr[0].y+220,t:0},n=ptr[j+1]||a,sameShot=(a.t<R1b)===(n.t<R1b),q=n===a?0:k(r,Math.max(a.t+.15,n.t-.85),n.t-.05,io),from=a.t<R2&&r>=R2?{x:n.x+150,y:n.y-180}:a,to=sameShot||r>=R2?n:a;
  const X=(mix(from.x,to.x,q)-x)*s,Y=(mix(from.y,to.y,q)-y)*s;const near=ptr.reduce((m,p)=>Math.min(m,Math.abs(p.t-r)),9);curA.style.opacity=V?1-k(near,.45,.7,lin):1;curA.style.transform=`translate(${X}px,${Y}px) scale(${ptr.reduce((m,p)=>m*press(r,p.t),1)})`;
  const u=r-a.t;rngA.style.transform=`translate(${(a.x-x)*s}px,${(a.y-y)*s}px) scale(${1+k(u,0,.5,out)*4})`;rngA.style.opacity=j>=0&&u>=0&&u<.5&&a.t>(r>=R2?R2:0)?1-u*2:0;
  const fo=k(t,B1+.3,B1+.8,lin);win.style.opacity=k(t,Ta+.45,Ta+.95,lin)*(1-fo)});
const TY=pick(150,210),TS=pick(60,80),SY=pick(0,0);
const say=(a,b,l,sub)=>{const ll=[].concat(pick(l[0],l[1]));txt(ll,{y:TY,size:TS,a,b,parent:sA,dur:.7});txt(pick(sub[0],sub[1]),{y:TY+ll.length*TS*1.04+pick(26,24),size:pick(27,34),cls:'muted',a:a+.15,b,parent:sA,dur:.7,style:{letterSpacing:'-.012em',lineHeight:1.2}})};
say(A0-.2,F('enviar')-.1,[['Ana propone','el cambio.'],'Ana propone el cambio.'],[['Sube su modelo y anota','qué cambió, por qué','y quién lo pidió.'],['Sube su modelo y anota qué cambió,','por qué y quién lo pidió.']]);
say(F('enviar')+.35,F('dibujado')+.1,[['La aplicación','compara.'],'La aplicación compara.'],[['Lee los dos modelos y','busca cada diferencia.'],'Lee los dos modelos y busca cada diferencia.']);
say(F('dibujado')+.55,F('laminas')-.1,[['El cambio','queda sobre','la planta.'],['El cambio queda','sobre la planta.']],[['La ventana pasa','de 1,60 a 3,00 metros.'],'La ventana pasa de 1,60 a 3,00 metros.']);
say(F('laminas')+.35,A1b-.45,[['12 láminas','cambian.'],'12 láminas cambian.'],[['Las otras 9','quedan iguales.'],'Las otras 9 quedan iguales.']);
say(B0+.05,F('dibujar')-.1,[['El estudio','aprueba.'],'El estudio aprueba.'],[['Nada cambia','sin esa decisión.'],'Nada cambia sin esa decisión.']);
say(F('dibujar')+.35,F('todas')-.1,[['Se dibuja','el juego','completo.'],['Se dibuja','el juego completo.']],[['Arquitectura, estructura','e instalaciones.'],'Arquitectura, estructura e instalaciones.']);
say(F('todas')+.35,B1+.1,[['21 láminas,','todas al día.'],['21 láminas,','todas al día.']],[['Listas para revisar','y descargar','en PDF y DXF.'],'Listas para revisar y descargar en PDF y DXF.']);
// Cronómetro: la hora sale de la grabación.
const clk=$('div',{left:px(M),top:px(pick(700,488))},`<div style="font-size:${pick(150,132)}px;letter-spacing:-.05em;line-height:1;font-variant-numeric:tabular-nums;font-weight:400"><span class="cv"></span><span style="font-size:.42em;letter-spacing:-.02em;margin-left:.18em">s</span></div><div style="font-size:${pick(24,28)}px;color:#5f6568;margin-top:${pick(16,8)}px">Tiempo real, video sin acelerar</div>`,sA);clk.className='abs';const cvn=clk.querySelector('.cv'),num=(x,d=1)=>x.toLocaleString('es-CL',{minimumFractionDigits:d,maximumFractionDigits:d});
add(t=>{if(t<Ta||t>B1+.9)return;const one=t<B0,st=one?F('enviar'):F('dibujar'),ln=one?wait1:wait2,e=one?A1b-.35:B1+.1;const o=k(t,st-.05,st+.2,lin)*(1-k(t,e,e+.3,lin));clk.style.opacity=o;cvn.textContent=num(cl(t-st,0,ln));cvn.parentNode.style.color=t-st>=ln?INK:RED});

// ========== 5. Cuánto tomó ==========
const Ts=B1+.5,Tc=Ts+5.2;D=Ts;cover(0,'#fff');const sS=scene(0,6);
const tot=Math.ceil((wait1+wait2)/5)*5;window.total=[wait1,wait2,tot];
txt(pick(['Del cambio a los planos,',`menos de ${tot} segundos.`],['Del cambio','a los planos,','menos de',`${tot} segundos.`]),{y:pick(300,520),size:pick(144,144),a:.5,b:4.7,parent:sS});
txt(pick('Tiempo de cálculo en esta casa de dos pisos y 150 m². Un edificio toma más.',['Tiempo de cálculo en esta casa','de dos pisos y 150 m².','Un edificio toma más.']),{y:pick(660,1180),size:pick(38,42),cls:'muted',a:1.2,b:4.7,parent:sS,style:{letterSpacing:'-.015em',lineHeight:1.2}});

D=Tc-53.4;cover(53.4,'#fff');// ========== 8. Todos sobre el mismo plano ==========
const s8=scene(53.4,999),LAY=[['EL-01','Electricidad'],['CL-01','Climatización'],['G-01','Gas'],['AP-02','Agua caliente'],['AP-01','Agua fría'],['AL-01','Alcantarillado']];
const persp=$('div',{inset:0,perspective:'5200px',perspectiveOrigin:`${pick(70,50)}% 50%`},'',s8);persp.className='abs';const world=$('div',{left:px(pick(1345,540)),top:px(pick(540,1105)),width:0,height:0,transformStyle:'preserve-3d'},'',persp);world.className='abs';
const P8=pick(76,76),LW=12.6*P8,LH=10.6*P8,vb8=`-1.1 -8 12.6 10.6`;
const plate=html=>{const d=$('div',{left:px(-LW/2),top:px(-LH/2),width:px(LW),height:px(LH)},`<svg viewBox="${vb8}" width="${LW}" height="${LH}" style="display:block;overflow:visible">${html}</svg>`,world);d.className='abs';return d};
const base=plate(`<path class="th" stroke-width="${1.3/P8}" d="${el(L2.same,false)}"/><path class="sw" stroke-width="${1.3/P8}" d="${sw(L2,'same')}"/><path class="op" stroke="${INK}" stroke-width="${1.5/P8}" d="${el([...L2.same,...L2.new],true)}"/><path class="wall" d="${ring(L2.walls)}" fill="${INK}"/>`);
// Cada instalación sale de su propia lámina: se ubica por los muros y se deja fuera la simbología.
const plates=await Promise.all(LAY.map(async([code,name])=>{const s=new DOMParser().parseFromString((await(await fetch(`assets/v2/${code}.svg`)).text()).replace(/id="/g,`id="${code}_`).replace(/href="#/g,`href="#${code}_`).replace(/url\(#/g,`url(#${code}_`),'image/svg+xml').documentElement;
  const tmp=$('div',{visibility:'hidden',width:'1684px'});const d=document.importNode(s,true);tmp.append(d);const inv=d.getScreenCTM().inverse(),bb=e=>{const r=e.getBoundingClientRect(),p=new DOMPoint(r.x,r.y).matrixTransform(inv),z=new DOMPoint(r.right,r.bottom).matrixTransform(inv);return[p.x,p.y,z.x,z.y]};
  const all=[...d.querySelectorAll('path,use,text')].filter(e=>!e.closest('defs')),col=e=>[e.getAttribute('fill'),e.getAttribute('stroke')].find(c=>c&&c!=='none')||'';
  const walls=all.filter(e=>col(e)==='#d6d9da').map(bb),x0=Math.min(...walls.map(b=>b[0])),x1=Math.max(...walls.map(b=>b[2])),y0=Math.min(...walls.map(b=>b[1])),s1=(x1-x0)/10.4;
  const gray=c=>{const n=parseInt(c.slice(1),16),r=n>>16,g=n>>8&255,b=n&255;return Math.max(r,g,b)-Math.min(r,g,b)<24};
  const keep=all.filter(e=>{const c=col(e);if(!c||gray(c)||e.tagName==='use')return false;const b=bb(e);return b[0]<x1+.95*s1&&b[2]>x0-1.1*s1&&b[1]>y0-s1});
  const ctm=d.getCTM?null:null;const html=keep.map(e=>{const c=e.cloneNode(true);if(c.getAttribute('stroke')&&c.getAttribute('stroke')!=='none')c.setAttribute('stroke-width',(parseFloat(c.getAttribute('stroke-width')||1)*1.9));return c.outerHTML}).join('');const color=keep.map(col)[0];
  tmp.remove();return{el:plate(`<clipPath id="lim${code}"><rect x="-1.1" y="-8" width="12.2" height="10.6"/></clipPath><g clip-path="url(#lim${code})"><g transform="translate(0 -7.2) scale(${1/s1}) translate(${-x0} ${-y0})">${html}</g></g>`),name,color,n:keep.length}}));
window.layers=plates.map(p=>[p.name,p.color,p.n]);
plates.forEach((p,i)=>{const f=$('div',{inset:0,border:`1.5px solid ${p.color}`,background:`${p.color}0d`},'',p.el);f.className='abs';p.f=f;const l=$('div',{left:0,top:0,fontSize:px(pick(27,30)),color:p.color,fontWeight:520,whiteSpace:'nowrap',letterSpacing:'-.01em'},p.name,s8);l.className='abs';p.l=l;p.pin=$('i',{left:px(LW),top:px(LH),width:0,height:0},'',p.el);p.pin.className='abs'});
add(t=>{if(t<53.4)return;const o=k(t,54,55.4,out),c=k(t,56.1,57.5,io),tilt=(1-c);world.style.opacity=k(t,54,54.35,lin);world.style.transform=`translateX(${-pick(130,150)*tilt}px) scale(${mix(pick(.66,.62),1,c)}) rotateX(${58*tilt}deg) rotateZ(${(-38+4*k(t,53.5,57,lin))*tilt}deg)`;
  const gap=pick(118,150),base0=-3*gap;base.style.transform=`translateZ(${base0*o*(1-c)}px)`;plates.forEach((p,i)=>{p.el.style.transform=`translateZ(${(base0+(6-i)*gap)*o*(1-c)+.2*(6-i)}px)`;p.el.style.opacity=k(t,54.05+(5-i)*.06,54.5+(5-i)*.06,lin);p.f.style.opacity=1-k(t,56.1,56.95,lin);
    const r=p.pin.getBoundingClientRect();p.l.style.transform=`translate(${r.x+16}px,${r.y-pick(18,20)}px)`;p.l.style.opacity=k(t,54.85+(5-i)*.07,55.15+(5-i)*.07,lin)*(1-k(t,55.9,56.2,lin))})});
txt(['Todos sobre','el mismo','plano.'],{y:pick(236,220),size:pick(122,122),a:55.9,parent:s8,style:{zIndex:3}});txt('Arquitecto, mandante y constructora.',{y:pick(662,662),size:pick(36,42),cls:'muted',a:56.5,parent:s8,style:{zIndex:3,letterSpacing:'-.015em'}});
const end=$('div',{left:px(M),top:px(pick(752,1565))},`<div style="display:flex;align-items:center;gap:${pick(20,22)}px;font-size:${pick(84,92)}px;letter-spacing:-.035em;font-weight:560"><span style="width:${pick(68,74)}px;height:${pick(68,74)}px;display:block"><svg viewBox="0 0 32 32">${brand.mark}</svg></span>${brand.name}</div><div style="font-size:${pick(32,36)}px;letter-spacing:-.012em;margin-top:16px;color:#5f6568">${cfg.contacto}</div>`,s8);end.className='abs';
add(t=>{const a=k(t,57.3,58.2,out);end.style.opacity=k(t,57.3,57.8,lin);end.style.transform=`translateY(${(1-a)*30}px)`});

D=0;// Siempre a la vista: nada de esto es un cliente real.
const fic=$('div',{left:px(M),...(V?{top:px(112)}:{bottom:px(44)}),fontSize:px(pick(22,27)),letterSpacing:'-.005em',zIndex:9},'Proyecto ficticio, aplicación real.');
add(t=>{fic.style.color=t<5.2||t>=Tt+.4&&t<Ta+.4?'rgba(255,255,255,.62)':'#5f6568';fic.style.opacity=k(t,.9,1.4,lin)});

window.DUR=Tc+8.2;window.seek=t=>{wait=[];for(const f of texts)f(t);return Promise.all(wait)};
await document.fonts.ready;await Promise.all([...document.images].map(i=>i.decode().catch(()=>{})));
const pt=new URLSearchParams(location.search).get('t');await seek(+(pt||0));window.ready=true;
