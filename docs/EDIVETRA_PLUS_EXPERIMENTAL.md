# Edivetra Plus · experimento de factibilidad comercial e inmobiliaria

Módulo **experimental separado** de la producción documental. No cambia el
módulo histórico de cabidas ni sus rutas. La hipótesis es conectar una
oportunidad de terreno, un escenario de cabida y supuestos económicos
con el proyecto técnico que el equipo profesional decidirá desarrollar.

## Alcance de este prototipo

- Terreno representado por **rectángulo hipotético en metros locales**:
  dimensiones, retiros, ocupación, constructibilidad, pisos, altura y
  objetivo bruto son supuestos explícitos del usuario. Una huella
  conceptual centrada respeta esos límites; si no cabe, se bloquea.
  No es una lectura del CIP, parcela georreferenciada, verificación OGUC,
  diseño de accesos, estacionamientos, estructura o permisos.
- Escenario poligonal local independiente (opcional): el operador declara
  ambos polígonos simples (parcela y huella propuesta) en metros locales,
  sobre cuadrícula de 1 mm, retiro uniforme, cobertura, factor bruto, pisos
  y altura. Se verifican área exacta, contención y retiro conservador; la
  huella no se crea, corrige ni optimiza. Las alternativas CLP se calculan
  sólo para la huella aceptada. La interfaz reproduce las pruebas geométricas
  y aritméticas independientemente, dibuja sólo parcela y propuesta, y
  permite descargar el informe exacto. La precisión de la envolvente
  conservadora no es un límite legal; en casos complejos no verificables se
  abstiene. Sin georreferencia, render real, acople automático a proyecto ni
  fuente predial verificada. [Contrato](PLUS_LOCAL_POLYGON_ENVELOPE.md).
- Hasta tres escenarios de ingresos y costos declarados: área arrendable,
  ocupación, renta por m², inversión, NOI anual, yield on cost simple
  y umbral de ocupación opcional. No se estima tasa de ocupación, ventas,
  demanda, deuda/impuestos, precio de salida ni IRR. No es consejo de inversión.
  Se pueden congelar explícitamente hasta seis alternativas evaluadas de
  distintos escenarios en una comparación local, con supuestos y huellas
  exactos; conserva el orden, separa ficticios de declarados, no clasifica
  sitios ni sugiere compra. Retirar una lista CSV elimina únicamente sus
  alternativas derivadas aún en la memoria de la página. No guarda datos.
- Programa rectangular de una fila de recintos idénticos, banda peatonal y
  rectángulo de estacionamiento opcional declarados explícitamente dentro/fuera
  de la huella según corresponda. El encaje se comprueba en malla de 1 mm; si
  no cabe se bloquea, sin optimizar, redimensionar ni generar diseño técnico.
  No determina plazas, accesibilidad, seguridad, áreas útiles ni requisitos
  normativos. Retiene origen y huella declarada del escenario padre, no los
  autentica. La exportación opcional genera un ZIP acotado con DXF editable,
  PDF vectorial esquemático y manifiesto con huellas. El servidor relee la
  geometría emitida; el navegador comprueba el inventario y los bytes. Los
  archivos llevan advertencia explícita no constructiva/no georreferenciada
  y el origen declarado, incluido ficticio. Es un esquema, no planos técnicos.
- Filtro explícito de hasta 30 terrenos **declarados** con disponibilidad,
  superficie, precio y condición urbanística opcionales. No sugiere
  ubicaciones reales, no ordena por atractivo ni trata lo desconocido
  como dato verificado. También acepta un CSV propio autorizado de hasta 30
  candidatos, con permiso de lectura, previsualización local de bytes y una
  confirmación separada de uso/reemplazo; retirar la lista descarta filas y
  escenario derivado aún en memoria, no expedientes previamente confirmados;
  no descarga listados, verifica disponibilidad ni compara automáticamente.
- [Fuentes territoriales públicas y límites](EDIVETRA_PLUS_PUBLIC_SOURCES.md):
  muestra de seis comunas con población residente oficial del Censo 2024
  atribuida a INE, CC BY-SA 4.0. No equivale a área de influencia, tráfico,
  demanda, disponibilidad de terrenos ni ventas. No se descarga cartografía
  SII para uso comercial sin autorización específica. No hay consulta
  satelital ni mapa de predios en vivo; el esquema no es un render real.
- [Muestra histórica cartográfica de 36 nodos de Metro OSM](../examples/edivetra-plus-public/osm-santiago-metro/README.md),
  ODbL, independiente del sitio: para coordenadas explícitas calcula distancias
  rectas a tres **puntos de la muestra**, no a las estaciones realmente más cercanas.
  No estima accesibilidad, tránsito, demanda ni áreas de influencia.
- [Referencia aérea histórica atribuida de una plaza de Santiago](../examples/edivetra-plus-public/oam-historical-preview/README.md),
  22 de octubre de 2023, CC BY 4.0. Carga local opcional, sin consulta externa
  ni relación con el candidato, georreferencia, linderos o disponibilidad. No
  sustituye un levantamiento reciente ni es un render del proyecto.
- Para un escenario declarado (no ficticio) ya calculado, rectangular o
  poligonal con una huella aceptada explícitamente, se puede usar una
  imagen PNG/JPEG local autorizada (máximo 5 MiB, 4096 px por lado). Dos
  controles expresos determinan una similitud en coordenadas de la imagen;
  un tercer control independiente comprueba residuo y geometría. Se abstiene
  ante degeneración, error, reflejo o parcela recortada. En polígonos,
  comprueba los controles contra el polígono real declarado (no su caja)
  y la imagen contra cada vértice de parcela y huella aceptada. El archivo se lee
  sólo tras permiso y clic, se dibuja localmente en memoria, no se transmite
  ni persiste; retirar permiso/imagen/escenario borra la vista. No verifica
  linderos, lugar, ortorrectificación, escala de levantamiento o derechos;
  la superposición es conceptual y manual.

## Activación local explícita

El API experimental permanece sin montar por defecto. En una máquina
local de confianza, activar deliberadamente `ARCHITECT_PLUS_ENABLED=true`
para el proceso backend y `REACT_APP_ENABLE_EDIVETRA_PLUS=true` en la
compilación frontend. La ruta experimental sólo acepta solicitudes directas
de loopback, Host/origen local y sin cabeceras de proxy. No usar proxy o
túnel, ni publicarla como servicio. No se consulta la web, ni se persisten
los datos o se ejecuta diseño. La entrada JSON tiene límite de 32 KiB,
claves exactas, números finitos y controles de identidad de la respuesta.
Antes de evaluar, rechaza decimales cuya conversión cambiaría el valor
literal declarado, incluidos subdesbordamiento y precisión oculta; las
formas numéricamente iguales (por ejemplo, 0.001000 y 1e-3) se admiten.
No se redondea una coordenada para hacerla pasar por la grilla exigida.
Los escenarios son declaraciones y no autentican la fuente.

`POST /api/v1/plus-feasibility/evaluate` devuelve un informe de escenario
con huellas raw y de la solicitud; `POST /polygon-scenario` evalúa la
propuesta poligonal independiente (hasta 512 KiB de informe); `POST /screen` sólo filtra hechos
declarados; `GET /context` sólo expone la muestra pública atribuida. `POST /transit`
expone la referencia cartográfica fija; fuera del rectángulo se abstiene.
`POST /retail-layout` vuelve a evaluar los supuestos geométricos y comprueba
el programa explícito; no valida la identidad del escenario padre.
`POST /retail-concept-export` vuelve a evaluar el programa y genera los tres
miembros sólo si encajan y el resultado se puede releer. No adjunta al expediente
ni realiza ningún cambio hasta otra decisión humana.
Descargar el JSON y conservar las fuentes/estimaciones en el sistema
autorizado de la oficina. Convertir un escenario en un nuevo proyecto es
otra decisión explícita de la persona: propone el nombre en el formulario
de nuevo proyecto y deja un requisito personalizado **faltante**, con la huella
declarada del informe para una entrega manual posterior. No verifica la relación
entre informe, terreno y expediente, no adjunta evidencia ni registra revisión/permiso.
La navegación no crea el proyecto; cancelar lo descarta.

## Evaluación pendiente

El siguiente ensayo requiere un sitio autorizado, información municipal
vigente y una prefactibilidad alternativa realizada por un profesional.
Medir error de los escenarios frente a sus supuestos, preparación manual,
fuentes faltantes, y verificar que el paso a proyecto conserva decisiones
sin hacer pasar hipótesis por cumplimiento. Una cifra censal o una
visualización llamativa no demuestra capacidad de predecir ventas ni
validación de mercado.
