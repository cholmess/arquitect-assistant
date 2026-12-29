# Arquitect Assistant: coordinación de especialidades

## Producto y tesis
Chile primero. El cliente inicial es el coordinador de proyectos de una oficina de arquitectura o inmobiliaria que recibe entregables PDF de múltiples consultores y debe descubrir inconsistencias antes de obra/permisos. Arquitectura, estructura, electricidad, agua potable, alcantarillado, aguas lluvias, residuos, clima/ventilación, gas, protección contra incendios y telecomunicaciones son disciplinas configurables; no son requisitos universales de todo proyecto.

**Hipótesis a refutar:** oficinas con al menos cuatro paquetes/mes pagan CLP 99.000/mes si se reduce al menos 50% del tiempo de revisión de coordinación de PDFs, con evidencia rastreable, sin obligarlas a migrar a BIM. Umbrales propuestos, no resultados. Obtener 3 pilotos pagados de 10; comparar con herramientas y flujo actual. No contactar terceros ni publicar sin autorización del dueño.

## Ventaja a demostrar (no declararla como hecho)
Bluebeam Smart Review, Nomic y Groundbook ya cubren revisión PDF/coordinación; Solibri y herramientas similares cubren BIM. Revi es gratuito para permisos chilenos. La apuesta estrecha es resolver interfaces locales entre especialidades con un registro de evidencias y revisión humana, aceptando PDFs dispares. Investigar paquetes reales anonimizados/autorizados, errores que costaron reprocesos y calidad comparativa. Fuentes: https://support.bluebeam.com/revu/how-to/use-smart-review.html ; https://www.nomic.ai/use-cases/automated-drawing-review ; https://groundbook.ai/ ; https://app.ia-revi.cl/ ; https://arquitectura.mop.gob.cl/documentaciontecnica/Documents/D05RequisitosTecnicos.pdf .

## Hitos
1. Registro de paquete PDF: alcance elegido por usuario, hojas, versión, evidencias de página, referencias explícitas faltantes, alcance no verificable. Exportación y pantalla de revisión. No certificar cumplimiento.
2. Extracción calibrada por tipo de plano, OCR con confianza y corrección manual; identidad de lámina, nivel, ejes, revisiones; comparación de emisiones y resolución/seguimiento de observaciones. Paquetes sintéticos primero, materiales reales solo autorizados.
3. Interfaces transversales: anclajes por nivel/ejes y comparación geométrica con tolerancia explícita (no superposición si no hay alineación confiable); arquitectura↔sanitario, arquitectura↔electricidad, arquitectura↔residuos, luego estructura y otras. Reglas de coordinación separadas de normativa; cualquier regla normativa con fuente oficial, fecha, jurisdicción, aplicabilidad, revisión por profesional. Nada de diseño, cálculo o aprobación de instalaciones en automático.
4. Benchmark contra revisión experta: precisión por tipo, recall sobre defectos etiquetados, cobertura, tiempo ahorrado; evaluar casos negativos y escaneados. Objetivo inicial >=90% precisión de alertas de alta confianza y >=80% detección de defectos del alcance controlado, no confundir con cobertura universal. Revisar con profesionales antes de vender.
5. Producto piloto: autenticación/aislamiento, almacenamiento privado, permisos, retención/borrado, auditoría de cambios, controles de carga y límites, UX end-to-end, exportable y onboarding. No alojar expedientes reales, servicios de pago ni despliegue público sin autorización; preservar módulo de cabidas y no presentar sus aproximaciones como permiso legal.

## Reglas de trabajo
Cambios pequeños con pruebas, branch de producto, PR revisable. Cada módulo declara explícitamente qué pudo y no pudo evaluar. No inventar datos ni normativa ni sustituir a arquitectos/ingenieros habilitados. No aprobar expedientes o instalaciones; herramienta de apoyo. Cada iteración registrar evidencia de prueba y siguiente tarea. Los reportes de cabida históricos no son certificación.

## Iteración 2 — 2026-12-29: escaneos y correcciones
- OCR local opt-in, solo páginas sin texto nativo, hasta 8 por paquete, render acotado y timeout de 12s/página. Español/inglés según instalación; si el motor no está disponible o falla, se declara el estado. Las identidades y revisiones de OCR son candidatos, no registro confirmado hasta revisión humana.
- Correcciones manuales vinculadas a SHA-256 del archivo y número de página: se conservan los candidatos originales y la procedencia; no se atribuye una declaración al PDF. La interfaz permite abrir la página, corregir y recalcular. Un plano sin texto sigue no revisado aunque se confirme el rótulo.
- Pruebas: 24 backend aprobadas, incluida lectura OCR real de un PDF rasterizado sintético y revisión de correcciones obsoletas. El entorno solo tiene `eng`, por lo tanto español no se validó; instalar `spa` para piloto chileno.
- Siguiente: contraste entre emisiones, selección de páginas por identidad y un flujo de alineación verificable para comparar especialidades; evaluar contra alternativas existentes y no prometer reconocimiento de interferencias que aún no tenemos.
