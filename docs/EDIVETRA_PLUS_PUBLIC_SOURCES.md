# Edivetra Plus experimental: fuentes Chile y límites (30-12-2026 UTC)

**GO:** perfil territorial descriptivo y escenarios de factibilidad sobre
antecedentes aportados explícitamente por el operador.
**NO GO:** disponibilidad de predios, precio de arriendo, demanda, tránsito
peatonal, ventas, rentabilidad, recomendación de inversión o elegibilidad
urbanística inferidas desde datos públicos incompletos.

## Fuentes y autorización

| Fuente primaria | Acceso / evidencia verificada | Uso en el experimento |
|---|---|---|
| [INE Censo 2024](https://censo2024.ine.gob.cl/resultados/) | [Términos INE](https://www.ine.gob.cl/terminos-de-uso-y-licencia-de-datos-abiertos) §III: CC BY-SA 4.0 permite adaptación comercial con atribución, cambios y licencia igual; §II prohíbe reidentificar. La página oficial de resultados enlaza estos términos. [Lámina RM 6](https://censo2024.ine.gob.cl/wp-content/uploads/2025/03/13_PRESENTACION-R_REGIONAL-RM.pdf#page=6): seis cifras reales transcritas y fijadas en [carpeta de datos separada](../examples/edivetra-plus-public/ine-censo2024/README.md). | Sólo población censada 2024 por comuna, contexto informativo. No ranking ni inferencia de predios/demanda. |
| [INE Manzana–Entidad](https://censo2024.ine.gob.cl/ine-publica-bases-de-datos-a-nivel-de-manzana-y-cartografia-del-censo-de-poblacion-y-vivienda-2024/) | Publicación 16-12-2025: 189 variables agregadas y cartografía. [Visor](https://visualizador.ine.gob.cl/) permite descarga CSV, WGS84; límites comunales censales referenciales; distingue supresión y no aplica. | Candidato siguiente, no descargado/inspeccionado en este incremento. Mantener supresión como desconocido, nunca cero ni reconstrucción; no microdatos individuales, no combinar para identificar personas u organizaciones. |
| [SII Cartografía Digital](https://www.sii.cl/servicios_online/1048-cartografia_digital-.html) | Visor público y anuncio de descarga por comuna/semestre. Pero [FAQ SII](https://www.sii.cl/preguntas_frecuentes/inf_general/001_023_1768.htm) y [términos generales](https://www.sii.cl/pagina/copyright/terminos_generales.htm) limitan uso a personal/no comercial y vetan redistribución. No se verificó permiso específico que prevalezca. | Bloqueado para integración comercial; no descargar, cachear, renombrar ni redistribuir roles/parcelas/avalúos. Solicitar autorización documentada específica antes de integrar. Público no equivale a abierto. |
| [Catastro de propiedad fiscal administrada (MBN)](https://geoportal.cl/geoportal/catalog/44625/propiedad-fiscal-administrada) | Publicación 11-12-2025; ficha oficial describe predios fiscales con actos de administración (arriendo, concesión, destinación u otros), de alcance ilustrativo y no exhaustivo. La ficha no demuestra autorización comercial específica ni que el inmueble esté disponible. | NO usar como inventario de terrenos vacantes/ofertados, ni descargar/cachear sin licencia verificada. Consulta humana y documentos expresamente autorizados para una oportunidad concreta. |
| [MINVU Portal IPT](https://centrodeestudios.minvu.gob.cl/planes-reguladores/) / [IDE Chile](https://www.ide.cl/productos-y-servicios/herramientas/geoportal/) | Consulta oficial PRC/PRI/PRM y metadatos/servicios WMS/WFS/descargas; las instituciones responsables publican las capas. No se verificó licencia de reutilización específica ni geometría, versión vigente u ordenanza de una comuna concreta. | Enlaces de referencia y documentos autorizados aportados por operador; no importar capas hasta confirmar permiso, vigencia, modificaciones, CRS y exactitud. No sustituye CIP ni consulta profesional/DOM. |
| [MOP Red Vial](https://mapasvialidad.mop.gob.cl/) | Portal oficial con descargas de red vial/puentes GDB, KMZ y SHP; incluye avisos sobre propiedad de datos de terceros. No se verificó permiso capa por capa. | Referencias, no copia ni métrica de tráfico. |
| [OpenStreetMap](https://www.openstreetmap.org/copyright) | Datos ODbL 1.0, atribuir colaboradores; obligaciones sobre base derivada. API/tiles gratuitos no son derecho comercial sin límites. | Futuro extracto autorizado y separado de CC BY-SA y de datos privados, revisar compatibilidad al publicar derivados. No descargar/cachear tiles de servicio ni atribuir completitud; caminos/POI observados no son afluencia real. |
| [Copernicus Sentinel-2](https://documentation.dataspace.copernicus.eu/Data/Sentinel2.html) | Cuatro bandas 10 m, seis 20 m, tres 60 m; acceso abierto sujeto a [términos/aviso legal Sentinel](https://dataspace.copernicus.eu/terms-and-conditions). | Contexto de cobertura/vegetación/cambios amplios, no parcelas, titularidad, disponibilidad, uso habilitado ni conteo peatonal. Sin escenas descargadas ni clasificación. |

El CSV no es una respuesta de API en tiempo real. La página PDF oficial fue
consultada, pero no se descargó ni fijó su hash: el SHA del manifiesto sólo
verifica integridad de la pequeña transcripción. Para futura ingestión, fijar
identificador de publicación, fecha de extracción, archivo exacto/hash,
licencia/derechos específicos, CRS, cobertura, unidad, valores suprimidos,
transformación y calidad; desconocido debe permanecer desconocido.

## Satélite: valor y techo

Un píxel de 10 m cubre nominalmente 100 m². La geometría predial, accesos,
estacionamientos, estacionamiento efectivo, condición de ocupación y locales
individuales no se resuelven con fiabilidad desde Sentinel-2; interpolar a
tamaños menores no crea información nueva. Nubes, sombra, fecha y resolución
de banda requieren control. Si se incorpora más adelante: usar producto exacto
L2A, fecha/ID, máscara de nubes, resolución real y atribución conforme al aviso
legal; no recomponer imágenes de Google/Esri, ni copiar capturas/tiles de
visores. Imagen comercial de mayor resolución requiere licencia explícita,
presupuesto y validación independiente. No se ha adquirido ni analizado
imagen satelital en esta fase.

## Competencia directa (ofertas declaradas por proveedores, no auditoría)

- [2IT](https://2it.cl/preguntas-frecuentes): análisis territorial con IA, PRC,
  censo manzana, riesgos, Sentinel-2 y capas comerciales; solapamiento directo.
- [XBREIN](https://www.xbrein.com/blog/location-intelligence-en-chile-y-latinoam%C3%A9rica-una-decisi%C3%B3n-no-un-mapa):
  inteligencia de ubicación para retail/inmobiliaria, modelos de ventas y
  canibalización usando datos de la red del cliente.
- [Mapcity](https://mapcity.com/home): localización/áreas de influencia,
  análisis de entorno y estimación comercial.
- [REALI](https://www.realidata.cl/): especialización farmacéutica, evaluación
  de dirección, competencia y estimación comercial.
- [Esri Chile](https://www.esri.cl/es-cl/industrias/retail/strategies/site-suitability):
  GIS y selección territorial para retail.

No se verificaron precisión, acceso a sus datos, precios o resultados de
clientes. La existencia de competidores indica que «mapa con IA» no basta.
Hipótesis de diferenciación para validar con oficinas: enlazar evidencia
territorial fechada y parámetros **declarados** de prefactibilidad de un
sitio aportado por el cliente con el expediente, alternativas de arquitectura
y coordinación documental reproducible de Edivetra, manteniendo incógnitas
explícitas. Escenarios ficticios permanecen etiquetados como sintéticos, sin
mezclar sus mediciones con las comunas reales. El módulo experimental no
valida normativa, rentabilidad, adquisición o aprobación profesional.
