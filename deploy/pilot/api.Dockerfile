# Exact Python patch used by the verified local dependency environment.
# Optional digest-pinned image override may be supplied by a reviewed build.
ARG PYTHON_IMAGE=python:3.12.16-slim-bookworm
FROM ${PYTHON_IMAGE}

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PYTHONUTF8=1 \
    PYTHONNOUSERSITE=1 PIP_DISABLE_PIP_VERSION_CHECK=1 PIP_NO_CACHE_DIR=1 \
    HOME=/tmp TMPDIR=/tmp OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1

RUN apt-get update \
 && apt-get install -y --no-install-recommends \
      tesseract-ocr tesseract-ocr-eng tesseract-ocr-spa \
      fonts-dejavu-core libgomp1 libgl1 libglib2.0-0 libstdc++6 \
 && rm -rf /var/lib/apt/lists/* \
 && tesseract --list-langs 2>/dev/null | grep -qx spa \
 && groupadd --gid 10001 arquitect \
 && useradd --uid 10001 --gid 10001 --no-create-home --shell /usr/sbin/nologin arquitect \
 && install -d -m 0700 -o 10001 -g 10001 /datos /respaldos

WORKDIR /srv/arquitect
COPY deploy/pilot/python-requirements.lock /srv/arquitect/python-requirements.lock
# Do not consult a mutable resolver for transitives or build packages from
# source. The full closure was captured from tested Linux x86-64 Python 3.12.
RUN python -m pip install --no-deps --only-binary=:all: -r python-requirements.lock \
 && python -m pip check \
 && python -c 'import ifcopenshell, ifcopenshell.geom, ezdxf, ezdwg, fitz, pytesseract, openpyxl, docx'

COPY backend/main.py /srv/arquitect/main.py
COPY backend/app/ /srv/arquitect/app/
COPY deploy/pilot/api_entrypoint.py /srv/arquitect/pilot_entrypoint.py

ARG ARCHITECT_PILOT_REVISION=unverified
LABEL org.opencontainers.image.revision=${ARCHITECT_PILOT_REVISION}
USER 10001:10001
EXPOSE 8000
# Internal network bind only; the compose file publishes no API host port.
ENTRYPOINT ["python", "pilot_entrypoint.py"]
