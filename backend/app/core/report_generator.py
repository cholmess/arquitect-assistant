"""PDF rendering of server-derived preliminary estimates.

ReportLab Paragraph parses markup including image and hyperlink directives. All
dynamic text, including calculator messages and values declared in the CIP, is
encoded once as literal text before it reaches that parser. Templates are
static, with no user-supplied Flowable, font, file path, URI or markup.
"""
from datetime import datetime, timezone
import io
import math
import re
from typing import Any
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from app.core import brand


UNVERIFIED = (
    "ESTIMACIÓN PRELIMINAR. NO ES PERMISO, APROBACIÓN PROFESIONAL "
    "NI VERIFICACIÓN DE CUMPLIMIENTO URBANÍSTICO."
)
SCOPE = (
    "Los datos del certificado son declarados y no autenticados por este informe. "
    "El resultado corresponde únicamente a las operaciones aritméticas del escenario, "
    "no determina edificabilidad legal, cabida arquitectónica efectiva ni autorizaciones. "
    "Requiere revisar el CIP vigente, instrumentos de planificación aplicables y "
    "las condiciones particulares del predio con el profesional competente."
)


def _literal(value: Any) -> str:
    # None is missing data, not a zero. Controls (including RTL overrides) must
    # not visually falsify the displayed provenance or interrupt XML parsing.
    if value is None:
        return "No informado"
    value = str(value)
    if len(value) > 2048 or any(
        (ord(c) < 32 and c not in "\n\r\t")
        or 0x7F <= ord(c) <= 0x9F
        or 0x202A <= ord(c) <= 0x202E
        or 0x2066 <= ord(c) <= 0x2069
        or 0xD800 <= ord(c) <= 0xDFFF
        for c in value
    ):
        raise ValueError("Texto fuera de los límites del informe.")
    return escape(value)


def _number(value, unit="", decimals=1):
    if value is None:
        return "No informado"
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError("Valor numérico inválido.")
    if isinstance(value, int):
        return f"{value}{unit}"
    if not math.isfinite(value):
        raise ValueError("Valor numérico inválido.")
    # Preserve effective numeric inputs, including sub-decimal values, rather
    # than printing misleading zeros. Use the shortest exact float text for
    # values that differ at presentation precision or require large exponents.
    text = f"{value:.{decimals}f}" if abs(value) < 1e15 and round(value, decimals) == value else str(value)
    return text + unit


CERTIFICATE_EVIDENCE_LABELS = {
    "superficie_terreno": "Superficie del terreno",
    "altura_maxima": "Altura máxima indicada",
    "coeficiente_constructibilidad": "Coeficiente de constructibilidad",
    "porcentaje_ocupacion": "Ocupación de suelo",
}
EVIDENCE_METHODS = {"pdf_text": "Texto PDF", "ocr": "OCR", "text": "Texto"}


def declared_numeric_evidence(certificate: dict) -> dict:
    """Whitelist bounded client-declared evidence, not an authentication record."""
    raw = certificate.get("additional_data") or {}
    if not isinstance(raw, dict):
        raise ValueError("Proveniencia inválida.")
    output = {}
    if "document_sha256" in raw:
        digest = raw["document_sha256"]
        if not isinstance(digest, str) or not re.fullmatch(r"[a-f0-9]{64}", digest):
            raise ValueError("Huella declarada inválida.")
        output["document_sha256"] = digest
    if "extraction_scope" in raw:
        scope = raw["extraction_scope"]
        if not isinstance(scope, str) or not scope or len(scope) > 512:
            raise ValueError("Alcance declarado inválido.")
        _literal(scope)
        output["extraction_scope"] = scope
    omitted = raw.get("evidence_omitted", {})
    if not isinstance(omitted, dict) or any(
        key not in CERTIFICATE_EVIDENCE_LABELS or value is not True for key, value in omitted.items()
    ):
        raise ValueError("Límites declarados de evidencia inválidos.")
    raw_evidence = raw.get("numeric_evidence", {})
    if not isinstance(raw_evidence, dict) or set(raw_evidence) - CERTIFICATE_EVIDENCE_LABELS.keys():
        raise ValueError("Campos de evidencia inválidos.")
    if set(omitted) & set(raw_evidence):
        raise ValueError("Evidencia omitida contradictoria.")
    records = {}
    for field, rows in raw_evidence.items():
        if not isinstance(rows, list) or not 1 <= len(rows) <= 12:
            raise ValueError("Número de referencias fuera de límite.")
        clean = []
        for row in rows:
            expected = {"page", "method", "literal", "status", "value"}
            if not isinstance(row, dict) or not expected <= row.keys() or row.keys() - expected - {"candidate_value", "candidate_unit"}:
                raise ValueError("Referencia no representable.")
            page, method, literal, status, value = (row[k] for k in ("page", "method", "literal", "status", "value"))
            if ((page is not None and (type(page) is not int or not 1 <= page <= 10000))
                    or not isinstance(method, str) or method not in EVIDENCE_METHODS or status not in ("parsed", "unresolved")
                    or not isinstance(literal, str) or not literal or len(literal) > 512
                    or (value is not None and (type(value) not in (int, float) or not math.isfinite(value)))
                    or (status == "parsed") != (value is not None)):
                raise ValueError("Referencia no representable.")
            _literal(literal)
            item = {key: row[key] for key in expected}
            if "candidate_value" in row:
                candidate = row["candidate_value"]
                if status != "unresolved" or type(candidate) not in (int, float) or not math.isfinite(candidate):
                    raise ValueError("Valor sugerido inválido.")
                item["candidate_value"] = candidate
            if "candidate_unit" in row:
                unit = row["candidate_unit"]
                if status != "unresolved" or not isinstance(unit, str) or len(unit) > 64:
                    raise ValueError("Unidad sugerida inválida.")
                _literal(unit)
                item["candidate_unit"] = unit
            clean.append(item)
        records[field] = clean
    if records:
        output["numeric_evidence"] = records
    if omitted:
        output["evidence_omitted"] = omitted
    return output


class ReportGenerator:
    def __init__(self):
        self.styles = getSampleStyleSheet()
        self.title = ParagraphStyle("ReportTitle", parent=self.styles["Heading1"],
                                    fontSize=17, leading=20, spaceAfter=14,
                                    textColor=colors.HexColor("#242924"))
        self.heading = ParagraphStyle("ReportHeading", parent=self.styles["Heading2"],
                                      fontSize=12, leading=14, spaceBefore=12, spaceAfter=8,
                                      textColor=colors.HexColor("#44543a"))
        self.body = ParagraphStyle("ReportBody", parent=self.styles["Normal"],
                                   fontSize=9, leading=12, spaceAfter=5)
        self.cell = ParagraphStyle("ReportCell", parent=self.body, spaceAfter=0)
        self.warning = ParagraphStyle("ReportWarning", parent=self.body,
                                      fontName="Helvetica-Bold", textColor=colors.HexColor("#953a2c"))

    @staticmethod
    def validate_certificate_text(certificate):
        """Validate visible text only; raw extracted document text is not rendered."""
        for field in ("rol", "direccion", "comuna", "uso_suelo", "zona", "nombre_propietario"):
            _literal(certificate.get(field))

    def _text(self, value, style=None):
        return Paragraph(_literal(value), style or self.body)

    def _table(self, rows):
        table = Table([[self._text(label, self.cell), self._text(value, self.cell)] for label, value in rows],
                      colWidths=[175, 310], hAlign="LEFT", repeatRows=1)
        table.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e5e9de")),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("LINEBELOW", (0, 0), (-1, -1), .35, colors.HexColor("#c5c8c0")),
            ("TOPPADDING", (0, 0), (-1, -1), 6),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
        ]))
        return table

    def _certificate(self, certificate):
        return self._table([
            ("Campo declarado", "Valor no autenticado"),
            ("Rol del predio", certificate.get("rol")),
            ("Dirección", certificate.get("direccion")),
            ("Comuna", certificate.get("comuna")),
            ("Superficie del terreno", _number(certificate.get("superficie_terreno"), " m²")),
            ("Uso de suelo", certificate.get("uso_suelo")),
            ("Zona declarada del CIP", certificate.get("zona")),
            ("Propietario declarado", certificate.get("nombre_propietario")),
        ])

    def _evidence(self, certificate):
        declared = declared_numeric_evidence(certificate)
        paragraphs = [
            self._text("Referencias declaradas de extracción", self.heading),
            self._text("Estas ubicaciones y literales fueron suministrados por el cliente. No se cotejaron con el archivo original y no prueban autenticidad ni vigencia del CIP."),
        ]
        if declared.get("document_sha256"):
            paragraphs.append(self._text("SHA-256 declarado, no verificado: " + declared["document_sha256"]))
        if declared.get("extraction_scope"):
            paragraphs.append(self._text("Alcance declarado: " + declared["extraction_scope"]))
        for field, label in CERTIFICATE_EVIDENCE_LABELS.items():
            paragraphs.append(self._text(label, self.heading))
            if declared.get("evidence_omitted", {}).get(field):
                paragraphs.append(self._text("Evidencia no incorporada por límite del informe. Consulta el CIP original."))
                continue
            rows = declared.get("numeric_evidence", {}).get(field, [])
            if not rows:
                paragraphs.append(self._text("No se adjuntó una referencia localizada."))
            for row in rows:
                page = f"Pág. {row['page']}" if row["page"] else "Sin página"
                status = "Valor leído (no confirmado)" if row["status"] == "parsed" else "Requiere revisión"
                paragraphs.append(self._text(f"{page} · {EVIDENCE_METHODS[row['method']]} · {status}"))
                paragraphs.append(self._text(row["literal"]))
                if row["status"] == "parsed":
                    paragraphs.append(self._text("Valor leído: " + _number(row["value"])))
                if "candidate_value" in row:
                    unit = row.get("candidate_unit") or "unidad no confirmada"
                    paragraphs.append(self._text("Posible valor no confirmado: " + _number(row["candidate_value"]) + " · " + unit))
        return paragraphs

    def _parameters(self, parameters):
        sources = parameters.get("input_sources", {})
        source_labels = {
            "certificate_extracted": "extracción declarada",
            "operator_declared": "declarado por operador",
            "unspecified": "procedencia no especificada",
        }

        def source(field):
            return " (" + source_labels.get(sources.get(field), "procedencia no especificada") + ")"

        return self._table([
            ("Parámetro efectivo", "Valor / fuente"),
            ("Pisos solicitados (escenario)", _number(parameters.get("floors"), decimals=0)),
            ("Uso simulado", parameters.get("zone_type")),
            ("Altura por piso (supuesto)", _number(parameters.get("floor_height_m"), " m", 2)),
            ("Superficie por vivienda (supuesto)",
             _number(parameters.get("min_dwelling_area"), " m²") if parameters.get("zone_type") in ("residencial", "mixto") and parameters.get("min_dwelling_area") is not None else "No aplica"),
            ("Superficie del terreno", _number(parameters.get("surface_area"), " m²") + source("superficie_terreno")),
            ("Altura límite declarada del CIP", _number(parameters.get("max_height"), " m") + source("altura_maxima")),
            ("Coeficiente declarado del CIP", _number(parameters.get("constructibility_coef"), decimals=3) + source("coeficiente_constructibilidad")),
            ("Porcentaje de ocupación declarado del CIP", _number(parameters.get("occupation_percentage"), "%") + source("porcentaje_ocupacion")),
        ])

    def _results(self, result):
        return self._table([
            ("Indicador aritmético", "Estimación"),
            ("Superficie por constructibilidad", _number(result.get("constructibility_limit_surface"), " m²")),
            ("Superficie por ocupación y pisos", _number(result.get("occupation_floor_limit_surface"), " m²")),
            ("Cabida teórica acotada", _number(result.get("max_building_surface"), " m²")),
            ("Emplazamiento teórico", _number(result.get("max_occupation_surface"), " m²")),
            ("Pisos modelados", _number(result.get("allowed_floors"), decimals=0)),
            ("Unidades de vivienda (cota aritmética)",
             _number(result.get("dwelling_units_max"), decimals=0) if result.get("dwelling_units_max") is not None else "No aplica"),
            ("Utilización teórica de constructibilidad", _number(result.get("constructibility_utilization"), "%")),
        ])

    def _limitations(self, result):
        paragraphs = [self._text("Alcance y revisión profesional", self.heading), self._text(SCOPE)]
        for label, key in (
            ("Limitaciones del cálculo", "limitations"),
            ("Observaciones del cálculo", "rejection_reasons"),
            ("Recomendaciones del cálculo", "recommendations"),
        ):
            messages = result.get(key, [])
            if messages:
                paragraphs.append(self._text(label, self.heading))
                paragraphs.extend(self._text("• " + str(message)) for message in messages)
        return paragraphs

    def _footer(self, canvas, doc):
        # Every page carries the scope even if separated from its cover.
        canvas.saveState()
        canvas.setFillColor(colors.HexColor("#953a2c"))
        canvas.setFont("Helvetica-Bold", 8)
        canvas.drawString(50, 30, "ESTIMACIÓN PRELIMINAR · NO ES PERMISO")
        canvas.drawRightString(A4[0] - 50, 30, f"Pág. {doc.page}")
        canvas.restoreState()

    def _build(self, story):
        buffer = io.BytesIO()
        doc = SimpleDocTemplate(buffer, pagesize=A4, rightMargin=50, leftMargin=50,
                                topMargin=48, bottomMargin=48, title="Estimación preliminar de cabida",
                                author=brand.NAME)
        story.append(Spacer(1, 15))
        story.append(self._text(brand.NAME + " · Generado en UTC: " + datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M")))
        doc.build(story, onFirstPage=self._footer, onLaterPages=self._footer)
        return buffer.getvalue()

    def generate_cabida_report(self, certificate_data: dict, calculation_result: dict, parameters: dict) -> bytes:
        story = [
            self._text("Estimación preliminar de cabida", self.title),
            self._text(UNVERIFIED, self.warning),
            self._text("Datos declarados del certificado", self.heading),
            self._certificate(certificate_data),
            self._text("Parámetros efectivos del escenario", self.heading),
            self._parameters(parameters),
            self._text("Cotas aritméticas estimadas", self.heading),
            self._results(calculation_result),
            *self._evidence(certificate_data),
            *self._limitations(calculation_result),
        ]
        return self._build(story)

    def generate_summary_report(self, results: list[dict]) -> bytes:
        story = [
            self._text("Resumen de estimaciones preliminares", self.title),
            self._text(UNVERIFIED, self.warning),
            self._text(SCOPE),
        ]
        # A comparative report retains the input basis per project instead of
        # printing unverified client result-only records.
        for i, entry in enumerate(results, 1):
            story.extend([
                self._text(f"Proyecto {i}: {entry['project_name']}", self.heading),
                self._certificate(entry["certificate_data"]),
                self._parameters(entry["parameters"]),
                self._results(entry["calculation_result"]),
                *self._evidence(entry["certificate_data"]),
                *self._limitations(entry["calculation_result"]),
                Spacer(1, 12),
            ])
        return self._build(story)
