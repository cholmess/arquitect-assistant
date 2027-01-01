import React from 'react';
import {render,screen,fireEvent} from '@testing-library/react';
import ChangePlan from './ChangePlan';

const square=[[0,0,4,0,4,2.5,0,2.5]];
const plan={levels:[{name:'Primer piso',z:0,extent:[0,0,8,6],walls:square,walls_gone:[],walls_new:[],same:[],gone:[],new:[],rooms:[],marks:[{guid:'a',box:[0,0,4,.2]}],swings:[]}],
  elevations:[{guid:'a',level:'Primer piso',kind:'muro',extent:[-1,-.1,5,3],same:[],kept:[[0,0,4,0,4,1.1,0,1.1]],gone:[[0,1.1,4,1.1,4,2.5,0,2.5]],new:[],before:[0,2.5],after:[0,1.1],span:[0,4]}]};
const items=[{guid:'a',ifc_class:'IfcWall',kind:'Muro',name:'Muro norte',status:'modified',details:[{what:'altura',before:'2,50 m',after:'1,10 m'}]}];

test('a lower wall tells how much and is shown from the front',()=>{
  render(<ChangePlan plan={plan} items={items}/>);
  expect(screen.getByText('Altura: de 2,50 m a 1,10 m.')).toBeTruthy();
  const front=screen.getByRole('img',{name:/Muro norte, visto de frente/});
  const heights=()=>[...front.querySelectorAll('text')].map(t=>t.textContent);
  expect(heights()).toEqual(['2,50 m','1,10 m']);
  fireEvent.click(screen.getByRole('button',{name:'Después'}));
  expect(heights()).toEqual(['1,10 m']);
});
