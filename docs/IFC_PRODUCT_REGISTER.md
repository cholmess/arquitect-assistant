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

## IFC2X3 con unidades de conversión explícitas (holdout externo)

La resolución de longitud admite IfcConversionBasedUnit cuando **cada** eslabón tiene exponente dimensional de longitud exactamente (1,0,0,0,0,0,0), UnitType=LENGTHUNIT, IfcMeasureWithUnit explícito con componente de longitud y factor finito positivo de tipo medida de longitud o IfcRatioMeasure/IfcPositiveRatioMeasure. El extremo de la cadena debe ser IfcSIUnit(METRE) con prefijo soportado. Máximo 12 nodos, factor de conversión resultante entre 1e-15 y 1e15 en cada paso. Se rechazan ciclos, offsets incluso nulos, unidades de otra dimensión, tipos numéricos no soportados (p. ej. IfcReal sin tipo de relación suficiente), factores cero/negativos/fuera de rango y unidades de proyecto ambiguas. **Nunca se infiere escala del nombre FOOT/INCH/otro.** Unidad explícita inválida de una propiedad no cae silenciosamente a la unidad del proyecto.

Un único resolvedor Decimal validado abastece medidas en metros, representación decimal exacta parseada para cierre y origen de colocación local con unidad de proyecto resuelta. Se mantienen hashes/datos de fuentes y se incorpora cadena de conversión explícita a evidencia JSON (STEP de unidad/dimensiones/IfcMeasureWithUnit, tipo de factor, representación numérica parseada, componente y resultado). El CSV mantiene unidad STEP y factor decimal; no necesita nombres interpretados. No se reconstruye la escritura léxica STEP ni la geometría física.

**Holdout CC BY-SA 4.0:** OpeningDesign, *Aalseth Residence*, atribución a todo el equipo del proyecto; [licencia del repositorio](https://github.com/OpeningDesign/Aalseth_Residence/blob/b39c36248d0c167eaf014ea25ca3af12ad074e17/README.md#license). Dos revisiones IFC2X3 independientemente publicadas del mismo proyecto: [A](https://github.com/OpeningDesign/Aalseth_Residence/blob/b39c36248d0c167eaf014ea25ca3af12ad074e17/Models%20%26%20CAD/BIM/3196%20Aalseth%20Lane.ifc) y [B](https://github.com/OpeningDesign/Aalseth_Residence/blob/70e393fddbe19b5e1679150c99327367d3f7b48c/Models%20%26%20CAD/BIM/3196%20Aalseth%20Lane.ifc), hashes fijados en scripts/benchmark_ifc_aalseth_holdout.py. No se redistribuyen originales ni geometría. Se usan archivos locales autorizados por licencia; el script no descarga. Ambos exportan unidad de conversión longitud con IfcRatioMeasure explícito y componente SI metro.

| Observación reproducible (una ejecución local) | A antes → después | B antes → después |
|---|---:|---:|
| Ocurrencias soportadas | 197 → 197 | 197 → 197 |
| Hechos de longitud convertidos (de 160) | 0 → 160 | 0 → 160 |
| Orígenes explícitos (de 197) | 0 → 197 | 0 → 197 |
| Orientación XY positiva | 0 → 180 | 0 → 180 |
| Orígenes coincidentes con utilidad IFC independiente | sin evidencia → 197/197 | sin evidencia → 197/197 |
| Hechos convertidos coincidentes con lectura IFC y escala independiente | sin evidencia → 160/160 | sin evidencia → 160/160 |
| Tiempo inspección | 2,717 → 2,939 s | 2,792 → 2,688 s |

Máximo error de origen vs utilidad independiente de colocación: 5,69e-14 m en ambas fuentes. Escala explícita 0,3048 m por unidad. Comparación sin confirmar marco de coordenadas (no se presume): 192 GUID coincidentes sin cambio de metadato respaldado detectado, 5 sólo observados en cada versión, cero cambios explícitos detectados; pendientes 562 → 412, eliminando los 150 pendientes de unidades y manteniendo 192 de marco no confirmado, 192 espaciales, 18 de tipo y 10 de contraparte no observada. Tiempo comparación 4,524 → 5,293 s. El benchmark no prueba igualdad física, ausencia de cambios reales, corrección de ingeniería ni ahorro humano.

Reproducción: python scripts/benchmark_ifc_aalseth_holdout.py /ruta/A.ifc /ruta/B.ifc (verifica SHA y conserva el marco sin confirmar). Las pruebas sintéticas cubren unidad ratio explícita, cadena anidada y traslado decimal al cierre, dimensionalidad incorrecta, componente incompatible, medida de área/no tipada, factor cero/negativo/extremo, offset, ciclo, profundidad y ambigüedad, incluido rechazo de fallback en medida con unidad propia inválida.

## Perfil optativo de elementos clasificados (sólo metadatos)

El perfil por defecto **products** conserva su alcance, orígenes y flujo de marcadores/contrato. El perfil opt-in **authored_elements** amplía el inventario a las familias IFC de lista cerrada: Wall (incluye WallStandardCase), CurtainWall, Slab, Roof, Beam, Member, Column, Plate, Footing, Covering, Railing, Stair, StairFlight, Ramp, RampFlight y Pile, además del alcance base. El alcance base ya contiene IfcDistributionElement (segmentos, accesorios/fittings y terminales MEP); no es una ampliación ficticia. Los proxies genéricos, aperturas/vacíos, ensamblajes y demás clases no listadas quedan excluidos. No se aceptan clases libres ni perfiles arbitrarios.

El perfil adicional se elige explícitamente en la carga y en la comparación de dos versiones. Utiliza un punto de entrada de worker aislado fijo, con el mismo límite de archivo de 16 MiB, 3.000 ocurrencias, CPU/memoria/tiempo/salida y gate IFC. Es **sólo metadatos**, hechos de longitud tipada, GUID/clase/STEP, tipo/contención/relaciones explícitas. No solicita orígenes/giro ni comparación de coordenadas, no genera marcadores, no alimenta contratos de cierre, no agrega cantidades agrupadas ni calcula geometría/materiales/redes. El ZIP sólo aporta filas de elementos, dimensiones tipadas, relaciones y JSON de alcance con recuento de clases excluidas; CSV lleva columna scope_profile. La comparación y exportación adicional se acotan también a 32 MB. Una salida/hash de un perfil no confirma otro.

### Holdout real Aalseth, clasificación y cambios respaldados

Mismas dos fuentes CC BY-SA 4.0 fijadas arriba; el script scripts/benchmark_ifc_aalseth_scope.py lee locales, verifica SHA y compara ambos perfiles sin afirmar marco común. En bruto la fuente contiene 1.113 → 1.183 IfcElement; 43 → 113 son IfcBuildingElementProxy. La variación neta de 70 objetos procede íntegramente de proxies; no se convierten a clases inventadas.

| Métrica | Productos (por defecto) | Elementos clasificados opt-in |
|---|---:|---:|
| Ocurrencias A / B | 197 / 197 | 996 / 995 |
| Hechos longitud A / B (todos convertidos) | 160 / 160 | 496 / 496 |
| GUID coincidentes sin cambios detectados en el alcance | 192 | 946 |
| GUID coincidentes con cambios explícitos detectados | 0 | 2 |
| Hechos explícitos con cambio detectado | 0 | 3 |
| Sólo observados A / B | 5 / 5 | 48 / 47 |
| Pendientes dentro del alcance | 412 | 1.623 |

En el perfil ampliado, los 2 GUID coincidentes con cambios pertenecen a IfcMember: dos cambios del metadato Name y un cambio de longitud tipada Span del Pset_MemberCommon. Las ausencias de contraparte abarcan Wall, Roof, Slab, Member, Door, Window y un Beam/WallStandardCase observado sólo en B. No son prueba de creación/eliminación, ni de cambio geométrico completo. Excluidos: A 117 (43 proxies, 13 ensamblajes, 61 aperturas), B 188 (113, 13, 62). Más pendientes son consecuencia de más clases y relaciones/tipos a revisar; no es un porcentaje de calidad ni evidencia de ahorro humano. No se consulta colocación ni se computan pendientes por coordenadas en el perfil metadatos.

Compatibilidad medida: los dos register_sha256 y el confirmation_sha256 del perfil habitual coinciden bit a bit con los obtenidos antes de introducir el perfil, usando exactamente los IFC fijados y sus nombres originales de prueba. No se redistribuyen archivos, elementos ni valores de la fuente. El archivo IFC4 office BIM4LCA (>82 MB) investigado separadamente excede este límite de carga; no se aumenta silenciosamente la admisión.
