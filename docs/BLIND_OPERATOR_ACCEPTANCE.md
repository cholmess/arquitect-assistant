# Prueba ciega interna del recorrido de oficina

Primer ensayo independiente con el build local congelado `68b667a`, escritorio 1440×1000. **Datos inventados; operador simulado independiente; no es una prueba con cliente ni una estimación de tiempo/ROI.** El build congelado precede las correcciones posteriores de teclado y validación del ZIP local.

## Criterio antes de observar el resultado

Entregar sólo instrucciones en lenguaje corriente, una decisión ficticia declarada, tres documentos nativos independientes (XLSX, CSV, DOCX), un PDF, un DXF y el registro externo vigente. No proporcionar configuración, CSV de enlaces preparado, instrucciones de implementación, ejemplo integrado, código ni API. El operador puede leer sus propios archivos y usar la interfaz del producto; el evaluador conserva por separado los hashes de ocho entradas y la verdad de control.

Resultado esperado: dos valores nativos requieren cambio, uno ya coincide, dos láminas tienen código/revisión literal correspondientes y ambas continúan pendientes de revisión de contenido. No modificar otros datos ni aprobar, presentar o emitir planos. El expediente se adjunta al requisito correcto exclusivamente como recibido.

## Resultado observado y comprobado por separado

| Señal | Resultado |
|---|---:|
| Interacciones lógicas de la interfaz | 88 |
| Diálogos de selección / archivos fuente elegidos | 5 / 6 |
| Reingreso de archivos durante la sesión | 0 |
| Cambios propuestos / ya coincide / bloqueos | 2 / 1 / 0 |
| Láminas con metadatos coincidentes | 2 |
| Dependencias tabulares verificadas | 3 |
| Láminas revisadas en contenido | 0 |
| Evidencia vigente en requisito | 1, recibida sin revisión |

Otro evaluador cotejó la verdad predeclarada: ocho archivos de entrada conservan SHA-256; el CSV y XLSX cambian sólo la celda/valor objetivo, incluyendo preservación de cantidades, notas y filas ajenas; el DOCX se conserva byte a byte. Los dos enlaces literales coinciden con el registro. El expediente queda `human_drawing_review_required`; la evidencia en el dossier referencia exactamente su hash de bytes, sin revisión ni presentación. Los PDF/DXF contienen deliberadamente estados distintos del modelo en el contenido; coincidencia de viñeta no equivale a concordancia del plano.

Interacciones: 18 creación/navegación del proyecto, 32 cierre, 22 control, 11 expediente, 5 adjunto/exportación. Se excluyen lecturas pasivas y conducción del navegador por el arnés. No hubo que preguntar al desarrollador. El diálogo de confirmación requiere cerrar explícitamente; una espera del arnés de 30 segundos después de adjuntar se excluye de toda conclusión de productividad.

## Fricción y próximos contrastes

- Leer hoja, fila, encabezados, delimitador y alias en archivos propios sigue siendo necesario cuando no se conoce el esquema. La guía de campos observados es alternativa explícita, no inferencia de estructura.
- Una cotización/pedido del proveedor corresponde al rol tabular presupuesto/cubicación si así lo declara el profesional; conviene explicar esa equivalencia, no asignarla automáticamente.
- El usuario repite unidad/alias según roles. Un perfil para esquemas repetidos evita recaptura, con archivos nuevos, comprobación del localizador y revisión exacta obligatorias.
- La selección visual de viñetas PDF, lectura de tags DXF y sugerencias de pares literales funcionaron sin ayuda. El expediente todavía requiere declaración expresa de vínculos y revisión humana.
- Conservar y descargar son acciones separadas; el dossier portable conserva sólo metadatos, por lo que los archivos de salida deben guardarse aparte bajo control de la oficina.

Próxima puerta comercial: repetir con documentos autorizados de una oficina real y tareas comparables, medir el esfuerzo activo de preparación, mapeo, verificación, corrección y revisión, registrar abstenciones y contrastar con su proceso normal. Un resultado sintético correcto no prueba que un cliente pagaría ni que el producto soporte su formato.

## Segundo ensayo independiente: LUMEN 12

Otro operador técnico simulado recibió únicamente los ocho originales de la prueba pública LUMEN 12, sin configuración ni solución, y usó el build congelado `c418782` desde un proyecto nuevo. Los documentos fueron creados expresamente para este ejercicio ficticio, no se derivaron de una oficina real.

- Tres dependencias nativas requirieron una sustitución literal; se verificaron y exportaron las tres. El evaluador comparó independientemente todas las celdas/valores leídos de las tablas CSV, XLSX y DOCX: un único cambio objetivo por archivo, controles y cantidades conservados; ocho originales con SHA-256 intacto. No se afirmó fidelidad total del formato.
- Dos enlaces literales de viñeta PDF/DXF coinciden con el registro externo. En el contenido de una lámina permanece el modelo anterior y en la otra figura el nuevo. Las dos filas del expediente terminaron `not_reviewed`, sin revisor, decisión ni evidencia humana.
- Un cambio, tres dependencias, dos coincidencias de metadatos, cero revisiones de contenido, cero bloqueos del alcance tabular. El JSON exacto se adjuntó sólo como recibido; el proyecto exportado registra 1/6 requisitos recibidos, 0/6 revisados y 0/6 presentados.
- Fricción real: descargar por sí solo no guardó el ZIP en la sesión. Al volver a seleccionarlo manualmente, la preparación independiente funcionó, pero los botones de conservación en sesión quedaron deshabilitados sin una explicación accionable. Esto motiva una recuperación explícita, no guardar automáticamente ni considerar el contenido revisado.

Se trata de dos recorridos sintéticos con operadores simulados técnicos. No validan tiempo humano, ahorro, facilidad para un usuario no técnico, capacidad de una oficina real, seguridad de ingeniería, ni demanda comercial.

## Tercer ensayo: ORIÓN 34, abstención parcial (sintético)

Otro operador técnico simulado partió de nueve antecedentes nuevos ficticios: decisión explícita, autorización separada de una exportación literal operacional, XLSX con una fórmula dependiente, dos CSV, PDF/DXF y registro de emisión. Sin configuración ni enlaces preparados; build local congelado. La obligación de reemitir el XLSX por su autor quedó como requisito separado. No se publicó la fuente de este ensayo.

- El operador inspeccionó el XLSX original y detectó la fórmula; usó la guía de encabezados sin declarar autorización de modificar ese archivo. **No ejecutó la verificación negativa completa del XLSX**, de modo que no se cuenta como rechazo observado por el operador. El evaluador técnico independiente sí ejecutó el caso sintético de control: la fórmula bloqueó la exportación, pese a una dependencia literal válida.
- En el alcance autorizado de dos registros CSV hubo dos valores objetivo modificados, sin otros cambios en las celdas/filas leídas. El evaluador comparó por separado ambos originales y copias, verificó los nueve hashes de entrada intactos, y cotejó cuatro miembros archivados contra las descargas exactas. No afirma equivalencia con la planilla nativa ni fidelidad integral de otros formatos.
- Dos títulos PDF/DXF coinciden con la revisión declarada; se invirtió deliberadamente el orden de páginas/layouts. La lámina de contenido obsoleto y la de contenido nuevo continuaron ambas `not_reviewed` en el expediente, con campos de revisión humana vacíos.
- Proyecto simulado: 7 requisitos activos, 5 con revisión **documental declarada por operador simulado**, 2 pendientes explícitos (corrección/revisión profesional del cuerpo del plano y reemisión nativa por autor), 0 presentados, 0 no aplicables. El expediente de dos dependencias no oculta el requisito nativo ausente.
- Fricción observada: identificador de campo en lenguaje natural no válido con error genérico y recaptura de mapeo; sintaxis de rectángulo sin corchetes deja búsqueda deshabilitada; la distinción autorización documental vs validación profesional requiere texto más preciso; guía de encabezados no muestra al operador el estado de fórmula del objetivo; captura repetida de estado y revisión.

Este ensayo comprueba que el alcance operativo parcial y los pendientes explícitos pueden coexistir; no prueba aceptación profesional, facilidad para una persona no técnica, horas/ROI, cobertura real de formatos ni disposición a pagar.
