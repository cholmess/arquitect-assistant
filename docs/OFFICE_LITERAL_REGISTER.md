# CSV literal derivado: alternativa explícita al escritor nativo

Desde el triage opcional puede crearse un CSV parcial de una fuente XLSX o CSV cuando el usuario elige explícitamente **hoja o separador, intervalos de filas/registro, columnas exactas, etiquetas de salida y un ID**. Confirma ese alcance, no una aprobación técnica. No se infiere encabezado, ID, rol, equivalencia de campo o unidad; no se copia una celda seleccionada si es fórmula, combinada, oculta, ausente, insegura, compleja o no escalar. Un ID no token o repetido bloquea todo el alcance solicitado. No se descartan filas silenciosamente.

El CSV derivado es un documento separado y parcial, con etiquetas de salida declaradas por el usuario. El archivo nativo queda intacto; las dependencias fuera de la selección no se ejecutan ni se copian. Se conservan los literales almacenados, incluidas unidades integradas como texto, sin conversiones. Los números almacenados no reconstruyen la presentación visual (por ejemplo, 2 con formato de visualización 2.00). Importar como texto en una hoja de cálculo para conservar los ID/literales. No se incorpora automáticamente al cierre: el responsable debe revisar y adoptar expresamente ese nuevo registro antes de usarlo como fuente de trabajo.

## Contrato de sólo lectura

POST /api/v1/office-format-triage/derive: multipart source (XLSX/CSV hasta 1 MB) y selection (JSON hasta 32 KB). Ejemplo sintético:

    {
      "worksheet": "Equipos",
      "row_ranges": [[4, 15], [18, 20]],
      "columns": [
        {"column": "A", "label": "ID de equipo", "kind": "id"},
        {"column": "C", "label": "Modelo literal", "kind": "literal"},
        {"column": "D", "label": "Unidad literal", "kind": "unit"}
      ]
    }

Para CSV se declara delimiter (coma o punto y coma) en lugar de worksheet; las coordenadas son registros lógicos, no líneas físicas. Filas desde 1, intervalos inclusivos ordenados sin solapamiento; máximo 100 intervalos, 20 columnas, 5.000 celdas. Se rechazan etiquetas/valores peligrosos (incluidos prefijos de fórmula y controles). El alcance seleccionado se inspecciona a partir de celdas almacenadas del OOXML bajo límites existentes de partes/XML/relaciones, no mediante resultados de fórmula ni un render. No se reescribe el libro; el escritor nativo mantiene sus restricciones. Se admite fuera del alcance sólo la extensión exacta e inerte LibreOffice extCalcPr de sintaxis de fórmula, sin evaluarla, para extracción literal. No se admiten dependencias activas/externas, workbook protegido, otras extensiones ambiguas ni presentación no verificable que afecte las celdas elegidas.

Devuelve CSV UTF-8 y evidencia separada office-literal-register/v1: SHA de fuente, selección declarada, SHA de CSV derivado, SHA de cada literal por coordenada fuente y posición de salida, recuentos, limitaciones y SHA del informe. No duplica valores en JSON de evidencia. El navegador comprueba SHA fuente/CSV, selección y evidencia canónicas, coordenadas/recuentos; borra resultado/confirmación al cambiar de archivo aun de igual nombre. Los dos archivos de salida se descargan separadamente. No se persiste fuente ni resultado. Un SHA no autentica autor o aprobación.

## Prueba de falsación real: The Current, Eau Claire

La firma autora [OpeningDesign](https://openingdesign.com/work/) identifica el proyecto multifamiliar The Current; su [sitio de operación](https://www.liveatthecurrent.com/) confirma el edificio existente (no certifica que las siguientes emisiones sean finales/as-built). Los archivos documentales provienen del repositorio [CTR](https://github.com/OpeningDesign/CTR/blob/8bd6f2a27715c863ff729457a2dc433de75b5005/README.md), licencia CC BY-SA 4.0 y atribución al equipo entero del proyecto. Son una fuente técnica transferida por especialidad y dos CSV de índice de herrajes (misma fecha, uno con markup). No son contrato aprobado ni paquete completo con cambios profesionales autorizados. No se publica ninguna fila, valor o fuente original en el producto. scripts/benchmark_office_literal_register.py fija rutas, hashes y selección, lee originales locales autorizados y devuelve únicamente resultados agregados; comprobación independiente openpyxl/lector CSV.

| Fuente | Alcance seleccionado | Evidencia / abstención |
|---|---|---|
| XLSX schedule consultor estructural 8.685 B | Una hoja, filas 4–15, A:D | 12 grupos/IDs literales únicos, 36 valores literales con notación pies/pulgadas presente en texto; 48/48 celdas iguales al lector independiente. Se excluyeron 41 fórmulas, 8 rangos combinados y el resto de hoja/otros documentos. El escritor nativo sigue bloqueado. No se calculan ni evalúan dimensiones |
| CSV índice herrajes original 746 B | Registros 2–48 y 50–64, A:B | 62/63 registros de datos (98,4%) y 124/124 celdas verificadas; una fila no token excluida sólo por alcance explícito; sin cabezales inventados ni normalizar ID. Original no directamente admisible por encabezados vacíos de columnas no elegidas |
| CSV índice con markup 798 B | Mismo alcance, fuente distinta, nueva selección confirmada | 124/124 celdas verificadas; CSV derivado idéntico al anterior, porque las 13 diferencias reales de markup están fuera de las dos columnas elegidas. No se infiere que el documento completo esté sin cambios |

Incluir el registro 49 bloquea todo el alcance. Incluir fórmula o encabezado combinado también bloquea el alcance sin producir archivo. La prueba no permite inferir que una exclusión está autorizada: el usuario elige expresamente los intervalos y revisa la evidencia.

**Esfuerzo proxy:** por XLSX, 1 selección de fuente, 1 hoja, 1 intervalo, 4 vinculaciones de columna/etiqueta, 1 designación de ID y 1 confirmación para verificar 48 celdas sin transcribirlas; por CSV, 1 fuente, 1 separador, 2 intervalos, 2 vinculaciones columna/etiqueta, 1 designación de ID, 1 confirmación para verificar 124 celdas. Un operador también podría copiar la región rectangular manualmente en Excel con pocos pasos: el valor diferencial aquí es detección de incompatibilidades e ID duplicado más procedencia por coordenada/SHA, no ahorro humano demostrado. Se justifica ofrecer alternativa explícita cuando la fuente tiene celdas literales identificables; no prometer normalización universal. Proyectos con tablas narrativas, códigos no estables o dependencias no aislables deben solicitar un registro estructurado del autor. Un piloto comprador debe medir proporción de alcance apto, tiempo de selección/revisión y adopción del registro separado antes de ampliar el producto.

tests/test_office_literal_register.py: controles sintéticos de selección, fuente/CSV/celdas SHA, unidades literales, filas no contiguas, bloqueos y worker aislado. scripts/smoke_office_literal_register.py [directorio CTR autorizado]: Chromium con API worker real, verifica huellas, confirmación y reinicio al reemplazar archivo de igual nombre, fórmula no admitida, prueba real 48+124+124 celdas si originales autorizados disponibles. Las pruebas no miden ROI humano.
