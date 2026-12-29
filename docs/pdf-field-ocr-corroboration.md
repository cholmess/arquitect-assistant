# Corroboración raster/OCR local de cajas PDF (prototipo optativo)

Canal independiente adicional a prueba de campos PDF nativos. No cambia estados ni umbrales del verificador nativo y no se incorpora a ledger/recibo. Siempre conserva revisión humana, no autoriza diseño, construcción ni emisión. Un resultado OCR exacto nunca reemplaza discrepancia, texto oculto, fuente no soportada, ambigüedad o falta de evidencia nativa.

## Protocolo

Primero ejecutar la prueba nativa /api/v1/issue-gate/change-fields/verify sobre cierre exacto + PDF(s) + cajas explícitas. Solicitar expresamente OCR local sobre hasta ocho cajas concretas de esa prueba. Reaportar exactamente cierre y PDF y solicitud original; se recalcula prueba nativa bajo política actual y se exige su SHA exacto. Cambios de bytes, mapeo o política invalidan la huella anterior.

POST /api/v1/issue-gate/change-fields/ocr-corroborate multipart: closure, files y corroboration JSON:

    {
      "schema": "pdf-field-ocr-corroboration/v1",
      "opt_in_local_ocr": true,
      "language": "eng",
      "native_proof_sha256": "<huella exacta de la prueba nativa>",
      "native_request": {
        "schema": "pdf-change-fields/v1",
        "closure_receipt_sha256": "<recibo exacto>",
        "bindings": ["<objetos de vinculación completos de la prueba nativa>"]
      },
      "binding_sha256s": ["<huella de una caja exacta devuelta por esa prueba>"]
    }

Idioma explícito eng, spa o spa+eng si está instalado; sin fallback. Retorna protocolo separado pdf-field-ocr-corroboration-evidence/v1, estado nativo anterior y texto nativo observado por fila, evidencia de raster/OCR y clasificación adicional, fuentes, huella de prueba nativa y ocr_evidence_sha256. No altera ni vuelve a aprobar informe nativo. Si OCR y texto nativo difieren, discrepancia/manual. Si nativo está bloqueado pero OCR lee exactamente nuevo/anterior después de filtros, candidato independiente con revisión nativa requerida, sin promoción. Resultados de confianza, tamaño, contraste o cobertura insuficientes son manuales; candidato observado se conserva para revisión. Sólo coincide con estado nativo ya válido native_new_ocr_corroborated / native_old_ocr_corroborated cuando OCR visible lo corrobora exactamente; último sigue siendo valor antiguo. native_policy_overridden, professional_approval y whole_drawing_content_verified siempre false.

## Raster, motor y límites fijos

- Renderizado de caja mostrada exacta, crop y rotación de página declarados. DPI fijo 360; desrotación de píxeles usando sólo ángulo explícito de página, no búsqueda de orientaciones. Motor recibe únicamente PNG rasterizado, sin texto nativo, valor esperado, whitelist ni intentos adaptados a la respuesta.
- Tesseract local PSM 7 (una línea), OEM 1, idioma explícito, proceso hijo con pipes limitados y tiempo absoluto 7 s/caja; versiones Tesseract, PyMuPDF, Pillow y NumPy, hash SHA de traineddata exacto y hashes de raster/PNG/TSV. Sin acceso a red, archivos de OCR persistentes o proveedor externo. Motor o identidad de idioma ausentes se informan como manual.
- Máximo 8 cajas explícitas por petición, 1,800 px/lado, 1.5 Mpx/caja, 8 Mpx total, sin reducción silenciosa de DPI; caja excedida se informa. Máximo 12 PDF, 15 MiB/PDF y 50 MiB total con ZIP de cierre, misma admisión issue-gate; salida aislada limitada 4 MiB.
- Contraste raster p99-p01 ≥64 niveles; fracción de tinta alejada del fondo dominante ≥0.007 y ≤0.55. Cada palabra OCR altura ≥18 px, ancho/char ≥4 px, margen interior ≥2 px, confianza ≥85 y media ≥90; al menos 70% de píxeles de tinta dentro de cajas de palabras detectadas. Una sola línea, máximo 20 palabras y 256 caracteres, texto literal exacto. No se corrige capitalización, guiones, unidades ni números. Umbrales son heurísticos conservadores de prototipo, no probabilidades calibradas ni prueba de visibilidad semántica. Fondo/artefactos pueden producir falsos bloqueos.

## Evidencia medida

Con Tesseract 5.5.0 y PyMuPDF 1.23.8, baseline nativo endurecido QA f866939 + 99b6013:

- PDF sintético base14 normal: nuevo/anterior y caja rotada+recortada leen texto exacto, confianza mínima ~91, tinta en cajas 100%.
- Máscara de luminosidad negra ocultando completamente texto negro o rojo: píxeles blancos y evidencia OCR insuficiente; sin promoción.
- ToUnicode malicioso: texto nativo extraído GR-200 con píxeles originales GR-100; OCR reconoce GR-100 y se reporta discrepancia. Fuente nativa no soportada por sí misma no se rescata por OCR.
- Letra minúscula 0.01 pt o escala horizontal 0.01%: raster vacío, revisión.
- Fuente DejaVu Sans legítima incrustada (licencia libre, instalación del sistema, no distribuimos tipografía): frase FX-LAV-01 GR-200 OCR exacta pero confianza promedio 89.614 <90, manual. Sólo GR-200 exacto, confianza 91.321, candidato OCR legible, pero fuente nativa bloqueada y revisión sigue requerida.

### Holdout independiente, sin datos de clientes

Se fijaron siete cajas sobre sus títulos antes de ejecutar OCR, verificando visualmente el valor de referencia; no se ajustaron tras reconocer. Se usó contrato de prueba sintético, no aprobación de ninguna obra.

- African River Corridors Drawing Format Standard, ejemplo de lámina completa (sintético externo, [licencia Apache-2.0 del repositorio](https://github.com/African-River-Corridors/drawing-format-standard/blob/main/LICENSE)). [PDF exacto](https://raw.githubusercontent.com/African-River-Corridors/drawing-format-standard/main/drawings/example/simple-section/out/EXA-CIV-SEC-001.pdf), SHA-256 745b2741afd6a7e64c1051f7178f42079629f08a21435a80815c2cdc922c5a53.
- Planos reales civiles de señalización vial incluidos en aviso público USACE 2019, [archivo en Commons catalogado como dominio público](https://commons.wikimedia.org/wiki/File:Standard_details_-_USACE-p16021coll7-12346.pdf); no se redistribuye ni se alega autorización de la obra. [PDF exacto](https://upload.wikimedia.org/wikipedia/commons/e/e7/Standard_details_-_USACE-p16021coll7-12346.pdf), SHA-256 0248bdb7d10aae5b6065f10a1cd9da38208977e6146f6b481b069c41f8263b42.

| Campo fijado | OCR leído | Conf. mín. | Tinta en palabras | Resultado OCR |
|---|---|---:|---:|---|
| ARC p1 código EXA-CIV-SEC-001 | EXA-CIV-SEC-001 | 86.891 | .945 | borde parcial |
| Civil p1 T-10 | T-10 | 93.031 | .817 | candidato exacto, nativo manual |
| Civil p2 T-11 | T-11 | 61.021 | .665 | confianza baja |
| Civil p3 T-12 | T-12 | 91.995 | .709 | candidato exacto, nativo manual |
| Civil p1 CIP-3097 | CiP-3097 | 69.277 | .841 | discrepancia de literal/confianza baja |
| Civil p2 CIP-3097 | CIP-3097 | 91.715 | .664 | cobertura insuficiente |
| Civil p3 CIP-3097 | CIP-3097 | 91.715 | .664 | cobertura insuficiente |

6/7 lecturas OCR tienen spelling exacto, sólo 2/7 pasan todos los filtros como candidatos visuales independientes, y 0/7 se promocionan: política nativa protege los siete como revisión requerida. Esta pequeña muestra deliberada demuestra cobertura y falsos bloqueos, no tasa de precisión ni generalización a planos comerciales. No bajar umbrales para hacer pasar resultados.

Reproducir:

    python scripts/benchmark_pdf_field_ocr.py --arc-pdf /ruta/arc-sheet.pdf --public-pdf /ruta/public-standard-details.pdf
    cd backend && python -m pytest -q tests/test_pdf_field_ocr.py tests/test_pdf_change_proof.py tests/test_issue_gate.py

Los PDF de holdout no se incluyen en repositorio. Este canal queda separado, sin interfaz de promoción ni relajación global de política nativa; una futura decisión humana o política revisada requiere evaluación adversarial y validación con oficinas reales, no sólo OCR.
