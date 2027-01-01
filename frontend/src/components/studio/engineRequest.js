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
