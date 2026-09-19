from fastapi import Depends, HTTPException, Request, APIRouter

from app.models.schemas import (
    LoginRequest,
    ClientPatchRequest,
    PostbackRequest,
    LiquidateRequest,
    AttributionClickRequest,
    AttributionBindRequest,
)
from fastapi.responses import JSONResponse, HTMLResponse
from typing import Optional, List, Dict, Any
from datetime import datetime, timezone
import json
import uuid

from app.core.security import require_admin
from app.services.database import SessionLocal
"""
ARES API module: health.py

Extracted from production main.py.
Production runtime is NOT switched yet.
"""



# Route: /health
async def health():
    telegram_connected = False
    database_connected = False
    llm_configured = bool(LLM_KEY and LLM_BASE)
    
    try:
        telegram_connected = bool(client.is_connected())
    except Exception:
        telegram_connected = False
    
    try:
        async with engine.connect() as conn:
            await conn.execute(text("SELECT 1"))
        database_connected = True
    except Exception as e:
        logger.error("Health DB check failed: %r", e)
    
    status = "ok" if (database_connected and telegram_connected) else "degraded"
    
    return {
        "status": status,
        "database": "ok" if database_connected else "error",
        "telegram": "connected" if telegram_connected else "disconnected",
        "llm": "configured" if llm_configured else "not_configured",
        "pid": os.getpid(),
        "time": datetime.now(timezone.utc).isoformat(),
    }