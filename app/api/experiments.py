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
ARES API module: experiments.py

Extracted from production main.py.
Production runtime is NOT switched yet.
"""



# Route: /api/experiments
async def api_experiments(_=Depends(require_admin)):
    try:
        async with SessionLocal() as db:
            return {"ok": True, "experiments": await experiment_snapshot(db)}
    except Exception as e:
        logger.exception("Experiment snapshot failed")
        return {"ok": False, "error": "experiment_snapshot_failed"}

# Route: /api/experiments/{experiment_id}/toggle
async def api_toggle_experiment(experiment_id: int, body: dict = None, _=Depends(require_admin)):
    try:
        async with SessionLocal() as db:
            experiment = await db.get(Experiment, experiment_id)
            if not experiment:
                return {"ok": False, "error": "experiment_not_found"}
            
            enabled = True
            if body and "enabled" in body:
                enabled = bool(body["enabled"])
            
            experiment.enabled = enabled
            await db.commit()
            
            await audit_log(
                action="experiment_enabled" if enabled else "experiment_disabled",
                details=f"id={experiment_id}",
            )
            
            return {"ok": True, "enabled": enabled}
    except Exception:
        logger.exception("Toggle experiment failed")
        return {"ok": False, "error": "experiment_toggle_failed"}