# Cabidas — base normativa y protocolo de verificación

**Corte de investigación:** 30 de diciembre de 2026 (Chile). **Ámbito:** Chile, estimaciones de proyectos de edificación. Documento técnico de trabajo para diseñar y verificar reglas; no demuestra que las reglas estén ya implementadas ni constituye permiso, certificado de cumplimiento, revisión profesional o interpretación vinculante para un predio concreto.

## 1. Fuentes y vigencia

| ID | Fuente oficial consultada | Versión / relevancia |
|---|---|---|
| OGUC-2026-10 | [D.S. 47, OGUC consolidada, Ley Chile](https://www.bcn.cl/leychile/navegar?idNorma=8201&idVersion=2026-10-02); [página de decretos MINVU](https://www.minvu.gob.cl/elementos-tecnicos/decretos/d-s-n47-1992-ordenanza-general-de-urbanismo-y-construccione/); [PDF consolidado MINVU](https://www.minvu.gob.cl/wp-content/uploads/2019/05/OGUC-Octubre-2026-D.S.-N%C2%B068-D.O.-02-10-2026_JCB_RLP-22-10-26.pdf) | MINVU identifica actualización por D.S. 68, publicado 02-10-2026. |
| DS68 | [D.S. 68 y alcances de Contraloría, Ley Chile](https://www.bcn.cl/leychile/navegar?idNorma=1228860&idVersion=2026-10-02) | Publicación y versión desde 02-10-2026; unidad de densidad, proximidad a transporte, estacionamientos, conjuntos armónicos y modificaciones de proyectos previos. |
| LGUC-2026-08 | [DFL 458, LGUC, Ley Chile](https://www.bcn.cl/leychile/navegar?idNorma=13560&idVersion=2026-08-12) | Versión publicada por Ley Chile al 12-08-2026. La [página MINVU de LGUC](https://www.minvu.gob.cl/elementos-tecnicos/leyes/d-f-l-n458-de-1976-ley-general-de-urbanismo-y-construcciones-4/) identifica actualización Ley 21.826 publicada 24-06-2026; para esta investigación se toma la versión fechada de Ley Chile. |
| CIP-F52 | [Formularios oficiales MINVU, certificado 5.2](https://www.minvu.gob.cl/elementos-tecnicos/formularios/0-certificados-y-otros/) | Forma administrativa de referencia; no contiene números universales de cabida. |
| DDU-348 | [Circular DDU 348, 04-04-2017](https://www.minvu.gob.cl/wp-content/uploads/2019/06/DDU-348.pdf) | Cálculo por zonas y redondeo de totales; ejemplo numérico histórico bajo conversión habitacional de entonces, no prueba de la conversión vigente en 2026. |
| DDU-013 | [Circular DDU específica 13/2009, 17-06-2009](https://www.minvu.gob.cl/wp-content/uploads/2019/06/DDU-ESP-013-09.pdf) | Determinación de superficie exterior en geometrías viales, calles en fondo de saco, esquinas y curvas. |
| DDU-398 | [Manual de ordenanzas IPT, DDU 398 modificada por DDU 440](https://www.minvu.gob.cl/wp-content/uploads/2019/06/DDU-398-manual-para-confeccionar-ordenanzas_-final-modificada-DDU-440.pdf) | Diagramas y explicación de normas geométricas; no usar el coeficiente de densidad habitacional histórico en un proyecto nuevo 2026. |
| MINVU-CIRC | [Directorio de circulares sobre normas urbanísticas](https://www.minvu.gob.cl/elementos-tecnicos/normas-urbanisticas/) | Consultar vigencia, modificaciones, reemplazos y ámbito antes de aplicar una circular específica. |

**Disciplina de versiones:** almacenar fecha de evaluación, fecha relevante del trámite, norma/versionado aplicable, certificado con número y fecha, actos de IPT vigentes, fuente concreta, página, dato literal y normalización. Distinguir proyecto nuevo de anteproyecto aprobado, permiso previo, modificación, planes sin IPT y regímenes especiales. OGUC 1.4.4 vincula validez del CIP a ausencia de cambios relevantes de normas/IPT; no basta una edad arbitraria en meses. La disposición transitoria del DS68 se refiere específicamente a propietarios con permiso previo y sin recepción definitiva, bajo requisitos de modificación de proyecto (incluye un límite de aumento de superficie autorizada del 20%, sin incorporar nuevos destinos no admitidos, y plazo de dos años). No seleccionar automáticamente el conjunto más favorable de reglas históricas y actuales.

## 2. Matriz norma → datos → regla computable → prueba

Estados sugeridos para cada valor: `verified_source_value`, `operator_declared`, `not_regulated` (fuente explícita), `not_applicable` (justificación), `missing`, `ambiguous`, `conflicting`. Una ausencia no es un cero, un número leído no equivale a un dato verificado, y un campo no reglamentado no elimina las demás restricciones.

| Norma / referencia | Datos probatorios requeridos | Regla o límite determinista (condicionado a datos y aplicabilidad) | Prueba y barrera |
|---|---|---|---|
| OGUC 1.4.4, 1.4.8; LGUC 116 | Certificado identificado por rol, número y fecha; IPT y versiones, sectores y zona(s); levantamiento topográfico firmado cuando se adjunta, deslindes, orientación y niveles. | Validar correspondencia de identidades, origen, superficie y vigencia normativa. Extraer usos, agrupamiento, líneas oficiales y edificatorias, afectaciones, coeficientes, alturas, densidades, riesgo, estacionamientos y notas. | CIP real P9907 (caso A): 200 m² es subdivisión mínima, **no** área del lote; no rellenar superficie predial con esa cifra. Exigir anexos donde se remite a ellos. |
| OGUC 1.1.2: coeficientes; LGUC 59 | Superficie predial y áreas declaradas de utilidad pública del IPT, geometría si aplica, coeficiente de constructibilidad. | Área base = superficie del predio menos superficie afecta. Tope de constructibilidad = área base × coeficiente (m² computables). | Caso A con afectación negativa expresa y área 35.403,28 m²: CC 4 → 141.613,12 m². Test sintético: 1.000−200 m², CC 1,5 → 1.200 m²; conflicto de superficies o afectación desconocida bloquea este tope como resultado validado. |
| OGUC 1.1.2; 5.1.10–5.1.12 | Área base, coeficiente de ocupación de suelo y coeficiente de ocupación de pisos superiores por separado; clasificación y geometría de superficies. | COS limita el primer piso; si hay coeficiente superior, limita cada piso superior. No usar COS del primer piso automáticamente en todos los pisos. | Caso A: COS 0,7 → 24.782,296 m² primer nivel; pisos superiores expresamente sin reglamentación específica en el CIP, no equivale a COS 0,7, ocupación ilimitada o ausencia de otras restricciones. |
| OGUC 5.1.11–5.1.13 | Superficies delimitadas por cara exterior de muros, cerramientos, techumbre, profundidad y frente abierto, vacíos/ductos, vías de evacuación, niveles de suelo y usos (incluye superficie útil de viviendas subterráneas). | Calcular superficies computables separadamente de brutas/útiles. Secciones cerradas techadas, semicubiertas y exclusiones siguen la clasificación y proporciones del artículo; no asumir 100% de toda área dibujada. Subterráneo se separa para CC, con excepción de superficie útil de unidades residenciales. | Más allá del motor de cabida: fixture por categorías de área y por planta; no sustituir un cuadro OGUC por área de envolvente o un cociente bruto para viviendas. Terreno intervenido requiere su determinación documentada. |
| OGUC 2.1.23 | Altura máxima expresada por IPT, posible número máximo de pisos y altura de cada nivel declarada; suelo natural y cotas. | Aplicar metros y pisos cuando ambos estén fijados. Si el IPT expresa sólo pisos sin metros, la equivalencia establecida es 3,50 m por piso; **no** es una altura universal de piso del escenario. El número modelado depende de alturas reales y excepciones. | IPT únicamente 4 pisos → equivalencia 14 m bajo el artículo; IPT 12 m y 3 pisos → mantener ambos topes; modelar niveles de 3 m no autoriza 4 pisos si el IPT limita a 3. Mansardas, pisos mecánicos y otros elementos requieren reglas específicas. |
| OGUC 1.1.2, 1.4.8, 2.1.21–22; DS68 N°3; DDU-348/013 | Densidad y unidad (hab/ha o viviendas/ha), base bruta o neta, geometría superficies exteriores/espacio público, destino vivienda, fecha normativa y antecedentes de proximidad cuando proceda. | Aplicar el motor de densidad descrito abajo; separar de constructibilidad. No sumar franjas superpuestas ni asumir área exterior ficticia. | Distancias de transporte en umbrales y justo fuera; altura o COS variables no cambian el límite independiente de densidad. DDU 348 prueba histórica de suma sin redondeo por zona. |
| OGUC 2.1.21 | Intersección real predio/zona(s), áreas aplicables por zona, límites finitos o ausencia explícita de límite, altura de cada zona y usos, calles y accesos. | Calcular parciales de CC, COS, superiores y densidad por zona para considerar la posibilidad de promedio global según la norma; las alturas zonales se mantienen. | Dos zonas con coeficientes distintos: no promedio simple sin ponderar las superficies; si una zona no limita ese parámetro, no promediar libremente hacia el resto. Caso multi-zona exige modelado específico. |
| OGUC 2.6.3 | Región, régimen de agrupamiento, exigencias IPT, geometría de deslindes y líneas oficiales, espacio público contiguo o área verde, terreno natural, fachadas por tramos y vanos. | Intersección por altura de los límites de rasantes y distanciamientos simultáneamente; en terreno plano y linde recta, retiro de rasante en un corte perpendicular = subida / tangente del ángulo. Ver precisiones abajo. | Fixture rectangular con antejardín, rasantes y distancias por altura; cambios de suelo, pendiente, deslinde y agrupamientos falsifican reglas simplificadas. No usar un buffer isotrópico de todo el predio sin saber los tipos de frente. |
| OGUC 1.1.2, 2.5.3–2.5.8, 2.6.1–2.6.2 | Línea oficial y de edificación por frente, ochavos, agrupamiento aislado/pareado/continuo, deslindes compartidos, existencia y permisos de construcciones vecinas. | Respetar antejardín y línea de edificación; reglas de ochavo según instrumento y artículo; desplazamientos/adosamiento según agrupamiento. Para el adosamiento ordinario revisar límites de longitud, altura, ángulo y prohibición de ocupar antejardín. | No aplicar antejardín 3 m universal; caso A registra S/A en frentes relevantes, caso B registra 3 m. Excepciones de adosamiento por vecino/permiso deben acreditarse y no inferirse. |
| OGUC 2.1.24–2.1.31, 2.4.1; IPT | Uso y destino específicos permitidos/prohibidos, intensidad y superficies pertinentes, exigencias de estacionamientos por destino, régimen de copropiedad, accesos. | Comparación contra categorías y tablas de un IPT; calcular dotaciones sólo con los datos y aplicabilidad completos. DS68 contempla reducción residencial/equipamiento clase servicio en las situaciones de cercanía del art. 2.1.22, con excepción indicada para condominios de interés público. | Etiqueta «mixto» no prueba que un comercio o cualquier equipamiento esté permitido. Caso A tiene anexos de estacionamientos y usos excluidos: no establecer tasa genérica. |
| LGUC 28 quinquies, 63, 184; OGUC 2.6.4–2.6.11, 2.6.19, DS68 | Ausencia real de IPT, entorno construido, fusión acreditada, requisitos de conjunto armónico y tamaño/uso/unidades, incentivos locales, comparación de sombras cuando proceda. | Módulos separados de aplicabilidad. LGUC 63 contempla incremento de CC en fusión acreditada; DS68 cambia condiciones de conjunto armónico. No sumar automáticamente beneficios ni elegir el escenario más favorable sin evidencia. | No aplicar CC +30% a todos los predios; si se requiere condición de fusión, probar inscripción/acto. No ejecutar alternativa por sombra sin modelo comparativo de sombras y requisitos específicos. Si falta IPT, no sustituir reglas supletorias por límites genéricos. |
| OGUC 2.1.17–18 (DS68); LGUC 55, 59–60, 70; OGUC 2.2.5; 1.5.1 | Zona urbana/rural, no edificable, riesgo/protección y cartografía, estudios aprobados, servidumbres, declaratorias, cesiones y urbanización, factibilidad servicios, posibles IMIV. | Mostrar restricciones/pendientes y bloquear la conclusión de cabida completa si requieren antecedentes no disponibles. Los modelos pueden cuantificar restricciones geométricas declaradas, no aprobar el mérito técnico de mitigaciones ni dar por autorizada la construcción. | Caso B: riesgo AR2 afecta ~21,35%; no reducir linealmente un porcentaje de área y declarar solución ni ignorar la necesidad de mitigación. Separar número base aritmético de comprobación técnica pendiente. |
| OGUC 1.2.2, 5.1.8; LGUC 116 y 116 bis | Proyecto completo, declaraciones y firmas, permisos y autorizaciones pertinentes, profesional responsable. | Software puede producir cálculos, alternativas, evidencia y lista de pendientes trazables; no suplantar firma, competencia o acto del DOM. | Ninguna salida contiene aprobación automática. Si el expediente no tiene alguno de los datos imprescindibles, conservar los parciales útiles con su causa y alcance. |

## 3. Densidad: cambio normativo que altera materialmente las cabidas

### 3.1 Selección temporal y ámbito

- El **DS68, artículo único N°3**, sustituye el coeficiente anterior de cuatro habitantes por vivienda por **2,8** en OGUC 2.1.22. Publicación 02-10-2026; la versión vigente consultada confirma el cambio. Para un proyecto nuevo evaluado bajo esa versión, no usar 4 por defecto.
- Bajo los nuevos incisos, el coeficiente es **1,4 habitantes por vivienda** cuando se prueba al menos una de estas condiciones: (a) hasta 600 m de recorrido peatonal por vías públicas a estación de metro, tren, teleférico o similar (existente o proyectada con contrato de construcción/concesión adjudicado acreditado); (b) acceso del proyecto a no más de 200 m del eje de vía expresa existente; (c) acceso a no más de 100 m del eje de vía troncal existente. Distancia radial a un punto de mapa, paradero de bus, o vía sin clasificación/estado verificados no son pruebas equivalentes.
- Si el PRC fija la densidad en viviendas por hectárea, el artículo nuevo dispone multiplicar el valor por 4 para obtener la norma sobre la cual se aplica el coeficiente que corresponda. Esto **no** significa que el nuevo factor de conversión sea 4.
- La norma del artículo 2.1.22 se aplica al destino vivienda del uso residencial, no indistintamente a hospedaje, oficinas, comercio o equipamientos.
- Para una densidad bruta, utilizar la superficie predial más franja exterior hasta eje de espacio público adyacente dentro del límite normativo de 30 m; aplicar geometría y evitar duplicación de superficies (DDU específica 13/2009). Densidad neta, distinta de bruta, descuenta la parte afecta a utilidad pública. No convertir automáticamente una norma antigua expresada como neta a bruta: los alcances de Contraloría anexos al DS68 documentan la eliminación de esa conversión propuesta. Confirmar su régimen particular.
- La disposición transitoria de DS68 y las reglas de vigencia de anteproyectos/permisos impiden cambiar silenciosamente un estudio histórico. Para casos fuera de la rama temporal ordinaria, preservar la versión acreditada o indicar que la regla aplicable no está determinada.

### 3.2 Fórmula separada y trazable

Para una zona con densidad máxima bruta declarada en habitantes/ha:

```
habitantes_aritméticos = densidad_hab_ha × superficie_bruta_m2 / 10.000
viviendas_cociente    = habitantes_aritméticos / factor_aplicable
```

Mantener precisión decimal en parciales y calcular el promedio/total de zonas sin redondear cada parcial. OGUC 1.4.8 y DDU-348 tratan el ajuste al entero superior desde fracción 0,5 para totales que corresponda determinar, no el cambio de densidad resultante del proyecto. La circular de 2017 usaba un factor que ya fue sustituido: no inferir de ella un nuevo orden de doble redondeo con los factores 2,8 y 1,4. Exponer cocientes exactos y método de redondeo, y en casos de frontera sin instrucción actual específica no certificar el entero máximo legal.

**Fixture sintético de versión, sin frontera de redondeo:** 2.800 m² brutos × 280 hab/ha / 10.000 = 78,4 habitantes aritméticos. Cocientes sin redondeo: 19,6 con el criterio histórico 4, 28 con 2,8 y 56 con 1,4 si hay condición de proximidad acreditada bajo DS68. El fixture prueba el cambio de fórmula, no la capacidad integral del predio.

**Fixture histórico oficial — DDU-348, 04-04-2017, páginas 1–2:** porción A 1.160 m² y 300 hab/ha → 34,8 habitantes; porción B 1.100 m² y 480 hab/ha → 52,8. Total 87,6, ajustado por la circular a 88, y en ese momento 22 viviendas con factor 4. El objetivo de la prueba es evitar el redondeo separado de los parciales. La conversión 22 es exclusivamente histórica; no es el resultado esperado de un cálculo nuevo en diciembre 2026.

## 4. Geometría: rama inicial verificable de edificación aislada

OGUC 2.6.3 exige conjuntamente las rasantes y los distanciamientos en edificios aislados, partes aisladas de pareados y aislados sobre la altura de una parte continua. Base de aplicación: suelo natural, o altura máxima de lo continuo en la excepción específica. Las rasantes se originan en los deslindes con otros predios y en el punto medio entre líneas oficiales del espacio público que enfrenta el predio; si colinda con área verde pública, parten del deslinde. Si faltara línea oficial opuesta o el ancho entre líneas oficiales superase 100 m, no se aplica rasante a ese frente en el supuesto contemplado en el artículo.

Tabla regional de ángulo máximo (OGUC 2.6.3, reemplazada por DS57 publicado 06-04-2023 y conservada en texto consolidado):

| Ángulo | Regiones |
|---|---|
| 80° | Arica y Parinacota, Tarapacá, Antofagasta, Atacama |
| 70° | Coquimbo, Valparaíso, Metropolitana, O'Higgins, Maule, Ñuble, Biobío, Araucanía |
| 60° | Los Ríos, Los Lagos, Aysén, Magallanes |

El IPT puede establecer restricciones más severas; la norma contempla posibilidad excepcional de menor exigencia en Arica y Parinacota, Tarapacá, Antofagasta, Aysén y Magallanes. No usar tabla regional automáticamente si el IPT especifica otras rasantes.

Distanciamientos de cada tramo de fachada según OGUC 2.6.3:

| Altura sobre nivel de aplicación | Con vano | Sin vano |
|---|---:|---:|
| Hasta 3,5 m | 3,0 m | 1,4 m |
| Sobre 3,5 m hasta 7,0 m | 3,0 m | 2,5 m |
| Sobre 7,0 m | 4,0 m | 4,0 m |

Aplicar separadamente por altura y tramo de vanos; no presumir ausencia de vanos si no se sabe. Para edificación plana, aislada, con líneas rectas y suelo natural horizontal, puede modelarse una envolvente mediante semiplanos por cota, recortados por línea edificación, áreas no edificables, distancias, rasantes, altura y cualquier otro límite pertinente. Esto produce envolventes geométricas y no por sí solo una planta arquitectónica válida, superficie computable ni diseño de unidades. El caso de edificios aislados de cinco o más pisos sin límite de altura incluye además la condición de volumen del 90% y debe ser otra rama; tampoco se aplica el flujo simple a la alternativa por sombra (2.6.11).

**Prueba geométrica sintética (limitada a los tres lindes vecinos y un frente):** rectángulo 30×40 m, suelo plano, frente vía con eje a 10 m de línea oficial, antejardín 5 m, laterales y fondo sin vanos, rasante 70°, sin otras afectaciones. A cota 6 m, el retiro mínimo de cada linde vecino es max(2,5; 6/tan(70°))=2,5 m; envolvente rectangular 25×32,5=812,5 m². A cota 9 m, retiro max(4; 9/tan(70°))=4 m, envolvente 22×31=682 m². Al frente, el antejardín de 5 m es vinculante a ambas cotas bajo los datos supuestos; no usar la distancia vecinal también al frente vial. Estos son cortes geométricos antes de coeficientes, otras restricciones o diseño; no prometen esa superficie construible.

**Test por coeficiente:** suelo base 1.000 m², CC 1,8; COS 0,4; superiores 0,6, tres niveles con envolventes suficientes. Límites primer piso 400 m² y superiores 600 m² cada uno; suma de límites 1.600 m², CC 1.800 m². Usar 400×3 (1.200 m²) subestima el límite de este escenario y confunde dos normas. A falta de una norma específica de COS superior, no inferir que todos los niveles pueden tener 1.000 m²: calcular su envolvente y otras condiciones.

## 5. Casos reales públicos para validar extracción e integración

### Caso A — SERVIU Coquimbo, Ex-Maestranza, Lote 1-A4

Documentos primarios coincidentes por lote/rol:

1. [CIP P9907, DOM Coquimbo, 02-10-2026, 9 páginas](https://serviucoquimbo.minvu.gob.cl/wp-content/uploads/2026/10/01.-CERTIFICADO-DE-INFORMES-INFORMACIONES-PREVIAS-actualizado.pdf), pp. 1–4 y anexos. Rol SII 597-67, Director Lagarrigue 901, Lote 1-A4. PRC informado 24-12-2025.
2. [Plano de subdivisión Lote 1-A, SERVIU](https://serviucoquimbo.minvu.gob.cl/wp-content/uploads/2026/10/Subdivision-lote-1-A-Maestranza-1.pdf), cuadro de superficies: Lote 1-A4 = 35.403,28 m². El plano es de 2024; no confundir 92.156,25 m² del lote original con el área de 1-A4.
3. [Tasación urbana N°10, 08-10-2026](https://serviucoquimbo.minvu.gob.cl/wp-content/uploads/2026/11/Tasacion-lote-1A-4.pdf), vincula rol, lote y superficie aproximada 3,54 ha; refiere plano de subdivisión aprobado e inscrito.
4. [Insumo referencial de emplazamiento PUH Maestranza](https://serviucoquimbo.minvu.gob.cl/wp-content/uploads/2026/10/Insumo-N%C2%B0-04-imagen-referencial-de-planimetria-de-emplazamiento-PUH-Maestranza-LOTE-1A-4.pdf), 1 lámina. Contiene un esquema de 520 departamentos, lotes residenciales, equipamientos, estacionamientos, cesiones y cuadro de densidad. No es permiso de edificación.

Datos verificables en CIP:

| Campo | Dato de fuente | Origen |
|---|---|---|
| Zona | ZU3-A | CIP p.1 |
| Subdivisión mínima | 200 m² | CIP p.2 |
| Densidad máxima | 900 hab/ha (valor 900 en tabla CIP, base/unidad deben confrontarse con IPT) | CIP p.2 |
| Altura máxima | 30 m | CIP p.2 |
| Agrupamiento | Aislado y pareado | CIP p.2 |
| CC | 4 | CIP p.2 |
| COS | 0,7 | CIP p.2 |
| COS pisos superiores | No se reglamenta | CIP p.2 |
| Rasantes/distancias | Remisión a OGUC 2.6.3 | CIP p.2 |
| Afectación utilidad pública | No | CIP p.3 |
| Riesgo/protección | No en las casillas indicadas | CIP p.2 |
| Frentes | Director Lagarrigue (colectora, 20 m entre LO), Maestranza/México (servicio, 15 m entre LO) | CIP pp.3–4 y anexo |
| Antejardín | S/A en frentes informados | CIP frentes |
| Área real Lote 1-A4 | 35.403,28 m² | Plano de subdivisión; identidad corroborada por tasación |

**Reproducción limitada** de datos y aritmética: 35.403,28 × 4 = **141.613,12 m² computables** de límite base CC. 35.403,28 × 0,7 = **24.782,296 m² computables** de tope primer piso. Son dos resultados separados y condicionados a los datos del conjunto documental y a las disposiciones aplicables; no son superficie edificable efectiva.

La lámina referencial indica área exterior 1.932,02 m² y 171,25 m², y declara superficie bruta 37.506,65 m². Recalcular esos valores tabulados da 37.506,55 m² (diferencia 0,10). El esquema gráfico también requiere cotejo visual de sus rótulos antes de usar los datos digitalizados. Conservar discrepancia y pedir reconciliación de fuentes, **no** sustituir silenciosamente la cifra de densidad. La lámina plantea 520 viviendas × 4 habitantes = 2.080 habitantes y en torno a 555 hab/ha, lo que refleja el factor histórico utilizado por esa lámina; no declarar que ha sido recalculada bajo DS68 ni asumir que es una cabida máxima. Incluso con todos estos documentos no se ha verificado la posición 3D, las franjas de densidad, anexos/cesiones, acceso a estaciones, mitigaciones o cálculo de área de todos los niveles.

**Observación de integración del 30-12-2026 (worker de revisión CIP):** se descargó el PDF oficial P9907 de MINVU y se ejecutó el worker aislado de extracción en la revisión de desarrollo. SHA-256 del archivo recibido: `76b6bc919eb9b664e5890e1edf5231ecd2e183516878792c9456f4687444751b`. En página 2 detectó candidatos de altura 30 (unidad por confirmar), CC 4, COS 70% a partir de literal 0.7. No los autoconfirmó. La superficie real del predio quedó `None`: no promovió el valor 200 de subdivisión mínima. Esto verifica el caso de ingreso de un CIP publicado por el organismo público, **no** valida por sí mismo la vigencia del certificado, su firma electrónica ni una cabida completa. Reproducción opcional en el checkout que incorpore la revisión de extracción, sin adjuntar ni persistir el documento en el repositorio:

```sh
curl -fsSL 'https://serviucoquimbo.minvu.gob.cl/wp-content/uploads/2026/10/01.-CERTIFICADO-DE-INFORMES-INFORMACIONES-PREVIAS-actualizado.pdf' -o /tmp/cabida-cip-p9907.pdf
sha256sum /tmp/cabida-cip-p9907.pdf
cd backend
python -c 'from pathlib import Path; from app.core.cip_execution import execute; d=execute("extract", Path("/tmp/cabida-cip-p9907.pdf").read_bytes(), ".pdf")["certificate_data"]; print({k:v for k,v in d.items() if k!="raw_text"})'
```

Si la descarga difiere en hash, registrar una nueva observación en vez de atribuir los resultados anteriores a otro archivo o edición.

**Pruebas de aceptación del parser y motor:** reconocer ratio 0,7 (no 0,7%), leer la tabla por columnas y no elegir el 200 como superficie, conservar explícita ausencia de norma superior, mantener articulación con rasante por región/condición, asociar área del lote correcto y no aprobar estudio cuando faltan antecedentes de densidad bruta y geometría/proyecto.

### Caso B — SERVIU Coquimbo, Ovalle, Retazo El Mirador

[Resolución SERVIU N° 1489, 12-08-2025](https://serviucoquimbo.minvu.gob.cl/wp-content/uploads/2025/08/resolucion-N%C2%B01489-12_08_2025.pdf), págs. numeradas 7–9 y 40. Lote Retazo El Mirador, Ruta D-505, Ovalle; terreno aprox. 8.000 m², PRC vigente citado 23-12-2016, zona ZU-3. La resolución consigna coeficiente 1,8, ocupación 0,8, densidad bruta 450 hab/ha, altura máxima 18 m, antejardín 3 m y agrupamientos aislado/pareado/continuo; asimismo declara ausencia de afectación a utilidad pública y presencia de riesgo AR2 en aproximadamente el 21,35% del predio. Describe cabida profesional de 114 departamentos en proyecto de vivienda de interés público. Es un encargo y estudio histórico, no una autorización para copiarlo sobre otros terrenos ni un máximo derivable sólo de coeficientes.

Si se toma el área aproximada informada, límites base aritméticos: CC = 8.000 × 1,8 = **14.400 m²**, primer piso COS = 8.000 × 0,8 = **6.400 m²**. No calcular directamente viviendas reglamentarias usando el área neta en lugar de la bruta; el registro carece aquí de una determinación reproducida de dicha superficie. Debido al riesgo, pendiente, desnivel, canal y mitigaciones descritas, la solución integral exige datos de topografía y estudio fundado correspondiente. La resolución de 2025 no se usa como prueba de que 114 siga siendo el máximo ni se aplica retroactivamente DS68.

**Prueba negativa:** un motor que devuelve una aprobación global a partir de esos cuatro valores, que inventa la densidad, que deduce el número de pisos desde altura sin declarar altura por piso, o que resta 21,35% como si el área de riesgo fuera una afectación de utilidad pública, falla la verificación.

## 6. Criterios de entrega técnica

1. Un cálculo trazable conserva la versión que usó, por qué aplica cada regla y qué evidencia local respalda cada parámetro. Informar por separado área de suelo, área de cálculo de coeficientes, área bruta de densidad, superficie geométrica, superficie computable y superficie útil: no son sinónimos.
2. El motor entrega un límite por regla, la intersección de límites efectivamente evaluados, comparación con escenario y lista de pendientes por evidencia; cuando faltan geometría, régimen o datos, puede exponer el parcial aritmético, pero no etiquetarlo como máximo integral.
3. Unidades/metadatos deben estar explícitos: ratios vs porcentajes, metros vs número de pisos, hab/ha vs viv/ha, m² brutos vs netos; verificar separadores numéricos chilenos sin adivinar valores ambiguos. Distinguir «no reglamenta» de lectura fallida.
4. Regresiones obligatorias: área 1.250 → 1.250 m²; 1.250,50 → 1.250,50 m²; ratio 0,7; coeficiente con separador ambiguo queda pendiente; lectura tabular CIP; cambio de límite primer piso vs superiores; afectación; densidad por versión/unidad/umbral; mezcla de zonas; rasantes y tramos; encargo con riesgo. Usar casos A/B y el fixture histórico DDU-348 para contrastar, sin afirmar que son permisos.
5. El software genera y comprueba cálculos reproducibles, identifica incertidumbre y prepara documentación. La decisión de diseño, suscripción profesional y resolución administrativa siguen manteniendo la frontera normativa descrita. El objetivo es minimizar trabajo manual y errores, no prometer una autorización que el sistema no puede emitir.


### Observación adicional: documentos escaneados

Se recuperó el [expediente público SMA](https://snifa.sma.gob.cl/General/Descargar/2060500044147) y se extrajeron localmente sus páginas 19–21 (CIP escaneado, marcas de escáner). El procesamiento con Tesseract español encontró menciones de altura, constructibilidad y ocupación en páginas 1–2 del recorte. Como la gráfica mezcla columnas, usos y notas, el lector dejó los tres datos numéricos sin confirmar y conservó las ubicaciones OCR; tampoco encontró un área predial real. No se guardó el expediente en el repositorio. Este caso es una prueba de localización y abstención, no de transcripción fiable cuadro por cuadro.
