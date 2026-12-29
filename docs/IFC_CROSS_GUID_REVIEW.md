# Candidatos de identidad entre GUID distintos (Tag exacto)

Vista separada debajo de la comparación IFC por GUID, disponible en ambos perfiles del inventario. Router independiente app.api.ifc_cross_guid.router (prefijo /api/v1/ifc-cross-guid), POST /candidates y /declare. Se requieren **los dos IFC**, perfil, confirmación de marco del ledger original y los SHA exactos de ambos registros y comparación revisada. No se persisten ni modifican fuentes.

## Dos pasos, sin equivalencia automática

1. Buscar candidatos Tag: las dos fuentes se vuelven a leer bajo el gate IFC aislado. El registro reproducido y el ledger por GUID deben tener los SHA exactos originales. Se consideran sólo ocurrencias con GUID válido único y estado observado exclusivamente antes/después. La contraparte debe tener **Tag IFC explícito exacto, no vacío ni con espacios externos**, mismo texto parseado sin normalizar, y clase IFC exacta (no familia aproximada). Se cuenta ese Tag en **todos los IfcElement** de cada fuente, incluidas clases excluidas/proxies; si se repite, se abstiene incluso si el subconjunto no observado parece único. Se muestran GUID, STEP, Tag, clase, ejemplos y recuentos globales. No se infiere un ID externo de otra propiedad, nombre, número cercano, ubicación o geometría. Un Tag coincidente no demuestra estabilidad histórica, identidad ni creación/eliminación.
2. Selección explícita: el responsable declara vínculo documental candidato por candidato y nota de evidencia. El servidor vuelve a leer ambos IFC, exige SHA del informe de candidatos y revalida cada par exacto; rechaza candidatos obsoletos/no existentes, GUID cruzados, colisiones, duplicados, cadenas, clases ambiguas, falta de confirmación y notas ausentes. La comparación que resulta es **distinta del ledger original**; éste nunca se reescribe. Se comparan metadatos escalares y hechos de longitud tipada con semántica exacta, unidades resueltas y tipos de medida compatibles. Hechos de tipo sólo si el GUID de tipo único y clase coinciden; otros quedan como pendientes. Ausencia/disponibilidad de hecho es evidencia documental, no cambio físico probado. No se compara posición, origen, orientación, relaciones espaciales, geometría, redes ni diseño, ni se permite alimentar un contrato de cierre/overlay. Autor y nota son declaraciones, no autenticados.

Los informes JSON son separados, con SHA de registros, comparación original, candidatos, declaraciones y filas. La UI descarga el **texto de respuesta nativo** sin reserializar números en JavaScript; el digest Python puede recomputarse. Ediciones de notas/selecciones invalidan la comparación declarada previa. Cambiar archivos/perfil invalida el panel completo. La exportación original por GUID permanece disponible e idéntica.

Límites: mismos 16 MiB por IFC, 3.000 ocurrencias del perfil y gate IFC; índice global recorre hasta 250.000 ocurrencias de producto y conserva hasta cuatro ejemplos por Tag de alcance. Sólo consultas de perfiles cerrados, sin clases/propiedades arbitrarias. Hasta 3.000 candidatos, 100 vínculos declarados por solicitud y 8 MB por informe de evidencia. Clases/Tags fuera de las pruebas quedan como pendientes y no se emparejan por similitud.

## Holdout independiente Aalseth

Dos IFC2X3 publicados por OpeningDesign (equipo completo de Aalseth Residence), CC BY-SA 4.0, fuentes y hashes fijados en benchmark previo. El script scripts/benchmark_ifc_cross_guid_aalseth.py usa exclusivamente archivos locales fijados; no redistribuye originales, Tags, planos ni geometría. Se escanearon todos los 1.223 → 1.293 IfcProduct, incluyendo los 1.113 → 1.183 IfcElement fuera y dentro del perfil.

| Observación | Products | Authored metadata |
|---|---:|---:|
| Sólo observado antes / después en ledger original | 5 / 5 | 48 / 47 |
| Pares candidatos Tag único global y clase exacta | 5 | 6 |
| Clases candidatas | 4 Door, 1 Window | 4 Door, 1 Window, 1 Wall |
| Observaciones sin candidato antes / después | 0 / 0 | 42 / 41 |
| Declaraciones humanas sobre estos archivos | 0 | 0 |
| Tiempo de reverificación del candidato (muestra) | 6,55 s | 7,88 s |

En alcance amplio, 83 observaciones no tienen contraparte exacta no observada; no se fuerza emparejamiento. No existe anotación humana independiente de equivalencia para esta pareja, de modo que **5 y 6 son candidatos, no aciertos ni evidencia de estabilidad/persistencia real**. Hashes de ambos registros por defecto y ledger original conservados exactamente antes/después del refactor de helpers; el SHA del perfil ampliado también se mantuvo.

Pruebas sintéticas: unicidad global con IfcBuildingElementProxy e IfcProxy excluidos, Tag repetido, distinto tipo de clase, whitespace/faltante, SHA obsoleto, declaración duplicada o encadenada, GUID no candidato, falta de confirmación/nota, tipo asignado distinto y tipo de longitud incompatible. API separada y comparación determinista. Prueba Chromium verifica descarga de JSON con digest original, declaración explícita sintética repetida y ledger original inalterado; no declara pares de archivos reales.
