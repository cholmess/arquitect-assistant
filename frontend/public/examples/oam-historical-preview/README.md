# Imagen aérea histórica: Plaza de Bolsillo, Santiago

![Imagen aérea histórica de una plaza pública, adquirida el 22 de octubre de 2023.](plaza-preview.jpg)

**Ariel López / Open Imagery Network contributors, vía OpenAerialMap.**
[Fuente (ficha exacta)](https://api.openaerialmap.org/meta/65c05f8eacb04c0001db20a1),
[licencia CC BY 4.0](https://creativecommons.org/licenses/by/4.0/),
[términos oficiales OAM](https://openaerialmap.org/legal/). Adquisición
22-10-2023; adaptación de Edivetra: reducción del raster completo a JPEG,
sin georreferencia ni generación de contenido. Conservar esta atribución,
enlace a licencia e indicación de cambios junto a toda visualización.

El servicio de ficha de este elemento exacto declaró CC-BY 4.0 en su
metadato de respuesta; los términos oficiales de OAM aplican dicha licencia
a las imágenes de Open Imagery Network. No se encontró licencia distinta en
la ficha del proveedor, ni se afirma una autorización individual firmada.
El GeoTIFF fuente (4.343.873 bytes, 5131 × 4656 RGB) se obtuvo mediante
HTTP 200 desde el enlace exacto del catálogo después de comprobar tamaño
y ETag, y se verificó visualmente la miniatura. El manifiesto fija el SHA256
de la respuesta de catálogo, ficha, fuente y JPEG. No se conserva el
GeoTIFF original en el repositorio. La imagen derivada es 960 × 871,
204.701 bytes. No contiene geometría predial, coordenadas de usuarios ni
metadatos de georreferencia; los bordes negros son parte del raster fuente.

La adquisición UAV y GSD nominal ~0,05 m corresponden a metadatos de la
**fuente original**, no a la miniatura ni a una medición independiente.
La extensión geográfica y CRS que declara el catálogo están en el manifiesto;
no sirven para medir, escalar ni alinear este JPEG. No se verificó precisión
posicional, distorsión, vigencia del estado físico o condiciones actuales.
La plaza y su entorno son sólo una **referencia histórica pública**, no un
terreno ofertado, sitio candidato, parcela disponible ni recomendación
de desarrollo comercial. No superponer límites o inferir titularidad,
ocupación, uso permitido, geometría ni dimensionamiento.

Para reproducir la miniatura a partir del GeoTIFF autorizado exacto,
verificar primero el SHA256 de la fuente en `manifest.json`; con Pillow en
la versión fijada en el manifiesto, abrir RGB TIFF bajo límite de píxeles,
aplicar `im.thumbnail((960,960), Image.Resampling.LANCZOS)`, convertir a RGB
y guardar JPEG con quality=85, optimize=True, progressive=False, subsampling=2.
Verificar tamaño y SHA de salida; versiones distintas de Pillow/libjpeg
pueden producir bytes diferentes. No hay consulta externa automática,
API pública ni integración en el producto en este incremento.
