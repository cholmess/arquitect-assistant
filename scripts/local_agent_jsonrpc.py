#!/usr/bin/env python3
"""Explicit local Edivetra JSON-RPC stdio adapter; not MCP."""
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from app.core.local_agent_jsonrpc import serve

if __name__ == "__main__":
    # No options to choose files, arbitrary modules, commands or endpoints.
    if len(sys.argv) != 1:
        sys.exit("This adapter accepts only bounded JSON-RPC requests on stdin.")
    serve(sys.stdin.buffer, sys.stdout.buffer)
