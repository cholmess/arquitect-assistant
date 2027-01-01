// node snap.js svgdir outdir width
const {chromium}=require('playwright'),fs=require('fs'),path=require('path');
(async()=>{const [,,d,o,w]=process.argv;fs.mkdirSync(o,{recursive:true});const b=await chromium.launch();const p=await b.newPage({viewport:{width:+w,height:Math.round(w*297/420)}});
for(const f of fs.readdirSync(d).filter(f=>f.endsWith('.svg'))){await p.setContent(`<style>*{margin:0}svg{width:100vw;height:auto;display:block}</style>${fs.readFileSync(path.join(d,f),'utf8').replace(/<\?xml.*?\?>/,'')}`);await p.screenshot({path:path.join(o,f.replace('.svg','.png'))})}await b.close()})()
