import {fireEvent,render,screen} from '@testing-library/react';
import {MemoryRouter} from 'react-router-dom';
import StudioHome,{TOOL_NOTES} from './StudioHome';
import {TOOL_GROUPS} from '../WorkspaceNavigation';

test('start page leads to plan production and explains every tool',()=>{
  render(<MemoryRouter><StudioHome/></MemoryRouter>);
  expect(screen.getByRole('link',{name:'Producir planos'}).getAttribute('href')).toBe('/produccion');
  expect(screen.getByRole('link',{name:'Probar con esta casa'}).getAttribute('href')).toBe('/produccion?ejemplo=casa-patio');
  for(const [name,path] of TOOL_GROUPS.flatMap(g=>g.links)){
    expect(TOOL_NOTES[path]).toBeTruthy();
    expect(screen.getByRole('link',{name}).getAttribute('href')).toBe(path);
  }
  const drains=screen.getByRole('button',{name:'Alcantarillado'});
  expect(drains.getAttribute('aria-pressed')).toBe('true');fireEvent.click(drains);
  expect(drains.getAttribute('aria-pressed')).toBe('false');
});
