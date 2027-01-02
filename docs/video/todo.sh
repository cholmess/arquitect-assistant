#!/bin/bash
# Graba la aplicación en uso y genera los dos videos.  REPO=ruta/al/repo PY=python con las dependencias del backend  ./todo.sh [solo-capturas]
set -e; cd "$(dirname "$0")"; export REPO PY; W=${TRABAJO:-/tmp/video-oficina}; mkdir -p assets out
cp "$REPO"/frontend/src/fonts/*.woff2 "$REPO"/frontend/src/brand.json "$REPO"/frontend/public/examples/recorrido/historia.json assets/
$PY gen_sheets.py "$REPO" assets && bash prep.sh >/dev/null
# Primero las láminas y después la grabación: los tiempos que muestra el video se miden sin otra carga en la máquina.
for f in h v; do export T="$W/$f"; bash start_live.sh; trap 'kill $(cat "$T/api.pid" "$T/vite.pid") 2>/dev/null' EXIT
  node record.js $f "$T"; kill $(cat "$T/api.pid" "$T/vite.pid"); trap - EXIT; sleep 1; done
[ "$1" ] && exit 0
node render.js h out/trazavera-horizontal.mp4; node render.js v out/trazavera-vertical.mp4
