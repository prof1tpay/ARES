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
ARES API module: control.py

Extracted from production main.py.
Production runtime is NOT switched yet.
"""



# Route: /api/control/overview
async def control_overview(
    _=Depends(require_admin),
):
    try:
        async with SessionLocal() as db:
            bot_enabled = await is_bot_enabled(db)

            users = (
                await db.scalar(
                    select(func.count(User.id))
                )
            ) or 0

            active = (
                await db.scalar(
                    select(func.count(User.id))
                    .where(
                        User.last_event_at.is_not(None)
                    )
                )
            ) or 0

        snapshot = await analyst_funnel_snapshot()

        return {
            "ok": True,
            "bot_enabled": bot_enabled,
            "users": users,
            "active_users": active,
            "analyst": snapshot,
            "models": {
                "casual": LLM_MODEL_CASUAL,
                "hard": LLM_MODEL_HARD,
                "analyst": LLM_MODEL_ANALYST,
                "agent": LLM_MODEL_AGENT,
            },
            "modes": list(MODELS.keys()),
        }

    except Exception:
        logger.exception("Control overview failed")
        raise HTTPException(
            500,
            "control_overview_failed",
        )

# Route: /api/control/intelligence
async def valeria40_intelligence():

    try:
        funnel = await valeria40_funnel_intelligence()
        ai = await valeria40_ai_health()
        watchdog = await valeria40_watchdog()
        experiments = await valeria40_experiments()
        decision = await valeria40_decision()

        return _v40_json(
            data={
                "version": VALERIA_40_VERSION,
                "funnel": funnel,
                "ai": ai,
                "watchdog": watchdog,
                "experiments": experiments,
                "decision": decision,
            }
        )

    except Exception as e:

        logger.exception(
            "VALERIA 4.0 intelligence failed"
        )

        return _v40_json(
            ok=False,
            error="intelligence_failed",
        )

# Route: /api/control/watchdog
async def valeria40_watchdog_api():

    try:
        return _v40_json(
            data=await valeria40_watchdog()
        )
    except Exception:
        logger.exception(
            "VALERIA 4.0 watchdog failed"
        )
        return _v40_json(
            ok=False,
            error="watchdog_failed",
        )

# Route: /api/control/ai-health
async def valeria40_ai_health_api():

    try:
        return _v40_json(
            data=await valeria40_ai_health()
        )
    except Exception:
        logger.exception(
            "VALERIA 4.0 AI health failed"
        )
        return _v40_json(
            ok=False,
            error="ai_health_failed",
        )

# Route: /api/control/funnel
async def valeria40_funnel_api():

    try:
        return _v40_json(
            data=await valeria40_funnel_intelligence()
        )
    except Exception:
        logger.exception(
            "VALERIA 4.0 funnel failed"
        )
        return _v40_json(
            ok=False,
            error="funnel_failed",
        )

# Route: /api/control/experiments-intelligence
async def valeria40_experiments_api():

    try:
        return _v40_json(
            data={
                "experiments":
                    await valeria40_experiments()
            }
        )
    except Exception:
        logger.exception(
            "VALERIA 4.0 experiments failed"
        )
        return _v40_json(
            ok=False,
            error="experiments_failed",
        )

# Route: /api/control/decision
async def valeria40_decision_api():

    try:
        return _v40_json(
            data=await valeria40_decision()
        )
    except Exception:
        logger.exception(
            "VALERIA 4.0 decision failed"
        )
        return _v40_json(
            ok=False,
            error="decision_failed",
        )

# Route: /api/control/client-intelligence/{chat_id}
async def valeria40_client_api(chat_id: int):

    try:
        result = await valeria40_client_intelligence(
            chat_id
        )

        if not result.get("ok"):
            return _v40_json(
                ok=False,
                error=result.get("error")
            )

        return _v40_json(
            data=result
        )

    except Exception:
        logger.exception(
            "VALERIA 4.0 client intelligence failed"
        )

        return _v40_json(
            ok=False,
            error="client_intelligence_failed",
        )

# Route: /api/control/tower
async def valeria_41_control_tower():
    request_id = _v41_request_id()

    try:
        data = await _v41_tower_data()
        return {
            "ok": True,
            "data": data,
            "error": None,
            "request_id": request_id,
            "version": VALERIA_41_VERSION,
        }
    except Exception as exc:
        logger.exception("Control Tower failed request_id=%s", request_id)
        return {
            "ok": False,
            "data": None,
            "error": str(exc)[:500],
            "request_id": request_id,
            "version": VALERIA_41_VERSION,
        }

# Route: /api/control/tower/watchdog
async def valeria_41_watchdog():
    request_id = _v41_request_id()

    try:
        ai = await _v41_ai_health()
        funnel = await _v41_funnel()
        experiments = await _v41_experiments()
        watchdog = _v41_watchdog(ai, funnel, experiments)

        return {
            "ok": True,
            "data": watchdog,
            "request_id": request_id,
            "version": VALERIA_41_VERSION,
        }
    except Exception as exc:
        logger.exception("Control Tower watchdog failed request_id=%s", request_id)
        return {
            "ok": False,
            "error": str(exc)[:500],
            "request_id": request_id,
            "version": VALERIA_41_VERSION,
        }

# Route: /api/control/tower/ai
async def valeria_41_ai():
    request_id = _v41_request_id()

    try:
        return {
            "ok": True,
            "data": await _v41_ai_health(),
            "request_id": request_id,
            "version": VALERIA_41_VERSION,
        }
    except Exception as exc:
        logger.exception("Control Tower AI failed request_id=%s", request_id)
        return {
            "ok": False,
            "error": str(exc)[:500],
            "request_id": request_id,
            "version": VALERIA_41_VERSION,
        }

# Route: /api/control/tower/funnel
async def valeria_41_funnel():
    request_id = _v41_request_id()

    try:
        return {
            "ok": True,
            "data": await _v41_funnel(),
            "request_id": request_id,
            "version": VALERIA_41_VERSION,
        }
    except Exception as exc:
        logger.exception("Control Tower funnel failed request_id=%s", request_id)
        return {
            "ok": False,
            "error": str(exc)[:500],
            "request_id": request_id,
            "version": VALERIA_41_VERSION,
        }

# Route: /api/control/tower/experiments
async def valeria_41_experiments():
    request_id = _v41_request_id()

    try:
        return {
            "ok": True,
            "data": await _v41_experiments(),
            "request_id": request_id,
            "version": VALERIA_41_VERSION,
        }
    except Exception as exc:
        logger.exception("Control Tower experiments failed request_id=%s", request_id)
        return {
            "ok": False,
            "error": str(exc)[:500],
            "request_id": request_id,
            "version": VALERIA_41_VERSION,
        }