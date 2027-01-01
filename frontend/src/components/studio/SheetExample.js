import React from 'react';

// What a sheet will look like, before there is one. Drawn by the engine from a fictional house.
export default function SheetExample({children}){
  return <figure className="set-example"><img src="/examples/recorrido/A-01.svg" alt="Ejemplo de lámina: planta del primer piso de una casa ficticia" width="420" height="297"/><figcaption><span>Ejemplo, una casa ficticia</span>{children}</figcaption></figure>;
}
