"""Crea el archivo .env del servidor publicado, para un dominio: python3 deploy/publico/preparar.py dominio.cl

Muestra una sola vez la clave para crear la oficina; en el servidor queda sólo su huella.
"""
import hashlib
import os
import re
import secrets
import sys
from pathlib import Path

ENV = Path(__file__).resolve().parents[2] / '.env'


def main(args):
    if len(args) != 1 or not re.fullmatch(r'(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z0-9-]{2,63}', args[0]):
        sys.exit('Uso: python3 deploy/publico/preparar.py dominio.cl (en minúsculas, sin https://)')
    if ENV.exists():
        sys.exit(f'{ENV} ya existe. Para cambiar el dominio, edita la línea SITIO; para otra clave, bórralo y repite.')
    key = secrets.token_urlsafe(24)
    with os.fdopen(os.open(ENV, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600), 'w') as f:
        f.write(f'COMPOSE_FILE=compose.publico.yml\nSITIO={args[0]}\nCLAVE_SHA256={hashlib.sha256(key.encode()).hexdigest()}\n')
    print(f'Listo. Guarda esta clave en tu administrador de contraseñas; no se vuelve a mostrar:\n\n  {key}\n\nLa pide https://{args[0]}/oficina al crear la oficina.')


if __name__ == '__main__':
    main(sys.argv[1:])
