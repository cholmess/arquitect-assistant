# Medición de una cohorte real (local, prospectiva)

Complementa las [capturas del operador](../operator/README.md), no las sustituye. Los archivos en esta carpeta son **plantillas vacías de ejercicio sintético**, sin clientes, documentos ni tiempos observados. No subir datos de clientes al repositorio. Mantener todo en la ubicación privada explícitamente autorizada por sus titulares.

## 0. Ensayo de orientación: primeros diez minutos (opcional, sintético)

Antes de la cohorte real, invitar por separado a dos coordinadores de oficina que no hayan construido el producto. TI prepara y verifica el entorno local; entregar al operador sólo el [ZIP LUMEN 12](../../../frontend/public/examples/office-from-scratch/lumen-prueba-oficina.zip), una sesión de navegador nueva y herramientas ordinarias para leer sus propios documentos. No entregar mapeos, configuraciones, resultados resueltos ni el ejemplo integrado. El facilitador conserva por separado hashes de los ocho originales, el encargo y la verdad predeclarada; no comparte la solución.

- **0–2 min:** orientación desde `/proyectos`; registrar si distingue cartera, ejercicio desde cero y ejemplo integrado.
- **2–4 min:** identificar el cambio declarado y preparar el proyecto ficticio con el alcance documental acotado.
- **4–7 min:** iniciar explícitamente la sesión del proyecto, elegir «Solo cambios literales» e identificar los tres roles necesarios.
- **7–10 min:** intentar la primera verificación nativa; registrar el primer resultado útil o el bloqueo exacto, dudas, ayuda solicitada y operaciones manuales. No dirigir al usuario a una respuesta ni exigir completar en diez minutos.

Detener la observación a los diez minutos aunque no se haya logrado una preparación completa. Si el operador decide seguir, conservar el resultado completo por separado: tres cambios literales objetivo y controles ajenos intactos, dos láminas con metadatos concordantes pero contenido no revisado, originales intactos; si se adjunta el expediente, debe quedar recibido sin revisión/presentación. El evaluador contrasta estas condiciones independientemente, conserva los recibos exactos y registra abandonos. [Ensayos sintéticos anteriores y sus límites](../../../docs/BLIND_OPERATOR_ACCEPTANCE.md).

Registrar tiempo activo, ayuda y fricción únicamente como observación de usabilidad. No insertar este ensayo en una cohorte `real_declared`, no extrapolar ahorro ni interpretar participación, interés o terminación como disposición a pagar. La cohorte real requiere fuentes autorizadas y revisión independiente posterior, con pago verificado por separado.

## 1. Congelar la secuencia antes de ver resultados

Copiar `enrollment-template.json` a esa ubicación. Definir por adelantado los episodios consecutivos del piloto (al menos cuatro, en al menos dos oficinas independientes). Usar IDs pseudónimos consistentes. `sequence` comienza en 1 y no admite saltos, scopes duplicados ni duplicar una oficina cambiando mayúsculas. Incluir dificultades, negativas y abandonos; no seleccionar sólo los casos que funcionaron. `kind=real_declared` únicamente para una cohorte realmente observada, no para pruebas ciegas internas, datos inventados ni controles plantados. Referenciar el registro de enrolamiento (`enrollment_ref`), declarar `all_consecutive_episodes_declared=true` sólo si corresponde. El programa no autentica estas afirmaciones ni certifica que la secuencia sea completa.

Por episodio, registrar la autorización vigente (`declared_authorized`, `pending`, `denied`), su referencia privada, el SHA-256 del **paquete de alcance congelado distinto de esa emisión** y mejor método incumbente real. Para autorización pendiente, no abrir originales; los datos desconocidos quedan `null`. Los campos de autorización, scope y método son obligatorios antes de registrar una captura autorizada. Si se modifica el enrolamiento antes de comenzar, congelar otra versión exacta y registrar el cambio; el hash no prueba el momento de congelación. No modificarlo para acomodar resultados.

## 2. Capturar la comparación existente

Para episodios autorizados usar los cuatro archivos del kit: `manifest.json`, `truth.csv`, `observations.csv` y `time.csv`, en orden de enrolamiento de los episodios efectivamente registrados. La verdad incluye **todos** los hechos × roles requeridos; no recortar los formatos no soportados. El método base incluye scripts/macros/CAD habituales, y ambas ramas llegan al mismo resultado revisado por un profesional independiente. Registrar siete fases de tiempo activo del equipo de oficina: setup, mapping, qa, rework, issues, release, reporting; incluir exportaciones, configuración, revisión manual y reparaciones. Separar las horas-persona de soporte y personalización del vendedor. Los intervalos de cada brazo son relativos a su comienzo; distintas personas pueden trabajar simultáneamente. No registrar como tiempo humano la espera del motor. Un episodio incompleto sin registros fiables queda pendiente o abandonado; nunca rellenar tiempos desconocidos con ceros.

## 3. Completar seguimiento y censar modalidades

Copiar `follow-up-template.json`, fijar `enrollment_sha256` a `sha256sum` del **enrolamiento exacto**. Para cada episodio pendiente/abandonado conservar `status` y `reason_ref`; no adjuntar métricas inventadas. Los episodios registrados (`status=recorded`) requieren los cuatro archivos anteriores con sus hashes exactos en `operator_input_sha256`: claves `manifest`, `truth`, `observations`, `time`. El programa recalcula el scorer desde los cuatro archivos, no confía en un reporte previo. Por cada fila registrada:

```json
{
  "episode": "E01",
  "status": "recorded",
  "comparable_scope_declared": null,
  "best_incumbent_declared": null,
  "independent_review_declared": null,
  "full_active_capture_declared": null,
  "permissions_current_declared": null,
  "review_ref": null,
  "artifacts": {
    "baseline": {"required_artifacts_reviewed": null, "elapsed_wall_seconds": null, "machine_wall_seconds": null},
    "assisted": {"required_artifacts_reviewed": null, "elapsed_wall_seconds": null, "machine_wall_seconds": null}
  },
  "modality": []
}
```

Reemplazar `null` por lo observado/declarado, no por supuestos. Las declaraciones son `true`, `false` o `null`. `review_ref` apunta a revisión independiente local, no a un recibo automático. Contar artefactos requeridos distintos realmente revisados, no cantidad de celdas. Medir segundos totales transcurridos desde inicio hasta paquete revisado y segundos de pared del motor (unión de intervalos de ejecución simultáneos, no sumarlos dos veces). Ambos por brazo, separados de horas-persona. La comparación no equipara tiempo de máquina a esfuerzo humano.

En `modality` incluir **exactamente una** fila `{ "role_instance": "ID de truth.csv", "code": "D", "evidence_ref": "referencia privada" }` por cada rol requerido congelado. El código refleja evidencia, nunca mera extensión de archivo:

- D: fuente nativa admitida; E: exportación literal ordinaria autorizada y cotejada. Ambas exigen elegibilidad congelada de todos los checks del rol.
- M: manual/no verificable; el trabajo humano y la revisión final cuentan completos, aunque el producto se abstenga.
- P: permiso/original pendiente; no cargar ni inferir. Impide el agregado de toda la cohorte.

## 4. Obtener el informe

En Linux local, desde el checkout revisado; sustituir rutas por las privadas autorizadas:

```sh
python scripts/pilot_cohort.py \
  --enrollment /ruta/privada/enrollment.json \
  --follow-up /ruta/privada/follow-up.json \
  --manifest /ruta/privada/manifest.json \
  --truth /ruta/privada/truth.csv \
  --observations /ruta/privada/observations.csv \
  --time /ruta/privada/time.csv \
  --output /ruta/privada/cohort-report.json
```

Si no hay ningún episodio registrado, omitir los cuatro argumentos de captura. La salida nueva es privada 0600, rechaza sobrescrituras; no contactar servicios, no almacenar originales ni publicar resultados. Un agregado se retiene si hay sintéticos, faltan episodios/oficinas, autorización, comparabilidad, fuentes requeridas, revisión final independiente, tiempos o calidad exacta. Un falso verde/errores críticos bloquea; una abstención explícita debe resolverse manualmente y su tiempo cuenta. No se descartan episodios fallidos para mejorar las cifras. El informe muestra el total y mediana por episodio del ahorro de esfuerzo de oficina, la sensibilidad oficina+vendedor, tiempos de pared/máquina y meta inicial ≥25% de esfuerzo activo total. No sustituye los criterios históricos más exigentes del [protocolo](../../../PILOT_EVALUATION.md) ni autentica datos, demuestra ROI, disposición a pagar, pago/renovación o autorización profesional. La evaluación de pago sigue siendo una decisión separada sobre evidencia real y autorizada.
