from fastapi import Depends, HTTPException, Request, APIRouter

from app.models.schemas import (
    LoginRequest,
    ClientPatchRequest,
    PostbackRequest,
    LiquidateRequest,
    AttributionClickRequest,
    AttributionBindRequest,
)
from app.core.security import require_admin
from app.services.database import SessionLocal
"""
ARES API module: clients.py

Extracted from production main.py.
Production runtime is NOT switched yet.
"""



# Route: /api/clients
async def clients(_=Depends(require_admin)):
    async with SessionLocal() as db:
        rows = (await db.execute(
            select(User.id, User.first_name, User.username, User.regime, User.stage, User.blocked, User.manual_mode, User.tags, User.last_message_at)
            .order_by(User.last_message_at.desc().nullslast())
            .limit(min(100, 200))
        )).all()
    return [{"chat_id": r[0], "first_name": r[1], "username": r[2], "regime": r[3], "stage": r[4], "blocked": r[5], "manual_mode": r[6], "tags": r[7], "last_message_at": r[8].isoformat() if r[8] else None} for r in rows]

# Route: /api/clients/{chat_id}
async def client_detail(chat_id: int, _=Depends(require_admin)):
    async with SessionLocal() as db:
        user = await db.get(User, chat_id)
        if not user:
            raise HTTPException(404, "not found")
        msgs = (await db.execute(select(Dialog.role, Dialog.content).where(Dialog.user_id == chat_id).order_by(Dialog.id.desc()).limit(100))).all()
        events = (await db.execute(select(PostbackEvent.event, PostbackEvent.amount).where(PostbackEvent.user_id == chat_id).order_by(PostbackEvent.id.desc()).limit(50))).all()
    return {"client": {"chat_id": chat_id, "regime": user.regime, "stage": user.stage, "blocked": user.blocked, "manual_mode": user.manual_mode, "tags": user.tags}, "messages": [{"role": r[0], "text": r[1]} for r in reversed(msgs)], "events": [{"event": r[0], "amount": r[1]} for r in reversed(events)]}

# Route: /api/clients/{chat_id}
async def client_patch(chat_id: int, body: ClientPatchRequest, _=Depends(require_admin)):
    async with SessionLocal() as db:
        user = await db.get(User, chat_id)
        if not user:
            raise HTTPException(404, "not found")
        if body.stage is not None:
            user.stage = body.stage
        if body.regime is not None:
            user.regime = body.regime
        if body.blocked is not None:
            user.blocked = body.blocked
        if body.manual_mode is not None:
            user.manual_mode = body.manual_mode
        if body.tags is not None:
            user.tags = body.tags
        if body.priority is not None:
            user.priority = body.priority
        await db.commit()
        await audit_log(
            "client_updated",
            user_id=chat_id,
            details=json.dumps({
                "stage": body.stage,
                "regime": body.regime,
                "blocked": body.blocked,
                "manual_mode": body.manual_mode,
                "tags": body.tags,
                "priority": body.priority,
            }, ensure_ascii=False),
        )
    return {"ok": True}