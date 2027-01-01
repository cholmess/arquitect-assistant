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
const [cfg,brand,story,sheets,diff,rects]=await Promise.all(['config.json','assets/brand.json','assets/historia.json','assets/v2/index.json','assets/diff.json','assets/app/rects.json'].map(json));
const R=rects[V?'v':'h'];
// Texto que sube desde su línea de base y se va hacia arriba.
const texts=[];let D=0;const add=f=>{const d=D;texts.push(t=>f(t-d))}; // D corre en el tiempo cada escena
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

// ========== 1. Gancho ==========
const s1=scene(0,5.5);
txt('Tu arquitecto te cobra',{y:pick(236,560),size:pick(84,84),cls:'w',a:.35,b:4.75,parent:s1});
const big=$('div',{left:px(M-pick(14,8)),top:px(pick(318,672)),fontSize:px(pick(352,184)),color:'#fff'},[...'$2.150.000'].map(c=>`<span class="l" style="display:inline-block"><span>${c}</span></span>`).join(''),s1);big.className='t num';
const bigs=[...big.querySelectorAll('.l>span')];
add(t=>{if(t<5.5)bigs.forEach((s,i)=>s.style.transform=`translateY(${-k(t,4.7+i*.02,5.1+i*.02,inn)*125}%)`)});
txt(pick('¿Sabes qué estás pagando?',['¿Sabes qué','estás pagando?']),{y:pick(738,920),size:pick(122,122),cls:'w',a:2.0,b:4.8,parent:s1});

// ========== 2. El caos ==========
const s2=scene(5,17),chaos=[[L2,'same','gone','planta_final.dwg'],[L2,'same','new','planta_final_v2.dwg'],[L5,'same','new','planta_AHORA_SI.dwg']].map(([l,a,g,name],i)=>{
  const e=$('div',{inset:0,transformOrigin:`${pick(68,50)}% ${pick(50,55)}%`},'',s2);e.className='abs';
  const s=svg(`<g fill="none" stroke="#fff"><path d="${ring(l.walls)+ring(g==='gone'?l.walls_gone:l.walls_new)}" data-s="2.4" pathLength="1" stroke-dasharray="1.001"/><g class="in" stroke-opacity=".55"><path d="${el([...l[a],...l[g]],false)}" data-s="1.3"/><path d="${el([...l[a],...l[g]],true)}" data-s="1.3"/><path d="${sw(l,'same',g)}" data-s="1.3"/></g></g>`,e);
  const tag=$('div',{fontSize:px(pick(24,28)),color:'#fff',padding:'7px 13px',border:'1.5px solid rgba(255,255,255,.6)',background:INK,whiteSpace:'nowrap',letterSpacing:'-.01em'},name,s2);tag.className='abs';return{e,s,tag}});
const C2={x:5.2,y:2.7,sx:pick(1310,540),sy:pick(560,1120),p:pick(88,82)};chaos.forEach(c=>{aim(c.s,C2);strokes(c.s,C2.p)});
const off=pick([[0,0,0],[70,-62,5],[-92,66,-7]],[[0,0,0],[38,-74,5],[-44,82,-7]]),tagAt=pick([[905,905],[1500,118],[820,182]],[[90,1500],[560,690],[110,742]]),from=[5.15,7.1,7.75];
const H2={y:pick(236,250),size:pick(128,126),cls:'w',parent:s2};
txt('Un cambio.',{...H2,a:5.5,b:6.85});txt(['Tres','versiones.'],{...H2,a:7.15,b:9.35});txt(['Una','pregunta.'],{...H2,a:9.7,b:11.5});txt(['Nadie','responde.'],{...H2,a:11.85,b:14.35});
const ask=$('div',{left:px(pick(1180,110)),top:px(pick(420,960)),width:px(pick(620,860)),background:'#fff',color:INK,padding:pick('30px 34px 34px','36px 40px 40px'),fontSize:px(pick(40,46)),lineHeight:1.22,letterSpacing:'-.022em',transformOrigin:'0 100%'},`<div style="font-size:${pick(24,28)}px;color:#5f6568;letter-spacing:0;margin-bottom:10px">La constructora</div>La ventana del estar creció a tres metros. ¿Qué dintel lleva?`,s2);ask.className='abs';
const days=$('div',{left:px(M),top:px(pick(790,1690)),color:'#fff'},`<div style="display:flex;gap:${pick(12,16)}px">${[1,2,3,4,5,6,7].map(()=>`<i style="display:block;width:${pick(66,112)}px;height:${pick(10,14)}px;background:rgba(255,255,255,.2)"><b style="display:block;height:100%;background:#fff;transform-origin:0 0"></b></i>`).join('')}</div><div class="dn" style="font-size:${pick(46,58)}px;letter-spacing:-.03em;margin-top:22px;font-variant-numeric:tabular-nums"></div>`,s2);days.className='abs';
const dayb=[...days.querySelectorAll('b')],dn=days.querySelector('.dn');
add(t=>{if(t<5||t>=17)return;const u=k(t,14.5,15.5,io);
  chaos.forEach((c,i)=>{const p=k(t,from[i],from[i]+(i?1:1.5),i?out:soft),j=i?k(t,from[i],from[i]+1.1,out):1,dr=(t-from[i])*.35;
    c.e.style.opacity=i?Math.min(1,p*1.4)*mix(.85,1,u):1;c.e.style.transform=`translate(${off[i][0]*j*(1-u)+(i?dr*i*(1-u):0)}px,${off[i][1]*j*(1-u)}px) rotate(${(off[i][2]*j+(i?Math.sin(t*.9+i)*.25:0))*(1-u)}deg)`;
    c.s.querySelector('[pathLength]').setAttribute('stroke-dashoffset',i?0:1-p);c.s.querySelector('.in').style.opacity=i?1:k(t,from[i]+.8,from[i]+1.6,lin);
    const q=k(t,from[i]+.55,from[i]+.9,out)*(1-k(t,14.3,14.6,lin));c.tag.style.opacity=q*(i===0?k(t,7,7.3,lin):1);c.tag.style.left=px(tagAt[i][0]);c.tag.style.top=px(tagAt[i][1]+(1-q)*14)});
  const dim=1-.62*k(t,9.6,10.1,lin)*(1-k(t,14.3,14.9,lin));chaos.forEach(c=>{c.e.style.opacity*=dim;c.tag.style.opacity*=mix(.5,1,dim)});
  const a=k(t,9.9,10.5,out),b=k(t,14.3,14.65,inn);ask.style.opacity=a*(1-b);ask.style.transform=`translateY(${(1-a)*40}px)`;
  days.style.opacity=k(t,11.7,12,lin)*(1-b);const d=cl((t-11.9)/1.75)*7;dayb.forEach((x,i)=>{x.style.transform=`scaleX(${cl(d-i)})`;x.style.background=d>6.9?RED:'#fff'});dn.textContent=d>6.99?'7 días':`Día ${Math.max(1,Math.ceil(d))}`;dn.style.color=d>6.99?'#ff6a55':'#fff'});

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
const vb=R.vb.split(' ').map(Number),AS=W/pick(1440,390),sc=Math.min(R.svg[2]/vb[2],R.svg[3]/vb[3]),APP={x:vb[0]+vb[2]/2,y:-(vb[1]+vb[3]/2),sx:(R.svg[0]+R.svg[2]/2)*AS,sy:(R.svg[1]+R.svg[3]/2)*AS,p:sc*AS};
const CW={x:.3,y:2.95,sx:pick(1230,500),sy:pick(560,1230),p:pick(216,160)},CP={x:5.2,y:2.7,sx:pick(1400,545),sy:pick(560,590),p:pick(80,78)};
add(t=>{if(t<15.3||t>=28.9)return;const c=t<22.3?lerp(C2,{...CW,p:CW.p*(1+.03*k(t,19.6,22.3,lin))},k(t,17.5,19.6)):t<26.5?lerp({...CW,p:CW.p*1.03},CP,k(t,22.3,23.7)):lerp(CP,APP,k(t,26.9,28.1));
  aim(p4,c);strokes(p4,c.p);s4.style.clipPath=white.style.clipPath;
  const y=k(t,19.6,20,lin),g=k(t,20.5,21.5,io),top=mix(3,4.4,g);q('#oldy').style.opacity=y;q('#old').style.opacity=1;
  grow.setAttribute('y',-(mix(1.38,4.5,g)));grow.setAttribute('height',g?mix(1.38,4.5,g)-1.3:0);
  q('#cloud').style.opacity=t>21.3?1:0;q('#cloud').setAttribute('stroke-dashoffset',1-k(t,21.3,22.2,soft));const bd=k(t,21.9,22.3,out);q('#badge').firstChild?.setAttribute('transform',`scale(${bd})`);
  q('.room').style.opacity=t<22?1-k(t,17.5,18.3,lin):k(t,22.9,23.6,lin);
  q('.d1').style.opacity=k(t,19.8,20.1,lin)*(1-k(t,20.5,20.8,lin));q('.d2').style.opacity=k(t,20.5,20.7,lin)*(1-k(t,22.3,22.6,lin));
  q('.d2 path').setAttribute('d',`M-.5 -1.4V${-top}M-.58 -1.4h.16M-.58 ${-top}h.16`);q('.d2 text').textContent=mix(1.6,3,g).toLocaleString('es-CL',{minimumFractionDigits:2,maximumFractionDigits:2})+' m';q('.d2 text').setAttribute('y',-(1.4+top)/2)});
const H4={y:pick(236,250),size:pick(112,122)};
txt(['Un solo','plano.'],{...H4,size:pick(128,126),a:16.2,b:17.6,parent:s4});txt(['Alguien pide','un cambio.'],{...H4,a:18.3,b:20.1,parent:s4});txt(['Se dibuja','solo.'],{...H4,a:20.5,b:22.2,parent:s4});
[['Qué cambió',pick('Ventana del estar<br>hasta la esquina','Ventana del estar<br>hasta la esquina')],['Quién lo pidió','El mandante'],['Cuánto cuesta','$1.850.000'],['Cuánto atrasa','6 días']].forEach(([a,b],i)=>{
  const y=pick([190,420,590,760],[1070,1280,1430,1580])[i],w=pick(640,920),at=23.1+i*.72,z=pick(54,62);
  const r=$('div',{left:px(M),top:px(y),width:px(w)},'',s4);r.className='row';add(t=>{r.style.transform=`scaleX(${k(t,at,at+.7,out)*(1-k(t,26.7,27,lin))})`;r.style.transformOrigin='0 0'});
  txt(a,{y:y+18,size:pick(26,30),cls:'muted',a:at+.1,b:26.6,parent:s4,style:{letterSpacing:'-.01em'}});
  txt(b.split('<br>'),{x:pick(M,M+300),y:y+pick(52,12),size:z,a:at+.15,b:26.6,parent:s4})});
// La aplicación real aparece alrededor de la misma planta.
const s4b=scene(27.9,31.9,{transformOrigin:`${APP.sx}px ${APP.sy}px`}),shots=['cambio','antes','despues'].map(n=>{const i=$('img',{inset:0,width:px(W),height:px(H)},'',s4b);i.className='abs';i.src=`assets/app/${V?'v':'h'}_${n}.png`;return i});
const arrow=V?`<div style="width:84px;height:84px;margin:-42px;border-radius:50%;background:rgba(27,29,31,.28);border:3px solid rgba(27,29,31,.55)"></div>`:`<svg width="44" height="52" viewBox="0 0 22 26"><path d="M1 1v19l5-4.6 3.3 7.8 3.6-1.5-3.3-7.6H17z" fill="#1b1d1f" stroke="#fff" stroke-width="1.6"/></svg>`;
const cur=$('div',{left:0,top:0},arrow,s4b);cur.className='abs';const mid=i=>{const r=R['tab'+i];return[(r[0]+r[2]/2)*AS,(r[1]+r[3]/2)*AS+pick(6,0)]};
const path=(t,pts)=>{let [,x,y]=pts[0];for(let i=1;i<pts.length;i++){const [ta,tb,a,b]=pts[i],e=k(t,ta,tb,io);x=mix(x,a,e);y=mix(y,b,e)}return[x,y]};
const press=(t,at)=>1-.18*(k(t,at-.1,at,lin)-k(t,at,at+.18,lin));
add(t=>{if(t<27.9||t>=31.9)return;s4b.style.opacity=k(t,28.05,28.7,lin);shots[1].style.visibility=t>=29.5&&t<30.4?'':'hidden';shots[2].style.visibility=t>=30.4?'':'hidden';
  const [x,y]=path(t,[[0,W*.8,H*1.05],[28.5,29.4,...mid(0)],[29.75,30.3,...mid(2)]]);cur.style.transform=`translate(${x}px,${y}px) scale(${press(t,29.5)*press(t,30.4)})`;s4b.style.transform=`scale(${1+.03*k(t,28.1,31.9,lin)})`});

D=-13.1;// ========== 7. Se aprueba y todo se actualiza ==========
cover(44.3,'#fff');const s7=scene(44.3,55.2),of=$('div',{inset:0},'',s7);of.className='abs';
txt(pick('Se aprueba el cambio.',['Se aprueba','el cambio.']),{y:pick(150,250),size:pick(112,122),a:44.75,b:46.75,parent:s7});
// Recorte real de la pantalla de la oficina, desde la lista de láminas hasta el botón.
const oz=pick(2.3,2.75),yb=R.boton[1]+R.sy,top0=yb-pick(228,275),owrap=$('div',{left:px(M-4*oz),top:px(pick(338,640)),width:px(pick(1660,1000)),height:px(pick(290,335)*oz),overflow:'hidden',opacity:0},`<img src="assets/app/${V?'v':'h'}_oficina.png" style="position:absolute;width:${pick(1440,390)*oz}px;left:${-(R.boton[0]-4)*oz}px;top:${-top0*oz}px">`,of);owrap.className='abs';
const cur7=$('div',{left:0,top:0},arrow,of);cur7.className='abs';const ring7=$('div',{width:'20px',height:'20px',border:`3px solid ${INK}`,borderRadius:'50%'},'',of);ring7.className='abs';
const bx=(M-4*oz)+(4+R.boton[2]/2)*oz,byy=pick(338,640)+(yb-top0+R.boton[3]/2)*oz;
// Las 21 láminas
const COL=pick(7,4),SW=pick(222,215),SH=SW*297/420,GX=pick(21,20),GY=pick(58,46),gx=(W-COL*SW-(COL-1)*GX)/2,gy=pick(318,620),grid=$('div',{inset:0,transformOrigin:'0 0'},'',s7);grid.className='abs';
const order=sheets.filter(s=>diff[s[0]]).map(s=>s[0]),cells=sheets.map(([code],i)=>{const x=gx+i%COL*(SW+GX),y=gy+Math.floor(i/COL)*(SH+GY),n=order.indexOf(code);
  const e=$('div',{left:px(x),top:px(y),width:px(SW),height:px(SH)},`<img src="assets/p1/${code}.png"><img class="b" src="assets/p2/${code}.png">${(diff[code]||[]).map(b=>`<i style="position:absolute;left:${b[0]*100-2.2}%;top:${b[1]*100-2.4}%;width:${(b[2]-b[0])*100+4.4}%;height:${(b[3]-b[1])*100+4.8}%;border:1.6px solid ${RED};border-radius:3px"></i>`).join('')}<div class="abs fr" style="inset:0;box-shadow:inset 0 0 0 1px #c3c8ca"></div><div class="abs cd" style="left:0;top:${SH+7}px;font-size:${pick(21,22)}px;letter-spacing:-.01em;font-variant-numeric:tabular-nums">${code}</div>`,grid);e.className='sheet';
  return{e,n,b:e.querySelector('.b'),i:[...e.querySelectorAll('i')],cd:e.querySelector('.cd'),fr:e.querySelector('.fr')}});
const Z0=pick(5.6,4.4),A1={x:gx+SW*.44,y:gy+SH*.42},at=n=>n===0?47.9:48.5+n*.15;
const cnt=$('div',{left:px(M),top:px(pick(120,210)),fontSize:px(pick(112,112)),background:'#fff'},'',s7);cnt.className='t';cnt.innerHTML=`<span class="l"><span><b style="font-weight:420" class="n">0</b> láminas${pick(' ','</span></span><span class="l"><span>')}se actualizan.</span></span>`;const cn=cnt.querySelector('.n'),cs=[...cnt.querySelectorAll('.l>span')];
txt('9 quedan iguales.',{y:pick(168,475),x:pick(W-M,M),right:!V,size:pick(54,54),cls:'muted',a:50.9,b:53.3,parent:s7});if(V)add(()=>{});
add(t=>{if(t<44.3||t>55.2)return;const a=k(t,45,45.9,out),g=k(t,46.75,47.45,io);of.style.opacity=1-k(t,46.8,47.15,lin);owrap.style.opacity=k(t,45,45.4,lin);owrap.style.transform=`translateY(${(1-a)*80}px)`;
  const [x,y]=path(t,[[0,W*.72,H*1.05],[45.3,46.25,bx+pick(40,0),byy+pick(8,0)]]);cur7.style.transform=`translate(${x}px,${y}px) scale(${press(t,46.4)})`;const r=k(t,46.42,46.95,out);ring7.style.transform=`translate(${bx+pick(40,0)-10}px,${byy-10}px) scale(${1+r*pick(9,12)})`;ring7.style.opacity=t<46.42?0:(1-r);
  grid.style.opacity=k(t,46.9,47.3,lin);const z=k(t,48.1,50.2,io),s=Z0*Math.pow(1/Z0,z),w=(Z0===s)?0:(1/Z0-1/s)/(1/Z0-1);const fx=mix(A1.x,0,w),fy=mix(A1.y,0,w),sx=mix(W/2,0,w),sy=mix(pick(H*.56,H*.55),0,w);grid.style.transform=`translate(${sx-fx*s}px,${sy-fy*s}px) scale(${s})`;
  let n=0;cells.forEach(c=>{if(c.n<0){c.e.style.opacity=mix(1,.5,k(t,50.6,51.1,lin));return}const T=at(c.n);if(t>=T+.15)n++;const p=k(t,T,T+.45,lin);c.b.style.opacity=p;const o=k(t,T-.05,T+.15,lin);c.i.forEach(i=>{i.style.opacity=o;i.style.transform=`scale(${1+(1-k(t,T,T+.5,out))*.5})`;i.style.borderWidth=Math.max(1.6,2.4/s)+'px'});c.fr.style.boxShadow=`inset 0 0 0 ${o>.5?2/Math.max(1,s*.6):1}px ${o>.5?INK:'#c3c8ca'}`;c.cd.style.color=o>.5?INK:'#5f6568';c.cd.style.fontWeight=o>.5?600:400});
  cn.textContent=n;cnt.style.display=t>49?'':'none';cs.forEach((e,i)=>e.style.transform=`translateY(${(1-k(t,49.1+i*.08,49.9+i*.08,out))*125-k(t,53.2,53.6,inn)*125}%)`);});

D=9.1;// ========== 5. La pregunta, a la vista ==========
cover(31.2,'#f3f5f5');const s5=scene(31.2,36.1);
txt(pick('La pregunta no se pierde.',['La pregunta','no se pierde.']),{y:pick(150,250),size:pick(112,122),a:31.65,b:35,parent:s5});
const note=$('img',{left:px(pick(M-58,36)),top:px(pick(350,540)),width:px(pick(1800,960)),clipPath:'inset(3px)',opacity:0},'',s5);note.className='abs';note.src=`assets/app/${V?'v':'h'}_nota.png`;
add(t=>{if(t<31||t>36.2)return;const a=k(t,32,33,out);note.style.opacity=k(t,32,32.5,lin);note.style.transform=`translateY(${(1-a)*90}px)`});

// ========== 6. El cobro ==========
cover(35.2,'#fff');const s6=scene(35.2,45.1),f6=$('div',{inset:0},'',s6);f6.className='abs';
txt('Llega un cobro',{y:pick(150,330),size:pick(84,84),a:35.6,b:40,parent:f6});
const pay=$('div',{left:px(M-pick(12,8)),top:px(pick(232,440)),fontSize:px(pick(300,184))},[...'$2.150.000'].map(c=>`<span class="l" style="display:inline-block"><span>${c}</span></span>`).join(''),f6);pay.className='t num';const pays=[...pay.querySelectorAll('.l>span')];
const BW=W-2*M,by=pick(650,820),bh=pick(64,84),good=$('div',{left:px(M),top:px(by),width:px(BW*1850/2150),height:px(bh),background:INK,transformOrigin:'0 0'},'',f6),bad=$('div',{left:px(M+BW*1850/2150),top:px(by),width:px(BW*300/2150),height:px(bh),background:RED,transformOrigin:'0 0'},'',f6);good.className=bad.className='abs';
txt(pick('Aprobaste $1.850.000',['Aprobaste','$1.850.000']),{y:by+bh+pick(24,34),size:pick(76,76),a:37.5,b:40.05,parent:f6});
txt(pick('$300.000 de más',['$300.000','de más']),{x:W-M,right:true,y:by+bh+pick(24,34),size:pick(76,76),cls:'red',a:38.5,b:40.05,parent:f6});
add(t=>{if(t<35||t>45.2)return;pays.forEach((s,i)=>s.style.transform=`translateY(${(1-k(t,35.9+i*.04,36.8+i*.04,out))*125-k(t,40+i*.015,40.4+i*.015,inn)*125}%)`);const o=1-k(t,40.05,40.5,inn);good.style.transform=`scale(${k(t,37.2,38.2,io)},${o})`;bad.style.transform=`scale(${k(t,38.25,38.8,out)},${o})`});
txt(pick('Lo sabes antes de pagar.',['Lo sabes antes','de pagar.']),{y:pick(150,250),size:pick(112,122),a:40.6,b:44.2,parent:s6});
const ph=pick(263,R.pago[1]),pw=pick(1240,920),pwrap=$('div',{left:px(M),top:px(pick(365,640)),width:px(pw),height:px(ph*pw/R.pago[0]),overflow:'hidden',opacity:0},`<img src="assets/app/${V?'v':'h'}_pago.png" style="width:100%">`,s6);pwrap.className='abs';
add(t=>{if(t<40||t>45.2)return;const a=k(t,40.9,41.9,out);pwrap.style.opacity=k(t,40.9,41.4,lin);pwrap.style.transform=`translateY(${(1-a)*90}px) scale(${1+.02*k(t,41,45,lin)})`;pwrap.style.transformOrigin='0 0'});

// ========== Cada uno ve lo suyo ==========
D=53.4;cover(0,'#f3f5f5');const sr=scene(0,4.9);
txt(pick('Cada uno ve lo suyo.',['Cada uno','ve lo suyo.']),{y:pick(104,230),size:pick(104,122),a:.4,b:3.75,parent:sr});
const RW=pick(520,690),RG=pick(60,44),track=$('div',{left:0,top:0},'',sr);track.className='abs';
const people=[['Arquitecto','arquitecto'],['Mandante','mandante'],['Constructora','constructora']].map(([n,f],i)=>{const e=$('div',{left:px(M+i*(RW+RG)),top:px(pick(290,590)),width:px(RW),opacity:0},`<div style="font-size:${pick(34,44)}px;letter-spacing:-.02em;margin-bottom:${pick(18,24)}px">${n}</div><div style="height:${pick(620,1120)}px;overflow:hidden;background:#fff"><img src="assets/app/rol_${f}.png" style="display:block;width:100%"></div>`,track);e.className='abs';return{e,i:e.querySelector('img')}});
add(t=>{if(t<0||t>4.9)return;people.forEach((p,i)=>{const a=k(t,.65+i*.16,1.75+i*.16,out);p.e.style.opacity=k(t,.65+i*.16,1+i*.16,lin);p.e.style.transform=`translateY(${(1-a)*140}px)`;p.i.style.transform=`translateY(${-pick(150,120)*k(t,1.2,4.9,soft)}px)`});
  if(V){const q=k(t,1.65,2.35,io)+k(t,2.85,3.55,io);track.style.transform=`translateX(${-q*(RW+RG)+(q>1?(q-1)*(W-2*M-RW):0)}px)`}});

D=4;cover(53.4,'#fff');// ========== 8. Todos sobre el mismo plano ==========
const s8=scene(53.4,99),LAY=[['EL-01','Electricidad'],['CL-01','Climatización'],['G-01','Gas'],['AP-02','Agua caliente'],['AP-01','Agua fría'],['AL-01','Alcantarillado']];
const persp=$('div',{inset:0,perspective:'5200px',perspectiveOrigin:`${pick(70,50)}% 50%`},'',s8);persp.className='abs';const world=$('div',{left:px(pick(1345,540)),top:px(pick(540,1070)),width:0,height:0,transformStyle:'preserve-3d'},'',persp);world.className='abs';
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
txt(['Todos sobre','el mismo','plano.'],{y:pick(236,220),size:pick(122,122),a:55.9,parent:s8,style:{zIndex:3}});
const end=$('div',{left:px(M),top:px(pick(716,1530))},`<div style="display:flex;align-items:center;gap:${pick(20,22)}px;font-size:${pick(84,92)}px;letter-spacing:-.035em;font-weight:560"><span style="width:${pick(68,74)}px;height:${pick(68,74)}px;display:block"><svg viewBox="0 0 32 32">${brand.mark}</svg></span>${brand.name}</div><div style="font-size:${pick(32,36)}px;letter-spacing:-.012em;margin-top:16px;color:#5f6568">${cfg.contacto}</div>`,s8);end.className='abs';
add(t=>{const a=k(t,57.3,58.2,out);end.style.opacity=k(t,57.3,57.8,lin);end.style.transform=`translateY(${(1-a)*30}px)`});

D=0;// Siempre a la vista: nada de esto es un cliente real.
const fic=$('div',{left:px(M),...(V?{top:px(112)}:{bottom:px(44)}),fontSize:px(pick(22,27)),letterSpacing:'-.005em',zIndex:9,padding:'4px 10px',marginLeft:'-10px'},'Proyecto ficticio. Personas, fechas y montos inventados.');
add(t=>{const dark=t<16.3;fic.style.color=dark?'rgba(255,255,255,.62)':'#5f6568';fic.style.background=dark?'none':(t>40.8&&t<44.8)||(t>53.9&&t<57.9)?'#f3f5f5':'#fff';fic.style.opacity=k(t,.9,1.4,lin)*(V?1-k(t,27.9,28.2,lin)+k(t,31.7,32,lin):1)});

window.DUR=60;const RATE=64/60;window.seek=t=>{for(const f of texts)f(t*RATE)};
await document.fonts.ready;await Promise.all([...document.images].map(i=>i.decode().catch(()=>{})));
const pt=new URLSearchParams(location.search).get('t');seek(+(pt||0));window.ready=true;
if(new URLSearchParams(location.search).has('play')){const s=performance.now();(function r(){seek(((performance.now()-s)/1000)%DUR);requestAnimationFrame(r)})()}
