# Backend hardening — 30 diciembre 2026

## Dependencias verificadas

El backend y el piloto Linux x86-64/Python 3.12 comparten los pins directos; el lock del piloto se regeneró desde una instalación limpia con ruedas compatibles y versiones exactas, y se ejecutó `pip check`. No se compilaron dependencias desde fuentes ni se agregaron proveedores de telemetría.

| Componente | Cambio | Evidencia primaria |
|---|---|---|
| FastAPI / Starlette | 0.104.1 / 0.27.0 → 0.163.2 / 1.11.2 | [FastAPI GHSA-f56c](https://github.com/fastapi/fastapi/security/advisories/GHSA-f56c-v883-vx8r), [Starlette GHSA-g2cf](https://github.com/Kludex/starlette/security/advisories/GHSA-g2cf-gvmv-xqv6), [GHSA-c375](https://github.com/Kludex/starlette/security/advisories/GHSA-c375-xmjr-3hg8) |
| python-multipart | 0.0.6 → 0.0.37 | [GHSA-pp6c](https://github.com/Kludex/python-multipart/security/advisories/GHSA-pp6c-gr5w-3c5g), [GHSA-qj86](https://github.com/Kludex/python-multipart/security/advisories/GHSA-qj86-fwff-p8c8), [GHSA-v2qr](https://github.com/Kludex/python-multipart/security/advisories/GHSA-v2qr-c7qm-5hwr) |
| Pillow | 10.1.0 → 13.0.0 | [GHSA-78g4](https://github.com/python-pillow/Pillow/security/advisories/GHSA-78g4-xqwv-q3g8), [GHSA-xgh8](https://github.com/python-pillow/Pillow/security/advisories/GHSA-xgh8-jp6q-p5x8) |
| Pydantic | 2.5.0 → 2.14.4 | [GHSA-3r8g](https://github.com/pydantic/pydantic/security/advisories/GHSA-3r8g-cqwr-jr29), [GHSA-955g](https://github.com/pydantic/pydantic/security/advisories/GHSA-955g-x97g-8mcp) |
| OpenTelemetry API (nuevo requisito de FastAPI) | pin 1.45.2 | [GHSA-xcq7](https://github.com/open-telemetry/opentelemetry-python/security/advisories/GHSA-xcq7-p3pf-p88h), [GHSA-mf5v](https://github.com/open-telemetry/opentelemetry-python/security/advisories/GHSA-mf5v-w3w3-f6cg) |
| pytest / pytest-asyncio (pruebas) | 7.4.3 / 0.21.1 → 9.0.3 / 1.3.0 | [GHSA-6w46](https://github.com/advisories/GHSA-6w46-j5rx-g56g), [pytest 9.0.3](https://github.com/pytest-dev/pytest/releases/tag/9.0.3) |

Se actualizaron también pydantic-settings, python-dotenv y HTTPX por compatibilidad. NumPy y Shapely se declaran explícitamente porque el código los importa. Se retiraron pandas, python-jose, passlib, sqlalchemy y alembic: no hay imports de esas dependencias en las fuentes Python del backend ni sus scripts; la persistencia opt-in usa `sqlite3`. `pytesseract` detecta pandas opcionalmente, pero el procesamiento de documentos usa texto o diccionarios, no DataFrames. No se introduce autenticación JWT.

### Límites pendientes

- PyPI aún publicaba Pillow 13.0.0 el 30 de diciembre; [GHSA-rr9w](https://github.com/python-pillow/Pillow/security/advisories/GHSA-rr9w-vmjp-9cg9) nombra 13.1.0, prevista [para el 2 de enero](https://github.com/python-pillow/Pillow/issues/10276). El repositorio no utiliza `ImageMath`; actualizar y volver a probar tan pronto exista la rueda estable compatible. El lector CIP admite exclusivamente los decodificadores JPEG/PNG según extensión y hasta 40 megapíxeles. No declarar el lock libre de vulnerabilidades.
- La revisión de los metadatos de avisos de las versiones exactas de PyPI es un control puntual, no una certificación de seguridad integral. El perfil local sigue sin autenticación general: no exponerlo en Internet.

## Compatibilidad y verificación

- CORS acepta exclusivamente `http://localhost:3000` y `http://127.0.0.1:3000`. Antes del parser o la admisión, peticiones de navegador con orígenes extraños, duplicados o no coincidentes se rechazan; se mantiene el mismo origen loopback (puertos efímeros, desarrollo y piloto) y los workspaces remotos retienen su propia restricción TLS/origen/bearer. Los clientes no navegador no reciben autenticación por esta política.
- Las dos rutas de reemisión nativa conservan su límite declarado de 2 MiB por parte multipart no-archivo. Las demás rutas retienen el límite upstream de 1 MiB. Se mantiene el límite agregado y la admisión de documentos existente. El cálculo y la validación de cabidas aceptan hasta 1 MiB JSON; los informes hasta 4 MiB, con admisión antes del parseo.
- Pruebas de regresión de origen, preflight, carga, remotos opt-in, límites, reemisión y cierre documental. En el cambio aislado de pytest se reprodujo la colección completa idéntica de 2.812 IDs con ambas versiones (antes de integrar los cambios concurrentes de cabidas), pasaron 189 pruebas enfocadas y 50 de verificación CI. El runner real de los tres shards emitió hashes coincidentes y exactamente un test ejecutado por shard en una suite sintética. La muestra `.env.example` arranca Uvicorn sin edición, carga un CIP sintético usando el subproceso real y responde correctamente a una comprobación de origen confiable y otra no confiable.
- `python scripts/check_pilot_packaging.py --check-installed` valida contrato, pins y recursos estáticos. El motor Docker real se sigue verificando en CI; no se simuló una prueba de contenedor cuando Docker no estaba disponible localmente.
