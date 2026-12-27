"""
Vercel Python Serverless Function Entrypoint for Namma Stay (/api/*).
Reuses backend.server.NammaStayHandler directly with zero external dependencies.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

# Ensure Vercel serverless flag is recognized for writable /tmp SQLite storage
os.environ.setdefault("VERCEL", "1")

from backend.db import ensure_db_ready  # noqa: E402
from backend.server import NammaStayHandler  # noqa: E402

ensure_db_ready()


class handler(NammaStayHandler):
    """Vercel serverless HTTP handler for all /api/* routes."""
    pass
