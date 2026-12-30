import fitz  # PyMuPDF
import pytesseract
from PIL import Image
import io
import re
import math
import hashlib
from typing import Dict, Optional
from decimal import Decimal
from pydantic import BaseModel

class CertificateData(BaseModel):
    rol: Optional[str] = None
    comuna: Optional[str] = None
    superficie_terreno: Optional[float] = None
    direccion: Optional[str] = None
    nombre_propietario: Optional[str] = None
    uso_suelo: Optional[str] = None
    zona: Optional[str] = None
    altura_maxima: Optional[float] = None
    coeficiente_constructibilidad: Optional[float] = None
    porcentaje_ocupacion: Optional[float] = None
    raw_text: Optional[str] = None
    additional_data: Optional[dict] = None

# These labels identify candidates, never the applicable zoning row. Reading
# a row from an unstructured table is unsafe without its header/zone association.
NUMERIC_FIELDS = (
    "superficie_terreno", "altura_maxima", "coeficiente_constructibilidad", "porcentaje_ocupacion"
)
LABELS = {
    "superficie_terreno": r"superficie[ \t]+(?:del[ \t]+)?terreno",
    "altura_maxima": r"altura[ \t]+m[aá]xima(?:[ \t]+(?:de[ \t]+edificaci[oó]n|edif\.?))?",
    "coeficiente_constructibilidad": r"coef(?:iciente|\.)[ \t]+(?:de[ \t]+)?constructibilidad",
    "porcentaje_ocupacion": r"(?:porcentaje[ \t]+de[ \t]+ocupaci[oó]n(?:[ \t]+del?[ \t]+suelo)?|coef(?:iciente|\.)[ \t]+(?:de[ \t]+)?ocupaci[oó]n[ \t]+(?:del?[ \t]+)?suelo)",
}
NUMBER = r"[+\-−]?[0-9.,]+"
MAX_PAGES = 64
MAX_TEXT_CHARS = 300_000
MAX_EVIDENCE_PER_FIELD = 20
MAX_LINE_CHARS = 512
MAX_OCR_PAGES = 8
MAX_OCR_PIXELS = 40_000_000
MAX_TABLE_PAGES = 8
MAX_TABLE_ROWS = 150
MAX_TABLE_COLS = 24


def parse_numeric_line(field: str, label: str, tail: str) -> float:
    """Only an explicit same-line numeric declaration; no table guessing."""
    # Delimiter mandatory: not an isolated table heading or cross-row match.
    separator = re.fullmatch(r"[ \t]*:[ \t]*(.*)", tail)
    if separator is None:
        raise ValueError("Encabezado o tabla sin valor explícito en la misma línea; confirma la fila aplicable.")
    candidate = separator.group(1).strip()
    unit = {
        "superficie_terreno": r"[ \t]*m[²2]",
        "altura_maxima": r"[ \t]*m",
        "coeficiente_constructibilidad": "",
        "porcentaje_ocupacion": r"[ \t]*%" if label.lower().startswith("porcentaje") else "",
    }[field]
    m = re.fullmatch(f"({NUMBER}){unit}[ \t]*", candidate, flags=re.IGNORECASE)
    if m is None:
        raise ValueError("Valor, unidad o nota condicional no inequívocos; confirma el dato en el CIP.")
    number = parse_chilean_number(m.group(1), field=field)
    if field == "porcentaje_ocupacion" and label.lower().startswith("coef"):
        if not 0 <= number <= 1:
            raise ValueError("Coeficiente de ocupación de suelo fuera del intervalo 0–1; confirma la unidad.")
        number = float(Decimal(str(number)) * 100)
    # Negative values are invalid; zero is retained as a real declaration and
    # never transformed into a positive default.
    if number < 0 or (field == "porcentaje_ocupacion" and number > 100):
        raise ValueError("Valor fuera de rango; confirma el dato en el CIP.")
    return number



def parse_chilean_number(value: str, *, field: str = "superficie_terreno") -> float:
    """Interpret Chilean decimal comma and dot thousands, not partial tokens.

    Dot-only decimals remain accepted when no valid three-digit thousands
    grouping exists (legacy machine-generated CIP text). A single valid
    thousands group in a surface measurement follows Chilean convention;
    for other fields it is ambiguous and must be reviewed. A zero integer
    part (such as 0.500) is a decimal, not a thousands group.
    """
    value = value.strip().replace("−", "-")
    if re.fullmatch(r"[+-]?0\.[0-9]+", value):
        normalized = value
    elif re.fullmatch(r"[+-]?(?:[1-9][0-9]{0,2}(?:\.[0-9]{3})+|[0-9]+)(?:,[0-9]+)?", value):
        if field != "superficie_terreno" and re.fullmatch(r"[+-]?[1-9][0-9]{0,2}\.[0-9]{3}", value):
            raise ValueError("Separador de punto ambiguo; confirma si representa miles o decimales.")
        normalized = value.replace(".", "").replace(",", ".")
    elif re.fullmatch(r"[+-]?[0-9]+\.[0-9]+", value):
        normalized = value
    else:
        raise ValueError("Número de certificado ambiguo o mal formado.")
    number = float(normalized)
    if not math.isfinite(number):
        raise ValueError("Número de certificado fuera de representación.")
    return number


def table_numeric_candidates(page, page_number: int):
    """Associate an exact header with the aligned cell immediately below it.

    A table value is a review candidate only. Even a perfect geometric match
    does not establish applicability (zone, use, footnotes, units, date).
    """
    output = []
    for table in page.find_tables().tables:
        if table.row_count > MAX_TABLE_ROWS or table.col_count > MAX_TABLE_COLS:
            continue
        rows = table.extract()
        for row_index, row in enumerate(rows[:-1]):
            headers = table.rows[row_index].cells
            below = table.rows[row_index + 1].cells
            for column, head in enumerate(row):
                if not head or column >= len(headers) or not headers[column]:
                    continue
                label = " ".join(head.split())
                for field, pattern in LABELS.items():
                    if not re.fullmatch(pattern, label, re.IGNORECASE):
                        continue
                    # Check actual horizontal boundaries, not merely list index;
                    # merged or shifted cells cannot borrow a neighbor's value.
                    x0, _, x1, y1 = headers[column]
                    matching = [j for j, bbox in enumerate(below)
                                if bbox and abs(bbox[0] - x0) <= 1 and abs(bbox[2] - x1) <= 1
                                and abs(bbox[1] - y1) <= 1]
                    if len(matching) != 1:
                        continue
                    j = matching[0]
                    value_literal = rows[row_index + 1][j] if j < len(rows[row_index + 1]) else None
                    if value_literal is None:
                        continue
                    literal = f"{head} | {value_literal}"
                    if len(literal) > MAX_LINE_CHARS:
                        continue
                    item = {
                        "page": page_number, "method": "pdf_text",
                        "literal": literal, "status": "unresolved", "value": None,
                        "candidate_unit": "confirmar",
                        "bbox": list(headers[column]), "value_bbox": list(below[j]),
                    }
                    text = " ".join(value_literal.split())
                    try:
                        # Use explicit unit where present, otherwise give the
                        # literal number with unit visibly unconfirmed.
                        value = parse_numeric_line(field, label, ": " + text)
                        unit = {"superficie_terreno": "m²", "altura_maxima": "m",
                                "coeficiente_constructibilidad": "coeficiente",
                                "porcentaje_ocupacion": "%"}[field]
                    except ValueError:
                        if field not in ("superficie_terreno", "altura_maxima") or not re.fullmatch(NUMBER, text):
                            output.append((field, item))
                            continue
                        try:
                            value = parse_chilean_number(text, field=field)
                            if value < 0:
                                raise ValueError("negativo")
                        except ValueError:
                            output.append((field, item))
                            continue
                        unit = "confirmar"
                    item.update(candidate_value=value, candidate_unit=unit)
                    output.append((field, item))
    return output


class PDFProcessor:
    def __init__(self):
        # Patrones regex para extraer datos del certificado
        self.patterns = {
            'rol': r'Rol:[ \t]*(\d+-\d+)',
            'direccion': r'Dirección:[ \t]*([^\n]+)',
            'comuna': r'Comuna:[ \t]*([^\n]+)',
            'nombre_propietario': r'Propietario:[ \t]*([^\n]+)',
            'uso_suelo': r'Uso[ \t]*de[ \t]*suelo:[ \t]*([^\n]+)',
            'zona': r'Zona:[ \t]*([^\n]+)',
        }
    
    def extract_pages_from_pdf(self, pdf_content: bytes):
        """Preserve page boundaries; use bounded OCR for raster-only pages."""
        pages = []
        table_candidates = []
        table_pages = 0
        ocr_count = 0
        total_ocr_pixels = 0
        text_chars = 0
        try:
            with fitz.open(stream=pdf_content, filetype="pdf") as doc:
                if doc.needs_pass or not 1 <= len(doc) <= MAX_PAGES:
                    raise ValueError("PDF cifrado o fuera del límite de 64 páginas.")
                for index, page in enumerate(doc, 1):
                    text = page.get_text()
                    method = "pdf_text"
                    # A page containing a scanned image plus a sparse text
                    # watermark still needs OCR. Do not silently drop it.
                    if len(text.strip()) < 60 and page.get_images():
                        ocr_count += 1
                        width, height = math.ceil(page.rect.width * 2), math.ceil(page.rect.height * 2)
                        total_ocr_pixels += width * height
                        if ocr_count > MAX_OCR_PAGES or total_ocr_pixels > MAX_OCR_PIXELS:
                            raise ValueError("PDF escaneado excede el límite de OCR; divide el certificado.")
                        pix = page.get_pixmap(matrix=fitz.Matrix(2, 2), alpha=False, colorspace=fitz.csRGB)
                        with Image.frombytes("RGB", (pix.width, pix.height), pix.samples) as image:
                            text = pytesseract.image_to_string(image, lang="spa", timeout=15)
                        method = "ocr"
                    text_chars += len(text)
                    if text_chars > MAX_TEXT_CHARS:
                        raise ValueError("Texto CIP excede el límite de extracción.")
                    pages.append((index, method, text))
                    flattened = " ".join(text.split())
                    if (method == "pdf_text" and table_pages < MAX_TABLE_PAGES
                            and any(re.search(pattern + r"(?![\w])", flattened, re.IGNORECASE) for pattern in LABELS.values())):
                        # Geometry is supplemental only. Table reconstruction
                        # failure never invalidates or silently "confirms" data.
                        table_pages += 1
                        try:
                            table_candidates.extend(table_numeric_candidates(page, index))
                        except (RuntimeError, ValueError, IndexError, TypeError):
                            pass
            return pages, table_candidates
        except Exception as e:
            raise ValueError(f"Error procesando PDF: {str(e)}") from e

    def extract_text_from_pdf(self, pdf_content: bytes) -> str:
        return "\n".join(text for _, _, text in self.extract_pages_from_pdf(pdf_content)[0])

    def extract_text_from_image(self, image_content: bytes, expected_format: Optional[str] = None) -> str:
        """Extrae texto de una imagen usando OCR"""
        try:
            allowed = [expected_format] if expected_format else ["JPEG", "PNG"]
            if any(fmt not in ("JPEG", "PNG") for fmt in allowed):
                raise ValueError("Formato de imagen no soportado.")
            # Decode only advertised formats; do not select a decoder from
            # untrusted bytes disguised under a supported extension.
            with Image.open(io.BytesIO(image_content), formats=allowed) as image:
                if image.width * image.height > 40_000_000:
                    raise ValueError("Imagen CIP demasiado grande (máximo 40 megapíxeles).")
                return pytesseract.image_to_string(image, lang='spa', timeout=15)
        except Exception as e:
            raise ValueError(f"Error procesando imagen con OCR: {str(e)}")
    
    def extract_certificate_data(self, text: str, *, pages=None, document_sha256=None, table_candidates=()) -> CertificateData:
        """Return literal, page-local candidate evidence, with fail-closed conflicts."""
        if len(text) > MAX_TEXT_CHARS:
            raise ValueError("Texto CIP excede el límite de extracción.")
        if pages is None:
            pages = [(None, "text", text)]
        data = CertificateData(raw_text=text)
        issues = {}
        evidence = {}
        for field, pattern in self.patterns.items():
            candidates = {match.group(1).strip() for match in re.finditer(pattern, text, re.IGNORECASE)}
            if len(candidates) == 1:
                setattr(data, field, next(iter(candidates)))
        # Formulario 5.2 has distinct identity labels on its first page. Keep
        # these as unverified documentary identifiers, never numerical inputs.
        first = pages[0][2] if pages else ""
        if re.search(r"formulario[ \t]+5\.2", first, re.IGNORECASE):
            fields = {
                "rol": r"ROL S\.I\.I\. N[°º]\s*?\n[ \t]*(\d+-\d+)[ \t]*$",
                "comuna": r"DIRECCI[ÓO]N DE OBRAS[ \t]*-[ \t]*MUNICIPALIDAD DE[ \t]*:[ \t]*\n[ \t]*([A-Za-zÁÉÍÓÚÜÑáéíóúüñ .'-]{2,80})[ \t]*$",
                "direccion": r"A LA PROPIEDAD UBICADA EN CALLE[ \t]*\n[ \t]*([^\n]{1,120})$",
            }
            for field, pattern in fields.items():
                candidates = {m.group(1).strip() for m in re.finditer(pattern, first, re.IGNORECASE | re.MULTILINE)}
                old = getattr(data, field)
                if len(candidates) == 1 and (old is None or old.casefold() == next(iter(candidates)).casefold()):
                    setattr(data, field, next(iter(candidates)))
                elif candidates:
                    setattr(data, field, None)
            num = re.search(r"LE HA SIDO ASIGNADO EL N[°º][ \t]*\n[ \t]*(\d+)[ \t]*$", first, re.IGNORECASE | re.MULTILINE)
            if data.direccion and num:
                data.direccion = f"{data.direccion} {num.group(1)}"
        for field in NUMERIC_FIELDS:
            entries = []
            values = set()
            overflow = False
            label_pattern = re.compile(rf"^[ \t]*({LABELS[field]})(?![\w])(?P<tail>.*)$", re.IGNORECASE)
            label_locator = re.compile(rf"(?<![\w])(?:{LABELS[field]})(?![\w])", re.IGNORECASE)
            for page, method, page_text in pages:
                for line in page_text.splitlines():
                    m = label_pattern.match(line)
                    if not m and not label_locator.search(line):
                        continue
                    if len(entries) >= MAX_EVIDENCE_PER_FIELD:
                        overflow = True
                        continue
                    entry = {"page": page, "method": method, "literal": line[:MAX_LINE_CHARS],
                             "status": "unresolved", "value": None}
                    try:
                        if len(line) > MAX_LINE_CHARS:
                            raise ValueError("Declaración demasiado extensa; confirma el dato.")
                        if m is None:
                            raise ValueError("Mención en tabla o nota contextual; confirma la restricción aplicable.")
                        value = parse_numeric_line(field, m.group(1), m.group("tail"))
                        entry["status"] = "parsed"
                        entry["value"] = value
                        values.add(value)
                    except ValueError as exc:
                        issues[field] = str(exc)
                    entries.append(entry)
            for candidate_field, entry in table_candidates:
                if candidate_field != field:
                    continue
                if len(entries) >= MAX_EVIDENCE_PER_FIELD:
                    overflow = True
                    continue
                entries.append(entry)
                issues[field] = "Valor localizado en tabla; confirma fila, zona, notas y unidad."
            if overflow:
                issues[field] = "Demasiadas declaraciones; revisa todas las zonas del CIP."
            if len(values) > 1:
                issues[field] = "Valores numéricos distintos para el mismo campo."
            if field not in issues and len(values) == 1:
                setattr(data, field, next(iter(values)))
            evidence[field] = entries
        data.additional_data = {
            "numeric_evidence": evidence,
            "numeric_extraction_issues": issues,
            "extraction_scope": "explicit_same_line_candidates_and_unconfirmed_table_cells",
        }
        if document_sha256 is not None:
            data.additional_data["document_sha256"] = document_sha256
        return data

    def validate_certificate_format(self, text: str) -> bool:
        """Valida si el texto corresponde a un Certificado de Informaciones Previas"""
        required_keywords = [
            'certificado de informaciones previas',
            'municipalidad',
            'rol',
            'superficie'
        ]
        
        text_lower = text.lower()
        keyword_matches = sum(keyword in text_lower for keyword in required_keywords)

        # Exigir la frase principal y al menos 3 de 4 indicadores base para
        # reducir falsos positivos de documentos no CIP.
        return (
            'certificado de informaciones previas' in text_lower
            and keyword_matches >= 3
        )
    
    def extract_file(self, file_content: bytes, filename: str):
        """Shared extract/preview path; digest identifies bytes, not authenticity."""
        if filename.lower().endswith(".pdf"):
            pages, table_candidates = self.extract_pages_from_pdf(file_content)
        elif filename.lower().endswith((".jpg", ".jpeg", ".png")):
            table_candidates = []
            pages = [(1, "ocr", self.extract_text_from_image(
                file_content, "PNG" if filename.lower().endswith(".png") else "JPEG"))]
        else:
            raise ValueError("Formato de archivo no soportado")
        text = "\n".join(page_text for _, _, page_text in pages)
        if not self.validate_certificate_format(text):
            return None
        return self.extract_certificate_data(text, pages=pages, document_sha256=hashlib.sha256(file_content).hexdigest(), table_candidates=table_candidates)

    def process_file(self, file_content: bytes, filename: str) -> CertificateData:
        data = self.extract_file(file_content, filename)
        if data is None:
            raise ValueError("El documento no parece ser un Certificado de Informaciones Previas válido")
        return data

    def extract_additional_data(self, text: str) -> Dict:
        """Extrae datos adicionales que puedan ser útiles"""
        additional_data = {}
        
        # Buscar coordenadas o referencias geográficas
        coord_pattern = r'(\d+°\d+\'\d+[NS])\s*(\d+°\d+\'\d+[WE])'
        coord_match = re.search(coord_pattern, text)
        if coord_match:
            additional_data['coordinates'] = f"{coord_match.group(1)} {coord_match.group(2)}"
        
        # Buscar fecha del certificado
        date_pattern = r'(\d{1,2})\s*de\s*(enero|febrero|marzo|abril|mayo|junio|julio|agosto|septiembre|octubre|noviembre|diciembre)\s*de\s*(\d{4})'
        date_match = re.search(date_pattern, text, re.IGNORECASE)
        if date_match:
            additional_data['certificate_date'] = f"{date_match.group(1)} {date_match.group(2)} {date_match.group(3)}"
        
        # Buscar número de certificado
        cert_number_pattern = r'N[°o]\s*(\d+/\d{4})'
        cert_match = re.search(cert_number_pattern, text)
        if cert_match:
            additional_data['certificate_number'] = cert_match.group(1)
        
        return additional_data
