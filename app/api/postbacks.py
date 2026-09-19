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
ARES API module: postbacks.py

Extracted from production main.py.
Production runtime is NOT switched yet.
"""



# Route: /api/postbacks
async def get_postbacks(_=Depends(require_admin), limit: int = 50):
    limit = max(1, min(limit, 200))
    async with SessionLocal() as db:
        rows = (await db.execute(
            select(PostbackEvent.user_id, PostbackEvent.event, PostbackEvent.amount, PostbackEvent.created_at)
            .order_by(PostbackEvent.id.desc())
            .limit(limit)
        )).all()
    return [{"user_id": r[0], "event": r[1], "amount": r[2], "created_at": r[3].isoformat() if r[3] else None} for r in rows]