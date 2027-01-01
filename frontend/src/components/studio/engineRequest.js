// A proxy or a stopped server answers with HTML; say what happened, not "Unexpected token".
export async function failure(r,fallback){
  let detail=null;
  try{detail=(await r.json()).detail;}catch{}
  return new Error(typeof detail==='string'?detail:r.status>=502&&r.status<=504?'El motor de planos no responde. Comprueba que el servicio local esté iniciado y vuelve a intentar.':fallback);
}
export async function request(url,options){
  try{return await fetch(url,options);}
  catch{throw new Error('No hay conexión con el motor de planos. Comprueba que el servicio local esté iniciado y vuelve a intentar.');}
}
// The engine draws one model at a time. When it is taken by someone else, wait for the turn
// instead of showing an error that only asks to press the same button again.
export const TURN={every:1500,tries:20};
export async function requestTurn(url,options){
  for(let left=TURN.tries;;left--){
    const r=await request(url,options);
    if(r.status!==429||left<=0)return r;
    await new Promise(resolve=>setTimeout(resolve,TURN.every));
  }
}
