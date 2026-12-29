// Preserve the existing synchronous v1 workflow while allowing a durable
// controller to publish only after an asynchronous transaction succeeds.
export function finishMutation(run,onSuccess,onError,onPending=()=>{}){
 try{
  const result=run();
  if(result&&typeof result.then==='function'){
   onPending(true);
   return result.then(value=>{onPending(false);onSuccess(value);return value;},e=>{onPending(false);onError(e);return undefined;});
  }
  onSuccess(result);return result;
 }catch(e){onError(e);return undefined;}
}
