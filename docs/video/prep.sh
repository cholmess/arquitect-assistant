# Láminas a imagen, líneas más firmes para verse en miniatura, y zonas donde cambian.
set -e; cd "$(dirname "$0")"; node snap.js assets/v1 assets/p1 1200 & node snap.js assets/v2 assets/p2 1200; wait
${PY:-python3} prep.py
