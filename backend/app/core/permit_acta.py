"""Reading the observations of a municipality and answering them.

Reading is by rules: numbers, articles and the words of each subject. What the
rules do not recognise goes to the architect as it was written. An answer only
says «corregido» when the sheets made afterwards pass the check it refers to.
"""
import datetime
import io
import re
import zipfile

from app.core.pdf_processor import PDFProcessor
from app.core.permit_norms import place, plain
from app.core.permit_review import CLEAR, FIX, LOOK, MISSING, comma, compass, m, manual, move_proposal, outward

MAX_FILE, MAX_TEXT, MAX_ITEMS, MAX_ITEM = 10 * 1024 * 1024, 120_000, 120, 2500
MONTHS = ('enero', 'febrero', 'marzo', 'abril', 'mayo', 'junio', 'julio', 'agosto', 'septiembre', 'octubre', 'noviembre', 'diciembre')
DAYS = 60  # OGUC 1.4.9
DATE = re.compile(r'(\d{1,2})\s*(?:de\s+)?(' + '|'.join(MONTHS) + r')\s*(?:de[l]?\s+)?(\d{4})|(\d{1,2})[/.-](\d{1,2})[/.-](\d{4})', re.I)
ARTICLE = re.compile(r'(?<![\d.,])([1-7]\.\d{1,2}\.\d{1,2})(?![\d,]|\.\d)')
# «1.», «1)», «1.-», «N° 1», «Observación 1:», «a)». Never the start of an article, a date or a measure.
ITEM = re.compile(r'^\s*(?:(?:observaci[oó]n|obs\.?)\s*)?(?:n[°ºo.]*\s*)?(\d{1,3})\s*(?:\.\s*-|\.\s*\)|[.)\-–:°º]|\s*$)\s*(?![\d])(.*)$', re.I)
CELL = re.compile(r'^\s*(\d{1,3})\s{2,}(?=[A-ZÁÉÍÓÚÑ])(.*)$')
END = re.compile(r'^\s*(?:saluda(?:\s+atentamente)?|atentamente|sin otro particular|director[a]?\s+de\s+obras|distribuci[oó]n\s*:|nota\s*:|plazo\s*:|en conformidad (?:a|con)|de acuerdo (?:a|con) (?:lo )?(?:dispuesto|establecido)|el interesado (?:dispone|tiene|deber[aá])|se otorga un plazo|dispone de un plazo)', re.I)
SECTION = re.compile(r'^\s*(?:[IVX]+\s*[.\-)]|[A-Z]\s*[.)]\s*-?)\s*\S')
NOISE = re.compile(r'^\s*(?:p[aá]gina\s*)?\d{1,3}\s*(?:de|/)\s*\d{1,3}\s*$', re.I)


def text_of(blob, name):
    if not blob or len(blob) > MAX_FILE:
        raise ValueError('El acta está vacía o supera 10 MB.')
    kind = name.lower().rsplit('.', 1)[-1]
    if kind == 'pdf':
        pages, _ = PDFProcessor().extract_pages_from_pdf(blob)
        return '\n'.join(t for _, _, t in pages), any(method == 'ocr' for _, method, _ in pages)
    if kind in ('jpg', 'jpeg', 'png'):
        return PDFProcessor().extract_text_from_image(blob, 'PNG' if kind == 'png' else 'JPEG'), True
    if kind == 'docx':
        import docx
        try:
            with zipfile.ZipFile(io.BytesIO(blob)) as z:
                if sum(i.file_size for i in z.infolist()) > 60 * 1024 * 1024:
                    raise ValueError('El documento Word es demasiado grande.')
            body = docx.Document(io.BytesIO(blob))
        except (zipfile.BadZipFile, KeyError) as exc:
            raise ValueError('No se pudo abrir el documento Word.') from exc
        lines, count = [], 0
        for block in body.iter_inner_content():
            if hasattr(block, 'rows'):
                for row in block.rows:
                    cells = list(dict.fromkeys(c.text.strip() for c in row.cells))
                    lines.append('  '.join(c for c in cells if c))
            else:
                numbered = block._p.pPr is not None and block._p.pPr.numPr is not None
                count = count + 1 if numbered and block.text.strip() else count
                lines.append(f'{count}. {block.text}' if numbered and block.text.strip() and not ITEM.match(block.text) else block.text)
        return '\n'.join(lines), False
    if kind == 'txt':
        try:
            return blob.decode('utf-8-sig'), False
        except UnicodeDecodeError:
            return blob.decode('latin-1'), False
    raise ValueError('Sube el acta en PDF, Word, imagen o texto.')


def iso(match):
    try:
        if match.group(2):
            return datetime.date(int(match.group(3)), MONTHS.index(match.group(2).lower()) + 1, int(match.group(1))).isoformat()
        return datetime.date(int(match.group(6)), int(match.group(5)), int(match.group(4))).isoformat()
    except ValueError:
        return None


def header(text):
    top = text[:4000]
    number = re.search(r'acta(?:\s+de\s+observaciones)?\s*(?:n[°ºro.]*|num(?:ero)?\.?)\s*:?\s*([\w./-]*\d[\w./-]*)', top, re.I)
    record = re.search(r'(?:expediente|solicitud|ingreso|s\.?p\.?e\.?)[^\n\d]{0,40}?(?:n[°ºro.]*)?\s*:?\s*([\w./-]*\d[\w./-]*)', top, re.I)
    town = re.search(r'municipalidad\s+de\s+([A-Za-zÁÉÍÓÚÑáéíóúñ\' ]{3,40})', top, re.I) or re.search(r'comuna\s*(?:de|:)\s*([A-Za-zÁÉÍÓÚÑáéíóúñ\' ]{3,40})', top, re.I)
    comuna = None
    if town:
        words = town.group(1).split()
        comuna = next((found for size in range(len(words), 0, -1) for found in [place(' '.join(words[:size]))[0]] if found), None)
    dates = [d for d in (iso(x) for x in DATE.finditer(top)) if d]
    return {'number': number.group(1).strip('.-/') if number else '', 'record': record.group(1).strip('.-/') if record else '', 'comuna': comuna, 'date': dates[0] if dates else None}


def observations(text):
    """The numbered paragraphs, in order. Numbers must follow one another, so an article or a measure never opens one."""
    items, current, expected, started, closed = [], None, 1, False, False
    for raw in text.replace('\r', '').replace('\u00a0', ' ').split('\n'):
        line = raw.strip()
        if NOISE.match(line):
            continue
        hit = ITEM.match(raw) or CELL.match(raw)
        number = int(hit.group(1)) if hit else None
        # A new section may start counting again at one.
        if hit and (number == expected or started and number == 1 and current and len(' '.join(current['lines'])) > 15 and SECTION.match(last_line(items))):
            current = {'number': str(number), 'lines': [hit.group(2).strip()]}
            items.append(current)
            expected, started, closed = number + 1, True, False
        elif not line:
            continue
        elif current and not closed:
            if END.match(line):
                closed = True
            else:
                current['lines'].append(line)
    out = []
    for item in items:
        lines = item['lines']
        while len(lines) > 1 and SECTION.match(lines[-1]) and len(lines[-1]) < 80 and lines[-1].upper() == lines[-1]:
            lines.pop()  # the heading of the next section
        body = re.sub(r'(\w)- (?=[a-záéíóúñ])', r'\1', ' '.join(' '.join(lines).split()))
        if len(body) >= 8:
            out.append({'number': item['number'], 'text': body[:MAX_ITEM]})
    if not out:  # bullets or plain paragraphs
        parts = [re.sub(r'^\s*[-•·▪*]\s+', '', line).strip() for line in text.split('\n') if re.match(r'^\s*[-•·▪*]\s+\S', line)]
        if not parts:
            parts = [' '.join(p.split()) for p in re.split(r'\n\s*\n', text) if ARTICLE.search(p) or re.search(r'\b(?:falta|corregir|indicar|acompañar|adjuntar|aclarar|no cumple|debe(?:r[aá])?)\b', p, re.I)]
        out = [{'number': str(n), 'text': p[:MAX_ITEM]} for n, p in enumerate((p for p in parts if len(p) >= 12), 1)]
    return out[:MAX_ITEMS]


def last_line(items):
    return next((line for line in reversed(items[-1]['lines']) if line), '') if items else ''


def read_acta(blob=None, name='', text=''):
    scanned = False
    if blob:
        text, scanned = text_of(blob, name)
    if not text.strip():
        raise ValueError('No se encontró texto en el acta. Prueba con un PDF que tenga texto o pégalo.')
    if len(text) > MAX_TEXT:
        raise ValueError('El acta es demasiado larga.')
    rows = observations(text)
    if not rows:
        raise ValueError('No se reconocieron observaciones en el acta. Pega el texto con una observación por línea, numeradas.')
    return {**header(text), 'observations': [{'id': f'o{n}', **row, 'articles': articles(row['text'])} for n, row in enumerate(rows, 1)], 'scanned': scanned}


def articles(text):
    return list(dict.fromkeys(ARTICLE.findall(text)))


# key: (name, articles, words, checks it refers to)
TOPICS = {
    'antejardin': ('Antejardín', (), r'antejardin|linea de edificacion', 'site:*:distance'),
    'distancia': ('Distanciamiento a deslindes', ('2.6.3', '2.6.2', '2.6.1'), r'distanciamientos?|deslindes?|medianeros?|adosamientos?|adosad[oa]s?', 'site:*:distance'),
    'rasante': ('Rasantes', ('2.6.3',), r'rasantes?', 'site:*:plane'),
    'altura': ('Altura de la edificación', (), r'altura (?:maxima|total|de (?:la )?edificacion|del edificio)', 'whole:height'),
    'constructibilidad': ('Coeficiente de constructibilidad', (), r'constructibilidad', 'whole:far'),
    'ocupacion': ('Ocupación de suelo', (), r'ocupacion de(?:l)? suelo|ocupacion del? (?:predio|terreno)', 'whole:occupancy'),
    'carga': ('Carga de ocupación', ('4.2.4',), r'carga de ocupacion', 'load'),
    'altura_recinto': ('Altura de los recintos', ('4.1.1',), r'altura (?:libre|interior|minima|de piso a cielo|de(?:l)? (?:recinto|cielo|dormitorio))|piso a cielo', 'room:*:height'),
    'ventana': ('Ventanas, luz y ventilación', ('4.1.2',), r'ventanas?|iluminacion(?: natural)?|ventilacion(?: natural)?', 'room:*:window'),
    'destino': ('Destino de los recintos', (), r'destinos? de(?:l)? (?:los )?recintos?|(?:nombre|identificar|individualizar|indicar) (?:de )?(?:el |los |cada )?(?:destinos?|recintos?)|recintos? sin (?:nombre|destino|identificar)', 'room:*:name'),
    'cotas': ('Cotas', (), r'acotar|acotad[oa]s?|cotas?|sin acotar|dimensiones', 'sheet:dims'),
    'accesos': ('Accesos', (), r'accesos?(?: peatonal(?:es)?| vehicular(?:es)?)?', 'sheet:access'),
    'superficies': ('Cuadro de superficies', (), r'cuadros? de superficies?|superficies? edificadas?', 'sheet:areas'),
    'emplazamiento': ('Plano de emplazamiento', (), r'emplazamiento|plano de ubicacion', 'sheet:site'),
    'cubierta': ('Planta de cubiertas', (), r'(?:plantas?|planos?) de (?:cubiertas?|techumbres?|techos?)', 'sheet:roof'),
    'cortes': ('Cortes', (), r'cortes?', 'sheet:section'),
    'elevaciones': ('Elevaciones', (), r'elevacion(?:es)?|fachadas?', 'sheet:elevation'),
    'direccion': ('Dirección de la obra', (), r'direccion (?:de la (?:obra|propiedad)|del (?:predio|inmueble))|numero municipal', 'data:address'),
    'propietario': ('Datos del propietario', (), r'(?:nombre|individualizacion|identificacion|datos|rut) (?:y rut )?del? propietari[oa]', 'data:owner'),
    'arquitecto': ('Datos del arquitecto', (), r'(?:nombre|individualizacion|identificacion|datos) del? arquitect[oa]', 'data:architect'),
}
# Subjects this reviewer does not measure: what usually answers them.
OUTSIDE = {
    'patente': ('Patente del arquitecto', (), r'patente', 'Adjunta la patente vigente del arquitecto.'),
    'dominio': ('Declaración del propietario', ('1.2.2',), r'dominio|declaracion (?:jurada|simple)|conservador de bienes|poder (?:notarial|simple)|representante legal', 'El expediente incluye un borrador de la declaración del propietario. Complétalo, fírmalo y adjúntalo.'),
    'firmas': ('Firmas', (), r'firmas?|firmad[oa]s?|sin firmar|suscrit[oa]s?|suscribir', 'Firma las láminas y documentos indicados antes de reingresar.'),
    'agua': ('Factibilidad de agua y alcantarillado', (), r'factibilidad|alcantarillado|agua potable|sanitari[oa]', 'Adjunta el certificado de factibilidad de la empresa sanitaria.'),
    'calculo': ('Cálculo estructural', ('5.1.7',), r'calculo estructural|memoria de calculo|proyecto de calculo|ingeniero|estructural', 'Pide al calculista la memoria o los planos y adjúntalos.'),
    'termico': ('Aislación térmica', ('4.1.10',), r'termic[oa]s?|aislacion|aislamiento', 'Completa la solución térmica en las especificaciones y adjunta su acreditación.'),
    'fuego': ('Resistencia al fuego', ('4.3.3', '4.3.4', '4.3.5'), r'resistencia al fuego|cortafuegos?|incendio', 'Completa la resistencia al fuego de cada elemento en las especificaciones.'),
    'especificaciones': ('Especificaciones técnicas', (), r'especificaciones tecnicas|eett', 'El expediente incluye un borrador de especificaciones. Complétalo y adjúntalo.'),
    'estadistica': ('Formulario de estadísticas', (), r'estadisticas?|ine', 'Completa y adjunta el formulario único de estadísticas de edificación.'),
    'previas': ('Certificado de informaciones previas', (), r'informaciones previas|cip', 'Adjunta el certificado de informaciones previas vigente.'),
    'revisor': ('Revisor independiente', (), r'revisor independiente', 'Pide el informe al revisor independiente. También debe firmar los documentos modificados (OGUC 1.4.9).'),
    'topografia': ('Levantamiento topográfico', (), r'topografic[oa]|levantamiento', 'Adjunta el levantamiento topográfico.'),
    'sombras': ('Estudio de sombras', ('2.6.11',), r'sombras?', 'Adjunta el estudio de sombras.'),
    'accesibilidad': ('Accesibilidad universal', ('4.1.7',), r'accesibilidad|discapacidad|ruta accesible', 'Corrige la ruta accesible en el modelo y adjunta la memoria de accesibilidad.'),
    'escalera': ('Escaleras', ('4.2.10', '4.2.11'), r'escaleras?|huellas?|contrahuellas?|peldanos?', 'Corrige la escalera en el modelo y súbelo de nuevo.'),
    'baranda': ('Barandas', ('4.2.7',), r'barandas?|antepechos?|pasamanos?', 'Corrige la baranda en el modelo y súbelo de nuevo.'),
    'estacionamiento': ('Estacionamientos', ('2.4.1', '2.4.2'), r'estacionamientos?', 'Revisa la dotación que exige el plan regulador y dibuja los estacionamientos en el modelo.'),
    'cierro': ('Cierro', ('2.5.1',), r'cierros?', 'Dibuja el cierro en el modelo y súbelo de nuevo.'),
}
# What an observation may ask inside a subject that the review does not look at: it must not be answered with a measure of something else.
UNSEEN = (
    (r'resistencia al fuego|cortafuegos?|f\s*-?\s*(?:15|30|60|90|120|150|180)', 'la resistencia al fuego'),
    (r'(?:terreno|suelo) natural|niveles? de(?:l)? terreno|topograf\w*', 'el nivel del terreno natural'),
    (r'pendientes?|aguas lluvias?|canaletas?|bajadas?', 'las pendientes ni las aguas lluvias'),
    (r'no (?:coinciden?|concuerdan?|corresponden?)|inconsisten\w*|discrepan\w*|contradi\w*|difieren?|descuadr\w*', 'esa diferencia entre documentos'),
)
WET = r'banos?|cocinas?|logias?|lavaderos?|bodegas?|closets?|walk'
SHEETS = ('emplazamiento', 'cubierta', 'cortes', 'elevaciones')  # reviewed for being there, not for everything they show
WHOLE_SHEET = re.compile(r'^(?:se debe |debe(?:ra)? )?(?:faltan?|adjuntar|acompanar|incluir|agregar|presentar|no (?:se )?(?:incluye|adjunta|acompana|presenta)n?)\b.{0,45}$')
LAW = {'distancia': 'OGUC 2.6.3', 'rasante': 'OGUC 2.6.3', 'altura_recinto': 'OGUC 4.1.1', 'ventana': 'OGUC 4.1.2', 'carga': 'OGUC 4.2.4'}
NUMBER = r'(\d{1,4}(?:[.,]\d{1,2})?)'
ASKED = re.compile(r'(?:exig\w*|minim[oa]s?|maxim[oa]s?|debe\w*|inferior(?:es)? a|superior(?:es)? a|menor(?:es)? (?:a|que)|mayor(?:es)? (?:a|que)|al menos|correspond\w*|establec\w*|permit\w*|requier\w*)[^.;\d]{0,45}?' + NUMBER + r'\s*(m2|m²|mts?|metros?|m|%|°|º|grados)?(?![\w²])', re.I)


def words(text):
    """Accents out, figures and punctuation kept: what the word rules read."""
    return ' '.join(''.join(plain(c) or ('ñ' if c in 'ñÑ' else c) if c.isalpha() else c for c in text).lower().replace('ñ', 'n').split())


def subjects(text):
    """Subjects named in an observation, best first, with how sure the match is."""
    flat, cited, found = words(text), set(articles(text)), []
    rows = {**TOPICS, **OUTSIDE}
    hits = {key: re.search(r'\b(?:' + row[2] + r')\b', flat) for key, row in rows.items()}
    named = {a for key, row in rows.items() if hits[key] for a in row[1]}
    for table in (TOPICS, OUTSIDE):
        for key, row in table.items():
            hit = hits[key]
            if not hit and set(row[1]) & named:
                continue  # another subject of the same article is named
            score = (3 if cited & set(row[1]) else 0) + (4 if hit else 0) + (2 - 2 * hit.start() / max(len(flat), 1) if hit else 0)
            if score:
                found.append((score, key))
    # A narrower subject wins over the sheet or the side where it is drawn.
    keys = {k for _, k in found}
    broad = {'emplazamiento', 'cortes', 'elevaciones', 'accesos', 'cotas'}
    for a, b in (('antejardin', 'distancia'), ('rasante', 'distancia'), ('altura_recinto', 'altura'), ('rasante', 'altura'), ('constructibilidad', 'superficies'), ('ocupacion', 'superficies'), ('distancia', 'ventana')):
        if a in keys and b in keys:
            found = [f for f in found if f[1] != b]
    if {k for _, k in found} - broad - set(OUTSIDE):
        found = [(s - (3 if k in broad and k not in ('accesos', 'cotas') else 1.5 if k in broad else 0), k) for s, k in found]
    if 'firmas' in keys or 'dominio' in keys:
        found = [(s + (2.5 if k in ('firmas', 'dominio') else 0), k) for s, k in found]
    return [k for _, k in sorted(found, reverse=True)]


def measure(text, unit=None):
    """The figure an observation asks for, never the one it says the project has."""
    flat = words(ARTICLE.sub(' ', text))
    for hit in ASKED.finditer(flat):
        if (hit.group(2) or '') in (unit or ('m', 'mt', 'mts', 'metro', 'metros')):
            return float(hit.group(1).replace(',', '.'))
    return None


WAYS = {'norte': 0, 'nororiente': 45, 'noreste': 45, 'oriente': 90, 'este': 90, 'suroriente': 135, 'sureste': 135, 'sur': 180, 'surponiente': 225, 'suroeste': 225, 'poniente': 270, 'oeste': 270, 'norponiente': 315, 'noroeste': 315}


def sides_of(text, manifest):
    """Sides of the lot an observation names, by number, by orientation or as the front."""
    site, flat = manifest['site'], words(text)
    if not site:
        return []
    named = [i for i, s in enumerate(site['sides']) if re.search(r'\b' + s['side'] + r'\b', flat)]
    if named:
        return named
    ways = ('norte', 'nororiente', 'oriente', 'suroriente', 'sur', 'surponiente', 'poniente', 'norponiente')
    degrees = []
    for n in outward(site['declared']):
        way = compass((-n[0], -n[1]), manifest['true_north'])
        degrees.append(ways.index(way) * 45 if way else None)
    found = []
    for hit in re.finditer(r'\b(' + '|'.join(sorted(WAYS, key=len, reverse=True)) + r')\b', re.sub(r'\best[ea] (?=\w)(?!deslinde|lado|y )', ' ', flat)):
        gaps = [(abs((d - WAYS[hit.group(1)] + 180) % 360 - 180), i) for i, d in enumerate(degrees) if d is not None]
        found += [i for gap, i in gaps if gap <= 45 and gap == min(gaps)[0]]
    if found:
        return sorted(set(found))
    if re.search(r'\bantejardin|linea (?:oficial|de edificacion)|\bfrente\b|\bcalle\b', flat):
        return [i for i, s in enumerate(site['sides']) if s['kind'].startswith('calle')]
    return []


def rooms_of(text, checks):
    """Names of the rooms an observation mentions; the longest name wins."""
    flat = plain(text)
    level = next((w for w in ('primer', 'segundo', 'tercer', 'cuarto') if re.search(rf'\b{w}o? (?:piso|nivel)\b', flat)), None)
    titles = {c['room']: plain(c.get('level', '')) for c in checks if c.get('room')}
    found = []
    for title in sorted(titles, key=lambda t: -len(t)):
        name = plain(title)
        if name and re.search(rf'\b{re.escape(name)}\b', flat) and not any(name in plain(f) and name != plain(f) for f in found):
            found.append(title)
    if not found:  # «los dormitorios»
        found = [t for t in titles if re.search(rf'\b{re.escape(plain(t).split()[0])}s?\b', flat)]
    return [t for t in found if not level or level in titles[t]] or found


def unseen(key, text, manifest, checks):
    """What an observation asks that the checks of its subject do not measure, or nothing."""
    flat = words(text)
    for pattern, name in UNSEEN:
        if re.search(rf'\b(?:{pattern})\b', flat):
            return f'La revisión no comprueba {name}.'
    if key in ('ventana', 'altura_recinto') and re.search(rf'\b(?:{WET})\b', flat) and not rooms_of(text, [c for c in checks if c['id'].startswith('room:')]):
        return 'La revisión sólo mide los recintos habitables, no baños, cocinas ni bodegas.'
    if key in SHEETS and not WHOLE_SHEET.match(flat.rstrip('. ')) and all(c['status'] == CLEAR for c in linked(key, text, manifest, checks)):
        return 'La lámina está en el expediente, pero la revisión no comprueba todo lo que debe mostrar.'
    return ''


def linked(key, text, manifest, checks):
    pattern = re.compile(TOPICS[key][3].replace('*', r'[^:]+') + '$')
    mine = [c for c in checks if pattern.match(c['id'])]
    if key in ('antejardin', 'distancia', 'rasante'):
        sides = sides_of(text, manifest)
        if key == 'antejardin':
            streets = [i for i, s in enumerate(manifest['site']['sides']) if s['kind'].startswith('calle')] if manifest['site'] else []
            sides = [i for i in sides if i in streets] or streets
        named = [c for c in mine if int(c['id'].split(':')[1]) in sides]
        mine = named or [c for c in mine if c['status'] in (FIX, MISSING)] or mine
    elif key in ('altura_recinto', 'ventana', 'destino'):
        rooms = rooms_of(text, mine)
        mine = [c for c in mine if c.get('room') in rooms] or [c for c in mine if c['status'] in (FIX, MISSING)] or mine
    if not mine and key != 'emplazamiento':  # without a lot there is nothing else to compare
        mine = [c for c in checks if c['id'] == 'sheet:site' and key in ('antejardin', 'distancia', 'rasante', 'altura', 'constructibilidad', 'ocupacion', 'accesos')]
    return mine


def plan(rows, manifest, review):
    """What to do with each observation, over the review of the current sheets."""
    checks, site, out = review['checks'], manifest['site'], []
    codes = {s['code'] for s in manifest['sheets']}
    first, extra, sides = [], {}, []
    for row in rows:
        keys = subjects(row['text'])
        key = next((k for k in keys if k in TOPICS), None) if keys and keys[0] in TOPICS else None
        mine = linked(key, row['text'], manifest, checks) if key else []
        need = measure(row['text']) if key in ('antejardin', 'distancia') else None
        wanted = []
        if need is not None and site:
            for c in mine:
                i = int(c['id'].split(':')[1]) if c['id'].startswith('site:') else None
                if i is None or c.get('nearest') is None or need > 200:
                    continue
                if need > (site['declared']['edges'][i].get('setback_m') or (0 if key == 'antejardin' else c.get('required') or 0)) + .004:
                    wanted.append((i, need))
                    extra[i] = max(need, extra.get(i, 0))
        first.append((row, keys, key, mine, need, wanted))
    for i, need in sorted(extra.items()):
        sides.append({'op': 'side', 'index': i, 'setback_m': need})
    joint = move_proposal(site, manifest['true_north'], extra, sides) if site else None
    for row, keys, key, mine, need, wanted in first:
        item = {**row, 'topic': key or (keys[0] if keys else None), 'checks': [c['id'] for c in mine], 'proposals': [], 'sheets': sorted({s for c in mine for s in c['sheets']} | {f'A-{int(n):02}' for n in re.findall(r'\b(?:lamina|plano)s?\s+(?:n[°º]?\s*)?a?\s*-?\s*(\d{1,2})\b', words(row['text'])) if f'A-{int(n):02}' in codes})[:12],
                'needed': need if wanted else None, 'articles': articles(row['text'])}
        if key is None:
            if keys:
                name, _, _, help_ = OUTSIDE[keys[0]]
                item.update(state='antecedente', topic_name=name, summary=help_, draft='')
            else:
                item.update(state='sin_entender', topic_name='Por interpretar', summary='No reconocí de qué trata. Léela y escribe la respuesta.', draft='')
            out.append(item)
            continue
        item['topic_name'] = TOPICS[key][0]
        limit = {'altura': ('height_m', None), 'constructibilidad': ('far', ('', None)), 'ocupacion': ('occupancy_pct', ('%',))}.get(key)
        asked = measure(row['text'], limit[1]) if limit else measure(row['text'], ('°', 'º', 'grados')) if key == 'rasante' else None
        bad = [c for c in mine if c['status'] in (FIX, MISSING)]
        blind = '' if wanted else unseen(key, row['text'], manifest, checks)
        if blind:  # no check is linked, so it can never be answered as corrected by one
            item.update(state='sin_medir', checks=[], summary=f'{blind} Compruébalo y escribe la respuesta.')
        elif wanted:
            item['state'] = 'corregible' if joint else 'manual'
            item['summary'] = f"La municipalidad exige {m(need)}; el expediente mide {m(min(c['nearest'] for c in mine if c.get('nearest') is not None))}."
            item['proposals'] = [joint] if joint else [manual('Reducir el edificio en el modelo', 'Con esa distancia el edificio no cabe en el terreno: moverlo no basta. Modifica el modelo y súbelo de nuevo.')]
        elif key == 'rasante' and asked and site and 1 <= asked <= 89 and abs(asked - (site['declared']['angle_deg'] or 0)) > .01:
            item.update(state='corregible', needed_angle=asked, summary=f"La municipalidad exige una rasante de {comma(asked, 0)}°. El expediente usa {comma(site['declared']['angle_deg'], 0) + '°' if site['declared']['angle_deg'] else 'otra'}.",
                        proposals=[{'id': 'rasante', 'kind': 'auto', 'label': f'Aplicar la rasante de {comma(asked, 0)}° y volver a medir', 'detail': 'Si algún punto la sobrepasa, aparecerá en la revisión con su corrección.', 'ops': [{'op': 'angle', 'value': asked}]}])
        elif limit and asked and mine and mine[0]['id'].startswith('whole:') and (mine[0]['required'] is None or abs(asked - mine[0]['required']) > .004):
            check = mine[0]
            unit = {'altura': ' m', 'constructibilidad': '', 'ocupacion': ' %'}[key]
            over = check['measured'] > asked + .0049
            item.update(state='manual' if over else 'corregible', summary=f"La municipalidad indica un máximo de {comma(asked)}{unit}. El proyecto tiene {comma(check['measured'])}{unit}.",
                        proposals=[manual('Ajustar el modelo', 'El proyecto supera ese máximo. Modifica el modelo y súbelo de nuevo.')] if over else [{'id': 'limite-' + limit[0], 'kind': 'auto', 'label': f'Declarar el máximo de {comma(asked)}{unit}', 'detail': '', 'ops': [{'op': 'limit', 'key': limit[0], 'value': asked}]}])
        elif bad:
            seen = {}
            for c in bad:
                for p in c['proposals']:
                    seen.setdefault((p['id'], p['label']), joint if p['id'] == 'mover' and joint else p)
            item['proposals'] = list(seen.values())[:8]
            item['state'] = 'corregible' if any(p['kind'] != 'manual' for p in item['proposals']) else 'manual'
            item['summary'] = ' '.join(map(fact, bad[:3]))
        elif mine and all(c['status'] == CLEAR for c in mine):
            item['state'], item['summary'] = 'aclarar', 'La revisión no encuentra esta diferencia en las láminas actuales. Puedes responder con la medida.'
        else:
            item['state'] = 'manual'
            item['summary'] = ' '.join(c['detail'] for c in mine if c['status'] == LOOK)[:400] or ('El proyecto no tiene ese dato en las láminas.' if key != 'destino' else 'Todos los recintos del modelo tienen nombre.')
            if key == 'destino' and not mine:
                item['state'] = 'aclarar'
        item['draft'] = clarify(item, mine) if item['state'] == 'aclarar' else ''
        out.append(item)
    return out


def sheets_text(codes):
    return '' if not codes else f" Ver lámina {codes[0]}." if len(codes) == 1 else f" Ver láminas {', '.join(codes[:-1])} y {codes[-1]}."


def fact(check):
    return f"{check['title']}. {check['detail']}"


def clarify(item, checks):
    law = LAW.get(item['topic'])
    facts = ' '.join(map(fact, checks[:4])) or 'Cada recinto lleva su nombre y su superficie en las plantas.'
    return f'Se aclara lo observado{f" según {law}" if law else ""}. {facts}{sheets_text(item["sheets"])}'


def changed_sheets(before, after):
    """Sheets whose drawing is not the same, by title, comparing the published previews."""
    old = {s['title'] + '|' + '|'.join(s['drawings']): s['sha'] for s in before}
    return [{'code': s['code'], 'title': s['title'], 'new': key not in old} for s in after for key in [s['title'] + '|' + '|'.join(s['drawings'])] if old.get(key) != s['sha']]


ACTIONS = ('corregir', 'aclarar', 'adjuntar', 'pendiente')


def answers(items, before, after):
    """State and words of each answer. «Corregido» is earned by the new review, not by the request."""
    checks = {c['id']: c for c in after['review']['checks']}
    changed = changed_sheets(before['sheets'], after['sheets'])
    codes, out = {s['code'] for s in changed}, []
    for item in items:
        action, text, mine = item['action'], ' '.join(item.get('reply', '').split()), [checks.get(i) for i in item['checks']]
        row = {'id': item['id'], 'number': item['number'], 'text': item['text'], 'sheets': []}
        if action == 'corregir':
            open_ = [c for c in mine if c is None or c['status'] != CLEAR]
            short = [c for c in mine if c and item.get('needed') and (c.get('nearest') if c.get('nearest') is not None else c.get('measured') or 0) < item['needed'] - .0049]
            if not mine or open_ or short or not changed:
                reason = 'las láminas no han cambiado desde el acta' if not changed else 'falta una comprobación en las láminas nuevas' if not mine or None in open_ else (short or open_)[0]['detail'].rstrip('.').lower()
                out.append({**row, 'state': 'pendiente', 'answer': '', 'reason': f'Aún no se puede responder como corregida: {reason}.'})
                continue
            row['sheets'] = [s for s in dict.fromkeys(s for c in mine for s in c['sheets']) if s in codes]
            out.append({**row, 'state': 'corregida', 'answer': text or f"Corregido. {' '.join(map(fact, mine[:4]))}{sheets_text(row['sheets'])}", 'reason': ''})
        elif action in ('aclarar', 'adjuntar') and text:
            out.append({**row, 'state': 'aclarada' if action == 'aclarar' else 'antecedente', 'answer': text, 'reason': ''})
        else:
            out.append({**row, 'state': 'pendiente', 'answer': '', 'reason': 'Falta escribir la respuesta.' if action != 'pendiente' else 'Sin respuesta todavía.'})
    return out, changed


def deadline(date):
    try:
        return (datetime.date.fromisoformat(date) + datetime.timedelta(days=DAYS)).isoformat()
    except (TypeError, ValueError):
        return None
