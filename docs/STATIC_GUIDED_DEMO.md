# Recorrido estático de Edivetra — demostración ficticia

La carpeta [frontend/public/demo](../frontend/public/demo/) es una demostración
autocontenida de resultados **ejecutados previamente** con fuentes sintéticas
públicas del repositorio. No es el portal de cálculo, una versión SaaS ni una
interfaz que simula ejecución. No incluye JavaScript, servidor, formularios,
subida de archivos, almacenamiento del navegador, API, cuentas o servicios
externos. Los enlaces sólo navegan entre etapas o descargan archivos del ejemplo.
No hay nuevos datos reales, ni decisiones o aprobaciones implícitas.

## Probar localmente / preparar alojamiento estático

Desde la raíz del repo:

```sh
python -m http.server 8080 --bind 127.0.0.1 --directory frontend/public/demo
# Abrir http://127.0.0.1:8080/
```

Para un proyecto Vercel **separado**, no publicar el repositorio entero ni la
aplicación operativa. Configurar Root Directory `frontend/public/demo`, preset
Other (estático), sin comando de instalación ni compilación, Output Directory
`.`. La carpeta incluye `vercel.json` con esas decisiones, política de
contenido sin scripts/conexiones/formularios y noindex. No necesita variables
de entorno, API, funciones, bases de datos ni procesos. La aplicación principal
puede servir los mismos archivos estáticos en `/demo/index.html` si su hosting
mantiene los archivos públicos; no necesita montar un API nuevo. No se ha
creado, publicado o validado un despliegue en Vercel, ni se presume un plan
gratuito o permiso de alojamiento.

## Evidencia incluida

- LUMEN 12, ZIP público `frontend/public/examples/office-from-scratch/lumen-prueba-oficina.zip`:
  orden, plan listo, plan bloqueado por vínculo no declarado, tres propuestas
  literales, dos vínculos de metadatos, paquete real ejecutado/reproducido,
  recibo de operador, JSON de expediente y CSV antes/después. La página
  original rasterizada muestra llamada antigua; esa observación fue manual,
  no detección automática. Manifiesto de tamaños y SHA-256.
- IFC parcial: pequeño IFC ficticio y plantilla neutra A3 del repositorio;
  plan y archivo de salida reales, recibo y PDF/DXF exactos, PNG derivado
  del PDF, dos seleccionados/uno emitido/uno omitido/uno no seleccionado,
  ocho segmentos. El ejemplo no prueba procesamiento de tamaño máximo.
- Patio Norte: galería opcional ampliada, IFC y papelería originalmente ficticios, tres láminas A3 1:50 del flujo mixto declarado. 96/120/120 líneas, 12 Tags explícitos, recibo independiente anterior idéntico. Las tres vistas PNG a hoja completa derivan directamente de los PDF archivados; no son prueba de impresión o diseño. Los marcadores y objetos son decorativos; se excluye cualquier instalación, ingeniería, normativa o aprobación. El manifiesto exacto incluye procedencia, archivos originales y QA previa. Ver `docs/OFFICE_FLOOR_SYNTHETIC_DEMO.md` y `python scripts/static_patio_exhibit.py` para verificar el witness estático fijado sin reejecutar geometría.
- Patio Norte A/B: revisión sintética opcional precomputada, dos PDF de E-101 derivados como PNG y vinculados por manifiesto fijado al registro exacto. Un marcador decorativo DEMO-L03 se desplaza +1 m X; AR/EQ conservan observaciones de endpoints seleccionados, EL cambia uno y su posición de etiqueta. Las seis salidas B son nuevas, sus bytes difieren de A, cero históricos se retienen como actuales. No reemisión selectiva ni equivalencia visual. `python scripts/static_patio_revision_exhibit.py` verifica evidencias estáticas fijadas (no reejecuta).
- Apéndice Patio A/B: paquete de revisión por origen, previamente ejecutado y reproducido por el operador local; cuatro artefactos A explícitamente HISTORICAL, dos B explícitamente CURRENT, ninguna promoción de bytes históricos a actuales, ninguna emisión completa. El plan alternativo que elige EL HISTORICAL bloquea todos los miembros. El ZIP, manifiesto, plan, recibo y bloqueo son bytes de una sola prueba ficticia fijada. `python scripts/static_patio_review_exhibit.py` coteja los miembros con los dos archivos originales estáticos; no vuelve a ejecutar geometría.
- Exportación de proyecto de demostración desde el modelo real de dossier V1;
  el requisito de expediente tiene estado recibido, aplicabilidad pendiente,
  SHA exacto del JSON y ninguna revisión/presentación. No se vincula
  automáticamente ninguna evidencia de usuario y no se simula un estado verde.

Reproducir el ejemplo LUMEN (sólo fixture sintético público) con
`python scripts/generate_static_documentary_demo.py`, y la exportación
documental ficticia con `node scripts/generate_static_demo_project.mjs`.
Para el ejemplo nativo consultar el generador y manifiesto de su witness.
El ZIP de ejecución puede variar en bytes entre corridas; cada manifiesto fija
la corrida publicada, no se inventa un hash reproducible universal.

Verificación local de todos los hashes, el dossier V1 reproducido, los enlaces,
la navegación por teclado, viewport 1440/390/320, descargas byte exactas y
ausencia de red externa/persistencia:

```sh
PYTHONPATH=backend CHROMIUM_PATH=/path/to/chromium python scripts/smoke_static_guided_demo.py
```

Las dos ejecuciones muestran límites y abstenciones. No son un estudio de
productividad, compatibilidad real o validación comercial. El piloto operativo
se inicia localmente según las instrucciones descargables, con fuentes
autorizadas y revisión humana.
