"""Version comparison: explicit sheet identity, bounded signals, evidenced review queue."""
from collections import defaultdict

from app.core.coordination import review_package

MAX_EDITION_PAGES = 50


def pointer(page):
    if not page:
        return None
    return {k: page.get(k) for k in (
        'file', 'file_sha256', 'discipline', 'page', 'effective_sheet_code',
        'effective_revision', 'sheet_code_source', 'revision_source', 'signature', 'text_source'
    )}


def index(pages):
    by_code, unknown = defaultdict(list), []
    for page in pages:
        if page['effective_sheet_code'] is None:
            unknown.append(pointer(page))
        else:
            by_code[page['effective_sheet_code']].append(page)
    return by_code, unknown


def compare_editions(baseline, current, expected, baseline_corrections=None, current_corrections=None, ocr=False):
    before = review_package(baseline, expected, ocr, baseline_corrections, True, MAX_EDITION_PAGES)
    after = review_package(current, expected, ocr, current_corrections, True, MAX_EDITION_PAGES)
    old, old_unknown = index(before['pages'])
    new, new_unknown = index(after['pages'])
    changes = []
    for code in sorted(old.keys() | new.keys()):
        a, b = old.get(code, []), new.get(code, [])
        if len(a) > 1 or len(b) > 1:
            changes.append({'sheet_code': code, 'status': 'ambiguous_identity', 'before': [pointer(p) for p in a],
                            'after': [pointer(p) for p in b], 'signals': ['duplicate_code']})
            continue
        left, right = (a[0] if a else None), (b[0] if b else None)
        signals = []
        if left is None or right is None:
            status = 'not_located_in_baseline' if left is None else 'not_located_in_current'
        elif left['discipline'] != right['discipline']:
            status = 'ambiguous_identity'
            signals.append('discipline_changed')
        else:
            if left['effective_revision'] is None or right['effective_revision'] is None:
                signals.append('revision_unverified')
            elif left['effective_revision'] != right['effective_revision']:
                signals.append('revision_label_changed')
            if left['signature'] and right['signature']:
                if left['signature']['visual_sha256'] != right['signature']['visual_sha256']:
                    signals.append('render_changed')
                if left['signature']['native_text_sha256'] != right['signature']['native_text_sha256']:
                    signals.append('native_text_changed')
            else:
                signals.append('signature_unavailable')
            if any(s in signals for s in ('render_changed','native_text_changed','revision_label_changed')):
                status = 'difference_detected'
            elif 'signature_unavailable' in signals:
                status = 'comparison_incomplete'
            else:
                status = 'no_difference_detected_at_preview'
        changes.append({'sheet_code': code, 'status': status, 'before': [pointer(p) for p in a],
                        'after': [pointer(p) for p in b], 'signals': signals})

    # A reference is evidence of a link, never proof that a technical update is necessary.
    # Only uniquely identified current pages and native reference tokens generate this queue.
    changed = {c['sheet_code']: c for c in changes if c['status'] in (
        'difference_detected', 'not_located_in_current', 'not_located_in_baseline'
    )}
    impacts = []
    for code, matches in sorted(new.items()):
        if len(matches) != 1:
            continue
        page = matches[0]
        for ref in page['references']:
            target = ref['value']
            if target == code or target not in changed or ref['evidence']['source'] != 'native':
                continue
            impacts.append({'status': 'human_review_required', 'referencing_sheet': pointer(page),
                            'target_sheet': target, 'target_change': changed[target]['status'],
                            'evidence': ref['evidence']})
    return {
        'status': 'review_required',
        'baseline': {'page_count': before['page_count'], 'unknown_pages': old_unknown,
                     'findings': before['findings'], 'received_disciplines': before['received_disciplines']},
        'current': {'page_count': after['page_count'], 'unknown_pages': new_unknown,
                    'findings': after['findings'], 'received_disciplines': after['received_disciplines']},
        'changes': changes, 'reference_review_queue': impacts,
        'limitations': [
            'Un código no localizado no confirma creación, eliminación ni renombre de lámina. Revisar paquetes, alcance y rótulos.',
            'Comparación del render gris acotado (máximo 1600 px de lado) y texto nativo: puede omitir cambios pequeños, colores, capas, datos CAD o detalles no visibles. No detectado no significa idéntico.',
            'Un cambio de revisión o render puede ser solo rótulo, escala, posición o anotación. No identifica el cambio de diseño.',
            'Cola solo de referencias explícitas de texto nativo entre láminas identificables; no infiere dependencias, interferencias ni cambios técnicos requeridos. Requiere revisión profesional.',
        ],
    }
