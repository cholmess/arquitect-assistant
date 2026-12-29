// A JSON import is a declaration, not permission to silently choose the
// last repeated key. Preserve exact aliases/contract/mapping semantics before
// the UI turns them into new objects and eventually submits canonical JSON.
export function parseReleaseJSON(text,maxBytes=512*1024){
 if(typeof text!=='string'||text.length>maxBytes||new Blob([text]).size>maxBytes)throw new Error('Configuración JSON supera el límite.');
 const stack=[];
 for(let i=0;i<text.length;i++){
  const c=text[i];
  if(c==='"'){
   const start=i;
   for(i++;i<text.length;i++){if(text[i]==='\\'){i++;continue;}if(text[i]==='"')break;}
   if(i>=text.length)throw new Error('Configuración JSON inválida.');
   const f=stack[stack.length-1];
   if(f?.kind==='object'&&f.key){
    const k=JSON.parse(text.slice(start,i+1));
    if(f.seen.has(k))throw new Error('Clave JSON duplicada; no se eligió un alias, campo ni contrato por la última aparición.');
    f.seen.add(k);f.key=false;
   }
  }else if(c==='{'||c==='['){
   if(stack.length>=32)throw new Error('Configuración JSON demasiado profunda.');
   stack.push(c==='{'?{kind:'object',key:true,seen:new Set()}:{kind:'array'});
  }else if(c==='}'||c===']'){
   const f=stack.pop();if(!f||f.kind!==(c==='}'?'object':'array'))throw new Error('Configuración JSON inválida.');
  }else if(c===','){
   const f=stack[stack.length-1];if(f?.kind==='object')f.key=true;
  }
 }
 if(stack.length)throw new Error('Configuración JSON inválida.');
 return JSON.parse(text,(_,v)=>{if(typeof v==='number'&&!Number.isFinite(v))throw new Error('Número JSON no finito.');return v;});
}
