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
