"""
ARES Security Module.
"""

from fastapi import Depends, HTTPException, Request
from datetime import datetime, timezone
import hashlib
import secrets

# Временно используем SessionLocal из main для совместимости
from app.services.database import SessionLocal
from app.models import AdminSession

def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()

async def require_admin(request: Request):
    token = request.headers.get("X-Admin-Token", "")
    if not token:
        raise HTTPException(status_code=401, detail="Missing token")
    
    token_hash = hash_token(token)
    
    async with SessionLocal() as db:
        sess = await db.get(AdminSession, token_hash)
        if not sess or sess.expires_at.replace(tzinfo=timezone.utc) < datetime.now(timezone.utc):
            if sess:
                await db.delete(sess)
                await db.commit()
            raise HTTPException(status_code=401, detail="Invalid or expired token")
    
    return token

async def get_current_admin(request: Request):
    return await require_admin(request)

def create_session_token() -> str:
    return secrets.token_urlsafe(32)
