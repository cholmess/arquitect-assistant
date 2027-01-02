# REPO PY T : motor en :8000 y la aplicación en :3000, sin proyectos guardados
rm -rf $T; mkdir -p $T/o
(cd $REPO/backend; env -u ANTHROPIC_API_KEY ARCHITECT_SHARED_OFFICE_DIR=$T/o nohup $PY -m uvicorn main:app --port 8000 --log-level error >$T/api.log 2>&1 & echo $! >$T/api.pid)
(cd $REPO/frontend; nohup node node_modules/.bin/vite --port 3000 >$T/vite.log 2>&1 & echo $! >$T/vite.pid)
for u in 8000/api/v1/site-design/assistant 3000; do for i in $(seq 40); do curl -sf localhost:$u >/dev/null && break; sleep 1; done; done
