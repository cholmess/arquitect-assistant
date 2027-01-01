"""Word documents of a permit file: drafts to complete and sign, and the answer to an acta."""
import datetime
import io
import re

import docx
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

from app.core.permit_acta import MONTHS, deadline
from app.core.permit_review import comma

INK, GREY = RGBColor(0x17, 0x1A, 0x1C), RGBColor(0x6B, 0x70, 0x75)
BLANK = '____________________'
# OGUC 5.1.6, what accompanies the plans. key: (name, article, who or what provides it)
PAPERS = [
    ('solicitud', 'Solicitud de permiso firmada por propietario y arquitecto', '5.1.6 N° 1', 'Formulario de la municipalidad'),
    ('declaracion', 'Declaración simple del propietario del terreno', '5.1.6 N° 1 b', 'Borrador incluido'),
    ('cip', 'Fotocopia del certificado de informaciones previas', '5.1.6 N° 2', 'Municipalidad'),
    ('estadistica', 'Formulario único de estadísticas de edificación', '5.1.6 N° 3', 'INE'),
    ('revisor', 'Informe del revisor independiente, o declaración jurada del arquitecto si es una sola vivienda', '5.1.6 N° 4', 'Revisor o arquitecto'),
    ('calculista', 'Informe del revisor de cálculo estructural, si corresponde', '5.1.6 N° 5', 'Revisor de cálculo'),
    ('agua', 'Certificado de factibilidad de agua potable y alcantarillado', '5.1.6 N° 6', 'Empresa sanitaria'),
    ('calculo', 'Proyecto de cálculo estructural, si corresponde', '5.1.6 N° 10', 'Calculista'),
    ('eett', 'Especificaciones técnicas', '5.1.6 N° 11', 'Borrador incluido'),
    ('topografia', 'Levantamiento topográfico, si los planos no lo incluyen', '5.1.6 N° 12', 'Topógrafo'),
]
PARTS = {'IfcFooting': ('Obra gruesa', 'Fundaciones'), 'IfcPile': ('Obra gruesa', 'Pilotes'), 'IfcColumn': ('Obra gruesa', 'Pilares'), 'IfcBeam': ('Obra gruesa', 'Vigas'), 'IfcSlab': ('Obra gruesa', 'Losas y radieres'),
         'IfcWall': ('Obra gruesa', 'Muros y tabiques'), 'IfcStair': ('Obra gruesa', 'Escaleras'), 'IfcRamp': ('Obra gruesa', 'Rampas'), 'IfcRoof': ('Obra gruesa', 'Techumbre'), 'IfcChimney': ('Obra gruesa', 'Chimeneas'),
         'IfcCurtainWall': ('Terminaciones', 'Fachadas vidriadas'), 'IfcWindow': ('Terminaciones', 'Ventanas'), 'IfcDoor': ('Terminaciones', 'Puertas'), 'IfcCovering': ('Terminaciones', 'Revestimientos'), 'IfcRailing': ('Terminaciones', 'Barandas'),
         'IfcSanitaryTerminal': ('Instalaciones', 'Artefactos sanitarios')}


def clean(value, limit=4000):
    return re.sub(r'[\x00-\x08\x0b\x0c\x0e-\x1f\ufffe\uffff]', '', str(value or ''))[:limit]


def long_date(value):
    try:
        d = datetime.date.fromisoformat(value)
        return f'{d.day} de {MONTHS[d.month - 1]} de {d.year}'
    except (TypeError, ValueError):
        return ''


def start(title, details, draft=True):
    d = docx.Document()
    page = d.sections[0]
    page.page_width, page.page_height = Cm(21.6), Cm(27.9)
    page.left_margin = page.right_margin = Cm(2.5)
    page.top_margin = page.bottom_margin = Cm(2.2)
    style = d.styles['Normal']
    style.font.name, style.font.size, style.font.color.rgb = 'Calibri', Pt(10.5), INK
    style.paragraph_format.space_after = Pt(6)
    for name, size in (('Heading 1', 18), ('Heading 2', 12)):
        h = d.styles[name]
        h.font.name, h.font.size, h.font.bold, h.font.color.rgb = 'Calibri', Pt(size), name != 'Heading 1', INK
        h.element.rPr.rFonts.set(qn('w:asciiTheme'), 'minorHAnsi')
        h.paragraph_format.space_before, h.paragraph_format.space_after = Pt(14 if size < 18 else 0), Pt(6)
    d.core_properties.title, d.core_properties.author, d.core_properties.comments = title, '', ''
    if draft:
        say(d, 'Borrador para revisar, completar y firmar', grey=True, size=9)
    d.add_heading(title, 1)
    for label, key in (('Obra', 'project'), ('Dirección', 'address'), ('Propietario', 'owner'), ('Arquitecto', 'architect')):
        p = say(d, f'{label}: {clean(details.get(key)) or BLANK}')
        p.paragraph_format.space_after = Pt(1)
    return d


def say(d, text, grey=False, size=None, bold=False):
    p = d.add_paragraph()
    run = p.add_run(clean(text))
    run.bold = bold
    if grey:
        run.font.color.rgb = GREY
    if size:
        run.font.size = Pt(size)
    return p


def table(d, head, rows, widths):
    t = d.add_table(rows=1, cols=len(head))
    t.autofit = False
    for column, width in zip(t.columns, widths):
        column.width = Cm(width)
    t.autofit = False
    borders = OxmlElement('w:tblBorders')
    for edge in ('top', 'bottom', 'insideH'):
        line = OxmlElement('w:' + edge)
        for k, v in (('val', 'single'), ('sz', '4'), ('color', 'B8BCC0')):
            line.set(qn('w:' + k), v)
        borders.append(line)
    t._tbl.tblPr.append(borders)
    repeat = OxmlElement('w:tblHeader')
    t.rows[0]._tr.get_or_add_trPr().append(repeat)
    for n, values in enumerate([head, *rows]):
        cells = t.rows[0].cells if n == 0 else t.add_row().cells
        for cell, value, width in zip(cells, values, widths):
            cell.width = Cm(width)
            p = cell.paragraphs[0]
            p.paragraph_format.space_before = p.paragraph_format.space_after = Pt(3)
            run = p.add_run(clean(value))
            run.font.size = Pt(9.5)
            if n == 0:
                run.font.color.rgb = GREY
    d.add_paragraph().paragraph_format.space_after = Pt(2)
    return t


def signatures(d, *names):
    d.add_paragraph()
    d.add_paragraph()
    t = d.add_table(rows=1, cols=len(names))
    for cell, (role, name) in zip(t.rows[0].cells, names):
        p = cell.paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.add_run(f'____________________________\n{clean(name) or "Nombre"}\n').font.size = Pt(10)
        run = p.add_run(role)
        run.font.size, run.font.color.rgb = Pt(9), GREY


def save(d):
    out = io.BytesIO()
    d.save(out)
    return out.getvalue()


def listing(manifest, details, extra=()):
    """Numbered list of documents and plans that the application asks for (OGUC 5.1.6 N° 1 a)."""
    d = start('Listado de documentos y planos', details)
    d.add_heading('Documentos', 2)
    table(d, ('N°', 'Documento', 'OGUC', 'Origen', 'Adjunto'), [(str(n), name, article, who, '☐') for n, (_, name, article, who) in enumerate(PAPERS, 1)], (1, 7.4, 2.5, 3.7, 1.8))
    d.add_heading('Planos', 2)
    table(d, ('Lámina', 'Contenido'), [(s['code'], s['title'] if s['drawings'] == [s['title']] else f"{s['title']}: {', '.join(s['drawings'])}") for s in [*manifest['sheets'], *extra]], (2, 14.4))
    say(d, 'La lista de documentos resume el artículo 5.1.6 de la OGUC. Algunos proyectos necesitan otros, como el estudio de sombras, la accesibilidad o los ascensores.', grey=True, size=9)
    signatures(d, ('Arquitecto', details.get('architect')))
    return save(d)


def declaration(details):
    d = start('Declaración simple del propietario', details)
    d.add_paragraph()
    say(d, f"Yo, {clean(details.get('owner')) or BLANK}, RUT {BLANK}, con domicilio en {BLANK}, declaro bajo juramento ser titular del dominio del predio ubicado en {clean(details.get('address')) or BLANK}, rol de avalúo {clean(details.get('rol')) or BLANK}, "
           'inscrito a fojas ________, número ________, del año ________, en el Registro de Propiedad del Conservador de Bienes Raíces de ____________________.')
    say(d, 'Formulo esta declaración para acompañar la solicitud de permiso de edificación, según los artículos 1.2.2 y 5.1.6 N° 1 de la Ordenanza General de Urbanismo y Construcciones.')
    say(d, f'{BLANK}, ____ de ____________ de ______.')
    signatures(d, ('Propietario', details.get('owner')))
    return save(d)


def specifications(facts, details):
    """Headings and quantities come from the model; what it does not say stays blank."""
    d = start('Especificaciones técnicas', details)
    say(d, 'Las partidas salen de los elementos del modelo. Lo que el modelo no indica queda en blanco para completarlo.', grey=True, size=9)
    groups = {}
    for part in facts['parts']:
        if part['type'] in PARTS:
            chapter, name = PARTS[part['type']]
            groups.setdefault(chapter, {}).setdefault(name, []).append(part)
    for n, (chapter, names) in enumerate(((c, groups[c]) for c in ('Obra gruesa', 'Terminaciones', 'Instalaciones') if c in groups), 1):
        d.add_heading(f'{n}. {chapter}', 2)
        rows = []
        for k, (name, parts) in enumerate(names.items(), 1):
            rows += [(f'{n}.{k}', name + (f": {p['name']}" if p['name'] else ''), str(p['count']), p['materials'] or BLANK, BLANK) for p in parts]
        table(d, ('Ítem', 'Partida', 'Cantidad', 'Material', 'Especificación'), rows, (1.3, 5.3, 1.8, 4, 4))
    d.add_heading(f'{len(groups) + 1}. Exigencias por acreditar', 2)
    table(d, ('Materia', 'OGUC', 'Solución y respaldo'), [('Resistencia al fuego de los elementos', '4.3.3', BLANK), ('Acondicionamiento térmico', '4.1.10', BLANK), ('Aislación acústica, si hay unidades vecinas', '4.1.6', BLANK)], (6.4, 2, 8))
    signatures(d, ('Arquitecto', details.get('architect')), ('Propietario', details.get('owner')))
    return save(d)


STATUS = {'corregir': 'Por corregir', 'falta': 'Falta un dato', 'revisar': 'Por revisar', 'sin_diferencias': 'Sin diferencias'}


def norms_table(review, details):
    d = start('Cuadro normativo del proyecto', details)
    table(d, ('Materia', 'Norma', 'Proyecto', 'Revisión'), [(c['title'], c['article'], c['detail'], STATUS[c['status']]) for c in review['checks'] if c['group'] in ('terreno', 'recintos') or c['id'] in ('load', 'sheet:areas')], (4.6, 3.2, 6.2, 2.4))
    say(d, 'Compara medidas del modelo con la OGUC y con los valores declarados por el arquitecto. No acredita cumplimiento normativo.', grey=True, size=9)
    return save(d)


def response(head, rows, changed, details):
    """Letter that answers every observation in the order of the acta."""
    pending = sum(r['state'] == 'pendiente' for r in rows)
    number = clean(head.get('number'), 60)
    d = start('Respuesta al acta de observaciones' + (f' N° {number}' if number else ''), details, draft=True)
    say(d, f"Expediente: {clean(head.get('record'), 60) or BLANK}").paragraph_format.space_after = Pt(1)
    say(d, f"Fecha del acta: {long_date(head.get('date')) or BLANK}")
    limit = deadline(head.get('date'))
    say(d, f"Señor Director o Directora de Obras Municipales{' de ' + clean(head.get('comuna'), 60) if head.get('comuna') else ''}:")
    say(d, 'En respuesta al acta señalada, y según el artículo 1.4.9 de la Ordenanza General de Urbanismo y Construcciones, se responde cada observación y se acompañan los antecedentes modificados.')
    if pending:
        p = say(d, f"Borrador incompleto: {'queda 1 observación' if pending == 1 else f'quedan {pending} observaciones'} sin responder.", bold=True)
        p.runs[0].font.color.rgb = RGBColor(0xB3, 0x26, 0x1E)
    for row in rows:
        p = say(d, f"Observación {clean(row['number'], 8)}", bold=True)
        p.paragraph_format.space_before, p.paragraph_format.space_after, p.paragraph_format.keep_with_next = Pt(12), Pt(2), True
        quote = say(d, row['text'], grey=True)
        quote.paragraph_format.keep_with_next = True
        if row['state'] == 'pendiente':
            say(d, 'PENDIENTE. ' + row['reason'], bold=True).runs[0].font.color.rgb = RGBColor(0xB3, 0x26, 0x1E)
        else:
            say(d, 'Respuesta: ' + row['answer'])
    if changed:
        d.add_heading('Láminas que se reemplazan', 2)
        table(d, ('Lámina', 'Contenido', 'Cambio'), [(s['code'], s['title'], 'Nueva' if s['new'] else 'Modificada') for s in changed], (2, 11, 3.4))
    signatures(d, ('Arquitecto', details.get('architect')), ('Propietario', details.get('owner')))
    if limit:
        d.add_paragraph()
        say(d, f'Nota para la oficina, bórrala antes de ingresar: el plazo es de 60 días desde la comunicación formal del acta. Si se comunicó en su misma fecha, contado en días corridos vence el {long_date(limit)}. Si hay revisor independiente, también debe firmar lo modificado.', grey=True, size=9)
    return save(d)
