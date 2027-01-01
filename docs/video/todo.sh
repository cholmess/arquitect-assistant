#!/bin/bash
# Graba la aplicación y genera los dos videos.  REPO=ruta/al/repo PY=python con las dependencias del backend  ./todo.sh [solo-capturas]
set -e; cd "$(dirname "$0")"; T=${TRABAJO:-/tmp/video-oficina}; rm -rf "$T"; mkdir -p "$T" assets out
cp "$REPO"/frontend/src/fonts/*.woff2 "$REPO"/frontend/src/brand.json "$REPO"/frontend/public/examples/recorrido/historia.json assets/
$PY seed_office.py "$REPO" "$T/uno" > "$T/uno.key" &
$PY gen_sheets.py "$REPO" assets && PY=$PY bash prep.sh >/dev/null &
$PY serve_office.py "$REPO" "$T/dos" >"$T/dos.log" 2>&1 & A=$!
wait %1 %2
(cd "$REPO/backend" && ARCHITECT_SHARED_OFFICE_DIR="$T/uno" exec $PY -m uvicorn main:app --port 8001 --log-level error) >"$T/uno.log" 2>&1 & B=$!
(cd "$REPO/frontend" && exec node node_modules/.bin/vite --port 3000) >"$T/vite.log" 2>&1 & C=$!
trap 'kill $A $B $C 2>/dev/null' EXIT
for u in 8000/api/v1/shared-office 8001/api/v1/shared-office 3000; do for i in $(seq 60); do curl -sf localhost:$u >/dev/null && continue 2; sleep 1; done; echo "no responde $u"; exit 1; done
node capture.js "$T/dos" "$T/uno.key" >/dev/null; kill $A $B $C; [ "$1" ] && exit 0
node render.js h out/trazavera-horizontal.mp4; node render.js v out/trazavera-vertical.mp4
