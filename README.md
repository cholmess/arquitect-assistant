# Trazavera

**The AI production agent for architecture**

[**Trazavera Plus experimental**](docs/EDIVETRA_PLUS_EXPERIMENTAL.md): prefactibilidad comercial declarada, referencias territoriales acotadas, esquema editable no constructivo y preparación explícita de expedientes. Módulo separado, deshabilitado por defecto; no valida ubicación, normativa, rentabilidad ni diseño profesional.

Trazavera es el nombre de trabajo del producto del repositorio `arquitect-assistant`. Su espacio de trabajo ayuda a preparar borradores de planos y expedientes técnicos: registra entregables, evidencia vinculada a la revisión vigente, detecta cambios entre emisiones y prepara copias editables de dependencias explícitamente aprobadas. Las herramientas actuales operan sobre fuentes, ámbitos y decisiones declarados; no toman decisiones de diseño autónomas ni sustituyen la revisión profesional.

**[Alcance y criterios del piloto de oficina](docs/EDIVETRA_PILOT_OVERVIEW.md):** qué tareas documentales aborda, límites y cómo medir resultados reales sin prometer ahorros.

**[Interfaz experimental MCP para agentes locales](docs/LOCAL_AGENT_MCP.md):** seis herramientas acotadas de preparación y validación por stdio con el SDK oficial de MCP, en un entorno separado; sin acceso a archivos fuente, red, ejecución nativa ni aprobación. El [adaptador JSON-RPC anterior](docs/LOCAL_AGENT_JSONRPC.md) permanece independiente. Un operador confirma y ejecuta los trabajos documentales por separado.

**[Producción parcial IFC de mayor tamaño](docs/LARGE_SELECTED_IFC_GEOMETRY_PREPARATION.md):** operador local separado con selección literal y recibo independiente ([portal dedicado](docs/LOCAL_LARGE_SELECTED_IFC_PORTAL.md)); [evidencia técnica con IFC reales licenciados](docs/REAL_NATIVE_DIGITALHUB_HOLDOUT.md), sin garantía de planta completa ni validación de oficina.

**[Comparación de revisiones y paquete de revisión histórica/actual](docs/MIXED_NATIVE_HISTORICAL_CURRENT_REVIEW.md):** pares explícitos de láminas y elección de origen; el operador local reproduce fuentes y recibos, conserva los bytes de cada origen y bloquea la reutilización no sustentada. No convierte láminas históricas en actuales ni acredita una emisión completa.

**[Demostración web de resultados de un caso ficticio](docs/STATIC_GUIDED_DEMO.md):** recorrido estático autocontenido de cierres y planos ejecutados previamente a partir de fuentes sintéticas, con descargas exactas y sin servidor ni simulación de procesado. Preparado para alojamiento estático separado; no desplegado.

**[Guía de inicio para coordinadores de proyecto](docs/OPERATOR_START.md):** elige el trabajo, sus fuentes y la salida verificable antes de usar una herramienta.

**Empieza en `/`:** la portada lleva a dibujar todos los planos desde un IFC (`/juego`) y explica cada herramienta. «Probar con esta casa» carga tres IFC ficticios (`scripts/generate_casa_patio_example.py`) y muestra en pantalla las láminas que genera el motor. En `/juego`, al declarar el terreno se agregan el emplazamiento y las rasantes, medidos en el modelo contra el artículo 2.6.3 de la OGUC y lo que indique el plan regulador; las medidas revisadas en Cabidas se pueden llevar a ese formulario.

**Usa `/proyectos`** para crear una cartera, adaptar el checklist, asignar responsables y fechas, archivar/restaurar proyectos y consultar avance documental, Kanban, calendario e informes imprimibles. `/caso-entrega` guía el flujo de cambio → cierre → control externo → revisión humana; incluye una demostración sintética descargable. Las herramientas documentales están disponibles desde «Herramientas». El laboratorio de Cabidas se mantiene separado del flujo documental; permite revisar fuentes y escenarios cuantitativos sin afirmar aprobación urbanística.

**Prueba de oficina desde cero:** [descarga LUMEN 12 (ZIP, ocho archivos ficticios)](frontend/public/examples/office-from-scratch/lumen-prueba-oficina.zip) o descárgala desde `/caso-entrega`. Es un ejercicio sin configuraciones, mapeos, vínculos ni resultados preparados; incluye documentos de trabajo ficticios, registro de emisión y una decisión documental expresamente inventada. No usa datos reales ni inicia una sesión, no acredita aprobación profesional, seguridad, productividad o ahorro comercial.

El workspace actual administra metadatos **locales al navegador**, no almacena bytes fuente, no ofrece sincronización multiusuario (con una [oficina compartida](#proyectos-compartidos-de-la-oficina), la lista de proyectos es una sola y está ahí) y no autentica declaraciones profesionales. Exporta copias JSON regularmente. Los resultados documentales no son validación técnica, aprobación de autoridad ni avance físico/financiero. Consulta [PROJECT_WORKSPACE](docs/PROJECT_WORKSPACE.md), [DOSSIER_REPORTING](docs/DOSSIER_REPORTING.md) y [RELEASE_CASE_UX](docs/RELEASE_CASE_UX.md).

**Práctica de planos desde IFC:** [dos IFC separados por especialidad](docs/ORDINARY_NATIVE_TRAINING.md) o [un IFC mixto con dos vistas y papelería DXF](docs/MIXED_NATIVE_TRAINING.md). Fuentes originales sintéticas, Tags explícitos, pasos separados de revisión y confirmación; no requiere archivos de clientes ni incluye planos preparados.

**Demostración técnica del operador documental:** [guion y preparación reproducible de 90 segundos](docs/DEMO_DOCUMENTARY_AGENT_90S.md), con fuentes ficticias LUMEN, plan bloqueado y confirmación exacta; no es una medición de rendimiento.

Antes de usar fuentes reales, consulta el [checklist de compatibilidad documental para piloto](docs/PILOT_SOURCE_COMPATIBILITY.md): formatos, alcance, fuentes autorizadas, límites y revisión humana.

### Verla en tu computador

Necesitas un Mac o Linux con Git y [uv](https://docs.astral.sh/uv/); el resto se descarga solo en la carpeta `.prueba`.

```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
git clone https://github.com/cholmess/arquitect-assistant.git
cd arquitect-assistant
./probar.sh
```

Se abre `http://localhost:8123/accesos`, con una casa ficticia y un acceso por cada rol: gerente general, socia, arquitectura, mandante, constructora, calculista e ITO. Para actualizarla, `git pull && ./probar.sh`; para empezar de cero, `./probar.sh --de-nuevo`. Es sólo para mirar y probar: cualquiera que use ese computador puede entrar como cualquier persona ficticia. En un Mac, cada proceso de dibujo funciona sin su límite de memoria, porque macOS no lo permite. La lectura de documentos escaneados necesita además Tesseract.

### Proyectos compartidos de la oficina

En `/oficina`, varios arquitectos trabajan sobre el mismo modelo IFC. Cada uno propone sus cambios, el socio o el arquitecto a cargo los aprueba, y el gerente general ve los atrasos, lo que espera aprobación y las observaciones que nadie respondió. Viene apagado.

Para probarlo en un solo equipo:

```bash
mkdir -m 700 /ruta/privada/oficina
ARCHITECT_SHARED_OFFICE_DIR=/ruta/privada/oficina python -m uvicorn main:app --host 127.0.0.1 --port 8000
```

Para que cada persona entre desde su equipo, sigue [PUBLICAR.md](PUBLICAR.md): un servidor con HTTPS, las herramientas abiertas sólo para quienes trabajan en la oficina y una copia de seguridad diaria. Sin HTTPS, las peticiones de otros equipos se rechazan. Usa un solo proceso del servidor por carpeta.

Cómo funciona y qué no hace:

- Dos propuestas que salieron de la misma versión se unen elemento por elemento, según el GlobalId del IFC. Si ambas tocaron lo mismo, quien aprueba elige con cuál quedarse. El programa de dibujo debe conservar los GlobalId al exportar; si los cambia, todo aparece como eliminado y agregado.
- El modelo unido se vuelve a leer antes de guardarlo. Si no coincide con lo esperado, no se aprueba. Esto no revisa si el diseño resultante es correcto.
- El historial no se puede editar desde la aplicación y cada registro lleva la huella del anterior. Quien administra el servidor sí tiene acceso a los archivos, así que no reemplaza una firma ni un tercero de confianza.
- Hay una sola lista de proyectos. Lo que alguien tenía en la cartera de su navegador aparece junto a lo de la oficina, marcado «Sólo en este navegador», y se pasa con un botón: llega con su lista de documentos, responsables, fechas, dependencias, hitos e historial completo. La copia del navegador no se modifica ni se borra; queda en `/proyectos?copias=1`, sólo para leer. Crear un proyecto nuevo en la oficina sigue siendo tarea de un socio o del gerente general; un arquitecto puede sumar su lista a un proyecto que aún no tiene una.
- La lista de documentos de cada proyecto se edita entre todos en `/oficina/proyecto/…/documentos`. Cada cambio queda a nombre de quien entró; si dos personas cambian a la vez, la segunda ve lo último y repite su cambio. El servidor guarda nombres y huellas de los archivos, no los archivos. Los nombres anteriores al traspaso son los que se escribieron en el navegador, sin verificar. Mandante, constructora y calculista no ven esta lista.
- Cada persona entra con un enlace de un solo uso. No envía correos: el enlace se copia y se manda por otro medio.

#### La vista del mandante

Desde cada proyecto, un socio o el gerente general puede compartirlo con la empresa que lo encarga e invitar a sus personas. El mandante entra con su propio enlace a una página con tres cosas: qué cambió y quién lo pidió, qué espera su respuesta y qué le están cobrando.

- **Ve sólo lo que se le presenta.** Las propuestas, las observaciones internas, las versiones sin presentar y el resto de los proyectos no llegan a su navegador. Al presentar una entrega hay que describir todos los cambios desde la anterior, porque el modelo ya los incluye.
- **Da su visto bueno o su objeción a cada cambio**, con el costo y el plazo que declaró la oficina. Cada cambio trae su propio dibujo, con sus medidas antes y después; si cambia una altura, también se ve de frente. Una respuesta no se edita: un cambio objetado se vuelve a presentar y ambos quedan en el historial.
- **Cada cobro se compara con el plan de pagos acordado**: si la última entrega trae alguna lámina de cada tipo pedido, si el mandante confirmó que recibió los documentos, si quedan cambios sin visto bueno y si el monto calza. No revisa si las láminas o los documentos están completos ni bien hechos, y la página y el informe lo dicen. Las instalaciones que propone el programa no cuentan como entregadas. Aceptar un cobro incompleto es posible, y queda escrito qué faltaba.
- **Las preguntas tienen plazo.** Si la oficina no responde a tiempo, queda registrado.

Lo que no hace: no evalúa la calidad del diseño ni de la obra, no mueve dinero y no verifica la identidad de las personas. Quien administra la oficina crea los enlaces, pero no puede generar otro para alguien del mandante que ya entró, y el mandante ve quiénes responden en su nombre. El visto bueno no es una firma electrónica. Los honorarios sólo los ven los socios, el gerente general y el mandante.

#### La constructora y los adicionales

Un socio o el gerente general puede sumar a la empresa que construye. La oficina y la constructora leen la misma página, con los mismos plazos y la misma comparación.

- **Queda escrito qué planos recibió.** Cada entrega dice quién la abrió, quién descargó los planos y cuándo, y si la constructora la aceptó o la objetó. Una objeción es también una consulta a la oficina. La falta de respuesta se registra y nunca vale como aceptación.
- **El mismo plazo para ambas.** Son 7 días, salvo que las dos acuerden otro número. Quien pregunta puede dar más días, no menos. Un cuadro cuenta cuántas veces cada empresa respondió a tiempo, con atraso o no respondió.
- **Lo contratado contra lo actual.** La oficina propone con qué entrega se firmó el contrato y la constructora lo acepta. Desde ahí se ve qué elementos cambiaron, cuánto varían la superficie, los muros, las puertas, las ventanas y otras cantidades, y para cada cambio quién lo pidió según la oficina, quién lo aprobó y en qué entrega llegó. Un cambio que después se deshizo aparece como tal.
- **El mandante lee la misma comparación.** Aparece en su página y en su informe desde que hay un plano contratado, junto con un aviso de los cambios que la constructora ya recibió sin su visto bueno.

Las cantidades se miden en la geometría del IFC, de la misma forma en ambas versiones: sirven para ver la diferencia, no reemplazan una cubicación. La aplicación no dice de quién es la responsabilidad, si la obra está bien hecha ni cuánto corresponde pagar. Si el programa de dibujo cambia los GlobalId al exportar, el detalle por elemento no es confiable y la página lo advierte. La constructora no ve los costos que la oficina declaró ni los pagos del mandante.

#### El calculista y el ITO

- **El calculista recibe lo que afecta a la estructura.** La oficina le envía una versión y la página separa los cambios que tocan vigas, pilares, losas, fundaciones, muros o sus vanos. Lo dice el modelo: si un muro declara `LoadBearing`, se usa ese dato, y si no lo declara, se lista aparte como elemento por confirmar. Un cambio que no toca la estructura también se nombra, para que nada quede fuera. La oficina ve en el proyecto qué cambios estructurales todavía no revisa el calculista.
- **El ITO lee la misma página que la oficina y la constructora.** Cada entrega a la constructora le pide una revisión. Puede observarla y elegir quién debe responder, la oficina o la constructora. No acepta entregas ni contratos por otros.
- **Los mismos plazos.** Ambos tienen plazos y aparecen en el cuadro de respuestas a tiempo. Una revisión que vence queda escrita y no vale como aprobación.

Ninguno de los dos ve las propuestas internas, los costos declarados ni los pagos del mandante. Su revisión no reemplaza la memoria de cálculo, los planos firmados ni los informes de inspección.

### Memoria de cada oficina

`/oficina/memoria` guarda cómo diseña una oficina: sus plantas tipo, sus detalles (altura libre, antepechos, pasillos, terrazas, aleros) y lo que suele corregir. `/desde-terreno` parte con esos valores, así que el mismo terreno da un proyecto distinto a cada oficina.

- Una planta tipo se guarda desde `/desde-plano` (DWG, DXF o croquis) o ajustando las medidas de la de partida. Una planta dibujada debe ser una vivienda de un piso, de contorno rectangular y con uno a tres dormitorios nombrados; en edificios, con ventanas a un solo lado y la entrada por un costado. Si no se puede repetir, se dice por qué.
- Cuando un mismo cambio llega a los planos en dos encargos, o una misma observación aparece en dos propuestas, la aplicación pregunta. Nada se recuerda sin que alguien lo confirme. Las coincidencias se buscan con reglas, sin servicios externos ni clave de Anthropic.
- Todos en la oficina la ven; la cambian y borran los socios y arquitectos. Cada consulta se limita a la oficina de la persona: mandantes, constructoras, calculistas, ITO y otras oficinas no la reciben. Se descarga completa en JSON. Borrar elimina el contenido de la memoria; el historial conserva quién lo hizo y el nombre de lo borrado.
- Si el asistente con Claude está activo, recibe las medidas y los detalles del encargo, no el dibujo de las plantas.

### Piloto local empaquetado

**Antes de instalar:** [checklist breve de TI para elegir el modo local](docs/PILOTO_TI_INICIO.md).

Con Docker/Compose compatible, sigue [LOCAL_PILOT.md](LOCAL_PILOT.md): comprueba el checkout y el motor local, construye con la revisión exacta declarada, arranca y verifica las imágenes, salud, OCR y acceso sólo loopback. Luego abre `http://127.0.0.1:8080/proyectos`. Para una primera tarea de oficina, consulta [Piloto de primer cambio documental](docs/PILOTO_OFICINA_PRIMER_CAMBIO.md). API privada, workspace remoto y vía de IFC grandes deshabilitados en este perfil. El CI verificó el arranque y flujo sintético real en contenedores; no es un despliegue comercial.

## Laboratorio de cabidas (opt-in local)

El lector CIP admite PDF de texto, páginas escaneadas e imágenes JPEG/PNG, registra candidatos por página y SHA-256 del documento, y exige revisión explícita de valores. Detecta celdas alineadas como sugerencias, no confunde subdivisión mínima con superficie real y se abstiene ante conflictos, tablas o unidades ambiguas. Se comprobó la extracción con un [CIP público de SERVIU](docs/CABIDAS_REGULATORY_BASIS.md#caso-a--serviu-coquimbo-ex-maestranza-lote-1-a4) y un expediente escaneado de SMA.

- El motor aritmético original conserva su contrato experimental; no es un cálculo urbanístico integral.
- La comprobación de envolvente declarada distingue área neta y bruta, límites de ocupación por nivel, altura, constructibilidad y densidad; informa cotas parciales y datos faltantes en vez de inferir restricciones.
- La equivalencia de densidad para el destino vivienda usa explícitamente la versión de OGUC del 02-10-2026 (art. 2.1.22 y DS 68), con el escenario de proximidad condicionado a antecedentes declarados. Devuelve cocientes exactos sin redondeo administrativo ni máximo legal.
- [Matriz normativa, vigencias, casos públicos y protocolo de verificación](docs/CABIDAS_REGULATORY_BASIS.md) documenta reglas, evidencias, excepciones y brechas. El motor calcula límites condicionados; no emite permisos, no autentica el CIP, no sustituye el diseño del proyecto ni la suscripción profesional.

La aplicación comercial muestra una página de revisión en `/cabidas` y no lo incluye en el menú. Solo para pruebas locales controladas, compilar/iniciar el frontend con `REACT_APP_ENABLE_CABIDAS_EXPERIMENTAL=true`. La bandera no es autenticación ni habilita un despliegue público.

> Las instrucciones de requisitos, instalación pip/.env y ejecución siguientes son **sólo para desarrollo local del módulo original**, no para instalar un piloto de oficina ni un operador nativo. Para éstos, usa el [checklist de TI](docs/PILOTO_TI_INICIO.md).

## 📋 Requisitos

- Python 3.12 (Linux x86-64 verificado; no asumir compatibilidad con 3.13+)
- Tesseract OCR (para procesamiento de imágenes)
- 2GB RAM mínimo
- 1GB espacio en disco

## 🛠️ Instalación

### Backend

1. Clonar el repositorio:
```bash
git clone <repository-url>
cd arquitect-assistant/backend
```

2. Crear entorno virtual:
```bash
python -m venv venv
source venv/bin/activate  # Linux/Mac
# o
venv\Scripts\activate  # Windows
```

3. Instalar dependencias:
```bash
pip install -r requirements.txt
```

4. Configurar variables de entorno:
```bash
cp .env.example .env
# Editar .env con tus configuraciones. Si ya tienes un .env antiguo,
# conserva una copia privada, traspasa sólo las variables vigentes del nuevo
# ejemplo y usa la lista JSON de extensiones. No se usan defaults OGUC ni JWT.
```

5. Instalar Tesseract OCR:
```bash
# macOS
brew install tesseract

# Ubuntu/Debian
sudo apt-get install tesseract-ocr

# Windows
# Descargar desde https://github.com/UB-Mannheim/tesseract/wiki
```

## 🏃‍♂️ Ejecución

### Iniciar servidor backend (sólo desarrollo local, no piloto empaquetado):
```bash
cd backend
python -m uvicorn main:app --host 127.0.0.1 --port 8000 --reload
```

El servidor estará disponible en `http://127.0.0.1:8000`. No publica una API en la red; para el piloto utiliza el perfil Compose anterior. El navegador sólo puede acceder desde `http://localhost:3000`, `http://127.0.0.1:3000` o desde el mismo origen loopback que sirve la interfaz (por ejemplo el piloto). Las peticiones de otros orígenes se rechazan antes de parsear archivos. Esta restricción no sustituye autenticación ni aislamiento de red; no expongas este backend de desarrollo fuera de loopback.

### Documentación API:
- Swagger UI: `http://localhost:8000/docs`
- ReDoc: `http://localhost:8000/redoc`

## Uso local de la API experimental

1. Extraer datos del certificado (no calcula ni verifica valores):

```bash
curl -X POST "http://localhost:8000/api/v1/upload/certificate" -F "file=@certificado.pdf"
```

2. Revisar los datos extraídos y declarar los supuestos. Este ejemplo usa datos totalmente ficticios:

```bash
curl -X POST "http://localhost:8000/api/v1/calculate/cabida" -H "Content-Type: application/json" -d '{
  "certificate_data": {
    "superficie_terreno": 500,
    "altura_maxima": 18,
    "coeficiente_constructibilidad": 1.2,
    "porcentaje_ocupacion": 60
  },
  "floors": 3,
  "floor_height_m": 3,
  "zone_type": "residencial",
  "min_dwelling_area": 40,
  "input_sources": {
    "superficie_terreno":"operator_declared",
    "altura_maxima":"operator_declared",
    "coeficiente_constructibilidad":"operator_declared",
    "porcentaje_ocupacion":"operator_declared"
  }
}'
```

Los datos ausentes, cero, contradictorios o inválidos no desencadenan valores por defecto. El informe vuelve a calcular desde los mismos datos y supuestos; no confía en los resultados remitidos por el navegador. El resultado siempre tiene carácter preliminar, no profesional.

## 🏗️ Arquitectura

```
backend/
├── app/
│   ├── api/              # Endpoints REST
│   │   ├── upload.py     # Subida de archivos
│   │   ├── calculate.py  # Cálculo de cabidas
│   │   └── validate.py   # Validación de datos del escenario
│   ├── core/             # Lógica de negocio
│   │   ├── oguc_calculator.py  # Modelo aritmético preliminar
│   │   ├── pdf_processor.py    # Procesamiento PDF/OCR
│   │   └── config.py           # Configuración
│   └── models/           # Modelos de datos
│       └── certificate.py
├── main.py               # Aplicación FastAPI
└── requirements.txt      # Dependencias
```

## Límites del laboratorio

- La zona de escenario no acredita la zonificación ni autoriza un uso.
- El cociente de superficie por vivienda no determina unidades autorizadas.
- No se modelan rasantes, antejardines, distanciamientos, accesibilidad, exigencias de estacionamientos ni las reglas específicas del instrumento territorial aplicable.
- Las menciones de origen son declaraciones de extracción u operador; no autenticación del documento ni revisión profesional.

## 🧪 Testing

Ejecutar tests:
```bash
cd backend
pytest tests/ -v
```

Cobertura de tests:
```bash
pytest --cov=app tests/
```

## Resultado

La respuesta de cálculo contiene `compliance_status: ESTIMACION_PRELIMINAR`, `professional_approval: false` y `zoning_compliance_verified: false`. No hay resultado «aprobado» ni rechazo normativo automático. El cliente conserva los datos explícitos del escenario para que el servidor reproduzca el cálculo al generar el informe.

## 🔧 Configuración

Variables de entorno principales:

```bash
# Límites de archivo
MAX_FILE_SIZE=10485760          # 10MB
ALLOWED_EXTENSIONS=[".pdf", ".jpg", ".jpeg", ".png"]

# Base de datos
DATABASE_URL=sqlite:///./arquitect_assistant.db
```

## 🚀 Instalación piloto local

El perfil soportado es el Compose local descrito en [LOCAL_PILOT.md](LOCAL_PILOT.md).
Desde un checkout limpio y revisado:

```bash
python scripts/check_pilot_packaging.py
python scripts/verify_pilot_install.py
```

Copia los comandos de construcción y arranque que imprime el verificador;
incluyen el contexto Docker local revisado y la revisión exacta. Después,
ejecuta `python scripts/verify_pilot_install.py --running` y abre
`http://127.0.0.1:8080`. No publiques el puerto de la API ni uses varios
workers para aumentar capacidad: este piloto no ofrece autenticación pública
ni presupuesto de recursos entre procesos. No hay un perfil de producción
validado; un despliegue externo exige revisión separada de identidad,
seguridad, infraestructura y límites.

## 🤝 Contribución

1. Fork del proyecto
2. Crear feature branch: `git checkout -b feature/nueva-funcionalidad`
3. Commit: `git commit -am 'Añadir nueva funcionalidad'`
4. Push: `git push origin feature/nueva-funcionalidad`
5. Pull Request

## 📄 Licencia

El repositorio no incluye una licencia de software declarada; no se debe asumir una licencia MIT.

## 📞 Soporte

Referencias heredadas del módulo original Arquitect Assistant; no son nuevos dominios ni canales de soporte de la marca Trazavera.

- 📧 Email: soporte@arquitect-assistant.cl
- 📖 Documentación: docs.arquitect-assistant.cl
- 🐛 Issues: GitHub Issues

---

**Desarrollado con ❤️ para arquitectos chilenos**

## Coordinación de especialidades (prototipo en desarrollo)

En `/coordinacion`, selecciona las especialidades esperadas y sube los PDFs de un paquete. Cada archivo lleva una especialidad declarada por el usuario. Se revisan rótulos textuales explícitos (`PLANO: A-101`, `REV: A`), referencias (`VER PLANO E-101`), códigos repetidos, discrepancias entre revisiones y especialidades no recibidas. Las observaciones incluyen archivo, página, texto y coordenadas del PDF cuando están disponibles. Exportación JSON. Endpoint `POST /api/v1/coordination/review`: multipart `files` y `manifest` JSON con `disciplines` (una por archivo, mismo orden) y `expected` (alcance).

OCR local opcional para hasta 8 páginas sin texto nativo (requiere Tesseract; instalar idiomas `spa` y `eng` para Chile). Los rótulos del OCR son candidatos que se deben confirmar; se pueden corregir códigos y revisiones por página. Las correcciones quedan vinculadas a la huella del PDF, con procedencia manual y evidencia extraída sin alterar. No se comprueban geometría, interferencias, normativa o seguridad. Los resultados son preliminares y no constituyen aprobación. Ejecutar `cd backend && python -m pytest tests/test_coordination.py` para las pruebas sintéticas. Ver [dirección de producto](PRODUCT_DIRECTION.md).

### Comparación visual entre especialidades

Al revisar dos o más páginas, selecciona una hoja base y una hoja de especialidad de la misma planta. Marca dos puntos correspondientes separados y un tercero fuera de la línea de los anteriores. El sistema calcula una transformación de similitud y comprueba el tercer punto; si no coincide, rechaza la superposición. La vista utiliza azul/naranja y permite exportar imagen y evidencia JSON. No identifica interferencias automáticamente ni calcula distancias reales; requiere revisión humana. La comparación está ligada a huellas SHA-256 del PDF y la representación. El smoke test opcional usa solo PDFs sintéticos: instalar Playwright/Chromium, compilar frontend y ejecutar `python scripts/smoke_coordination.py` desde la raíz.

### Comparación entre emisiones

En `/emisiones` se cargan dos paquetes de PDF, se declara su alcance y se comparan por identidad de lámina, no por nombre de archivo ni orden. La vista genera una cola de referencias explícitas que pueden necesitar revisión y un JSON con evidencia, diferencias de render/texto, casos ambiguos y cobertura. API: `POST /api/v1/coordination/editions/compare` multipart con listas `baseline`, `current` y manifiesto JSON `expected`, `baseline_disciplines`, `current_disciplines`; opcionales `ocr`, `baseline_corrections`, `current_corrections`. Máximo 50 páginas por emisión, 24 archivos por emisión, 15 MB por archivo y 50 MB entre ambas. El render acotado no detecta todos los cambios; no es una revisión de diseño ni certificación. Experimentar con `python scripts/benchmark_editions.py` (PDF sintéticos; requiere dependencias backend).

### Correcciones documentales DXF

Ruta `/cad`: carga hasta 12 DXF de texto UTF-8 R2007–R2018 (15 MB total), declara bloque/tag de ID/tag de texto y hasta 100 cambios; revisa las propuestas, selecciona cada una y descarga un ZIP con copias modificadas y JSON de auditoría. API multipart `POST /api/v1/cad-revision/preview` o `/apply`, `files` y `manifest` JSON con `block`, `id_tag`, `label_tag`, `changes` (objetos `id`, `before`, `after`); para aplicar agrega `approved_ids` de la revisión exacta. No se diseñan instalaciones ni se sobrescriben archivos; se editan solo atributos simples verificables en modelspace y se requiere inspección CAD. Benchmark sintético `python scripts/benchmark_cad_revision.py`.

### Propagar cambios desde cuadros de recintos

Ruta `/cuadros`: compara dos CSV UTF-8 con columnas exactas `id,label` (512 KB/2000 filas cada uno, máximo 100 cambios de etiqueta), sugiere esquemas DXF a confirmar, admite alias explícitos por archivo, muestra propuestas y exporta copias solo después de selección individual. API multipart `/api/v1/cad-revision/schedule/discover`, `/preview`, `/apply` con `baseline`, `current`, `files`; preview/apply requieren `manifest` JSON con `mappings` por nombre de archivo (block, id_tag, label_tag, aliases opcionales de ID fuente a local); apply requiere approved_ids. No modifica altas, bajas, geometría ni criterios técnicos. Benchmark de cobertura y carga de configuración: `python scripts/benchmark_schedule_revision.py`.

**Fuente IFC experimental:** `/cuadros` acepta dos modelos IFC STEP de arquitectura del mismo esquema, hasta 16 MB cada uno, en lugar de CSV. Lee IfcSpace, requiere GlobalId persistente y Name único sin cambios y LongName explícito. Confirma el significado de esos campos y cada propuesta; los reemplazos de prefijo y alias son declarados, nunca inferidos. Exporta solamente copias DXF de texto y auditoría, no DWG ni geometría modificada. Ver limitaciones y benchmarks en PRODUCT_DIRECTION.md.

### Paquete de reemisión para revisión

En `/reemision` carga el ZIP descargado de CAD o Cuadros y las impresiones PDF generadas por el equipo. Declara explícitamente qué PDF corresponde a cada copia DXF. Se releen los atributos seleccionados, se verifican huellas internas y se buscan pares ID + etiqueta anterior/nueva en una misma línea nativa del PDF. Se entrega un ZIP con los originales aportados y un informe de revisión, incluidas excepciones y propuestas no aplicadas. No autentica aprobaciones ni verifica geometría, capas, visibilidad, PDFs de texto trazado como curvas, ni impresión nativa DWG. No autoriza una emisión.

### Verificación reproducible

CI verifica requisitos Python 3.12, OCR, pruebas backend, `npm ci` (lockfile), pruebas frontend, build y smoke Chromium. Local: instala `backend/requirements.txt` en un entorno limpio, ejecuta `python -m pytest -q` desde backend, `npm ci`, `CI=true npm test` y `CI=true npm run build` desde frontend. Para el smoke instala `scripts/requirements-smoke.txt` y Chromium con `python -m playwright install chromium` y ejecuta `python scripts/smoke_coordination.py` desde raíz. No usa cuentas, secretos ni despliegue.

### Producción de láminas desde geometría IFC

`/juego` reúne todo en una pantalla: el modelo se carga una vez, se dibujan en turno la arquitectura y las especialidades que traiga o se propongan, se revisan las láminas juntas y «Descargar todo» entrega un ZIP con una carpeta por juego (`frontend/src/components/studio/planSets.js` enumera los juegos). `/especialidades` lleva a la misma pantalla.

**Arquitectura** (`POST /api/v1/drawing-set/generate`): desde un solo IFC (hasta 16 MB, 5.000 elementos y 8 niveles): plantas de cada nivel leído del modelo, cubierta, cortes A y B, cuatro elevaciones y cuadro de superficies, con cotas automáticas, en láminas PDF y DXF (modelo en metros y layout a escala). Escala 1:50, o 1:100 sobre 50 m, y formato se eligen solos; los cortes buscan escalera y vanos y se pueden mover. Las líneas ocultas las calcula IfcOpenShell. La superficie edificada sigue las circulares DDU 110 y 361: cara exterior de los muros, sin vacíos ni patios; lo cubierto y abierto se informa sin sumarlo (`superficies.csv`). La carga de ocupación aplica la tabla de OGUC 4.2.4 (`carga-de-ocupacion.csv`): la vivienda por unidad y lo demás por recinto, sin circulaciones, baños ni cocinas; el uso se propone por el nombre del recinto y se corrige en pantalla. `manifest.json` enumera lo omitido. Ejemplo ficticio: `scripts/generate_casa_dos_pisos_example.py`.

`/desde-terreno` parte antes: un asistente lee el encargo (deslindes, vértices, plano DWG o DXF del terreno, bases en PDF), pregunta lo que falta y mide hasta tres alternativas con edificios, calles interiores y estacionamientos, indicando qué exigencia no se alcanza. La persona mueve, gira y elige; sólo lo elegido pasa a un IFC4 y a las láminas, con el terreno, los estacionamientos y los otros edificios en el emplazamiento. Usa plantas tipo de partida, edificios rectos y estacionamiento en superficie. El suelo puede venir de la topografía (curvas, puntos o cotas de un DWG o DXF), de un KML o KMZ de Google Earth, de una pendiente declarada o de una estimación con datos públicos, cada uno rotulado según su confianza. Con niveles, los edificios siguen la pendiente, se informan corte, relleno y desniveles, no se ubican autos sobre 15 % y el emplazamiento lleva sus curvas de nivel. Google Earth no guarda las alturas de lo que se dibuja sobre el suelo. La estimación consulta `s3.amazonaws.com` sólo cuando la persona la pide; un servidor sin salida a internet avisa que no puede. Mide distancias y rasantes de la OGUC 2.6.3 con las normas declaradas; no revisa sombras, evacuación ni el plan regulador completo. Cada juego dibuja un edificio; uno de 8 pisos y 64 departamentos tarda unos 150 s, de un máximo de 300. Las instalaciones propuestas siguen limitadas a una vivienda por modelo.

Sin configuración, el asistente sigue reglas y nada sale del motor. Con `ANTHROPIC_API_KEY` en el entorno del motor conversa Claude (`claude-opus-5-6`), que usa las mismas funciones y no puede elegir ni dibujar sin que la persona lo pida; los mensajes, los datos del encargo y el texto de los documentos se envían a Anthropic, y la pantalla lo avisa. El servidor publicado de `compose.publico.yml` no da salida a Internet al motor, así que ahí responde con reglas. La conversación con Claude se probó con un cliente simulado, no con el servicio real. Motor: `backend/app/core/site_design.py`; prueba de navegador: `scripts/smoke_site_design.py`.

`/desde-plano` parte sin BIM: un DWG o DXF (hasta 16 MB) o un croquis calcado a mano en el navegador, que no se sube. Del DWG lee muros rectos, vanos, recintos y escaleras de cada planta, y deduce la unidad de las cotas y del tamaño de muros y puertas. La persona corrige lo leído y confirma la escala, que es obligatoria. Alturas, antepechos, dinteles, cubierta, escalera, calce entre pisos y espesores del croquis se confirman uno a uno: lo no confirmado sale en rojo como supuesto en las láminas donde influye. El resultado es un IFC4 que usa el mismo motor de `/juego`. El DWG se lee con `ezdwg` (MIT) en un proceso aislado, sin licencias de pago ni servicios externos. No lee muros curvos ni referencias externas. Se ha probado con un plano ficticio y con tres plantas de muestra de Autodesk; falta un proyecto de una oficina chilena. Ejemplo: `scripts/generate_casa_dwg_example.py`.

**Especialidades** (`POST /api/v1/specialty-set/generate`): dibuja, desde un solo IFC (hasta 16 MB, 5.000 elementos y 8 niveles), la estructura y las instalaciones que el modelo ya trae: fundaciones y cielos de estructura, agua fría y caliente en plantas separadas, alcantarillado, gas, electricidad y climatización, cada una en sus láminas PDF y DXF, con simbología, cantidades, `cubicacion.csv` y `elementos.csv`. La especialidad sale del sistema IFC, de una propiedad o de una clase sin ambigüedad; lo demás queda en «Otras instalaciones», sin clasificar. Los símbolos eléctricos siguen el anexo 18.3 del pliego RIC N° 18 de la SEC. Sin pedirlo no calcula, dimensiona ni completa nada: no reemplaza el proyecto de un profesional o instalador autorizado. Ejemplo ficticio: `scripts/generate_casa_especialidades_example.py`.

**Instalaciones propuestas** (opción `propose` del mismo servicio: `true` o `{"energy": "gas"|"electric", "rooms": {"<GUID del recinto>": "<uso>"}}`): para una vivienda por modelo, traza desde la arquitectura las instalaciones que falten, también cuando el modelo viene de un DWG o un croquis. Reconoce los recintos por su nombre, usa los artefactos del modelo o los ubica, y traza agua fría y caliente, alcantarillado, gas, electricidad con cuadro de cargas y diagrama unilineal, y climatización. Aplica sólo mínimos que las normas dan en números (pliegos RIC N° 10 y 11, RIDAA, D.S. 66 y OGUC 4.1.3); lo que exige cálculo queda en `manifest.proposal.pending`. Cada lámina dice «propuesta» y el ZIP agrega `instalaciones-propuestas.ifc`, sólo con las instalaciones y en las coordenadas del original, para que el especialista lo corrija. No propone estructura, edificios con más de una cocina ni otros usos. Los mínimos se leyeron en copias públicas de las normas y nadie los ha validado como especialista. Código: `installation_proposal.py`, `installation_routes.py`, `installation_circuits.py`.

`/produccion` compila un paquete de borradores documentales desde hasta seis IFC con coordenadas comunes confirmadas. Define hasta ocho niveles (corte horizontal y banda vertical), escala y papel A3/A2/A1. Cada especialidad se combina con la sección arquitectónica; estructura seccionada, otras geometrías proyectadas en banda sin visibilidad ni simbología técnica inferida. DXF contiene líneas, capas por clase/especialidad, etiquetas de recintos cuando caben dentro del polígono y un layout nominal; PDF vectorial a escala nominal. El manifiesto registra los objetos fuente, SHA, STEP IDs, elementos/etiquetas omitidos y advertencias. No genera diseño técnico, no valida registro geométrico ni DWG nativo, y no autoriza planos.

**Expediente municipal** (`/expediente`, `/api/v1/permit-file`): las mismas láminas con lo que las lleva hasta la aprobación. `norms` lee el certificado de informaciones previas, con la línea de cada valor, y deduce la región desde la comuna. `build` agrega al ZIP la revisión (`revision.json`, cada punto con su medida, su artículo y sus correcciones) y cuatro documentos Word. `correct` aplica al IFC lo que el arquitecto aprobó: abrir o cerrar una ventana y nombrar un recinto. Mover el edificio cambia su posición en el terreno declarado, no el modelo. `acta` lee las observaciones (PDF, Word, imagen o texto), `plan` relaciona cada una con sus láminas y su corrección, y `response` redacta la respuesta: sólo dice «corregido» si las láminas nuevas pasan la comprobación. Cada actualización dice qué láminas, superficies y revisiones cambiaron desde la última descarga. La lectura es por reglas, sin modelo de lenguaje; lo que no reconoce queda para el arquitecto. No conoce planes reguladores más allá del certificado ni acredita cumplimiento. Ejemplo ficticio: `scripts/generate_expediente_example.py`.

### Producción por contrato documental (sin exigir modelo BIM completo)

`/contrato` permite cargar un JSON `draft-contract/v1` de geometría/operaciones explícitas, revisar la huella y una vista previa de las láminas, y generar DXF nativo editable (polilíneas, texto, círculos, bloques y dimensiones) y PDF vectorial. Cada operación necesita ID, nivel, especialidad y referencia de la decisión. Los muros son contornos de geometría declarada; rutas y símbolos necesitan ubicaciones suministradas. No calcula ingeniería. Prueba `examples/document_contract.json` con el botón de ejemplo sintético integrado. Cargando dos contratos de la misma obra con revisiones distintas se genera solo el delta de láminas afectadas; si cambia el marco común, todas las láminas de ese nivel se regeneran. Las láminas sin cambios conservan la revisión anterior. No se eliminan archivos automáticamente.

**Órdenes documentales:** en Producción por contrato usa comandos explícitos por ID (ej. `MOVER ELE-002 DX -0.3 DY 0.2`, `RUTA ELE-003 (2,2); (2,3.8); (7.7,3.8); (7.7,2.2)`). Una orden conserva contrato base y muestra antes/después, referencia de decisión y láminas afectadas; exporta solo tras confirmar la huella. La API admite también `draft-change-order/v1` estructurado con hash esperado de operación, para orquestadores/ agentes. No interpreta lenguaje ambiguo ni ejecuta un modelo remoto.

**Paquetes híbridos:** en Producción IFC, opcionalmente adjunta contrato documental con operaciones adicionales. Los niveles, papel, escala y coordenadas deben coincidir explícitamente. Puede añadir una especialidad documental sin IFC de esa especialidad: geometría de arquitectura existente se conserva, y símbolos/rutas/cotas/textos suministrados se dibujan en capas independientes. No modifica modelos, no decide geometría de diseño y no verifica conexiones ni aprobación.

**Anclajes y cuadros de equipos:** en `/anclajes` extrae puntos interiores de recintos IFC con polígonos de corte cerrados y GUID persistente. Selecciona recintos y aplica una regla de símbolo/etiqueta suministrada, o importa un CSV `level,room,discipline,symbol,template,quantity,source_ref` con cantidades ya aprobadas y biblioteca JSON de posiciones/símbolos. Los offsets/rotaciones son explícitos; se bloquean identidades ambiguas, cantidades que no coinciden con plantillas y símbolos fuera del recinto. Descarga contrato anclado a SHA del archivo IFC o genera paquete híbrido directamente; el archivo original no se modifica. No es distribución de dispositivos diseñada por ingeniería ni verificación de clearances o instalaciones.

**Producción CAD 2D existente:** en `/cad-base` inspecciona capas/unidades de un DXF de texto R2000–R2018, selecciona capa de contornos de recinto cerrados o lazos de líneas exactos y esquema de identidad (texto interior, bloque ID/nombre o par JSON XDATA explícito). Aplica símbolos/reglas o cuadro+plantillas y exporta copias por especialidad; también admite contrato de operaciones explícitas en metros con coordenadas confirmadas. No requiere IFC. El DXF original se conserva y se comparan etiquetas gráficas normalizadas de las entidades originales (no bytes ni todos los objetos no gráficos); las operaciones se añaden en capas y bloques namespaced. Si no se verifica la copia se bloquea. PDF de vista ajustada a página si renderer local funciona, no plot a escala ni validación CAD nativa. No DWG ni reconstrucción de habitaciones a partir de huecos ambiguos.

- **Reemisión de geometría fuente** (`/reemitir`): carga la receta `reissue-recipe.json` de un paquete de anclajes o cuadro con filas resueltas, fuente original y nueva versión. Compara identidad explícita, reaplica reglas sujetas a revisión y emite solo láminas IFC cuyo contenido documental cambia (CAD regenera sus copias completas). Conserva el paquete previo; no certifica equivalencia del modelo completo.

- **Proyecto IFC** (`/proyecto`): abre una emisión ZIP previa, carga sus fuentes IFC anterior y actual, revisa impacto y descarga la nueva emisión completa con trazabilidad por lámina. Mantiene sin cambios los bytes de láminas conservadas; no reemplaza archivos locales ni aprueba diseño. El flujo avanzado `/emision` permite ensamblar un delta ya generado con el ZIP previo.

- **DXF con metadatos problemáticos** (`/cad-normalizar`): normalización limitada a metadatos huérfanos identificados y confirmados, comprobando preservación de entidades gráficas; conserva original y reporte. Requiere CAD nativo si se bloquea.
- **Overlay por anotaciones** (`/cad-anotaciones`): selecciona puntos de texto CAD como referencias explícitas y emite DXF separado sin reserializar fuente, en unidades y coordenadas confirmadas. No implica recinto, ubicación válida de ingeniería ni calibración de escala real.

- Overlay por anotaciones permite **calibración explícita de escala** con dos líneas y longitudes reales aportadas; rechaza referencias discordantes, informa diferencia con INSUNITS y preserva la cabecera y coordenadas crudas de la fuente. No verifica medidas reales por sí mismo.

- **Perfil de lámina de oficina**: opcional en producción IFC/anclajes. Registra código, título, revisión individual, fecha y preparación explícitos; genera viñeta genérica de borrador y CSV verificable. Reemisión bloquea cambios de contenido sin revisión individual actualizada. No reproduce formato oficial ni firmas.

**Nota de resultado QA:** normalizar metadata no es seguro únicamente por conservar huellas gráficas. El motor bloquea objetos referenciados por otros registros; el holdout externo JSCAD anterior requiere reparación nativa y ya no se considera normalizable. Consulta QA_REGRESSION.md.
- **Control de entrega externa** (`/control-entrega`): verifica código/revisión esperados en campos declarados de viñeta PDF/DXF y hash opcional de archivo; evidencia por página/layout/atributo. No implica equivalencia geométrica, revisión de diseño, normativa ni firma.

- **Cierre de cambios aprobados** (`/cierre-cambios`): comprueba y propone actualización exacta de registros tabulares independientes (cuadro, BOQ, especificaciones), con ID/campo/unidad, cobertura de todos los roles declarados, bloqueos y fuentes verificadas; copias CSV preservan bytes no afectados. No calcula ingeniería, no firma ni demuestra equivalencia de planos.

### Cierre documental nativo y registro de liberación
- `/cierre-cambios`: CSV, XLSX y DOCX acotados; propuesta explícita, aprobación declarada, relectura y recibo. Ver [RELEASE_CLOSURE.md](RELEASE_CLOSURE.md).
- `/expediente-cambio`: reconcilia recibos, archivos y láminas vinculadas; produce manifest y cola de revisión humana, no aprobación técnica. Ver [RELEASE_LEDGER.md](RELEASE_LEDGER.md).
- [Caso ejecutable retail MEP sintético](examples/retail-mep-pilot/README.md) y [tesis del producto](PRODUCT_THESIS.md).
