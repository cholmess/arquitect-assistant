import React from 'react';
import {Alert,LinearProgress} from '@mui/material';
import {plural} from './officeWords';
import {Changes} from './OfficeProposal';
import ChangeOnPlan from './ChangeOnPlan';
import './Builder.css';

const figure=(v,unit,sign)=>`${v<0?'-':sign&&v?'+':''}${Math.abs(v).toLocaleString('es-CL',{maximumFractionDigits:2})} ${unit}`;

// The contract drawings against the current ones. The office, the builder and the client read the same;
// with `company`, the page is the client's and says whose deliveries these are.
export default function ContractChanges({c,path,company,open=true}){
  if(!c)return null;
  const ready=c.state==='ready',rows=ready?[...(c.gross?[{kind:'Superficie edificada',unit:'m²',...c.gross,diff:c.gross.after-c.gross.before}]:[]),...c.quantities]:[];
  return <>
    <div className="builder-verdict"><p>{c.verdict}</p>{c.state==='pending'&&<LinearProgress/>}{c.reason&&<p className="is-muted">{c.reason}</p>}</div>
    {ready&&<>
      {!c.identity&&<Alert severity="warning">El programa de dibujo cambió la identidad de la mayoría de los elementos al exportar. El detalle por elemento no es confiable; las cantidades sí.</Alert>}
      {c.unmeasured&&<Alert severity="info">No se pudieron medir las cantidades. {c.unmeasured}</Alert>}
      {rows.length?<table className="office-table builder-sums"><thead><tr><th>Cuánto varía</th><th>Contratado</th><th>Actual</th><th>Diferencia</th></tr></thead><tbody>{rows.map(r=><tr key={r.kind+r.unit}><td data-label="">{r.kind}</td><td data-label="Contratado">{figure(r.before,r.unit)}</td><td data-label="Actual">{figure(r.after,r.unit)}</td><td data-label="Diferencia"><b>{Math.abs(r.diff)<.005?'Igual':figure(r.diff,r.unit,true)}</b></td></tr>)}</tbody></table>
        :!c.unmeasured&&<p>Las cantidades medidas son las mismas.</p>}
      <ChangeOnPlan key={`${c.contract}-${c.now}`} open={open} path={path} items={c.items} title={`Del plano contratado a la entrega ${c.now}`}/>
      <Changes changes={{counts:c.counts,items:c.items}}/>{!!c.more&&<p className="is-muted">La lista muestra los primeros {c.items.length} elementos; hay {c.more} más.</p>}
      {!!c.changes.length&&<><h3 className="client-sub">{plural(c.changes.length,'cambio desde el contrato','cambios desde el contrato')}</h3>
        {c.changes.map(x=><article className="client-change" key={x.version}><header><h3>{x.title}</h3><span>{x.undone?'Se deshizo':`Versión ${x.version}`}</span></header>{x.reason&&<p>{x.reason}</p>}
          <dl className="builder-facts">{x.facts.map(f=><div key={f.what}><dt>{f.what==='Entrega'&&company?'En obra':f.what}</dt><dd>{f.text}</dd></div>)}</dl></article>)}</>}
      <p className="is-muted">Mide diferencias y plazos. No dice de quién es la responsabilidad ni cuánto corresponde pagar: eso lo deciden las partes.</p>
    </>}
  </>;
}
