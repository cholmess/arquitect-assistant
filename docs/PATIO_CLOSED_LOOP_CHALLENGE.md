# Patio Norte: ejercicio documental ficticio A→B→C

Este generador local prepara **originales ficticios** para practicar dos revisiones consecutivas. No es un caso de cliente, un plano de obra, una propuesta técnica, una prueba de cumplimiento normativo o una estimación de productividad. No genera planos derivados, confirmaciones, configuraciones del producto, resultados esperados ni recibos.

Desde la raíz del repositorio, con las dependencias fijadas `openpyxl==3.1.5` y `python-docx==1.2.0`:

```sh
python scripts/generate_patio_closed_loop_challenge.py /ruta/local/nueva/patio-ejercicio
python scripts/test_generate_patio_closed_loop_challenge.py
```

El directorio de destino debe ser nuevo. No se sobreescriben archivos existentes. No necesita servicios, conexión de red ni modelos externos. Las fechas volátiles de las **nuevas** planillas/documentos sintéticos se fijan únicamente durante su generación para obtener bytes reproducibles con el mismo entorno; no se aplica ningún cambio de este tipo a documentos del usuario.

Cada carpeta `AB` y `BC` contiene ocho entradas: un encargo, una decisión documental declarada, dos IFC de fuente, una papelería DXF pública neutra y tres documentos de oficina nativos (CSV, XLSX, DOCX) con referencias locales independientes. El IFC público ficticio se verifica por SHA-256 antes de crear una nueva instancia de autor; solo cambian una marca documental literal y un punto cartesiano explícito de la misma ocurrencia entre revisiones. La nueva fuente de B es byte a byte la fuente anterior de C. No hay inferencia de diseño, especificación de equipamiento, redes, cálculos o autorización técnica. La nueva instancia no pretende reproducir los hashes de anteriores ensayos.

Para un ensayo ciego simulado: entregar solo la carpeta `AB` al operador; cuando finalice, conservar sus descargas exactas fuera de los originales y entregar `BC`. Los controles independientes y los criterios de evaluación deben conservarse por separado antes de ejecutar el ejercicio. No entregar configuraciones ni ejemplos resueltos. Cualquier obligación que no se pueda reproducir debe mantenerse pendiente, no transformarse en aprobación. El generador no certifica capacidades del producto, relaciones interdisciplinarias, revisiones profesionales, ahorro de tiempo ni disposición a pagar.
