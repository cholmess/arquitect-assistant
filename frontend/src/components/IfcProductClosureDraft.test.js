import React,{useState} from 'react';
import {fireEvent,render,screen,waitFor} from '@testing-library/react';
import IfcProductClosureDraft,{mappingFor} from './IfcProductClosureDraft';

test('author can declare exact equivalent cell representations and must reconfirm changes',async()=>{
  const row={guid:'G',changes:[{field:'Width',kind:'length_fact',before:{raw_numeric_repr:'1.0',metres_per_unit_decimal:'1'},after:{raw_numeric_repr:'1.1',metres_per_unit_decimal:'1'}}]};
  const report={products:[row],confirmation_sha256:'sha'};
  const initial={...mappingFor(row,row.changes[0],0),id:'EQ1',field:'width',unit:'m',required_roles:['schedule'],confirm_mapping:true};
  function Holder(){
    const [mappings,setMappings]=useState([initial]);
    return <IfcProductClosureDraft report={report} baseline={new File(['a'],'A.ifc')} current={new File(['b'],'B.ifc')} coordinates={false} mappings={mappings} setMappings={setMappings}/>;
  }
  global.fetch=jest.fn(async()=>({ok:false,text:async()=>JSON.stringify({detail:'invalid for test'})}));
  render(<Holder/>);
  const verify=screen.getByRole('button',{name:/Verificar borrador/});
  expect(verify.disabled).toBe(false);
  fireEvent.change(screen.getByLabelText('Texto anterior de celda (opcional)'),{target:{value:'1,00'}});
  fireEvent.change(screen.getByLabelText('Texto nuevo de celda (opcional)'),{target:{value:'1.10'}});
  expect(verify.disabled).toBe(true);
  fireEvent.click(screen.getByRole('checkbox',{name:/Confirmo este mapeo/}));fireEvent.click(verify);
  await waitFor(()=>expect(global.fetch).toHaveBeenCalledTimes(1));
  const map=JSON.parse(global.fetch.mock.calls[0][1].body.get('mappings_json'))[0];
  expect(map.formatted_old).toBe('1,00');expect(map.formatted_new).toBe('1.10');expect(map.confirm_mapping).toBe(true);
  await screen.findByText('invalid for test');
});
