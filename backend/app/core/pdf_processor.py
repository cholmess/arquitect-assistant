import fitz  # PyMuPDF
import pytesseract
from PIL import Image
import io
import re
import math
from typing import Dict, Optional, List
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

NUMERIC_FIELDS = {
    "superficie_terreno", "altura_maxima", "coeficiente_constructibilidad", "porcentaje_ocupacion"
}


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


class PDFProcessor:
    def __init__(self):
        # Patrones regex para extraer datos del certificado
        self.patterns = {
            'rol': r'Rol:\s*(\d+-\d+)',
            'superficie_terreno': r'Superficie\s*(?:terreno|del terreno):\s*([+\-−]?[\d.,]+)\s*m[²2](?![\w²])',
            'direccion': r'Dirección:\s*([^\n]+)',
            'comuna': r'Comuna:\s*([^\n]+)',
            'nombre_propietario': r'Propietario:\s*([^\n]+)',
            'uso_suelo': r'Uso\s*de\s*suelo:\s*([^\n]+)',
            'zona': r'Zona:\s*([^\n]+)',
            'altura_maxima': r'Altura\s*máxima:\s*([+\-−]?[\d.,]+)\s*m(?![\w²])',
            'coeficiente_constructibilidad': r'Coeficiente\s*de\s*constructibilidad:\s*([+\-−]?[\d.,]+)(?![ \t]+[\d.,])(?=\s|$)',
            'porcentaje_ocupacion': r'Porcentaje\s*de\s*ocupación:\s*([+\-−]?[\d.,]+)\s*%(?![\w.,])'
        }
    
    def extract_text_from_pdf(self, pdf_content: bytes) -> str:
        """Extrae todo el texto de un PDF"""
        try:
            doc = fitz.open(stream=pdf_content, filetype="pdf")
            text = ""
            for page in doc:
                text += page.get_text()
            doc.close()
            return text
        except Exception as e:
            raise ValueError(f"Error procesando PDF: {str(e)}")
    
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
                return pytesseract.image_to_string(image, lang='spa')
        except Exception as e:
            raise ValueError(f"Error procesando imagen con OCR: {str(e)}")
    
    def extract_certificate_data(self, text: str) -> CertificateData:
        """Extrae datos estructurados del texto del certificado"""
        data = CertificateData(raw_text=text)
        
        issues = {}
        for field, pattern in self.patterns.items():
            matches = list(re.finditer(pattern, text, re.IGNORECASE))
            if not matches:
                continue
            if field not in NUMERIC_FIELDS:
                setattr(data, field, matches[0].group(1).strip())
                continue
            try:
                values = {parse_chilean_number(match.group(1), field=field) for match in matches}
                if len(values) != 1:
                    raise ValueError("Valores numéricos distintos para el mismo campo.")
                setattr(data, field, values.pop())
            except ValueError as exc:
                # Missing or contradictory values require explicit review rather
                # than selecting a favorable number from multiple zones.
                issues[field] = str(exc)
        if issues:
            data.additional_data = {"numeric_extraction_issues": issues}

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
    
    def process_file(self, file_content: bytes, filename: str) -> CertificateData:
        """Procesa un archivo (PDF o imagen) y extrae datos del certificado"""
        
        # Determinar tipo de archivo
        if filename.lower().endswith('.pdf'):
            text = self.extract_text_from_pdf(file_content)
        elif filename.lower().endswith(('.jpg', '.jpeg', '.png')):
            text = self.extract_text_from_image(file_content, "PNG" if filename.lower().endswith(".png") else "JPEG")
        else:
            raise ValueError("Formato de archivo no soportado")
        
        # Validar que sea un certificado válido
        if not self.validate_certificate_format(text):
            raise ValueError("El documento no parece ser un Certificado de Informaciones Previas válido")
        
        # Extraer datos estructurados
        certificate_data = self.extract_certificate_data(text)
        
        return certificate_data
    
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
