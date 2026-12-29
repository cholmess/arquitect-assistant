# Operador local: ensamblaje documental completo y recibo exacto

**Decisión de arquitectura:** no exponer estos archivos grandes en la API web
normal por ahora. El núcleo QA admite dos ZIP de 48 MiB + contrato de 2 MiB +
retiros de 32 KiB (~98 MiB de entradas), pero el transporte CAD compartido tiene
tope agregado de 70 MiB. El límite HTTP de `/issue-assembly` de 100 MiB no
convierte esa ruta en un servicio local autenticado ni garantiza recursos.
Cada ZIP puede expandirse hasta 120 MiB (240 MiB conjunto; en comprobación
posterior se añade el ZIP completo de hasta 120 MiB expandido), más estructuras
Python, regeneración CAD/PDF y buffers. No hay prueba de capacidad concurrente
para esos extremos. No se elevan caps existentes ni se crea endpoint/ingress.
El anfitrión local autorizado ejecuta **una operación a la vez** con 3 GiB de
espacio virtual, 90 CPU-s y timeout exterior de 120s. Si falta capacidad,
se abstiene; no entrega un paquete parcial deliberadamente. Los límites no
son garantía de rendimiento o soporte de todos los casos extremos.

## Flujo reproducible

La oficina conserva sus archivos originales y el ZIP anterior. Trabaja sólo
con contrato standalone y delta real de su regeneración, no IFC/híbrido ni
plantillas importadas. Usar un directorio de trabajo privado con autorización.
Los argumentos son archivos regulares; no ZIP arbitrarios, symlinks de salida
ni escritura sobre archivos previos. Si durante la lectura cambian el tamaño,
identidad del archivo o tiempos de modificación/estado, la operación se rechaza;
no asegura inmovilidad posterior de una ruta. El directorio privado elegido
es parte del límite de confianza local, no un directorio hostil compartido. El plan registra SHA y tamaños crudos de
los tres inputs y, si existe, JSON de retiros revisados. La revisión canonizada
del núcleo se mantiene separada. Cada salida es nueva, privada (0600), escrita
a un staging del derivado solicitado y publicada exclusivamente al terminar;
no se copia la fuente. Fallos manejados limpian staging; tras caída del host
revisar su directorio privado antes de retomar. No sirve red, no usa secretos.

```sh
# 1. Preparar plan y leer lista de cada nivel/especialidad.
timeout -k 2s 120s python scripts/contract_full_reissue_operator.py plan anterior.zip actual.json delta.zip --output plan.json
# 2. Tras revisar acciones y ningún retiro pendiente: copiar confirmación exacta.
timeout -k 2s 120s python scripts/contract_full_reissue_operator.py assemble anterior.zip actual.json delta.zip --plan plan.json --confirm SHA_PLAN --output actual-completo.zip
# 3. Reproducir el ensamblaje y auditar bytes de los miembros del archivo exacto.
timeout -k 2s 120s python scripts/contract_full_reissue_operator.py verify anterior.zip actual.json delta.zip --plan plan.json --confirm SHA_PLAN --full actual-completo.zip --output recibo-completo.json
```

Si aparece `retired_review_required` sin declaración, el plan dice no
ensamblable. La oficina revisa el alcance retirado y crea un JSON explícito,
por ejemplo `[["L2","otra"]]`. Ejecutar de nuevo los tres comandos incluyendo
`--retire retiros-revisados.json` y usar **nuevo** `--output plan-revisado.json`,
nueva confirmación exacta `SHA_PLAN`. No se retira automáticamente ni se borra
el ZIP anterior. No se reutiliza una revisión conocida para contenido revertido.
Cambiar incluso whitespace del contrato/retirement JSON o bytes del plan
invalida confirmación; volver a preparar. Antes de publicar el plan el operador
rechaza más de ocho orígenes activos, inventario proyectado fuera de límite,
y el mínimo conocido de bytes expandidos fuera de límite. Un plan ensamblable
no garantiza el tamaño final comprimido ni disponibilidad de CPU/memoria: los
controles de ensamblaje siguen siendo obligatorios. No renombrar contenido como emisión
aprobada. El output conserva bytes y revisión visible de hojas previas sin
cambio, no las declara reemitidas con fecha nueva. La herramienta deja el CLI
QA anterior disponible, sin cambiar su semántica.

El `verify` independiente reproduce exactamente el ZIP final completo, verifica
orígenes activos del compilador, coteja artefactos copiados con bytes previos o
delta exactos, rechaza output alterado o recomprimido, y registra en un recibo
compacto (≤128 KiB) SHA de los archivos, plan, confirmación, ZIP/manifest y
conteos de hojas conservadas, delta, orígenes y retiros. Una huella propia no
es firma ni prueba de autoría/precedente auténtico; sólo alcance documental
reproducido desde los inputs aportados. No aprobaciones, diseño, revisión de
fidelidad visual, estado vigente, entrega o presentación. Adjuntar este JSON
como **evidencia recibida** del dossier, nunca como revisado; custodiar
los ZIP/contratos/plan originales por separado. El inspector tipado admite el recibo compacto como declaración autocontenida, no como verificación de los archivos ausentes (véase abajo).

## Evidencia reproducible

`python scripts/benchmark_full_contract_operator.py` usa únicamente dibujos
sintéticos de 10 especialidades y 2 niveles, en archivos temporales privados.
Ejecuta CLI aislado para plan/ensamble/verificación de A→B→C→D, rechaza contrato
crudo cambiado y retiro no confirmado, compara todos los artefactos contra
previo/delta exactos, mantiene bytes previos, y reporta tiempos CPU/wall,
RSS máxima y tamaños comprimidos/descomprimidos. No publica archivos ni
instala servicios; no es prueba de carga máxima, trabajo humano o ROI.

Resultado observado (un proceso por comando, semilla sintética):

| Nueva revisión | Hojas activas / conservadas / delta / retiro | ZIP completo | Recibo | Plan / ensamblaje / verificación (wall s) |
|---|---|---:|---:|---|
| B | 20 / 18 / 2 / 0 | 138629 B | 2085 B | 1.132 / 1.473 / 1.957 |
| C | 20 / 10 / 10 / 0 | 139990 B | 2086 B | 1.062 / 1.919 / 3.052 |
| D | 19 / 19 / 0 / 1 | 133372 B | 2181 B | 1.283 / 1.624 / 2.185 |

Mayor entrada combinada 215419 B; previa+delta expandida máxima 722799 B,
pico RSS por proceso 147956 KiB (~144.5 MiB), CPU máximo por operación 2.596s.
Estos tamaños son muy inferiores a los límites publicados: no permiten
extrapolar capacidad de ZIP 48 MiB, 72 hojas densas o simultaneidad. Rechazó
contrato raw modificado y retiro sin confirmación en procesos separados;
archivos previos, deltas, contrato y artefactos conservados iguales byte por
byte. Agregado en `scripts/benchmark_results/full_contract_local_operator_synthetic.json`.

La auditoría independiente también reprodujo una novena procedencia activa
con ocho revisiones sucesivas de especialidades distintas: antes, el plan
indicaba que podía ensamblarse y el ensamblaje lo rechazaba. Ahora se rechaza
antes de emitir confirmación de operador. No se amplían los límites.

## Inspección opcional en dossier (sólo recibo compacto)

**Inspeccionar recibo JSON** admite `documentary-contract-operator-receipt/v1` (≤128 KiB). Comprueba autodigest, esquema fijo, entradas y tamaños declarados, revisiones distintas, coherencia aritmética de preservados/delta/activos/orígenes y lista explícita única de retiros. No contiene inventario de miembros ni lista completa de acciones por lámina: estas comprobaciones no pueden certificar bytes, origen o retiro real. El navegador vincula huella exacta del JSON seleccionado, digest incrustado, métricas, referencias y alcance (incluida lista de retiros) a esos mismos bytes.

La inspección no recibe ni reproduce ZIP anterior/delta/completo, contratos ni plan. Las marcas de verificación local previas se leen como declaraciones. Una alteración coherente de identidad hash puede producir un recibo autoconsistente; no autentica que la operación o revisión ocurriera. **Adjuntar como recibido** es explícito, sólo metadatos del JSON exacto al requisito elegido, nunca revisión/entrega/estado técnico. Mantener los archivos exactos privados para la reproducción local independiente descrita arriba. No cambia rutas de geometría ni presupuestos existentes.
