# Referencias de Metro (OpenStreetMap, muestra geográfica acotada)

**© OpenStreetMap contributors**, [ODbL 1.0](https://opendatacommons.org/licenses/odbl/1-0/),
[atribución y condiciones](https://www.openstreetmap.org/copyright).
Esta base derivada CSV se comparte bajo ODbL 1.0, separada de las fuentes INE
CC BY-SA y de fuentes de clientes. Conservar atribución y obligaciones de
licencia al usarla o redistribuir derivados; no presume compatibilidad entre
bases distintas. No hay patrocinio oficial ni autorización de Metro/DTPM.

Una consulta única y acotada a [Overpass API](https://overpass-api.de/api/interpreter),
sin autenticar y sin datos de clientes, obtuvo HTTP 200 y 23.778 bytes.
Snapshot OSM: **2026-12-30 00:46:24 UTC**. El manifiesto fija hash de la respuesta
original y hash/longitud de la transcripción. No se retiene el JSON original en
el repositorio porque contiene identificadores de colaboradores que no
necesitamos; se retienen únicamente identificadores/versión de nodos, fecha de
edición, nombre, coordenadas sin transformación y etiquetas de estación/red.

La consulta `query.overpassql` cubre un rectángulo público centro/oriente de
Santiago y nodos etiquetados `railway=station`, `station=subway`. El CSV
contiene los 36 nodos devueltos, todos etiquetados como Metro de Santiago.
No asegura que todas las estaciones del rectángulo estén completas o
actualizadas: no incluye estaciones representadas por vías/relaciones,
entradas, plataformas, estaciones fuera del rectángulo, otros modos ni horarios.
OSM es cartografía colaborativa, no inventario oficial ni verificación
presencial. No se verificó servicio actual, accesibilidad universal, seguridad,
tiempos de itinerario ni flujos.

Para referenciar un punto concreto usar
`https://www.openstreetmap.org/node/<osm_node_id>/history` y versión del CSV.
Por ejemplo, El Golf: [nodo 252527596](https://www.openstreetmap.org/node/252527596),
versión 22.

## Reproducción / límites

El transformador offline `extract.py` toma únicamente una respuesta de
fuente autorizada de hasta 1 MiB y escribe CSV determinista; no realiza
consultas ni instala nada. Para verificar contra una copia autorizada del JSON:
`python extract.py respuesta.json > derivado.csv` y comparar SHA con el
manifiesto. Una nueva consulta pública equivalente devuelve el estado posterior
de OSM y puede cambiar bytes o filas; no debe presentarse como reproducción del
snapshot fijado. No automatizar consultas a Overpass ni enviar coordenadas de
clientes. Para actualización comercial considerar extractos autorizados y
servicio propio/contratado, según políticas de uso.

**Interpretación admitida:** distancia geodésica en línea recta a esta
referencia cartográfica específica, no distancia caminable, tiempo, transporte
más cercano, cobertura, afluencia ni demanda. No usar para recomendar/rankear
sitios de inversión, inferir disponibilidad de terrenos o crear predios.
No contiene ubicaciones de clientes ni datos personales.
