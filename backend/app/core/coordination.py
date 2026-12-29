"""Bounded PDF package preflight. Explicit textual evidence only; never code compliance."""
import re
import unicodedata
from collections import defaultdict
from dataclasses import dataclass

import fitz

DISCIPLINES = {
    'arquitectura', 'estructura', 'electricidad', 'agua_potable', 'alcantarillado',
    'aguas_lluvias', 'residuos', 'climatizacion', 'gas', 'incendios', 'telecomunicaciones',
    'otra',
}
MAX_PAGES = 100
MAX_LINE = 240
CODE = r'[A-Z]{1,8}(?:[-_.][A-Z0-9]{1,12})*[-_.]?\d{1,6}[A-Z]?(?![A-Z0-9_.-])'
SHEET = re.compile(rf'^\s*(?:LAMINA|PLANO|CODIGO DE (?:LAMINA|PLANO))\s*(?:N[°ºO.]\s*)?[:#]\s*({CODE})\s*$', re.I)
REVISION = re.compile(r'^\s*(?:REVISION|REV)\s*[:#]\s*([A-Z0-9][A-Z0-9._-]{0,15})\s*$', re.I)
REFERENCE = re.compile(rf'\b(?:VER|CONSULTAR)\s+(?:LAMINA|PLANO)\s*[:#]?\s*({CODE})', re.I)


def normalize(value):
    return ''.join(c for c in unicodedata.normalize('NFKD', value.upper()) if not unicodedata.combining(c))


@dataclass(frozen=True)
class Document:
    name: str
    discipline: str
    content: bytes


def extract_document(doc: Document, remaining_pages: int):
    if not doc.content.startswith(b'%PDF-'):
        raise ValueError('El archivo no tiene una cabecera PDF válida.')
    with fitz.open(stream=doc.content, filetype='pdf') as pdf:
        if pdf.needs_pass:
            raise ValueError('PDF protegido con contraseña.')
        if pdf.page_count < 1 or pdf.page_count > remaining_pages:
            raise ValueError(f'El paquete supera el límite de {MAX_PAGES} páginas o contiene un PDF vacío.')
        pages = []
        for i, page in enumerate(pdf):
            lines = []
            for block in page.get_text('dict', flags=fitz.TEXTFLAGS_TEXT).get('blocks', []):
                for line in block.get('lines', []):
                    raw = ''.join(s['text'] for s in line['spans']).strip()
                    if not raw:
                        continue
                    lines.append((raw, [round(v, 2) for v in line['bbox']]))
            def evidence(raw, box):
                return {'file': doc.name, 'discipline': doc.discipline, 'page': i+1,
                        'text': raw[:MAX_LINE], 'bbox_pt': box}
            def values(pattern):
                return [{'value': m.group(1).upper(), 'evidence': evidence(raw, box)}
                        for raw, box in lines for m in pattern.finditer(normalize(raw))]
            pages.append({'file': doc.name, 'discipline': doc.discipline, 'page': i+1,
                          'text_available': bool(lines), 'sheet_codes': values(SHEET),
                          'revisions': values(REVISION), 'references': values(REFERENCE)})
        return pages


def review_package(documents: list[Document], expected: list[str]):
    if not documents or not expected:
        raise ValueError('Adjunta planos y declara las especialidades que esperas revisar.')
    if any(d.discipline not in DISCIPLINES for d in documents) or not set(expected) <= DISCIPLINES:
        raise ValueError('Especialidad desconocida.')
    if len({d.name.casefold() for d in documents}) != len(documents):
        raise ValueError('Usa nombres de archivo únicos para que las evidencias sean identificables.')
    pages = []
    for doc in documents:
        pages.extend(extract_document(doc, MAX_PAGES - len(pages)))
    findings = []
    def add(kind, message, evidence, **extra):
        findings.append({'kind': kind, 'message': message, 'evidence': evidence, **extra})
    present = {d.discipline for d in documents}
    for discipline in sorted(set(expected) - present):
        add('discipline_missing', f'No se recibió un archivo declarado como {discipline}.', [], discipline=discipline)
    register = defaultdict(list)
    complete_register = True
    for page in pages:
        base = {k: page[k] for k in ('file', 'discipline', 'page')}
        if not page['text_available']:
            add('unreadable_page', 'La página no tiene texto extraíble; requiere OCR o revisión humana.', [base])
            complete_register = False
            continue
        codes = {item['value'] for item in page['sheet_codes']}
        if len(codes) != 1:
            add('sheet_identity_unverified', 'No se pudo identificar un código único de lámina por rótulo explícito.',
                [x['evidence'] for x in page['sheet_codes']] or [base])
            complete_register = False
            continue
        code = next(iter(codes))
        register[code].append(page)
        if len({r['value'] for r in page['revisions']}) != 1:
            add('revision_unverified', f'No se pudo identificar una revisión única de {code}.',
                [r['evidence'] for r in page['revisions']] or [base])
    for code, matches in sorted(register.items()):
        if len(matches) > 1:
            revisions = {r['value'] for p in matches for r in p['revisions']}
            kind = 'conflicting_revisions' if len(revisions) > 1 else 'duplicate_sheet_code'
            add(kind, f'El código {code} aparece en múltiples páginas; confirmar emisión vigente y alcance.',
                [i['evidence'] for p in matches for i in p['sheet_codes'] + p['revisions']])
    for page in pages:
        for ref in page['references']:
            if ref['value'] not in register:
                add('reference_not_located', f"No se localizó la referencia explícita {ref['value']} en el registro extraído.",
                    [ref['evidence']], register_complete=complete_register)
    return {
        'status': 'review_required', 'scope': 'preflight_documental',
        'expected_disciplines': sorted(set(expected)), 'received_disciplines': sorted(present),
        'page_count': len(pages), 'registered_pages': sum(len(p) for p in register.values()),
        'text_pages': sum(p['text_available'] for p in pages), 'findings': findings, 'pages': pages,
        'limitations': ['No verifica geometría, interferencias, dimensionamiento ni normativa.',
                        'No realiza OCR; texto ausente o rótulo ambiguo no significa cumplimiento.',
                        'Los archivos y especialidades son declarados por el usuario; una referencia no localizada no prueba que falte en el proyecto.',
                        'No certifica ni aprueba planos; las observaciones requieren revisión profesional.'],
    }
