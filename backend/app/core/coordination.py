"""Bounded PDF package preflight with provenance; never code compliance."""
import hashlib
import math
import re
import unicodedata
from collections import defaultdict
from dataclasses import dataclass

import fitz
from app.core.coordination_ocr import MAX_OCR_PAGES, available_language, extract_ocr_lines

DISCIPLINES = {
    'arquitectura', 'estructura', 'electricidad', 'agua_potable', 'alcantarillado',
    'aguas_lluvias', 'residuos', 'climatizacion', 'gas', 'incendios', 'telecomunicaciones', 'otra',
}
MAX_PAGES = 100
MAX_LINE = 240
CODE = r'[A-Z]{1,8}(?:[-_.][A-Z0-9]{1,12})*[-_.]?\d{1,6}[A-Z]?(?![A-Z0-9_.-])'
REV = r'[A-Z0-9][A-Z0-9._-]{0,15}'
SHEET = re.compile(rf'^\s*(?:LAMINA|PLANO|CODIGO DE (?:LAMINA|PLANO))\s*(?:N[°ºO.]\s*)?[:#]\s*({CODE})\s*$', re.I)
REVISION = re.compile(rf'^\s*(?:REVISION|REV)\s*[:#]\s*({REV})\s*$', re.I)
REFERENCE = re.compile(rf'\b(?:VER|CONSULTAR)\s+(?:LAMINA|PLANO)\s*[:#]?\s*({CODE})', re.I)


def normalize(value):
    return ''.join(c for c in unicodedata.normalize('NFKD', value.upper()) if not unicodedata.combining(c))


@dataclass(frozen=True)
class Document:
    name: str
    discipline: str
    content: bytes


@dataclass
class OCRBudget:
    enabled: bool = False
    attempted: int = 0
    language: str | None = None
    checked: bool = False

    def read(self, page):
        if not self.enabled:
            return [], 'not_requested'
        if self.attempted >= MAX_OCR_PAGES:
            return [], 'budget_exhausted'
        if not self.checked:
            self.checked = True
            try:
                self.language = available_language()
            except Exception:
                self.language = None
        if not self.language:
            return [], 'unavailable'
        self.attempted += 1
        try:
            lines = extract_ocr_lines(page, self.language)
            return lines, 'read' if lines else 'no_text'
        except Exception:
            return [], 'failed'


def page_signatures(page, native_lines):
    """Bounded rendering and native text fingerprint, independent of PDF container."""
    try:
        width, height = page.rect.width, page.rect.height
        if not all(math.isfinite(v) and v > 0 for v in (width, height)):
            return None
        scale = min(2.0, 1600 / max(width, height))
        pix = page.get_pixmap(matrix=fitz.Matrix(scale, scale), colorspace=fitz.csGRAY, alpha=False, annots=True)
        if pix.width < 1 or pix.height < 1 or pix.width * pix.height > 2_570_000:
            return None
        visual = hashlib.sha256(f'{width:.3f},{height:.3f},{pix.width},{pix.height}:'.encode())
        visual.update(pix.samples)
        native = hashlib.sha256(repr(native_lines).encode()).hexdigest()
        return {'visual_sha256': visual.hexdigest(), 'native_text_sha256': native}
    except Exception:
        return None


def extract_document(doc: Document, remaining_pages: int, budget=None, fingerprints=False):
    budget = budget or OCRBudget()
    if not doc.content.startswith(b'%PDF-'):
        raise ValueError('El archivo no tiene una cabecera PDF válida.')
    digest = hashlib.sha256(doc.content).hexdigest()
    with fitz.open(stream=doc.content, filetype='pdf') as pdf:
        if pdf.needs_pass:
            raise ValueError('PDF protegido con contraseña.')
        if pdf.page_count < 1 or pdf.page_count > remaining_pages:
            raise ValueError('El paquete supera el límite de páginas o contiene un PDF vacío.')
        pages = []
        for i, page in enumerate(pdf):
            lines = []
            for block in page.get_text('dict', flags=fitz.TEXTFLAGS_TEXT).get('blocks', []):
                for line in block.get('lines', []):
                    raw = ''.join(s['text'] for s in line['spans']).strip()
                    if raw:
                        lines.append((raw, [round(v, 2) for v in line['bbox']], None))
            signature = page_signatures(page, lines) if fingerprints else None
            source, ocr_status = 'native', 'not_needed'
            if not lines:
                lines, ocr_status = budget.read(page)
                source = 'ocr' if lines else 'none'
            def evidence(raw, box, confidence):
                item = {'file': doc.name, 'file_sha256': digest, 'discipline': doc.discipline, 'page': i+1,
                        'text': raw[:MAX_LINE], 'bbox_pt': box, 'source': source}
                if confidence is not None:
                    item['ocr_min_word_confidence'] = confidence
                return item
            def values(pattern):
                return [{'value': m.group(1).upper(), 'evidence': evidence(raw, box, confidence)}
                        for raw, box, confidence in lines for m in pattern.finditer(normalize(raw))]
            pages.append({'file': doc.name, 'file_sha256': digest, 'discipline': doc.discipline, 'page': i+1,
                          'text_available': bool(lines), 'text_source': source, 'ocr_status': ocr_status,
                          'ocr_language': budget.language if source == 'ocr' else None,
                          'sheet_codes': values(SHEET), 'revisions': values(REVISION), 'references': values(REFERENCE)})
            if fingerprints:
                pages[-1]['signature'] = signature
        return pages


def apply_corrections(pages, corrections):
    if not isinstance(corrections, list) or len(corrections) > MAX_PAGES:
        raise ValueError('Correcciones inválidas o demasiadas correcciones.')
    scope = {(p['file'], p['file_sha256'], p['page']): p for p in pages}
    seen = set()
    for correction in corrections:
        if not isinstance(correction, dict) or set(correction) - {'file', 'file_sha256', 'page', 'sheet_code', 'revision'}:
            raise ValueError('Formato de corrección inválido.')
        if not isinstance(correction.get('file'), str) or not isinstance(correction.get('file_sha256'), str) or type(correction.get('page')) is not int:
            raise ValueError('La corrección debe identificar archivo, huella y página.')
        key = (correction['file'], correction['file_sha256'], correction['page'])
        if key not in scope or key in seen:
            raise ValueError('Corrección duplicada o no coincide con la versión exacta del PDF.')
        seen.add(key)
        p = scope[key]
        if not ('sheet_code' in correction or 'revision' in correction):
            raise ValueError('La corrección no contiene datos.')
        manual = {}
        for field, pattern in [('sheet_code', CODE), ('revision', REV)]:
            if field not in correction:
                continue
            value = correction[field]
            # null explicitly marks a field unknown, overriding unreliable extraction.
            if value is None:
                manual[field] = None
                continue
            if not isinstance(value, str) or not re.fullmatch(pattern, normalize(value.strip())):
                raise ValueError(f'Formato inválido para {field}.')
            manual[field] = normalize(value.strip())
        p['manual_correction'] = manual
    for p in pages:
        manual = p.get('manual_correction', {})
        for single, plural in [('sheet_code', 'sheet_codes'), ('revision', 'revisions')]:
            values = p[plural]
            # Unconfirmed OCR never resolves an identity/revision in the register.
            native_values = {v['value'] for v in values if v['evidence']['source'] == 'native'}
            effective = next(iter(native_values)) if len(native_values) == 1 else None
            provenance = 'native' if effective is not None else 'unverified'
            # Manual value is explicitly asserted, not independently verified.
            if single in manual:
                effective, provenance = manual[single], 'manual' if manual[single] is not None else 'manual_unknown'
            p[f'effective_{single}'] = effective
            p[f'{single}_source'] = provenance


def page_evidence(page, field):
    if field in page.get('manual_correction', {}):
        return [{'file': page['file'], 'file_sha256': page['file_sha256'], 'discipline': page['discipline'],
                 'page': page['page'], 'source': 'manual', 'text': f"{field}: {page['manual_correction'][field] or 'sin confirmar'}"}]
    return [x['evidence'] for x in page['sheet_codes' if field == 'sheet_code' else 'revisions']]


def review_package(documents: list[Document], expected: list[str], ocr=False, corrections=None, fingerprints=False, max_pages=MAX_PAGES):
    if not documents or not expected:
        raise ValueError('Adjunta planos y declara las especialidades que esperas revisar.')
    if any(d.discipline not in DISCIPLINES for d in documents) or not set(expected) <= DISCIPLINES:
        raise ValueError('Especialidad desconocida.')
    if len({d.name.casefold() for d in documents}) != len(documents):
        raise ValueError('Usa nombres de archivo únicos para que las evidencias sean identificables.')
    budget = OCRBudget(enabled=ocr)
    pages = []
    for doc in documents:
        pages.extend(extract_document(doc, max_pages - len(pages), budget, fingerprints))
    apply_corrections(pages, corrections if corrections is not None else [])
    findings = []
    def add(kind, message, evidence, **extra):
        findings.append({'kind': kind, 'message': message, 'evidence': evidence, **extra})
    present = {d.discipline for d in documents}
    for discipline in sorted(set(expected) - present):
        add('discipline_missing', f'No se recibió un archivo declarado como {discipline}.', [], discipline=discipline)
    register = defaultdict(list)
    complete_register = True
    for page in pages:
        base = {k: page[k] for k in ('file', 'file_sha256', 'discipline', 'page')}
        if not page['text_available']:
            add('unreadable_page', 'La página no tiene texto extraíble; requiere revisión humana.', [base], ocr_status=page['ocr_status'])
            # Manual identity does not mean the contents have been read.
            complete_register = False
            if page['effective_sheet_code'] is None:
                continue
        if page['effective_sheet_code'] is None:
            add('sheet_identity_unverified', 'No se pudo identificar un código único de lámina por rótulo explícito confirmado.',
                page_evidence(page, 'sheet_code') or [base])
            complete_register = False
            continue
        code = page['effective_sheet_code']
        register[code].append(page)
        if page['effective_revision'] is None:
            add('revision_unverified', f'No se pudo identificar una revisión única de {code}.', page_evidence(page, 'revision') or [base])
    for code, matches in sorted(register.items()):
        if len(matches) > 1:
            revisions = {p['effective_revision'] for p in matches if p['effective_revision'] is not None}
            kind = 'conflicting_revisions' if len(revisions) > 1 else 'duplicate_sheet_code'
            add(kind, f'El código {code} aparece en múltiples páginas; confirmar emisión vigente y alcance.',
                [i for p in matches for i in page_evidence(p, 'sheet_code') + page_evidence(p, 'revision')])
    for page in pages:
        for ref in page['references']:
            if ref['value'] not in register:
                add('reference_not_located', f"No se localizó la referencia explícita {ref['value']} en el registro extraído.",
                    [ref['evidence']], register_complete=complete_register, reference_requires_confirmation=ref['evidence']['source'] == 'ocr')
    return {
        'status': 'review_required', 'scope': 'preflight_documental',
        'expected_disciplines': sorted(set(expected)), 'received_disciplines': sorted(present),
        'page_count': len(pages), 'registered_pages': sum(len(p) for p in register.values()),
        'text_pages': sum(p['text_available'] for p in pages), 'ocr_attempted_pages': budget.attempted,
        'ocr_language': budget.language, 'findings': findings, 'pages': pages,
        'limitations': ['No verifica geometría, interferencias, dimensionamiento ni normativa.',
                        'OCR opcional y limitado a 8 páginas sin texto nativo; sus códigos y revisiones requieren confirmación manual. Texto ausente o ambiguo no significa cumplimiento.',
                        'Los archivos, especialidades y correcciones son declarados por el usuario; una referencia no localizada no prueba que falte en el proyecto.',
                        'No certifica ni aprueba planos; las observaciones requieren revisión profesional.'],
    }
