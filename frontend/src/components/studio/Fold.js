import React from 'react';
import './Fold.css';

// Secondary material stays one click away, in the page and in reading order.
export default function Fold({title,hint,children,className='',...rest}){
 return <details className={('fold '+className).trim()} {...rest}>
  <summary><span className="fold-title">{title}</span>{hint&&<>{' '}<span className="fold-hint">{hint}</span></>}</summary>
  <div className="fold-body">{children}</div>
 </details>;
}
