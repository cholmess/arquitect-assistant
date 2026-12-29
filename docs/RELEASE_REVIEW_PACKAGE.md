# Descarga de paquete de revisión documental (sesión transitoria)

Una oficina necesita transferir el expediente que está revisando a otra
persona o a su sistema habitual. En **Expediente de cambio**, después de
conservar el expediente JSON exacto de una sesión vigente, aparece una
acción explícita **Descargar paquete de revisión de esta sesión**. No hay
envío automático, destinatarios, acreditación, firma, conformidad ni
publicación en otro sistema. No se cambia el estado de un requisito. Puede
descargarse también un expediente bloqueado para facilitar resolver
pendientes; no se denomina liberado.

El botón utiliza exclusivamente las cinco referencias exactas retenidas en
esa sesión. Vuelve a aportar los archivos al motor documental aislado, que
reproduce el expediente desde cierre, control estricto, registro y vínculos.
Exige igualdad byte por byte del JSON original producido por el motor; si
cambió la lógica vigente o cualquier fuente, se debe preparar un expediente
nuevo, no normalizar, rehashar ni promover el anterior. El navegador vincula
la respuesta al SHA del expediente retenido, comprueba el SHA de todos los
bytes del ZIP recibido y relee el contenedor exterior almacenado: siete
nombres exactos, registros locales/centrales contiguos, CRC, tamaños y SHA
de cada miembro frente a las cinco referencias retenidas; el manifiesto
debe conservar su digest, conteos y estados pendientes y la lista debe
mantener decisión/revisor/evidencia humana en blanco. Esto detecta una
respuesta internamente re-hasheada que sustituya una fuente o declare una
decisión humana; no autentica el servidor ni revalida fuentes IFC/PDF.
La solicitud no sigue redirecciones ni cruza el mismo origen. Se verifica
la vigencia de la sesión durante lectura, relectura y descarga. El botón queda disponible al volver a la pantalla en la
misma SPA, sin volver a seleccionar archivos. Una respuesta demorada de una
sesión cerrada o modificada no puede descargar.

El ZIP exterior es un contenedor fijo de siete miembros, sin descomprimir ni
aplanar el ZIP de cierre:

- `cierre-documental.zip`: bytes originales exactos del cierre (incluye
  originales DXF de atributos y copias, cuando aplican).
- `control-entrega.json`: reporte estricto exacto del control.
- `registro-laminas.csv`: registro externo exacto.
- `vinculos-cambio-lamina.csv`: vínculos explícitos exactos.
- `expediente-cambio.json`: recibo de expediente original exacto.
- `revision-planos.csv`: lista generada por la reproducción del expediente,
  idéntica a la descarga separada actual (UTF-8 con BOM); campos humanos
  en blanco, contenido del plano no revisado.
- `paquete-revision.json`: estado declarado bloqueado o pendiente, hash del
  expediente, SHA/tamaño de los seis
  miembros y su propio SHA canónico. No es firma ni autorización.

**Planos originales y alcance:** no se agregan ni se suministran los PDF/DXF
originales del control de entrega a este endpoint. No se vuelve a leer su
contenido. La relectura existente de los DXF de atributos de cierre original
y copia *dentro del ZIP de cierre* es independiente del control. El nuevo
paquete no autentica la autoridad del registro/recibos, no prueba completitud
de la asociación cambio-lámina, ni verifica geometría, cálculo o normativa.
No equivale a entrega oficial; la persona puede usarlo en su flujo
habitual de revisión sin inferir una aprobación.

## Límites y aislamiento

`POST /api/v1/release-ledger/review-package`, multipart exactamente
`closure`, `gate`, `register`, `mapping`, `ledger_json`; nombres duplicados o
campos adicionales rechazados. Límite 34 MiB de cuerpo (16 + 8 + .25 + .25
+ 8 MiB por archivo y sobrecarga); límite familiar anterior 30 MiB no cambia.
El CSV generado tiene límite 8 MiB; el ZIP exterior byte y suma de miembros
no superan 42 MiB. Contenedor almacenado, nombres fijos sin ZIP64,
determinista, readback exacto y comprobación del inventario, no se extraen
miembros a disco. El cierre anidado conserva los límites del verificador
existente. El backend usa el mismo transporte de trabajador documental
aislado, captura binaria acotada específica, recursos/tiempo y concurrencia
existentes, `Cache-Control: no-store`. No se admiten registros locales
anidados ocultos ni datos residuales tras un flujo DEFLATE; el cierre debe
ser un ZIP ordinario compatible con el escritor generado, no un contenedor
con miembros invisibles, comentarios o metadatos adicionales. La sesión no conserva el nuevo ZIP ni
agrega archivos persistentes; sólo se descarga tras acción humana.

Pruebas: backend `tests/test_release_review_package.py` (incluye cierres
CSV, XLSX/DOCX y DXF de atributos mixto, bloqueo, cinco bytes exactos,
recibo manipulado rehashado, cambios de fuente, ZIP anidado duplicado,
request duplicado, aislamiento y límites); frontend
`reviewPackageSource.test.js` (sesión exacta, hashes, tamaño, respuesta
demorada/obsoleta). Tras build, `CHROMIUM_PATH=/ruta/chromium python
scripts/smoke_release_review_package.py` ejecuta el flujo completo sintético
de sesión, descarga explícita, comprobación de los miembros e invalida una
respuesta HTTP real demorada al cerrar sesión.
