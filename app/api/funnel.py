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
ARES API module: funnel.py

Extracted from production main.py.
Production runtime is NOT switched yet.
"""



# Route: /api/funnel/intelligence
async def api_funnel_intelligence(_=Depends(require_admin)):
    try:
        return {"ok": True, **await funnel_intelligence_snapshot()}
    except Exception:
        logger.exception("Funnel intelligence failed")
        return {"ok": False, "error": "funnel_intelligence_failed"}