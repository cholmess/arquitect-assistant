"""Start the API of a published server: python -m app.public_server. Refuses to start half configured."""
import os
import re
import sys

from app.api.shared_office import FOLDER, SETUP
from app.core.public_site import HOST, public_host

# Made for one computer or with access rules of their own.
LOCAL_ONLY = ('ARCHITECT_WORKSPACE_', 'ARCHITECT_LARGE_IFC_', 'ARCHITECT_PLUS_')


def validate(env):
    public_host()
    if not env.get(HOST):
        raise ValueError(f'Falta {HOST}: el dominio del sitio.')
    if not os.path.isabs(env.get(FOLDER, '')):
        raise ValueError(f'Falta {FOLDER}: la carpeta de los proyectos.')
    if not re.fullmatch(r'[0-9a-f]{64}', env.get(SETUP, '')):
        raise ValueError(f'Falta {SETUP}: sin ella nadie puede crear la oficina.')
    extra = [k for k, v in env.items() if k.startswith(LOCAL_ONLY) and v not in ('', 'false')]
    if extra:
        raise ValueError(f'No se publica con {extra[0]} activado.')


def command():
    # Only the proxy reaches this port, so its word on HTTPS is trusted.
    return [sys.executable, '-m', 'uvicorn', 'main:app', '--host', '0.0.0.0', '--port', '8000', '--workers', '1', '--no-access-log', '--no-server-header',
            '--proxy-headers', '--forwarded-allow-ips', '*', '--limit-concurrency', '100', '--timeout-keep-alive', '5', '--timeout-graceful-shutdown', '30']


if __name__ == '__main__':
    try:
        validate(os.environ)
    except ValueError as exc:
        sys.exit(str(exc))
    os.umask(0o077)
    os.execv(sys.executable, command())
