#!/bin/bash
# Levanta la aplicación completa en este computador, con un proyecto ficticio y un acceso por rol.
#   ./probar.sh             la prepara si hace falta y la abre
#   ./probar.sh --de-nuevo  vuelve a cargar el proyecto ficticio desde cero
set -euo pipefail
cd "$(dirname "$0")"
PRUEBA="$PWD/.prueba"
PUERTO="${PUERTO:-8123}"
export PATH="$HOME/.local/bin:$PATH"
fallo() { echo; echo "$1" >&2; exit 1; }

case "${1:-}" in
  '') ;;
  --de-nuevo) rm -rf "$PRUEBA/datos" ;;
  *) fallo "Uso: ./probar.sh [--de-nuevo]" ;;
esac
command -v uv >/dev/null || fallo "Falta uv. Instálalo con:  curl -LsSf https://astral.sh/uv/install.sh | sh"
if (exec 3<>"/dev/tcp/127.0.0.1/$PUERTO") 2>/dev/null; then
  fallo "Ya hay algo funcionando en el puerto $PUERTO. Si es esta aplicación, ábrela en http://localhost:$PUERTO/accesos o ciérrala con Control + C en su ventana. Para usar otro puerto:  PUERTO=8124 ./probar.sh"
fi
mkdir -p "$PRUEBA"

echo "1/3  Programas de la aplicación"
PYTHON="$PRUEBA/python/bin/python"
[ -x "$PYTHON" ] || uv venv --quiet --clear --python 3.12 "$PRUEBA/python"
# Node viene como paquete, para no pedir otra instalación.
uv pip install --quiet --python "$PYTHON" --only-binary :all: -r deploy/pilot/python-requirements.lock nodejs-wheel==24.19.0 nodejs-wheel-binaries==24.19.0
export PATH="$PRUEBA/python/bin:$PATH"
if [ "$(uname)" = Darwin ]; then
  cp scripts/probar_mac.py "$("$PYTHON" -c 'import site; print(site.getsitepackages()[0])')/sitecustomize.py"
fi

echo "2/3  Pantallas"
if [ ! -f "$PRUEBA/web/index.html" ] || ! "$PYTHON" scripts/probar.py web-al-dia "$PRUEBA"; then
  (cd frontend && npm ci --include=dev --no-audit --no-fund --loglevel=error &&
    CI=true GENERATE_SOURCEMAP=false BUILD_PATH="$PRUEBA/web" npm run build --silent -- --logLevel error)
  "$PYTHON" scripts/probar.py web-lista "$PRUEBA"
fi

echo "3/3  Proyecto ficticio"
[ -f "$PRUEBA/datos/oficina.sqlite" ] || { echo "     Se dibuja de nuevo completo; la primera vez demora un par de minutos."; "$PYTHON" scripts/probar.py datos "$PRUEBA"; }

exec "$PYTHON" scripts/probar.py servir "$PRUEBA" "$PUERTO"
