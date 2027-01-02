# REPO PY T : oficina recién creada en :8000 y la aplicación compilada en :3000
rm -rf $T; mkdir -p $T; $PY seed_live.py $REPO $T/o > $T/key
(cd $REPO/backend; ARCHITECT_SHARED_OFFICE_DIR=$T/o nohup $PY -m uvicorn main:app --port 8000 --log-level error >$T/api.log 2>&1 & echo $! >$T/api.pid)
(cd $REPO/frontend; nohup node node_modules/.bin/vite --port 3000 >$T/vite.log 2>&1 & echo $! >$T/vite.pid)
for u in 8000/api/v1/shared-office 3000; do for i in $(seq 40); do curl -sf localhost:$u >/dev/null && break; sleep 1; done; done
