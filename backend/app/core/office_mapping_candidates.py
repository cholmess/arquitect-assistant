"""Exact literal ID/value candidates, not semantic mapping or approval."""
from collections import Counter
import json
from app.core import release_closure as closure,office_format_triage as triage
from app.core.release_xlsx import Workbook
from app.core.release_docx import DocxTable

MAX_SELECTION=128*1024
MAX_OUTPUT=512*1024

def require(ok,detail):
    if not ok:raise ValueError(detail)

def valid_request(options,sizes):
    return isinstance(options,dict) and set(options)=={'name','selection'} and isinstance(options['name'],str) and isinstance(options['selection'],dict) and len(sizes)==1 and type(sizes[0]) is int and 0<sizes[0]<=closure.MAX_BYTES and len(json.dumps(options['selection'],ensure_ascii=False,separators=(',',':')).encode())<=MAX_SELECTION

def inspect(name,blob,selection):
    require(valid_request({'name':name,'selection':selection},[len(blob)]) and closure.FILE.fullmatch(name) and name.lower().endswith(('.csv','.xlsx','.docx')),'Fuente tabular literal requerida.')
    require(set(selection)=={'schema','source_sha256','role','locator','contract','aliases','units'} and selection['schema']=='office-mapping-candidate-request/v1' and selection['source_sha256']==closure.sha(blob),'Solicitud o SHA de fuente exacta inválidos.')
    role=selection['role'];contract=selection['contract'];aliases=selection['aliases'];units=selection['units'];fmt=name.rsplit('.',1)[1].lower()
    locator,_=triage.locator_from({'locator':selection['locator']},fmt)
    require(role in closure.ROLES-{'native_dxf'} and isinstance(contract,dict) and isinstance(contract.get('changes'),list) and isinstance(aliases,dict) and isinstance(units,dict),'Contrato/rol/alias/unidades inválidos.')
    applicable=[ch for ch in contract['changes'] if isinstance(ch,dict) and role in ch.get('required_roles',[])]
    # Validate exact contract and binding shapes using the existing validator;
    # dummy labels cannot reach the actual file parser or be returned.
    fields=sorted({ch['field'] for ch in applicable});ids={ch['id'] for ch in applicable}
    require(bool(applicable) and set(units)==set(fields) and set(aliases)<=ids and all(isinstance(v,dict) and set(v) in ({'unit_column'},{'fixed_unit'}) for v in units.values()),'Declara unidades para cada campo y alias sólo para IDs aplicables.')
    placeholder={f:{'value_column':f'CANDIDATE_VALUE_{i}',**units[f]} for i,f in enumerate(fields)}
    closure.validate([(name,blob)],contract,{name:{'role':role,**locator,'id_column':'CANDIDATE_ID','fields':placeholder,'aliases':aliases}})
    canonical_ids={ch['id'] for ch in contract['changes']};local={identity:aliases.get(identity,identity) for identity in canonical_ids}
    require(len(set(local.values()))==len(local) and all(v==k or v not in canonical_ids for k,v in local.items()),'Alias colisiona con identidad declarada.')
    base={'schema':'office-mapping-candidates/v1','source_sha256':closure.sha(blob),'source_bytes':len(blob),'filename':name,'request_sha256':closure.digest(selection),'locator':locator,'role':role,'contract_sha256':closure.digest(contract),'read_only':True,'authority_inferred':False,'writeability_inferred':False,'mapping_applied':False}
    def result(status,reason,candidate=None):
        report={**base,'status':status,'reason':reason,'candidate':candidate};report['report_sha256']=closure.digest(report);return report
    book=None
    try:
        if fmt=='csv':_,rows,_=closure.parse_csv(blob,locator['delimiter'])
        elif fmt=='xlsx':
            book=Workbook(blob,locator['worksheet'],locator['header_row']);rows=book.rows
            if book.formulas or book.hidden_rows or book.hidden_columns:return result('review_required','hidden_or_unsupported_dependencies')
            # Worksheet/header scope has no separately declared column span.
            # A populated cell below an empty header risks an omitted ID or
            # value candidate. Do not identify a unique subset by convenience.
            headers=set(book.columns)
            if any(r>=book.header_row and col not in headers and (cell.value or cell.kind!="blank")
                   for (r,col),cell in book.cells.items()):
                return result('review_required','ambiguous_headers_or_rows')
        else:
            book=DocxTable(blob,locator['table_index'],locator['header_row']);rows=book.rows
            if book.read_only_reasons:return result('review_required','hidden_or_unsupported_dependencies')
        header=rows[0]
        if not (2<=len(header)<=closure.MAX_COLUMNS and len(rows)<=closure.MAX_ROWS and all(closure.safe_text(h) for h in header) and len(set(h.casefold() for h in header))==len(header) and all(len(row)==len(header) for row in rows)):
            return result('review_required','ambiguous_headers_or_rows')
        # Reject unsupported/hidden/formula-like literal cells across chosen
        # rows to avoid selecting convenient values in a partially unreadable table.
        for i,row in enumerate(rows[1:],1):
            for j,value in enumerate(row):
                if value and not closure.safe_text(value):return result('review_required','nonliteral_cells')
                if book:
                    cell=book.cell(i,j)
                    if cell.reason or (cell.kind!='blank' and not cell.writable):return result('review_required','nonliteral_cells')
        unit_cols={v['unit_column'] for v in units.values() if 'unit_column' in v}
        if not unit_cols<=set(header):return result('review_required','declared_unit_missing')
        id_candidates=[]
        for j,h in enumerate(header):
            if h in unit_cols:continue
            values=[row[j] for row in rows[1:]];counts=Counter(values)
            if not all(closure.token(v) and counts[v]==1 for v in values):continue
            if all(counts[local[ch['id']]]==1 and (local[ch['id']]==ch['id'] or not counts[ch['id']]) for ch in applicable):id_candidates.append((j,{v:i for i,v in enumerate(values,1)}))
        if len(id_candidates)!=1:return result('review_required','missing_or_ambiguous_id_column')
        id_idx,row_index=id_candidates[0];mapping={};used=set(unit_cols)|{header[id_idx]}
        for field in fields:
            changes=[ch for ch in applicable if ch['field']==field];binding=units[field]
            if 'fixed_unit' in binding:
                if any(ch['unit']!=binding['fixed_unit'] for ch in changes):return result('review_required','declared_unit_mismatch')
            elif any(rows[row_index[local[ch['id']]]][header.index(binding['unit_column'])]!=ch['unit'] for ch in changes):return result('review_required','declared_unit_mismatch')
            candidates=[h for j,h in enumerate(header) if h not in unit_cols and j!=id_idx and all(rows[row_index[local[ch['id']]]][j] in (ch['old'],ch['new']) for ch in changes)]
            if len(candidates)!=1 or candidates[0] in used:return result('review_required','missing_or_ambiguous_value_column')
            mapping[field]={ 'value_column':candidates[0],**binding};used.add(candidates[0])
        return result('unique_literal_candidate_review_required','exact_declared_ids_values_units_only',{'id_column':header[id_idx],'fields':mapping,'aliases':aliases,'matched_changes':len(applicable)})
    except (ValueError,UnicodeError,KeyError,TypeError,IndexError):return result('review_required','source_not_supported')
