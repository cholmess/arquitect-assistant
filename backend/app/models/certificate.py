from pydantic import BaseModel, Field
from typing import Optional, List, Literal, Dict
from datetime import datetime

CertificateInputField = Literal["superficie_terreno", "altura_maxima", "coeficiente_constructibilidad", "porcentaje_ocupacion"]
InputSource = Literal["certificate_extracted", "operator_declared"]
ReportedSource = Literal["certificate_extracted", "operator_declared", "unspecified"]


class CertificateRequest(BaseModel):
    """Modelo para solicitud de procesamiento de certificado"""
    floors: int = Field(..., gt=0, description="Número de pisos deseados")
    zone_type: str = Field(..., description="Tipo de zona (residencial, comercial, industrial, mixto)")
    min_dwelling_area: Optional[float] = Field(default=None, gt=0, description="Superficie objetivo declarada por vivienda (m²)")
    floor_height_m: float = Field(..., gt=0, description="Altura por piso declarada (m)")

class CertificateResponse(BaseModel):
    """Modelo para respuesta de procesamiento de certificado"""
    success: bool
    message: str
    certificate_data: Optional[dict] = None
    calculation_result: Optional[dict] = None
    validation_status: Optional[str] = None
    rejection_reasons: Optional[List[str]] = None
    processing_time: Optional[float] = None

class CertificateData(BaseModel):
    """Datos extraídos del certificado"""
    rol: Optional[str] = None
    comuna: Optional[str] = None
    superficie_terreno: Optional[float] = Field(default=None, strict=True, allow_inf_nan=False)
    direccion: Optional[str] = None
    nombre_propietario: Optional[str] = None
    uso_suelo: Optional[str] = None
    zona: Optional[str] = None
    altura_maxima: Optional[float] = Field(default=None, strict=True, allow_inf_nan=False)
    coeficiente_constructibilidad: Optional[float] = Field(default=None, strict=True, allow_inf_nan=False)
    porcentaje_ocupacion: Optional[float] = Field(default=None, strict=True, allow_inf_nan=False)
    raw_text: Optional[str] = None
    additional_data: Optional[dict] = None

class CalculationResult(BaseModel):
    """Resultado del cálculo de cabidas"""
    total_surface: float
    max_building_surface: float
    max_occupation_surface: float
    allowed_floors: int
    max_height: float
    constructibility_utilization: float
    dwelling_units_max: Optional[int]  # cociente bruto de escenario, no máximo legal
    compliance_status: Literal["ESTIMACION_PRELIMINAR"]
    requested_floors: int
    floor_height_m: float
    constructibility_limit_surface: float
    occupation_floor_limit_surface: float
    zone_type: Literal["residencial", "comercial", "industrial", "mixto"]
    source_zone: Optional[str] = None
    min_dwelling_area: Optional[float] = None
    limitations: List[str]
    input_sources: Dict[CertificateInputField, ReportedSource]
    professional_approval: Literal[False] = False
    zoning_compliance_verified: Literal[False] = False
    rejection_reasons: List[str] = Field(default_factory=list)
    recommendations: List[str] = Field(default_factory=list)

class ValidationError(BaseModel):
    """Modelo para errores de validación"""
    field: str
    message: str
    severity: str  # "error", "warning", "info"

class ProcessingLog(BaseModel):
    """Log del proceso de cálculo"""
    timestamp: datetime
    step: str
    status: str
    details: Optional[str] = None
    processing_time_ms: Optional[float] = None
