"""The period summary of an office as a short PDF."""
import io

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from xml.sax.saxutils import escape

from app.core import brand
from app.core.office_words import day, tell

INK, MUTED, LINE, RED = colors.HexColor('#1b1d1f'), colors.HexColor('#5f6568'), colors.HexColor('#d9dcdd'), colors.HexColor('#b3261e')
BODY = ParagraphStyle('body', fontName='Helvetica', fontSize=9, leading=12.5, textColor=INK)
SMALL = ParagraphStyle('small', parent=BODY, fontSize=8, leading=11, textColor=MUTED)
HEAD = ParagraphStyle('head', parent=BODY, fontSize=13, leading=17, spaceBefore=16, spaceAfter=6)
TITLE = ParagraphStyle('title', parent=BODY, fontSize=22, leading=26)

PAD = 6  # What reportlab leaves inside its page frame, in points.
INNER = (A4[0] - 36 * mm - 2 * PAD) / mm
LATE = ParagraphStyle('late', parent=BODY, textColor=RED)


def text(value, style=BODY):
    # The PDF core font covers Latin-1 only.
    return Paragraph(escape(str(value).encode('cp1252', 'replace').decode('cp1252')), style)


def table(header, rows, widths):
    grid = Table([[text(h, SMALL) for h in header], *rows], colWidths=[w * mm * INNER / sum(widths) for w in widths], repeatRows=1, hAlign='LEFT')
    grid.setStyle(TableStyle([('VALIGN', (0, 0), (-1, -1), 'TOP'), ('LINEBELOW', (0, 0), (-1, 0), .8, INK), ('LINEBELOW', (0, 1), (-1, -1), .4, LINE),
                              ('LEFTPADDING', (0, 0), (-1, -1), 0), ('RIGHTPADDING', (0, 0), (-1, -1), 6), ('TOPPADDING', (0, 0), (-1, -1), 4), ('BOTTOMPADDING', (0, 0), (-1, -1), 5)]))
    return grid


def due(p):
    if not p['due_date']:
        return text('Sin fecha', SMALL)
    label = f"{p['due_title'] or 'Entrega'}, {day(p['due_date'])}"
    late = p['days_late'] or 0
    if late > 0:
        return text(f"{label}. Atrasada {late} {'día' if late == 1 else 'días'}.", LATE)
    return text(label)


def build(report):
    out = io.BytesIO()
    doc = SimpleDocTemplate(out, pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm, topMargin=18 * mm, bottomMargin=16 * mm, title=f"Resumen de {report['office']}", author=brand.NAME)
    n = lambda count, one, many: f'{count} {one if count == 1 else many}'
    speed = report['decision_hours']
    lines = [f"{n(len(report['projects']), 'proyecto abierto', 'proyectos abiertos')}, {len(report['late'])} con la entrega atrasada.",
             f"{n(len(report['waiting']), 'propuesta espera', 'propuestas esperan')} aprobación.",
             f"En el período: {n(report['proposed'], 'propuesta', 'propuestas')}, {n(report['approved'], 'versión nueva', 'versiones nuevas')} y {n(report['rejected'], 'rechazo', 'rechazos')}."]
    missed = [o for o in report['unanswered'] if o['days_late'] > 0]
    if report['unanswered'] or report['expired']:
        lines.append(f"{n(len(report['unanswered']), 'observación espera', 'observaciones esperan')} respuesta, {len(missed)} con el plazo vencido. En el período {n(report['expired'], 'venció', 'vencieron')} sin respuesta.")
    if speed is not None:
        lines.append(f"Una propuesta se resolvió en {f'{speed:.0f} horas' if speed >= 2 else 'menos de 2 horas'} en promedio." if speed < 72 else f'Una propuesta se resolvió en {speed / 24:.0f} días en promedio.')
    story = [text(report['office'], TITLE), text(f"Resumen de los últimos {report['days']} días, al {day(report['today'])}", SMALL), Spacer(1, 10), *[text(x) for x in lines], text('Proyectos', HEAD)]
    story.append(table(['Proyecto', 'Etapa', 'A cargo', 'Próxima entrega', 'Versión', 'Por aprobar'], [[text(p['name']), text(p['stage']), text(p['lead_name'] or 'Nadie'), due(p), text(p['version'] or 'Sin modelo'), text(len(p['waiting']) or '')] for p in report['projects']],
                       (42, 30, 32, 40, 15, 15)) if report['projects'] else text('No hay proyectos abiertos.'))
    if report['waiting']:
        story += [text('Espera aprobación', HEAD), table(['Proyecto', 'Propuesta', 'Autor', 'Desde'], [[text(w['project']), text(w['title']), text(w['author']), text('Hoy' if not w['days'] else f"{w['days']} {'día' if w['days'] == 1 else 'días'}")] for w in report['waiting']], (46, 72, 36, 20))]
    if report['unanswered']:
        story += [text('Observaciones sin responder', HEAD), table(['Proyecto', 'Observación', 'Responde', 'Plazo'], [[text(o['project']), text(f"{o['author']}: {o['text']}"), text(o['owner']), text(
            f"Venció el {day(o['due'])}, hace {n(o['days_late'], 'día', 'días')}", LATE) if o['days_late'] > 0 else text(day(o['due']))] for o in report['unanswered']], (40, 72, 32, 30))]
    told = [(e, tell(e)) for e in report['events'] if e['project_id']]
    if told:
        shown = told[:120]
        story += [text('Qué cambió', HEAD), table(['Cuándo', 'Proyecto', 'Qué pasó'], [[text(day(e['at']), SMALL), text(e['project']), text(words)] for e, words in shown], (24, 42, 108))]
        if len(told) > len(shown):
            story.append(text(f'Hay {len(told) - len(shown)} movimientos anteriores en el historial.', SMALL))
    if not report['intact']:
        story.insert(2, text('Atención: el historial no coincide con su huella. Alguien alteró la base de datos.', LATE))

    def foot(canvas, d):
        canvas.setFont('Helvetica', 8)
        canvas.setFillColor(MUTED)
        canvas.drawString(18 * mm + PAD, 9 * mm, f'{brand.NAME}. Las huellas del historial coinciden.' if report['intact'] else brand.NAME)
        canvas.drawRightString(A4[0] - 18 * mm - PAD, 9 * mm, f'{d.page}')
    doc.build(story, onFirstPage=foot, onLaterPages=foot)
    return out.getvalue()
