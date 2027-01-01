# Publicar en Internet

Deja la aplicación en un servidor propio con HTTPS, para que cada persona entre desde su equipo. Nada de esto se contrata ni se publica solo.

## Qué queda funcionando

- **Un sitio con HTTPS.** El certificado se consigue y se renueva solo.
- **Abierto:** la portada, el recorrido y las páginas. **Cerrado:** todo lo que procesa o guarda archivos. Antes de leer una carga, el servidor comprueba quién la envía.
- **Las herramientas de planos son sólo para la oficina.** El mandante y la constructora entran a su página y no pueden usarlas.
- **Una copia de seguridad diaria**, revisada al hacerla. Se guardan las últimas 14.
- El sitio pide a los buscadores que no lo muestren.

## Qué necesitas

- Un servidor Linux x86-64 con 8 GB de memoria, 2 núcleos o más y 80 GB de disco. Ubuntu 24.04 sirve. Abre sólo los puertos 22, 80 y 443 en el firewall del proveedor.
- Git, Python 3 y [Docker Engine con Compose](https://docs.docker.com/engine/install/ubuntu/).
- Un dominio cuyo registro A apunte a la dirección del servidor. Para una prueba sin comprar dominio sirve `203-0-113-7.sslip.io`, con la dirección del servidor separada por guiones.

**Elige el dominio definitivo antes de invitar a otras empresas.** La sesión queda en el navegador para ese dominio: si cambia, todos necesitan un enlace nuevo.

## Publicar

En el servidor, dentro del repositorio:

```bash
python3 deploy/publico/preparar.py planos.ejemplo.cl   # muestra una vez la clave para crear la oficina
docker compose build
docker compose up -d --wait
```

Abre `https://planos.ejemplo.cl/oficina`, crea la oficina con esa clave e invita a las personas desde «Personas». Los proyectos compartidos ya quedan activados.

Si algo no parte: `docker compose ps` y `docker compose logs --tail 50`.

## Copias de seguridad

```bash
docker compose exec respaldos python -m app.office_admin respaldar   # una copia ahora
docker compose ps respaldos                                          # «unhealthy»: no hay copia reciente
docker compose exec respaldos ls /respaldos
docker compose cp respaldos:/respaldos/oficina-AAAAMMDD-HHMMSS.sqlite .
```

Las copias están en el mismo servidor, así que no bastan si éste se pierde. Activa además los respaldos automáticos del proveedor y baja una copia a otro lugar cada semana. Cada copia contiene todos los modelos y los nombres de las personas: guárdala cifrada.

Para restaurar en un servidor nuevo, o después de apartar los datos dañados:

```bash
docker compose up -d --wait respaldos && docker compose cp oficina-AAAAMMDD-HHMMSS.sqlite respaldos:/respaldos/
docker compose stop api
docker compose run --rm --no-deps respaldos restaurar /respaldos/oficina-AAAAMMDD-HHMMSS.sqlite
docker compose up -d --wait
```

No reemplaza datos existentes. Si los hay, apártalos primero: `docker compose run --rm --no-deps --entrypoint mv respaldos /datos/oficina/oficina.sqlite /datos/oficina/danada.sqlite`.

## Actualizar

```bash
docker compose exec respaldos python -m app.office_admin respaldar
git pull --ff-only
docker compose build --pull && docker compose up -d --wait
```

El sitio se detiene unos segundos. Actualiza también el sistema del servidor cada mes.

## Si alguien pierde su acceso

Un socio o el gerente general le crea otro enlace en «Personas». Si quien lo perdió es el único que administra la oficina:

```bash
docker compose exec respaldos python -m app.office_admin personas
docker compose exec respaldos python -m app.office_admin enlace ID
```

El enlace nuevo queda escrito en el historial de la oficina. No sirve para entrar como mandante ni como constructora.

## Límites que conviene saber

- **No hay contraseña ni segundo factor.** Cada persona entra con un enlace de un solo uso que vence en 7 días, y su sesión queda en ese navegador hasta que sale o le quitan el acceso. Manda cada enlace sólo a su destinatario.
- Quien administra el servidor puede leer los archivos. Limita quién entra a él y usa llaves SSH, no contraseñas.
- El motor procesa un modelo a la vez; los demás esperan su turno. Alcanza para un piloto, no para muchas oficinas.
- No hay límite de solicitudes por persona ni protección contra un ataque masivo.
- No ha tenido una revisión de seguridad externa. Hazla antes de vender el servicio a muchas oficinas.
- Guarda nombres y datos de otras empresas: define con un abogado los términos de uso y la política de privacidad.
