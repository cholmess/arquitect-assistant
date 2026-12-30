# Evidencia precomputada de dos revisiones documentales ficticias

La galería de Patio Norte de `frontend/public/demo` conserva **bytes exactos del ensayo independiente de interfaz** A→B y B→C. No se regeneraron ni se sustituyeron los archivos para la galería. La instancia es ficticia, separada de anteriores muestras Patio Norte. Se usan originales sintéticos derivados del IFC y plantilla públicos; las tres marcas documentales y las posiciones provienen de las decisiones ficticias expresas del autor.

- A/B/C: IFC exacto, inventario, declaración, receta, plan, ZIP DXF/PDF y recibo exacto por estado. B aparece una sola vez; su fuente y artefactos se conservan como antecedente de C.
- AB/BC: tres registros originales nativos, decisión ficticia, copias verificadas en ZIP con recibo interno, comparación tipada y emparejamiento exactos.
- Visualizaciones: recorte de cuerpo de E-101 del PDF exacto de cada ZIP, una ventana común en puntos PDF y raster ×3. Los recortes no son planos ni una prueba de equivalencia de imagen completa.
- Testigo BC separado: relación explícita y contraste determinista entre tres recibos exactos, sin nueva lectura de fuentes o archivos derivados.
- Anexo BC avanzado: solicitud, plan, ZIP y recibo de revisión por origen obtenidos en un ensayo CLI posterior al recorrido de interfaz. Contiene pares históricos desde B y actuales desde C separados por origen. No constituye una emisión vigente completa.

El manifiesto es una lista cerrada de hashes, tamaños, observaciones de lectura y límites. El verificador local:

```sh
python scripts/static_patio_loop_exhibit.py
PYTHONPATH=backend python scripts/smoke_static_guided_demo.py
```

comprueba los bytes inmóviles, los localizadores de los valores de oficina y controles seleccionados, los artefactos archivados y sus recibos, la comparación explícita de fuentes/planes y las copias avanzadas por origen. El test de navegador existente comprueba imágenes, enlaces y descargas exactas, sin ejecución remota ni almacenamiento. No ejecuta otra vez la geometría IFC ni reproduce el expediente.

Por privacidad y minimización, **no se publica el expediente bruto**, los registros del operador, el oráculo independiente, rutas de máquina ni archivos ajenos al ejercicio. Los conteos de evidencias recibidas del expediente se señalan como observaciones del readback independiente anterior, no como resultados que la página pueda revalidar. No implica verificación automática de relaciones entre disciplinas, autenticidad de las decisiones, fidelidad total de formatos, revisión profesional, cumplimiento normativo, presentación, aprobación ni ahorro humano medido.
