import {validateWorkspace,writeLocalWorkspace} from './dossierModel';

// Network panel already verified the portable snapshot and explicitly asked the
// user. This second, synchronous CAS protects actual current state AND storage.
export function commitRemoteWorkspace({current,expected,next,storage,saved,persist,conflict}){
  if(!persist||conflict)throw new Error('La cartera local no está en un estado guardable. Exporta y recarga antes de reemplazar.');
  validateWorkspace(current);validateWorkspace(expected);validateWorkspace(next);
  if(JSON.stringify(current)!==JSON.stringify(expected))throw new Error('La cartera local cambió después de confirmar; no se reemplazó.');
  writeLocalWorkspace(next,storage,saved);
  return next;
}
