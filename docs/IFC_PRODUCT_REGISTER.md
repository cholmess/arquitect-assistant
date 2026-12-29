# Registro documental de productos IFC, no modelo de ingeniería

Ruta `/productos-ifc` («Inventario IFC»). Una fuente IFC STEP local de hasta 16 MB, máximo 3.000 ocurrencias de las clases de puertas, ventanas, mobiliario, transporte y distribución (incluye terminales/equipos y segmentos), sin proxies genéricos. No se reparan ni modifican archivos.

1. Extraer catálogo documentándose con el identificador de la ocurrencia (GUID y STEP ID), Name/Tag/ObjectType, asignación de tipo explícita, datos dimensionales explícitos y vínculos espaciales.
2. Revisar alcance y exportar ZIP reproducible con cuatro CSV editables en Excel (UTF-8 con BOM y protección contra fórmulas en los campos de texto) y JSON trazable por SHA de fuente:
   - `products.csv`: una fila por ocurrencia, incluyendo identidad, tipo, nombre, recinto directo, nivel y origen.
   - `dimensions.csv`: una fila por **hecho explícito de longitud** con etiqueta IFC exacta, tipo de medida IFC y clasificación named_dimension / other_typed_length con valor crudo, conversión a metros si unidad resoluble y referencia de entidad/propiedad/cantidad/tipo. Ocurrencia y tipo permanecen separados, incluso si discrepan; no se sobrescribe una dimensión con otra.
   - `relationships.csv`: relación de tipo, contención, referencia, límite de recinto y pasos de ascendencia espacial.
   - `type-groups.csv`: cantidades de ocurrencias **existentes**, agrupadas sólo si el GUID de producto, tipo y nivel son únicos. Recinto por contención directa o bucket sin recinto directo unívoco; no son cantidades de diseño, compra o permiso.
3. Opcional: filtra y selecciona explícitamente ocurrencias, asigna símbolo de biblioteca/disciplinas por grupos, declara mapeo unívoco de GUID de nivel a nivel documental, y confirma sistema de coordenadas. El punto es la colocación local IFC compuesta; giro sólo cuando el eje Z es vertical positivo. Si el autor aprueba un giro absoluto para el símbolo (por ejemplo un marcador simétrico), queda separado de la orientación del objeto. No se afirman giros de ingeniería.
4. Revisa propuesta y descarga contrato compatible con `draft-contract/v1` y prueba de cada origen. Requiere aprobación después de recalcular la fuente y rechaza señales obsoletas o selección parcialmente bloqueada. Usa contrato en Producción IFC con la **misma** fuente y arquitectura/coordenadas confirmadas.

## Límites y abstenciones

- Candidatos por clase explícita; sin clasificación semántica por nombre ni proximidad espacial. IfcRelContainedInSpatialStructure y ascenso unívoco por IfcRelAggregates. IfcRelSpaceBoundary y referencias distintas, no inferencia de «la habitación a la que pertenece». Tipos ambiguos y GUID duplicados se conservan para revisar, no se proponen.
- Atributos OverallWidth/OverallHeight y medidas explícitas IfcQuantityLength e IfcPropertySingleValue de tipo IfcLengthMeasure, IfcPositiveLengthMeasure o IfcNonNegativeLengthMeasure. Secciones named_dimension (lista exacta de etiquetas, ancho, alto, largo, profundidad, diámetro, espesor y variantes) y other_typed_length (cualquier otra etiqueta exacta soportada). No se supone que una longitud de otra etiqueta describa un tamaño físico; offset/elevación puede ser cero o negativo. No se interpreta texto de tipo “900x2100”, IfcReal sin tipo longitud, caja geométrica, firmas o medidas ausentes. Sin unidad de longitud explícita unívoca del proyecto o de la medida, valor crudo sin conversión; las medidas named_dimension no positivas se marcan, no se usan para geometría.
- Origen sólo de IfcLocalPlacement encadenados válidos, sin el kernel geométrico ni georreferenciación. Defaults de ejes conforme al esquema cuando no declarados. No explota geometría mapeada, ni calcula centro/terminal real, ni garantiza que origen esté dentro del recinto. Rotaciones reflejadas o inclinadas requieren orientación documental propia del autor o se bloquean.
- Procesamiento aislado con límite de 30 s de CPU/3 GB, timeout 40 s, archivo 16 MB, 3.000 ocurrencias y hasta 100.000 hechos de longitud. Las salidas excedentes se rechazan (captura incremental hasta 40 MB, timeout absoluto y entorno allowlist); los trabajos IFC comparten el control de admisión de kernels.
- Los CSV incluyen flags de identidad tipo/nivel/recinto, cadena de colocación/orientación, unidad, hechos irresueltos y no positivos. La protección de fórmula incluye prefijos Unicode fullwidth/control. Importar identificadores GUID, SHA, Tag y códigos como Texto desde Excel (no abrir directamente; perdería ceros o precisión). Los símbolos se eligen por ocurrencia, independientemente de si su tipo es resoluble; no es mapeo automático tipo→símbolo. Los CSV son exportables y editables para trabajo posterior, **no son edición del IFC** ni una firma/verificación de documento profesional. Importación de cambios de productos/revisión entre versiones se debe validar como siguiente incremento; no existe en este flujo.
- Sin DXF/DWG nativo del fabricante, ni validación de ubicación, conexiones, mínimos de normativa, cotas de permiso o aprobación de ingeniería.

## Evidencia reproducible

`scripts/benchmark_ifc_products.py /ruta/Clinic_Architectural.ifc --build` y `scripts/benchmark_ifc_products.py /ruta/Clinic_Electrical.ifc`.

Fuente licenciada: BSI (2020), "Medical-Dental Test Files," buildingSMART International, [directorio y README CC BY 4.0](https://github.com/buildingsmart-community/Community-Sample-Test-Files/tree/main/IFC%202.3.0.1%20(IFC%202x3)/Medical-Dental%20Clinic). Los hashes están fijados en el script y se verificaron contra punteros LFS públicos. La arquitectura representa un edificio real anonimizado; el README indica que los modelos de especialidades simulan entregables de ingeniería. No se redistribuyen archivos ni resultados gráficos. No se alteran modelos.

| Medida local | Arquitectura (13,0 MB) | Eléctrico simulado (6,8 MB) |
|---|---:|---:|
| Ocurrencias soportadas (GUID únicos) | 532 | 2.089 |
| Tipos explícitos | 532 | 2.089 |
| Ocurrencias con medidas named_dimension (benchmark inicial) | 532 | 45 |
| Hechos named_dimension (coincidencia con lectura directa de valor) | 2.088/2.088 | 135/135 |
| Nivel asociado | 527 | 2.089 |
| Contención directa en recinto (coincidencias) | 219/219 | 2.063/2.063 |
| Orígenes locales (coincidencia vs utilidad de colocación IFC independiente) | 532/532 | 2.089/2.089 |
| Orígenes con giro XY sin reflexión | 466 | 11 |
| Grupos tipo/nivel/recinto | 235 | 856 |
| Filas de evidencia de relación | 1.776 | 6.241 |
| Tiempo extracción (muestra única) | 3,18 s | 4,76 s |
| Tiempo export ZIP (reextracción) | 3,52 s | 5,25 s |
| Propuesta marcadores ilustrativos | 12 (3,33 s) | 100 (4,98 s) |

Comparación explícita de todos los GUID/nombre/tag, hechos de longitud crudos y anclajes locales contra lectura separada IfcOpenShell. Máximo error del origen respecto a utilidad nativa de colocación: 0 m en ambas muestras (no es validación física/visual). Selección de 12 orígenes de puertas de primera planta se compiló en DXF/PDF native de arquitectura en 34,88 s; los 12 INSERT con XDATA de contrato coincidieron con coordenadas del contrato. En eléctrico el usuario debe aprobar giro documental cuando el origen tiene Z inclinada/reflejada; un marcador circular de prueba permite comprobar 100 propuestas sin inferir orientación de dispositivo.

Estos resultados no demuestran ahorros humanos ni comparan con tablas profesionales de oficina, Revit, documentación de especialista o QA de plano. El hallazgo negativo es importante: muchos productos eléctricos tienen Identidad/tipo/recinto pero casi ninguno tiene un tamaño explícito ni una orientación XY positiva reutilizable automáticamente. El producto no debe completar esos datos. Siguiente prueba con usuario autorizado: extraer su propia tabla y comparar cobertura/tiempo/revisión con herramienta nativa y plano de referencia, incluido costo de preparar la asignación.

### Ampliación de hechos IFC tipados

Mismos archivos fijados arriba, tras ampliar a etiquetas explícitas que no son dimensiones nominales: arquitectura 4.307/4.307 valores crudos verificados (2.088 named_dimension + 2.219 other_typed_length), eléctrico 7.297/7.297 (135 + 7.162). En eléctrico los 2.089 productos contienen otras longitudes tipadas, pero sólo 45 contienen una etiqueta exacta de la lista nominal. No se afirma que las demás representen tamaño; no se descartó etiqueta/valor en estas muestras. Extracción 3,73/7,40 s y ZIP 4,34/6,13 s en esta ejecución.

Cada hecho de longitud incorpora `raw_numeric_repr` (representación numérica ya parseada, no texto STEP original) y `metres_per_unit_decimal` (producto decimal explícito de unidades IFC cuando resuelto). Permite trasladar valores documentales exactos sin residuo de coma flotante; el valor convencional en metros se conserva para comparación geométrica nominal.
