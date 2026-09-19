"""
ARES Core Configuration.

Extracted from production main.py.
This module is currently isolated and NOT connected
to production runtime.
"""

import os
from pathlib import Path

DATABASE_URL = os.getenv(
    "DATABASE_URL",
    f"sqlite+aiosqlite:///{os.path.join(os.path.dirname(os.path.abspath(__file__)), 'data', 'funnel.db')}"
)

ADMIN_PASSWORD = os.getenv("ADMIN_PASSWORD", "")

SESSION_DIR = os.path.join(BASE_DIR, "session")
