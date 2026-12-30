# Edivetra · puesta en marcha local para TI

Sólo para una estación de confianza, **primera prueba con archivos ficticios**.
Obtén de ingeniería el SHA completo revisado, independientemente del HEAD
encontrado, y prepara un checkout limpio de esa revisión. No copies fuentes
reales, `.env`, credenciales ni descargas al checkout. No uses túneles, proxies
ni direcciones públicas. Estas comprobaciones no instalan ni arrancan servicios;
cada modo tiene condiciones distintas.

## 1. Cartera, checklist y cierre documental: piloto Docker

En el host local con Engine 28+, Compose v2 y contenedores Linux amd64, desde la raíz:

```sh
python scripts/check_pilot_packaging.py
python scripts/verify_pilot_install.py
```

Comprueba que ambas verificaciones pasan, `checkout_revision` coincide con el
SHA revisado y revisa la capacidad si `recommended_10gib_3cpu_available` es
falso. Tras revisión explícita de TI, usa el `build_command` y luego el
`start_command` impresos, sin cambiar contexto ni revisión. Una vez iniciado,
verifica (no arranca contenedores):

```sh
python scripts/verify_pilot_install.py --running
```

Si todo coincide, abre sólo `http://127.0.0.1:8080/proyectos` y prueba
[LUMEN ficticio](PILOTO_OFICINA_PRIMER_CAMBIO.md). No incluye los portales nativos
ordinario ni parcial. [Requisitos, revisión, parada y respaldos](../LOCAL_PILOT.md).

## 2. Láminas nativas y agente documental: operador ordinario

Linux x86_64 de confianza, CPython 3.12.16 en entorno virtual dedicado fuera del
checkout, dependencias del lock revisado. No se califica Docker Desktop/WSL/Windows/macOS
para este modo. Sustituye ruta y SHA por los autorizados; sin variables de proxy,
SSH o configuración alternativa:

```sh
/path/to/venv/bin/python -I -B -S scripts/verify_local_operator.py --expected-revision SHA_COMPLETO_REVISADO --port 8765
```

Salida `0` y `launch_after_admin_review` son comprobación observada, no permiso
ni garantía; `2` bloquea, `3` exige revisar capacidad. Recomendación: 8 GiB
total, 4 GiB disponibles, 2 CPU. Tras decisión expresa de TI, usa sólo el launcher
impreso. Abre el enlace de sesión sólo en navegador/perfil local limpio; no lo
compartas. Ctrl+C, espera trabajadores y cierra el perfil.
[Preparación y cierre](LOCAL_OPERATOR_ADMIN_PREFLIGHT.md).

## 3. IFC mayor: operador parcial dedicado (opt-in)

No está incluido en los modos 1 ni 2. Requiere preflight nativo del modo 2 y
revisión separada de TI del equipo dedicado Linux x86_64: ≥8 GiB totales,
**≥6 GiB disponibles**, ≥2 CPU visibles; sin otros trabajos pesados. El comando
distinto y puerto 8766 están en la [guía del operador parcial](LOCAL_LARGE_SELECTED_IFC_PORTAL.md).
No uses el resultado del modo 2 como conformidad del modo 3 ni lo actives
automáticamente.

**Patio Norte A→B→C** requiere el modo 1 (cartera/cierre) y el modo 2 (láminas y
comparación); el modo 3 no es necesario para ese ejercicio. Sigue el
[recorrido ficticio](PATIO_OPERATOR_QUICKSTART.md) sin datos de clientes.
Cada comprobación se repite después de cambiar equipo, revisión o dependencias.
No equivale a seguridad garantizada, soporte de todos los equipos ni autorización
de fuentes reales.
