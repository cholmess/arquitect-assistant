// Portable, documentary-only dossier. Browser files are read only to hash bytes;
// the state contains evidence metadata, not source bytes or file handles.
export const SCHEMA='project-dossier/v1';
export const PHASES={scope:'Alcance',design:'Diseño',coordination:'Coordinación',issue:'Emisión',submission:'Presentación',pre_grant:'Antes de otorgamiento'};
export const DISCIPLINES={coordination:'Coordinación',administrative:'Administración',urbanism:'Urbanismo',architecture:'Arquitectura',structure:'Estructura',electricity:'Electricidad',telecommunications:'Telecomunicaciones',water:'Agua potable',sewer:'Alcantarillado',stormwater:'Aguas lluvias',hvac:'Climatización',fire:'Protección contra incendio',waste:'Residuos',gas:'Gas',vertical_transport:'Transporte vertical',mobility:'Movilidad',costs:'Costos',authority:'Autoridad / mandante',other:'Otra especialidad'};
export const STATUS={missing:'Pendiente de recibir',received:'Recibido · sin revisar',review_required:'Requiere corrección / revisión',reviewed:'Revisado documentalmente',submitted:'Presentado · declarado',not_applicable:'No aplica · justificado'};
const BASE=[
 ['scope','scope','coordination','Alcance y requisitos de encargo','Brief/TDR, responsables, disciplinas activas, etapas y entregables.','base',true],
 ['architecture','design','architecture','Proyecto base de arquitectura','Emplazamiento, plantas, cortes, elevaciones y cuadro de áreas según alcance.','base',true],
 ['register','issue','coordination','Registro de documentos y láminas','Lista numerada, archivo, código y revisión vigente por documento.','base',true],
 ['interfaces','coordination','coordination','Coordinación interdisciplinaria','Cambios, decisiones, evidencias y pendientes de interfaces entre especialidades.','base',true],
 ['handoff','issue','coordination','Paquete documental de emisión','Copias PDF/nativas, registro vigente, evidencias, transmittal y declaración del responsable.','base',true],
 ['costs','issue','costs','Presupuesto y cantidades','Presupuesto/BOQ y trazabilidad por ID y unidad si forma parte del contrato.','conditional',false],
 ['owner','scope','authority','Requisitos adicionales del mandante','Formatos, BIM, estudios, criterios y aprobaciones específicas del TDR.','conditional',false],
];
// Optional narrowly scoped documentary change, not a legal form or approval.
// Required conditional rows remain pending until explicit applicability or N/A.
const BOUNDED_CHANGE=[
 ['change_scope','scope','coordination','Alcance y autorización del cambio','Identificación del cambio, valor anterior/nuevo y unidad cuando corresponda, responsable profesional, referencia de decisión declarada y límites del alcance.','base',true],
 ['source_register','scope','coordination','Registro vigente de fuentes afectadas','Lista de documentos y roles afectados, códigos, revisiones y archivos exactos; registro de láminas si corresponde. Identifica fuentes excluidas y su motivo.','base',true],
 ['tabular_closure','coordination','coordination','Cierre de registros afectados','Confirmar aplicabilidad de cuadros, presupuesto, especificaciones u otros roles declarados. Si aplica, conservar cierre ZIP verificado y resolver dependencias. No autoriza valores técnicos.','conditional',true],
 ['title_gate','issue','coordination','Control de metadatos de láminas afectadas','Confirmar si existen láminas afectadas; si aplica, conservar control de códigos/revisiones PDF/DXF, registro vigente y pendientes. No demuestra contenido ni equivalencia geométrica.','conditional',true],
 ['change_dossier','issue','coordination','Expediente exacto del cambio','Confirmar si corresponde vincular el cierre de registros con las láminas. Si aplica, conservar expediente JSON exacto y lista de revisión; las discrepancias siguen pendientes.','conditional',true],
 ['content_review','issue','coordination','Revisión profesional del contenido afectado','Decisión humana separada sobre documentos y planos realmente afectados, evidencia precisa de versión/localizador, correcciones y pendientes. Recibos de metadatos o cierre no sustituyen esta revisión.','base',true],
];
const PROSPECT_FEASIBILITY=[
 [
  "prospect_report",
  "scope",
  "costs",
  "Informe de factibilidad experimental · por revisar",
  "Informe de supuestos y cálculos, JSON exacto si existe. Cotejar origen y alcance; no acredita cabida, viabilidad ni cumplimiento.",
  "base",
  true
 ],
 [
  "prospect_source",
  "scope",
  "coordination",
  "Fuente e identificación del prospecto",
  "Antecedentes autorizados, fecha y vigencia, identificación del predio y levantamiento si existe. Distinguir declaraciones, fuentes verificadas y datos ficticios.",
  "base",
  true
 ],
 [
  "prospect_availability",
  "scope",
  "administrative",
  "Disponibilidad y titularidad por verificar",
  "Antecedentes vigentes y responsable de verificar disponibilidad, identidad del titular y condiciones declaradas. No presume oferta ni derecho.",
  "base",
  true
 ],
 [
  "prospect_zoning",
  "scope",
  "urbanism",
  "Restricciones y uso por verificar",
  "Antecedentes urbanísticos oficiales, restricciones, uso y condiciones aplicables revisadas por profesional. No presume aprobación ni cumplimiento.",
  "base",
  true
 ],
 [
  "prospect_study",
  "design",
  "architecture",
  "Estudio profesional técnico y económico",
  "Revisión independiente del predio, cabida, restricciones, servicios, demanda, costos y supuestos financieros; registrar incertidumbres y decisión profesional. No es una recomendación de inversión.",
  "base",
  true
 ]
];
const APP=[
 ['application_scope','scope','administrative','Identificar trámite y confirmar requisitos','Tipo de trámite, autoridad, versión de requisitos y aplicabilidad confirmadas por profesional.','base',true],
 ['application_form','submission','administrative','Solicitud y antecedentes del titular','Formulario y antecedentes profesionales según instrucciones vigentes de la autoridad.','base',true],
 ['application_index','submission','coordination','Índice de expediente vigente','Lista numerada de documentos, revisiones, especialidades y archivos.','base',true],
 ['application_arch','design','architecture','Planos y antecedentes técnicos base','Planos, cuadro de superficies y criterios de diseño aplicables al trámite.','base',true],
 ['application_studies','design','other','Estudios y especialidades aplicables','Identificar informes, cálculos y especialidades adicionales exigidos; no se presume universalidad.','conditional',true],
 ['application_authorizations','submission','authority','Autorizaciones y certificados aplicables','Evidencia de autorizaciones, factibilidades o certificados que correspondan al alcance.','conditional',true],
 ['application_review','coordination','coordination','Revisión documental antes de presentar','Comprobar versión vigente, firma declarada, coherencia y pendientes.','base',true],
 ['application_submission','submission','administrative','Constancia de presentación','Guardar referencia o comprobante de ingreso cuando exista; no equivale a permiso.','base',true],
];
const CL=[
 ['application','submission','administrative','Solicitud 2-3.1 y antecedentes','Formulario, titular, profesionales y declaración de alcance.','base',true,'OGUC 5.1.6.1'],
 ['file_index','submission','coordination','Índice de documentos y planos','Registro numerado declarado por arquitecto.','base',true,'OGUC 5.1.6.1a'],
 ['cip','submission','urbanism','CIP / antecedente urbanístico','Certificado de Informaciones Previas o antecedente de proyecto previo aplicable.','base',true,'OGUC 5.1.6.2'],
 ['ine','submission','administrative','Estadísticas de edificación','Constancia de entrega de información al INE.','base',true,'OGUC 5.1.6.3'],
 ['water','submission','water','Factibilidad agua y alcantarillado','Certificado de factibilidad o proyecto aprobado según proceda.','base',true,'OGUC 5.1.6.6'],
 ['site','submission','architecture','Ubicación y emplazamiento','Planos de ubicación y emplazamiento.','base',true,'OGUC 5.1.6.7a-b'],
 ['floor','submission','architecture','Plantas de arquitectura','Plantas según alcance del proyecto.','base',true,'OGUC 5.1.6.7c'],
 ['sections','submission','architecture','Cortes y elevaciones','Cortes y elevaciones.','base',true,'OGUC 5.1.6.7d'],
 ['roof','submission','architecture','Plano de cubiertas','Plano de cubiertas.','base',true,'OGUC 5.1.6.7e'],
 ['areas','submission','architecture','Cuadro de superficies y ocupación','Cuadro de superficies y ocupación aplicable.','base',true,'OGUC 5.1.6.8'],
 ['eett','submission','architecture','Especificaciones técnicas','Especificaciones y evidencias de requisitos técnicos aplicables.','base',true,'OGUC 5.1.6.11'],
 ['topography','submission','architecture','Levantamiento topográfico','Confirmar si los antecedentes ya están incorporados en planos.','conditional',true,'OGUC 5.1.6.12'],
 ['prior','submission','administrative','Resolución de anteproyecto','Si se utiliza un anteproyecto aprobado vigente.','conditional',true,'OGUC 5.1.6.1h'],
 ['review_independent','submission','architecture','Revisor independiente','Informe o declaración según aplicabilidad que confirme el profesional.','conditional',true,'OGUC 5.1.6.4'],
 ['structural_review','submission','structure','Revisor de cálculo estructural','Informe favorable cuando corresponde contratarlo.','conditional',true,'OGUC 5.1.6.5'],
 ['structural','submission','structure','Cálculo y planos estructurales','Antecedentes suscritos por profesional si corresponden.','conditional',true,'OGUC 5.1.6.10 y 5.1.7'],
 ['fence','submission','architecture','Plano de cierros','Cuando el proyecto incorpora cierros.','conditional',true,'OGUC 5.1.6.7f'],
 ['shadows','submission','architecture','Sombras comparativas','Si aplica el supuesto reglamentario correspondiente.','conditional',true,'OGUC 5.1.6.9'],
 ['thermal','submission','architecture','Acreditación térmica','Evidencia aplicable según tipología y exigencias vigentes.','conditional',true,'OGUC 5.1.6.11'],
 ['lift','submission','vertical_transport','Ascensores / transporte vertical','Planos, especificaciones y estudio si corresponde.','conditional',true,'OGUC 5.1.6.13'],
 ['access','submission','architecture','Accesibilidad','Planos y memoria si corresponde al proyecto.','conditional',true,'OGUC 5.1.6.14'],
 ['telecom','submission','telecommunications','Telecomunicaciones','Planos y especificaciones cuando aplica RPI.','conditional',true,'OGUC 5.1.6.15'],
 ['imiv','submission','mobility','Movilidad / SEIM','Constancia de ingreso o antecedente de aplicabilidad.','conditional',true,'OGUC 5.1.6.16'],
 ['rural','submission','urbanism','Antecedentes fuera de límite urbano','Autorizaciones o informes aplicables si corresponde.','conditional',true,'OGUC 5.1.6 final'],
 ['imiv_resolution','pre_grant','mobility','Resolución movilidad','Resolución o antecedente aplicable cuando corresponda.','conditional',true,'OGUC 5.1.6 final'],
 ['additional','submission','authority','Otros antecedentes aplicables','Riesgos, patrimonio, suelo, seguridad y exigencias particulares: verificar.','conditional',true,'Formulario MINVU 2-3.1 §8'],
 ['extra_copies','pre_grant','administrative','Copias y antecedentes adicionales','Verificar documentos y copias aplicables antes de otorgamiento.','conditional',true,'OGUC 5.1.6 final'],
];
// Additive, immutable retail profiles. The research JSON is a reference, not a runtime rule engine.
const RETAIL_TEMPLATES={
 "cl_retail_scope_contract": {
  "label": "Retail · alcance contractual (declarado)",
  "scope": "Inventario inicial y paquetes internos; no certifica obligación jurídica. Mandante/profesional confirma encargo, local, fase y fuentes. Confirmación profesional declarada, sin certificación legal. Fuentes consultadas 29-12-2026. Especialidades/mandante: agregar requisitos propios.",
  "requiresRouteConfirmation": true,
  "sources": [
   [
    "OGUC DS47, texto consultado 29-12-2026",
    "https://www.bcn.cl/leychile/navegar?idNorma=8201"
   ],
   [
    "MINVU DDU474 (2022)",
    "https://www.minvu.gob.cl/wp-content/uploads/2019/06/DDU-474.pdf"
   ],
   [
    "MINVU 1-1.2 §§1–8.1",
    "https://www.minvu.gob.cl/wp-content/uploads/2019/07/1-1.2.-Solicitud-Obra-Menor-Modificacion-edificaciones-existentes-que-no-alteren-su-estructura.pdf"
   ]
  ],
  "rows": [
   [
    "rt_scope",
    "scope",
    "coordination",
    "Alcance, predio y actividad",
    "Brief/TDR, dirección/rol/local, actividad anterior y propuesta, superficie y ocupación declaradas, responsabilidad local vs edificio.",
    "base",
    true,
    "OGUC DS47, texto consultado 29-12-2026 · MINVU DDU474 (2022)"
   ],
   [
    "rt_base",
    "scope",
    "architecture",
    "Permiso, recepción y planos existentes",
    "Copia permiso/recepción original y modificaciones aplicables, plano base y uso/destino aprobado; si no existe, documentar revisión específica.",
    "base",
    true,
    "MINVU 1-1.2 §§1–8.1 · MINVU DDU474 (2022)"
   ],
   [
    "rt_route",
    "scope",
    "authority",
    "Determinación profesional de ruta",
    "Informe fechado que confirma estructura, incremento/disminución de ocupación, superficie, destino/actividad, patrimonio y trámite; no cálculo automático.",
    "base",
    true,
    "OGUC DS47, texto consultado 29-12-2026 · MINVU DDU474 (2022)"
   ],
   [
    "rt_owner",
    "scope",
    "administrative",
    "Autorización propietario / partes comunes",
    "Mandato, documentación copropiedad o acuerdo asamblea cuando corresponda; manual de habilitación y permiso mandante separados. Aplicabilidad: Arrendatario, condominio, partes comunes, reglamento o contrato aplicable.",
    "conditional",
    true,
    "MINVU DDU474 (2022)"
   ],
   [
    "rt_landlord",
    "scope",
    "authority",
    "Manual de habilitación y aprobación mandante",
    "Manual versionado, alcance puntos conexión, restricciones obra/horario, firma o aprobación interna. Aplicabilidad: Mandante o centro comercial lo requiere.",
    "conditional",
    true,
    "MINVU DDU474 (2022)"
   ],
   [
    "rt_arch",
    "design",
    "architecture",
    "Arquitectura existente/propuesta",
    "Planos y detalles, EETT y coordinación con instalaciones según contrato.",
    "base",
    true,
    "MINVU 1-1.2 §§1–8.1 · MINVU DDU474 (2022)"
   ],
   [
    "rt_register",
    "issue",
    "coordination",
    "Registro de láminas, EETT y cuadros",
    "Identificadores, revisión, responsable, fuentes y estado interno; evidencia hash.",
    "base",
    true,
    "MINVU 1-1.2 §§1–8.1 · MINVU DDU474 (2022)"
   ],
   [
    "rt_interfaces",
    "issue",
    "coordination",
    "Coordinación de cambios aprobados",
    "Dependencias explícitas local/edificio, planos/EETT/BOQ/equipos, responsable y verificación de copias.",
    "base",
    true,
    "MINVU 1-1.2 §§1–8.1 · MINVU DDU474 (2022)"
   ],
   [
    "rt_boq",
    "issue",
    "costs",
    "Presupuesto y cantidades",
    "Presupuesto contractual y partidas/cubicaciones identificadas; separar presupuesto simplificado exigido por OM. Aplicabilidad: TDR solicita presupuesto detallado/BOQ.",
    "conditional",
    true,
    "MINVU 1-1.2 §§1–8.1 · MINVU DDU474 (2022)"
   ],
   [
    "rt_handover",
    "issue",
    "coordination",
    "Paquete de cierre y constancias",
    "Archivos vigentes, registros, revisión profesional y constancias externas separadas; acta de mandante si exige.",
    "base",
    true,
    "MINVU 1-1.2 §§1–8.1 · MINVU DDU474 (2022)"
   ]
  ]
 },
 "cl_retail_exempt_5121": {
  "label": "Chile · habilitación comercial exenta 5.1.2(1) (orientativo)",
  "scope": "Art5.1.2(1), exclusivamente obras no estructurales en edificación existente no vivienda, sin aumento superficie, variación ocupación, cambio destino ni modificación destino/actividad. Profesional confirma todos los supuestos; no confundir mantención u otra exención con este numeral. Confirmar definición OGUC1.1.2 de edificación existente (permiso y recepción definitiva o anterior a Ley4563). Confirmación profesional declarada, sin certificación legal. Fuentes consultadas 29-12-2026. Especialidades/mandante: agregar requisitos propios.",
  "requiresRouteConfirmation": true,
  "sources": [
   [
    "OGUC DS47, texto consultado 29-12-2026",
    "https://www.bcn.cl/leychile/navegar?idNorma=8201"
   ],
   [
    "MINVU DDU474 (2022)",
    "https://www.minvu.gob.cl/wp-content/uploads/2019/06/DDU-474.pdf"
   ]
  ],
  "rows": [
   [
    "ex_plans",
    "issue",
    "architecture",
    "Planos del proyecto",
    "Proyecto final suscrito por propietario y arquitecto.",
    "base",
    true,
    "OGUC DS47, texto consultado 29-12-2026 · MINVU DDU474 (2022)"
   ],
   [
    "ex_specs",
    "issue",
    "architecture",
    "Especificaciones técnicas",
    "EETT correspondientes a los planos finales, suscritas.",
    "base",
    true,
    "OGUC DS47, texto consultado 29-12-2026 · MINVU DDU474 (2022)"
   ],
   [
    "ex_install",
    "issue",
    "coordination",
    "Planos y constancias de instalaciones",
    "Planos de instalaciones incorporadas/modificadas y certificados de autoridad aplicables; vincular overlay sectorial. Aplicabilidad: Instalaciones incorporadas o modificadas; certificados cuando procedan.",
    "conditional",
    true,
    "OGUC DS47, texto consultado 29-12-2026 · MINVU DDU474 (2022)"
   ],
   [
    "ex_arch_report",
    "issue",
    "architecture",
    "Informe del arquitecto",
    "Normas aplicables identificadas, declaración de no afectar estructura y conformidad de obras ejecutadas con proyecto; firma profesional.",
    "base",
    true,
    "OGUC DS47, texto consultado 29-12-2026 · MINVU DDU474 (2022)"
   ],
   [
    "ex_patent",
    "issue",
    "administrative",
    "Patente profesional vigente del arquitecto",
    "Comprobante de pago vigente, copia.",
    "base",
    true,
    "OGUC DS47, texto consultado 29-12-2026 · MINVU DDU474 (2022)"
   ],
   [
    "ex_mandate",
    "issue",
    "administrative",
    "Mandato del propietario",
    "Facultad para ejecutar obras y presentar expediente. Aplicabilidad: Arrendatario presenta expediente (DDU474 §8d).",
    "conditional",
    true,
    "OGUC DS47, texto consultado 29-12-2026 · MINVU DDU474 (2022)"
   ],
   [
    "ex_heritage",
    "issue",
    "authority",
    "Autorizaciones patrimoniales",
    "Resolución de organismo competente y su alcance. Aplicabilidad: Inmueble o zona protegida que exige autorización.",
    "conditional",
    true,
    "OGUC DS47, texto consultado 29-12-2026 · MINVU DDU474 (2022)"
   ],
   [
    "ex_condo",
    "issue",
    "authority",
    "Acuerdo copropiedad",
    "Acuerdo de asamblea/documento aplicable al recinto/local con copropiedad, confirmado según Ley21.442. Aplicabilidad: Unidad de condominio según DDU474; confirmar alcance.",
    "conditional",
    true,
    "OGUC DS47, texto consultado 29-12-2026 · MINVU DDU474 (2022)"
   ],
   [
    "ex_archive",
    "submission",
    "authority",
    "Expediente final presentado y constancia de archivo",
    "Expediente final firmado y constancia/timbre archivado si disponible; si rechazado, conservar motivo y nueva presentación. Archivo no es recepción definitiva ni certificación universal.",
    "base",
    true,
    "OGUC DS47, texto consultado 29-12-2026 · MINVU DDU474 (2022)"
   ]
  ]
 },
 "cl_retail_obra_menor_5141b": {
  "label": "Chile · obra menor 1B (orientativo)",
  "scope": "OGUC5.1.4(1)(B), permiso 1-1.2. No estructural con modificación de ocupación/destino/actividad cuando profesional determina trámite. Profesional/DOM confirma 1B; no tratar ampliación 1A, declaración jurada de ampliación ni alteración estructural como 1B. Confirmación profesional declarada, sin certificación legal. Fuentes consultadas 29-12-2026. Especialidades/mandante: agregar requisitos propios.",
  "requiresRouteConfirmation": true,
  "sources": [
   [
    "MINVU 1-1.2 §§1–8.1",
    "https://www.minvu.gob.cl/wp-content/uploads/2019/07/1-1.2.-Solicitud-Obra-Menor-Modificacion-edificaciones-existentes-que-no-alteren-su-estructura.pdf"
   ],
   [
    "OGUC DS47, texto consultado 29-12-2026",
    "https://www.bcn.cl/leychile/navegar?idNorma=8201"
   ],
   [
    "MINVU Grupo 1",
    "https://www.minvu.gob.cl/elementos-tecnicos/formularios/formularios-de-permisos-de-obra-menor/"
   ]
  ],
  "rows": [
   [
    "om_form",
    "submission",
    "administrative",
    "Solicitud 1-1.2 y titular/profesionales",
    "Formulario §§1–6, dominio/representación, firmas y patentes profesionales, descripción, ocupación y superficies declaradas.",
    "base",
    true,
    "MINVU 1-1.2 §§1–8.1 · OGUC DS47, texto consultado 29-12-2026"
   ],
   [
    "om_prev",
    "submission",
    "architecture",
    "Permiso y recepción anteriores",
    "Referencias originales y posteriores, total/parcial según §7.",
    "base",
    true,
    "MINVU 1-1.2 §§1–8.1 · OGUC DS47, texto consultado 29-12-2026"
   ],
   [
    "om_cip",
    "submission",
    "urbanism",
    "CIP vigente",
    "Copia del certificado para el predio según §8.",
    "base",
    true,
    "MINVU 1-1.2 §§1–8.1 · OGUC DS47, texto consultado 29-12-2026"
   ],
   [
    "om_declaration",
    "design",
    "architecture",
    "Declaración de profesional competente",
    "Normativa aplicable y declaración de cumplimiento, descripción, EETT asociadas y presupuesto §8.",
    "base",
    true,
    "MINVU 1-1.2 §§1–8.1 · OGUC DS47, texto consultado 29-12-2026"
   ],
   [
    "om_drawings",
    "design",
    "architecture",
    "Croquis a escala y planimetría",
    "Ubicación en edificio, planimetría suficiente según numeral 1B y formulario.",
    "base",
    true,
    "MINVU 1-1.2 §§1–8.1 · OGUC DS47, texto consultado 29-12-2026"
   ],
   [
    "om_reviewer",
    "submission",
    "coordination",
    "Revisor independiente / ITO",
    "Informe favorable, inscripciones y datos cuando procedan; ITO puede individualizarse antes del inicio según formulario. Aplicabilidad: Confirmar uso público, obligación del revisor/ITO y alcance.",
    "conditional",
    true,
    "MINVU 1-1.2 §§1–8.1 · OGUC DS47, texto consultado 29-12-2026"
   ],
   [
    "om_mobility",
    "submission",
    "mobility",
    "Movilidad, cesión/aporte",
    "Antecedente SEIM/IMIV, densificación, avalúo/cesión/aporte y resolución según supuesto. Aplicabilidad: Cuando proceda por ocupación/densificación; no cálculo automático.",
    "conditional",
    true,
    "MINVU 1-1.2 §§1–8.1 · OGUC DS47, texto consultado 29-12-2026"
   ],
   [
    "om_studies",
    "submission",
    "other",
    "Estudios específicos",
    "Carga combustible, seguridad, evacuación, riesgos, telecomunicaciones, SEREMI/otros según §8.1. Aplicabilidad: Aplicabilidad confirmada por profesional; no imponer todos.",
    "conditional",
    true,
    "MINVU 1-1.2 §§1–8.1 · OGUC DS47, texto consultado 29-12-2026"
   ],
   [
    "om_copies",
    "submission",
    "administrative",
    "Copias y derechos",
    "Confirmar modalidad actual DOM y pago/copia adicional previo otorgamiento. Aplicabilidad: Según modalidad, derechos y acto.",
    "conditional",
    true,
    "MINVU 1-1.2 §§1–8.1 · OGUC DS47, texto consultado 29-12-2026"
   ],
   [
    "om_permit",
    "pre_grant",
    "authority",
    "Permiso obra menor otorgado",
    "Resolución/formulario DOM 1-2.2, alcance/revisión y fecha, no confundir ingreso con otorgamiento.",
    "base",
    true,
    "MINVU Grupo 1 · OGUC DS47, texto consultado 29-12-2026"
   ]
  ]
 },
 "cl_retail_housing_change_destination": {
  "label": "Chile · vivienda a otro destino (orientativo)",
  "scope": "Autorización art5.1.4(4) y LGUC145 para vivienda a otro destino; art4.2.2 cuando proceda. Profesional confirma destino original vivienda, destino propuesto y eventuales obras. Confirmar formulario/canal DOM; no se verificó un único formulario nacional autónomo en índice consultado. Confirmación profesional declarada, sin certificación legal. Fuentes consultadas 29-12-2026. Especialidades/mandante: agregar requisitos propios.",
  "requiresRouteConfirmation": true,
  "sources": [
   [
    "OGUC DS47, texto consultado 29-12-2026",
    "https://www.bcn.cl/leychile/navegar?idNorma=8201"
   ],
   [
    "MINVU DDU474 (2022)",
    "https://www.minvu.gob.cl/wp-content/uploads/2019/06/DDU-474.pdf"
   ],
   [
    "DOM Providencia 15-12-2026",
    "https://transparencia.providencia.cl/Carpeta/VerTabla/24189/4"
   ]
  ],
  "rows": [
   [
    "cd_application",
    "submission",
    "administrative",
    "Solicitud cambio destino y dominio",
    "Solicitud propietario, destino pedido y parte o totalidad del inmueble, declaración de dominio.",
    "base",
    true,
    "OGUC DS47, texto consultado 29-12-2026 · MINVU DDU474 (2022) · DOM Providencia 15-12-2026"
   ],
   [
    "cd_cip",
    "submission",
    "urbanism",
    "CIP y uso de suelo",
    "CIP y antecedente de concordancia del nuevo destino con IPT, profesional/DOM.",
    "base",
    true,
    "OGUC DS47, texto consultado 29-12-2026 · MINVU DDU474 (2022) · DOM Providencia 15-12-2026"
   ],
   [
    "cd_prior",
    "submission",
    "architecture",
    "Antecedentes permiso, recepción y uso anterior",
    "Referencias de inmueble y recinto; alcance del nuevo destino.",
    "base",
    true,
    "OGUC DS47, texto consultado 29-12-2026 · MINVU DDU474 (2022) · DOM Providencia 15-12-2026"
   ],
   [
    "cd_safety",
    "submission",
    "architecture",
    "Antecedentes de nuevo uso",
    "Documentos profesionales de accesibilidad, seguridad, incendio y otros aplicables; no cálculo automático.",
    "base",
    true,
    "OGUC DS47, texto consultado 29-12-2026 · MINVU DDU474 (2022) · DOM Providencia 15-12-2026"
   ],
   [
    "cd_works",
    "submission",
    "coordination",
    "Permiso adicional si se requiere obra",
    "Activar OM 1B si procede u otro permiso de alteración/ampliación; expediente coordinado. Aplicabilidad: Se necesitan obras de alteración/ampliación u otro trámite.",
    "conditional",
    true,
    "OGUC DS47, texto consultado 29-12-2026 · MINVU DDU474 (2022) · DOM Providencia 15-12-2026"
   ],
   [
    "cd_density",
    "submission",
    "mobility",
    "Aporte espacio público",
    "Materialización o garantía del aporte según art2.2.5 bis B. Aplicabilidad: Cambio genera crecimiento por densificación.",
    "conditional",
    true,
    "OGUC DS47, texto consultado 29-12-2026 · MINVU DDU474 (2022) · DOM Providencia 15-12-2026"
   ],
   [
    "cd_resolution",
    "pre_grant",
    "authority",
    "Autorización municipal de destino",
    "Resolución DOM, destino/parte autorizada y condiciones, fecha.",
    "base",
    true,
    "OGUC DS47, texto consultado 29-12-2026 · DOM Providencia 15-12-2026"
   ],
   [
    "cd_safety_422",
    "submission",
    "fire",
    "Informe seguridad art. 4.2.2",
    "Informe firmado por profesional competente sobre cumplimiento de Capítulo 2 Título 4 respecto del nuevo destino; excepción específica del artículo no exime otras condiciones aplicables. Aplicabilidad: Cambio destino con carga ocupación >=30 personas según art4.2.2; confirmar carga y alcance por profesional.",
    "conditional",
    true,
    "OGUC DS47, texto consultado 29-12-2026 · MINVU DDU474 (2022)"
   ]
  ]
 },
 "cl_retail_recepcion_om_1b": {
  "label": "Chile · recepción obra menor 1B (orientativo)",
  "scope": "Formulario MINVU 1-5.2 después de obra autorizada 1B y terminada; parcial solo si habilitable independientemente. Profesional confirma permiso recibido y régimen de recepción aplicable; distinto del archivo final exento. Confirmación profesional declarada, sin certificación legal. Fuentes consultadas 29-12-2026. Especialidades/mandante: agregar requisitos propios.",
  "requiresRouteConfirmation": true,
  "sources": [
   [
    "MINVU 1-5.2 §§5–9",
    "https://www.minvu.gob.cl/wp-content/uploads/2019/07/1-5.2.-Solicitud-Recepcion-Definitiva-Obra-Menor-Modificacion-edificaciones-existente-que-no-alteren-su-estructura.pdf"
   ],
   [
    "OGUC DS47, texto consultado 29-12-2026",
    "https://www.bcn.cl/leychile/navegar?idNorma=8201"
   ],
   [
    "LGUC DFL458, arts 143–145",
    "https://nuevo.leychile.cl/navegar?idNorma=13560"
   ],
   [
    "MINVU Grupo 1",
    "https://www.minvu.gob.cl/elementos-tecnicos/formularios/formularios-de-permisos-de-obra-menor/"
   ],
   [
    "SEC RIC DS8/2019",
    "https://www.sec.cl/reglamento-de-seguridad-de-las-instalaciones-de-consumo-de-energia-electrica-decreto-08/"
   ]
  ],
  "rows": [
   [
    "rd_form",
    "submission",
    "administrative",
    "Solicitud 1-5.2 y permiso vigente",
    "Formulario propietario/arquitecto, permiso y resoluciones, alcance parcial/total, declaraciones y referencias §5–7.",
    "base",
    true,
    "MINVU 1-5.2 §§5–9 · OGUC DS47, texto consultado 29-12-2026 · LGUC DFL458, arts 143–145"
   ],
   [
    "rd_arch",
    "submission",
    "architecture",
    "Informe arquitecto de ejecución",
    "Informe firmado conformidad con permiso y modificaciones §8.",
    "base",
    true,
    "MINVU 1-5.2 §§5–9 · OGUC DS47, texto consultado 29-12-2026 · LGUC DFL458, arts 143–145"
   ],
   [
    "rd_constructor",
    "submission",
    "coordination",
    "Declaración constructor y libro de obras",
    "Declaración medidas gestión/QC, Libro de Obras; profesional confirma norma y registro aplicable.",
    "base",
    true,
    "MINVU 1-5.2 §§5–9 · OGUC DS47, texto consultado 29-12-2026 · LGUC DFL458, arts 143–145"
   ],
   [
    "rd_reviewers",
    "submission",
    "coordination",
    "Informe Revisor/ITO",
    "Informes e inscripciones vigentes si corresponde, de conformidad a normativa. Aplicabilidad: Revisor/ITO aplicable; revisor independiente obligatorio en recepción de edificios de uso público según OGUC5.2.5.",
    "conditional",
    true,
    "MINVU 1-5.2 §§5–9 · OGUC DS47, texto consultado 29-12-2026 · LGUC DFL458, arts 143–145"
   ],
   [
    "rd_changes",
    "submission",
    "coordination",
    "Planos y documentos actualizados",
    "Cambios declarados; lista reemplazos/adiciones/eliminaciones; resolución según 5.2.8 cuando variación menor y procede. Aplicabilidad: Cambios entre permiso y obra; nunca decidir si son menores por software.",
    "conditional",
    true,
    "MINVU 1-5.2 §§5–9 · OGUC DS47, texto consultado 29-12-2026 · LGUC DFL458, arts 143–145"
   ],
   [
    "rd_professional",
    "submission",
    "administrative",
    "Patentes profesionales",
    "Comprobantes profesionales que aportan informes o nuevos antecedentes.",
    "base",
    true,
    "MINVU 1-5.2 §§5–9 · OGUC DS47, texto consultado 29-12-2026 · LGUC DFL458, arts 143–145"
   ],
   [
    "rd_services",
    "submission",
    "coordination",
    "Certificados instalaciones",
    "Dotación agua/alcantarillado, TE1/SEC, gas, HVAC eléctrico, telecom u otros según proceda; activar overlay. Aplicabilidad: Instalaciones y autoridad aplicables.",
    "conditional",
    true,
    "MINVU 1-5.2 §§5–9 · OGUC DS47, texto consultado 29-12-2026 · LGUC DFL458, arts 143–145"
   ],
   [
    "rd_fire",
    "submission",
    "fire",
    "Plan de evacuación Bomberos",
    "Copia plan/plano ingresado a Cuerpo de Bomberos si aplica LGUC144. Aplicabilidad: Edificación colectiva/equipamiento/actividad productiva con carga ocupación >=100; profesional confirma si alcance local/edificio.",
    "conditional",
    true,
    "MINVU 1-5.2 §§5–9 · OGUC DS47, texto consultado 29-12-2026 · LGUC DFL458, arts 143–145"
   ],
   [
    "rd_other",
    "submission",
    "other",
    "Ensayes, pavimentos, movilidad y derechos",
    "Certificados de ensaye, restitución espacio público, RPI/RIT, aportes/IMIV/IVB/EISTU, derechos cuando corresponda. Aplicabilidad: Según obra, permiso y modalidad concreta.",
    "conditional",
    true,
    "MINVU 1-5.2 §§5–9 · OGUC DS47, texto consultado 29-12-2026 · LGUC DFL458, arts 143–145"
   ],
   [
    "rd_receipt",
    "issue",
    "authority",
    "Recepción definitiva emitida",
    "Certificado DOM 1-6.2, fecha/alcance; no inferir aprobación desde solicitud.",
    "base",
    true,
    "MINVU Grupo 1 · LGUC DFL458, arts 143–145"
   ],
   [
    "rd_gas_hvac",
    "submission",
    "hvac",
    "Gas y climatización eléctrica: declaraciones aplicables",
    "Declaración de instalación interior gas con acuso SEC, y declaración instalador instalaciones eléctricas calefacción/agua caliente/aire acondicionado cuando procede; confirmar modalidad y tipo con especialista. Aplicabilidad: Instalaciones de gas o climatización/calefacción eléctrica incorporadas o modificadas; especialidad confirma trámite.",
    "conditional",
    true,
    "MINVU 1-5.2 §§5–9 · OGUC DS47, texto consultado 29-12-2026 · SEC RIC DS8/2019"
   ]
  ]
 }
};
export const TEMPLATES={
 technical_delivery:{label:'Entrega técnica contractual',scope:'Checklist documental orientativo de diseño multidisciplinario. El contrato/TDR determina mínimos reales; no es un listado normativo.',sources:[['MOP DA · documentación técnica','https://arquitectura.mop.gob.cl/documentacion-tecnica/'],['Ejemplo contractual D05 V5','https://arquitectura.mop.gob.cl/documentaciontecnica/Documents/do5.pdf#page=54']],rows:BASE},
 prospect_feasibility:{label:'Prefactibilidad de prospecto',scope:'Inventario documental de investigación previa al proyecto, no permiso ni diseño. Todos los requisitos empiezan pendientes; el informe Plus experimental sólo aporta supuestos, no verifica un predio, disponibilidad, normativa o inversión. Para ejemplos ficticios no se acredita terreno real.',sources:[],rows:PROSPECT_FEASIBILITY},
 bounded_change:{label:'Cambio documental acotado',scope:'Inventario mínimo para un único cambio o reemisión declarados, no para todo el proyecto ni un trámite. No presupone aprobación, normativa ni aplicabilidad técnica. Registra la decisión y fuentes vigentes; confirma los tres requisitos condicionales o justifica por qué no aplican. La revisión profesional del contenido sigue separada. Agrega requisitos según el encargo.',sources:[],rows:BOUNDED_CHANGE},
 application_dossier:{label:'Expediente de solicitud genérico',scope:'Inventario de preparación de un trámite. Confirma la autoridad, procedimiento y exigencias vigentes; no son requisitos legales universales.',sources:[],rows:APP},
 cl_dom_obra_nueva:{label:'Chile · DOM obra nueva ordinaria (orientativo)',scope:'Plantilla documental de referencia para permiso de obra nueva ordinaria. No cubre declaración jurada, ampliación, alteración, proyecto tipo, regímenes especiales ni recepción; confirmar vigencia, aplicabilidad y firmas con profesional y DOM. Los condicionales quedan pendientes hasta una decisión explícita.',sources:[['OGUC DS47 · art. 5.1.6 y 5.1.7','https://nuevo.leychile.cl/navegar?idNorma=8201'],['MINVU · formulario 2-3.1','https://www.minvu.gob.cl/wp-content/uploads/2019/07/FORMULARIO-2-3.1.f.pdf']],rows:CL},
 ...RETAIL_TEMPLATES,
};
export const MAX_ITEMS=200,MAX_HISTORY=5000,MAX_EVIDENCE=20,MAX_FILE=50*1024*1024,MAX_IMPORT=8*1024*1024;
const TEXT=(v,max=250,empty=false)=>typeof v==='string'&&v.length<=max&&(empty||v.trim().length>0)&&v===v.trim()&&!/[\p{Cc}\p{Cf}\p{Cs}\u2028\u2029]/u.test(v);
const RESERVED=new Set(['__proto__','prototype','constructor']);
const ID=v=>typeof v==='string'&&/^[a-zA-Z0-9_-]{1,80}$/.test(v)&&!RESERVED.has(v.toLowerCase());
export const validDate=v=>v===''||(typeof v==='string'&&/^\d{4}-\d{2}-\d{2}$/.test(v)&&Number.isFinite(Date.parse(v+'T00:00:00Z'))&&new Date(v+'T00:00:00Z').toISOString().slice(0,10)===v);
const HASH=v=>typeof v==='string'&&/^[a-f0-9]{64}$/.test(v);
const own=(o,k)=>Object.prototype.hasOwnProperty.call(o,k);
const keys=(o,expected)=>o!==null&&typeof o==='object'&&!Array.isArray(o)&&Object.keys(o).length===expected.length&&expected.every(k=>own(o,k));
const timestamp=v=>typeof v==='string'&&/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{3}Z$/.test(v)&&Number.isFinite(Date.parse(v))&&new Date(v).toISOString()===v;
const now=()=>new Date().toISOString();
const requireValue=(condition,message)=>{if(!condition)throw new Error(message);};
const validActor=a=>TEXT(a,120);
export const requiresRouteConfirmation=template=>own(TEMPLATES,template)&&TEMPLATES[template].requiresRouteConfirmation===true;
const safeRouteText=(v,max)=>TEXT(v,max)&&!/data:[^\s,]{0,200},/i.test(v)&&!/[A-Za-z0-9+/_=-]{256,}/.test(v);
const validRouteActor=v=>safeRouteText(v,120)&&v!=='Usuario local (no autenticado)';
const validRouteConfirmation=v=>keys(v,['confirmed','professional','reference'])&&v.confirmed===true&&safeRouteText(v.professional,120)&&safeRouteText(v.reference,1000);
const actorOrLocal=a=>validActor(a)?a:'Usuario local (no autenticado)';
const sorted=a=>[...a].sort();
const equal=(a,b)=>canonical(a)===canonical(b);
export function currentEvidence(item){return item.evidence.filter(e=>e.revision===item.revision);}
const hashes=item=>sorted(currentEvidence(item).map(e=>e.sha256));
const initialStatus=item=>currentEvidence(item).length?'received':'missing';
const resetStatus=(item,status=initialStatus(item))=>({...item,status,review:null,submission:null,na:null});
const evidenceKeys=['name','sha256','bytes','mime','revision','at'];
function validateEvidence(e){
 requireValue(keys(e,evidenceKeys)&&TEXT(e.name,255)&&HASH(e.sha256)&&e.sha256!=='e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855'&&Number.isSafeInteger(e.bytes)&&e.bytes>0&&e.bytes<=MAX_FILE&&TEXT(e.mime,150,true)&&TEXT(e.revision,80)&&timestamp(e.at),'Evidencia no válida.');
}
const itemKeys=['id','title','description','phase','discipline','required','applicability','applicabilityDecision','sourceRef','custom','owner','role','revision','dueDate','status','evidence','review','submission','na','archived'];
function validateDecision(d,item,kind){
 const field=kind==='submission'?'reference':'note';
 requireValue(keys(d,['actor','at',field,'revision','hashes'])&&validActor(d.actor)&&timestamp(d.at)&&TEXT(d[field],1000)&&d.revision===item.revision&&Array.isArray(d.hashes)&&equal(d.hashes,hashes(item))&&d.hashes.length>0,'Decisión no está vinculada a la evidencia y revisión actual.');
}
function validateItem(item){
 requireValue(keys(item,itemKeys)&&ID(item.id)&&TEXT(item.title,180)&&TEXT(item.description,1000,true)&&own(PHASES,item.phase)&&own(DISCIPLINES,item.discipline)&&typeof item.required==='boolean'&&['base','conditional','custom'].includes(item.applicability)&&TEXT(item.sourceRef,250,true)&&typeof item.custom==='boolean'&&TEXT(item.owner,120,true)&&TEXT(item.role,120,true)&&TEXT(item.revision,80,true)&&validDate(item.dueDate)&&own(STATUS,item.status)&&Array.isArray(item.evidence)&&item.evidence.length<=MAX_EVIDENCE,'Ítem de dossier inválido.');
 item.evidence.forEach(validateEvidence);
 requireValue(new Set(item.evidence.map(e=>e.revision+'|'+e.sha256)).size===item.evidence.length,'Evidencias duplicadas.');
 const current=currentEvidence(item);
 if(item.applicabilityDecision!==null)requireValue(item.applicability==='conditional'&&item.status!=='not_applicable'&&keys(item.applicabilityDecision,['actor','at','reason'])&&validActor(item.applicabilityDecision.actor)&&timestamp(item.applicabilityDecision.at)&&TEXT(item.applicabilityDecision.reason,1000),'Decisión de aplicabilidad inválida.');
 if(item.applicability==='conditional'&&['reviewed','submitted'].includes(item.status))requireValue(item.applicabilityDecision!==null,'Confirma la aplicabilidad condicional antes de revisar.');

 if(['received','reviewed','submitted'].includes(item.status))requireValue(current.length>0,'Estado recibido/revisado/presentado sin evidencia actual.');
 if(['reviewed','submitted'].includes(item.status)){requireValue(TEXT(item.owner,120),'La revisión requiere responsable.');validateDecision(item.review,item,'review');}else requireValue(item.review===null,'Revisión incompatible con estado.');
 if(item.status==='submitted')validateDecision(item.submission,item,'submission');else requireValue(item.submission===null,'Presentación incompatible con estado.');
 if(item.status==='not_applicable')requireValue(keys(item.na,['actor','at','reason'])&&validActor(item.na.actor)&&timestamp(item.na.at)&&TEXT(item.na.reason,1000),'No aplica exige justificación.');else requireValue(item.na===null,'Justificación N/A incompatible.');
 if(item.archived!==null)requireValue(item.custom&&keys(item.archived,['actor','at','reason'])&&validActor(item.archived.actor)&&timestamp(item.archived.at)&&TEXT(item.archived.reason,1000),'Archivo de ítem inválido.');
}
const eventTypes=['created','project_edited','project_archived','project_restored','item_added','item_edited','discipline_added','evidence_attached','status_changed','item_archived'];
function validateDossierShape(d){
 requireValue(keys(d,['project','activeDisciplines','items','history'])&&keys(d.project,['id','name','code','owner','template','dueDate','createdAt','updatedAt','archivedAt'])&&ID(d.project.id)&&TEXT(d.project.name,120)&&TEXT(d.project.code,80,true)&&TEXT(d.project.owner,120,true)&&validDate(d.project.dueDate)&&own(TEMPLATES,d.project.template)&&timestamp(d.project.createdAt)&&timestamp(d.project.updatedAt)&&(d.project.archivedAt===null||timestamp(d.project.archivedAt)),'Proyecto o plantilla inválidos.');
 requireValue(Array.isArray(d.activeDisciplines)&&d.activeDisciplines.every(x=>own(DISCIPLINES,x))&&new Set(d.activeDisciplines).size===d.activeDisciplines.length,'Especialidades inválidas.');
 requireValue(Array.isArray(d.items)&&d.items.length>0&&d.items.length<=MAX_ITEMS,'Cantidad de ítems inválida.');
 d.items.forEach(validateItem);const ids=new Set(d.items.map(i=>i.id));requireValue(ids.size===d.items.length,'Identificadores de requisitos repetidos.');
 requireValue(Array.isArray(d.history)&&d.history.length>0&&d.history.length<=MAX_HISTORY,'Historial inválido.');
 d.history.forEach((e,i)=>requireValue(keys(e,['seq','at','actor','type','itemId','details'])&&e.seq===i+1&&timestamp(e.at)&&validActor(e.actor)&&eventTypes.includes(e.type)&&(e.itemId===null||ids.has(e.itemId))&&keys(e.details,['summary','data'])&&TEXT(e.details.summary,1000)&&e.details.data!==null&&typeof e.details.data==='object'&&!Array.isArray(e.details.data)&&canonical(e.details.data).length<=20000,'Evento de historial inválido.'));
}
export function validateDossier(d){
 validateDossierShape(d);
 replayHistory(d);
 return d;
}
// Historical state is rebuilt by the same verified v1 replay as the current
// dossier. The full source is validated, not merely the requested prefix.
// Return a detached immutable object, preserving exact original event bytes.
export function dossierAtHistory(d,seq){
 validateDossierShape(d);
 requireValue(Number.isSafeInteger(seq)&&seq>=1&&seq<=d.history.length,'Prefijo de historial documental inválido.');
 return replayHistory(d,seq);
}
function frozenJSON(value){
 const cloned=JSON.parse(JSON.stringify(value));
 function freeze(v){if(v&&typeof v==='object'){Object.values(v).forEach(freeze);Object.freeze(v);}return v;}
 return freeze(cloned);
}
// Rebuild from the template and exact event history. Self-hashes alone do
// not establish authorship, but a hand-edited state must not bypass lifecycle
// invariants or omit baseline requirements without matching explicit events.
function replayHistory(d,captureSeq=null){
 const invalid='Historial no reproduce el estado documental o su plantilla.';
 const first=d.history[0],initial=first.details.data;
 const needsRoute=requiresRouteConfirmation(initial?.template);
 const creationFields=['id','template','name','code','owner','dueDate'];
 requireValue(first.type==='created'&&first.itemId===null&&keys(initial,needsRoute?[...creationFields,'routeConfirmation']:creationFields)
  &&(!needsRoute||(validRouteConfirmation(initial.routeConfirmation)&&validRouteActor(first.actor)))
  &&ID(initial.id)&&own(TEMPLATES,initial.template)&&TEXT(initial.name,120)&&TEXT(initial.code,80,true)&&TEXT(initial.owner,120,true)&&validDate(initial.dueDate),invalid);
 const items=TEMPLATES[initial.template].rows.map(r=>rowItem(r));
 const projectSeed=Object.fromEntries(creationFields.map(k=>[k,initial[k]]));
 let state={project:{...projectSeed,createdAt:first.at,updatedAt:first.at,archivedAt:null},
  activeDisciplines:[...new Set(items.map(i=>i.discipline))],items};
 let captured=captureSeq===1?frozenJSON({...state,history:d.history.slice(0,1)}):null;
 const projectFields=p=>({name:p.name,code:p.code,owner:p.owner,dueDate:p.dueDate});
 const validProjectFields=p=>keys(p,['name','code','owner','dueDate'])&&TEXT(p.name,120)&&TEXT(p.code,80,true)&&TEXT(p.owner,120,true)&&validDate(p.dueDate);
 for(const e of d.history.slice(1)){
  const x=e.details.data,reason=e.details.summary,actor=e.actor,at=e.at,id=e.itemId;
  requireValue(!state.project.archivedAt||e.type==='project_restored',invalid);
  if(e.type==='project_edited'){
   requireValue(id===null&&keys(x,['before','after'])&&equal(x.before,projectFields(state.project))&&validProjectFields(x.after),invalid);
   state={...state,project:{...state.project,...x.after}};
  }else if(e.type==='project_archived'||e.type==='project_restored'){
   const arch=e.type==='project_archived';
   requireValue(id===null&&keys(x,[])&&Boolean(state.project.archivedAt)!==arch,invalid);
   state={...state,project:{...state.project,archivedAt:arch?at:null}};
  }else if(e.type==='discipline_added'){
   requireValue(id===null&&keys(x,['discipline','items'])&&own(DISCIPLINES,x.discipline)&&!state.activeDisciplines.includes(x.discipline),invalid);
   const generated=disciplineItems(x.discipline);
   requireValue(equal(x.items,generated.map(i=>i.id))&&state.items.length+generated.length<=MAX_ITEMS,invalid);
   state={...state,activeDisciplines:[...state.activeDisciplines,x.discipline],items:[...state.items,...generated]};
  }else if(e.type==='item_added'){
   requireValue(id==='custom-'+e.seq+'-'+state.items.length&&state.items.length<MAX_ITEMS&&keys(x,editable),invalid);
   const i={...rowItem([id,x.phase,x.discipline,x.title,x.description,'custom',x.required],true),...x};
   validateItem(i);
   state={...state,activeDisciplines:[...new Set([...state.activeDisciplines,i.discipline])],items:[...state.items,i]};
  }else{
   const i=state.items.find(v=>v.id===id);
   requireValue(i&&!i.archived,invalid);
   let updated;
   if(e.type==='item_edited'){
    requireValue(keys(x,['before','after','priorStatus'])&&equal(x.before,fields(i))&&keys(x.after,editable)&&x.priorStatus===i.status&&!equal(x.after,x.before),invalid);
    updated=resetStatus({...i,...x.after,applicabilityDecision:null});
   }else if(e.type==='evidence_attached'){
    requireValue(keys(x,['evidence','priorStatus'])&&x.priorStatus===i.status,invalid);
    validateEvidence(x.evidence);
    requireValue(i.status!=='not_applicable'&&i.revision===x.evidence.revision&&i.evidence.length<MAX_EVIDENCE&&!i.evidence.some(v=>v.revision===x.evidence.revision&&v.sha256===x.evidence.sha256),invalid);
    updated=resetStatus({...i,evidence:[...i.evidence,x.evidence]},'received');
   }else if(e.type==='status_changed'){
    requireValue(keys(x,['action','from','to','revision','evidenceHashes'])&&x.from===i.status&&x.revision===i.revision&&equal(x.evidenceHashes,hashes(i)),invalid);
    updated=transitionItem(i,x.action,actor,reason,at);
    requireValue(updated.status===x.to,invalid);
   }else if(e.type==='item_archived'){
    requireValue(i.custom&&keys(x,['title','status'])&&x.title===i.title&&x.status===i.status,invalid);
    updated={...i,archived:{actor,at,reason}};
   }else throw new Error(invalid);
   validateItem(updated);
   state=replace(state,updated);
  }
  state.project={...state.project,updatedAt:at};
  if(e.seq===captureSeq)captured=frozenJSON({...state,history:d.history.slice(0,captureSeq)});
 }
 requireValue(equal(state.project,d.project)&&equal(state.activeDisciplines,d.activeDisciplines)&&equal(state.items,d.items),invalid);
 return captured;
}
function event(d,type,itemId,summary,data,actor,at=now()){
 requireValue(d.history.length<MAX_HISTORY,'Historial lleno; exporta y crea una nueva versión del expediente.');
 return {...d,project:{...d.project,updatedAt:at},history:[...d.history,{seq:d.history.length+1,at,actor:actorOrLocal(actor),type,itemId,details:{summary,data}}]};
}
function rowItem(row,custom=false){
 const [id,phase,discipline,title,description,applicability,required,sourceRef='']=row;
 return {id,title,description,phase,discipline,required,applicability,applicabilityDecision:null,sourceRef,custom,owner:'',role:'',revision:'',dueDate:'',status:'missing',evidence:[],review:null,submission:null,na:null,archived:null};
}
export function createDossier({template='technical_delivery',name='Proyecto sin nombre',code='',owner='',dueDate='',routeConfirmation,id=globalThis.crypto?.randomUUID?.()||('project-'+Date.now()+'-'+Math.random().toString(36).slice(2,10))}={},actor=''){
 requireValue(own(TEMPLATES,template)&&ID(id)&&TEXT(name,120)&&TEXT(code,80,true)&&TEXT(owner,120,true)&&validDate(dueDate),'Plantilla o nombre de proyecto inválido.');
 const needsRoute=requiresRouteConfirmation(template);
 requireValue(needsRoute?(validRouteConfirmation(routeConfirmation)&&validRouteActor(actor)):routeConfirmation===undefined,'Confirma el alcance o la ruta con profesional identificado, referencia y nombre declarado.');
 const at=now(),items=TEMPLATES[template].rows.map(r=>rowItem(r));
 const createdData={id,template,name,code,owner,dueDate,...(needsRoute?{routeConfirmation:{...routeConfirmation}}:{})};
 return validateDossier(event({project:{id,name,code,owner,template,dueDate,createdAt:at,updatedAt:at,archivedAt:null},activeDisciplines:[...new Set(items.map(i=>i.discipline))],items,history:[]},'created',null,needsRoute?'Expediente creado con alcance/ruta profesional declarada':'Expediente creado desde plantilla',createdData,actor,at));
}
export function editProject(d,{name,code,owner,dueDate},actor,reason){
 requireValue(!d.project.archivedAt&&TEXT(name,120)&&TEXT(code,80,true)&&TEXT(owner,120,true)&&validDate(dueDate)&&TEXT(reason,1000),'Indica nombre, datos válidos y razón del cambio.');
 return validateDossier(event({...d,project:{...d.project,name,code,owner,dueDate}},'project_edited',null,reason,{before:{name:d.project.name,code:d.project.code,owner:d.project.owner,dueDate:d.project.dueDate},after:{name,code,owner,dueDate}},actor));
}
export function setProjectArchived(d,archived,actor,reason){
 requireValue(typeof archived==='boolean'&&validActor(actor)&&TEXT(reason,1000)&&Boolean(d.project.archivedAt)!==archived,'Indica responsable, razón y estado de archivo válido.');
 const at=now();return validateDossier(event({...d,project:{...d.project,archivedAt:archived?at:null}},archived?'project_archived':'project_restored',null,reason,{},actor,at));
}
export const editable=['title','description','phase','discipline','required','owner','role','revision','dueDate'];
function fields(item){return Object.fromEntries(editable.map(k=>[k,item[k]]));}
function get(d,id){requireValue(!d.project.archivedAt,'Proyecto archivado: restaura antes de editar.');const i=d.items.find(x=>x.id===id);requireValue(i&&!i.archived,'Ítem inexistente o archivado.');return i;}
function replace(d,item){return {...d,activeDisciplines:[...new Set([...d.activeDisciplines,item.discipline])],items:d.items.map(i=>i.id===item.id?item:i)};}
export function addItem(d,values,actor){
 requireValue(!d.project.archivedAt&&d.items.length<MAX_ITEMS&&keys(values,editable),'Cantidad o campos de ítem inválidos.');
 const id='custom-'+(d.history.length+1)+'-'+d.items.length;
 let i=rowItem([id,values.phase,values.discipline,values.title,values.description,'custom',values.required],true);i={...i,...values};
 const next={...d,activeDisciplines:[...new Set([...d.activeDisciplines,i.discipline])],items:[...d.items,i]};
 return validateDossier(event(next,'item_added',id,'Requisito personalizado agregado',fields(i),actor));
}
export function editItem(d,id,values,actor,reason){
 requireValue(keys(values,editable)&&TEXT(reason,1000),'Completa los campos y justifica la edición.');
 const i=get(d,id);if(equal(fields(i),values))return d;
 const updated=resetStatus({...i,...values,applicabilityDecision:null});
 return validateDossier(event(replace(d,updated),'item_edited',id,reason,{before:fields(i),after:fields(updated),priorStatus:i.status},actor));
}
function disciplineItems(discipline){
 const label=DISCIPLINES[discipline],rows=[
  ['plans','Planos y detalles','Planos/esquemas/detalles de especialidad según alcance.'],
  ['specs','Especificaciones técnicas','EETT e identificación de materiales/equipos aplicables.'],
  ['basis','Memoria y criterios de diseño','Memoria y cálculos cuando corresponda; revisión por profesional competente.'],
  ['equipment','Cuadro de equipos / materiales','Cuadros, fichas y datos de productos requeridos por el alcance.'],
 ];
 return rows.map(([id,title,desc])=>rowItem([discipline+'-'+id,'design',discipline,label+' · '+title,desc,'conditional',true]));
 }
export function addDiscipline(d,discipline,actor){
 requireValue(!d.project.archivedAt&&own(DISCIPLINES,discipline)&&!d.activeDisciplines.includes(discipline),'Especialidad no válida o ya incluida.');
 const items=disciplineItems(discipline);
 requireValue(d.items.length+items.length<=MAX_ITEMS,'Máximo de requisitos alcanzado.');
 return validateDossier(event({...d,activeDisciplines:[...d.activeDisciplines,discipline],items:[...d.items,...items]},'discipline_added',null,'Especialidad añadida por alcance declarado',{discipline,items:items.map(i=>i.id)},actor));
}
export function archiveItem(d,id,actor,reason){
 requireValue(validActor(actor)&&TEXT(reason,1000),'Identifica responsable y razón de archivo.');
 const i=get(d,id);requireValue(i.custom,'Para un requisito de plantilla usa No aplica con justificación o edita su obligatoriedad.');
 const at=now();return validateDossier(event(replace(d,{...i,archived:{actor,at,reason}}),'item_archived',id,reason,{title:i.title,status:i.status},actor,at));
}
export async function sha256Bytes(bytes){
 requireValue(globalThis.crypto?.subtle,'La verificación SHA-256 requiere un contexto seguro (HTTPS o localhost).');
 const result=await globalThis.crypto.subtle.digest('SHA-256',bytes);
 return Array.from(new Uint8Array(result),b=>b.toString(16).padStart(2,'0')).join('');
}
export function readFile(file,asText=false){
 if(asText&&typeof file.text==='function')return file.text();
 if(!asText&&typeof file.arrayBuffer==='function')return file.arrayBuffer();
 return new Promise((resolve,reject)=>{const reader=new FileReader();reader.onload=()=>resolve(reader.result);reader.onerror=()=>reject(new Error('Archivo no legible.'));asText?reader.readAsText(file):reader.readAsArrayBuffer(file);});
}
export async function evidenceMetadata(file,revision){
 requireValue(file&&Number.isSafeInteger(file.size)&&file.size>0&&file.size<=MAX_FILE&&TEXT(file.name,255)&&TEXT(revision,80),'Define revisión y selecciona archivo de hasta 50 MB.');
 const bytes=await readFile(file);requireValue(bytes?.byteLength===file.size,'El tamaño leído no coincide con el archivo.');const sha256=await sha256Bytes(bytes);
 const e={name:file.name,sha256,bytes:file.size,mime:file.type||'',revision,at:now()};validateEvidence(e);return e;
}
export function attachEvidence(d,id,e,actor){
 validateEvidence(e);const i=get(d,id);
 requireValue(i.status!=='not_applicable','Reabre No aplica antes de adjuntar evidencia.');
 requireValue(i.revision===e.revision&&i.evidence.length<MAX_EVIDENCE&&!i.evidence.some(x=>x.revision===e.revision&&x.sha256===e.sha256),'Revisión cambió, evidencia repetida o límite alcanzado.');
 const updated=resetStatus({...i,evidence:[...i.evidence,e]},'received');
 return validateDossier(event(replace(d,updated),'evidence_attached',id,'Evidencia recibida (hash de bytes, sin revisión automática)',{evidence:e,priorStatus:i.status},actor));
}
function transitionItem(i,target,actor,reason,at){
 let updated;
 if(target==='applicable'){
  requireValue(i.applicability==='conditional'&&i.applicabilityDecision===null,'Confirma solo la aplicabilidad pendiente de un requisito condicional.');
  updated={...(i.status==='not_applicable'?resetStatus(i):i),applicabilityDecision:{actor,at,reason}};
 }else if(target==='reviewed'){
  requireValue(i.applicability!=='conditional'||i.applicabilityDecision!==null,'Confirma la aplicabilidad condicional antes de revisar.');
  requireValue(['received','review_required'].includes(i.status)&&currentEvidence(i).length>0&&TEXT(i.owner,120)&&TEXT(i.revision,80),'Para revisar, primero adjunta evidencia de la revisión actual y asigna responsable.');
  updated={...resetStatus(i,'reviewed'),review:{actor,at,note:reason,revision:i.revision,hashes:hashes(i)}};
 }else if(target==='submitted'){
  requireValue(i.status==='reviewed','Para marcar presentado, primero registra revisión documental.');
  updated={...i,status:'submitted',submission:{actor,at,reference:reason,revision:i.revision,hashes:hashes(i)}};
 }else if(target==='review_required'){
  requireValue(i.status!=='not_applicable','Reabre No aplica antes de registrar revisión pendiente.');
  updated=resetStatus(i,'review_required');
 }else if(target==='not_applicable')updated={...resetStatus(i,'not_applicable'),applicabilityDecision:null,na:{actor,at,reason}};
 else if(target==='reopen')updated=resetStatus(i);
 else throw new Error('Acción documental no válida.');
 return updated;
}
export function transition(d,id,target,actor,reason){
 requireValue(validActor(actor)&&TEXT(reason,1000),'Indica tu nombre declarado y una nota/justificación.');
 const i=get(d,id),at=now(),updated=transitionItem(i,target,actor,reason,at);
 return validateDossier(event(replace(d,updated),'status_changed',id,reason,{action:target,from:i.status,to:updated.status,revision:i.revision,evidenceHashes:hashes(i)},actor,at));
}
export function stats(items){
 const active=items.filter(i=>!i.archived),required=active.filter(i=>i.required&&i.status!=='not_applicable');
 return {total:active.length,required:required.length,optional:active.filter(i=>!i.required&&i.status!=='not_applicable').length,notApplicable:active.filter(i=>i.status==='not_applicable').length,pendingApplicability:active.filter(i=>i.applicability==='conditional'&&i.applicabilityDecision===null&&i.status!=='not_applicable').length,received:required.filter(i=>currentEvidence(i).length>0).length,
 reviewed:required.filter(i=>['reviewed','submitted'].includes(i.status)).length,submitted:required.filter(i=>i.status==='submitted').length,blocked:required.filter(i=>['missing','review_required'].includes(i.status)||i.applicability==='conditional'&&i.applicabilityDecision===null).length,pendingReview:required.filter(i=>i.status==='received').length,archived:items.length-active.length};
}
export function groupStats(items,field){return Object.entries(field==='phase'?PHASES:DISCIPLINES).map(([id,label])=>({id,label,...stats(items.filter(i=>i[field]===id))})).filter(x=>x.total>0||x.archived>0);}
function canonical(value,depth=0){
 requireValue(depth<=32,'Estructura de expediente demasiado profunda.');
 if(Array.isArray(value))return '['+value.map(v=>canonical(v,depth+1)).join(',')+']';
 if(value!==null&&typeof value==='object'){
  const ks=Object.keys(value).sort();
  requireValue(ks.every(k=>!RESERVED.has(k.toLowerCase())),'Clave de expediente no admitida.');
  return '{'+ks.map(k=>JSON.stringify(k)+':'+canonical(value[k],depth+1)).join(',')+'}';
 }
 requireValue(value===null||typeof value==='boolean'||typeof value==='string'||typeof value==='number'&&Number.isFinite(value),'Valor JSON de expediente no admitido.');
 return JSON.stringify(value);
}
export async function exportEnvelope(d){validateDossier(d);const body={schema:SCHEMA,dossier:d};return {...body,sha256:await sha256Bytes(new TextEncoder().encode(canonical(body)))};}
// JSON.parse silently keeps the last duplicate key. Reject duplicate and
// prototype-sensitive keys before interpreting a portable or local dossier.
function decodeStrict(text){
 const stack=[];
 for(let i=0;i<text.length;i++){
  const c=text[i];
  if(c==='"'){
   const start=i;
   for(i++;i<text.length;i++){
    if(text[i]==='\\'){i++;continue;}
    if(text[i]==='"')break;
   }
   requireValue(i<text.length,'JSON de expediente inválido.');
   const f=stack[stack.length-1];
   if(f?.kind==='object'&&f.key){
    const k=JSON.parse(text.slice(start,i+1));
    requireValue(!f.seen.has(k)&&!RESERVED.has(k.toLowerCase()),'Clave JSON duplicada o no admitida.');
    f.seen.add(k);f.key=false;
   }
  }else if(c==='{'||c==='['){
   requireValue(stack.length<32,'Estructura de expediente demasiado profunda.');
   stack.push(c==='{'?{kind:'object',key:true,seen:new Set()}:{kind:'array'});
  }else if(c==='}'||c===']'){
   requireValue(stack.length>0,'JSON de expediente inválido.');stack.pop();
  }else if(c===','){
   const f=stack[stack.length-1];if(f?.kind==='object')f.key=true;
  }
 }
 requireValue(stack.length===0,'JSON de expediente inválido.');
 return JSON.parse(text);
}
export async function importEnvelope(text){
 requireValue(typeof text==='string'&&text.length<=MAX_IMPORT&&new TextEncoder().encode(text).byteLength<=MAX_IMPORT,'Expediente supera el límite de 8 MB.');
 const value=decodeStrict(text);requireValue(keys(value,['schema','dossier','sha256'])&&value.schema===SCHEMA&&HASH(value.sha256),'Formato de expediente no reconocido.');
 requireValue((await sha256Bytes(new TextEncoder().encode(canonical({schema:value.schema,dossier:value.dossier}))))===value.sha256,'El hash del expediente no coincide.');
 return validateDossier(value.dossier);
}

export const WORKSPACE_SCHEMA='project-workspace/v1';
export const LOCAL_KEY='arquitect-assistant:project-workspace:v1';
export const MAX_PROJECTS=30,MAX_LOCAL=4*1024*1024;
export function emptyWorkspace(){return {schema:WORKSPACE_SCHEMA,projects:[],selectedId:null,updatedAt:now()};}
export function validateWorkspace(w){
 requireValue(keys(w,['schema','projects','selectedId','updatedAt'])&&w.schema===WORKSPACE_SCHEMA&&Array.isArray(w.projects)&&w.projects.length<=MAX_PROJECTS&&timestamp(w.updatedAt),'Cartera local inválida.');
 w.projects.forEach(validateDossier);const ids=new Set(w.projects.map(d=>d.project.id));
 requireValue(ids.size===w.projects.length&&(w.selectedId===null||ids.has(w.selectedId)),'Identificadores de cartera inválidos.');
 return w;
}
export function saveProject(w,d,{select=true,replaceExisting=false}={}){
 validateDossier(d);const prior=w.projects.find(p=>p.project.id===d.project.id),found=!!prior;
 if(prior&&!replaceExisting)requireValue(d.history.length>=prior.history.length&&equal(d.history.slice(0,prior.history.length),prior.history),'El historial local es más reciente o divergente; no se sobrescribe sin confirmación explícita.');
 requireValue(found||w.projects.length<MAX_PROJECTS,'Máximo de 30 proyectos locales.');
 const projects=found?w.projects.map(p=>p.project.id===d.project.id?d:p):[...w.projects,d];
 return validateWorkspace({...w,projects,selectedId:select?d.project.id:w.selectedId,updatedAt:now()});
}
export function selectProject(w,id){requireValue(id===null||w.projects.some(p=>p.project.id===id),'Proyecto no encontrado.');return {...w,selectedId:id,updatedAt:now()};}
export function deleteProject(w,id,typedName){
 const p=w.projects.find(p=>p.project.id===id);requireValue(p&&typedName===p.project.name,'Escribe el nombre exacto del proyecto para eliminarlo.');
 return validateWorkspace({...w,projects:w.projects.filter(p=>p.project.id!==id),selectedId:w.selectedId===id?null:w.selectedId,updatedAt:now()});
}
export function readLocalWorkspace(storage=globalThis.localStorage){
 const raw=storage.getItem(LOCAL_KEY);if(!raw)return emptyWorkspace();
 requireValue(raw.length<=MAX_LOCAL&&new TextEncoder().encode(raw).byteLength<=MAX_LOCAL,'La cartera local excede el límite; importa una copia exportada.');
 return validateWorkspace(decodeStrict(raw));
}
export function writeLocalWorkspace(w,storage=globalThis.localStorage,expectedPrevious){
 validateWorkspace(w);const raw=JSON.stringify(w);requireValue(new TextEncoder().encode(raw).byteLength<=MAX_LOCAL,'Límite de metadatos locales (4 MB). Exporta la cartera antes de continuar.');
 const existing=storage.getItem(LOCAL_KEY);
 if(existing!==null){
  requireValue(expectedPrevious!==undefined&&expectedPrevious!==null,'La cartera local ya existe; recarga antes de guardar.');
  validateWorkspace(expectedPrevious);
  requireValue(existing.length<=MAX_LOCAL&&new TextEncoder().encode(existing).byteLength<=MAX_LOCAL,'Cartera local excede el límite.');
  requireValue(equal(validateWorkspace(decodeStrict(existing)),expectedPrevious),'La cartera local cambió en otra operación/pestaña; recarga antes de guardar.');
 }else if(expectedPrevious!==undefined&&expectedPrevious!==null){
  validateWorkspace(expectedPrevious);
  requireValue(expectedPrevious.projects.length===0&&expectedPrevious.selectedId===null,'La cartera local fue eliminada en otra operación/pestaña; recarga antes de guardar.');
 }
 // Optimistic stale-basis protection for local, single-user use. Without a
 // browser-wide lock, simultaneous writes are not a collaborative database.
 storage.setItem(LOCAL_KEY,raw);
}
export async function exportWorkspace(w){
 validateWorkspace(w);const body={schema:WORKSPACE_SCHEMA,workspace:w};return {...body,sha256:await sha256Bytes(new TextEncoder().encode(canonical(body)))};
}
export async function importWorkspace(text){
 requireValue(typeof text==='string'&&text.length<=MAX_IMPORT&&new TextEncoder().encode(text).byteLength<=MAX_IMPORT,'Cartera supera 8 MB.');
 const value=decodeStrict(text);requireValue(keys(value,['schema','workspace','sha256'])&&value.schema===WORKSPACE_SCHEMA&&HASH(value.sha256),'Formato de cartera no reconocido.');
 requireValue((await sha256Bytes(new TextEncoder().encode(canonical({schema:value.schema,workspace:value.workspace}))))===value.sha256,'Hash de cartera no coincide.');
 return validateWorkspace(value.workspace);
}
