# Video de demostración

Unos 76 segundos, en horizontal (1920 × 1080) y vertical (1080 × 1920), con la aplicación real y el proyecto ficticio de `/recorrido`.

    REPO=$PWD PY=python3.12 docs/video/todo.sh

Necesita las dependencias del backend y del frontend, `ffmpeg` y Playwright. Tarda unos seis minutos y deja los MP4 en `docs/video/out/`. Con un argumento (`todo.sh capturas`) solo vuelve a grabar la aplicación.

- El nombre y la marca salen de `frontend/src/brand.json`.
- El contacto del cierre se escribe en `config.json`; vacío, no aparece.
- `film.js` contiene la película: cada cuadro es una función del tiempo. `node render.js h hoja.png 1,20,40` saca una hoja con esos segundos.
- `record.js` graba la aplicación en uso con la hora de cada cuadro. El cronómetro del video sale de esa grabación, que se reproduce sin acelerar; entre las dos tomas hay un corte.
- Las láminas y los cambios vienen del motor. La oficina y las personas son ficticias.
