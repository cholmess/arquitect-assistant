# Video de demostración

Un minuto, en horizontal (1920 × 1080) y vertical (1080 × 1920), con la aplicación real y el proyecto ficticio de `/recorrido`.

    REPO=$PWD PY=python3.12 docs/video/todo.sh

Necesita las dependencias del backend y del frontend, `ffmpeg` y Playwright. Tarda unos cuatro minutos y deja los MP4 en `docs/video/out/`. Con un argumento (`todo.sh capturas`) solo vuelve a grabar las pantallas.

- El nombre y la marca salen de `frontend/src/brand.json`.
- El contacto del cierre se escribe en `config.json`; vacío, no aparece.
- `film.js` contiene la película: cada cuadro es una función del tiempo. `node render.js h hoja.png 1,20,40` saca una hoja con esos segundos.
- Las láminas, los cambios, los cobros y las consultas vienen del motor y del generador del recorrido. Las tres plantas encimadas del comienzo y sus nombres de archivo son una ilustración.
