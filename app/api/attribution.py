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
ARES API module: attribution.py

Extracted from production main.py.
Production runtime is NOT switched yet.
"""



# Route: /api/attribution/click
async def attribution_click(
    body: AttributionClickRequest,
):
    async with SessionLocal() as db:
        existing = await db.scalar(
            select(AttributionClick).where(
                AttributionClick.click_id == body.click_id
            )
        )

        if existing:
            return {
                "ok": True,
                "duplicate": True,
                "click_id": existing.click_id,
            }

        db.add(
            AttributionClick(
                click_id=body.click_id,
                source=body.source,
                campaign=body.campaign,
                placement=body.placement,
                creative=body.creative,
            )
        )

        await db.commit()

    return {
        "ok": True,
        "click_id": body.click_id,
    }

# Route: /api/attribution/bind
async def attribution_bind(
    body: AttributionBindRequest,
):
    async with SessionLocal() as db:
        click = await db.scalar(
            select(AttributionClick).where(
                AttributionClick.click_id == body.click_id
            )
        )

        if not click:
            raise HTTPException(
                status_code=404,
                detail="click_id not found",
            )

        click.user_id = body.user_id

        if click.registered_at is None:
            click.registered_at = datetime.now(timezone.utc)

        await db.commit()

    return {
        "ok": True,
        "click_id": body.click_id,
        "user_id": body.user_id,
    }

# Route: /api/attribution/analytics
async def attribution_analytics(
    _=Depends(require_admin),
):
    async with SessionLocal() as db:

        clicks = (
            await db.scalar(
                select(func.count(AttributionClick.id))
            )
        ) or 0

        registered = (
            await db.scalar(
                select(func.count(AttributionClick.id))
                .where(
                    AttributionClick.registered_at.is_not(None)
                )
            )
        ) or 0

        converted = (
            await db.scalar(
                select(func.count(AttributionClick.id))
                .where(
                    AttributionClick.converted_at.is_not(None)
                )
            )
        ) or 0

        revenue = (
            await db.scalar(
                select(func.coalesce(
                    func.sum(AttributionClick.revenue),
                    0,
                ))
            )
        ) or 0

        rows = (
            await db.execute(
                select(
                    AttributionClick.source,
                    AttributionClick.campaign,
                    func.count(AttributionClick.id),
                    func.count(
                        AttributionClick.registered_at
                    ),
                    func.count(
                        AttributionClick.converted_at
                    ),
                    func.coalesce(
                        func.sum(AttributionClick.revenue),
                        0,
                    ),
                )
                .group_by(
                    AttributionClick.source,
                    AttributionClick.campaign,
                )
                .order_by(
                    func.count(
                        AttributionClick.id
                    ).desc()
                )
            )
        ).all()

    return {
        "clicks": clicks,
        "registered": registered,
        "converted": converted,
        "revenue": float(revenue),
        "registration_rate": round(
            registered / clicks * 100,
            2,
        ) if clicks else 0,
        "conversion_rate": round(
            converted / registered * 100,
            2,
        ) if registered else 0,
        "by_source": [
            {
                "source": row[0],
                "campaign": row[1],
                "clicks": row[2],
                "registered": row[3],
                "converted": row[4],
                "revenue": float(row[5] or 0),
            }
            for row in rows
        ],
    }

# Route: /api/attribution/clicks
async def attribution_clicks(
    _=Depends(require_admin),
    limit: int = 100,
):
    limit = max(1, min(limit, 500))

    async with SessionLocal() as db:
        rows = (
            await db.execute(
                select(
                    AttributionClick.click_id,
                    AttributionClick.source,
                    AttributionClick.campaign,
                    AttributionClick.placement,
                    AttributionClick.creative,
                    AttributionClick.user_id,
                    AttributionClick.clicked_at,
                    AttributionClick.registered_at,
                    AttributionClick.converted_at,
                    AttributionClick.revenue,
                )
                .order_by(
                    AttributionClick.id.desc()
                )
                .limit(limit)
            )
        ).all()

    return [
        {
            "click_id": r[0],
            "source": r[1],
            "campaign": r[2],
            "placement": r[3],
            "creative": r[4],
            "user_id": r[5],
            "clicked_at": r[6].isoformat()
                if r[6] else None,
            "registered_at": r[7].isoformat()
                if r[7] else None,
            "converted_at": r[8].isoformat()
                if r[8] else None,
            "revenue": float(r[9] or 0),
        }
        for r in rows
    ]