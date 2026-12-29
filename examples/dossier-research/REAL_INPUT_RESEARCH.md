# Dataset externo: resultados negativos y material de referencia

Investigación de sólo lectura, 29-12-2026. **No se copiaron ni distribuyeron archivos de terceros; no hay dataset completo de cliente verificado, ni prueba de pago.**

## 1. Chile: paquete público de obra sanitaria, no licencia de uso comprobada

La ficha pública [Mercado Público 3762-5-LP24, Paillaco, Construcción Soluciones Sanitarias Sector Urbano](https://www.mercadopublico.cl/Procurement/Modules/RFB/DetailsAcquisition.aspx?qs=YacCZCB3BE%2FgidNsaPTBlQ%3D%3D) enumera EETT generales, aprobación de la concesionaria, memoria, PDFs de planos, CADs y presupuesto del mismo proceso. Es un candidato más cercano al problema chileno real que un archivo IFC suelto.

Se leyó la ficha oficial por navegador de búsqueda y GET directo. Los archivos estaban listados detrás de controles ASP.NET; el acceso directo de descarga devolvió error de la ficha en lugar de documentos. No se obtuvieron bytes ni se verificaron formato exacto de CAD, tablas, revisiones, identificación común de artefactos o licencia de reutilización. Publicación en una licitación no equivale a licencia libre. No incorporar documentos públicos sin revisar derechos/autorización.

Como **referencia de requisitos**, la Dirección de Arquitectura MOP publica [D05 V5 §7.1.4](https://arquitectura.mop.gob.cl/documentaciontecnica/Documents/do5.pdf#page=145) — especialidad sanitaria, documentos independientes cuando corresponda, versionamiento, identificación profesional y factibilidad. [§1.3](https://arquitectura.mop.gob.cl/documentaciontecnica/Documents/do5.pdf#page=23) vincula partidas, cantidades y respaldo trazable de cálculo. Aplicación según TDR, no obligación universal.

## 2. Proyecto US de dormitory: mismo release, licencia restringida

[Prairie Sky Consulting, COBie @ Design](https://prairieskyconsulting.com/cobie-%40-design) ofrece PDFs, IFC, RVT y COBie por cada disciplina, incluyendo paquete sanitario v3:
- [Plumbing PDF](https://img1.wsimg.com/blobby/go/764e07b0-b77d-4b5f-9f0a-6a87ddef5514/downloads/Dormitory-PLU-v3-PDF.zip?ver=1797435661397).
- [Plumbing IFC](https://img1.wsimg.com/blobby/go/764e07b0-b77d-4b5f-9f0a-6a87ddef5514/downloads/Dormitory-PLU-v3-IFC.zip?ver=1797435661397).
- [Plumbing COBie](https://img1.wsimg.com/blobby/go/764e07b0-b77d-4b5f-9f0a-6a87ddef5514/downloads/Dormitory-PLU-v3-COBie.zip?ver=1797435661397).

Atribución indicada por la fuente: East, Bill (2024), *Dormitory Project Simulation*, Prairie Sky Consulting, www.prairieskyconsulting.com/.

La página permite descarga y uso individual de educación/investigación, prohíbe redistribución y exige autorización escrita para usos adicionales comerciales/no comerciales. Se verificó el inventario y URLs oficiales, **no se descargaron los paquetes ni se los incorporó al producto**. No es evidencia de un conjunto de dos emisiones independientes, EETT y BOQ.

## 3. BSI Common BIM Files: licencias explícitas y prueba adversaria real de XLSX

[BSI (2020), Medical-Dental Test Files, buildingSMART International, CC BY 4.0](https://github.com/buildingsmart-community/Community-Sample-Test-Files/blob/main/IFC%202.3.0.1%20%28IFC%202x3%29/Medical-Dental%20Clinic/README.md). Datos IFC de arquitectura y especialidades (por ejemplo [plumbing IFC](https://github.com/buildingsmart-community/Community-Sample-Test-Files/blob/main/IFC%202.3.0.1%20%28IFC%202x3%29/Medical-Dental%20Clinic/Clinic_Plumbing.ifc)) y hojas COBie de diseño y handover. No son dos emisiones de planos comparables. [XLSX diseño](https://github.com/buildingsmart-community/Community-Sample-Test-Files/blob/main/IFC%202.3.0.1%20%28IFC%202x3%29/Medical-Dental%20Clinic/2013-10-09-Clinic-Design-v14-WORKING-01.xlsx) y [XLSX handover](https://github.com/buildingsmart-community/Community-Sample-Test-Files/blob/main/IFC%202.3.0.1%20%28IFC%202x3%29/Medical-Dental%20Clinic/2013-10-09-Clinic-Handover-v14.xlsx).

Inspección con openpyxl de los dos XLSX, únicamente en memoria: 1.418.464 y 1.547.559 bytes, 20 hojas cada uno; Type 369 filas (incl. encabezado) ×35 columnas, Component 5.072×15, Attribute 7.301/9.543×13, Document 23/676×15. Una hoja presenta fórmulas. Ambos exceden el límite actual por archivo XLSX de 1 MB. No se probó escritura.

Segundo control: [BSI (2020), Duplex Apartment Test Files, buildingSMART International, CC BY 4.0](https://github.com/buildingsmart-community/Community-Sample-Test-Files/tree/main/IFC%202.3.0.1%20%28IFC%202x3%29/Duplex%20Apartment). [XLSX diseño](https://github.com/buildingsmart-community/Community-Sample-Test-Files/blob/main/IFC%202.3.0.1%20%28IFC%202x3%29/Duplex%20Apartment/2012-03-23-Duplex-Design.xlsx) y [XLSX handover](https://github.com/buildingsmart-community/Community-Sample-Test-Files/blob/main/IFC%202.3.0.1%20%28IFC%202x3%29/Duplex%20Apartment/2012-03-23-Duplex-Handover.xlsx) de tamaño pequeño (197.832/233.186 bytes), 20 hojas. Type 44×35, Component 233×15. Al ejecutar el **Workbook real** integrado sobre la hoja Type, fila 1, ambos archivos fueron rechazados por relaciones externas no admitidas. El inventario OOXML mostró 6 y 53 relaciones externas de hyperlink respectivamente en hojas Contact/Type, no una prueba de enlaces activos de cálculo. No se dereferenciaron hipervínculos, no se persistieron archivos extraídos ni se probaron cambios.

El esquema empleado tiene relaciones Type.Name/ModelNumber/Manufacturer/ExtIdentifier, Component.TypeName/ExtIdentifier/TagNumber, Document.SheetName/RowName/File y Attribute.SheetName/RowName/Value/Unit. El modelo actual de una hoja por rol no representa todas las dependencias. Recomendación: inventario nativo de sólo lectura y exportación controlada de registros planos, con revisión de claves tipo/instancia y referencias documentales, antes de ampliar escritura en OOXML arbitrario. No rebajar bloqueos de enlaces/formulas automáticamente.

## Conclusión

Encontramos documentación públicamente referenciada, una simulación PDF/IFC/COBie con licencia restringida y datasets IFC/COBie con licencia explícita que demuestran límites reales de los adaptadores. **No verificamos un expediente completo, con licencia para nuestra validación comercial, PDF/DXF/IFC más EETT, BOQ y dos revisiones independientemente producidas.** Conseguir con autorización del comprador dos expedientes exactos, originales, comparables sigue siendo requisito del piloto.
