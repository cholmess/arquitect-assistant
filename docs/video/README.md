# Video de demostración

Unos 76 segundos, en horizontal (1920 × 1080) y vertical (1080 × 1920), con la aplicación real y el proyecto ficticio de `/recorrido`.

    REPO=$PWD PY=python3.12 docs/video/todo.sh

Necesita las dependencias del backend y del frontend, `ffmpeg` y Playwright. Tarda unos seis minutos y deja los MP4 en `docs/video/out/`. Con un argumento (`todo.sh capturas`) solo vuelve a grabar la aplicación.

- El nombre y la marca salen de `frontend/src/brand.json`.
- El contacto del cierre se escribe en `config.json`; vacío, no aparece.
- `film.js` contiene la película: cada cuadro es una función del tiempo. `node render.js h hoja.png 1,20,40` saca una hoja con esos segundos.
- `record.js` graba la aplicación en uso con la hora de cada cuadro. El cronómetro del video sale de esa grabación, que se reproduce sin acelerar; entre las dos tomas hay un corte.
- Las láminas y los cambios vienen del motor. La oficina y las personas son ficticias.

## Segundo video: del terreno a los planos

    export REPO=$PWD PY=python3.12 T=/tmp/video-vina; cd docs/video; mkdir -p assets
    cp $REPO/frontend/src/fonts/*.woff2 $REPO/frontend/src/brand.json assets/
    bash start_api.sh; node sitio.mjs; node record2.js h; node record2.js v; kill $(cat $T/api.pid $T/vite.pid)
    PAG=film2 node render.js h out/vina-horizontal.mp4; PAG=film2 node render.js v out/vina-vertical.mp4

Cada grabación toma unos tres minutos y conviene no correr otra cosa a la vez, porque el video muestra esos tiempos. Solo la espera de las láminas va acelerada, y lo dice. El lote está calcado de las bases públicas del concurso y se dibuja plano.
