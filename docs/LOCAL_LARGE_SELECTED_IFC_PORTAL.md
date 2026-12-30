# Portal local experimental: borrador nativo de ocurrencias seleccionadas

**Separado del portal ordinario y de la aplicación principal.** No habilitado
por defecto, sin ruta en main.py, sin proxy/Nginx/Compose, sin servicio
público ni soporte Docker Desktop. Una sesión de operador en Linux x86_64 de
confianza, sólo un IFC original a la vez. No documentos de terceros sin
autorización. El portal ordinario conserva sus límites y rutas.

## Instalación y capacidad

Tras el [preflight local](LOCAL_OPERATOR_ADMIN_PREFLIGHT.md) y revisión de TI,
se exige capacidad visible >=8 GiB total, >=6 GiB disponible (incluyendo
límites de memoria cgroup visibles), >=2 CPU, y confirmación explícita de
equipo dedicado de confianza. Esta comprobación no califica los límites
ocultos, la presión posterior, el navegador ni la capacidad de trabajos
concretos. No iniciar con otros trabajos pesados. El portal utiliza un
coordinador web limitado a 3 GiB AS, un proceso coordinador por operación
(2 GiB AS soft/3 GiB hard, CPU 90s), workers existentes acotados
(3 GiB AS con sus propios límites CPU y wall), un único cupo para todas las
operaciones incluyendo carga, limpieza y envío. Son límites por proceso,
no aislamiento del SO ni garantía de RAM/swap/capacidad. La prueba sintética
ASGI no demuestra el rendimiento de cargas máximas o de cada equipo.

```sh
python -I -B scripts/large_selected_ifc_portal.py \
  --enable-large-selected-local-portal --confirm-dedicated-trusted-linux --port 8766
```

No usar el puerto del otro portal. El launcher imprime un enlace con token
aleatorio de esa sesión en fragmento. Abrir sólo en navegador/perfil limpio
del mismo equipo; no compartir, copiar en tickets, usar proxy, túnel o
acceso remoto. El portal rechaza cookies ambientales, cabeceras de proxy,
origen/Host/par/servidor no locales, HTTPS inesperado y consultas con query.
No registra acceso; cerrar sesión con Ctrl+C y comprobar el proceso terminado.
La aplicación nunca guarda fuentes ni salidas en almacenamiento de servidor;
archivos que el operador descargue y el estado del sistema/navegador siguen
bajo su custodia (no garantía de borrado de swap, telemetría o cachés).

El launcher no se arrancó aquí en condiciones no calificadas. Las pruebas ASGI
sintéticas usan el mismo guard, transporte y subprocesos reales, no son una
calificación de una estación de trabajo de oficina.

## Contrato binario (sólo para esta interfaz)

POST exacto en el origen local, `Authorization: Bearer <token>`,
`Origin` local exacto, `Content-Type: application/octet-stream`, longitud
exacta, sin compresión ni multipart. `X-Large-Selected-Meta-Length` indica
bytes de metadato canónico UTF-8 (máx. 16 KiB). Seguido por los archivos
crudos **en el orden de la ruta**. No hay nombres de rutas de sistema,
lecturas de archivos del servidor proporcionadas por cliente ni endpoints
de carga/descarga persistentes.

Metadato: `{"schema":"large-selected-local-inputs/v1","parts":{...}}`
con cada parte `{"name":"...","bytes":exact_integer,"sha256":"..."}`.
En execute/verify se añade `confirmation_sha256` del plan exacto
explícitamente revisado. Claves exactas, nombres compatibles con el core,
sin separadores de ruta. Primero se verifica el metadato y límites, luego
cada parte se coteja por tamaño y SHA antes de cualquier worker. Recipe,
inventario, selección y plan se cotejan con los originales; no se conserva
confirmación anterior.

| Operación | Partes crudas, orden | Salida |
|---|---|---|
| /inventory | source | inventario exacto de ocurrencias |
| /template-inventory | template | catálogo exacto de viñeta |
| /template-preview | template,request | revisión exacta de la viñeta |
| /plan | source,inventory,declaration,template,recipe | plan seleccionado exacto, puede bloquear |
| /execute | source,inventory,declaration,template,recipe,plan | uint32 BE longitud de recibo + recibo exacto JSON + ZIP exacto |
| /verify | source,inventory,declaration,template,recipe,plan,archive | recibo exacto tras reproducción e inspección independiente |

Topes: origen IFC 96 MiB, inventario/plan cada uno 2 MiB, declaración/
recipe/request cada uno 512 KiB, DXF plantilla 15 MiB, archivo 48 MiB, total
166 MiB **incluido metadato**, catálogo/vista previa de plantilla 2 MiB,
recibo 128 KiB. Sin spool a archivo. El servidor construye buffers acotados
en memoria, no transmisión sin copias ni garantía de RAM para todo equipo.
Un desajuste o exceso devuelve 4xx, no entra al worker; si el cupo ya está
ocupado, rechaza 429 sin cola. Carga 60s, coordinador completo 240s (más
hasta 2s de limpieza de grupo), envío 30s. Se vigila desconexión durante
trabajo; cancelación envía señal al coordinador, espera la recolección
efectiva del hijo activo y mata el grupo restante sin liberar cupo antes.
No se mata/trunca una operación anterior para aceptar otra.

Las operaciones usan el core tipado
[large selected native](LARGE_SELECTED_IFC_GEOMETRY_PREPARATION.md) y
verificador de artefactos existentes; el coordinador no ejecuta operaciones
arbitrarias del worker. Las dos operaciones de plantilla son fijas y sólo
de lectura. La salida también se enlaza con los originales exactos y el
plan con el registro de ocurrencias seleccionadas/no seleccionadas.
Los mismos límites nativos siguen en vigor. Una operación inválida o
no reproducible no entrega resultados parciales. No reutilizar un resultado
fuera de sus originales.

Todos los borradores requieren propósito visible
`PARTIAL SELECTED OCCURRENCES`, revisión independiente posterior a ejecución
y el aviso de borrador existente. El recibo acredita la revisión semántica de
ese paquete con sus originales, no una planta completa ni visibilidad/plot
equivalente, firma, autorización profesional, sistema de ingeniería, cambio
de estado del proyecto o reissue histórico. Sin inferencia de disciplinas,
selección, alineación o emisión. Para otras cargas o necesidad de control
de ruta exacta, conservar la CLI local antes documentada.
