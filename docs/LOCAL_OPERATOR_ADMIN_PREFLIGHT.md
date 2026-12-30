# Preparar el operador local: administrador una vez, coordinador sin código

El operador opcional no se instala ni arranca como parte del piloto Docker. Este
chequeo sólo inspecciona una copia y entorno Python **locales de confianza**. No
consulta servidores, instala paquetes, abre un puerto, lee proyectos de clientes
ni modifica la configuración. No reemplaza `verify_pilot_install.py` para Docker.

## 1. Administrador de oficina

- Usa equipo Linux x86_64 de confianza, CPython **3.12.16** en un entorno virtual
  dedicado sin paquetes del sistema. Prepara allí las versiones exactas del
  [lock revisado](../deploy/pilot/python-requirements.lock) por el procedimiento
  interno de TI. Este script no las instala. Windows, ARM, proxy, túnel,
  ejecución remota, equipos/perfiles compartidos y orígenes previos no
  confiables no están cubiertos por esta guía.
- Obtén de la revisión de ingeniería el SHA completo del commit acordado,
  independientemente del HEAD que encuentres en el equipo. Trabaja en un
  checkout independiente fresco, sin cambios, enlaces en fuentes, `.env`, bytecode
  ni archivos no seguidos/ignorados en ningún directorio. El entorno virtual va
  fuera del checkout. Evita agregar datos de clientes al checkout.
- Ejecuta en una terminal local con el intérprete del entorno virtual
  (ajusta la ruta). Quita variables de proxy/SSH/remoto, ruta/configuración
  alternativa de Python, Git y cargador de bibliotecas. El script no imprime
  sus valores; una sesión sin variables no prueba que la máquina sea segura.

```sh
/path/to/venv/bin/python -I -B -S scripts/verify_local_operator.py --expected-revision SHA_COMPLETO_REVISADO --port 8765
```

El comando coteja el SHA crudo del commit, árboles Git, índice y bytes de todos
los archivos seguidos, sin ejecutar filtros de diff/clean ni usar binarios de
PATH: requiere Git del sistema en `/usr/bin` no modificable por el usuario.
Deshabilita reemplazos/descarga perezosa/protocolos Git y no abre archivos
ignorados o no seguidos. También verifica las versiones exactas del lock y
disponibilidad de importaciones bajo el límite de espacio virtual de 3 GiB,
sin instanciar ni iniciar servicio.
`-I -B -S` es necesario desde el inicio: evita hooks de site y creación de bytecode.
Inspecciona explícitamente el entorno virtual y rechaza `.pth` y `sitecustomize`;
no autentica binarios instalados, paquetes extra, commit firmado ni el estado del SO.
El probe de importación tiene entorno mínimo sin configuración de usuario,
bloquea las lecturas externas de Python no necesarias, red, procesos y escrituras
auditables (incluida la caché de fuentes que ezdxf puede intentar crear).
Las extensiones nativas pueden eludir los hooks de auditoría de Python: no
constituyen sandbox, y los paquetes y el anfitrión deben ser de confianza.
El launcher posterior sigue siendo una acción independiente, no está probado
por esta comprobación. El
checkout y entorno no deben cambiar entre comprobación y lanzamiento; repetir
tras cambios de versión, equipo o dependencias.

Además muestra memoria y CPU visibles (incluidos límites cgroup v2 cuando
visibles); recomendación conservadora **8 GiB totales, 4 GiB disponibles, 2 CPU**,
para el coordinador y sus trabajadores acotados. No es garantía de capacidad de
job. El chequeo Tesseract sólo enumera datos de idioma locales eng/spa si existen;
es opcional, no hace OCR ni descarga idiomas. No afirma reconocimiento ni uso de
OCR automático en el agente.

- Código de salida `0`: comprobaciones observadas, no autorización automática.
- `3`: capacidad por revisar; no iniciar hasta liberar recursos o verificar
  recursos efectivos con TI.
- `2`: bloqueo de entorno/checkout/dependencias/importaciones; corregir y repetir.

El informe contiene el comando exacto del launcher en
`launch_after_admin_review`. **No lo ejecuta** ni reserva el puerto. Tras
comprobación y decisión explícita de TI, ejecutarlo desde la terminal local del
mismo equipo y perfil de usuario. Conservar el informe de preflight si procede
en ubicación interna autorizada, no credenciales ni archivos del cliente.

## 2. Coordinador de oficina (sin Git, pip ni código)

Pide a TI que abra el launcher local verificado. Desde el mismo equipo, abre
sólo el enlace de sesión que imprime la terminal, en navegador local limpio y
origen/puerto que nunca haya alojado software local no confiable. No lo
compartas, pegues en tickets, envíes por correo ni uses proxy, acceso remoto o
túnel. El enlace contiene un token aleatorio de esa sesión; no hay cuenta
compartida. El portal no garantiza borrar telemetría/sync/portapapeles del
navegador.

Sigue el [portal local](LOCAL_DOCUMENTARY_WORK_ORDER_PORTAL.md), elige
originales autorizados, revisa el plan y descarga sólo los derivados y recibos
acordados en la ubicación de oficina. No se infiere autorización técnica,
revisión ni aprobación.

Al terminar, cierra Ctrl+C en la terminal, espera a que concluya cualquier
trabajador y cierra la pestaña/perfil. TI verifica que el proceso local haya
terminado; no dejarlo como servicio permanente. Custodia o elimina únicamente
descargas de prueba y datos del navegador conforme al procedimiento interno;
este preflight no elimina archivos ni cambia políticas del equipo. No garantiza
que el sistema operativo no use swap, cachés o telemetría.
