"""Only for the trial on a Mac: probar.sh copies this file as sitecustomize.py of its own Python.

Each drawing runs in a process that limits its own memory, and it refuses to work without that limit.
macOS cannot set it (RLIMIT_AS), so there, and only in this trial, the process goes on without it.
Its limits of processor and of time stay.
"""
import resource

_set = resource.setrlimit


def setrlimit(kind, limits):
    try:
        _set(kind, limits)
    except (ValueError, OSError):
        if kind != resource.RLIMIT_AS:
            raise


resource.setrlimit = setrlimit
