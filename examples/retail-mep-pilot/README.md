# Piloto sintético de emisión MEP · Local comercial 017

**No es un proyecto real, no construir, no representa planos de ingeniería ni aprobación profesional.** Todo el contenido del ejemplo fue creado para probar el control documental.

## Caso y comprador que vale la pena validar

Una especialidad sanitaria entrega especificaciones, cuadro de artefactos y presupuesto por local. El responsable aprueba sustituir el identificador de modelo de un artefacto (FX-LAV-01, GR-100 → GR-200); no se decide ningún parámetro de ingeniería, precio, cantidad ni factibilidad. Cada documento procede de una herramienta independiente, tiene otra nomenclatura local y debe conservar el formato de oficina:

| Fuente | Dato explícito |
|---|---|
| XLSX · cuadro | `Equipos`, fila de encabezados 2, ID local SAN-LAV-01, celda B4 |
| CSV · BOQ | ID local BOQ-LAV-01, item 6.1.1, columna Modelo |
| DOCX · EETT | tabla directa 1, encabezado fila 1, ID local ET-LAV-01, T1:R2C2 |
| PDF · láminas | SAN-101, página 1, revisión C; SAN-601, página 2, revisión B |
| DXF · layouts | PLANTA y DETALLE, atributo de código SHEET y revisión REV |
| Registro explícito de impacto | una decisión afecta dos láminas; no se deduce impacto geométrico |

El caso representa una **unidad de margen de un especialista bajo precio fijo** o el control de recepción de un equipo de expansión que revisa entregas de consultores para locales repetidos. La oferta hipotética es repetir el control con el mismo esquema/alias de oficina y dueño, no automatizar toda la arquitectura. La existencia de este ejemplo no demuestra que un comprador lo prefiera a sus herramientas actuales.

Evidencia comercial que motiva el caso: el contrato público de Lo Barnechea para especialidad sanitaria requiere planos, especificaciones, presupuesto y revisiones ([contrato](https://lobarnechea.cl/transparencia/DEC_DCGC_321208_0063__29-04-2024__.pdf#page=6)); el informe integrado de Cencosud 2025 registra aperturas y remodelaciones ([informe](https://www.cencosud.com/cencosud/site/docs/20260410/20260410085306/memoria_integrada_2025_cencosud.pdf#page=12)). Son indicios de entregables y repetición, no ventas, voluntad de pago ni prueba de un mercado ganado.

## Insumos listos para cargar

Ubicación: `frontend/public/examples/retail-mep-pilot/`. Descargar todo el paquete de insumos: `retail-mep-pilot.zip`.

- `closure-config.json`, `local017-equipos.xlsx`, `local017-boq.csv`, `local017-eett.docx`.
- `sheet-register.csv`, `sheet-bindings.csv`, `gate-config.json`, `local-017-planos.pdf`, `local-017-planos.dxf`.
- `change-sheet-mapping.csv`.

Los identificadores y modelos son ficticios. Los documentos tabulares contienen otro artefacto con el mismo modelo anterior (fuera de alcance), y el texto libre de EETT también lo menciona. No deben modificarse.

## Reproducir el caso completo

Con dependencias backend instaladas y los módulos de cierre, puerta de entrega y ledger presentes:

```bash
python scripts/demo_retail_mep_release.py --output /tmp/retail017-demo
```

El script utiliza los **núcleos reales de cierre, puerta de entrega y ledger**, no respuestas prefabricadas. No requiere servidor, red ni introducir credenciales. No sobrescribe carpetas con archivos. Para regenerar todos los insumos reales (DOCX/XLSX/PDF/DXF), mantener sus hashes sincronizados y correr los mismos casos:

```bash
python scripts/demo_retail_mep_release.py \
  --generate-inputs --inputs /tmp/retail017-inputs \
  --output /tmp/retail017-output
```

El resultado contiene vista previa, ZIP de copias verificadas, reporte de metadata, ledger JSON, checklist CSV de revisión humana, resultados adversariales y `benchmark.json`. Los originales no se modifican.

## Reproducirlo en interfaz o API

1. **Cierre de cambios** (`/cierre-cambios`): importar `closure-config.json`, volver a declarar la aprobación ficticia y cargar los tres documentos Office/CSV. Revisar las tres propuestas y confirmar el ZIP completo de copias. API multipart `POST /api/v1/release-closure/preview` con `files` repetidos, `contract` y `mappings` como JSON; `/export` con los mismos datos y confirmación de hash + todos los IDs.
2. **Control de entrega** (`/control-entrega`): cargar el registro actual, vínculos, PDF y DXF. Ingresar los campos de `gate-config.json`: cajas PDF normalizadas código `[.68,.79,.99,.9]` y revisión `[.68,.90,.99,.99]`, prefijos SHEET/REV; bloque TITLE; atributos SHEET/REV. Descargar reporte JSON de metadata. API multipart `POST /api/v1/issue-gate/verify` con `register`, `bindings`, `files` repetidos, `config`.
3. **Ledger de emisión**: cargar ZIP del paso 1, reporte del paso 2, registro original y `change-sheet-mapping.csv`. API multipart `POST /api/v1/release-ledger/build` con `closure`, `gate`, `register`, `mapping`. Debe resultar `human_drawing_review_required`, nunca aprobación profesional.
4. **Revisor humano**: abrir el PDF y DXF de cada vínculo, verificar contenido, no solamente sus campos documentales. Completar su propia decisión/evidencia en el checklist. La lámina SAN-101/PLANTA contiene deliberadamente GR-100 pese a su revisión vigente C. La herramienta de metadata **no detecta ni certifica esa semántica**. La lámina SAN-601 contiene GR-200. El checklist mantiene decisión/evidencia vacías.

## Resultados de aceptación esperados

- Un cambio canónico, tres dependencias tabulares verificadas, dos vínculos de lámina con metadata coincidente, cero revisiones humanas completadas y cero bloqueos de metadata.
- Workbook y DOCX se releen con herramientas independientes; cantidades, notas, referencias ajenas y formato se conservan.
- BOQ conflictivo (valor GR-999): debe bloquear exportación.
- Vínculo a revisión antigua de SAN-101: debe bloquear ledger.
- Vínculos repetidos/conflictivos: rechazo.
- PDF con revisión alterada y DXF con bloque TITLE duplicado: ambos deben bloquear la puerta y ledger, incluso con hashes de inventario actualizados para esos archivos.

Las duraciones del script son **latencia computacional en archivos diminutos sintéticos** y no estiman horas de especialistas ni ahorro de un cliente.

## Convertirlo en un piloto que puede falsar la tesis

Pedir, con autorización de un comprador, dos versiones archivadas y una emisión próxima de una especialidad repetitiva con fuente aprobada, alias y roles reales, y revisar la competencia ya licenciada. Medir todo el tiempo desde mapeo inicial hasta QA y reemisión, no sólo la ejecución del software. Comparar contra el mejor flujo actual (herramientas nativas CAD/BIM, Bluebeam, Presto, Nomic cuando corresponda). Exigir cero errores críticos silenciosos en el alcance declarado, al menos 50% de reducción neta de tiempo y voluntad de pagar y repetir. Si los archivos reales están protegidos, usan fórmulas, EETT de texto libre o un cambio requiere ajustes de ingeniería, documentar el bloqueo y medir el costo manual en vez de alterar silenciosamente contratos o diseños.
