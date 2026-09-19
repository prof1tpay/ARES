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
ARES API module: ai.py

Extracted from production main.py.
Production runtime is NOT switched yet.
"""



# Route: /api/ai/analyst/snapshot
async def ai_analyst_snapshot(
    _=Depends(require_admin),
):
    try:
        return await analyst_funnel_snapshot()
    except Exception as e:
        logger.exception("Analyst snapshot failed")
        raise HTTPException(
            500,
            "analyst_snapshot_failed",
        )

# Route: /api/ai/analyst/{chat_id}
async def ai_analyst_client(
    chat_id: int,
    question: str = "",
    _=Depends(require_admin),
):
    try:
        return await analyst_generate(
            user_id=chat_id,
            question=question,
        )
    except Exception:
        logger.exception(
            "Client analyst failed user=%s",
            chat_id,
        )
        raise HTTPException(
            500,
            "analyst_failed",
        )

# Route: /api/ai/analytics
async def ai_analytics(
    _=Depends(require_admin),
):
    async with SessionLocal() as db:

        total = (
            await db.scalar(
                select(func.count(AICall.id))
            )
        ) or 0

        successful = (
            await db.scalar(
                select(func.count(AICall.id))
                .where(AICall.success == True)
            )
        ) or 0

        fallback = (
            await db.scalar(
                select(func.count(AICall.id))
                .where(AICall.fallback == True)
            )
        ) or 0

        failed = (
            await db.scalar(
                select(func.count(AICall.id))
                .where(AICall.success == False)
            )
        ) or 0

        avg_latency = (
            await db.scalar(
                select(func.avg(AICall.latency_ms))
                .where(AICall.latency_ms.is_not(None))
            )
        )

        rows = (
            await db.execute(
                select(
                    AICall.regime,
                    func.count(AICall.id),
                    func.avg(AICall.latency_ms),
                )
                .group_by(AICall.regime)
                .order_by(func.count(AICall.id).desc())
            )
        ).all()

    return {
        "total": total,
        "successful": successful,
        "failed": failed,
        "fallback": fallback,
        "success_rate": round(
            successful / total * 100,
            2,
        ) if total else 0,
        "fallback_rate": round(
            fallback / total * 100,
            2,
        ) if total else 0,
        "avg_latency_ms": round(
            float(avg_latency),
            2,
        ) if avg_latency is not None else 0,
        "by_regime": [
            {
                "regime": row[0],
                "calls": row[1],
                "avg_latency_ms": round(
                    float(row[2]),
                    2,
                ) if row[2] is not None else 0,
            }
            for row in rows
        ],
    }

# Route: /api/ai/health
async def ai_health(
    _=Depends(require_admin),
):
    async with SessionLocal() as db:
        total = (
            await db.scalar(
                select(func.count(AICall.id))
            )
        ) or 0

        successful = (
            await db.scalar(
                select(func.count(AICall.id))
                .where(AICall.success == True)
            )
        ) or 0

        failed = (
            await db.scalar(
                select(func.count(AICall.id))
                .where(AICall.success == False)
            )
        ) or 0

        fallback = (
            await db.scalar(
                select(func.count(AICall.id))
                .where(AICall.fallback == True)
            )
        ) or 0

    return {
        "status": "ok" if failed < max(5, total * 0.2) else "degraded",
        "total": total,
        "successful": successful,
        "failed": failed,
        "fallback": fallback,
        "success_rate": round(
            successful / total * 100,
            2,
        ) if total else 0,
    }

# Route: /api/ai/analyst/decision
async def api_analyst_decision(_=Depends(require_admin)):
    try:
        return await analyst_experiment_decision()
    except Exception:
        logger.exception("Analyst decision failed")
        return {"ok": False, "error": "analyst_decision_failed"}