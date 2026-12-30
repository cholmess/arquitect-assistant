"""Optional read-only literal candidate discovery; never verifies or binds an issue.

Unique means exactly one observed literal code per format across a complete,
bounded scan of the supplied package. An unknown code on any relevant position
or unsupported source prevents claiming global uniqueness for that format.
The ordinary issue gate independently reopens originals and supplied bindings.
"""
import json
import fitz
from app.core import issue_gate as gate

MAX_TARGETS = 80
MAX_OUTPUT = 512 * 1024
SCHEMA = 'strict-gate-binding-candidates/v1'


def valid_transport(options, sizes):
    return (isinstance(options, dict) and set(options) == {'names', 'config'}
            and isinstance(options['names'], list) and 1 <= len(options['names']) <= 12
            and isinstance(options['config'], dict) and len(sizes) == len(options['names']) + 1
            and all(type(n) is int and n > 0 for n in sizes)
            and sizes[0] <= gate.MAX_CSV and all(n <= gate.MAX_FILE for n in sizes[1:])
            and sum(sizes[1:]) <= gate.MAX_PACKAGE
            and all(gate.safe_name(n, '.pdf') or gate.safe_name(n, '.dxf') for n in options['names'])
            and len({n.casefold() for n in options['names']}) == len(options['names'])
            and len(json.dumps(options['config'], ensure_ascii=False).encode()) <= 64 * 1024)


def _issued(doc, layout, config):
    # Exact eligibility rule from whole-package issue gate; ordinary auxiliary
    # modelspace and empty paper layouts are not treated as issued sheets.
    has_title = any(e.dxf.name.casefold() == config['dxf_block'].casefold() for e in layout.query('INSERT'))
    visible_paper = not layout.is_modelspace and any(e.dxftype() != 'VIEWPORT' or e.dxf.get('id', 1) > 1 for e in layout)
    return has_title or visible_paper


def _literal_evidence(evidence, fmt):
    code, rev = evidence.get('code') or {}, evidence.get('revision') or {}
    def observed(item):
        return (item.get('status') == 'observed' and gate.token(item.get('value'))
                and (fmt != 'pdf' or item.get('visibility') == gate.STRICT_PDF_VISIBILITY))
    exact_code = observed(code)
    exact_rev = observed(rev)
    def status(item, exact):
        return 'observed' if exact else ('unverified_literal' if item.get('status') == 'observed' else item.get('status') or evidence.get('status') or 'unverified')
    return {
        'code_status': status(code, exact_code),
        'code': code['value'] if exact_code else None,
        'revision_status': status(rev, exact_rev),
        'revision': rev['value'] if exact_rev else None,
    }


def discover(register_csv, files, config):
    options = {'names': [n for n, _ in files], 'config': config}
    if not valid_transport(options, [len(register_csv), *(len(b) for _, b in files)]):
        raise ValueError('Fuentes del barrido fuera de límites; usa vínculos manuales o divide la emisión.')
    config = gate.validate(config)
    if gate.PDF_POLICY_FIELD in config:
        raise ValueError("El barrido de candidatos sólo admite política PDF v2 original; utiliza control manual para v3.")
    if gate.DXF_SELECTOR_FIELD in config:
        raise ValueError("El barrido de candidatos no admite selector DXF por lámina; declara los vínculos literales manualmente.")
    expected = list(gate.expected_register(register_csv).values())
    wanted = {s['sheet_id']: s for s in expected}  # literal equality, not casefold match
    observed = {'pdf': {}, 'dxf': {}}
    coverage = {'pdf': True, 'dxf': True}
    inputs, records, inventory = [], [], []
    pdf_docs, cad_docs, targets = [], [], []
    try:
        for name, blob in files:
            fmt = 'pdf' if name.lower().endswith('.pdf') else 'dxf'
            meta = {'filename': name, 'sha256': gate.sha(blob), 'format': fmt}
            inputs.append(meta)
            try:
                if fmt == 'pdf':
                    if not blob.startswith(b'%PDF-'):
                        raise ValueError()
                    doc = fitz.open(stream=blob, filetype='pdf')
                    pdf_docs.append(doc)
                    if doc.needs_pass or doc.is_encrypted or doc.is_repaired or not 1 <= doc.page_count <= 100:
                        raise ValueError()
                    positions = list(range(1, doc.page_count + 1))
                    inventory.append({**meta, 'status': 'parsed', 'page_count': doc.page_count})
                else:
                    doc = gate.read_document(blob)
                    cad_docs.append(doc)
                    if len(doc.layouts) > 101:
                        raise ValueError()
                    layouts = [l.name for l in doc.layouts]
                    positions = [l.name for l in doc.layouts if _issued(doc, l, config)]
                    inventory.append({**meta, 'status': 'parsed', 'layouts': layouts, 'issued_layouts': positions})
                targets.extend((meta, doc, pos) for pos in positions)
            except Exception:
                coverage[fmt] = False
                inventory.append({**meta, 'status': 'unsupported'})
        if len(targets) > MAX_TARGETS:
            raise ValueError(f'Barrido opcional limitado a {MAX_TARGETS} páginas/layouts emitidos; divide la emisión o usa vínculos manuales.')
        for meta, doc, pos in targets:
            fmt = meta['format']
            location = {'page': pos} if fmt == 'pdf' else {'layout': pos}
            try:
                ev = gate.pdf_evidence(doc, pos, config) if fmt == 'pdf' else gate.cad_evidence(doc, pos, config)
                literal = _literal_evidence(ev, fmt)
            except Exception:
                literal = {'code_status': 'unverified', 'code': None, 'revision_status': 'unverified', 'revision': None}
            row = {**meta, **location, **literal}
            records.append(row)
            if literal['code'] is None:
                coverage[fmt] = False
            elif literal['code'] in wanted:
                observed[fmt].setdefault(literal['code'], []).append(row)
        rows = []
        for sid, item in wanted.items():
            p, d = observed['pdf'].get(sid, []), observed['dxf'].get(sid, [])
            counts = {'pdf': len(p), 'dxf': len(d)}
            row = {'expected': item, 'counts': counts, 'candidate': None, 'warnings': []}
            if not all(coverage.values()):
                row['reason'] = 'incomplete_global_scan'
            elif any(n > 1 for n in counts.values()):
                row['reason'] = 'duplicate_literal_code'
            elif any(n != 1 for n in counts.values()):
                row['reason'] = 'missing_literal_code'
            else:
                row['reason'] = 'unique_literal_pair'
                row['candidate'] = {'pdf': p[0], 'dxf': d[0]}
                for fmt, value in row['candidate'].items():
                    if value['revision_status'] != 'observed':
                        row['warnings'].append({'format': fmt, 'reason': 'revision_unverified'})
                    elif value['revision'] != item['revision']:
                        row['warnings'].append({'format': fmt, 'reason': 'revision_mismatch'})
                    if item.get(fmt + '_sha256') and item[fmt + '_sha256'] != value['sha256']:
                        row['warnings'].append({'format': fmt, 'reason': 'file_hash_mismatch'})
            rows.append(row)
        return {'schema': SCHEMA, 'pdf_identity_policy': gate.PDF_IDENTITY_POLICY,
                'register_sha256': gate.sha(register_csv), 'config': config, 'input_files': inputs,
                'coverage': coverage, 'inventory': inventory, 'observations': records, 'rows': rows,
                'unique_pairs': sum(r['candidate'] is not None for r in rows),
                'unregistered_observations': sum(r['code'] is not None and r['code'] not in wanted for r in records),
                'human_confirmation_required': True, 'gate_verification_performed': False}
    finally:
        for doc in pdf_docs:
            doc.close()
