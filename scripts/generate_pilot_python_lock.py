"""Freeze dependency closure from a known-tested Linux Python 3.12 environment.
No network, no installation: fail if a declared requirement isn't installed or
its version is inconsistent. Review diffs and rerun backend tests before use.
"""
from collections import defaultdict,deque
from importlib import metadata
from pathlib import Path
import platform
import sys

from packaging.requirements import Requirement
from packaging.utils import canonicalize_name

ROOT=Path(__file__).resolve().parents[1]


def lock():
    if sys.version_info[:2]!=(3,12) or platform.system()!='Linux' or platform.machine() not in ('x86_64','AMD64'):
        raise SystemExit('Generate this lock in the tested Linux x86-64 Python 3.12 environment.')
    requirements=[Requirement(line.split('#',1)[0].strip()) for line in (ROOT/'backend/requirements.txt').read_text().splitlines() if line.split('#',1)[0].strip()]
    pending=deque(requirements);versions={};processed=defaultdict(set)
    while pending:
        req=pending.popleft();name=canonicalize_name(req.name)
        if req.url:
            raise SystemExit(f'Unpinned URL requirement: {name}')
        installed=metadata.distribution(req.name);version=installed.version
        if req.specifier and not req.specifier.contains(version,prereleases=True):
            raise SystemExit(f'{name} {version} does not satisfy {req.specifier}')
        versions[name]=version;extras={''}|set(req.extras);new=extras-processed[name]
        if not new:continue
        processed[name].update(new)
        for item in installed.requires or []:
            dependency=Requirement(item)
            if dependency.marker is None or any(dependency.marker.evaluate({'extra':extra}) for extra in new):
                pending.append(dependency)
    print('# Generated from backend/requirements.txt and installed tested dependency metadata.')
    print(f'# Python {platform.python_version()} Linux {platform.machine()}; all direct and transitive versions pinned.')
    print('# Docker build installs this list with --no-deps --only-binary=:all: and runs pip check.')
    for name,version in sorted(versions.items()):print(f'{name}=={version}')


if __name__=='__main__':lock()
