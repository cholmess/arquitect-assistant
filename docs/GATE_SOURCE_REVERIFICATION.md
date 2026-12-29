# Relectura opcional de las fuentes exactas del control PDF/DXF

La comprobación del JSON de un recibo y su SHA-256 sólo verifica coherencia interna. Incluso con una política estricta, alguien podría fabricar todos los valores y recalcular los hashes. Este paso separado permite que el usuario suministre de nuevo las fuentes reales y el registro exacto para comprobar que el motor actual reproduce el recibo completo.

## API (multipart, explícita, no automática)

```text
POST /api/v1/issue-gate/reverify
receipt  = JSON del control PDF/DXF, política strict-native-literal/v2
register = CSV de registro actual exacto usado por ese control
files    = cada PDF/DXF original de ese control (repetir campo)
```

No solicita un segundo mapeo ni una configuración nueva: vuelven a usarse los bytes de vínculos embebidos y las cajas/atributos explícitos del propio recibo. Exige el conjunto exacto de nombres y hashes del inventario original declarado, sin omisiones, extras, alias de nombre por mayúsculas, duplicados o sustituciones. El SHA de registro debe ser exacto. El recibo debe tener el formato y digest canónico estricto vigente; no se restaura un digest mediante coerción de JSON antiguo. El orden de carga de archivos puede variar, pues se reproduce el orden original del recibo. Los tamaños reales se anotan en la nueva evidencia; el gate original declara hashes, no tamaños.

El trabajador documental aislado vuelve a ejecutar el verificador estricto sobre esos bytes. Se exige **igualdad completa de JSON canónico y digest de reporte**, incluso inventario, evidencias, estados, limitaciones y conteos. Un marcador estricto re-hasheado y artificialmente añadido a un recibo falso no basta: si las fuentes reales producen otro estado/campo, se rechaza con 422. También puede fallar ante diferencias de versión/plataforma del motor y deberá repetirse el control original; no se inventa tolerancia geométrica.

Resultado: `gate-source-reverification/v1`, estado `strict_gate_report_reproduced`, SHA del archivo de recibo exacto, digest del reporte original/reproducido, SHA de registro, vínculos/configuración, inventario real de nombres/hashes/tamaños, `gate_status` y conteos reproducidos, y digest propio `proof_sha256`. **Reproducir un control con pendientes no los resuelve**: su gate_status conserva review_required y sus conteos originales. `source_artifact_bytes_reread` y `report_semantically_reproduced` son true sólo después de la relectura y reproducción exactas de los originales declarados. Autoría, autenticación del registro, comprobación de revisión de proyecto vigente, contenido completo de planos y aprobación profesional quedan false. No modifica el recibo o ledger ni lo convierte automáticamente en otro estado.

No se suben/leen archivos externos a lo suministrado, ni se crea una base de documentos. Los archivos transitan como multipart/bytes temporales de la solicitud, que se cierran al terminar; no hay almacenamiento durable ni modificación de fuentes. Límites: 1–12 PDF/DXF, máximo 15 MiB cada uno, recibo 8 MiB, registro 256 KiB y **50 MiB de entradas totales incluidos recibo/registro**, salida 256 KiB. Admisión ASGI previa 56 MiB (incluye overhead), proceso aislado con transporte de salida acotada, 120s timeout y límite existente de dos trabajadores. Respuesta Cache-Control: no-store. No se cambia el consumo del gate/ledger; el endpoint es un paso explícito e independiente.

## Límite de confianza

La relectura comprueba el recibo contra el conjunto de bytes que el usuario declara originales y el registro que presenta. No prueba que esos bytes provengan de un emisor legítimo, que el registro represente el proyecto vigente, que se hayan declarado todas las láminas realmente necesarias, ni que el contenido técnico de los planos sea correcto. Un tercero aún puede fabricar un recibo de nueva generación a partir de otros archivos/registros coherentes; esta evidencia no es una firma ni certificado de origen. Si se vuelve a compartir únicamente el JSON de esta prueba, un receptor sin fuentes tampoco puede verificar independientemente la relectura.

## Pruebas

```sh
cd backend
python -m pytest -q tests/test_gate_source_reverification.py
```

22 pruebas específicas: recepción/relectura real en trabajador aislado; reproducibilidad de PDF/DXF sintético limpio y bundle retail completo; control bloqueado reproducido sin promoción; adversario con todos los marcadores/campos re-hasheados que pasa la inspección JSON interna, pero rechazado tras relectura real de los mismos archivos; faltantes/extras/nombre/case/hash/registro/config/vínculos/digest/política incorrectos; JSON duplicado/profundo/no finito; límites de transporte y timeout con liberación de slots. No son archivos reales de clientes ni certificaciones.

## Interfaz opcional

En **Control de entrega** (`/control-entrega`), abrir **Releer recibo con originales exactos (opcional)**. Seleccionar el JSON descargado de un control estricto, el CSV de registro exacto y el conjunto de PDF/DXF originales sin renombrar. No hay envío automático al seleccionarlos. Pulsar **Releer originales y reproducir recibo**. La coincidencia de la relectura de un control bloqueado muestra expresamente que sigue pendiente, y un rechazo no ofrece descarga de prueba. Se conserva el cuerpo de respuesta exacto del endpoint para descarga, sin reserializar JSON. Cualquier cambio de selección descarta la prueba anterior; cerrar el panel descarta sus entradas y cancela la espera del navegador. No implica que el servidor interrumpa un cálculo ya iniciado. El panel no tiene acceso a contexto del expediente, localStorage, sesión de entrega ni APIs de actualización; el archivo de prueba sigue siendo un artefacto independiente, no una aprobación.

**Integración:** componente autónomo `GateSourceReverification`, montado mediante un import y un elemento JSX en `IssueGate.js`. Mantener el resto de IssueGate y su integración de sesión de la rama actual; no sustituir el archivo por versiones antiguas del gate.

```sh
cd frontend && CI=true npm test -- --watchAll=false --runInBand GateSourceReverification.test.js IssueGate.test.js
CI=true npm run build
cd ..
CHROMIUM_PATH=/ruta/chromium python scripts/smoke_gate_source_reverification.py
```

El smoke usa la SPA de producción, FastAPI y el trabajador real en localhost. Incluye recibo limpio, fuente PDF manipulada con estado pendiente reproducido, recibo completamente re-hasheado rechazado, rechazo de histórico, comparación byte exacta de descarga contra respuesta HTTP, reinicio al cerrar y comprobación de almacenes del navegador sin modificaciones. Fixtures sintéticos únicamente.
