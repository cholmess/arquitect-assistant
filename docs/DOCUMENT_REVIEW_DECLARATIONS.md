# Declaraciones de revisión documental por lámina (local, prototipo)

Una vez preparado el expediente exacto, el revisor puede registrar su
observación declarada por cada lámina explícitamente afectada. No sustituye la
revisión técnica, no cambia el estado del proyecto y no autoriza emisión. No
hay emisión automática ni almacenamiento de fuentes en el producto. El núcleo
local y el operador web acotado se describen a continuación.

## Usar los cinco archivos del paquete de revisión existente

Extraer manualmente los cinco archivos exactos a un directorio autorizado
(y conservar íntegro el ZIP). En el host local, con dependencias existentes:

```sh
# Orden exacto en cada comando (cierre / control / registro / vínculos / expediente)
FILES='cierre-documental.zip control-entrega.json registro-laminas.csv vinculos-cambio-lamina.csv expediente-cambio.json'
timeout -k 2s 120s python scripts/document_review_declarations.py template $FILES --output plantilla.json
```

Copiar `plantilla.json` a `declaraciones.json` en su espacio controlado. No
editar campos de identidad, revisiones, hashes ni datos congelados. Para cada
fila única por lámina, con todos los cambios afectados explicitados:

- `reviewer_declared`: responsable declarado; no se autentica su identidad.
- `date_declared`: fecha declarada ISO `AAAA-MM-DD`.
- `decision`: exactamente `reviewed_content_declared` (contenido revisado según
  declaración), `correction_required` (corrección requerida), o `pending`
  (pendiente). No hay opción aprobado/entregado/enviado.
- `note`: nota humana de hasta 500 caracteres; texto declarado, no comprobado.
- `evidence_ref_declared`: referencia concreta del cuaderno de revisión,
  anotación o evidencia local, hasta 300 caracteres; no se abre ni se autentica.
- `evidence_locators_declared`: copiar uno o más objetos exactos de
  `source_locators` (formato, nombre, SHA, página PDF o layout DXF). Esto
  declara a qué fuente se refiere la nota; no demuestra que fue inspeccionada.

Registrar todos los IDs, incluso pendientes con nota y localizador. No añadir
filas ajenas, eliminar filas, editar códigos/revisiones/valores de origen ni
usar un recibo anterior. Un expediente bloqueado requiere primero resolver el
bloqueo y generar uno nuevo; aquí no se permite aparentar revisión de alcance
incompleto o desactualizado. La herramienta reejecuta exactamente los cinco
archivos y exige los bytes del expediente original, no sólo su autodigest.

```sh
timeout -k 2s 120s python scripts/document_review_declarations.py build $FILES --declarations declaraciones.json --output recibo-revision.json
timeout -k 2s 120s python scripts/document_review_declarations.py verify $FILES --declarations declaraciones.json --receipt recibo-revision.json
```

No sobrescribe archivos. Límites existentes de paquete/inputs, 2 MiB de
plantilla/declaraciones/recibo, 75 CPU segundos y 3 GiB de memoria virtual;
ejecutar como operación local aislada con timeout. El recibo determinista liga
la huella SHA exacta del expediente, manifiesto, fuentes del expediente,
declaraciones crudas, identidad de lámina/revisión, localizadores, cambios,
notas e inventario de decisiones. No altera archivos originales.

El estado `received_only_human_declarations` puede adjuntarse como evidencia
**recibida** del dossier usando la función genérica; no es comprobación
independiente del contenido, no autentica identidad ni origen, no demuestra
cobertura completa de impacto, ni acredita que los PDF/DXF originales del
control estén vigentes. Se releyeron los cinco archivos del expediente, **no**
los PDF/DXF originales del control. Los archivos de origen del cierre que
existen dentro del ZIP se verifican sólo según los límites de ese cierre. Una
recepción puede contener correcciones o pendientes. Sólo la revisión humana y
el procedimiento autorizado de la oficina determinan aceptación técnica.

Pruebas sintéticas: repetición exacta, las tres decisiones, múltiples cambios
por lámina y dos láminas, rechazo de selección de página de otra lámina,
revisión/ID/hash obsoletos, duplicados/faltantes, tipos inconsistentes,
recibos rehash alterados, alegaciones estructuradas de aprobación/envío,
expediente bloqueado y CLI real sin sobrescritura. No son pruebas de trabajo
humano real ni de ahorro/aceptación comercial.

## Operador web: ZIP archivado explícito

En **Expediente de cambio → Declaraciones humanas por lámina archivada**,
seleccionar el ZIP exacto ya descargado, elegir **Preparar declaraciones por
lámina** y llenar cada fila (responsable/fecha/decisión/nota/referencia y
localizadores exactos). La aplicación no selecciona declaraciones por defecto.
**Comprobar declaraciones recibidas** reproduce el ZIP de revisión completo en
un proceso aislado y valida la declaración contra los cinco miembros exactos.
El ID de fila incluye además el SHA, tamaño y manifiesto del ZIP archivado.
Descargar explícitamente el recibo y, para futura reproducción, los bytes JSON
exactos de las declaraciones originales. Custodiar ambos junto al ZIP, fuera
de la aplicación. El navegador reconstruye los campos congelados a partir del
ZIP elegido y exige el recibo completo correspondiente al JSON enviado. Cambiar
cualquier entrada o elegir de nuevo un archivo del mismo nombre descarta el
recibo anterior; no se recupera ni se guarda automáticamente.

Rutas específicas `document-review-template` (43 MiB multipart) y
`document-review-build` (45 MiB multipart: ZIP ≤42 MiB y JSON ≤2 MiB);
no se elevan los límites generales. El replay existente de paquetes archivados conserva su alcance. El recibo se puede inspeccionar y adjuntar explícitamente como **recibido**,
no como un tipo de aprobación. Para reproducción archivada independiente se
puede ejecutar `archive_build(raw_zip, original_declarations_raw)` en el núcleo
local y comparar el objeto completo y su digest. No relee originales de plano.

### Inspección posterior del recibo, sin originales

El diálogo existente **Inspeccionar recibo JSON** admite ahora el tipo
«Declaraciones humanas por lámina». Valida únicamente el JSON autocontenido:
esquema y digest, IDs/revisiones/locadores exactos declarados, decisiones
permitidas y población/cambios coherentes; rechaza conteos, IDs o referencias
contradictorios incluso rehashados y cualquier promoción estructurada a
aprobado/revisado por el sistema/presentado/autenticado. No recibe ni reproduce
el ZIP, expediente, JSON original de declaraciones o planos PDF/DXF. Una
alteración completamente coherente podría obtener la misma clasificación de
consistencia: no prueba autoría ni que una persona haya realizado la revisión.
Para verificar el archivo exacto, volver al operador archivado o núcleo local.

La inspección no adjunta automáticamente. **Adjuntar como recibido** registra
los bytes/hash exactos del JSON en el requisito vigente elegido por el operador,
no su contenido ni una revisión/entrega. No establece que ese requisito sea la
misma revisión del recibo: el expediente y el requisito deben cotejarse por el
responsable. Las decisiones humanas y notas siguen siendo declaraciones.
La interfaz contrasta los miembros almacenados, las huellas y los vínculos del paquete local antes de exponer la plantilla recibida. Valida además las fechas ISO, texto literal imprimible y selección de localizadores antes de solicitar el recibo; conserva la validación del motor como autoridad sobre la estructura. El recibo descargado debe coincidir con el JSON canónico exacto, no sólo con una representación equivalente. La configuración del proxy piloto mantiene los límites específicos de 43/45 MiB antes de la regla común de 30 MiB de los demás endpoints de expediente. No se ha desplegado el proxy.

En la inspección de un recibo recibido sin sus fuentes, un tamaño de ZIP declarado debe al menos permitir su estructura de siete miembros no vacíos. El navegador contrasta su digest propio, decisiones declaradas, conteos, referencias y explicación de alcance con los bytes JSON seleccionados, no sólo con el SHA del archivo que devuelve la API. Una respuesta sustituida que afirma revisiones inexistentes o altera referencias no habilita adjuntar. Una declaración íntegramente inventada pero coherente sigue pudiendo ser recibida como evidencia no autenticada; no certifica trabajo real del revisor.
