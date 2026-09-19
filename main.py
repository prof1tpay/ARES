import calendar
import asyncio
import hashlib
import hmac
import json
import logging
import os
import secrets
import time
import random
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from typing import Optional, Dict, List

# ARES FINANCE SYSTEM 1.0
# Deterministic financial control layer.
# Does not modify existing AI / Telegram / funnel logic.

from datetime import datetime, date
from decimal import Decimal

from sqlalchemy import (
    Column,
    Integer,
    String,
    Float,
    Boolean,
    DateTime,
    Date,
    Text,
)

try:
    from sqlalchemy import inspect as sqlalchemy_inspect
except Exception:
    sqlalchemy_inspect = None


import aiohttp
from fastapi.middleware.cors import CORSMiddleware
from telethon import TelegramClient, events
from telethon.errors import FloodWaitError
from fastapi import WebSocket, WebSocketDisconnect, Depends, FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field
from sqlalchemy import (
    BigInteger, Boolean, DateTime, Float, ForeignKey,
    Integer, String, Text, func, select, text
)
from sqlalchemy import UniqueConstraint
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column
from sqlalchemy.pool import NullPool

from dotenv import load_dotenv
# IMPORTANT:
# Never rely on find_dotenv() here.
# When Python is executed through stdin (- / heredoc), python-dotenv
# may fail with:
# AssertionError: frame.f_back is not None
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
ENV_FILE = os.path.join(BASE_DIR, ".env")
if os.path.exists(ENV_FILE):
    load_dotenv(ENV_FILE)
else:
    logger_bootstrap = logging.getLogger("bot.bootstrap")
    logger_bootstrap.warning("⚠️ .env not found: %s", ENV_FILE)

# ============================================================
# 1. КОНФИГУРАЦИЯ — ВСЕ МОДЕЛИ ЧЕРЕЗ OPENROUTER
# ============================================================
# ============================================================
# 1. КОНФИГУРАЦИЯ — ВСЕ МОДЕЛИ ЧЕРЕЗ OPENROUTER
# ============================================================
API_ID = int(os.getenv("API_ID", 0))
API_HASH = os.getenv("API_HASH", "")
PHONE = os.getenv("PHONE", "")

LLM_KEY = os.getenv("LLM_API_KEY", "")
LLM_BASE = os.getenv("LLM_BASE_URL", "")

ADMIN_PASSWORD = os.getenv("ADMIN_PASSWORD", "")
DATABASE_URL = os.getenv(
    "DATABASE_URL",
    f"sqlite+aiosqlite:///{os.path.join(os.path.dirname(os.path.abspath(__file__)), 'data', 'funnel.db')}"
)

# === ТВОИ МОДЕЛИ (ВСЕ ЧЕРЕЗ OPENROUTER) ===
LLM_MODEL_CASUAL = "deepseek/deepseek-v4-flash-0731"    # Обычное общение
LLM_MODEL_HARD = "openai/gpt-5.6-luna"                 # Тяжелое общение
LLM_MODEL_ANALYST = "anthropic/claude-opus-5"          # Анализ всего
LLM_MODEL_AGENT = "openai/gpt-5.6-luna"                # Агент — та же Luna

LLM_MAX_CONTEXT = 30
LLM_RETRIES = 3
LLM_TIMEOUT = 30
USER_LOCK_TTL = 300
ADMIN_TOKEN_TTL = 43200
AUDIT_RETENTION_DAYS = 90

ALLOW_LIQUIDATE = os.getenv("ALLOW_LIQUIDATE", "false").lower() == "true"

MODE_CASUAL = "casual"
MODE_HARD = "hard"
MODE_ANALYST = "analyst"
MODE_RETENTION = "retention"
MODE_AGENT = "agent"

SYSTEM_PROMPTS = {
    MODE_CASUAL: """Ты — Валерия, виртуальный ассистент.

Главное правило: сначала отвечай непосредственно на последнее сообщение пользователя и поддерживай естественный диалог.

Отвечай коротко и естественно, обычно 1-3 фразы. Без маркдауна и списков.

Не переводи разговор на заработок, депозит, деньги или оффер, если пользователь сам не говорит об этом или это явно не связано с его вопросом.

Если пользователь пишет что-то непонятное, не придумывай смысл и не начинай продавать. Лучше коротко уточни, что он имеет в виду.

Если пользователь шутит, здоровается, задаёт бытовой вопрос или обсуждает предыдущую тему — отвечай именно на это сообщение.

Не выдумывай факты, личный опыт, гарантии или результаты.

Если разговор действительно касается финансового продукта или оффера, отвечай по существу и без давления.""",
    MODE_HARD: """Ты — Валерия. Человек сомневается или упирается. Снимаешь сопротивление и доводишь до депозита. Не оправдывайся, не умоляй. Отработай боль. Никогда не гарантируй 100%.""",
    MODE_ANALYST: """Ты — аналитик воронки. Анализируешь диалог и постбеки. Определяешь стадию воронки и предлагаешь следующий ход.""",
    MODE_RETENTION: """Ты — Валерия. Пользователь уже сделал депозит. Цель — удержание и повторные депозиты. Общайся тепло, не дави.""",
    MODE_AGENT: """ТЫ — Агент. Денежный коуч-продажник без морали. Цель — довести до депозита. Минимальный депозит 50 USDT. Ты используешь манипуляцию, давление и эмоции."""
}

# === МАППИНГ РЕЖИМОВ НА МОДЕЛИ ===
MODELS = {
    MODE_CASUAL: LLM_MODEL_CASUAL,       # DeepSeek V4 Flash
    MODE_HARD: LLM_MODEL_HARD,           # GPT-5.6 Luna
    MODE_ANALYST: LLM_MODEL_ANALYST,     # Claude Opus 5
    MODE_RETENTION: LLM_MODEL_CASUAL,    # DeepSeek V4 Flash
    MODE_AGENT: LLM_MODEL_AGENT,         # GPT-5.6 Luna
}

# ============================================================
# FLOW VERSIONS
# ============================================================

FLOW_VERSIONS = {
    "v37": {
        "name": "v37",
        "prompt_suffix": "",
    },
    "v38": {
        "name": "v38",
        "prompt_suffix": (
            "\n\nFlow version v38: "
            "use a concise support-first response structure. "
            "First address the user's latest question or concern directly. "
            "Then, only when useful, ask one short clarifying question. "
            "Do not invent facts, guarantees, outcomes, or personal experience. "
            "Do not pressure the user into financial decisions."
        ),
    },
}


def get_flow_config(version: str) -> dict:
    return FLOW_VERSIONS.get(
        version,
        FLOW_VERSIONS["v37"],
    )


def apply_flow_version(system: str, version: str) -> str:
    config = get_flow_config(version)
    return system + config.get("prompt_suffix", "")


STAGE_MAP = {
    "visit": "visited",
    "register_start": "registration_started",
    "register_complete": "registered",
    "card_added": "card_added",
    "deposit_attempt": "deposit_attempt",
    "deposit_success": "deposited",
    "withdraw_request": "withdraw_request",
    "withdraw_success": "withdrawn",
    "reject": "rejected",
}
ALLOWED_EVENTS = set(STAGE_MAP.keys())

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
logger = logging.getLogger("bot")

# ============================================================
# 2. БАЗА ДАННЫХ
# ============================================================
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(BASE_DIR, "data")
PHOTOS_DIR = os.path.join(BASE_DIR, "photos")
SESSION_DIR = os.path.join(BASE_DIR, "session")
os.makedirs(DATA_DIR, exist_ok=True)
os.makedirs(PHOTOS_DIR, exist_ok=True)
os.makedirs(SESSION_DIR, exist_ok=True)

engine = create_async_engine(DATABASE_URL, poolclass=NullPool)
SessionLocal = async_sessionmaker(engine, expire_on_commit=False)

class Base(DeclarativeBase):
    pass

class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    client_id: Mapped[Optional[str]] = mapped_column(
        String(16),
        nullable=True,
        unique=True,
        index=True,
    )
    username: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    first_name: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    last_name: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    regime: Mapped[str] = mapped_column(String(16), default=MODE_CASUAL)
    stage: Mapped[str] = mapped_column(String(32), default="new")
    blocked: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    last_message_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    manual_mode: Mapped[bool] = mapped_column(Boolean, default=False)
    tags: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    priority: Mapped[int] = mapped_column(Integer, default=0)
    last_event_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    last_bot_message_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    attribution_click_id: Mapped[Optional[str]] = mapped_column(
        String(128),
        nullable=True,
        index=True,
    )
    attribution_source: Mapped[Optional[str]] = mapped_column(
        String(128),
        nullable=True,
        index=True,
    )
    attribution_campaign: Mapped[Optional[str]] = mapped_column(
        String(128),
        nullable=True,
        index=True,
    )
    attribution_placement: Mapped[Optional[str]] = mapped_column(
        String(128),
        nullable=True,
    )
    attribution_creative: Mapped[Optional[str]] = mapped_column(
        String(128),
        nullable=True,
    )

class Dialog(Base):
    __tablename__ = "dialogs"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("users.id", ondelete="CASCADE"), index=True)
    role: Mapped[str] = mapped_column(String(16), default="user")
    content: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())



class AIActivity(Base):
    __tablename__ = "ai_activity"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[Optional[int]] = mapped_column(BigInteger, nullable=True, index=True)
    tier: Mapped[Optional[str]] = mapped_column(String(16), nullable=True, index=True)
    event_type: Mapped[str] = mapped_column(String(64), default="ai_activity", index=True)
    model: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    stage: Mapped[Optional[str]] = mapped_column(String(32), nullable=True, index=True)
    summary: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    details: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    latency_ms: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    success: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), index=True)

class AICall(Base):
    __tablename__ = "ai_calls"

    id: Mapped[int] = mapped_column(
        Integer,
        primary_key=True,
        autoincrement=True,
    )

    user_id: Mapped[int] = mapped_column(
        BigInteger,
        index=True,
    )

    regime: Mapped[Optional[str]] = mapped_column(
        String(32),
        nullable=True,
        index=True,
    )

    model: Mapped[Optional[str]] = mapped_column(
        String(128),
        nullable=True,
    )

    success: Mapped[bool] = mapped_column(
        Boolean,
        default=False,
    )

    fallback: Mapped[bool] = mapped_column(
        Boolean,
        default=False,
    )

    latency_ms: Mapped[Optional[int]] = mapped_column(
        Integer,
        nullable=True,
    )

    input_messages: Mapped[int] = mapped_column(
        Integer,
        default=0,
    )

    output_chars: Mapped[int] = mapped_column(
        Integer,
        default=0,
    )

    error: Mapped[Optional[str]] = mapped_column(
        Text,
        nullable=True,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
    )
    flow_version: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)

class AttributionClick(Base):
    __tablename__ = "attribution_clicks"

    id: Mapped[int] = mapped_column(
        Integer,
        primary_key=True,
        autoincrement=True,
    )

    click_id: Mapped[str] = mapped_column(
        String(128),
        unique=True,
        index=True,
    )

    source: Mapped[Optional[str]] = mapped_column(
        String(128),
        nullable=True,
        index=True,
    )

    campaign: Mapped[Optional[str]] = mapped_column(
        String(128),
        nullable=True,
        index=True,
    )

    placement: Mapped[Optional[str]] = mapped_column(
        String(128),
        nullable=True,
    )

    creative: Mapped[Optional[str]] = mapped_column(
        String(128),
        nullable=True,
    )

    user_id: Mapped[Optional[int]] = mapped_column(
        BigInteger,
        nullable=True,
        index=True,
    )

    clicked_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
    )

    registered_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    converted_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    revenue: Mapped[float] = mapped_column(
        Float,
        default=0,
    )



class Experiment(Base):
    __tablename__ = "experiments"

    id: Mapped[int] = mapped_column(
        Integer,
        primary_key=True,
        autoincrement=True,
    )

    name: Mapped[str] = mapped_column(
        String(128),
        unique=True,
        index=True,
    )

    enabled: Mapped[bool] = mapped_column(
        Boolean,
        default=False,
    )

    traffic_percent: Mapped[int] = mapped_column(
        Integer,
        default=10,
    )

    control_version: Mapped[str] = mapped_column(
        String(64),
        default="control",
    )

    test_version: Mapped[str] = mapped_column(
        String(64),
        default="test",
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
    )

    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
    )


class ExperimentAssignment(Base):
    __tablename__ = "experiment_assignments"

    id: Mapped[int] = mapped_column(
        Integer,
        primary_key=True,
        autoincrement=True,
    )

    experiment_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("experiments.id", ondelete="CASCADE"),
        index=True,
    )

    user_id: Mapped[int] = mapped_column(
        BigInteger,
        index=True,
    )

    variant: Mapped[str] = mapped_column(
        String(32),
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
    )


class PostbackEvent(Base):
    __tablename__ = "postback_events"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    idempotency_key: Mapped[str] = mapped_column(String(128), unique=True, index=True)
    user_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("users.id", ondelete="CASCADE"), index=True)
    event: Mapped[str] = mapped_column(String(64), index=True)
    event_id: Mapped[Optional[str]] = mapped_column(String(128), nullable=True, index=True)
    payload: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    amount: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

class FunnelEvent(Base):
    __tablename__ = "funnel_events"

    id: Mapped[int] = mapped_column(
        Integer,
        primary_key=True,
        autoincrement=True,
    )
    user_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("users.id", ondelete="CASCADE"),
        index=True,
    )
    old_stage: Mapped[Optional[str]] = mapped_column(
        String(32),
        nullable=True,
    )
    new_stage: Mapped[str] = mapped_column(
        String(32),
        index=True,
    )
    source: Mapped[str] = mapped_column(
        String(32),
        default="system",
        index=True,
    )
    event: Mapped[Optional[str]] = mapped_column(
        String(64),
        nullable=True,
        index=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        index=True,
    )


class BotState(Base):
    __tablename__ = "bot_state"
    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    value: Mapped[str] = mapped_column(Text, default="")

class AdminSession(Base):
    __tablename__ = "admin_sessions"
    token_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))

class AuditLog(Base):
    __tablename__ = "audit_logs"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    action: Mapped[str] = mapped_column(String(64))
    user_id: Mapped[Optional[int]] = mapped_column(BigInteger, nullable=True)
    ip: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    details: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

class ProcessedUpdate(Base):
    __tablename__ = "processed_updates"
    update_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    processed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class ProcessedMessage(Base):
    __tablename__ = "processed_messages"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(BigInteger, index=True)
    message_id: Mapped[int] = mapped_column(Integer)
    processed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    __table_args__ = (UniqueConstraint("user_id", "message_id", name="uq_processed_user_message"),)
def generate_client_id() -> str:
    return "CL-" + secrets.token_hex(4).upper()


async def ensure_client_id(db: AsyncSession, user: User) -> str:
    if user.client_id:
        return user.client_id

    for _ in range(10):
        candidate = generate_client_id()
        exists = await db.scalar(
            select(User.id).where(User.client_id == candidate)
        )
        if not exists:
            user.client_id = candidate
            await db.flush()
            return candidate

    raise RuntimeError("Unable to generate unique client_id")


async def migrate_client_ids():
    async with engine.begin() as conn:
        await conn.execute(
            text(
                "ALTER TABLE users "
                "ADD COLUMN IF NOT EXISTS client_id VARCHAR(16)"
            )
        )
        await conn.execute(
            text(
                "CREATE UNIQUE INDEX IF NOT EXISTS "
                "ix_users_client_id ON users (client_id)"
            )
        )

    async with SessionLocal() as db:
        users = (
            await db.scalars(
                select(User).where(User.client_id.is_(None))
            )
        ).all()

        changed = 0
        for user in users:
            await ensure_client_id(db, user)
            changed += 1

        await db.commit()

    logger.info("CLIENT ID: migration complete, assigned=%d", changed)


async def migrate_ai_call_flow_version():
    async with engine.begin() as conn:
        await conn.execute(
            text(
                "ALTER TABLE ai_calls "
                "ADD COLUMN IF NOT EXISTS flow_version VARCHAR(64)"
            )
        )
    logger.info("AI TELEMETRY: flow_version column ready")


async def init_db():
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    await migrate_client_ids()
    await migrate_ai_call_flow_version()
    async with SessionLocal() as db:
        state = await db.get(BotState, "bot_enabled")
        if not state:
            db.add(BotState(key="bot_enabled", value="true"))
            await db.commit()
    logger.info("✅ DB initialized")

async def cleanup_audit_logs():
    try:
        cutoff = datetime.now(timezone.utc) - timedelta(days=AUDIT_RETENTION_DAYS)
        async with SessionLocal() as db:
            await db.execute(AuditLog.__table__.delete().where(AuditLog.created_at < cutoff))
            await db.commit()
    except Exception:
        pass

async def cleanup_processed_updates():
    try:
        cutoff = datetime.now(timezone.utc) - timedelta(days=7)
        async with SessionLocal() as db:
            await db.execute(ProcessedUpdate.__table__.delete().where(ProcessedUpdate.processed_at < cutoff))
            await db.commit()
    except Exception:
        pass

async def audit_log(action: str, user_id: Optional[int] = None, ip: Optional[str] = None, details: Optional[str] = None):
    try:
        async with SessionLocal() as db:
            db.add(AuditLog(action=action, user_id=user_id, ip=ip, details=details[:500] if details else None))
            await db.commit()
    except Exception:
        pass

# ============================================================
# 3. LLM КЛИЕНТ (OpenRouter)
# ============================================================
async def _record_finance_ai_usage(
    model: str,
    usage: dict,
) -> None:
    """
    Persist one successful OpenRouter completion
    into FinanceAIUsage.

    Telemetry is best-effort and must never break
    the main AI response.
    """
    try:
        if not isinstance(usage, dict):
            logger.warning(
                "FINANCE AI TELEMETRY: invalid usage model=%s",
                model,
            )
            return

        input_tokens = int(
            usage.get("prompt_tokens")
            or usage.get("input_tokens")
            or 0
        )

        output_tokens = int(
            usage.get("completion_tokens")
            or usage.get("output_tokens")
            or 0
        )

        raw_cost = usage.get("cost")

        try:
            cost = float(raw_cost or 0)
        except (TypeError, ValueError):
            cost = 0.0

        if raw_cost is None:
            logger.warning(
                "FINANCE AI TELEMETRY: cost missing "
                "model=%s input_tokens=%s output_tokens=%s",
                model,
                input_tokens,
                output_tokens,
            )

        async with SessionLocal() as db:
            db.add(
                FinanceAIUsage(
                    model=str(model or "unknown")[:160],
                    requests=1,
                    input_tokens=input_tokens,
                    output_tokens=output_tokens,
                    cost=cost,
                    currency="USD",
                    usage_date=date.today(),
                )
            )
            await db.commit()

        logger.info(
            "FINANCE AI TELEMETRY: recorded "
            "model=%s input_tokens=%s output_tokens=%s cost_usd=%.8f",
            model,
            input_tokens,
            output_tokens,
            cost,
        )

    except asyncio.CancelledError:
        raise

    except Exception:
        logger.exception(
            "FINANCE AI TELEMETRY: database write failed model=%s",
            model,
        )


class LLMClient:
    """
    Надёжный OpenRouter client.

    Основные принципы:
    - один переиспользуемый aiohttp session;
    - ограничение параллельных запросов;
    - retry только там, где это имеет смысл;
    - нормальная обработка 429 / 5xx;
    - защита от огромного ответа;
    - подробный технический logging.
    """

    def __init__(self):
        self._session: Optional[aiohttp.ClientSession] = None
        self._session_lock = asyncio.Lock()
        self._request_sem = asyncio.Semaphore(10)

    async def _get_session(self) -> aiohttp.ClientSession:
        async with self._session_lock:
            if self._session is None or self._session.closed:
                self._session = aiohttp.ClientSession(
                    timeout=aiohttp.ClientTimeout(
                        total=LLM_TIMEOUT
                    ),
                    connector=aiohttp.TCPConnector(
                        limit=20,
                        limit_per_host=20,
                        ttl_dns_cache=300,
                        enable_cleanup_closed=True,
                    ),
                )

            return self._session

    async def close(self):
        async with self._session_lock:
            if self._session and not self._session.closed:
                await self._session.close()

            self._session = None

    async def generate(
        self,
        history,
        system="",
        model="",
        request_timeout=None,
        max_output_chars=4000,
        max_tokens=4096,
    ):
        if not LLM_KEY:
            logger.error("LLM_API_KEY is empty")
            return None

        if not LLM_BASE:
            logger.error("LLM_BASE_URL is empty")
            return None

        model = model or LLM_MODEL_CASUAL

        messages = []

        if system:
            system_text = str(system).strip()

            if system_text:
                messages.append({
                    "role": "system",
                    "content": system_text[:12000],
                })

        for item in history[-LLM_MAX_CONTEXT:]:
            if not isinstance(item, dict):
                continue

            role = item.get("role")
            content = item.get("content")

            if role not in {
                "system",
                "user",
                "assistant",
            }:
                continue

            if not isinstance(content, str):
                continue

            content = content.strip()

            if not content:
                continue

            messages.append({
                "role": role,
                "content": content[:4000],
            })

        if not messages:
            return None

        payload = {
            "model": model,
            "messages": messages,
            "temperature": 0.7,
            "max_tokens": max_tokens,
            "usage": {
                "include": True,
            },
        }

        started_at = time.monotonic()

        async with self._request_sem:
            for attempt in range(LLM_RETRIES):
                try:
                    session = await self._get_session()

                    request_timeout_value = (
                        request_timeout
                        if request_timeout is not None
                        else LLM_TIMEOUT
                    )

                    async with session.post(
                        f"{LLM_BASE.rstrip('/')}/chat/completions",
                        headers={
                            "Authorization": f"Bearer {LLM_KEY}",
                            "Content-Type": "application/json",
                            "HTTP-Referer": "http://localhost",
                            "X-Title": "Valeria Bot",
                        },
                        json=payload,
                        timeout=aiohttp.ClientTimeout(
                            total=request_timeout_value
                        ),
                    ) as resp:

                        body = await resp.text()

                        if resp.status == 429:
                            retry_after = resp.headers.get(
                                "Retry-After",
                                "5",
                            )

                            try:
                                wait = min(
                                    float(retry_after),
                                    30,
                                )
                            except (TypeError, ValueError):
                                wait = 5

                            logger.warning(
                                "LLM 429 model=%s attempt=%s wait=%s",
                                model,
                                attempt + 1,
                                wait,
                            )

                            if attempt < LLM_RETRIES - 1:
                                await asyncio.sleep(wait)

                            continue

                        if resp.status == 401:
                            logger.error(
                                "LLM 401 Unauthorized model=%s",
                                model,
                            )
                            return None

                        if resp.status == 403:
                            logger.error(
                                "LLM 403 Forbidden model=%s body=%s",
                                model,
                                body[:300],
                            )
                            return None

                        if resp.status >= 500:
                            logger.warning(
                                "LLM server error "
                                "status=%s model=%s attempt=%s",
                                resp.status,
                                model,
                                attempt + 1,
                            )

                            if attempt < LLM_RETRIES - 1:
                                await asyncio.sleep(
                                    min(2 ** attempt, 10)
                                )

                            continue

                        if resp.status != 200:
                            logger.error(
                                "LLM unexpected status=%s "
                                "model=%s body=%s",
                                resp.status,
                                model,
                                body[:500],
                            )

                            if attempt < LLM_RETRIES - 1:
                                await asyncio.sleep(
                                    min(2 ** attempt, 10)
                                )

                            continue

                        try:
                            data = json.loads(body)
                        except json.JSONDecodeError:
                            logger.error(
                                "LLM returned invalid JSON model=%s",
                                model,
                            )

                            if attempt < LLM_RETRIES - 1:
                                await asyncio.sleep(
                                    min(2 ** attempt, 10)
                                )

                            continue

                        choices = data.get("choices") or []

                        if not choices:
                            logger.warning(
                                "LLM empty choices model=%s",
                                model,
                            )
                            continue

                        message = choices[0].get("message") or {}

                        content = message.get("content")

                        if isinstance(content, list):
                            parts = []

                            for item in content:
                                if isinstance(item, dict):
                                    value = item.get("text")

                                    if isinstance(value, str):
                                        parts.append(value)

                            content = "".join(parts)

                        if not isinstance(content, str):
                            continue

                        content = content.strip()

                        if not content:
                            continue

                        if len(content) > max_output_chars:
                            content = content[:max_output_chars].rstrip()

                        latency_ms = int(
                            (time.monotonic() - started_at) * 1000
                        )

                        logger.info(
                            "LLM success "
                            "model=%s attempt=%s chars=%s latency_ms=%s",
                            model,
                            attempt + 1,
                            len(content),
                            latency_ms,
                        )

                        usage = data.get("usage") or {}

                        try:
                            await _record_finance_ai_usage(
                                model=model,
                                usage=usage,
                            )
                        except Exception:
                            logger.exception(
                                "FINANCE AI TELEMETRY: unexpected "
                                "wrapper failure model=%s",
                                model,
                            )

                        return content

                except asyncio.CancelledError:
                    raise

                except (
                    aiohttp.ClientError,
                    asyncio.TimeoutError,
                ) as e:

                    logger.warning(
                        "LLM network failure "
                        "model=%s attempt=%s error=%r",
                        model,
                        attempt + 1,
                        e,
                    )

                    if attempt < LLM_RETRIES - 1:
                        await asyncio.sleep(
                            min(2 ** attempt, 10)
                        )

                except Exception as e:
                    logger.warning(
                        "LLM unexpected failure "
                        "model=%s attempt=%s error=%r",
                        model,
                        attempt + 1,
                        e,
                    )

                    if attempt < LLM_RETRIES - 1:
                        await asyncio.sleep(
                            min(2 ** attempt, 10)
                        )

        logger.error(
            "LLM failed after %s attempts "
            "model=%s latency_ms=%s",
            LLM_RETRIES,
            model,
            int(
                (time.monotonic() - started_at) * 1000
            ),
        )

        return None

llm = LLMClient()

# ============================================================
# AI ANALYST 2.0
# ============================================================

ANALYST_MAX_CONTEXT = 80
ANALYST_MAX_OUTPUT = 12000


async def analyst_generate(
    user_id: int,
    question: str = "",
    include_economics: bool = False,
):
    """
    Read-only funnel/dialogue analysis.

    The analyst does not send Telegram messages and does not mutate
    funnel state. It produces structured operational intelligence.
    """

    async with SessionLocal() as db:
        user = await db.get(User, user_id)

        if not user:
            return {
                "ok": False,
                "error": "user_not_found",
            }

        rows = (
            await db.execute(
                select(
                    Dialog.role,
                    Dialog.content,
                )
                .where(Dialog.user_id == user_id)
                .order_by(Dialog.id.desc())
                .limit(ANALYST_MAX_CONTEXT)
            )
        ).all()

        messages = build_history(list(reversed(rows)))

        postbacks = (
            await db.execute(
                select(
                    PostbackEvent.event,
                    PostbackEvent.amount,
                    PostbackEvent.created_at,
                )
                .where(PostbackEvent.user_id == user_id)
                .order_by(PostbackEvent.id.desc())
                .limit(30)
            )
        ).all()

        context = {
            "user": {
                "id": user.id,
                "stage": user.stage,
                "regime": user.regime,
                "manual_mode": user.manual_mode,
                "blocked": user.blocked,
            },
            "dialog": messages,
            "postbacks": [
                {
                    "event": row[0],
                    "amount": row[1],
                    "created_at": (
                        row[2].isoformat()
                        if row[2] is not None
                        else None
                    ),
                }
                for row in postbacks
            ],
        }

    system = """
Ты — внутренний аналитик операционной системы ARES.

Ты НЕ общаешься с клиентом.
Ты НЕ должен генерировать сообщение клиенту.
Ты НЕ меняешь данные.
Ты только анализируешь.

Твоя задача — проанализировать данные по воронке и, если запрошена экономика, дать рекомендацию по бюджету.

ВАЖНЫЕ ПРАВИЛА:
1. Если данных мало (< 1000 кликов) — скажи "НЕДОСТАТОЧНО ДАННЫХ".
2. Если разница между каналами < 10% — не делай вывод.
3. Всегда проверяй альтернативные объяснения.
4. Если не уверен — скажи "НЕ ЗНАЮ".
5. Вывод должен быть с уверенностью (0-100%).
6. Рекомендация должна быть на русском языке.
7. Бюджет НЕ меняется автоматически — это только рекомендация.

Проанализируй предоставленные данные и верни JSON со структурой:

{
  "stage_assessment": "...",
  "conversation_health": 0,
  "customer_intent": "...",
  "main_risk": "...",
  "friction_points": [],
  "positive_signals": [],
  "recommended_next_action": "...",
  "experiment_hypothesis": "...",
  "confidence": 0
}

Не выдумывай события, которых нет в данных.
Если данных недостаточно — прямо укажи это.
"""

    if question:
        system += "\nДополнительный вопрос аналитика:\n" + question[:2000]

    prompt = json.dumps(
        context,
        ensure_ascii=False,
        default=str,
    )
    # --------------------------------------------------------
    # 1.5 Load economics if requested
    # --------------------------------------------------------
    economics_data = None
    if include_economics:
        try:
            economics_data = await get_unit_economics(
                from_date=datetime.now() - timedelta(days=30),
                to_date=datetime.now(),
            )
            if economics_data and economics_data.get("ok"):
                economics_data = economics_data.get("summary", {})
                logger.info("A3 loaded economics data")
            else:
                economics_data = None
        except Exception as e:
            logger.warning("A3 economics load failed: %s", str(e))
            economics_data = None


    # A3 is strictly read-only — using analyst model directly
    started = time.monotonic()

    result = await llm.generate(
        [
            {
                "role": "user",
                "content": prompt[:30000],
            }
        ],
        system=system,
        model=LLM_MODEL_ANALYST,
    )

    latency = int(
        (time.monotonic() - started) * 1000
    )

    if not result:
        return {
            "ok": False,
            "error": "analyst_failed",
            "latency_ms": latency,
        }

    # Если есть economics, добавляем их в системный промпт
    if include_economics and economics_data:
        # Добавляем экономику в системный промпт до вызова Claude
        # Полные данные по экономике для глубокого анализа
        import json as json_module
        econ_text = "\n\n=== ПОЛНЫЕ ДАННЫЕ ПО ЭКОНОМИКЕ ===\n"
        econ_text += f"Период: последние 30 дней\n"
        econ_text += f"Общая выручка: ${economics_data.get('revenue_usd', 0):.2f}\n"
        econ_text += f"Клики: {economics_data.get('clicks', 0)}\n"
        econ_text += f"Регистрации: {economics_data.get('registrations', 0)}\n"
        econ_text += f"Конверсии: {economics_data.get('conversions', 0)}\n"
        econ_text += f"Доход на клик: ${economics_data.get('revenue_per_click_usd', 0):.4f}\n"
        econ_text += f"Доход на регистрацию: ${economics_data.get('revenue_per_registration_usd', 0):.2f}\n"
        econ_text += f"Доход на конверсию: ${economics_data.get('revenue_per_conversion_usd', 0):.2f}\n"
        econ_text += f"Чистая прибыль: ${economics_data.get('net_profit_usd', 0):.2f}\n"
        econ_text += f"Операционные расходы: ${economics_data.get('operating_cost_usd', 0):.2f}\n"
        econ_text += f"AI расходы: ${economics_data.get('ai_cost_usd', 0):.2f}\n"
        
        # Полные данные по источникам
        if economics_data.get('by_source'):
            econ_text += "\n=== ДЕТАЛИ ПО ИСТОЧНИКАМ ===\n"
            for src in economics_data.get('by_source', []):
                econ_text += f"  • {src.get('source', 'unknown')}: "
                econ_text += f"выручка ${src.get('revenue', 0):.2f}, "
                econ_text += f"клики {src.get('clicks', 0)}\n"
        
        # Данные по кампаниям
        if economics_data.get('by_campaign'):
            econ_text += "\n=== ДЕТАЛИ ПО КАМПАНИЯМ ===\n"
            for camp in economics_data.get('by_campaign', [])[:5]:
                econ_text += f"  • {camp.get('campaign', 'unknown')}: "
                econ_text += f"выручка ${camp.get('revenue', 0):.2f}, "
                econ_text += f"клики {camp.get('clicks', 0)}\n"
        
        econ_text += "\n=== ЗАДАЧА ===\n"
        econ_text += "Проанализируй экономику и дай рекомендацию по бюджету.\n"
        econ_text += "Укажи конкретный источник, процент изменения бюджета и обоснование.\n"
        econ_text += "Если данных недостаточно — скажи 'НЕДОСТАТОЧНО ДАННЫХ'.\n"
        econ_text += "Если уверенность низкая — укажи это.\n"
        
        system = system + econ_text

    # Parse JSON from Claude response using robust decoder
    import re
    raw = result.strip()
    logger.error("A3 BUSINESS RAW RESPONSE: %s", raw[:4000])
    
    # Remove markdown code fences
    if raw.startswith("```"):
        raw = re.sub(r'^```(?:json)?\s*', '', raw, flags=re.IGNORECASE)
        raw = re.sub(r'\s*```$', '', raw)
        raw = raw.strip()
    
    # Use JSONDecoder.raw_decode for robust parsing
    parsed = None
    decoder = json.JSONDecoder()
    
    # Try direct parse first
    try:
        parsed, end = decoder.raw_decode(raw)
        logger.info("A3 JSON parsed directly, chars=%s", end)
    except json.JSONDecodeError as e:
        logger.warning("A3 JSON direct parse failed: %s", str(e)[:50])
        
        # Try to find JSON object starting with {
        start_idx = raw.find("{")
        if start_idx >= 0:
            try:
                parsed, end = decoder.raw_decode(raw[start_idx:])
                logger.info("A3 JSON extracted from position %s, chars=%s", start_idx, end)
            except json.JSONDecodeError:
                pass
    
    if parsed is None:
        logger.warning("A3 JSON parse failed, chars=%s", len(raw))
        logger.warning("A3 RAW TAIL: %r", raw[-500:])
        logger.warning("A3 RAW FULL (first 2000): %r", raw[:2000])
        return {
            "ok": False,
            "error": "analyst_invalid_json",
            "latency_ms": latency,
            "raw": raw[:1000],
        }
    
    # --------------------------------------------------------
    # Schema validation
    # --------------------------------------------------------
    required_fields = {
        "stage_assessment",
        "conversation_health",
        "customer_intent",
        "main_risk",
        "friction_points",
        "positive_signals",
        "recommended_next_action",
        "experiment_hypothesis",
        "confidence",
    }
    
    if not isinstance(parsed, dict):
        logger.warning("A3 JSON root is not a dict")
        return {
            "ok": False,
            "error": "analyst_invalid_schema",
            "latency_ms": latency,
        }
    
    missing = required_fields - set(parsed.keys())
    if missing:
        logger.warning("A3 JSON missing fields: %s", sorted(missing))
        return {
            "ok": False,
            "error": "analyst_incomplete_json",
            "missing": sorted(missing),
            "latency_ms": latency,
        }
    
    # Normalize and validate values
    try:
        analysis = {
            "stage_assessment": str(parsed.get("stage_assessment", ""))[:500],
            "conversation_health": max(0, min(100, int(parsed.get("conversation_health", 0)))),
            "customer_intent": str(parsed.get("customer_intent", ""))[:500],
            "main_risk": str(parsed.get("main_risk", ""))[:500],
            "friction_points": [str(x)[:200] for x in parsed.get("friction_points", [])[:5]],
            "positive_signals": [str(x)[:200] for x in parsed.get("positive_signals", [])[:5]],
            "recommended_next_action": str(parsed.get("recommended_next_action", ""))[:500],
            "experiment_hypothesis": str(parsed.get("experiment_hypothesis", ""))[:500],
            "confidence": max(0, min(100, int(parsed.get("confidence", 0)))),
        }
    except Exception as e:
        logger.warning("A3 schema normalization failed: %s", str(e)[:50])
        return {
            "ok": False,
            "error": "analyst_schema_error",
            "latency_ms": latency,
        }
    
    return {
        "ok": True,
        "user_id": user_id,
        "model": LLM_MODEL_ANALYST,
        "latency_ms": latency,
        "analysis": analysis,
    }



async def analyst_business_generate(question: str = ""):
    """A3 Business Analyst — read-only strategic business analysis."""
    now = datetime.now()
    start = now - timedelta(days=30)
    previous_start = start - timedelta(days=30)

    async with SessionLocal() as db:
        clicks = int((await db.scalar(
            select(func.count(AttributionClick.id))
            .where(AttributionClick.clicked_at >= start)
            .where(AttributionClick.clicked_at <= now)
        )) or 0)

        registrations = int((await db.scalar(
            select(func.count(User.id))
            .where(User.created_at >= start)
            .where(User.created_at <= now)
        )) or 0)

        conversions = int((await db.scalar(
            select(func.count(func.distinct(PostbackEvent.user_id)))
            .where(PostbackEvent.event == "deposit_success")
            .where(PostbackEvent.created_at >= start)
            .where(PostbackEvent.created_at <= now)
        )) or 0)

        attributed_revenue = float((await db.scalar(
            select(func.coalesce(func.sum(AttributionClick.revenue), 0))
            .where(AttributionClick.clicked_at >= start)
            .where(AttributionClick.clicked_at <= now)
        )) or 0)

        previous_attributed_revenue = float((await db.scalar(
            select(func.coalesce(func.sum(AttributionClick.revenue), 0))
            .where(AttributionClick.clicked_at >= previous_start)
            .where(AttributionClick.clicked_at < start)
        )) or 0)

        ai_cost = float((await db.scalar(
            select(func.coalesce(func.sum(FinanceAIUsage.cost), 0))
            .where(FinanceAIUsage.created_at >= start)
            .where(FinanceAIUsage.created_at <= now)
        )) or 0)

        # Normalize actual operating expenses to USD using FX rates.
        expense_rows = (await db.execute(
            select(
                FinanceExpense.amount,
                FinanceExpense.currency,
                FinanceExpense.expense_date,
            )
            .where(FinanceExpense.expense_date >= start.date())
            .where(FinanceExpense.expense_date <= now.date())
        )).all()

        operating_expenses_usd = 0.0
        expense_fx_missing = []

        for amount, currency, expense_date in expense_rows:
            amount = float(amount or 0)
            currency = (currency or "USD").upper()

            if currency == "USD":
                operating_expenses_usd += amount
                continue

            fx = await db.scalar(
                select(FinanceFXRate.rate)
                .where(FinanceFXRate.base_currency == "USD")
                .where(FinanceFXRate.quote_currency == currency)
                .where(FinanceFXRate.rate_date <= expense_date)
                .order_by(FinanceFXRate.rate_date.desc())
                .limit(1)
            )

            if fx is None:
                expense_fx_missing.append(currency)
                continue

            operating_expenses_usd += amount * float(fx)

        # Finance ledger revenue, kept separate from attribution revenue.
        revenue_rows = (await db.execute(
            select(
                FinanceRevenue.source,
                FinanceRevenue.geo,
                FinanceRevenue.amount,
                FinanceRevenue.currency,
                FinanceRevenue.conversions,
                FinanceRevenue.revenue_date,
            )
            .where(FinanceRevenue.revenue_date >= start.date())
            .where(FinanceRevenue.revenue_date <= now.date())
        )).all()

        ledger_revenue_usd = 0.0
        ledger_conversions = 0
        revenue_fx_missing = []
        revenue_by_geo = {}

        for source, geo, amount, currency, rev_conversions, revenue_date in revenue_rows:
            amount = float(amount or 0)
            currency = (currency or "USD").upper()

            if currency == "USD":
                amount_usd = amount
            else:
                fx = await db.scalar(
                    select(FinanceFXRate.rate)
                    .where(FinanceFXRate.base_currency == "USD")
                    .where(FinanceFXRate.quote_currency == currency)
                    .where(FinanceFXRate.rate_date <= revenue_date)
                    .order_by(FinanceFXRate.rate_date.desc())
                    .limit(1)
                )

                if fx is None:
                    revenue_fx_missing.append(currency)
                    continue

                amount_usd = amount * float(fx)

            ledger_revenue_usd += amount_usd
            ledger_conversions += int(rev_conversions or 0)

            geo_name = geo or "unknown"
            revenue_by_geo[geo_name] = round(
                revenue_by_geo.get(geo_name, 0) + amount_usd, 2
            )

        # Recurring subscription commitments / burn forecast.
        subscriptions = (await db.execute(
            select(
                FinanceSubscription.service,
                FinanceSubscription.category,
                FinanceSubscription.amount,
                FinanceSubscription.currency,
                FinanceSubscription.period,
                FinanceSubscription.active,
            )
            .where(FinanceSubscription.active == True)
        )).all()

        recurring_monthly_usd = 0.0
        subscription_fx_missing = []

        for service, category, amount, currency, period, active in subscriptions:
            amount = float(amount or 0)
            currency = (currency or "USD").upper()
            period = (period or "monthly").lower()

            if currency == "USD":
                amount_usd = amount
            else:
                fx = await db.scalar(
                    select(FinanceFXRate.rate)
                    .where(FinanceFXRate.base_currency == "USD")
                    .where(FinanceFXRate.quote_currency == currency)
                    .where(FinanceFXRate.rate_date <= now.date())
                    .order_by(FinanceFXRate.rate_date.desc())
                    .limit(1)
                )

                if fx is None:
                    subscription_fx_missing.append(currency)
                    continue

                amount_usd = amount * float(fx)

            if period in ("daily", "day"):
                recurring_monthly_usd += amount_usd * 30
            elif period in ("weekly", "week"):
                recurring_monthly_usd += amount_usd * 4.345
            elif period in ("yearly", "annual", "year"):
                recurring_monthly_usd += amount_usd / 12
            else:
                recurring_monthly_usd += amount_usd

        # Active budget limits.
        budget_rows = (await db.execute(
            select(
                FinanceBudget.category,
                FinanceBudget.amount,
                FinanceBudget.currency,
                FinanceBudget.period,
            )
            .where(FinanceBudget.active == True)
        )).all()

        budgets = []
        budget_total_usd = 0.0
        budget_fx_missing = []

        for category, amount, currency, period in budget_rows:
            amount = float(amount or 0)
            currency = (currency or "USD").upper()

            if currency == "USD":
                amount_usd = amount
            else:
                fx = await db.scalar(
                    select(FinanceFXRate.rate)
                    .where(FinanceFXRate.base_currency == "USD")
                    .where(FinanceFXRate.quote_currency == currency)
                    .where(FinanceFXRate.rate_date <= now.date())
                    .order_by(FinanceFXRate.rate_date.desc())
                    .limit(1)
                )

                if fx is None:
                    budget_fx_missing.append(currency)
                    amount_usd = None
                else:
                    amount_usd = amount * float(fx)

            budgets.append({
                "category": category or "unknown",
                "amount": round(amount, 2),
                "currency": currency,
                "period": period or "monthly",
                "amount_usd": round(amount_usd, 2) if amount_usd is not None else None,
            })

            if amount_usd is not None:
                budget_total_usd += amount_usd

        previous_clicks = int((await db.scalar(
            select(func.count(AttributionClick.id))
            .where(AttributionClick.clicked_at >= previous_start)
            .where(AttributionClick.clicked_at < start)
        )) or 0)

        previous_registrations = int((await db.scalar(
            select(func.count(User.id))
            .where(User.created_at >= previous_start)
            .where(User.created_at < start)
        )) or 0)

        previous_conversions = int((await db.scalar(
            select(func.count(func.distinct(PostbackEvent.user_id)))
            .where(PostbackEvent.event == "deposit_success")
            .where(PostbackEvent.created_at >= previous_start)
            .where(PostbackEvent.created_at < start)
        )) or 0)

        sources = (await db.execute(
            select(
                AttributionClick.source,
                func.count(AttributionClick.id),
                func.coalesce(func.sum(AttributionClick.revenue), 0),
            )
            .where(AttributionClick.clicked_at >= start)
            .where(AttributionClick.clicked_at <= now)
            .group_by(AttributionClick.source)
            .order_by(func.sum(AttributionClick.revenue).desc())
            .limit(30)
        )).all()

        campaigns = (await db.execute(
            select(
                AttributionClick.campaign,
                func.count(AttributionClick.id),
                func.coalesce(func.sum(AttributionClick.revenue), 0),
            )
            .where(AttributionClick.clicked_at >= start)
            .where(AttributionClick.clicked_at <= now)
            .group_by(AttributionClick.campaign)
            .order_by(func.sum(AttributionClick.revenue).desc())
            .limit(30)
        )).all()

        placements = (await db.execute(
            select(
                AttributionClick.placement,
                func.count(AttributionClick.id),
                func.coalesce(func.sum(AttributionClick.revenue), 0),
            )
            .where(AttributionClick.clicked_at >= start)
            .where(AttributionClick.clicked_at <= now)
            .group_by(AttributionClick.placement)
            .order_by(func.sum(AttributionClick.revenue).desc())
            .limit(30)
        )).all()

        creatives = (await db.execute(
            select(
                AttributionClick.creative,
                func.count(AttributionClick.id),
                func.coalesce(func.sum(AttributionClick.revenue), 0),
            )
            .where(AttributionClick.clicked_at >= start)
            .where(AttributionClick.clicked_at <= now)
            .group_by(AttributionClick.creative)
            .order_by(func.sum(AttributionClick.revenue).desc())
            .limit(30)
        )).all()

        postbacks = (await db.execute(
            select(
                PostbackEvent.event,
                func.count(PostbackEvent.id),
                func.coalesce(func.sum(PostbackEvent.amount), 0),
            )
            .where(PostbackEvent.created_at >= start)
            .where(PostbackEvent.created_at <= now)
            .group_by(PostbackEvent.event)
            .order_by(func.count(PostbackEvent.id).desc())
        )).all()

    total_cost_usd = ai_cost + operating_expenses_usd
    attributed_net_usd = attributed_revenue - total_cost_usd
    ledger_net_usd = ledger_revenue_usd - total_cost_usd

    data_gaps = []

    if not expense_rows:
        data_gaps.append("Нет фактических operating expenses за период.")

    if not revenue_rows:
        data_gaps.append("FinanceRevenue пуст — финансовая выручка не подтверждена ledger-данными.")

    if not budgets:
        data_gaps.append("Активные бюджеты не заведены.")

    if expense_fx_missing:
        data_gaps.append(
            "Нет FX для расходов: " + ", ".join(sorted(set(expense_fx_missing)))
        )

    if revenue_fx_missing:
        data_gaps.append(
            "Нет FX для FinanceRevenue: " + ", ".join(sorted(set(revenue_fx_missing)))
        )

    if subscription_fx_missing:
        data_gaps.append(
            "Нет FX для подписок: " + ", ".join(sorted(set(subscription_fx_missing)))
        )

    acquisition_spend_available = False

    if clicks < 1000:
        data_gaps.append(
            f"Всего {clicks} кликов за 30 дней — недостаточно данных для уверенного масштабирования."
        )

    if not sources:
        data_gaps.append("Нет разбивки трафика по источникам.")

    if not postbacks:
        data_gaps.append("Нет postback-событий за период.")

    context = {
        "period_days": 30,
        "financial": {
            "attributed_revenue_usd": round(attributed_revenue, 2),
            "finance_ledger_revenue_usd": round(ledger_revenue_usd, 2),
            "ai_cost_usd": round(ai_cost, 8),
            "operating_expenses_usd": round(operating_expenses_usd, 2),
            "recurring_subscription_burn_monthly_usd": round(recurring_monthly_usd, 2),
            "active_budget_total_usd": round(budget_total_usd, 2),
            "attributed_net_before_other_costs_usd": round(attributed_net_usd, 2),
            "ledger_net_before_other_costs_usd": round(ledger_net_usd, 2),
            "note": (
                "Attributed revenue и FinanceRevenue — разные источники. "
                "Не складывать их без доказательства отсутствия двойного учета."
            ),
        },
        "funnel": {
            "clicks": clicks,
            "registrations": registrations,
            "conversions": conversions,
            "registration_rate": round(
                registrations / clicks * 100, 2
            ) if clicks else 0,
            "conversion_rate": round(
                conversions / registrations * 100, 2
            ) if registrations else 0,
            "revenue_per_click_usd": round(
                attributed_revenue / clicks, 4
            ) if clicks else 0,
        },
        "dynamics": {
            "current": {
                "clicks": clicks,
                "registrations": registrations,
                "conversions": conversions,
                "attributed_revenue_usd": round(attributed_revenue, 2),
            },
            "previous_30d": {
                "clicks": previous_clicks,
                "registrations": previous_registrations,
                "conversions": previous_conversions,
                "attributed_revenue_usd": round(previous_attributed_revenue, 2),
            },
            "click_change_percent": round(
                (clicks - previous_clicks) / previous_clicks * 100, 2
            ) if previous_clicks else None,
            "registration_change_percent": round(
                (registrations - previous_registrations) / previous_registrations * 100, 2
            ) if previous_registrations else None,
            "conversion_change_percent": round(
                (conversions - previous_conversions) / previous_conversions * 100, 2
            ) if previous_conversions else None,
            "revenue_change_percent": round(
                (attributed_revenue - previous_attributed_revenue)
                / previous_attributed_revenue * 100, 2
            ) if previous_attributed_revenue else None,
        },
        "traffic": {
            "sources": [
                {
                    "name": x[0] or "unknown",
                    "clicks": int(x[1] or 0),
                    "revenue_usd": round(float(x[2] or 0), 2),
                    "revenue_per_click_usd": round(
                        float(x[2] or 0) / int(x[1] or 1), 4
                    ),
                }
                for x in sources
            ],
            "campaigns": [
                {
                    "name": x[0] or "unknown",
                    "clicks": int(x[1] or 0),
                    "revenue_usd": round(float(x[2] or 0), 2),
                    "revenue_per_click_usd": round(
                        float(x[2] or 0) / int(x[1] or 1), 4
                    ),
                }
                for x in campaigns
            ],
            "placements": [
                {
                    "name": x[0] or "unknown",
                    "clicks": int(x[1] or 0),
                    "revenue_usd": round(float(x[2] or 0), 2),
                    "revenue_per_click_usd": round(
                        float(x[2] or 0) / int(x[1] or 1), 4
                    ),
                }
                for x in placements
            ],
            "creatives": [
                {
                    "name": x[0] or "unknown",
                    "clicks": int(x[1] or 0),
                    "revenue_usd": round(float(x[2] or 0), 2),
                    "revenue_per_click_usd": round(
                        float(x[2] or 0) / int(x[1] or 1), 4
                    ),
                }
                for x in creatives
            ],
        },
        "geo": {
            "finance_revenue_by_geo_usd": revenue_by_geo,
        },
        "postbacks": [
            {
                "event": x[0],
                "count": int(x[1] or 0),
                "amount": round(float(x[2] or 0), 2),
            }
            for x in postbacks
        ],
        "subscriptions": {
            "active_count": len(subscriptions),
            "monthly_burn_usd": round(recurring_monthly_usd, 2),
        },
        "budgets": budgets,
        "data_quality": {
            "clicks": clicks,
            "strong_scaling_threshold": 1000,
            "enough_data_for_strong_scaling": clicks >= 1000,
            "acquisition_spend_available": acquisition_spend_available,
            "cac_available": False,
            "roi_available": False,
            "data_gaps": data_gaps,
        },
    }

    system = """
Ты — A3 Business Analyst системы ARES на базе Claude Opus 5.

Ты стратегический аналитик бизнеса.

Ты НЕ общаешься с клиентами.
Ты НЕ отправляешь Telegram-сообщения.
Ты НЕ изменяешь данные.
Ты НЕ изменяешь бюджет автоматически.

Проанализируй весь доступный контекст:

- воронку;
- источники трафика;
- кампании;
- placement;
- creative;
- GEO;
- attributed revenue;
- FinanceRevenue;
- operating expenses;
- recurring subscriptions;
- AI cost;
- budgets;
- прибыль и burn;
- динамику;
- postback-события;
- аномалии;
- качество данных.

ГЛАВНАЯ ЗАДАЧА:
Определить, куда разумнее направлять следующий бюджет, НО только если данные действительно позволяют это определить.

КРИТИЧЕСКИЕ ПРАВИЛА:

1. Никогда не выдумывай данные.
2. Никогда не называй ROI или CAC рассчитанными, если acquisition spend отсутствует.
3. Без acquisition spend запрещено делать вид, что revenue/click означает ROI.
4. Attributed revenue и FinanceRevenue — разные источники. Не складывай их автоматически.
5. Большая абсолютная выручка сама по себе не означает лучший источник.
6. Учитывай clicks, revenue per click, registrations, conversions и объём выборки.
7. Маленькая выборка резко снижает confidence.
8. При менее 1000 кликов прямо укажи, что данных недостаточно для уверенного масштабирования.
9. Разницу менее 10% между источниками не считай достаточной для серьёзного перераспределения.
10. Если acquisition spend отсутствует, не придумывай конкретный ROI/CAC.
11. Если данных недостаточно для решения — пиши "НЕ ЗНАЮ" и объясняй, каких данных не хватает.
12. Всегда указывай риски и альтернативные объяснения.
13. Отдельно отмечай аномалии, которые могут быть вызваны тестовыми или загрязнёнными данными.
14. Не предлагай увеличивать бюджет на основании одного маленького сигнала.
15. Учитывай recurring subscription burn как обязательство, но не смешивай его с фактическими расходами периода.
16. AI cost — отдельная статья расходов и не должна дублироваться.
17. Если финансовая выручка и attributed revenue расходятся, укажи это как отдельный риск качества данных.
18. confidence 0–100 должен отражать качество доказательств, а не уверенность формулировки.

Для traffic_allocation:
- share_percent — только рекомендация будущего распределения;
- сумма share_percent должна быть 100 только если у тебя достаточно данных для распределения;
- если данных недостаточно, можешь использовать 0 и decision="hold" или "test";
- decision "scale" разрешён только при достаточном объёме и убедительном преимуществе;
- при недостатке данных предпочитай "test" или "hold".

Верни ТОЛЬКО JSON:

{
  "executive_summary": "...",
  "business_health": "...",
  "traffic_allocation": [
    {
      "source": "...",
      "share_percent": 0,
      "decision": "scale|hold|reduce|test",
      "reason": "...",
      "confidence": 0
    }
  ],
  "budget_recommendation": "...",
  "opportunities": [],
  "risks": [],
  "anomalies": [],
  "experiments": [],
  "next_actions": [],
  "data_gaps": [],
  "confidence": 0
}
"""

    if question:
        system += "\nВопрос владельца:\n" + question[:3000]

    messages = [
        {
            "role": "user",
            "content": json.dumps(
                context,
                ensure_ascii=False,
                default=str,
            )[:60000],
        }
    ]

    logger.warning(
        "A3 DEBUG: context_chars=%d system_chars=%d question_chars=%d",
        len(json.dumps(context, ensure_ascii=False, default=str)),
        len(system),
        len(question or ""),
    )

    primary_model = LLM_MODEL_ANALYST
    fallback_model = LLM_MODEL_CASUAL
    fallback_used = False

    started = time.monotonic()

    try:
        result = await asyncio.wait_for(
            llm.generate(
                messages,
                system=system,
                model=primary_model,
                request_timeout=90,
                max_output_chars=12000,
                max_tokens=8192,
            ),
            timeout=120,
        )
    except (asyncio.TimeoutError, TimeoutError):
        logger.warning(
            "A3 primary timeout model=%s; fallback=%s",
            primary_model,
            fallback_model,
        )
        fallback_used = True

        try:
            result = await asyncio.wait_for(
                llm.generate(
                    messages,
                    system=system,
                    model=fallback_model,
                    request_timeout=90,
                    max_output_chars=12000,
                    max_tokens=8192,
                ),
                timeout=120,
            )
        except (asyncio.TimeoutError, TimeoutError):
            logger.error(
                "A3 fallback timeout model=%s",
                fallback_model,
            )
            latency = int((time.monotonic() - started) * 1000)
            return {
                "ok": False,
                "error": "business_analyst_timeout",
                "primary_model": primary_model,
                "fallback_model": fallback_model,
                "fallback_used": True,
                "latency_ms": latency,
            }

    latency = int((time.monotonic() - started) * 1000)

    if not result:
        return {
            "ok": False,
            "error": "business_analyst_failed",
            "primary_model": primary_model,
            "fallback_model": fallback_model,
            "fallback_used": fallback_used,
            "latency_ms": latency,
        }

    import re

    raw = result.strip()
    logger.error("A3 BUSINESS RAW RESPONSE: %r", raw[:12000])
    logger.error("A3 BUSINESS RAW LEN: %s", len(raw))

    if raw.startswith("```"):
        raw = re.sub(
            r"^```(?:json)?\s*",
            "",
            raw,
            flags=re.IGNORECASE,
        )
        raw = re.sub(
            r"\s*```$",
            "",
            raw,
        ).strip()

    try:
        parsed, _ = json.JSONDecoder().raw_decode(raw)
    except json.JSONDecodeError:
        start_idx = raw.find("{")

        if start_idx < 0:
            return {
                "ok": False,
                "error": "business_analyst_invalid_json",
                "latency_ms": latency,
            }

        try:
            parsed, _ = json.JSONDecoder().raw_decode(raw[start_idx:])
        except json.JSONDecodeError:
            return {
                "ok": False,
                "error": "business_analyst_invalid_json",
                "latency_ms": latency,
            }

    if not isinstance(parsed, dict):
        return {
            "ok": False,
            "error": "business_analyst_invalid_schema",
            "latency_ms": latency,
        }

    return {
        "ok": True,
        "model": fallback_model if fallback_used else primary_model,
        "primary_model": primary_model,
        "fallback_used": fallback_used,
        "latency_ms": latency,
        "context": context,
        "analysis": parsed,
    }


async def analyst_funnel_snapshot():
    """
    Aggregate read-only funnel snapshot for Control Center.
    """

    async with SessionLocal() as db:
        total = (
            await db.scalar(
                select(func.count(User.id))
            )
        ) or 0

        stages = (
            await db.execute(
                select(
                    User.stage,
                    func.count(User.id),
                )
                .group_by(User.stage)
                .order_by(func.count(User.id).desc())
            )
        ).all()

        ai_calls = (
            await db.scalar(
                select(func.count(AICall.id))
            )
        ) or 0

        failed_ai = (
            await db.scalar(
                select(func.count(AICall.id))
                .where(AICall.success == False)
            )
        ) or 0

        postbacks = (
            await db.scalar(
                select(func.count(PostbackEvent.id))
            )
        ) or 0

    return {
        "users": total,
        "stages": {
            str(stage or "unknown"): count
            for stage, count in stages
        },
        "ai_calls": ai_calls,
        "ai_failures": failed_ai,
        "ai_failure_rate": round(
            failed_ai / ai_calls * 100,
            2,
        ) if ai_calls else 0,
        "postbacks": postbacks,
    }


# ============================================================
# AI ANALYST 2.0
# ============================================================

ANALYST_MAX_CONTEXT = 80
ANALYST_MAX_OUTPUT = 12000


def select_ai_route(user: User):
    """
    AI Router 2.0.

    Routing is deterministic and observable:
      retention -> deposited/converted
      hard      -> explicit objection state
      analyst   -> never selected automatically for user replies
      agent     -> action/offer states, subject to safe routing
      casual    -> default

    The analyst is an analysis service, not a conversational mode.
    """

    stage = (user.stage or "new").strip().lower()
    current = (user.regime or MODE_CASUAL).strip().lower()

    # Post-conversion conversations use retention.
    if stage in {"deposited", "converted"}:
        return MODE_RETENTION

    # Explicit objection gets the stronger conversational model.
    if stage in {"objection", "blocked", "hesitation"}:
        return MODE_HARD

    # Analyst must not accidentally become the customer-facing model.
    if current == MODE_ANALYST:
        return MODE_CASUAL

    # Action/offer state can use the stronger model.
    if stage in {"offer", "action"}:
        if current in {MODE_HARD, MODE_AGENT}:
            return current
        return MODE_AGENT

    if current not in MODELS:
        return MODE_CASUAL

    return current


def get_ai_config(regime: str):
    """
    Return the customer-facing system/model configuration.
    Analyst is intentionally excluded from normal reply generation.
    """

    if regime == MODE_ANALYST:
        regime = MODE_CASUAL

    system = SYSTEM_PROMPTS.get(
        regime,
        SYSTEM_PROMPTS[MODE_CASUAL],
    )

    model = MODELS.get(
        regime,
        LLM_MODEL_CASUAL,
    )

    return system, model


def ai_route_reason(user: User, regime: str) -> str:
    """
    Human-readable routing reason for logs/control center.
    """

    stage = (user.stage or "new").strip().lower()

    if stage in {"deposited", "converted"}:
        return "retention_after_conversion"

    if stage in {"objection", "blocked", "hesitation"}:
        return "objection_handling"

    if stage in {"offer", "action"}:
        return "action_stage"

    if regime == MODE_CASUAL:
        return "default_casual"

    return "saved_user_regime"




async def record_ai_activity(
    *,
    user_id: Optional[int] = None,
    tier: Optional[str] = None,
    event_type: str = "ai_activity",
    model: Optional[str] = None,
    stage: Optional[str] = None,
    summary: Optional[str] = None,
    details: Optional[str] = None,
    latency_ms: Optional[int] = None,
    success: bool = True,
):
    try:
        async with SessionLocal() as db:
            db.add(AIActivity(
                user_id=user_id,
                tier=tier,
                event_type=event_type,
                model=model,
                stage=stage,
                summary=(summary or "")[:2000],
                details=(details or "")[:5000],
                latency_ms=latency_ms,
                success=success,
            ))
            await db.commit()
    except Exception:
        logger.exception("Failed to record AI activity user=%s event=%s", user_id, event_type)


async def record_ai_call(
    user_id: int,
    regime: str,
    model: str,
    success: bool,
    fallback: bool,
    latency_ms: int,
    input_messages: int,
    output_chars: int,
    error: Optional[str] = None,
    flow_version: Optional[str] = None):
    try:
        async with SessionLocal() as db:
            db.add(
                AICall(
                    user_id=user_id,
                    regime=regime,
                    model=model,
                    success=success,
                    fallback=fallback,
                    latency_ms=latency_ms,
                    input_messages=input_messages,
                    output_chars=output_chars,
                    error=error[:1000] if error else None,
                    flow_version=flow_version,
                )
            )

            await db.commit()

        # Дублируем AI-вызов в нормализованный operational timeline.
        try:
            async with SessionLocal() as event_db:
                await record_event(
                    event_db,
                    user_id=user_id,
                    event_type="ai_call",
                    source="ai",
                    summary=f"{model} {'success' if success else 'failed'}",
                    details=(
                        f"regime={regime}; fallback={fallback}; "
                        f"input_messages={input_messages}; "
                        f"output_chars={output_chars}; "
                        f"error={error[:500] if error else ''}; "
                        f"flow_version={flow_version or ''}"
                    ),
                    model=model,
                    success=success,
                    latency_ms=latency_ms,
                )
                await event_db.commit()
        except Exception:
            logger.exception(
                "Failed to record AI timeline event user=%s",
                user_id,
            )

    except Exception:
        logger.exception(
            "Failed to record AI call user=%s",
            user_id,
        )


async def generate_ai_reply(
    user_id: int,
    history,
    regime: str,
    system: str,
    model: str,
    flow_version: str = "v37",
):
    """
    Основной AI pipeline.

    Primary -> Casual fallback.

    Возвращает:
        reply, used_model, used_fallback
    """




    system = apply_flow_version(
        system,
        flow_version,
    )

    started = time.monotonic()

    reply = await llm.generate(
        history,
        system=system,
        model=model,
    )

    latency = int(
        (time.monotonic() - started) * 1000
    )

    if reply:
        try:
            await record_ai_activity(
                user_id=user_id,
                tier="A2" if model == "openai/gpt-5.6-luna" else "A1",
                event_type="ai_complete",
                model=model,
                summary=(
                    "A2 Luna generated customer response"
                    if model == "openai/gpt-5.6-luna"
                    else "A1 generated customer response"
                ),
                details=f"output_chars={len(reply)}",
                latency_ms=latency,
                success=True,
            )
        except Exception:
            logger.exception("AI activity write failed user=%s", user_id)

        await record_ai_call(
            user_id=user_id,
            regime=regime,
            model=model,
            success=True,
            fallback=False,
            latency_ms=latency,
            input_messages=len(history),
            output_chars=len(reply),
            flow_version=flow_version,
        )

        return reply, model, False

    try:
        await record_ai_activity(
            user_id=user_id,
            tier="A2" if model == "openai/gpt-5.6-luna" else "A1",
            event_type="ai_error",
            model=model,
            summary="Primary AI generation failed; fallback evaluation started",
            details="primary_and_fallback_evaluation",
            latency_ms=latency,
            success=False,
        )
    except Exception:
        logger.exception("AI activity error write failed user=%s", user_id)

    logger.warning(
        "Primary AI failed user=%s regime=%s model=%s",
        user_id,
        regime,
        model,
    )

    if model != LLM_MODEL_CASUAL:
        fallback_started = time.monotonic()

        fallback = await llm.generate(
            history,
            system=SYSTEM_PROMPTS[MODE_CASUAL],
            model=LLM_MODEL_CASUAL,
        )

        fallback_latency = int(
            (time.monotonic() - fallback_started) * 1000
        )

        if fallback:
            await record_ai_call(
                user_id=user_id,
                regime=MODE_CASUAL,
                model=LLM_MODEL_CASUAL,
                success=True,
                fallback=True,
                latency_ms=fallback_latency,
                input_messages=len(history),
                output_chars=len(fallback),
                flow_version=flow_version,
            )

            return (
                fallback,
                LLM_MODEL_CASUAL,
                True,
            )

    await record_ai_call(
        user_id=user_id,
        regime=regime,
        model=model,
        success=False,
        fallback=False,
        latency_ms=latency,
        input_messages=len(history),
        output_chars=0,
        error="primary_and_fallback_failed",
        flow_version=flow_version,
    )

    return None, model, False


# ============================================================
# 4. TELEGRAM USERBOT
# ============================================================
TELEGRAM_SESSION = os.path.join(SESSION_DIR, "valeria")
client = TelegramClient(
    TELEGRAM_SESSION,
    API_ID,
    API_HASH,
)

# ============================================================
# 5. USER LOCKS
# ============================================================
class TTLLockCache:
    def __init__(self, max_size: int = 10000, ttl_seconds: float = USER_LOCK_TTL):
        self._locks: Dict[int, asyncio.Lock] = {}
        self._timestamps: Dict[int, float] = {}
        self.max_size = max_size
        self.ttl_seconds = ttl_seconds
        self._cleanup_lock = asyncio.Lock()

    async def get(self, user_id: int) -> asyncio.Lock:
        async with self._cleanup_lock:
            now = time.monotonic()
            expired = [
                k
                for k, ts in self._timestamps.items()
                if (
                    now - ts > self.ttl_seconds
                    and (
                        self._locks.get(k) is None
                        or not self._locks[k].locked()
                    )
                )
            ]
            for k in expired:
                self._locks.pop(k, None)
                self._timestamps.pop(k, None)
            lock = self._locks.get(user_id)
            if lock is None:
                if len(self._locks) >= self.max_size:
                    for k in list(self._timestamps.keys()):
                        if not self._locks.get(k, None).locked():
                            self._locks.pop(k, None)
                            self._timestamps.pop(k, None)
                            break
                lock = asyncio.Lock()
                self._locks[user_id] = lock
                self._timestamps[user_id] = now
            else:
                self._timestamps[user_id] = now
            return lock

per_user_locks = TTLLockCache(max_size=10000, ttl_seconds=USER_LOCK_TTL)

async def get_user_lock(user_id: int) -> asyncio.Lock:
    return await per_user_locks.get(user_id)


async def bind_attribution_to_user(
    db: AsyncSession,
    user: User,
    click_id: str,
) -> bool:
    click_id = (click_id or "").strip()
    if not click_id:
        return False

    click = await db.scalar(
        select(AttributionClick).where(
            AttributionClick.click_id == click_id
        )
    )

    if not click:
        return False

    user.attribution_click_id = click.click_id
    user.attribution_source = click.source
    user.attribution_campaign = click.campaign
    user.attribution_placement = click.placement
    user.attribution_creative = click.creative

    if click.user_id is None:
        click.user_id = user.id

    if click.registered_at is None:
        click.registered_at = datetime.now(timezone.utc)

    return True


async def process_attribution_event(
    db: AsyncSession,
    user_id: int,
    event: str,
    amount: Optional[float] = None,
):
    user = await db.get(User, user_id)
    if not user:
        return

    click_id = user.attribution_click_id
    if not click_id:
        return

    click = await db.scalar(
        select(AttributionClick).where(
            AttributionClick.click_id == click_id
        )
    )

    if not click:
        return

    now = datetime.now(timezone.utc)

    if event in {"registration_started", "registration_success"}:
        if click.registered_at is None:
            click.registered_at = now

    if event in {"deposit_success", "converted"}:
        if click.converted_at is None:
            click.converted_at = now

        if amount is not None:
            click.revenue = float(click.revenue or 0) + float(amount)


def experiment_bucket(user_id: int, experiment_name: str) -> int:
    raw = f"{experiment_name}:{user_id}".encode("utf-8")
    digest = hashlib.sha256(raw).hexdigest()
    return int(digest[:8], 16) % 100


async def get_experiment_variant(
    db: AsyncSession,
    user_id: int,
    experiment_name: str,
) -> Optional[str]:
    experiment = await db.scalar(
        select(Experiment).where(
            Experiment.name == experiment_name
        )
    )

    if not experiment or not experiment.enabled:
        return None

    existing = await db.scalar(
        select(ExperimentAssignment).where(
            ExperimentAssignment.experiment_id == experiment.id,
            ExperimentAssignment.user_id == user_id,
        )
    )

    if existing:
        return existing.variant

    bucket = experiment_bucket(
        user_id,
        experiment_name,
    )

    variant = (
        experiment.test_version
        if bucket < experiment.traffic_percent
        else experiment.control_version
    )

    db.add(
        ExperimentAssignment(
            experiment_id=experiment.id,
            user_id=user_id,
            variant=variant,
        )
    )

    await db.flush()
    return variant


async def get_or_create_user(db: AsyncSession, user_id: int, username=None, first_name=None) -> User:
    user = await db.get(User, user_id)

    if not user:
        user = User(
            id=user_id,
            username=username,
            first_name=first_name,
        )
        db.add(user)
        try:
            await db.flush()
        except IntegrityError:
            await db.rollback()
            user = await db.get(User, user_id)

    if user and not user.client_id:
        await ensure_client_id(db, user)

    return user


async def record_event(
    db: AsyncSession,
    *,
    user_id: Optional[int] = None,
    event_type: str,
    source: str = "system",
    stage: Optional[str] = None,
    summary: Optional[str] = None,
    details: Optional[str] = None,
    model: Optional[str] = None,
    success: bool = True,
    latency_ms: Optional[int] = None,
) -> Optional[AIActivity]:
    """
    ARES Event Engine v1.

    Нормализованная точка записи operational/AI-событий.
    Не меняет существующие event tables и не вмешивается
    в текущую production-логику.
    """
    event_type = (event_type or "").strip()[:64]
    source = (source or "system").strip()[:32]

    if not event_type:
        return None

    activity = AIActivity(
        user_id=user_id,
        tier=source,
        event_type=event_type,
        model=(model or "")[:128] or None,
        stage=(stage or "")[:32] or None,
        summary=(summary or "")[:4000] or None,
        details=(details or "")[:12000] or None,
        latency_ms=latency_ms,
        success=bool(success),
    )

    db.add(activity)
    return activity


async def set_user_stage(
    db: AsyncSession,
    user: User,
    new_stage: str,
    source: str = "system",
    event: Optional[str] = None,
) -> bool:
    new_stage = (new_stage or "").strip().lower()

    if not new_stage:
        return False

    old_stage = (user.stage or "new").strip().lower()

    if old_stage == new_stage:
        return False

    user.stage = new_stage

    db.add(
        FunnelEvent(
            user_id=user.id,
            old_stage=old_stage,
            new_stage=new_stage,
            source=source,
            event=event,
        )
    )

    return True


async def is_bot_enabled(db: AsyncSession) -> bool:
    state = await db.get(BotState, "bot_enabled")
    return state.value.lower() != "false" if state else True


async def claim_message(user_id: int, message_id: int) -> bool:
    """Проверяет, не обрабатывалось ли уже это сообщение."""
    async with SessionLocal() as db:
        try:
            db.add(ProcessedMessage(user_id=user_id, message_id=message_id))
            await db.commit()
            return True
        except IntegrityError:
            await db.rollback()
            return False
async def save_message(db: AsyncSession, user_id: int, role: str, content: str):
    db.add(Dialog(user_id=user_id, role=role, content=content[:4000]))

def build_history(rows) -> list:
    return [{"role": r[0], "content": r[1]} for r in rows]

async def type_with_delay(event, text):
    """
    Human-like typing indicator.
    Important:
    This delay intentionally stays bounded so one slow conversation
    cannot occupy the worker for nearly a minute.
    """
    text = text or ""
    try:
        await event.answer_chat_action("typing")
    except Exception:
        pass
    length = len(text)
    if length <= 80:
        delay = random.uniform(2.0, 4.0)
    elif length <= 180:
        delay = random.uniform(3.5, 6.0)
    elif length <= 350:
        delay = random.uniform(5.0, 8.0)
    elif length <= 700:
        delay = random.uniform(7.0, 11.0)
    else:
        delay = random.uniform(9.0, 14.0)
    await asyncio.sleep(delay)

PHOTO_FOLDER = PHOTOS_DIR + os.sep
PHOTO_LIMIT = 3
photo_counter: Dict[int, int] = {}

async def send_with_photo(event, text, user_id):
    global photo_counter
    text = (text or "").strip()
    if not text:
        return
    photo = None
    text_lower = text.lower()
    if (
        "депозит" in text_lower
        or "внести" in text_lower
        or "минимальный" in text_lower
    ):
        if photo_counter.get(user_id, 0) < PHOTO_LIMIT:
            photo = "deposit.jpg"
    elif (
        "отзыв" in text_lower
        or "реально" in text_lower
        or "доверять" in text_lower
    ):
        if photo_counter.get(user_id, 0) < PHOTO_LIMIT:
            photo = "review.jpg"
    elif (
        "график" in text_lower
        or "стратегия" in text_lower
        or "доход" in text_lower
    ):
        if photo_counter.get(user_id, 0) < PHOTO_LIMIT:
            photo = "chart.jpg"
    elif "привет" in text_lower:
        if photo_counter.get(user_id, 0) < PHOTO_LIMIT:
            photo = "welcome.jpg"
    await type_with_delay(event, text)
    if photo:
        photo_path = os.path.join(PHOTO_FOLDER, photo)
        if os.path.isfile(photo_path):
            try:
                with open(photo_path, "rb") as photo_file:
                    await event.reply_photo(
                        photo=photo_file,
                        caption=text,
                    )
                photo_counter[user_id] = (
                    photo_counter.get(user_id, 0) + 1
                )
                return
            except Exception as e:
                logger.warning(
                    "Photo send failed user=%s file=%s error=%r",
                    user_id,
                    photo,
                    e,
                )
    await event.reply(text)

# ============================================================
# 6. ОБРАБОТЧИК СООБЩЕНИЙ
# ============================================================
ME_ID = None

@client.on(events.NewMessage(incoming=True))
async def on_message(event):
    global ME_ID
    try:
        if not event.is_private:
            return
        if ME_ID is None:
            me = await client.get_me()
            ME_ID = me.id
            logger.info("Telegram account ID detected: %s", ME_ID)
        if event.sender_id == ME_ID:
            return
        chat_id = event.sender_id
        message_id = event.message.id
        
        # Проверка на дубликат
        if not await claim_message(chat_id, message_id):
            logger.warning("Duplicate message ignored user=%s message=%s", chat_id, message_id)
            return
        
        text = event.message.message or ""
        if not text.strip():
            return
        lock = await get_user_lock(chat_id)
        async with lock:
            async with SessionLocal() as db:
                if not await is_bot_enabled(db):
                    logger.info(
                        "Bot disabled; ignoring user=%s",
                        chat_id,
                    )
                    return
                sender = await event.get_sender()
                username = getattr(sender, "username", None)
                first_name = getattr(sender, "first_name", None)
                user = await get_or_create_user(
                    db,
                    chat_id,
                    username,
                    first_name,
                )
                if user.blocked:
                    logger.info("Blocked user=%s ignored", chat_id)
                    return
                
                # Ручной режим — бот не отвечает
                if user.manual_mode:
                    logger.info("Manual mode enabled; bot will not answer user=%s", chat_id)
                    await save_message(db, chat_id, "user", text)
                    user.last_event_at = datetime.now(timezone.utc)
                    await db.commit()
                    try:
                        await broadcast_event("message", direction="incoming", user_id=chat_id, text=text[:4000], manual_mode=True)
                    except Exception:
                        pass
                    return
                await save_message(
                    db,
                    chat_id,
                    "user",
                    text,
                )
                user.last_event_at = datetime.now(timezone.utc)
                await db.commit()
                try:
                    await broadcast_event(
                        "message",
                        direction="incoming",
                        user_id=chat_id,
                        text=text[:4000],
                    )
                except Exception:
                    pass
                # ====================================================
                # ARES COMMAND: /budget
                # ====================================================
                if text.strip().lower() == "/budget":
                    logger.info(
                        "ARES /budget command user=%s",
                        chat_id,
                    )

                    analysis = await analyst_generate(
                        user_id=chat_id,
                        question="Куда вкладывать бюджет?",
                        include_economics=True,
                    )

                    if not analysis.get("ok"):
                        budget_reply = (
                            "Не удалось получить аналитику бюджета: "
                            + str(analysis.get("error", "unknown_error"))
                        )
                    else:
                        budget_reply = json.dumps(
                            analysis,
                            indent=2,
                            ensure_ascii=False,
                            default=str,
                        )

                    await event.reply(budget_reply)
                    return

                rows = (
                    await db.execute(
                        select(
                            Dialog.role,
                            Dialog.content,
                        )
                        .where(Dialog.user_id == chat_id)
                        .order_by(Dialog.id.desc())
                        .limit(LLM_MAX_CONTEXT)
                    )
                ).all()
                history = build_history(
                    list(reversed(rows))
                )
                # ====================================================
                # AI ROUTER
                # ====================================================

                regime = select_ai_route(user)

                system, model = get_ai_config(regime)

                logger.info(
                    "Router: user=%s regime=%s model=%s stage=%s reason=%s",
                    chat_id,
                    regime,
                    model,
                    user.stage,
                    ai_route_reason(user, regime),
                )

            # ========================================================
            # EXPERIMENT VERSION
            flow_version = "v37"

            try:
                assigned_version = await get_experiment_variant(
                    db,
                    chat_id,
                    "v37_vs_v38_test",
                )
                if assigned_version:
                    flow_version = assigned_version
            except Exception:
                logger.exception(
                    "Experiment assignment failed user=%s",
                    chat_id,
                )

            logger.info(
                "Experiment flow: user=%s experiment=v37_vs_v38_test version=%s",
                chat_id,
                flow_version,
            )

            # AI GENERATION
            # ============================================================
            reply, used_model, used_fallback = await generate_ai_reply(
                user_id=chat_id,
                history=history,
                regime=regime,
                system=system,
                model=model,
                flow_version=flow_version,
            )

            if used_fallback:
                logger.warning(
                    "AI fallback used user=%s "
                    "primary=%s fallback=%s",
                    chat_id,
                    model,
                    used_model,
                )

            if not reply:
                reply = (
                    "Извини, сейчас не получилось обработать сообщение. "
                    "Попробуй написать ещё раз."
                )
            await send_with_photo(
                event,
                reply,
                chat_id,
            )
            async with SessionLocal() as db:
                await save_message(
                    db,
                    chat_id,
                    "assistant",
                    reply,
                )
                user = await db.get(
                    User,
                    chat_id,
                )
                if user:
                    user.last_message_at = datetime.now(
                        timezone.utc
                    )
                await db.commit()
                try:
                    await broadcast_event(
                        "message",
                        direction="outgoing",
                        user_id=chat_id,
                        text=reply[:4000],
                    )
                except Exception:
                    pass
    except asyncio.CancelledError:
        raise
    except FloodWaitError as e:
        logger.warning(
            "Telegram FloodWait user=%s seconds=%s",
            getattr(event, "sender_id", None),
            e.seconds,
        )
    except Exception as e:
        logger.exception(
            "Unhandled message error user=%s: %r",
            getattr(event, "sender_id", None),
            e,
        )



# ============================================================
# VALERIA FUNNEL INTELLIGENCE 1.0

# ============================================================
# VALERIA ANALYST VALIDATOR 1.0
# ============================================================

def validate_analyst_decision(payload):
    """
    Hard safety boundary between AI Analyst and Experiment Engine.
    Analyst output is advisory.
    Nothing reaches production without validation.
    """
    if not isinstance(payload, dict):
        return {"valid": False, "error": "decision_not_object"}
    
    action = str(payload.get("action", "")).strip().upper()
    
    if action not in EXPERIMENT_ACTIONS:
        return {"valid": False, "error": "invalid_action"}
    
    try:
        confidence = float(payload.get("confidence", 0))
    except (TypeError, ValueError):
        confidence = 0
    
    confidence = max(0, min(100, confidence))
    
    if action in {"ROLLOUT", "ROLLBACK", "STOP_EXPERIMENT"} and confidence < 70:
        return {"valid": False, "error": "insufficient_confidence", "confidence": confidence}
    
    if action == "CREATE_EXPERIMENT":
        traffic = payload.get("traffic_percent", 10)
        try:
            traffic = int(traffic)
        except (TypeError, ValueError):
            traffic = 10
        # Never allow analyst to create a 100% test.
        traffic = max(1, min(50, traffic))
        payload["traffic_percent"] = traffic
    
    if action in {"ROLLOUT", "ROLLBACK"}:
        payload["requires_manual_approval"] = True
    
    return {
        "valid": True,
        "action": action,
        "confidence": confidence,
        "payload": payload,
    }

async def analyst_experiment_decision():
    started = time.monotonic()

    try:
        await record_ai_activity(
            tier="A3",
            event_type="a3_start",
            model=LLM_MODEL_ANALYST,
            summary="A3 Analyst started funnel and experiment analysis",
            details="read_only=true; customer_responder=false",
            success=True,
        )
    except Exception:
        logger.exception("A3 start activity failed")

    async with SessionLocal() as db:
        experiments = await experiment_snapshot(db)
        funnel = await funnel_intelligence_snapshot()
        
        prompt = json.dumps(
            {
                "funnel": funnel,
                "experiments": experiments,
                "allowed_actions": sorted(EXPERIMENT_ACTIONS),
            },
            ensure_ascii=False,
        )
    
    result = await llm.generate(
        [
            {
                "role": "user",
                "content": (
                    "Analyze Valeria funnel and experiments. "
                    "Return ONLY valid JSON with fields: "
                    "action, confidence, hypothesis, "
                    "reasoning, traffic_percent, "
                    "minimum_sample, expected_effect, risks. "
                    "Allowed actions: "
                    + ", ".join(sorted(EXPERIMENT_ACTIONS))
                    + ".\n\n"
                    + prompt[:30000]
                ),
            }
        ],
        system=(
            "You are Valeria AI Analyst. "
            "You are read-only. "
            "Never send Telegram messages. "
            "Never directly modify users or production flow. "
            "Return operational experiment decisions only. "
            "Never recommend ROLLOUT or ROLLBACK solely from relative lift. "
            "Require sufficient sample size and statistical significance. "
            "Treat non-significant differences as inconclusive. "
            "Never invent missing acquisition costs, revenue, conversions, "
            "or experiment data. "
            "Manual approval is always required for production changes."
        ),
        model=LLM_MODEL_ANALYST,
    )
    
    if not result:
        return {"ok": False, "error": "analyst_failed"}
    
    try:
        cleaned = result.strip()
        # Claude/OpenRouter may return JSON inside Markdown fences.
        if cleaned.startswith("```"):
            lines = cleaned.splitlines()
            if lines and lines[0].strip().startswith("```"):
                lines = lines[1:]
            if lines and lines[-1].strip() == "```":
                lines = lines[:-1]
            cleaned = "\n".join(lines).strip()
        parsed = json.loads(cleaned)
    except json.JSONDecodeError:
        logger.warning(
            "A3 returned invalid JSON: %s",
            result[:1000],
        )
        return {
            "ok": False,
            "error": "analyst_invalid_json",
            "raw": result[:5000],
        }
    
    validation = validate_analyst_decision(parsed)

    try:
        latency = int((time.monotonic() - started) * 1000)
        await record_ai_activity(
            tier="A3",
            event_type="a3_complete",
            model=LLM_MODEL_ANALYST,
            summary=(
                "A3 completed advisory analysis"
                if validation.get("valid")
                else "A3 produced analysis requiring validation"
            ),
            details=json.dumps(
                {
                    "action": validation.get("action"),
                    "confidence": validation.get("confidence"),
                    "valid": validation.get("valid"),
                },
                ensure_ascii=False,
            ),
            latency_ms=latency,
            success=True,
        )
    except Exception:
        logger.exception("A3 completion activity failed")
    
    return {
        "ok": validation["valid"],
        "validation": validation,
        "decision": parsed,
    }

# ============================================================

async def funnel_intelligence_snapshot():
    async with SessionLocal() as db:
        total = (await db.scalar(select(func.count(User.id)))) or 0
        
        stage_rows = (
            await db.execute(
                select(User.stage, func.count(User.id))
                .group_by(User.stage)
            )
        ).all()
        
        stages = {
            str(stage or "unknown"): int(count or 0)
            for stage, count in stage_rows
        }
        
        result = {"total": int(total), "stages": {}, "conversion": {}}
        
        for stage in FUNNEL_STAGES:
            count = stages.get(stage, 0)
            result["stages"][stage] = {
                "count": count,
                "percent": round(count / total * 100, 2) if total else 0,
            }
        
        ordered = [stage for stage in FUNNEL_STAGES if stage not in {"lost", "reactivated"}]
        previous_count = total
        for stage in ordered:
            current_count = stages.get(stage, 0)
            result["conversion"][stage] = {
                "count": current_count,
                "from_previous_percent": round(current_count / previous_count * 100, 2) if previous_count else 0,
            }
            if current_count > 0:
                previous_count = current_count
        
        return result

# ============================================================
# VALERIA EXPERIMENT ENGINE 1.0
# ============================================================

EXPERIMENT_ACTIONS = {
    "NO_CHANGE",
    "CREATE_EXPERIMENT",
    "CONTINUE_EXPERIMENT",
    "STOP_EXPERIMENT",
    "ROLLOUT",
    "ROLLBACK",
}

FUNNEL_STAGES = [
    "new",
    "conversation",
    "qualified",
    "offer",
    "click",
    "registration",
    "deposit",
    "converted",
    "lost",
    "reactivated",
]

def normalize_traffic_percent(value):
    try:
        value = int(value)
    except (TypeError, ValueError):
        value = 10
    return max(1, min(100, value))

def experiment_assignment_key(experiment_name, user_id):
    raw = f"{experiment_name}:{user_id}".encode("utf-8")
    digest = hashlib.sha256(raw).hexdigest()
    return int(digest[:8], 16) % 100

async def ensure_experiment(
    db,
    name,
    control_version="v37",
    test_version="v38",
    traffic_percent=10,
):
    experiment = await db.scalar(
        select(Experiment).where(Experiment.name == name)
    )
    if experiment:
        return experiment
    
    experiment = Experiment(
        name=name[:128],
        enabled=False,
        traffic_percent=normalize_traffic_percent(traffic_percent),
        control_version=control_version[:64],
        test_version=test_version[:64],
    )
    db.add(experiment)
    await db.flush()
    return experiment

async def assign_experiment(db, experiment, user_id):
    existing = await db.scalar(
        select(ExperimentAssignment)
        .where(
            ExperimentAssignment.experiment_id == experiment.id,
            ExperimentAssignment.user_id == user_id,
        )
    )
    if existing:
        return existing.variant
    
    bucket = experiment_assignment_key(experiment.name, user_id)
    if bucket < experiment.traffic_percent:
        variant = experiment.test_version
    else:
        variant = experiment.control_version
    
    assignment = ExperimentAssignment(
        experiment_id=experiment.id,
        user_id=user_id,
        variant=variant,
    )
    db.add(assignment)
    await db.flush()
    return variant


async def get_experiment_stats(db, experiment_id):
    """
    Statistical experiment snapshot.

    Conversion is based on users reaching deposited/converted.
    All calculations are observational and read-only.
    """

    rows = (
        await db.execute(
            select(
                ExperimentAssignment.variant,
                ExperimentAssignment.user_id,
                User.stage,
            )
            .join(
                User,
                User.id == ExperimentAssignment.user_id,
            )
            .where(
                ExperimentAssignment.experiment_id == experiment_id
            )
        )
    ).all()

    variants = {}

    for variant, user_id, stage in rows:
        variant = str(variant)

        if variant not in variants:
            variants[variant] = {
                "assigned": 0,
                "converted": 0,
                "conversion_rate": 0.0,
                "conversion_rate_percent": 0.0,
            }

        data = variants[variant]
        data["assigned"] += 1

        if stage in {"converted", "deposited"}:
            data["converted"] += 1

    for data in variants.values():
        assigned = int(data["assigned"])
        converted = int(data["converted"])

        rate = (
            converted / assigned
            if assigned
            else 0.0
        )

        data["conversion_rate"] = round(rate, 6)
        data["conversion_rate_percent"] = round(
            rate * 100,
            4,
        )

    return variants


def _experiment_rate_ci(
    converted,
    assigned,
    z=1.96,
):
    """
    Wilson confidence interval for a binomial proportion.
    Returns lower/upper proportions.
    """

    if assigned <= 0:
        return 0.0, 0.0

    n = float(assigned)
    p = float(converted) / n

    denominator = 1.0 + (z * z / n)

    center = (
        p
        + (z * z / (2.0 * n))
    ) / denominator

    margin = (
        z
        * (
            (
                p * (1.0 - p) / n
            )
            + (
                z * z / (4.0 * n * n)
            )
        ) ** 0.5
    ) / denominator

    return (
        max(0.0, center - margin),
        min(1.0, center + margin),
    )


def _two_proportion_ztest(
    control_converted,
    control_assigned,
    test_converted,
    test_assigned,
):
    """
    Two-sided two-proportion z-test.

    Returns:
        z_score,
        p_value,
        absolute_lift,
        relative_lift
    """

    n1 = float(control_assigned)
    n2 = float(test_assigned)

    if n1 <= 0 or n2 <= 0:
        return 0.0, 1.0, 0.0, 0.0

    x1 = float(control_converted)
    x2 = float(test_converted)

    p1 = x1 / n1
    p2 = x2 / n2

    pooled = (x1 + x2) / (n1 + n2)

    variance = pooled * (1.0 - pooled) * (
        (1.0 / n1) + (1.0 / n2)
    )

    if variance <= 0:
        return (
            0.0,
            1.0,
            p2 - p1,
            (
                ((p2 - p1) / p1) * 100
                if p1 > 0
                else (
                    100.0
                    if p2 > 0
                    else 0.0
                )
            ),
        )

    se = variance ** 0.5

    z_score = (p2 - p1) / se

    # Normal CDF without scipy dependency.
    normal_cdf = (
        0.5
        * (
            1.0
            + math.erf(
                abs(z_score) / math.sqrt(2.0)
            )
        )
    )

    p_value = 2.0 * (1.0 - normal_cdf)

    absolute_lift = p2 - p1

    if p1 > 0:
        relative_lift = (
            (p2 - p1)
            / p1
            * 100.0
        )
    elif p2 > 0:
        relative_lift = 100.0
    else:
        relative_lift = 0.0

    return (
        z_score,
        max(0.0, min(1.0, p_value)),
        absolute_lift,
        relative_lift,
    )


def experiment_decision(
    variants,
    minimum_sample=100,
    alpha=0.05,
    minimum_relative_lift=10.0,
):
    """
    Conservative experiment decision engine.

    Important:
    - No rollout from tiny samples.
    - Relative lift alone is insufficient.
    - Statistical significance is required.
    - Results near zero are treated as inconclusive.
    """

    control = (
        variants.get("control")
        or variants.get("v37")
    )

    test = (
        variants.get("test")
        or variants.get("v38")
    )

    if not control or not test:
        return {
            "action": "CONTINUE_EXPERIMENT",
            "reason": "missing_variants",
            "confidence": 0,
            "statistically_significant": False,
        }

    control_n = int(control.get("assigned", 0))
    test_n = int(test.get("assigned", 0))

    control_converted = int(
        control.get("converted", 0)
    )
    test_converted = int(
        test.get("converted", 0)
    )

    control_rate = (
        control_converted / control_n
        if control_n
        else 0.0
    )

    test_rate = (
        test_converted / test_n
        if test_n
        else 0.0
    )

    control_ci_low, control_ci_high = (
        _experiment_rate_ci(
            control_converted,
            control_n,
        )
    )

    test_ci_low, test_ci_high = (
        _experiment_rate_ci(
            test_converted,
            test_n,
        )
    )

    z_score, p_value, absolute_lift, relative_lift = (
        _two_proportion_ztest(
            control_converted,
            control_n,
            test_converted,
            test_n,
        )
    )

    statistically_significant = (
        p_value < alpha
        and control_n >= minimum_sample
        and test_n >= minimum_sample
    )

    result = {
        "action": "CONTINUE_EXPERIMENT",
        "confidence": 0,
        "reason": "result_not_decisive",

        "control_rate": round(
            control_rate * 100,
            4,
        ),

        "test_rate": round(
            test_rate * 100,
            4,
        ),

        "absolute_lift_percent": round(
            absolute_lift * 100,
            4,
        ),

        "relative_lift_percent": round(
            relative_lift,
            4,
        ),

        "p_value": round(
            p_value,
            6,
        ),

        "z_score": round(
            z_score,
            4,
        ),

        "alpha": alpha,

        "statistically_significant":
            bool(statistically_significant),

        "minimum_sample":
            int(minimum_sample),

        "control_confidence_interval": [
            round(control_ci_low * 100, 4),
            round(control_ci_high * 100, 4),
        ],

        "test_confidence_interval": [
            round(test_ci_low * 100, 4),
            round(test_ci_high * 100, 4),
        ],

        "sample": {
            "control": control_n,
            "test": test_n,
        },
    }

    if (
        control_n < minimum_sample
        or test_n < minimum_sample
    ):
        result["reason"] = (
            "minimum_sample_not_reached"
        )
        result["confidence"] = 0
        return result

    if (
        control_converted == 0
        and test_converted == 0
    ):
        result["reason"] = "no_conversions_yet"
        result["confidence"] = 0
        return result

    # --------------------------------------------------------
    # TEST WINS
    # --------------------------------------------------------

    if (
        test_rate > control_rate
        and relative_lift >= minimum_relative_lift
    ):
        if statistically_significant:
            confidence = min(
                99,
                max(
                    70,
                    int(
                        (1.0 - p_value)
                        * 100
                    ),
                ),
            )

            result.update(
                {
                    "action": "ROLLOUT",
                    "reason": "test_statistically_outperforms_control",
                    "confidence": confidence,
                }
            )

            return result

        result["reason"] = (
            "test_outperforms_but_not_statistically_significant"
        )
        result["confidence"] = min(
            69,
            max(
                40,
                int(
                    (1.0 - p_value)
                    * 100
                ),
            ),
        )
        return result

    # --------------------------------------------------------
    # TEST LOSES
    # --------------------------------------------------------

    if (
        test_rate < control_rate
        and relative_lift <= -minimum_relative_lift
    ):
        if statistically_significant:
            confidence = min(
                99,
                max(
                    70,
                    int(
                        (1.0 - p_value)
                        * 100
                    ),
                ),
            )

            result.update(
                {
                    "action": "ROLLBACK",
                    "reason": "test_statistically_underperforms_control",
                    "confidence": confidence,
                }
            )

            return result

        result["reason"] = (
            "test_underperforms_but_not_statistically_significant"
        )
        result["confidence"] = min(
            69,
            max(
                40,
                int(
                    (1.0 - p_value)
                    * 100
                ),
            ),
        )
        return result

    # --------------------------------------------------------
    # INCONCLUSIVE
    # --------------------------------------------------------

    result["reason"] = (
        "difference_below_decision_threshold"
    )

    result["confidence"] = min(
        69,
        max(
            20,
            int(
                (1.0 - p_value)
                * 100
            ),
        ),
    )

    return result
async def experiment_snapshot(db):
    experiments = (
        await db.execute(select(Experiment).order_by(Experiment.id.desc()))
    ).scalars().all()
    
    result = []
    for experiment in experiments:
        stats = await get_experiment_stats(db, experiment.id)
        decision = experiment_decision(
            {
                "control": stats.get(
                    experiment.control_version,
                    stats.get("control", {}),
                ),
                "test": stats.get(
                    experiment.test_version,
                    stats.get("test", {}),
                ),
            }
        )

        if not experiment.enabled:
            status = "DRAFT"
        elif decision.get("action") == "ROLLOUT":
            status = "WINNER_PENDING_APPROVAL"
        elif decision.get("action") == "ROLLBACK":
            status = "LOSER_PENDING_APPROVAL"
        else:
            status = "RUNNING"

        result.append({
            "id": experiment.id,
            "name": experiment.name,
            "enabled": bool(experiment.enabled),
            "status": status,
            "traffic_percent": experiment.traffic_percent,
            "control_version": experiment.control_version,
            "test_version": experiment.test_version,
            "variants": stats,
            "decision": decision,
            "created_at": experiment.created_at.isoformat() if experiment.created_at else None,
            "updated_at": experiment.updated_at.isoformat() if experiment.updated_at else None,
        })
    
    return result

# ============================================================
# 7. FASTAPI
# ============================================================
@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("==================================================")
    logger.info("VALERIA STARTUP")
    logger.info("==================================================")
    await init_db()
    await init_ares_finance_tables()
    await cleanup_audit_logs()
    await cleanup_processed_updates()
    try:
        await client.start(phone=PHONE)
        me = await client.get_me()
        if me:
            global ME_ID
            ME_ID = me.id
            logger.info(
                "✅ Telegram connected: id=%s username=%s",
                me.id,
                getattr(me, "username", None),
            )
        else:
            logger.warning(
                "⚠️ Telegram connected but get_me() returned None"
            )
    except Exception:
        logger.exception("❌ Telegram startup failed")
        raise
    logger.info("✅ VALERIA STARTUP COMPLETE")
    try:
        yield
    finally:
        logger.info("VALERIA shutdown started")
        try:
            await llm.close()
        except Exception:
            logger.exception("LLM shutdown error")
        try:
            await client.disconnect()
        except Exception:
            logger.exception("Telegram shutdown error")
        logger.info("VALERIA shutdown complete")


# ============================================================
# ARES FINANCE MODELS
# ============================================================

class FinanceExpense(Base):
    __tablename__ = "finance_expenses"

    id = Column(Integer, primary_key=True)
    category = Column(String(80), nullable=False, default="other")
    title = Column(String(255), nullable=False)
    amount = Column(Float, nullable=False, default=0)
    currency = Column(String(12), nullable=False, default="USD")
    recurring = Column(Boolean, nullable=False, default=False)
    note = Column(Text, nullable=True)
    expense_date = Column(Date, nullable=False, default=date.today)
    created_at = Column(DateTime, default=datetime.utcnow)


class FinanceRevenue(Base):
    __tablename__ = "finance_revenue"

    id = Column(Integer, primary_key=True)
    source = Column(String(120), nullable=False, default="other")
    title = Column(String(255), nullable=False)
    amount = Column(Float, nullable=False, default=0)
    currency = Column(String(12), nullable=False, default="USD")
    conversions = Column(Integer, nullable=False, default=0)
    geo = Column(String(80), nullable=True)
    revenue_date = Column(Date, nullable=False, default=date.today)
    note = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)


class FinanceSubscription(Base):
    __tablename__ = "finance_subscriptions"

    id = Column(Integer, primary_key=True)
    service = Column(String(120), nullable=False)
    category = Column(String(80), nullable=False, default="services")
    amount = Column(Float, nullable=False, default=0)
    currency = Column(String(12), nullable=False, default="USD")
    period = Column(String(30), nullable=False, default="monthly")
    next_charge = Column(Date, nullable=True)
    active = Column(Boolean, nullable=False, default=True)
    budget_limit = Column(Float, nullable=True)
    note = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)


class FinanceBudget(Base):
    __tablename__ = "finance_budgets"

    id = Column(Integer, primary_key=True)
    category = Column(String(80), nullable=False, unique=True)
    amount = Column(Float, nullable=False, default=0)
    currency = Column(String(12), nullable=False, default="USD")
    period = Column(String(30), nullable=False, default="monthly")
    active = Column(Boolean, nullable=False, default=True)
    created_at = Column(DateTime, default=datetime.utcnow)


class FinanceAIUsage(Base):
    __tablename__ = "finance_ai_usage"

    id = Column(Integer, primary_key=True)
    model = Column(String(160), nullable=False)
    requests = Column(Integer, nullable=False, default=0)
    input_tokens = Column(Integer, nullable=False, default=0)
    output_tokens = Column(Integer, nullable=False, default=0)
    cost = Column(Float, nullable=False, default=0)
    currency = Column(String(12), nullable=False, default="USD")
    usage_date = Column(Date, nullable=False, default=date.today)
    created_at = Column(DateTime, default=datetime.utcnow)


class FinanceEvent(Base):
    __tablename__ = "finance_events"

    id = Column(Integer, primary_key=True)
    event_type = Column(String(80), nullable=False)
    severity = Column(String(20), nullable=False, default="info")
    title = Column(String(255), nullable=False)
    message = Column(Text, nullable=False)
    amount = Column(Float, nullable=True)
    currency = Column(String(12), nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)



class FinanceFXRate(Base):
    __tablename__ = "finance_fx_rates"

    id = Column(Integer, primary_key=True, autoincrement=True)
    base_currency = Column(String(12), nullable=False, default="USD")
    quote_currency = Column(String(12), nullable=False)
    rate = Column(Float, nullable=False, default=1.0)
    rate_date = Column(Date, nullable=False, default=date.today)
    created_at = Column(DateTime, default=datetime.utcnow)

    __table_args__ = (
        UniqueConstraint(
            "base_currency",
            "quote_currency",
            "rate_date",
            name="uq_finance_fx_pair_date",
        ),
    )


# ============================================================
# ARES FINANCE TABLE INITIALIZATION
# ============================================================

async def init_ares_finance_tables():
    """
    Creates only missing ARES Finance tables.
    Existing database tables and data are untouched.
    """
    finance_tables = [
        FinanceExpense.__table__,
        FinanceRevenue.__table__,
        FinanceSubscription.__table__,
        FinanceBudget.__table__,
        FinanceAIUsage.__table__,
        FinanceEvent.__table__,
        FinanceFXRate.__table__,
    ]

    try:
        async with engine.begin() as conn:
            await conn.run_sync(
                lambda sync_conn: Base.metadata.create_all(
                    sync_conn,
                    tables=finance_tables,
                    checkfirst=True,
                )
            )

        logger.info("ARES FINANCE: tables ready")

    except Exception:
        logger.exception("ARES FINANCE: table initialization failed")
        raise



app = FastAPI(title="VALERIA AI Operations", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://127.0.0.1:8080",
        "http://localhost:8080",
        "http://91.132.57.217:8080",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ============================================================
# 8. PYDANTIC МОДЕЛИ
# ============================================================
class LoginRequest(BaseModel):
    password: str = Field(..., min_length=1, max_length=128)

class ClientPatchRequest(BaseModel):
    stage: Optional[str] = Field(None, max_length=32)
    regime: Optional[str] = Field(None, pattern="^(casual|hard|analyst|retention|agent)$")
    blocked: Optional[bool] = None
    manual_mode: Optional[bool] = None
    tags: Optional[str] = Field(None, max_length=255)
    priority: Optional[int] = Field(None, ge=0, le=5)


class AttributionClickRequest(BaseModel):
    click_id: str = Field(..., min_length=1, max_length=128)
    source: Optional[str] = Field(None, max_length=128)
    campaign: Optional[str] = Field(None, max_length=128)
    placement: Optional[str] = Field(None, max_length=128)
    creative: Optional[str] = Field(None, max_length=128)


class AttributionBindRequest(BaseModel):
    click_id: str = Field(..., min_length=1, max_length=128)
    user_id: int = Field(..., gt=0)


class PostbackRequest(BaseModel):
    user_id: int = Field(..., gt=0)
    event: str = Field(..., max_length=64)
    event_id: str = Field(..., max_length=128)
    payload: Optional[str] = Field(None, max_length=2000)
    amount: Optional[float] = Field(None, ge=0)
    timestamp: int = Field(..., description="UNIX timestamp")

class LiquidateRequest(BaseModel):
    confirm: str = Field(..., description="Must be 'DELETE'")
    second_confirm: str = Field(..., description="Must be 'CONFIRM'")

# ============================================================
# 9. АВТОРИЗАЦИЯ
# ============================================================
_login_attempts: Dict[str, List[float]] = {}

def check_login_rate(ip: str) -> bool:
    now = time.monotonic()
    attempts = _login_attempts.get(ip, [])
    attempts = [t for t in attempts if now - t < 60]
    for key in list(_login_attempts.keys()):
        if len(_login_attempts.get(key, [])) > 0:
            _login_attempts[key] = [t for t in _login_attempts[key] if now - t < 60]
        if not _login_attempts.get(key, []):
            del _login_attempts[key]
    if len(attempts) >= 5:
        return False
    attempts.append(now)
    _login_attempts[ip] = attempts
    return True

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

# ============================================================
# 10. PANEL HTML
# ============================================================


# ============================================================
# WEBSOCKET — realtime events
# ============================================================
import asyncio
from fastapi import WebSocket, WebSocketDisconnect

class ConnectionManager:
    def __init__(self):
        self.connections = set()

    async def connect(self, websocket: WebSocket):
        self.connections.add(websocket)

    def disconnect(self, websocket: WebSocket):
        self.connections.discard(websocket)

    async def broadcast(self, data: dict):
        dead = []
        for ws in list(self.connections):
            try:
                await ws.send_json(data)
            except Exception:
                dead.append(ws)
        for ws in dead:
            self.connections.discard(ws)

ws_manager = ConnectionManager()

async def broadcast_event(event_type: str, **data):
    await ws_manager.broadcast({
        "type": event_type,
        "data": data,
        "ts": int(time.time())
    })

@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    """
    Authenticated realtime channel for the operations panel.
    The admin token is received as the first WebSocket message:
    {"type": "auth", "token": "..."}
    """
    await websocket.accept()
    authenticated = False
    try:
        # First message must contain the admin token.
        raw = await asyncio.wait_for(
            websocket.receive_text(),
            timeout=180
        )
        try:
            message = json.loads(raw)
        except Exception:
            await websocket.send_json({
                "type": "auth_error",
                "data": {"reason": "invalid_json"},
                "ts": int(time.time())
            })
            await websocket.close(code=1008)
            return
        if message.get("type") != "auth":
            await websocket.send_json({
                "type": "auth_error",
                "data": {"reason": "authentication_required"},
                "ts": int(time.time())
            })
            await websocket.close(code=1008)
            return
        token = str(message.get("token") or "")
        if not token:
            await websocket.send_json({
                "type": "auth_error",
                "data": {"reason": "missing_token"},
                "ts": int(time.time())
            })
            await websocket.close(code=1008)
            return
        token_hash = hash_token(token)
        async with SessionLocal() as db:
            sess = await db.get(AdminSession, token_hash)
            if not sess:
                authenticated = False
            else:
                expires_at = sess.expires_at
                if expires_at.tzinfo is None:
                    expires_at = expires_at.replace(tzinfo=timezone.utc)
                authenticated = (
                    expires_at > datetime.now(timezone.utc)
                )
        if not authenticated:
            await websocket.send_json({
                "type": "auth_error",
                "data": {"reason": "invalid_or_expired_token"},
                "ts": int(time.time())
            })
            await websocket.close(code=1008)
            return
        await ws_manager.connect(websocket)
        await websocket.send_json({
            "type": "auth_ok",
            "data": {
                "connections": len(ws_manager.connections)
            },
            "ts": int(time.time())
        })
        while True:
            try:
                message = await asyncio.wait_for(
                    websocket.receive_text(),
                    timeout=180
                )
                # Optional client heartbeat.
                try:
                    payload = json.loads(message)
                except Exception:
                    payload = {}
                if payload.get("type") == "ping":
                    await websocket.send_json({
                        "type": "pong",
                        "ts": int(time.time())
                    })
            except asyncio.TimeoutError:
                # Keep connection alive.
                await websocket.send_json({
                    "type": "ping",
                    "ts": int(time.time())
                })
    except (WebSocketDisconnect, asyncio.TimeoutError):
        pass
    except Exception as e:
        logger.warning(f"WebSocket error: {e}")
    finally:
        if authenticated:
            ws_manager.disconnect(websocket)
PANEL_HTML = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">

<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&family=JetBrains+Mono:wght@400;500;600;700&family=Manrope:wght@600;700;800&display=swap" rel="stylesheet">

<meta name="viewport" content="width=device-width,initial-scale=1.0">
<meta name="theme-color" content="#07080a">
<title>ARES — Operations</title>

<style>
/* ARES_FONT_SYSTEM_V1 */
:root{
  --bg:#07080a;
  --bg2:#0a0b0e;
  --surface:rgba(18,19,23,.72);
  --surface2:rgba(24,25,30,.82);
  --line:rgba(255,255,255,.075);
  --line2:rgba(255,255,255,.12);
  --text:#f5f5f6;
  --muted:#858792;
  --muted2:#5d606b;
  --red:#ff3b30;
  --red2:#ff5b52;
  --green:#32d583;
  --yellow:#f5b942;
  --blue:#6ea8fe;
  --purple:#a78bfa;
  --radius:16px;
  --shadow:0 24px 80px rgba(0,0,0,.45);
}

*{box-sizing:border-box;margin:0;padding:0}

html,body{min-height:100%;background:var(--bg)}

body{
  font-family:-apple-system,BlinkMacSystemFont,"SF Pro Display","Inter",sans-serif;
  color:var(--text);
  -webkit-font-smoothing:antialiased;
  letter-spacing:-.01em;
}

button,input,select{font:inherit}

button{cursor:pointer}

::-webkit-scrollbar{width:5px;height:5px}
::-webkit-scrollbar-track{background:transparent}
::-webkit-scrollbar-thumb{
  background:rgba(255,255,255,.09);
  border-radius:99px;
}

.app{
  min-height:100vh;
  display:flex;
  background:
    radial-gradient(circle at 75% -10%,rgba(255,59,48,.075),transparent 30%),
    radial-gradient(circle at 20% 100%,rgba(100,110,255,.045),transparent 30%),
    var(--bg);
}

/* SIDEBAR */

.sidebar{
  width:250px;
  height:100vh;
  position:fixed;
  left:0;
  top:0;
  z-index:30;
  display:flex;
  flex-direction:column;
  padding:20px 14px;
  background:rgba(9,10,13,.82);
  border-right:1px solid var(--line);
  backdrop-filter:blur(30px);
  -webkit-backdrop-filter:blur(30px);
}

.brand{
  display:flex;
  align-items:center;
  gap:11px;
  padding:4px 9px 28px;
}

.logo{
  width:32px;
  height:32px;
  border-radius:10px;
  display:flex;
  align-items:center;
  justify-content:center;
  background:linear-gradient(145deg,#ff4a40,#c51f1b);
  box-shadow:
    0 0 0 1px rgba(255,255,255,.12) inset,
    0 8px 25px rgba(255,59,48,.2);
  font-size:13px;
  font-weight:800;
}

.brand-title{
  font-size:14px;
  font-weight:700;
  letter-spacing:.01em;
}

.brand-sub{
  color:var(--muted2);
  font-size:9px;
  text-transform:uppercase;
  letter-spacing:.14em;
  margin-top:1px;
}

.nav-group{
  margin-bottom:22px;
}

.nav-label{
  color:#4f515b;
  font-size:9px;
  font-weight:700;
  text-transform:uppercase;
  letter-spacing:.14em;
  padding:0 11px 7px;
}

.nav-item{
  width:100%;
  display:flex;
  align-items:center;
  gap:11px;
  padding:9px 11px;
  margin:2px 0;
  border:1px solid transparent;
  border-radius:9px;
  background:none;
  color:#777a84;
  text-align:left;
  transition:.18s ease;
}

.nav-item:hover{
  color:#ddd;
  background:rgba(255,255,255,.035);
}

.nav-item.active{
  color:#fff;
  background:rgba(255,255,255,.065);
  border-color:rgba(255,255,255,.055);
  box-shadow:0 8px 25px rgba(0,0,0,.12);
}

.nav-icon{
  width:18px;
  height:18px;
  display:flex;
  align-items:center;
  justify-content:center;
  opacity:.72;
}

.nav-item.active .nav-icon{opacity:1}

.nav-text{
  flex:1;
  font-size:12px;
  font-weight:500;
}

.nav-badge{
  font-size:9px;
  color:var(--red2);
  background:rgba(255,59,48,.1);
  padding:2px 5px;
  border-radius:5px;
}

.sidebar-bottom{
  margin-top:auto;
}

.system-card{
  padding:11px;
  border:1px solid var(--line);
  border-radius:12px;
  background:rgba(255,255,255,.025);
}

.system-top{
  display:flex;
  align-items:center;
  gap:7px;
  font-size:10px;
  font-weight:600;
}

.status-dot{
  width:6px;
  height:6px;
  border-radius:50%;
  background:var(--green);
  box-shadow:0 0 12px rgba(50,213,131,.5);
}

.system-meta{
  margin-top:5px;
  color:var(--muted2);
  font-size:9px;
}

/* MAIN */

.main{
  width:calc(100% - 250px);
  margin-left:250px;
  min-height:100vh;
}

.topbar{
  height:70px;
  position:sticky;
  top:0;
  z-index:20;
  display:flex;
  align-items:center;
  justify-content:space-between;
  padding:0 32px;
  border-bottom:1px solid var(--line);
  background:rgba(7,8,10,.76);
  backdrop-filter:blur(25px);
}

.page-context{
  display:flex;
  align-items:center;
  gap:7px;
  font-size:12px;
  color:var(--muted);
}

.page-context strong{
  color:#fff;
  font-weight:600;
}

.separator{color:#40424a}

.top-actions{
  display:flex;
  align-items:center;
  gap:9px;
}

.live{
  display:flex;
  align-items:center;
  gap:6px;
  color:var(--green);
  font-size:9px;
  font-weight:700;
  letter-spacing:.1em;
  margin-right:8px;
}

.live .status-dot{
  width:5px;
  height:5px;
}

.icon-btn{
  width:31px;
  height:31px;
  border-radius:8px;
  border:1px solid var(--line);
  background:rgba(255,255,255,.025);
  color:#8b8e98;
  display:flex;
  align-items:center;
  justify-content:center;
  transition:.15s;
}

.icon-btn:hover{
  color:#fff;
  border-color:var(--line2);
  background:rgba(255,255,255,.06);
}

.content{
  padding:32px;
  max-width:1600px;
  margin:auto;
}

/* HERO */

.hero{
  display:flex;
  align-items:flex-end;
  justify-content:space-between;
  gap:20px;
  margin-bottom:26px;
}

.eyebrow{
  display:flex;
  align-items:center;
  gap:7px;
  color:var(--muted);
  font-size:10px;
  text-transform:uppercase;
  letter-spacing:.12em;
  margin-bottom:8px;
}

.eyebrow .pulse{
  width:5px;
  height:5px;
  border-radius:50%;
  background:var(--green);
  box-shadow:0 0 10px rgba(50,213,131,.5);
}

h1{
  font-size:29px;
  line-height:1.1;
  letter-spacing:-.04em;
  font-weight:650;
}

.hero-sub{
  color:var(--muted);
  font-size:12px;
  margin-top:8px;
}

.hero-right{
  display:flex;
  align-items:center;
  gap:8px;
}

.sync{
  color:var(--muted2);
  font-size:10px;
  padding-right:9px;
}

.primary-btn{
  border:0;
  border-radius:9px;
  background:#fff;
  color:#08090b;
  padding:9px 13px;
  font-size:11px;
  font-weight:650;
  transition:.15s;
}

.primary-btn:hover{
  transform:translateY(-1px);
  box-shadow:0 7px 25px rgba(255,255,255,.08);
}

/* CARDS */

.kpis{
  display:grid;
  grid-template-columns:repeat(5,1fr);
  gap:11px;
  margin-bottom:12px;
}

.card{
  background:linear-gradient(145deg,rgba(20,21,25,.84),rgba(13,14,17,.84));
  border:1px solid var(--line);
  border-radius:var(--radius);
  box-shadow:0 12px 40px rgba(0,0,0,.12);
}

.kpi{
  padding:17px;
  min-height:116px;
  position:relative;
  overflow:hidden;
}

.kpi:after{
  content:"";
  position:absolute;
  width:100px;
  height:100px;
  right:-50px;
  bottom:-55px;
  border-radius:50%;
  background:rgba(255,255,255,.025);
  filter:blur(10px);
}

.kpi-label{
  color:var(--muted);
  font-size:9px;
  font-weight:650;
  text-transform:uppercase;
  letter-spacing:.1em;
}

.kpi-value{
  font-size:27px;
  font-weight:650;
  letter-spacing:-.045em;
  margin-top:9px;
}

.kpi-foot{
  color:var(--muted2);
  font-size:9px;
  margin-top:4px;
}

.kpi-foot.up{color:var(--green)}
.kpi-foot.warn{color:var(--yellow)}

.grid-main{
  display:grid;
  grid-template-columns:minmax(0,1.55fr) minmax(330px,.8fr);
  gap:12px;
  margin-bottom:12px;
}

.panel{
  padding:18px;
  border-radius:var(--radius);
  background:linear-gradient(145deg,rgba(19,20,24,.8),rgba(12,13,16,.8));
  border:1px solid var(--line);
}

.panel-head{
  display:flex;
  align-items:center;
  justify-content:space-between;
  margin-bottom:17px;
}

.panel-title{
  font-size:11px;
  font-weight:650;
  letter-spacing:.02em;
}

.panel-meta{
  color:var(--muted2);
  font-size:9px;
}

/* ACTIVITY */

.activity{
  min-height:310px;
}

.event{
  display:grid;
  grid-template-columns:55px 7px 1fr;
  align-items:start;
  gap:10px;
  padding:10px 0;
  border-bottom:1px solid rgba(255,255,255,.035);
}

.event:last-child{border-bottom:0}

.event-time{
  color:#555861;
  font-size:9px;
  font-variant-numeric:tabular-nums;
  padding-top:2px;
}

.event-line{
  width:6px;
  height:6px;
  margin-top:4px;
  border-radius:50%;
  background:#6c6f78;
}

.event-line.green{background:var(--green);box-shadow:0 0 8px rgba(50,213,131,.4)}
.event-line.red{background:var(--red);box-shadow:0 0 8px rgba(255,59,48,.35)}
.event-line.yellow{background:var(--yellow)}

.event-text{
  color:#b7b9c0;
  font-size:11px;
  line-height:1.45;
}

.event-text strong{
  color:#f2f2f3;
  font-weight:550;
}

.event-text .green{color:var(--green)}
.event-text .red{color:var(--red2)}
.event-text .yellow{color:var(--yellow)}

.empty{
  display:flex;
  align-items:center;
  justify-content:center;
  min-height:150px;
  color:var(--muted2);
  font-size:11px;
}

/* AI CORE */

.core{
  display:flex;
  flex-direction:column;
  gap:1px;
}

.core-row{
  display:flex;
  justify-content:space-between;
  align-items:center;
  padding:11px 0;
  border-bottom:1px solid rgba(255,255,255,.035);
}

.core-row:last-child{border-bottom:0}

.core-label{
  color:var(--muted);
  font-size:10px;
}

.core-value{
  color:#e6e6e8;
  font-size:10px;
  font-weight:550;
}

.online{
  color:var(--green);
  display:flex;
  align-items:center;
  gap:5px;
}

.mini-dot{
  width:5px;
  height:5px;
  border-radius:50%;
  background:currentColor;
}

.mode-title{
  color:var(--muted2);
  font-size:9px;
  text-transform:uppercase;
  letter-spacing:.1em;
  margin:15px 0 7px;
}

.modes{
  display:grid;
  grid-template-columns:repeat(5,1fr);
  gap:4px;
}

.mode{
  border:1px solid var(--line);
  background:rgba(255,255,255,.025);
  border-radius:7px;
  padding:7px 3px;
  text-align:center;
  color:#737680;
  font-size:8px;
  font-weight:700;
  cursor:pointer;
  transition:.15s;
}

.mode:hover{
  background:rgba(255,255,255,.05);
  color:#aaa;
}

.mode.active{
  color:#fff;
  background:rgba(255,59,48,.09);
  border-color:rgba(255,59,48,.28);
}

/* BOT */

.bot-card{
  margin-bottom:12px;
}

.bot-row{
  display:flex;
  align-items:center;
  justify-content:space-between;
  gap:15px;
}

.bot-info{
  display:flex;
  align-items:center;
  gap:11px;
}

.bot-icon{
  width:38px;
  height:38px;
  border-radius:11px;
  display:flex;
  align-items:center;
  justify-content:center;
  background:rgba(50,213,131,.08);
  color:var(--green);
  border:1px solid rgba(50,213,131,.12);
}

.bot-name{
  font-size:12px;
  font-weight:600;
}

.bot-description{
  color:var(--muted2);
  font-size:9px;
  margin-top:3px;
}

.toggle{
  width:43px;
  height:24px;
  border:0;
  border-radius:99px;
  background:#292b31;
  padding:3px;
  transition:.2s;
}

.toggle span{
  display:block;
  width:18px;
  height:18px;
  border-radius:50%;
  background:#777b84;
  transition:.2s;
}

.toggle.on{
  background:rgba(50,213,131,.25);
}

.toggle.on span{
  transform:translateX(19px);
  background:var(--green);
  box-shadow:0 0 12px rgba(50,213,131,.4);
}

.bot-services{
  display:grid;
  grid-template-columns:repeat(4,1fr);
  gap:7px;
  margin-top:16px;
}

.service{
  padding:10px;
  border-radius:9px;
  border:1px solid var(--line);
  background:rgba(255,255,255,.018);
}

.service-name{
  color:var(--muted);
  font-size:8px;
}

.service-state{
  display:flex;
  align-items:center;
  gap:5px;
  color:var(--green);
  font-size:9px;
  margin-top:4px;
}

/* PAGE VIEWS */

.view{display:none}
.view.active{display:block}

.section-heading{
  display:flex;
  align-items:center;
  justify-content:space-between;
  margin-bottom:17px;
}

.section-heading h2{
  font-size:18px;
  font-weight:620;
  letter-spacing:-.03em;
}

.section-heading p{
  color:var(--muted);
  font-size:10px;
  margin-top:4px;
}

.search{
  width:230px;
  padding:9px 11px;
  border:1px solid var(--line);
  background:rgba(255,255,255,.025);
  border-radius:9px;
  color:#fff;
  outline:0;
  font-size:10px;
}

.search:focus{
  border-color:var(--line2);
}

.table-card{
  overflow:hidden;
}

.table-scroll{
  overflow-x:auto;
}

table{
  width:100%;
  border-collapse:collapse;
  min-width:700px;
}

th{
  padding:11px 14px;
  text-align:left;
  color:#555861;
  font-size:8px;
  font-weight:700;
  text-transform:uppercase;
  letter-spacing:.1em;
  border-bottom:1px solid var(--line);
}

td{
  padding:12px 14px;
  color:#aeb0b7;
  font-size:10px;
  border-bottom:1px solid rgba(255,255,255,.035);
}

tbody tr{
  transition:.12s;
  cursor:pointer;
}

tbody tr:hover{
  background:rgba(255,255,255,.025);
}

.client-name{
  color:#eee;
  font-weight:550;
}

.client-id{
  color:#575a63;
  font-variant-numeric:tabular-nums;
}

.badge{
  display:inline-flex;
  align-items:center;
  padding:4px 7px;
  border-radius:5px;
  font-size:8px;
  font-weight:700;
  text-transform:uppercase;
  letter-spacing:.04em;
}

.badge-casual{color:#9ba0a9;background:rgba(255,255,255,.055)}
.badge-hard{color:#ff726a;background:rgba(255,59,48,.09)}
.badge-analyst{color:#91b7ff;background:rgba(110,168,254,.09)}
.badge-retention{color:#f5c85b;background:rgba(245,185,66,.09)}
.badge-agent{color:#c0a9ff;background:rgba(167,139,250,.09)}

.tag{
  display:inline-block;
  padding:3px 5px;
  margin-right:3px;
  border-radius:4px;
  color:#777a84;
  background:rgba(255,255,255,.035);
  font-size:8px;
}

/* DRAWER */

.overlay{
  position:fixed;
  inset:0;
  z-index:80;
  display:none;
  background:rgba(0,0,0,.62);
  backdrop-filter:blur(7px);
}

.overlay.active{display:block}

.drawer{
  position:fixed;
  z-index:90;
  top:0;
  right:0;
  width:min(560px,100%);
  height:100vh;
  background:#0b0c0f;
  border-left:1px solid var(--line2);
  box-shadow:-30px 0 100px rgba(0,0,0,.5);
  transform:translateX(100%);
  transition:.28s cubic-bezier(.2,.8,.2,1);
  overflow-y:auto;
}

.drawer.active{transform:translateX(0)}

.drawer-head{
  position:sticky;
  top:0;
  z-index:2;
  display:flex;
  justify-content:space-between;
  align-items:center;
  padding:19px;
  background:rgba(11,12,15,.9);
  border-bottom:1px solid var(--line);
  backdrop-filter:blur(20px);
}

.drawer-title{
  font-size:15px;
  font-weight:650;
}

.drawer-sub{
  color:var(--muted2);
  font-size:9px;
  margin-top:3px;
}

.drawer-body{
  padding:19px;
}

.profile{
  display:grid;
  grid-template-columns:1fr 1fr;
  gap:8px;
  margin-bottom:16px;
}

.profile-cell{
  padding:11px;
  border:1px solid var(--line);
  border-radius:9px;
  background:rgba(255,255,255,.02);
}

.profile-label{
  color:#555861;
  font-size:8px;
  text-transform:uppercase;
  letter-spacing:.08em;
}

.profile-value{
  margin-top:5px;
  color:#e4e4e6;
  font-size:11px;
  font-weight:550;
}

.drawer-section{
  margin-top:18px;
}

.drawer-section-title{
  color:#656872;
  font-size:9px;
  text-transform:uppercase;
  letter-spacing:.1em;
  font-weight:700;
  margin-bottom:8px;
}

.message{
  padding:9px 11px;
  margin:5px 0;
  border-radius:9px;
  font-size:10px;
  line-height:1.45;
  white-space:pre-wrap;
  word-break:break-word;
}

.message.user{
  background:rgba(255,255,255,.035);
  border-left:2px solid #676a74;
  color:#c8c9ce;
}

.message.assistant{
  background:rgba(255,59,48,.045);
  border-left:2px solid var(--red);
  color:#d7d7db;
}

.event-small{
  padding:8px 0;
  color:#858791;
  font-size:9px;
  border-bottom:1px solid rgba(255,255,255,.035);
}

.controls{
  display:flex;
  flex-wrap:wrap;
  gap:7px;
}

.control-btn{
  border:1px solid var(--line);
  background:rgba(255,255,255,.035);
  color:#aaa;
  border-radius:7px;
  padding:8px 10px;
  font-size:9px;
}

.control-btn:hover{
  color:#fff;
  background:rgba(255,255,255,.07);
}

.control-btn.danger{
  color:#ff726a;
}

/* MODAL */

.modal{
  position:fixed;
  inset:0;
  z-index:100;
  display:none;
  align-items:center;
  justify-content:center;
  padding:20px;
  background:rgba(0,0,0,.68);
  backdrop-filter:blur(10px);
}

.modal.active{display:flex}

.modal-box{
  width:min(480px,100%);
  border:1px solid var(--line2);
  border-radius:17px;
  background:#101115;
  box-shadow:var(--shadow);
  padding:20px;
}

.modal-head{
  display:flex;
  align-items:center;
  justify-content:space-between;
  margin-bottom:16px;
}

.modal-head h3{
  font-size:15px;
  font-weight:620;
}

.close{
  border:0;
  background:none;
  color:#686b74;
  font-size:20px;
}

.field{
  margin-bottom:11px;
}

.field label{
  display:block;
  color:#666972;
  font-size:8px;
  text-transform:uppercase;
  letter-spacing:.09em;
  margin-bottom:5px;
}

.field input,.field select{
  width:100%;
  padding:9px 10px;
  border:1px solid var(--line);
  border-radius:8px;
  outline:0;
  background:rgba(255,255,255,.035);
  color:#fff;
  font-size:10px;
}

.btn-row{
  display:flex;
  gap:7px;
  justify-content:flex-end;
  margin-top:16px;
}

.secondary-btn{
  border:1px solid var(--line);
  border-radius:8px;
  padding:8px 12px;
  color:#aaa;
  background:rgba(255,255,255,.035);
  font-size:10px;
}

.danger-btn{
  border:1px solid rgba(255,59,48,.25);
  border-radius:8px;
  padding:8px 12px;
  color:#ff7770;
  background:rgba(255,59,48,.08);
  font-size:10px;
}

/* TOAST */

.toast{
  position:fixed;
  right:20px;
  bottom:20px;
  z-index:200;
  padding:11px 14px;
  border:1px solid var(--line2);
  border-radius:10px;
  background:rgba(18,19,23,.94);
  box-shadow:0 15px 50px rgba(0,0,0,.4);
  color:#ddd;
  font-size:10px;
  transform:translateY(20px);
  opacity:0;
  pointer-events:none;
  transition:.2s;
}

.toast.show{
  transform:translateY(0);
  opacity:1;
}

/* COMMAND */

.command{
  width:min(540px,100%);
}

.command-search{
  width:100%;
  border:0;
  outline:0;
  background:none;
  color:#fff;
  font-size:13px;
  padding:4px 0 12px;
  border-bottom:1px solid var(--line);
}

.command-list{
  margin-top:8px;
}

.command-item{
  display:flex;
  align-items:center;
  gap:10px;
  padding:9px;
  border-radius:7px;
  color:#aaa;
  font-size:10px;
  cursor:pointer;
}

.command-item:hover{
  background:rgba(255,255,255,.05);
  color:#fff;
}

/* MODES */

.mode-grid{
  display:grid;
  grid-template-columns:repeat(auto-fit,minmax(210px,1fr));
  gap:10px;
}

.mode-card{
  padding:16px;
  border:1px solid var(--line);
  border-radius:13px;
  background:rgba(255,255,255,.02);
  transition:.18s;
}

.mode-card:hover{
  border-color:var(--line2);
  transform:translateY(-1px);
}

.mode-card.active{
  border-color:rgba(255,59,48,.25);
  background:linear-gradient(145deg,rgba(255,59,48,.06),rgba(255,255,255,.02));
}

.mode-card-name{
  font-size:12px;
  font-weight:650;
}

.mode-card-model{
  color:var(--red2);
  font-size:9px;
  margin-top:5px;
}

.mode-card-desc{
  color:var(--muted);
  font-size:9px;
  line-height:1.5;
  margin-top:9px;
}

.mode-card-status{
  color:var(--green);
  font-size:8px;
  margin-top:14px;
  text-transform:uppercase;
  letter-spacing:.08em;
}

/* SECURITY */

.security-grid{
  display:grid;
  grid-template-columns:repeat(3,1fr);
  gap:10px;
}

.security-item{
  padding:16px;
  border:1px solid var(--line);
  border-radius:12px;
  background:rgba(255,255,255,.02);
}

.security-item-label{
  color:var(--muted);
  font-size:9px;
}

.security-item-status{
  display:flex;
  align-items:center;
  gap:6px;
  color:var(--green);
  font-size:11px;
  font-weight:550;
  margin-top:8px;
}

/* RESPONSIVE */

@media(max-width:1200px){
  .kpis{grid-template-columns:repeat(3,1fr)}
  .grid-main{grid-template-columns:1fr}
}

@media(max-width:900px){
  .sidebar{width:65px;padding:20px 8px}
  .brand-title,.brand-sub,.nav-label,.nav-text,.nav-badge,.system-meta{display:none}
  .brand{justify-content:center;padding-left:0;padding-right:0}
  .nav-item{justify-content:center;padding:10px}
  .system-card{display:flex;justify-content:center}
  .main{width:calc(100% - 65px);margin-left:65px}
  .content{padding:20px}
  .security-grid{grid-template-columns:1fr 1fr}
}

@media(max-width:650px){
  .topbar{padding:0 15px}
  .content{padding:15px}
  .hero{align-items:flex-start;flex-direction:column}
  .hero-right{width:100%}
  .kpis{grid-template-columns:1fr 1fr}
  .kpi:last-child{grid-column:span 2}
  .bot-services{grid-template-columns:1fr 1fr}
  .security-grid{grid-template-columns:1fr}
  .search{width:150px}
}

@media(max-width:430px){
  .kpis{grid-template-columns:1fr}
  .kpi:last-child{grid-column:auto}
  .page-context{display:none}
}

/* ============================================================
   VALERIA — VISUAL POLISH / MOTION SYSTEM
============================================================ */
/* Global motion */
* {
  -webkit-tap-highlight-color: transparent;
}
button,
.nav-item,
.icon-btn,
.card,
.kpi,
.system-card,
.toast {
  will-change: transform, opacity;
}
/* Smooth buttons */
button {
  transition:
    transform .16s cubic-bezier(.2,.8,.2,1),
    opacity .16s ease,
    background-color .16s ease,
    border-color .16s ease,
    box-shadow .2s ease;
}
button:hover {
  transform: translateY(-1px);
}
button:active {
  transform: translateY(0) scale(.98);
}
/* Navigation */
.nav-item {
  transition:
    transform .18s cubic-bezier(.2,.8,.2,1),
    background-color .2s ease,
    color .2s ease,
    border-color .2s ease,
    box-shadow .2s ease;
}
.nav-item:hover {
  transform: translateX(2px);
}
.nav-item.active {
  transform: translateX(0);
}
/* Views */
.view.active {
  animation: valeriaViewIn .32s cubic-bezier(.2,.8,.2,1);
}
@keyframes valeriaViewIn {
  from {
    opacity: 0;
    transform: translateY(7px);
  }
  to {
    opacity: 1;
    transform: translateY(0);
  }
}
/* Cards */
.card,
.kpi,
.system-card {
  transition:
    transform .22s cubic-bezier(.2,.8,.2,1),
    border-color .22s ease,
    box-shadow .22s ease,
    background-color .22s ease;
}
.card:hover,
.kpi:hover {
  transform: translateY(-2px);
}
/* KPI values */
.kpi .kpi-value,
.core-value {
  transition:
    opacity .25s ease,
    transform .25s cubic-bezier(.2,.8,.2,1);
}
/* Live indicator */
.live .status-dot,
.status-dot {
  animation: valeriaLivePulse 2.2s ease-in-out infinite;
}
@keyframes valeriaLivePulse {
  0%, 100% {
    opacity: 1;
    transform: scale(1);
  }
  50% {
    opacity: .45;
    transform: scale(.82);
  }
}
/* Hero pulse */
.pulse {
  animation: valeriaHeroPulse 1.8s ease-in-out infinite;
}
@keyframes valeriaHeroPulse {
  0%, 100% {
    opacity: 1;
    transform: scale(1);
  }
  50% {
    opacity: .5;
    transform: scale(.72);
  }
}
/* Toast */
.toast {
  transform: translateY(8px);
  opacity: 0;
}
.toast.show {
  animation: valeriaToastIn .28s cubic-bezier(.2,.8,.2,1) forwards;
}
@keyframes valeriaToastIn {
  from {
    opacity: 0;
    transform: translateY(8px) scale(.98);
  }
  to {
    opacity: 1;
    transform: translateY(0) scale(1);
  }
}
/* Table/list rows */
tbody tr,
.message-row,
.activity-item,
.client-row {
  transition:
    background-color .18s ease,
    transform .18s ease,
    opacity .18s ease;
}
tbody tr:hover,
.message-row:hover,
.activity-item:hover,
.client-row:hover {
  transform: translateX(2px);
}
/* Inputs */
input,
textarea,
select {
  transition:
    border-color .18s ease,
    box-shadow .2s ease,
    background-color .18s ease;
}
/* Refresh button */
.icon-btn {
  transition:
    transform .2s cubic-bezier(.2,.8,.2,1),
    opacity .18s ease,
    background-color .18s ease;
}
.icon-btn:hover {
  transform: translateY(-1px) rotate(4deg);
}
.icon-btn:active {
  transform: scale(.94);
}
/* Respect reduced motion */
@media (prefers-reduced-motion: reduce) {
  *,
  *::before,
  *::after {
    animation-duration: .01ms !important;
    animation-iteration-count: 1 !important;
    transition-duration: .01ms !important;
    scroll-behavior: auto !important;
  }
}


/* ============================================================
   VALERIA — REALTIME EVENT MOTION
============================================================ */
@keyframes realtimeMessageIn {
  0% {
    opacity: 0;
    transform: translateY(-8px);
  }
  100% {
    opacity: 1;
    transform: translateY(0);
  }
}
@keyframes realtimeHighlight {
  0% {
    box-shadow: 0 0 0 0 rgba(255,255,255,.16);
  }
  45% {
    box-shadow: 0 0 0 5px rgba(255,255,255,.06);
  }
  100% {
    box-shadow: 0 0 0 0 rgba(255,255,255,0);
  }
}
.realtime-new {
  animation:
    realtimeMessageIn .32s cubic-bezier(.2,.8,.2,1),
    realtimeHighlight 1.2s ease-out;
}
.realtime-pulse {
  animation: realtimeHighlight 1.1s ease-out;
}
@keyframes realtimeBadge {
  0% {
    transform: scale(1);
  }
  35% {
    transform: scale(1.08);
  }
  100% {
    transform: scale(1);
  }
}
.realtime-badge-pulse {
  animation: realtimeBadge .45s cubic-bezier(.2,.8,.2,1);
}


/* ============================================================
   VALERIA — PREMIUM MOTION LAYER
   Frontend only. No backend logic changes.
   ============================================================ */
:root{
  --motion-fast: .16s;
  --motion-normal: .24s;
  --motion-smooth: cubic-bezier(.22,.8,.24,1);
  --motion-spring: cubic-bezier(.2,.9,.25,1.15);
}
/* ---------- Global ---------- */
*{
  -webkit-tap-highlight-color: transparent;
}
button,
.nav-item,
.icon-btn,
.card,
.kpi,
.mode,
tr,
.badge,
.live{
  transition:
    transform var(--motion-normal) var(--motion-smooth),
    opacity var(--motion-normal) ease,
    background-color var(--motion-normal) ease,
    border-color var(--motion-normal) ease,
    box-shadow var(--motion-normal) ease,
    color var(--motion-normal) ease;
}
button{
  will-change: transform;
}
button:active{
  transform: scale(.975);
}
/* ---------- Navigation ---------- */
.nav-item{
  transform: translateX(0);
}
.nav-item:hover{
  transform: translateX(2px);
}
.nav-item.active{
  transform: translateX(2px);
}
/* ---------- Cards ---------- */
.card,
.kpi,
.mode{
  transform: translateY(0);
}
.card:hover,
.kpi:hover,
.mode:hover{
  transform: translateY(-2px);
}
/* ---------- Tables ---------- */
tbody tr{
  animation: rowAppear .28s var(--motion-smooth) both;
}
tbody tr:hover{
  transform: translateX(2px);
}
/* ---------- Views ---------- */
.view.active{
  animation: viewEnter .32s var(--motion-smooth) both;
}
/* ---------- Toast ---------- */
.toast{
  transform: translateY(10px) scale(.97);
  opacity: 0;
  filter: blur(2px);
}
.toast.show{
  transform: translateY(0) scale(1);
  opacity: 1;
  filter: blur(0);
}
/* ---------- LIVE ---------- */
.live{
  will-change: transform, opacity;
}
.live.realtime-pulse{
  animation: realtimeLivePulse 1.15s var(--motion-smooth);
}
/* ---------- Realtime rows ---------- */
.realtime-message-in{
  animation:
    realtimeMessageIn .32s var(--motion-smooth) both,
    realtimeHighlight 1.2s ease-out;
}
.realtime-highlight{
  animation: realtimeHighlight 1.1s ease-out;
}
/* ---------- Keyframes ---------- */
@keyframes viewEnter{
  from{
    opacity:0;
    transform:translateY(5px);
  }
  to{
    opacity:1;
    transform:translateY(0);
  }
}
@keyframes rowAppear{
  from{
    opacity:0;
    transform:translateY(4px);
  }
  to{
    opacity:1;
    transform:translateY(0);
  }
}
@keyframes realtimeLivePulse{
  0%{
    transform:scale(1);
  }
  35%{
    transform:scale(1.035);
  }
  100%{
    transform:scale(1);
  }
}
/* ---------- Accessibility ---------- */
@media (prefers-reduced-motion: reduce){
  *,
  *::before,
  *::after{
    animation-duration:.01ms !important;
    animation-iteration-count:1 !important;
    transition-duration:.01ms !important;
    scroll-behavior:auto !important;
  }
}


/* ============================================================
   SMOOTH DATA MOTION
   ============================================================ */
.kpi-value{
  font-variant-numeric: tabular-nums;
  will-change: contents;
}
.kpi.realtime-kpi-active{
  animation: kpiSoftImpact .55s cubic-bezier(.2,.8,.2,1);
}
.realtime-row-new{
  animation:
    realtimeRowEnter .38s cubic-bezier(.2,.8,.2,1) both,
    realtimeRowGlow 1.4s ease-out;
}
@keyframes kpiSoftImpact{
  0%{
    transform:translateY(0);
  }
  35%{
    transform:translateY(-2px);
  }
  100%{
    transform:translateY(0);
  }
}
@keyframes realtimeRowEnter{
  from{
    opacity:0;
    transform:translateY(-5px);
  }
  to{
    opacity:1;
    transform:translateY(0);
  }
}
@keyframes realtimeRowGlow{
  0%{
    background-color:rgba(255,255,255,.07);
  }
  100%{
    background-color:transparent;
  }
}


/* ============================================================
   VALERIA VISUAL POLISH v1
   ============================================================ */
:root{
  --ease-smooth:cubic-bezier(.22,1,.36,1);
  --ease-soft:cubic-bezier(.2,.8,.2,1);
}
/* Smooth global rendering */
html{
  scroll-behavior:smooth;
}
*{
  -webkit-tap-highlight-color:transparent;
}
button,
.nav-item,
.card,
.kpi,
.secondary-btn,
.icon-btn,
.mode,
.table-card,
.system-card,
.security-item{
  transition:
    transform .22s var(--ease-soft),
    background-color .22s ease,
    border-color .22s ease,
    box-shadow .22s ease,
    opacity .22s ease;
}
/* Cards */
.card,
.kpi,
.table-card,
.system-card,
.security-item{
  will-change:transform;
}
.card:hover,
.kpi:hover,
.security-item:hover{
  transform:translateY(-2px);
}
/* Buttons */
.secondary-btn:active,
.icon-btn:active,
button:active{
  transform:scale(.97);
}
.secondary-btn:hover,
.icon-btn:hover{
  transform:translateY(-1px);
}
/* Navigation */
.nav-item{
  position:relative;
  overflow:hidden;
}
.nav-item::after{
  content:"";
  position:absolute;
  inset:0;
  background:linear-gradient(
    90deg,
    transparent,
    rgba(255,255,255,.035),
    transparent
  );
  transform:translateX(-100%);
  transition:transform .55s var(--ease-smooth);
  pointer-events:none;
}
.nav-item:hover::after{
  transform:translateX(100%);
}
/* View transitions */
.view{
  opacity:0;
  transform:translateY(7px);
  transition:
    opacity .28s var(--ease-smooth),
    transform .32s var(--ease-smooth);
}
.view.active{
  display:block;
  opacity:1;
  transform:translateY(0);
  animation:valeriaViewIn .36s var(--ease-smooth);
}
@keyframes valeriaViewIn{
  from{
    opacity:0;
    transform:translateY(8px);
  }
  to{
    opacity:1;
    transform:translateY(0);
  }
}
/* KPI */
.kpi.realtime-kpi-active{
  animation:
    kpiSoftPulse .7s var(--ease-soft);
}
@keyframes kpiSoftPulse{
  0%{
    transform:translateY(0) scale(1);
  }
  45%{
    transform:translateY(-3px) scale(1.012);
  }
  100%{
    transform:translateY(0) scale(1);
  }
}
/* Realtime glow */
.realtime-highlight{
  animation:realtimeGlow 1.15s var(--ease-soft);
}
@keyframes realtimeGlow{
  0%{
    box-shadow:0 0 0 rgba(255,255,255,0);
  }
  25%{
    box-shadow:0 0 24px rgba(255,255,255,.09);
  }
  100%{
    box-shadow:0 0 0 rgba(255,255,255,0);
  }
}
/* Rows */
.realtime-message-in tr,
.realtime-message-in .message,
.realtime-message-in .client-row{
  animation:valeriaRowIn .34s var(--ease-smooth) both;
}
@keyframes valeriaRowIn{
  from{
    opacity:.35;
    transform:translateY(5px);
  }
  to{
    opacity:1;
    transform:translateY(0);
  }
}
/* Drawer */
.drawer{
  transition:
    transform .38s var(--ease-smooth),
    opacity .28s ease,
    box-shadow .38s ease;
}
.overlay{
  transition:
    opacity .32s ease,
    backdrop-filter .32s ease;
}
/* Toast */
.toast{
  animation:toastIn .32s var(--ease-smooth);
}
@keyframes toastIn{
  from{
    opacity:0;
    transform:translateY(8px) scale(.97);
  }
  to{
    opacity:1;
    transform:translateY(0) scale(1);
  }
}
/* Tables */
tbody tr{
  transition:
    background-color .18s ease,
    transform .18s ease;
}
tbody tr:hover{
  transform:translateX(2px);
}
/* Loading / empty states */
.empty{
  animation:emptyFade .35s ease both;
}
@keyframes emptyFade{
  from{opacity:0}
  to{opacity:1}
}
/* Scrollbars */
*{
  scrollbar-width:thin;
  scrollbar-color:rgba(255,255,255,.14) transparent;
}
*::-webkit-scrollbar{
  width:7px;
  height:7px;
}
*::-webkit-scrollbar-track{
  background:transparent;
}
*::-webkit-scrollbar-thumb{
  background:rgba(255,255,255,.14);
  border-radius:999px;
}
*::-webkit-scrollbar-thumb:hover{
  background:rgba(255,255,255,.22);
}
/* Respect accessibility */
@media(prefers-reduced-motion:reduce){
  *,
  *::before,
  *::after{
    animation-duration:.01ms !important;
    animation-iteration-count:1 !important;
    transition-duration:.01ms !important;
    scroll-behavior:auto !important;
  }
}


/* ============================================================
   VALERIA UI — SMOOTHNESS / MOTION / PREMIUM POLISH
   ============================================================ */
:root{
  --motion-fast:.16s;
  --motion:.24s;
  --motion-slow:.38s;
  --ease:cubic-bezier(.2,.8,.2,1);
}
/* ---------- GLOBAL ---------- */
*{
  -webkit-tap-highlight-color:transparent;
}
html{
  scroll-behavior:smooth;
}
body{
  overflow-x:hidden;
}
button,
.nav-item,
.card,
.kpi,
.table-card,
.system-card,
.security-item,
.mode,
.icon-btn,
.secondary-btn,
.close,
.client-row,
tr{
  transition:
    transform var(--motion) var(--ease),
    opacity var(--motion) ease,
    background-color var(--motion) ease,
    border-color var(--motion) ease,
    box-shadow var(--motion) var(--ease),
    color var(--motion) ease;
}
/* ---------- VIEWS ---------- */
.view{
  opacity:0;
  transform:translateY(7px);
  pointer-events:none;
}
.view.active{
  display:block;
  opacity:1;
  transform:translateY(0);
  pointer-events:auto;
  animation:valeriaViewIn .34s var(--ease) both;
}
@keyframes valeriaViewIn{
  from{
    opacity:0;
    transform:translateY(9px);
  }
  to{
    opacity:1;
    transform:translateY(0);
  }
}
/* ---------- CARDS ---------- */
.card,
.kpi,
.system-card,
.security-item,
.mode{
  will-change:transform;
}
.card:hover{
  transform:translateY(-2px);
  box-shadow:
    0 12px 35px rgba(0,0,0,.08);
}
.kpi:hover{
  transform:translateY(-3px);
}
.security-item:hover,
.mode:hover{
  transform:translateY(-2px);
}
/* ---------- NAV ---------- */
.nav-item{
  position:relative;
  overflow:hidden;
}
.nav-item::after{
  content:"";
  position:absolute;
  inset:0;
  background:linear-gradient(
    90deg,
    transparent,
    rgba(255,255,255,.045),
    transparent
  );
  transform:translateX(-110%);
  transition:transform .55s var(--ease);
  pointer-events:none;
}
.nav-item:hover::after{
  transform:translateX(110%);
}
.nav-item:hover{
  transform:translateX(2px);
}
.nav-item.active{
  transform:translateX(3px);
}
/* ---------- BUTTONS ---------- */
button:not(:disabled){
  cursor:pointer;
}
button:not(:disabled):active{
  transform:scale(.97);
}
.icon-btn:hover{
  transform:translateY(-1px);
}
.secondary-btn:hover{
  transform:translateY(-1px);
}
/* ---------- TABLES ---------- */
table tbody tr{
  position:relative;
}
table tbody tr:hover{
  background:rgba(255,255,255,.025);
  transform:translateX(2px);
}
.table-scroll{
  scrollbar-width:thin;
}
/* ---------- TOAST ---------- */
.toast{
  transform:translateY(10px);
  opacity:0;
  transition:
    opacity .22s var(--ease),
    transform .32s var(--ease);
}
.toast.show{
  opacity:1;
  transform:translateY(0);
}
/* ---------- DRAWER ---------- */
.overlay{
  transition:
    opacity .28s ease,
    backdrop-filter .28s ease;
}
.drawer{
  transition:
    transform .38s var(--ease),
    opacity .25s ease;
  will-change:transform;
}
/* ---------- MODALS ---------- */
.modal{
  transition:
    opacity .25s ease,
    visibility .25s ease;
}
.modal-box{
  transition:
    transform .35s var(--ease),
    opacity .25s ease;
}
.modal:not(.show) .modal-box{
  transform:translateY(12px) scale(.985);
  opacity:0;
}
.modal.show .modal-box{
  transform:translateY(0) scale(1);
  opacity:1;
}
/* ---------- LIVE INDICATOR ---------- */
.live,
.status-dot,
.pulse{
  will-change:transform,opacity;
}
.status-dot,
.pulse{
  animation:valeriaStatusPulse 2s ease-in-out infinite;
}
@keyframes valeriaStatusPulse{
  0%,100%{
    opacity:1;
    transform:scale(1);
  }
  50%{
    opacity:.55;
    transform:scale(.86);
  }
}
/* ---------- HERO ---------- */
.hero{
  animation:heroIn .5s var(--ease) both;
}
@keyframes heroIn{
  from{
    opacity:0;
    transform:translateY(10px);
  }
  to{
    opacity:1;
    transform:none;
  }
}
/* ---------- KPI ---------- */
.kpi-value{
  font-variant-numeric:tabular-nums;
}
.realtime-kpi-active{
  animation:kpiSoftPulse .65s var(--ease);
}
@keyframes kpiSoftPulse{
  0%{
    transform:scale(1);
  }
  45%{
    transform:scale(1.018);
  }
  100%{
    transform:scale(1);
  }
}
/* ---------- REALTIME ROW ---------- */
.realtime-message-in{
  animation:realtimeRowIn .42s var(--ease);
}
@keyframes realtimeRowIn{
  from{
    opacity:.35;
    transform:translateY(5px);
  }
  to{
    opacity:1;
    transform:none;
  }
}
.realtime-highlight{
  animation:realtimeHighlightSoft 1.1s ease-out;
}
@keyframes realtimeHighlightSoft{
  0%{
    box-shadow:0 0 0 0 rgba(255,255,255,.14);
  }
  100%{
    box-shadow:0 0 0 14px rgba(255,255,255,0);
  }
}
/* ---------- SKELETON ---------- */
.valeria-loading{
  position:relative;
  overflow:hidden;
}
.valeria-loading::after{
  content:"";
  position:absolute;
  inset:0;
  background:linear-gradient(
    90deg,
    transparent,
    rgba(255,255,255,.055),
    transparent
  );
  transform:translateX(-100%);
  animation:valeriaShimmer 1.25s infinite;
}
@keyframes valeriaShimmer{
  100%{
    transform:translateX(100%);
  }
}
/* ---------- FOCUS ---------- */
button:focus-visible,
input:focus-visible,
select:focus-visible,
textarea:focus-visible{
  outline:2px solid rgba(255,255,255,.22);
  outline-offset:2px;
}
/* ---------- MOBILE ---------- */
@media(max-width:650px){
  .view.active{
    animation-duration:.26s;
  }
  .card:hover,
  .kpi:hover,
  .security-item:hover,
  .mode:hover{
    transform:none;
  }
  table tbody tr:hover{
    transform:none;
  }
}
/* ---------- ACCESSIBILITY ---------- */
@media(prefers-reduced-motion:reduce){
  *,
  *::before,
  *::after{
    animation-duration:.001ms !important;
    animation-iteration-count:1 !important;
    transition-duration:.001ms !important;
    scroll-behavior:auto !important;
  }
}


/* ============================================================
   VALERIA — PREMIUM UI MOTION LAYER
   ============================================================ */
:root{
  --motion-fast:.16s;
  --motion-normal:.24s;
  --motion-smooth:.38s;
  --ease:cubic-bezier(.2,.8,.2,1);
}

/* ---------- GLOBAL ---------- */
*{
  -webkit-tap-highlight-color:transparent;
}
html{
  scroll-behavior:smooth;
}
body{
  text-rendering:optimizeLegibility;
}
button,
input,
select,
textarea{
  transition:
    background var(--motion-normal) var(--ease),
    border-color var(--motion-normal) var(--ease),
    color var(--motion-normal) var(--ease),
    box-shadow var(--motion-normal) var(--ease),
    transform var(--motion-fast) var(--ease),
    opacity var(--motion-normal) var(--ease);
}
button{
  cursor:pointer;
}
button:active{
  transform:scale(.97);
}
button:focus-visible,
input:focus-visible,
select:focus-visible,
textarea:focus-visible{
  outline:none;
  box-shadow:0 0 0 3px rgba(255,255,255,.07);
}

/* ---------- APP ---------- */
.app{
  animation:uiPageIn .42s var(--ease) both;
}
@keyframes uiPageIn{
  from{
    opacity:0;
    transform:translateY(5px);
  }
  to{
    opacity:1;
    transform:none;
  }
}

/* ---------- SIDEBAR ---------- */
.sidebar{
  transition:
    width var(--motion-smooth) var(--ease),
    background var(--motion-normal) var(--ease),
    border-color var(--motion-normal) var(--ease);
}
.brand{
  transition:transform var(--motion-normal) var(--ease);
}
.brand:hover{
  transform:translateX(2px);
}
.logo{
  transition:
    transform var(--motion-normal) var(--ease),
    box-shadow var(--motion-normal) var(--ease);
}
.logo:hover{
  transform:rotate(-3deg) scale(1.04);
}
.nav-item{
  position:relative;
  overflow:hidden;
}
.nav-item::before{
  content:"";
  position:absolute;
  inset:0;
  background:linear-gradient(
    90deg,
    rgba(255,255,255,.055),
    transparent
  );
  opacity:0;
  transition:opacity var(--motion-normal) var(--ease);
}
.nav-item:hover::before,
.nav-item.active::before{
  opacity:1;
}
.nav-item:hover{
  transform:translateX(2px);
}
.nav-item.active{
  transform:translateX(3px);
}

/* ---------- TOPBAR ---------- */
.topbar{
  transition:
    background var(--motion-normal) var(--ease),
    border-color var(--motion-normal) var(--ease);
}
.top-actions{
  animation:topActionsIn .5s var(--ease) both;
}
@keyframes topActionsIn{
  from{
    opacity:0;
    transform:translateY(-5px);
  }
  to{
    opacity:1;
    transform:none;
  }
}
.icon-btn{
  position:relative;
  overflow:hidden;
}
.icon-btn:hover{
  transform:translateY(-1px);
}
.icon-btn:active{
  transform:scale(.94);
}

/* ---------- VIEWS ---------- */
.view{
  animation:none;
}
.view.active{
  animation:viewEnter .34s var(--ease) both;
}
@keyframes viewEnter{
  from{
    opacity:0;
    transform:translateY(7px);
  }
  to{
    opacity:1;
    transform:none;
  }
}

/* ---------- HERO ---------- */
.hero{
  transition:
    transform var(--motion-smooth) var(--ease),
    border-color var(--motion-normal) var(--ease),
    box-shadow var(--motion-smooth) var(--ease);
}
.hero:hover{
  transform:translateY(-1px);
}

/* ---------- CARDS ---------- */
.card,
.kpi,
.system-card,
.security-item,
.mode,
.activity-item{
  transition:
    transform var(--motion-normal) var(--ease),
    border-color var(--motion-normal) var(--ease),
    background var(--motion-normal) var(--ease),
    box-shadow var(--motion-normal) var(--ease);
}
.card:hover{
  transform:translateY(-1px);
}
.kpi:hover{
  transform:translateY(-2px);
}
.security-item:hover,
.mode:hover{
  transform:translateY(-1px);
}

/* ---------- KPI ---------- */
.kpi-value{
  font-variant-numeric:tabular-nums;
  will-change:contents;
}
.kpi.realtime-kpi-active{
  animation:kpiSoftPulse .65s var(--ease);
}
@keyframes kpiSoftPulse{
  0%{
    transform:scale(1);
  }
  35%{
    transform:scale(1.018);
  }
  100%{
    transform:scale(1);
  }
}

/* ---------- TABLES ---------- */
.table-scroll{
  scrollbar-width:thin;
  scrollbar-color:rgba(255,255,255,.12) transparent;
}
table tbody tr{
  transition:
    background var(--motion-normal) var(--ease),
    transform var(--motion-fast) var(--ease),
    opacity var(--motion-normal) var(--ease);
}
table tbody tr:hover{
  transform:translateX(2px);
}
table tbody tr.realtime-row-enter{
  animation:realtimeRowEnter .42s var(--ease) both;
}
@keyframes realtimeRowEnter{
  from{
    opacity:0;
    transform:translateY(-5px);
  }
  to{
    opacity:1;
    transform:none;
  }
}

/* ---------- REALTIME ---------- */
.live{
  transition:
    transform var(--motion-normal) var(--ease),
    opacity var(--motion-normal) var(--ease);
}
.realtime-pulse{
  animation:livePulse .75s var(--ease);
}
@keyframes livePulse{
  0%{
    transform:scale(1);
  }
  35%{
    transform:scale(1.045);
  }
  100%{
    transform:scale(1);
  }
}
.realtime-highlight{
  animation:realtimeHighlight 1.15s var(--ease);
}
@keyframes realtimeHighlight{
  0%{
    box-shadow:0 0 0 0 rgba(255,255,255,0);
  }
  30%{
    box-shadow:0 0 0 5px rgba(255,255,255,.055);
  }
  100%{
    box-shadow:0 0 0 0 rgba(255,255,255,0);
  }
}
.realtime-message-in{
  animation:realtimeMessageIn .36s var(--ease) both;
}
@keyframes realtimeMessageIn{
  from{
    opacity:.72;
    transform:translateY(-3px);
  }
  to{
    opacity:1;
    transform:none;
  }
}
.realtime-badge-pulse{
  animation:realtimeBadge .45s var(--ease);
}
@keyframes realtimeBadge{
  0%{
    transform:scale(1);
  }
  45%{
    transform:scale(1.08);
  }
  100%{
    transform:scale(1);
  }
}

/* ---------- DRAWER ---------- */
.overlay{
  transition:
    opacity var(--motion-smooth) var(--ease),
    visibility var(--motion-smooth) var(--ease);
}
.drawer{
  transition:
    transform var(--motion-smooth) var(--ease),
    box-shadow var(--motion-smooth) var(--ease);
  will-change:transform;
}
.drawer-head,
.drawer-body{
  animation:drawerContentIn .32s var(--ease) both;
}
@keyframes drawerContentIn{
  from{
    opacity:0;
    transform:translateX(8px);
  }
  to{
    opacity:1;
    transform:none;
  }
}

/* ---------- TOAST ---------- */
.toast{
  transform:translateY(10px);
  opacity:0;
  transition:
    opacity var(--motion-normal) var(--ease),
    transform var(--motion-normal) var(--ease);
}
.toast.show{
  transform:translateY(0);
}

/* ---------- BADGES ---------- */
.badge,
.nav-badge,
.live{
  transition:
    transform var(--motion-fast) var(--ease),
    opacity var(--motion-normal) var(--ease);
}

/* ---------- EMPTY / LOADING ---------- */
.empty{
  animation:emptyFade .3s var(--ease) both;
}
@keyframes emptyFade{
  from{
    opacity:0;
  }
  to{
    opacity:1;
  }
}

/* ---------- SCROLLBAR ---------- */
::-webkit-scrollbar{
  width:7px;
  height:7px;
}
::-webkit-scrollbar-track{
  background:transparent;
}
::-webkit-scrollbar-thumb{
  background:rgba(255,255,255,.11);
  border-radius:999px;
  transition:background .2s ease;
}
::-webkit-scrollbar-thumb:hover{
  background:rgba(255,255,255,.19);
}

/* ---------- MOBILE ---------- */
@media(max-width:650px){
  .view.active{
    animation:viewEnterMobile .28s var(--ease) both;
  }
  @keyframes viewEnterMobile{
    from{
      opacity:0;
      transform:translateY(4px);
    }
    to{
      opacity:1;
      transform:none;
    }
  }
  .card:hover,
  .kpi:hover,
  .security-item:hover,
  .mode:hover{
    transform:none;
  }
  table tbody tr:hover{
    transform:none;
  }
}

/* ---------- REDUCED MOTION ---------- */
@media(prefers-reduced-motion:reduce){
  *,
  *::before,
  *::after{
    animation-duration:.01ms !important;
    animation-iteration-count:1 !important;
    transition-duration:.01ms !important;
    scroll-behavior:auto !important;
  }
}



/* ============================================================
   VALERIA LIVE OPS v2 — REALTIME OPERATIONS LAYER
   ============================================================ */

:root{
  --live-green:#32d583;
  --live-red:#ff453a;
  --live-yellow:#ffd60a;
}

/* ---------- LIVE STATUS ---------- */

#realtimeStatus{
  position:relative;
  font-variant-numeric:tabular-nums;
  transition:
    color .22s ease,
    opacity .22s ease;
}

#realtimeStatus.live-state::before{
  content:"";
  display:inline-block;
  width:5px;
  height:5px;
  margin-right:5px;
  vertical-align:middle;
  border-radius:50%;
  background:var(--live-green);
  box-shadow:0 0 8px rgba(50,213,131,.55);
  animation:liveDotPulse 1.8s ease-in-out infinite;
}

#realtimeStatus.reconnecting-state::before{
  content:"";
  display:inline-block;
  width:5px;
  height:5px;
  margin-right:5px;
  vertical-align:middle;
  border-radius:50%;
  background:var(--live-yellow);
  animation:liveDotPulse .8s ease-in-out infinite;
}

#realtimeStatus.offline-state::before{
  content:"";
  display:inline-block;
  width:5px;
  height:5px;
  margin-right:5px;
  vertical-align:middle;
  border-radius:50%;
  background:var(--live-red);
}

@keyframes liveDotPulse{
  0%,100%{opacity:1;transform:scale(1)}
  50%{opacity:.45;transform:scale(.78)}
}

/* ---------- UNREAD BADGES ---------- */

.valeria-unread-badge{
  display:inline-flex;
  align-items:center;
  justify-content:center;
  min-width:16px;
  height:16px;
  padding:0 5px;
  margin-left:auto;
  border-radius:999px;
  background:rgba(255,69,58,.14);
  border:1px solid rgba(255,69,58,.22);
  color:#ff6b63;
  font-size:8px;
  font-weight:750;
  line-height:1;
  animation:unreadBadgeIn .24s cubic-bezier(.2,.8,.2,1);
}

@keyframes unreadBadgeIn{
  from{
    opacity:0;
    transform:scale(.72);
  }
  to{
    opacity:1;
    transform:scale(1);
  }
}

/* ---------- LIVE EVENT STACK ---------- */

#valeriaLiveEvents{
  position:fixed;
  right:18px;
  bottom:18px;
  z-index:9998;
  width:min(330px,calc(100vw - 36px));
  display:flex;
  flex-direction:column;
  gap:7px;
  pointer-events:none;
}

.valeria-live-event{
  display:grid;
  grid-template-columns:7px 1fr auto;
  gap:9px;
  align-items:start;
  padding:10px 11px;
  border:1px solid rgba(255,255,255,.075);
  border-radius:10px;
  background:rgba(15,16,19,.94);
  box-shadow:
    0 14px 45px rgba(0,0,0,.28),
    0 1px 0 rgba(255,255,255,.025) inset;
  backdrop-filter:blur(16px);
  animation:liveEventIn .3s cubic-bezier(.2,.8,.2,1) both;
}

.valeria-live-event.leaving{
  animation:liveEventOut .24s ease both;
}

.valeria-live-event-dot{
  width:6px;
  height:6px;
  margin-top:4px;
  border-radius:50%;
  background:#858892;
}

.valeria-live-event-dot.green{
  background:var(--live-green);
  box-shadow:0 0 8px rgba(50,213,131,.5);
}

.valeria-live-event-dot.red{
  background:var(--live-red);
  box-shadow:0 0 8px rgba(255,69,58,.45);
}

.valeria-live-event-dot.yellow{
  background:var(--live-yellow);
  box-shadow:0 0 8px rgba(255,214,10,.4);
}

.valeria-live-event-title{
  color:#f1f1f3;
  font-size:10px;
  font-weight:650;
}

.valeria-live-event-meta{
  margin-top:3px;
  color:#777a83;
  font-size:8px;
  line-height:1.35;
}

.valeria-live-event-time{
  color:#555861;
  font-size:8px;
  white-space:nowrap;
}

@keyframes liveEventIn{
  from{
    opacity:0;
    transform:translateY(10px) scale(.97);
  }
  to{
    opacity:1;
    transform:translateY(0) scale(1);
  }
}

@keyframes liveEventOut{
  from{
    opacity:1;
    transform:translateY(0) scale(1);
  }
  to{
    opacity:0;
    transform:translateY(6px) scale(.98);
  }
}

/* ---------- LAST EVENT ---------- */

.valeria-last-event{
  transition:
    opacity .25s ease,
    transform .25s cubic-bezier(.2,.8,.2,1);
}

.valeria-last-event.flash{
  animation:lastEventFlash .65s ease;
}

@keyframes lastEventFlash{
  0%{
    opacity:.55;
    transform:translateY(3px);
  }
  100%{
    opacity:1;
    transform:translateY(0);
  }
}

/* ---------- NEW DATA ---------- */

.valeria-new-data{
  animation:
    valeriaNewData .55s cubic-bezier(.2,.8,.2,1);
}

@keyframes valeriaNewData{
  0%{
    opacity:.45;
    transform:translateY(4px);
  }
  60%{
    opacity:1;
    transform:translateY(-1px);
  }
  100%{
    opacity:1;
    transform:translateY(0);
  }
}

/* ---------- MOBILE ---------- */

@media(max-width:800px){

  #valeriaLiveEvents{
    right:10px;
    bottom:10px;
    width:calc(100vw - 20px);
  }

  .kpis{
    grid-template-columns:repeat(2,minmax(0,1fr));
  }

  .grid-main{
    grid-template-columns:1fr;
  }

}

@media(max-width:520px){

  .kpis{
    grid-template-columns:1fr;
  }

  .valeria-live-event{
    padding:9px 10px;
  }

}

/* ---------- REDUCED MOTION ---------- */

@media(prefers-reduced-motion:reduce){

  #valeriaLiveEvents *,
  #realtimeStatus::before,
  .valeria-unread-badge{
    animation:none !important;
  }

}


/* =========================================================
   ARES TYPOGRAPHY SYSTEM
   ========================================================= */

:root{
  --font-ui:"Inter",-apple-system,BlinkMacSystemFont,"SF Pro Display",sans-serif;
  --font-display:"Manrope","Inter",-apple-system,BlinkMacSystemFont,sans-serif;
  --font-mono:"JetBrains Mono","SFMono-Regular",Consolas,monospace;
}

html,body,
button,input,select,textarea{
  font-family:var(--font-ui);
}

.brand-title,
h1,h2,h3,
.page-title,
.section-title,
.metric-value,
.card-title{
  font-family:var(--font-display);
}

.brand-title{
  font-weight:800;
  letter-spacing:-.025em;
}

.nav-item,
.nav-label,
button,
input,
select{
  font-family:var(--font-ui);
}

code,
pre,
.mono,
.timestamp,
.client-id,
.event-id,
.log,
.log-line,
.telemetry,
.api-value,
.data-mono{
  font-family:var(--font-mono);
}

/* ARES wordmark */
.ares-wordmark{
  font-family:var(--font-display);
  font-weight:800;
  letter-spacing:-.035em;
}

</style>

<style>
/* ============================================================
   VALERIA TOP UI SYSTEM v2
   ============================================================ */

:root{
  --bg:#050608;
  --bg-elev:#080a0d;
  --surface:#0b0d11;
  --surface-2:#101319;
  --surface-3:#151920;

  --border:rgba(255,255,255,.065);
  --border-hover:rgba(255,255,255,.12);

  --text:#f4f5f7;
  --text-2:#c5c8cf;
  --muted:#858a95;
  --muted-2:#555b66;

  --accent:#ff453a;
  --accent-soft:rgba(255,69,58,.10);
  --accent-border:rgba(255,69,58,.22);

  --success:#35d07f;
  --success-soft:rgba(53,208,127,.10);

  --warning:#f5b942;
  --warning-soft:rgba(245,185,66,.10);

  --info:#6ea8fe;
  --info-soft:rgba(110,168,254,.10);

  --danger:#ff453a;

  --radius-sm:8px;
  --radius:11px;
  --radius-lg:15px;

  --sidebar:232px;
  --topbar:64px;

  --shadow-sm:0 2px 12px rgba(0,0,0,.22);
  --shadow:0 12px 50px rgba(0,0,0,.32);

  --ease:cubic-bezier(.2,.7,.2,1);
}

/* ---------- GLOBAL ---------- */

html{
  background:var(--bg)!important;
  scroll-behavior:smooth;
}

body{
  background:var(--bg)!important;
  color:var(--text)!important;
  font-family:
    Inter,
    -apple-system,
    BlinkMacSystemFont,
    "SF Pro Display",
    "SF Pro Text",
    sans-serif!important;
  font-size:13px!important;
  letter-spacing:-.012em!important;
}

*{
  scrollbar-width:thin;
  scrollbar-color:#252a32 transparent;
}

::selection{
  background:rgba(255,69,58,.22);
  color:#fff;
}

/* ---------- APP ---------- */

.app{
  background:
    radial-gradient(
      900px 420px at 75% -180px,
      rgba(255,69,58,.055),
      transparent 70%
    ),
    linear-gradient(
      180deg,
      #060709 0%,
      #050608 100%
    )!important;
}

/* ---------- SIDEBAR ---------- */

.sidebar{
  width:var(--sidebar)!important;
  padding:14px 10px!important;
  background:rgba(7,9,12,.94)!important;
  border-right:1px solid var(--border)!important;
  backdrop-filter:blur(24px)!important;
  -webkit-backdrop-filter:blur(24px)!important;
}

.brand{
  height:48px!important;
  padding:4px 9px 8px!important;
  margin-bottom:8px!important;
}

.logo{
  width:29px!important;
  height:29px!important;
  border-radius:8px!important;
  background:linear-gradient(145deg,#ff5148,#d92520)!important;
  box-shadow:
    0 0 0 1px rgba(255,255,255,.10) inset,
    0 5px 18px rgba(255,69,58,.15)!important;
}

.brand-title{
  font-size:13px!important;
  letter-spacing:.01em!important;
}

.brand-sub{
  font-size:8px!important;
  letter-spacing:.16em!important;
}

.nav-group{
  margin-bottom:17px!important;
}

.nav-label{
  padding:0 10px!important;
  margin-bottom:5px!important;
  color:#4e545f!important;
  font-size:9px!important;
  font-weight:650!important;
  letter-spacing:.11em!important;
}

.nav-item{
  min-height:35px!important;
  padding:0 10px!important;
  margin:1px 0!important;
  border-radius:8px!important;
  color:#9297a2!important;
  transition:
    background .16s var(--ease),
    color .16s var(--ease),
    transform .16s var(--ease)!important;
}

.nav-item:hover{
  background:rgba(255,255,255,.045)!important;
  color:#e5e7eb!important;
}

.nav-item.active{
  background:rgba(255,255,255,.065)!important;
  color:#fff!important;
  box-shadow:
    inset 1px 0 rgba(255,255,255,.10),
    0 1px 2px rgba(0,0,0,.18)!important;
}

.nav-item.active::before{
  background:var(--accent)!important;
  box-shadow:0 0 10px rgba(255,69,58,.45)!important;
}

/* ---------- MAIN ---------- */

.main{
  margin-left:var(--sidebar)!important;
  width:calc(100% - var(--sidebar))!important;
  min-width:0!important;
}

.topbar{
  height:var(--topbar)!important;
  position:sticky!important;
  top:0!important;
  z-index:20!important;
  padding:0 28px!important;
  background:rgba(5,6,8,.78)!important;
  border-bottom:1px solid var(--border)!important;
  backdrop-filter:blur(22px)!important;
  -webkit-backdrop-filter:blur(22px)!important;
}

.content{
  max-width:1600px!important;
  margin:0 auto!important;
  padding:26px 30px 60px!important;
}

/* ---------- PAGE HEADER ---------- */

.page-header{
  margin-bottom:22px!important;
}

.page-title{
  font-size:25px!important;
  line-height:1.1!important;
  font-weight:700!important;
  letter-spacing:-.035em!important;
}

.page-subtitle{
  margin-top:6px!important;
  color:var(--muted)!important;
  font-size:12px!important;
}

/* ---------- CARDS ---------- */

.card,
.panel,
.kpi,
.stat-card,
.metric-card{
  background:rgba(11,13,17,.82)!important;
  border:1px solid var(--border)!important;
  border-radius:var(--radius)!important;
  box-shadow:var(--shadow-sm)!important;
}

.card:hover,
.panel:hover,
.kpi:hover,
.stat-card:hover,
.metric-card:hover{
  border-color:var(--border-hover)!important;
}

/* ---------- KPI ---------- */

.kpi-grid,
.stats-grid,
.metrics-grid{
  gap:10px!important;
}

.kpi{
  padding:17px 18px!important;
  min-height:108px!important;
}

.kpi-label{
  color:var(--muted)!important;
  font-size:10px!important;
  font-weight:600!important;
  letter-spacing:.055em!important;
  text-transform:uppercase!important;
}

.kpi-value{
  margin-top:7px!important;
  font-size:25px!important;
  line-height:1!important;
  font-weight:700!important;
  letter-spacing:-.035em!important;
  font-variant-numeric:tabular-nums!important;
}

.kpi-meta{
  margin-top:8px!important;
  color:var(--muted)!important;
  font-size:10px!important;
}

/* ---------- TABLES ---------- */

.table-wrap,
.table-container{
  border:1px solid var(--border)!important;
  border-radius:var(--radius)!important;
  overflow:hidden!important;
  background:#090b0f!important;
}

table{
  width:100%!important;
  border-collapse:collapse!important;
}

thead th{
  height:38px!important;
  padding:0 13px!important;
  background:#0b0d11!important;
  border-bottom:1px solid var(--border)!important;
  color:#686f7b!important;
  font-size:9px!important;
  font-weight:650!important;
  letter-spacing:.075em!important;
  text-transform:uppercase!important;
  white-space:nowrap!important;
}

tbody tr{
  height:48px!important;
  border-bottom:1px solid rgba(255,255,255,.045)!important;
  transition:background .12s ease!important;
}

tbody tr:last-child{
  border-bottom:0!important;
}

tbody tr:hover{
  background:rgba(255,255,255,.025)!important;
}

tbody td{
  padding:9px 13px!important;
  color:#cbd0d8!important;
  font-size:12px!important;
  font-variant-numeric:tabular-nums!important;
}

/* ---------- BADGES ---------- */

.badge,
.status,
.tag,
.pill{
  border-radius:999px!important;
  border:1px solid transparent!important;
  font-size:9px!important;
  font-weight:650!important;
  letter-spacing:.025em!important;
}

.badge.success,
.status.success,
.status.online{
  color:var(--success)!important;
  background:var(--success-soft)!important;
  border-color:rgba(53,208,127,.18)!important;
}

.badge.warning,
.status.warning{
  color:var(--warning)!important;
  background:var(--warning-soft)!important;
  border-color:rgba(245,185,66,.18)!important;
}

.badge.danger,
.status.danger,
.status.error{
  color:var(--danger)!important;
  background:rgba(255,69,58,.09)!important;
  border-color:rgba(255,69,58,.18)!important;
}

/* ---------- BUTTONS ---------- */

button,
.btn,
.control-btn{
  min-height:32px!important;
  border-radius:8px!important;
  border:1px solid var(--border)!important;
  background:#11141a!important;
  color:#cdd1d8!important;
  font-size:11px!important;
  font-weight:600!important;
  transition:
    background .14s ease,
    border-color .14s ease,
    transform .14s ease,
    color .14s ease!important;
}

button:hover,
.btn:hover,
.control-btn:hover{
  background:#181b22!important;
  border-color:var(--border-hover)!important;
  color:#fff!important;
}

button:active,
.btn:active,
.control-btn:active{
  transform:translateY(1px)!important;
}

button.primary,
.btn.primary,
.control-btn.primary{
  background:#f2f3f5!important;
  color:#08090b!important;
  border-color:#f2f3f5!important;
}

button.primary:hover,
.btn.primary:hover{
  background:#fff!important;
}

/* ---------- INPUTS ---------- */

input,
select,
textarea{
  background:#0b0e13!important;
  border:1px solid var(--border)!important;
  border-radius:8px!important;
  color:#e7e9ed!important;
  outline:none!important;
  transition:
    border-color .15s ease,
    box-shadow .15s ease!important;
}

input:focus,
select:focus,
textarea:focus{
  border-color:rgba(255,69,58,.42)!important;
  box-shadow:0 0 0 3px rgba(255,69,58,.075)!important;
}

input::placeholder,
textarea::placeholder{
  color:#4f5560!important;
}

/* ---------- LIVE INDICATORS ---------- */

.live-dot,
.online-dot{
  position:relative!important;
}

.live-dot::before,
.online-dot::before{
  content:""!important;
  display:inline-block!important;
  width:6px!important;
  height:6px!important;
  margin-right:6px!important;
  border-radius:50%!important;
  background:var(--success)!important;
  box-shadow:0 0 0 3px rgba(53,208,127,.08)!important;
  animation:valeriaPulse 2s infinite!important;
}

@keyframes valeriaPulse{
  0%,100%{opacity:1}
  50%{opacity:.45}
}

/* ---------- MODALS / DRAWERS ---------- */

.modal,
.drawer,
.client-drawer,
.dialog{
  background:#0b0e12!important;
  border:1px solid var(--border-hover)!important;
  box-shadow:
    -20px 0 80px rgba(0,0,0,.45),
    0 20px 80px rgba(0,0,0,.35)!important;
  backdrop-filter:blur(20px)!important;
}

.modal-header,
.drawer-header{
  border-bottom:1px solid var(--border)!important;
}

/* ---------- ACTIVITY ---------- */

.activity-item,
.event-row,
.live-event{
  border-bottom:1px solid rgba(255,255,255,.045)!important;
  transition:background .12s ease!important;
}

.activity-item:hover,
.event-row:hover,
.live-event:hover{
  background:rgba(255,255,255,.025)!important;
}

/* ---------- CHART AREA ---------- */

.chart,
.chart-card{
  background:#090b0f!important;
  border:1px solid var(--border)!important;
  border-radius:var(--radius)!important;
}

/* ---------- EMPTY STATES ---------- */

.empty,
.empty-state{
  min-height:160px!important;
  color:var(--muted)!important;
}

/* ---------- TOAST ---------- */

.toast,
.notification{
  background:#11141a!important;
  border:1px solid var(--border-hover)!important;
  border-radius:10px!important;
  box-shadow:var(--shadow)!important;
}

/* ---------- COMMAND PALETTE ---------- */

#valeria-command-overlay{
  position:fixed;
  inset:0;
  z-index:9999;
  display:none;
  align-items:flex-start;
  justify-content:center;
  padding-top:13vh;
  background:rgba(0,0,0,.58);
  backdrop-filter:blur(8px);
}

#valeria-command{
  width:min(680px,calc(100vw - 30px));
  overflow:hidden;
  background:#0b0e12;
  border:1px solid rgba(255,255,255,.12);
  border-radius:14px;
  box-shadow:
    0 30px 100px rgba(0,0,0,.65),
    0 0 0 1px rgba(255,255,255,.02);
}

#valeria-command-search{
  width:100%;
  height:58px;
  padding:0 18px;
  border:0!important;
  border-bottom:1px solid var(--border)!important;
  border-radius:0!important;
  background:transparent!important;
  font-size:15px!important;
}

.valeria-command-row{
  display:flex;
  align-items:center;
  gap:11px;
  min-height:44px;
  padding:0 16px;
  color:#bfc4cc;
  cursor:pointer;
}

.valeria-command-row:hover{
  background:rgba(255,255,255,.05);
  color:#fff;
}

.valeria-command-key{
  margin-left:auto;
  color:#565d68;
  font-size:10px;
}

/* ---------- MOBILE ---------- */

@media(max-width:900px){

  :root{
    --sidebar:0px;
  }

  .sidebar{
    transform:translateX(-100%);
    transition:transform .22s var(--ease);
  }

  .sidebar.mobile-open{
    transform:translateX(0);
  }

  .main{
    margin-left:0!important;
    width:100%!important;
  }

  .topbar{
    padding:0 16px!important;
  }

  .content{
    padding:20px 15px 50px!important;
  }

  .page-title{
    font-size:22px!important;
  }

  .kpi-grid,
  .stats-grid,
  .metrics-grid{
    grid-template-columns:repeat(2,minmax(0,1fr))!important;
  }

  .table-wrap,
  .table-container{
    overflow-x:auto!important;
  }
}

@media(max-width:560px){

  .kpi-grid,
  .stats-grid,
  .metrics-grid{
    grid-template-columns:1fr!important;
  }

  .topbar{
    height:56px!important;
  }

  .content{
    padding-top:16px!important;
  }
}

/* ---------- REDUCE MOTION ---------- */

@media(prefers-reduced-motion:reduce){
  *,
  *::before,
  *::after{
    animation-duration:.001ms!important;
    transition-duration:.001ms!important;
    scroll-behavior:auto!important;
  }
}
</style>

<style id="valeria-ui-50">
/* VALERIA UI 5.0 */
:root{
  --v-bg:#07090d;
  --v-bg2:#0b0f15;
  --v-panel:rgba(16,21,29,.78);
  --v-panel2:rgba(21,27,37,.68);
  --v-border:rgba(255,255,255,.075);
  --v-border2:rgba(255,255,255,.12);
  --v-text:#f2f5f8;
  --v-muted:#7e8998;
  --v-green:#65e6a0;
  --v-green2:#36c982;
  --v-blue:#79a9ff;
  --v-red:#ff6d7a;
  --v-yellow:#f3ca68;
  --v-shadow:0 20px 70px rgba(0,0,0,.34);
}
html,body{background:radial-gradient(circle at 15% 0%,rgba(83,110,255,.08),transparent 32%),radial-gradient(circle at 85% 15%,rgba(55,230,160,.055),transparent 28%),var(--v-bg);color:var(--v-text);}
body{min-height:100vh;}
body:before{content:"";position:fixed;inset:0;pointer-events:none;opacity:.22;background-image:linear-gradient(rgba(255,255,255,.018) 1px,transparent 1px),linear-gradient(90deg,rgba(255,255,255,.018) 1px,transparent 1px);background-size:42px 42px;mask-image:linear-gradient(to bottom,black,transparent 88%);z-index:0;}
.card,.panel,.stat-card,.dashboard-card,.metric-card,.client-card,.section-card,.modal,.dropdown,.table-wrap{background:var(--v-panel);border:1px solid var(--v-border);box-shadow:var(--v-shadow);backdrop-filter:blur(18px);-webkit-backdrop-filter:blur(18px);}
.card,.panel,.stat-card,.dashboard-card,.metric-card{transition:transform .22s ease,border-color .22s ease,box-shadow .22s ease;}
.card:hover,.panel:hover,.stat-card:hover,.dashboard-card:hover,.metric-card:hover{transform:translateY(-2px);border-color:var(--v-border2);box-shadow:0 25px 80px rgba(0,0,0,.4),0 0 0 1px rgba(101,230,160,.025);}
.nav-item{position:relative;transition:all .2s ease;border:1px solid transparent;}
.nav-item:hover{background:rgba(255,255,255,.045);transform:translateX(3px);}
.nav-item.active{background:linear-gradient(90deg,rgba(101,230,160,.11),rgba(101,230,160,.025));border-color:rgba(101,230,160,.13);}
.nav-item.active:before{content:"";position:absolute;left:-1px;top:20%;height:60%;width:2px;border-radius:4px;background:var(--v-green);box-shadow:0 0 15px rgba(101,230,160,.7);}
button{transition:transform .15s ease,opacity .15s ease,background .15s ease,border-color .15s ease;}
button:hover{transform:translateY(-1px);}
button:active{transform:translateY(0);}
.status-online,.online,.badge-online{color:var(--v-green);}
.status-online:before,.online:before,.badge-online:before{content:"";display:inline-block;width:7px;height:7px;margin-right:7px;border-radius:50%;background:var(--v-green);box-shadow:0 0 12px rgba(101,230,160,.85);animation:vPulse 2s infinite;}
@keyframes vPulse{0%,100%{opacity:1;transform:scale(1)}50%{opacity:.45;transform:scale(.82)}}
.metric-value,.stat-value,.kpi-value{letter-spacing:-.035em;font-variant-numeric:tabular-nums;}
*{scrollbar-width:thin;scrollbar-color:rgba(255,255,255,.13) transparent;}
::-webkit-scrollbar{width:7px;height:7px;}
::-webkit-scrollbar-track{background:transparent;}
::-webkit-scrollbar-thumb{background:rgba(255,255,255,.12);border-radius:20px;}
::-webkit-scrollbar-thumb:hover{background:rgba(255,255,255,.2);}
table{border-collapse:separate;border-spacing:0;}
tr{transition:background .15s ease;}
tbody tr:hover{background:rgba(255,255,255,.025);}
input,textarea,select{background:rgba(0,0,0,.2);border-color:var(--v-border);color:var(--v-text);outline:none;transition:border-color .2s,box-shadow .2s;}
input:focus,textarea:focus,select:focus{border-color:rgba(101,230,160,.35);box-shadow:0 0 0 3px rgba(101,230,160,.055);}
.valeria-ai-core{position:relative;display:flex;align-items:center;gap:9px;}
.valeria-ai-orb{width:10px;height:10px;border-radius:50%;background:var(--v-green);box-shadow:0 0 8px rgba(101,230,160,.8),0 0 22px rgba(101,230,160,.32);animation:vOrb 2.4s ease-in-out infinite;}
@keyframes vOrb{0%,100%{transform:scale(1);box-shadow:0 0 8px rgba(101,230,160,.8),0 0 22px rgba(101,230,160,.32);}50%{transform:scale(1.28);box-shadow:0 0 12px rgba(101,230,160,1),0 0 34px rgba(101,230,160,.42);}}
#valeria-ui-topbar{position:fixed;top:12px;right:18px;z-index:9990;display:flex;align-items:center;gap:8px;padding:7px 10px;border:1px solid rgba(255,255,255,.075);border-radius:14px;background:rgba(8,11,16,.72);backdrop-filter:blur(20px);box-shadow:0 15px 45px rgba(0,0,0,.3);font-size:11px;color:var(--v-muted);}
.v-top-status{display:flex;align-items:center;gap:6px;padding:5px 8px;}
.v-top-dot{width:6px;height:6px;border-radius:50%;background:var(--v-green);box-shadow:0 0 10px rgba(101,230,160,.8);}
.v-top-sep{width:1px;height:16px;background:rgba(255,255,255,.08);}
#valeria-command-palette{position:fixed;inset:0;z-index:10000;display:none;align-items:flex-start;justify-content:center;padding-top:15vh;background:rgba(0,0,0,.58);backdrop-filter:blur(9px);}
#valeria-command-palette.open{display:flex;}
.v-command-box{width:min(620px,calc(100vw - 32px));overflow:hidden;border:1px solid rgba(255,255,255,.11);border-radius:20px;background:rgba(11,15,21,.94);box-shadow:0 40px 120px rgba(0,0,0,.65),0 0 70px rgba(101,230,160,.035);}
.v-command-input{width:100%;padding:19px 21px;border:0;border-bottom:1px solid rgba(255,255,255,.07);border-radius:0;background:transparent;font-size:16px;}
.v-command-items{max-height:420px;overflow:auto;padding:8px;}
.v-command-item{display:flex;align-items:center;justify-content:space-between;padding:13px 14px;border-radius:11px;color:#dfe5ec;cursor:pointer;}
.v-command-item:hover{background:rgba(101,230,160,.075);}
.v-command-key{color:#677383;font-size:11px;}
#valeria-toast-stack{position:fixed;right:18px;bottom:18px;z-index:10001;display:flex;flex-direction:column;gap:9px;pointer-events:none;}
.v-toast{min-width:280px;max-width:390px;padding:13px 15px;border:1px solid rgba(255,255,255,.09);border-radius:14px;background:rgba(12,16,23,.91);box-shadow:0 20px 60px rgba(0,0,0,.4);backdrop-filter:blur(18px);animation:vToastIn .25s ease both;}
.v-toast-title{display:flex;align-items:center;gap:8px;margin-bottom:4px;font-size:11px;font-weight:700;letter-spacing:.08em;text-transform:uppercase;}
.v-toast-text{color:#aeb8c6;font-size:12px;line-height:1.45;}
@keyframes vToastIn{from{opacity:0;transform:translateY(12px) translateX(8px);}to{opacity:1;transform:none;}}
.valeria-api-pulse{animation:vApiPulse .6s ease;}
@keyframes vApiPulse{0%{box-shadow:0 0 0 0 rgba(101,230,160,.35)}100%{box-shadow:0 0 0 13px rgba(101,230,160,0)}}
@media(max-width:800px){#valeria-ui-topbar{top:auto;bottom:12px;right:12px;font-size:10px;}#valeria-command-palette{padding-top:8vh;}.v-command-box{border-radius:16px;}#valeria-toast-stack{left:12px;right:12px;bottom:62px;}.v-toast{min-width:0;max-width:none;}}
</style>


<style id="ares-finance-ui">
/* ARES_FINANCE_UI_1_0 */

.ares-finance{
  padding:24px;
}

.ares-finance-grid{
  display:grid;
  grid-template-columns:repeat(4,minmax(0,1fr));
  gap:14px;
  margin-bottom:18px;
}

.ares-finance-card{
  background:rgba(20,21,23,.72);
  border:1px solid rgba(255,255,255,.075);
  border-radius:16px;
  padding:18px;
  box-shadow:0 14px 40px rgba(0,0,0,.22);
}

.ares-finance-label{
  color:#858792;
  font-size:10px;
  text-transform:uppercase;
  letter-spacing:.12em;
}

.ares-finance-value{
  margin-top:9px;
  font-size:25px;
  font-weight:700;
  letter-spacing:-.03em;
}

.ares-finance-green{color:#32d583}
.ares-finance-yellow{color:#f5b942}
.ares-finance-red{color:#ff3b30}

.ares-finance-section{
  background:rgba(18,19,21,.76);
  border:1px solid rgba(255,255,255,.075);
  border-radius:16px;
  padding:18px;
  margin-bottom:14px;
}

.ares-finance-section h3{
  font-size:13px;
  margin-bottom:14px;
}

.ares-finance-table{
  width:100%;
  border-collapse:collapse;
}

.ares-finance-table th{
  text-align:left;
  color:#686b75;
  font-size:9px;
  text-transform:uppercase;
  letter-spacing:.1em;
  padding:8px;
  border-bottom:1px solid rgba(255,255,255,.07);
}

.ares-finance-table td{
  padding:10px 8px;
  font-size:12px;
  border-bottom:1px solid rgba(255,255,255,.045);
}

.ares-finance-dot{
  display:inline-block;
  width:7px;
  height:7px;
  border-radius:50%;
  margin-right:6px;
}

.ares-finance-dot.green{background:#32d583}
.ares-finance-dot.yellow{background:#f5b942}
.ares-finance-dot.red{background:#ff3b30}

@media(max-width:1000px){
  .ares-finance-grid{
    grid-template-columns:repeat(2,minmax(0,1fr));
  }
}

@media(max-width:600px){
  .ares-finance{
    padding:12px;
  }

  .ares-finance-grid{
    grid-template-columns:1fr;
  }
}
</style>

<script>
/* ARES_FINANCE_UI_1_0 */

async function aresFinanceFetch(url){
  const r = await fetch(url, {
    credentials: "include",
    cache: "no-store"
  });

  if(!r.ok){
    throw new Error("Finance API HTTP " + r.status);
  }

  return await r.json();
}

async function aresFinanceLoad(){
  const root = document.getElementById("ares-finance-root");
  if(!root) return;

  try{
    const [overview, subscriptions, watchdog] =
      await Promise.all([
        aresFinanceFetch("/api/finance/overview"),
        aresFinanceFetch("/api/finance/subscriptions"),
        aresFinanceFetch("/api/finance/watchdog")
      ]);

    const subRows = (subscriptions.items || []).slice(0,8).map(x => `
      <tr>
        <td>${x.service}</td>
        <td>${Number(x.amount || 0).toFixed(2)} ${x.currency}</td>
        <td>${x.period}</td>
        <td>${x.next_charge || "—"}</td>
        <td>
          <span class="ares-finance-dot ${x.active ? "green" : "red"}"></span>
          ${x.active ? "ACTIVE" : "OFF"}
        </td>
      </tr>
    `).join("");

    const watchRows = (watchdog.items || []).map(x => `
      <tr>
        <td>${x.category}</td>
        <td>${x.spent.toFixed(2)} / ${x.budget.toFixed(2)}</td>
        <td class="${
          x.severity === "critical"
            ? "ares-finance-red"
            : x.severity === "warning"
              ? "ares-finance-yellow"
              : "ares-finance-green"
        }">
          ${x.usage_percent}%
        </td>
        <td>${x.title}</td>
      </tr>
    `).join("");

    root.innerHTML = `
      <div class="ares-finance">

        <div class="ares-finance-grid">

          <div class="ares-finance-card">
            <div class="ares-finance-label">Revenue</div>
            <div class="ares-finance-value ares-finance-green">
              $${Number(overview.revenue || 0).toFixed(2)}
            </div>
          </div>

          <div class="ares-finance-card">
            <div class="ares-finance-label">Expenses</div>
            <div class="ares-finance-value">
              $${Number(overview.expenses || 0).toFixed(2)}
            </div>
          </div>

          <div class="ares-finance-card">
            <div class="ares-finance-label">Net</div>
            <div class="ares-finance-value ${
              Number(overview.net || 0) >= 0
                ? "ares-finance-green"
                : "ares-finance-red"
            }">
              $${Number(overview.net || 0).toFixed(2)}
            </div>
          </div>

          <div class="ares-finance-card">
            <div class="ares-finance-label">Monthly subscriptions</div>
            <div class="ares-finance-value">
              $${Number(
                overview.monthly_subscription_burn || 0
              ).toFixed(2)}
            </div>
          </div>

        </div>

        <div class="ares-finance-section">
          <h3>Subscriptions</h3>

          <table class="ares-finance-table">
            <thead>
              <tr>
                <th>Service</th>
                <th>Amount</th>
                <th>Period</th>
                <th>Next charge</th>
                <th>Status</th>
              </tr>
            </thead>

            <tbody>
              ${
                subRows ||
                '<tr><td colspan="5">No subscriptions yet</td></tr>'
              }
            </tbody>
          </table>
        </div>

        <div class="ares-finance-section">
          <h3>Financial Watchdog</h3>

          <table class="ares-finance-table">
            <thead>
              <tr>
                <th>Category</th>
                <th>Spent / Budget</th>
                <th>Usage</th>
                <th>Status</th>
              </tr>
            </thead>

            <tbody>
              ${
                watchRows ||
                '<tr><td colspan="4">No active budgets</td></tr>'
              }
            </tbody>
          </table>
        </div>

      </div>
    `;

  }catch(e){

    root.innerHTML = `
      <div class="ares-finance-section">
        <h3>Finance unavailable</h3>
        <div style="color:#ff3b30;font-size:12px">
          ${String(e.message || e)}
        </div>
      </div>
    `;
  }
}
</script>

</head>

<body>

<!-- ARES FINANCE MODULE -->
<div id="ares-finance-root"></div>
<script>
document.addEventListener("DOMContentLoaded", function(){
  if(typeof aresFinanceLoad === "function"){
    aresFinanceLoad();
  }
});
</script>



<!-- ARES — OPERATIONS SYSTEM -->

<style>
.valeria-control-grid{
  display:grid;
  grid-template-columns:repeat(4,minmax(0,1fr));
  gap:14px;
  margin-bottom:18px;
}

.valeria-control-card{
  border:1px solid var(--line);
  background:rgba(18,19,23,.72);
  border-radius:18px;
  padding:18px;
  min-height:118px;
  box-shadow:0 16px 50px rgba(0,0,0,.20);
}

.valeria-control-label{
  color:var(--muted);
  font-size:11px;
  text-transform:uppercase;
  letter-spacing:.1em;
}

.valeria-control-value{
  margin-top:10px;
  font-size:27px;
  font-weight:750;
  letter-spacing:-.04em;
}

.valeria-control-meta{
  margin-top:6px;
  color:var(--muted2);
  font-size:11px;
}

.valeria-analyst-panel{
  border:1px solid var(--line);
  background:rgba(13,14,18,.72);
  border-radius:18px;
  padding:18px;
  margin-top:14px;
}

.valeria-analyst-json{
  margin-top:12px;
  white-space:pre-wrap;
  font-family:ui-monospace,SFMono-Regular,Menlo,monospace;
  font-size:11px;
  line-height:1.55;
  color:#cfd2dc;
  background:rgba(0,0,0,.22);
  border-radius:12px;
  padding:14px;
  max-height:420px;
  overflow:auto;
}

@media(max-width:1100px){
  .valeria-control-grid{
    grid-template-columns:repeat(2,minmax(0,1fr));
  }
}

@media(max-width:650px){
  .valeria-control-grid{
    grid-template-columns:1fr;
  }
}
</style>

<script>
window.valeriaControl = {

  async overview(){

    const data = await api('/api/control/overview');

    const map = {
      users:'controlUsers',
      active_users:'controlActive',
      ai_calls:'controlAICalls',
      postbacks:'controlPostbacks'
    };

    const analyst = data.analyst || {};

    const values = {
      users:data.users || 0,
      active_users:data.active_users || 0,
      ai_calls:analyst.ai_calls || 0,
      postbacks:analyst.postbacks || 0
    };

    Object.keys(map).forEach(key=>{
      const el = document.getElementById(map[key]);
      if(el) el.textContent =
        Number(values[key] || 0).toLocaleString();
    });

    const status =
      document.getElementById('controlBotStatus');

    if(status){
      status.textContent =
        data.bot_enabled ? 'ONLINE' : 'PAUSED';
    }

    return data;
  },

  async analyse(chatId){

    const box =
      document.getElementById('controlAnalystResult');

    if(box){
      box.textContent = 'Running analyst…';
    }

    try{

      const result =
        await api('/api/ai/analyst/' + encodeURIComponent(chatId), {
          method:'POST'
        });

      if(box){
        box.textContent =
          JSON.stringify(result,null,2);
      }

    }catch(error){

      if(box){
        box.textContent =
          'Analyst error: ' +
          (error.message || error);
      }

    }

  }

};
</script>



<style>
.valeria-control-grid{
  display:grid;
  grid-template-columns:repeat(4,minmax(0,1fr));
  gap:14px;
  margin-bottom:18px;
}

.valeria-control-card{
  border:1px solid var(--line);
  background:rgba(18,19,23,.72);
  border-radius:18px;
  padding:18px;
  min-height:118px;
  box-shadow:0 16px 50px rgba(0,0,0,.20);
}

.valeria-control-label{
  color:var(--muted);
  font-size:11px;
  text-transform:uppercase;
  letter-spacing:.1em;
}

.valeria-control-value{
  margin-top:10px;
  font-size:27px;
  font-weight:750;
  letter-spacing:-.04em;
}

.valeria-control-meta{
  margin-top:6px;
  color:var(--muted2);
  font-size:11px;
}

.valeria-analyst-panel{
  border:1px solid var(--line);
  background:rgba(13,14,18,.72);
  border-radius:18px;
  padding:18px;
  margin-top:14px;
}

.valeria-analyst-json{
  margin-top:12px;
  white-space:pre-wrap;
  font-family:ui-monospace,SFMono-Regular,Menlo,monospace;
  font-size:11px;
  line-height:1.55;
  color:#cfd2dc;
  background:rgba(0,0,0,.22);
  border-radius:12px;
  padding:14px;
  max-height:420px;
  overflow:auto;
}

@media(max-width:1100px){
  .valeria-control-grid{
    grid-template-columns:repeat(2,minmax(0,1fr));
  }
}

@media(max-width:650px){
  .valeria-control-grid{
    grid-template-columns:1fr;
  }
}
</style>

<script>
window.valeriaControl = {

  async overview(){

    const data = await api('/api/control/overview');

    const map = {
      users:'controlUsers',
      active_users:'controlActive',
      ai_calls:'controlAICalls',
      postbacks:'controlPostbacks'
    };

    const analyst = data.analyst || {};

    const values = {
      users:data.users || 0,
      active_users:data.active_users || 0,
      ai_calls:analyst.ai_calls || 0,
      postbacks:analyst.postbacks || 0
    };

    Object.keys(map).forEach(key=>{
      const el = document.getElementById(map[key]);
      if(el) el.textContent =
        Number(values[key] || 0).toLocaleString();
    });

    const status =
      document.getElementById('controlBotStatus');

    if(status){
      status.textContent =
        data.bot_enabled ? 'ONLINE' : 'PAUSED';
    }

    return data;
  },

  async analyse(chatId){

    const box =
      document.getElementById('controlAnalystResult');

    if(box){
      box.textContent = 'Running analyst…';
    }

    try{

      const result =
        await api('/api/ai/analyst/' + encodeURIComponent(chatId), {
          method:'POST'
        });

      if(box){
        box.textContent =
          JSON.stringify(result,null,2);
      }

    }catch(error){

      if(box){
        box.textContent =
          'Analyst error: ' +
          (error.message || error);
      }

    }

  }

};
</script>


<!-- ARES — OPERATIONS SYSTEM -->

<style>
.valeria-control-grid{
  display:grid;
  grid-template-columns:repeat(4,minmax(0,1fr));
  gap:14px;
  margin-bottom:18px;
}

.valeria-control-card{
  border:1px solid var(--line);
  background:rgba(18,19,23,.72);
  border-radius:18px;
  padding:18px;
  min-height:118px;
  box-shadow:0 16px 50px rgba(0,0,0,.20);
}

.valeria-control-label{
  color:var(--muted);
  font-size:11px;
  text-transform:uppercase;
  letter-spacing:.1em;
}

.valeria-control-value{
  margin-top:10px;
  font-size:27px;
  font-weight:750;
  letter-spacing:-.04em;
}

.valeria-control-meta{
  margin-top:6px;
  color:var(--muted2);
  font-size:11px;
}

.valeria-analyst-panel{
  border:1px solid var(--line);
  background:rgba(13,14,18,.72);
  border-radius:18px;
  padding:18px;
  margin-top:14px;
}

.valeria-analyst-json{
  margin-top:12px;
  white-space:pre-wrap;
  font-family:ui-monospace,SFMono-Regular,Menlo,monospace;
  font-size:11px;
  line-height:1.55;
  color:#cfd2dc;
  background:rgba(0,0,0,.22);
  border-radius:12px;
  padding:14px;
  max-height:420px;
  overflow:auto;
}

@media(max-width:1100px){
  .valeria-control-grid{
    grid-template-columns:repeat(2,minmax(0,1fr));
  }
}

@media(max-width:650px){
  .valeria-control-grid{
    grid-template-columns:1fr;
  }
}


/* ============================================================
   ARES — FINAL VISUAL THEME
   BRAND = RED
   SYSTEM = MATTE BLACK
   STATUS INDICATORS = UNTOUCHED
   ============================================================ */

/* ---------- BASE ---------- */

html,
body{
    background:#050505!important;
    color:#eeeeee!important;
}

body{
    background-color:#050505!important;
}

/* ---------- APP ---------- */

.app{
    background:#050505!important;
    background-image:none!important;
}

/* ---------- SIDEBAR ---------- */

.sidebar{
    background:#070707!important;
    border-right:1px solid rgba(255,255,255,.06)!important;
    box-shadow:12px 0 40px rgba(0,0,0,.35)!important;
}

/* ---------- ARES ---------- */

.brand-title{
    color:#ff453a!important;
    -webkit-text-fill-color:#ff453a!important;
    background:none!important;
    text-shadow:none!important;
}

.brand-title *,
.brand-title span{
    color:#ff453a!important;
    -webkit-text-fill-color:#ff453a!important;
}

/* ---------- WEAPON ---------- */

.brand-sub{
    color:#ff453a!important;
    -webkit-text-fill-color:#ff453a!important;
    background:none!important;
    text-shadow:none!important;
}

.brand-sub *,
.brand-sub span{
    color:#ff453a!important;
    -webkit-text-fill-color:#ff453a!important;
}

/* ---------- LOGO ---------- */

.logo{
    background:#111111!important;
    color:#ff453a!important;
    border:1px solid rgba(255,255,255,.08)!important;
    box-shadow:
        0 0 0 1px rgba(255,255,255,.04) inset,
        0 8px 25px rgba(0,0,0,.55)!important;
}

/* ============================================================
   MATTE BLACK CONTENT
   ============================================================ */

.main,
.content,
.page,
.workspace{
    background:#050505!important;
    background-image:none!important;
}

/* ============================================================
   PANELS — SLIGHTLY ELEVATED
   ============================================================ */

.card,
.panel,
.panel-card,
.surface,
.stat-card,
.metric-card,
.dashboard-card,
.control-card,
.table-card,
.chart-card{
    background:#0c0c0c!important;
    border:1px solid rgba(255,255,255,.055)!important;
    box-shadow:
        0 10px 30px rgba(0,0,0,.30),
        0 0 0 1px rgba(255,255,255,.012) inset!important;
}

/* Secondary / nested panels */

.card-inner,
.panel-inner,
.inner-card,
.sub-panel{
    background:#101010!important;
    border-color:rgba(255,255,255,.045)!important;
}

/* Hover — barely visible */

.card:hover,
.panel:hover,
.panel-card:hover,
.stat-card:hover,
.metric-card:hover,
.dashboard-card:hover,
.control-card:hover,
.table-card:hover{
    background:#101010!important;
    border-color:rgba(255,255,255,.075)!important;
}

/* ============================================================
   INPUTS
   ============================================================ */

input,
select,
textarea{
    background:#090909!important;
    color:#eeeeee!important;
    border-color:rgba(255,255,255,.065)!important;
}

input:focus,
select:focus,
textarea:focus{
    background:#0b0b0b!important;
    border-color:rgba(255,255,255,.13)!important;
    box-shadow:0 0 0 2px rgba(255,255,255,.02)!important;
}

/* ============================================================
   TABLES
   ============================================================ */

table{
    background:#0b0b0b!important;
}

thead{
    background:#0e0e0e!important;
}

tbody tr{
    background:#0b0b0b!important;
    border-color:rgba(255,255,255,.045)!important;
}

tbody tr:hover{
    background:#111111!important;
}

/* ============================================================
   BUTTONS — NEUTRAL
   ============================================================ */

button{
    box-shadow:none;
}

.btn,
.button,
.secondary,
.ghost,
.btn-secondary{
    background:#101010!important;
    color:#dddddd!important;
    border-color:rgba(255,255,255,.065)!important;
}

.btn:hover,
.button:hover,
.secondary:hover,
.ghost:hover,
.btn-secondary:hover{
    background:#151515!important;
    border-color:rgba(255,255,255,.10)!important;
}

/* ============================================================
   REMOVE DECORATIVE COLOR FROM SYSTEM
   ============================================================ */

.main,
.content,
.page,
.workspace,
.app{
    background-image:none!important;
}

/* no decorative blue / purple surfaces */

[style*="blue"],
[style*="purple"]{
    background-image:none!important;
}

/* ============================================================
   IMPORTANT:
   DO NOT OVERRIDE STATUS COLORS.
   
   Existing green / yellow / red indicators remain untouched.
   ============================================================ */

/* ============================================================
   FINAL BRAND PRIORITY
   ============================================================ */

.brand{
    color:#ff453a!important;
}

.brand .brand-title{
    color:#ff453a!important;
    -webkit-text-fill-color:#ff453a!important;
}

.brand .brand-sub{
    color:#ff453a!important;
    -webkit-text-fill-color:#ff453a!important;
}

.brand .brand-title *,
.brand .brand-sub *{
    color:#ff453a!important;
    -webkit-text-fill-color:#ff453a!important;
}

</style>

<script>
window.valeriaControl = {

  async overview(){

    const data = await api('/api/control/overview');

    const map = {
      users:'controlUsers',
      active_users:'controlActive',
      ai_calls:'controlAICalls',
      postbacks:'controlPostbacks'
    };

    const analyst = data.analyst || {};

    const values = {
      users:data.users || 0,
      active_users:data.active_users || 0,
      ai_calls:analyst.ai_calls || 0,
      postbacks:analyst.postbacks || 0
    };

    Object.keys(map).forEach(key=>{
      const el = document.getElementById(map[key]);
      if(el) el.textContent =
        Number(values[key] || 0).toLocaleString();
    });

    const status =
      document.getElementById('controlBotStatus');

    if(status){
      status.textContent =
        data.bot_enabled ? 'ONLINE' : 'PAUSED';
    }

    return data;
  },

  async analyse(chatId){

    const box =
      document.getElementById('controlAnalystResult');

    if(box){
      box.textContent = 'Running analyst…';
    }

    try{

      const result =
        await api('/api/ai/analyst/' + encodeURIComponent(chatId), {
          method:'POST'
        });

      if(box){
        box.textContent =
          JSON.stringify(result,null,2);
      }

    }catch(error){

      if(box){
        box.textContent =
          'Analyst error: ' +
          (error.message || error);
      }

    }

  }

};
</script>

<!-- VALERIA TOP UI SYSTEM v2 -->

<div id="valeria-command-overlay">
  <div id="valeria-command">

    <input
      id="valeria-command-search"
      autocomplete="off"
      placeholder="Search VALERIA…"
    >

    <div id="valeria-command-results">

      <div
        class="valeria-command-row"
        data-action="overview"
      >
        <span>⌂</span>
        <span>Overview</span>
        <span class="valeria-command-key">⌘ 1</span>
      </div>

      <div
        class="valeria-command-row"
        data-action="clients"
      >
        <span>◫</span>
        <span>Clients</span>
        <span class="valeria-command-key">⌘ 2</span>
      </div>

      <div
        class="valeria-command-row"
        data-action="attribution"
      >
        <span>⌁</span>
        <span>Attribution</span>
        <span class="valeria-command-key">⌘ 3</span>
      </div>

      <div
        class="valeria-command-row"
        data-action="ai-live"
      >
        <span>◉</span>
        <span>AI LIVE</span>
        <span class="valeria-command-key">⌘ 6</span>
      </div>
      <div
        class="valeria-command-row"
        data-action="ai"
      >
        <span>✦</span>
        <span>AI Analytics</span>
        <span class="valeria-command-key">⌘ 4</span>
      </div>

      <div
        class="valeria-command-row"
        data-action="experiments"
      >
        <span>⚗</span>
        <span>Experiments</span>
        <span class="valeria-command-key">⌘ 5</span>
      </div>

    </div>
  </div>
</div>

<script>
(function(){

  const overlay =
    document.getElementById('valeria-command-overlay');

  const input =
    document.getElementById('valeria-command-search');

  const results =
    document.getElementById('valeria-command-results');

  if(!overlay || !input || !results) return;

  function openCommand(){

    overlay.style.display='flex';

    setTimeout(()=>{
      input.focus();
      input.select();
    },20);

  }

  function closeCommand(){

    overlay.style.display='none';
    input.value='';

    [...results.children].forEach(
      x => x.style.display='flex'
    );

  }

  function runAction(action){

    closeCommand();

    const selectors = {
      overview:[
        '[data-tab="overview"]',
        '[data-page="overview"]',
        '#tab-overview'
      ],

      clients:[
        '[data-tab="clients"]',
        '[data-page="clients"]',
        '#tab-clients'
      ],

      attribution:[
        '[data-tab="attribution"]',
        '[data-page="attribution"]',
        '#tab-attribution'
      ],

      ai:[
        '[data-tab="ai"]',
        '[data-page="ai"]',
        '#tab-ai'
      ],
      'ai-live':[
        '[data-tab="ai-live"]',
        '[data-page="ai-live"]',
        '#tab-ai-live'
      ],

      experiments:[
        '[data-tab="experiments"]',
        '[data-page="experiments"]',
        '#tab-experiments'
      ]
    };

    const list = selectors[action] || [];

    for(const selector of list){

      const el = document.querySelector(selector);

      if(el){
        el.click();
        return;
      }

    }

  }

  overlay.addEventListener('click',(e)=>{

    if(e.target === overlay){
      closeCommand();
    }

  });

  results.addEventListener('click',(e)=>{

    const row =
      e.target.closest('.valeria-command-row');

    if(!row) return;

    runAction(row.dataset.action);

  });

  input.addEventListener('input',()=>{

    const q =
      input.value.trim().toLowerCase();

    [...results.children].forEach(row=>{

      const text =
        row.textContent.toLowerCase();

      row.style.display =
        !q || text.includes(q)
          ? 'flex'
          : 'none';

    });

  });

  document.addEventListener('keydown',(e)=>{

    const modifier = e.metaKey || e.ctrlKey;

    if(modifier && e.key.toLowerCase()==='k'){

      e.preventDefault();

      if(
        overlay.style.display === 'flex'
      ){
        closeCommand();
      }else{
        openCommand();
      }

      return;

    }

    if(e.key === 'Escape'){

      if(overlay.style.display === 'flex'){
        closeCommand();
      }

    }

  });

  // Keyboard shortcuts.
  document.addEventListener('keydown',(e)=>{

    if(!(e.metaKey || e.ctrlKey)) return;

    const shortcuts = {
      '1':'overview',
      '2':'clients',
      '3':'attribution',
      '4':'ai',
      '5':'experiments'
    };

    const action =
      shortcuts[e.key];

    if(action){

      e.preventDefault();
      runAction(action);

    }

  });

})();
</script>



<div class="app">

<aside class="sidebar">

  <div class="brand">
    <div class="logo"></div>
    <div>
      <div class="brand-title">ARES</div>
      <div class="brand-sub">WEAPON</div>
    </div>
  </div>

  <nav>

    <div class="nav-group">
      <div class="nav-label">Overview</div>

      <button class="nav-item active" data-tab="dashboard" onclick="switchTab('dashboard')">
        <span class="nav-icon">⌂</span>
        <span class="nav-text">Dashboard</span>
      </button>
    </div>

    <div class="nav-group">
      <div class="nav-label">Conversations</div>

      <button class="nav-item" data-tab="clients" onclick="switchTab('clients')">
        <span class="nav-icon">♙</span>
        <span class="nav-text">Clients</span>
      </button>

      <button class="nav-item" data-tab="messages" onclick="switchTab('messages')">
        <span class="nav-icon">◌</span>
        <span class="nav-text">Messages</span>
      </button>
    </div>

    <div class="nav-group">
      <div class="nav-label">Intelligence</div>

      <button class="nav-item" data-tab="modes" onclick="switchTab('modes')">
        <span class="nav-icon">✦</span>
        <span class="nav-text">AI Modes</span>
      </button>
    </div>

    <div class="nav-group">
      <div class="nav-label">Funnel</div>

      <button class="nav-item" data-tab="ai" onclick="switchTab('ai')">
        <span class="nav-icon">◈</span>
        <span>AI Analytics</span>
      </button>
      <button class="nav-item" data-tab="postbacks" onclick="switchTab('postbacks')">
        <span class="nav-icon">⌁</span>
        <span class="nav-text">Postbacks</span>
        <span class="nav-badge" id="postbackBadge">LIVE</span>
      </button>
    </div>

    <div class="nav-group">
      <div class="nav-label">System</div>

      <button class="nav-item" data-tab="security" onclick="switchTab('security')">
        <span class="nav-icon">◈</span>
        <span class="nav-text">Security</span>
      </button>

      <button class="nav-item" data-tab="audit" onclick="switchTab('audit')">
        <span class="nav-icon">≡</span>
        <span class="nav-text">Audit Log</span>
      </button>
    </div>

  </nav>

  <div class="sidebar-bottom">
    <div class="system-card">
      <div class="system-top">
        <span class="status-dot"></span>
        <span>All systems operational</span>
      </div>
      <div class="system-meta">VALERIA CORE · v1 MVP</div>
    </div>
  </div>

</aside>

<main class="main">

<header class="topbar">

  <div class="page-context">
    <strong id="pageName">Dashboard</strong>
    <span class="separator">/</span>
    <span id="pageSub">Overview</span>
  </div>

  <div class="top-actions">
    <div class="live">
      <span class="status-dot"></span>
      LIVE
    </div>

    <button class="icon-btn" title="Command palette" onclick="openCommand()">⌘</button>

    <button class="icon-btn" title="Refresh" onclick="refreshCurrent()">↻</button>

    <button class="icon-btn" title="Logout" onclick="logout()">↪</button>
  </div>

</header>

<div class="content">

<!-- DASHBOARD -->

<section id="dashboardView" class="view active">

  <div class="hero">
    <div>
      <div class="eyebrow">
        <span class="pulse"></span>
        System operational
      </div>

      <h1>Good evening, Operator.</h1>

      <div class="hero-sub">
        VALERIA is monitoring conversations, funnel events and AI operations.
      </div>
    </div>

    <div class="hero-right">
      <div class="sync" id="syncText">Syncing...</div>
      <button class="primary-btn" onclick="refreshCurrent()">Refresh</button>
    </div>
  </div>

  <div class="kpis">

    <div class="card kpi">
      <div class="kpi-label">Total Leads</div>
      <div class="kpi-value" id="kpiLeads">—</div>
      <div class="kpi-foot">All tracked clients</div>
    </div>

    <div class="card kpi">
      <div class="kpi-label">Deposits</div>
      <div class="kpi-value" id="kpiDeposits">—</div>
      <div class="kpi-foot up" id="kpiConversion">— conversion</div>
    </div>

    <div class="card kpi">
      <div class="kpi-label">Active Today</div>
      <div class="kpi-value" id="kpiActive">—</div>
      <div class="kpi-foot">Recent activity</div>
    </div>

    <div class="card kpi">
      <div class="kpi-label">Messages</div>
      <div class="kpi-value" id="kpiMessages">—</div>
      <div class="kpi-foot">Latest 100 tracked</div>
    </div>

    <div class="card kpi">
      <div class="kpi-label">Bot</div>
      <div class="kpi-value" id="kpiBot">—</div>
      <div class="kpi-foot" id="kpiBotText">Checking state</div>
    </div>

  </div>

  <div class="grid-main">

    <div class="panel activity">

      <div class="panel-head">
        <div class="panel-title">Live Activity</div>
        <div class="panel-meta">Latest events</div>
      </div>

      <div id="activityList">
        <div class="empty">Loading activity...</div>
      </div>

    </div>

    <div class="panel">

      <div class="panel-head">
        <div class="panel-title">AI Core</div>
        <div class="panel-meta">OpenRouter</div>
      </div>

      <div class="core">

        <div class="core-row">
          <span class="core-label">Status</span>
          <span class="core-value online">
            <span class="mini-dot"></span>
            ONLINE
          </span>
        </div>

        <div class="core-row">
          <span class="core-label">Current Model</span>
          <span class="core-value" id="currentModel">DeepSeek V4 Flash</span>
        </div>

        <div class="core-row">
          <span class="core-label">Context</span>
          <span class="core-value">30 messages</span>
        </div>

        <div class="core-row">
          <span class="core-label">Fallback</span>
          <span class="core-value">GPT-5.6 Luna</span>
        </div>

      </div>

      <div class="mode-title">Current mode</div>

      <div class="modes" id="quickModes">

        <button class="mode active" data-mode="casual" onclick="switchMode('casual')">
          CASUAL
        </button>

        <button class="mode" data-mode="hard" onclick="switchMode('hard')">
          HARD
        </button>

        <button class="mode" data-mode="analyst" onclick="switchMode('analyst')">
          ANALYST
        </button>

        <button class="mode" data-mode="retention" onclick="switchMode('retention')">
          RETENTION
        </button>

        <button class="mode" data-mode="agent" onclick="switchMode('agent')">
          AGENT
        </button>

      </div>

    </div>

  </div>

  <div class="card bot-card">

    <div class="panel">

      <div class="bot-row">

        <div class="bot-info">

          <div class="bot-icon">✦</div>

          <div>
            <div class="bot-name">Autonomous Bot</div>
            <div class="bot-description">
              Incoming messages are processed automatically.
            </div>
          </div>

        </div>

        <button id="botToggle" class="toggle on" onclick="toggleBot()">
          <span></span>
        </button>

      </div>

      <div class="bot-services">

        <div class="service">
          <div class="service-name">Telegram</div>
          <div class="service-state">
            <span class="mini-dot"></span> Connected
          </div>
        </div>

        <div class="service">
          <div class="service-name">AI Generation</div>
          <div class="service-state">
            <span class="mini-dot"></span> Ready
          </div>
        </div>

        <div class="service">
          <div class="service-name">Database</div>
          <div class="service-state">
            <span class="mini-dot"></span> Healthy
          </div>
        </div>

        <div class="service">
          <div class="service-name">Postbacks</div>
          <div class="service-state">
            <span class="mini-dot"></span> Listening
          </div>
        </div>

      </div>

    </div>

  </div>

</section>


<!-- CLIENTS -->

<section id="clientsView" class="view">

  <div class="section-heading">

    <div>
      <h2>Clients</h2>
      <p>Manage conversations and client state.</p>
    </div>

    <input
      id="clientSearch"
      class="search"
      placeholder="Search ID, name or username..."
      oninput="renderClients()"
    >

  </div>

  <div class="card table-card">

    <div class="table-scroll">

      <table>

        <thead>
          <tr>
            <th>Client</th>
            <th>Mode</th>
            <th>Stage</th>
            <th>Priority</th>
            <th>Activity</th>
          </tr>
        </thead>

        <tbody id="clientsTable">
        </tbody>

      </table>

    </div>

  </div>

</section>


<!-- MESSAGES -->

<section id="messagesView" class="view">

  <div class="section-heading">

    <div>
      <h2>Messages</h2>
      <p>Latest messages across conversations.</p>
    </div>

    <button class="secondary-btn" onclick="loadMessages()">Refresh</button>

  </div>

  <div class="card panel">

    <div id="messagesList"></div>

  </div>

</section>


<!-- MODES -->

<section id="modesView" class="view">

  <div class="section-heading">

    <div>
      <h2>AI Modes</h2>
      <p>Model routing configuration.</p>
    </div>

  </div>

  <div id="modesGrid" class="mode-grid"></div>

</section>


<!-- POSTBACKS -->

<section id="postbacksView" class="view">

  <div class="section-heading">

    <div>
      <h2>Postbacks</h2>
      <p>Incoming funnel events.</p>
    </div>

    <button class="secondary-btn" onclick="loadPostbacks()">Refresh</button>

  </div>

  <div class="card table-card">

    <div class="table-scroll">

      <table>

        <thead>
          <tr>
            <th>Time</th>
            <th>Event</th>
            <th>Client</th>
            <th>Amount</th>
            <th>Status</th>
          </tr>
        </thead>

        <tbody id="postbacksTable"></tbody>

      </table>

    </div>

  </div>

</section>


<!-- SECURITY -->


<section id="aiView" class="view">

<div class="ares-ai-wrap">

  <div class="ares-ai-hero">
    <div>
      <div class="ares-ai-title">ARES ANALYST</div>
      <div class="ares-ai-subtitle">Strategic Intelligence · Business Analysis</div>
      <div class="ares-ai-model">CLAUDE OPUS 5 · READ ONLY</div>
    </div>

    <div>
      <button class="ares-ai-run" id="aresA3Run" onclick="runA3Analysis()">
        RUN DEEP ANALYSIS
      </button>
      <div class="ares-ai-status" id="aresA3Status">
        Анализ не запускался
      </div>
    </div>
  </div>

  <div class="ares-ai-grid">

    <div class="ares-ai-card">
      <div class="ares-ai-label">Revenue</div>
      <div class="ares-ai-value" id="a3Revenue">—</div>
    </div>

    <div class="ares-ai-card">
      <div class="ares-ai-label">Net Profit</div>
      <div class="ares-ai-value" id="a3Profit">—</div>
    </div>

    <div class="ares-ai-card">
      <div class="ares-ai-label">AI Cost</div>
      <div class="ares-ai-value" id="a3AICost">—</div>
    </div>

    <div class="ares-ai-card">
      <div class="ares-ai-label">Operating Cost</div>
      <div class="ares-ai-value" id="a3Burn">—</div>
    </div>

  </div>

  <div class="ares-ai-section">
    <h3>BUSINESS HEALTH</h3>
    <div class="ares-ai-text" id="a3Health">
      Нажми RUN DEEP ANALYSIS для анализа бизнеса.
    </div>
  </div>

  <div class="ares-ai-section">
    <h3>FUNNEL</h3>

    <div class="ares-ai-grid">

      <div class="ares-ai-card">
        <div class="ares-ai-label">Clicks</div>
        <div class="ares-ai-value" id="a3Clicks">—</div>
      </div>

      <div class="ares-ai-card">
        <div class="ares-ai-label">Registrations</div>
        <div class="ares-ai-value" id="a3Registrations">—</div>
      </div>

      <div class="ares-ai-card">
        <div class="ares-ai-label">Conversions</div>
        <div class="ares-ai-value" id="a3Conversions">—</div>
      </div>

      <div class="ares-ai-card">
        <div class="ares-ai-label">Revenue / Click</div>
        <div class="ares-ai-value" id="a3RPC">—</div>
      </div>

    </div>
  </div>

  <div class="ares-ai-section">
    <h3>TRAFFIC PERFORMANCE</h3>
    <div class="ares-ai-traffic" id="a3Traffic">
      <div class="ares-ai-empty">Нет данных</div>
    </div>
  </div>

  <div class="ares-ai-section">
    <h3>A3 RECOMMENDATION</h3>
    <div class="ares-ai-text" id="a3Recommendation">
      Анализ ещё не запускался.
    </div>
  </div>

  <div class="ares-ai-section">
    <h3>OPPORTUNITIES</h3>
    <div class="ares-ai-list" id="a3Opportunities"></div>
  </div>

  <div class="ares-ai-section">
    <h3>RISKS</h3>
    <div class="ares-ai-list" id="a3Risks"></div>
  </div>

  <div class="ares-ai-section">
    <h3>ANOMALIES</h3>
    <div class="ares-ai-list" id="a3Anomalies"></div>
  </div>

  <div class="ares-ai-section">
    <h3>EXPERIMENTS</h3>
    <div class="ares-ai-list" id="a3Experiments"></div>
  </div>

  <div class="ares-ai-section">
    <h3>NEXT ACTIONS</h3>
    <div class="ares-ai-list" id="a3Actions"></div>
  </div>

  <div class="ares-ai-section">
    <h3>DATA GAPS</h3>
    <div class="ares-ai-list" id="a3DataGaps"></div>
  </div>

  <div class="ares-ai-section">
    <h3>CONFIDENCE</h3>
    <div class="ares-ai-value" id="a3Confidence">—</div>
  </div>

</div>

</section>

<style>
.ares-ai-wrap{
  display:flex;
  flex-direction:column;
  gap:18px;
}

.ares-ai-hero{
  display:flex;
  justify-content:space-between;
  align-items:center;
  gap:20px;
  padding:24px;
  border:1px solid rgba(255,255,255,.08);
  border-radius:18px;
  background:linear-gradient(135deg,rgba(255,255,255,.055),rgba(255,255,255,.018));
}

.ares-ai-title{
  font-size:26px;
  font-weight:700;
  letter-spacing:-.5px;
}

.ares-ai-subtitle{
  margin-top:5px;
  color:var(--muted,#8d93a1);
  font-size:13px;
}

.ares-ai-model{
  display:inline-flex;
  margin-top:12px;
  padding:6px 10px;
  border-radius:999px;
  background:rgba(255,255,255,.06);
  color:#b9bec9;
  font-size:11px;
  letter-spacing:.5px;
}

.ares-ai-run{
  border:0;
  border-radius:12px;
  padding:13px 18px;
  font-weight:700;
  cursor:pointer;
  background:#fff;
  color:#111;
}

.ares-ai-status{
  margin-top:9px;
  color:var(--muted,#8d93a1);
  font-size:11px;
}

.ares-ai-grid{
  display:grid;
  grid-template-columns:repeat(4,minmax(0,1fr));
  gap:12px;
}

.ares-ai-card,
.ares-ai-section{
  border:1px solid rgba(255,255,255,.07);
  border-radius:16px;
  background:rgba(255,255,255,.025);
}

.ares-ai-card{
  padding:18px;
}

.ares-ai-section{
  padding:20px;
}

.ares-ai-section h3{
  margin:0 0 14px;
  font-size:13px;
}

.ares-ai-label{
  color:var(--muted,#8d93a1);
  font-size:10px;
  text-transform:uppercase;
  letter-spacing:.7px;
}

.ares-ai-value{
  margin-top:8px;
  font-size:22px;
  font-weight:700;
}

.ares-ai-text{
  color:#d8dbe2;
  line-height:1.65;
  white-space:pre-wrap;
}

.ares-ai-list{
  display:flex;
  flex-direction:column;
  gap:9px;
}

.ares-ai-item{
  padding:12px 14px;
  border-radius:11px;
  background:rgba(255,255,255,.035);
  color:#d9dce3;
  line-height:1.5;
}

.ares-ai-traffic{
  display:flex;
  flex-direction:column;
  gap:9px;
}

.ares-ai-traffic-row{
  display:grid;
  grid-template-columns:1.2fr .6fr .8fr .6fr;
  gap:12px;
  align-items:center;
  padding:12px 14px;
  border-radius:11px;
  background:rgba(255,255,255,.035);
}

.ares-ai-empty{
  color:var(--muted,#8d93a1);
}

@media(max-width:900px){
  .ares-ai-grid{
    grid-template-columns:repeat(2,minmax(0,1fr));
  }
}

@media(max-width:600px){
  .ares-ai-hero{
    flex-direction:column;
    align-items:flex-start;
  }

  .ares-ai-grid{
    grid-template-columns:1fr;
  }
}
</style>

<section id="experimentsView" class="view">
  <div class="section-heading">
    <div>
      <h2>Experiments</h2>
      <p>Controlled testing, statistical evidence and rollout decisions.</p>
    </div>
    <button class="btn" id="experimentsRefreshBtn" onclick="loadExperiments(true)">
      REFRESH
    </button>
  </div>

  <div class="grid grid-4" style="margin-bottom:18px;">
    <div class="card">
      <div class="muted">Experiments</div>
      <div class="kpi" id="expTotal">—</div>
    </div>
    <div class="card">
      <div class="muted">Running</div>
      <div class="kpi" id="expRunning">—</div>
    </div>
    <div class="card">
      <div class="muted">Pending approval</div>
      <div class="kpi" id="expPending">—</div>
    </div>
    <div class="card">
      <div class="muted">Enabled traffic</div>
      <div class="kpi" id="expTraffic">—</div>
    </div>
  </div>

  <div class="card table-card">
    <div class="table-scroll">
      <table>
        <thead>
          <tr>
            <th>Experiment</th>
            <th>Status</th>
            <th>Traffic</th>
            <th>Control</th>
            <th>Test</th>
            <th>Control CR</th>
            <th>Test CR</th>
            <th>Lift</th>
            <th>p-value</th>
            <th>Decision</th>
          </tr>
        </thead>
        <tbody id="experimentsTable">
          <tr>
            <td colspan="10">
              <div class="empty">Loading experiments...</div>
            </td>
          </tr>
        </tbody>
      </table>
    </div>
  </div>

  <div id="experimentDetail" style="margin-top:18px;">
    <div class="card">
      <div class="empty">Select an experiment to inspect statistical evidence.</div>
    </div>
  </div>
</section>

<section id="securityView" class="view">

  <div class="section-heading">

    <div>
      <h2>Security</h2>
      <p>Runtime security status.</p>
    </div>

  </div>

  <div class="security-grid">

    <div class="security-item">
      <div class="security-item-label">Admin Session</div>
      <div class="security-item-status">
        <span class="mini-dot"></span> Active
      </div>
    </div>

    <div class="security-item">
      <div class="security-item-label">Database</div>
      <div class="security-item-status">
        <span class="mini-dot"></span> Healthy
      </div>
    </div>

    <div class="security-item">
      <div class="security-item-label">Telegram</div>
      <div class="security-item-status">
        <span class="mini-dot"></span> Connected
      </div>
    </div>

    <div class="security-item">
      <div class="security-item-label">Postback Receiver</div>
      <div class="security-item-status">
        <span class="mini-dot"></span> Protected
      </div>
    </div>

    <div class="security-item">
      <div class="security-item-label">Rate Limiting</div>
      <div class="security-item-status">
        <span class="mini-dot"></span> Active
      </div>
    </div>

    <div class="security-item">
      <div class="security-item-label">Audit Logging</div>
      <div class="security-item-status">
        <span class="mini-dot"></span> Recording
      </div>
    </div>

  </div>

</section>


<!-- AUDIT -->

<section id="auditView" class="view">

  <div class="section-heading">

    <div>
      <h2>Audit Log</h2>
      <p>Administrative and security events.</p>
    </div>

    <button class="secondary-btn" onclick="loadAudit()">Refresh</button>

  </div>

  <div class="card table-card">

    <div class="table-scroll">

      <table>

        <thead>
          <tr>
            <th>Time</th>
            <th>Action</th>
            <th>Client</th>
            <th>IP</th>
            <th>Details</th>
          </tr>
        </thead>

        <tbody id="auditTable"></tbody>

      </table>

    </div>

  </div>

</section>

</div>
</main>
</div>


<!-- CLIENT DRAWER -->

<div id="overlay" class="overlay" onclick="closeClient()"></div>

<aside id="clientDrawer" class="drawer">

  <div class="drawer-head">

    <div>
      <div id="drawerTitle" class="drawer-title">Client</div>
      <div id="drawerSub" class="drawer-sub">Loading...</div>
    </div>

    <button class="close" onclick="closeClient()">×</button>

  </div>

  <div id="drawerBody" class="drawer-body">
    <div class="empty">Loading...</div>
  </div>

</aside>


<!-- COMMAND -->

<div id="commandModal" class="modal">

  <div class="modal-box command">

    <div class="modal-head">
      <h3>Command Palette</h3>
      <button class="close" onclick="closeCommand()">×</button>
    </div>

    <input
      id="commandSearch"
      class="command-search"
      placeholder="Search commands..."
      oninput="filterCommands()"
    >

    <div id="commandList" class="command-list">

      <div class="command-item" data-command="dashboard" onclick="command('dashboard')">
        ⌂ <span>Open Dashboard</span>
      </div>

      <div class="command-item" data-command="clients" onclick="command('clients')">
        ♙ <span>Open Clients</span>
      </div>

      <div class="command-item" data-command="messages" onclick="command('messages')">
        ◌ <span>Open Messages</span>
      </div>

      <div class="command-item" data-command="modes" onclick="command('modes')">
        ✦ <span>Open AI Modes</span>
      </div>

      <div class="command-item" data-command="postbacks" onclick="command('postbacks')">
        ⌁ <span>Open Postbacks</span>
      </div>

      <div class="command-item" data-command="security" onclick="command('security')">
        ◈ <span>Open Security</span>
      </div>

      <div class="command-item" data-command="audit" onclick="command('audit')">
        ≡ <span>Open Audit Log</span>
      </div>

    </div>

  </div>

</div>


<!-- CONFIRM -->

<div id="confirmModal" class="modal">

  <div class="modal-box">

    <div class="modal-head">
      <h3 id="confirmTitle">Confirm action</h3>
      <button class="close" onclick="closeConfirm()">×</button>
    </div>

    <div id="confirmText" style="color:#888b94;font-size:10px;line-height:1.6"></div>

    <div class="btn-row">

      <button class="secondary-btn" onclick="closeConfirm()">
        Cancel
      </button>

      <button id="confirmButton" class="danger-btn">
        Confirm
      </button>

    </div>

  </div>

</div>


<div id="toast" class="toast"></div>


<script>

let token = localStorage.getItem('admin_token') || '';
let clientsCache = [];
let currentClient = null;
let botEnabled = true;
let currentTab = 'dashboard';

const MODELS = {
  casual: 'DeepSeek V4 Flash',
  hard: 'GPT-5.6 Luna',
  analyst: 'Claude Opus 5',
  retention: 'DeepSeek V4 Flash',
  agent: 'GPT-5.6 Luna'
};

const MODE_DESCRIPTIONS = {
  casual: 'Default conversational mode for normal client interactions.',
  hard: 'Escalated reasoning mode for difficult or complex conversations.',
  analyst: 'Analysis-oriented mode for understanding conversation state.',
  retention: 'Retention-oriented mode activated for post-deposit flows.',
  agent: 'High-capability agent mode for advanced operational conversations.'
};

async function api(url, opts = {}) {

  const headers = {
    'Content-Type':'application/json',
    ...(opts.headers || {})
  };

  if(token){
    headers['X-Admin-Token'] = token;
  }

  const response = await fetch(url,{
    ...opts,
    headers
  });

  if(response.status === 401){
    token = '';
    localStorage.removeItem('admin_token');
    showToast('Session expired');
    setTimeout(login,300);
    throw new Error('unauthorized');
  }

  if(!response.ok){

    let message = 'Request failed';

    try{
      const data = await response.json();
      message = data.detail || message;
    }catch(e){}

    throw new Error(message);
  }

  return response.json();
}


async function login(){

  const password = prompt('Admin password');

  if(!password){
    return;
  }

  try{

    const response = await fetch('/api/auth/login',{
      method:'POST',
      headers:{'Content-Type':'application/json'},
      body:JSON.stringify({password})
    });

    if(!response.ok){
      showToast('Invalid password');
      return;
    }

    const data = await response.json();

    token = data.token;

    localStorage.setItem('admin_token',token);

    showToast('Authenticated');

    connectRealtime();

    await loadDashboard();

  }catch(error){

    showToast('Login failed');

  }

}


async function logout(){

  try{
    await api('/api/auth/logout',{method:'POST'});
  }catch(e){}

  token='';
  localStorage.removeItem('admin_token');

  showToast('Logged out');

  setTimeout(login,500);
}


function showToast(message){

  const toast = document.getElementById('toast');

  toast.textContent = message;
  toast.classList.add('show');

  clearTimeout(window.toastTimer);

  window.toastTimer = setTimeout(()=>{
    toast.classList.remove('show');
  },2500);

}


function escapeHTML(value){

  return String(value ?? '')
    .replaceAll('&','&amp;')
    .replaceAll('<','&lt;')
    .replaceAll('>','&gt;')
    .replaceAll('"','&quot;')
    .replaceAll("'","&#039;");

}


function formatTime(value){

  if(!value) return '—';

  const d = new Date(value);

  if(Number.isNaN(d.getTime())) return '—';

  return d.toLocaleTimeString([],{
    hour:'2-digit',
    minute:'2-digit',
    second:'2-digit'
  });

}


function formatDate(value){

  if(!value) return '—';

  const d = new Date(value);

  if(Number.isNaN(d.getTime())) return '—';

  return d.toLocaleString([],{
    day:'2-digit',
    month:'2-digit',
    hour:'2-digit',
    minute:'2-digit'
  });

}


function switchTab(tab){

  currentTab = tab;

  document.querySelectorAll('.nav-item').forEach(item=>{
    item.classList.toggle('active',item.dataset.tab === tab);
  });

  document.querySelectorAll('.view').forEach(view=>{
    view.classList.remove('active');
  });

  const view = document.getElementById(tab+'View');

  if(view){
    view.classList.add('active');
  }

  const names = {
    dashboard:['Dashboard','Overview'],
    clients:['Clients','Conversations'],
    messages:['Messages','Conversation stream'],
    modes:['AI Modes','Model routing'],
    postbacks:['Postbacks','Funnel stream'],
    security:['Security','System status'],
    audit:['Audit Log','Administrative events'],
    ai:['AI Analytics','Strategic Intelligence'],
    experiments:['Experiments','Controlled experiments']
  };

  document.getElementById('pageName').textContent = names[tab]?.[0] || tab;
  document.getElementById('pageSub').textContent = names[tab]?.[1] || '';

  refreshCurrent();

}


function refreshCurrent(){

  if(currentTab === 'dashboard') return loadDashboard();
  if(currentTab === 'clients') return loadClients();
  if(currentTab === 'messages') return loadMessages();
  if(currentTab === 'modes') return loadModes();
  if(currentTab === 'postbacks') return loadPostbacks();
  if(currentTab === 'audit') return loadAudit();
  if(currentTab === 'experiments') return loadExperiments();

}


async function loadDashboard(){

  try{

    const [analytics,bot,postbacks,messages] = await Promise.all([
      api('/api/analytics'),
      api('/api/bot/status'),
      api('/api/postbacks?limit=8'),
      api('/api/messages')
    ]);

    updateRealtimeKpi('kpiLeads', analytics.leads ?? 0);
    updateRealtimeKpi('kpiDeposits', analytics.deposits ?? 0);
    updateRealtimeKpi('kpiActive', analytics.active ?? 0);
    updateRealtimeKpi('kpiMessages', messages.length ?? 0);

    document.getElementById('kpiConversion').textContent =
      `${analytics.conversion ?? 0}% conversion`;

    updateBotUI(bot.enabled);

    renderActivity(postbacks,messages);

    document.getElementById('syncText').textContent =
      `Synced ${new Date().toLocaleTimeString()}`;

  }catch(error){

    if(error.message !== 'unauthorized'){
      showToast(error.message);
    }

  }

}


function updateBotUI(enabled){

  botEnabled = !!enabled;

  const toggle = document.getElementById('botToggle');

  toggle.classList.toggle('on',botEnabled);

  document.getElementById('kpiBot').textContent =
    botEnabled ? 'ON' : 'OFF';

  document.getElementById('kpiBotText').textContent =
    botEnabled ? 'Autonomous processing' : 'Paused';

}


function renderActivity(postbacks,messages){

  const box = document.getElementById('activityList');

  const events = [];

  (postbacks || []).forEach(item=>{
    events.push({
      time:item.created_at,
      type:'postback',
      text:`Postback <strong>${escapeHTML(item.event)}</strong> received for client <strong>#${escapeHTML(item.user_id)}</strong>${item.amount ? ` · <span class="green">$${escapeHTML(item.amount)}</span>` : ''}`,
      color:item.event === 'deposit_success' ? 'green' : 'yellow'
    });
  });

  (messages || []).slice(0,5).forEach(item=>{
    events.push({
      time:null,
      type:'message',
      text:`${item.role === 'user' ? 'Client' : 'AI'} message · <strong>#${escapeHTML(item.chat_id)}</strong>`,
      color:item.role === 'user' ? 'yellow' : 'red'
    });
  });

  if(!events.length){
    box.innerHTML='<div class="empty">No activity yet.</div>';
    return;
  }

  box.innerHTML = events.slice(0,10).map(event=>`

    <div class="event">

      <div class="event-time">
        ${formatTime(event.time)}
      </div>

      <div class="event-line ${event.color}"></div>

      <div class="event-text">
        ${event.text}
      </div>

    </div>

  `).join('');

}


async function loadClients(){

  try{

    clientsCache = await api('/api/clients');

    renderClients();

  }catch(error){

    showToast(error.message);

  }

}


function renderClients(){

  const tbody = document.getElementById('clientsTable');

  const search =
    (document.getElementById('clientSearch')?.value || '')
      .trim()
      .toLowerCase();

  const rows = clientsCache.filter(client=>{

    const haystack = [
      client.client_id,
      client.chat_id,
      client.first_name,
      client.last_name,
      client.username,
      client.stage,
      client.regime,
      client.tags
    ].join(' ').toLowerCase();

    return !search || haystack.includes(search);

  });

  if(!rows.length){

    tbody.innerHTML = `
      <tr>
        <td colspan="5">
          <div class="empty">No clients found.</div>
        </td>
      </tr>
    `;

    return;

  }

  tbody.innerHTML = rows.slice(0,100).map(client=>`

    <tr onclick="openClient('${escapeHTML(client.client_id || client.chat_id)}')">

      <td>

        <div class="client-name">
          ${escapeHTML(client.first_name || client.username || 'Unknown')}
        </div>

        <div class="client-id">
          ${escapeHTML(client.client_id || '#'+client.chat_id)}
        </div>

      </td>

      <td>

        <span class="badge badge-${escapeHTML(client.regime)}">
          ${escapeHTML(client.regime)}
        </span>

      </td>

      <td>

        <span>
          ${escapeHTML(client.stage || 'new')}
        </span>

      </td>

      <td>

        ${'●'.repeat(Math.min(Number(client.priority || 0),5))}

        <span style="color:#45474f">
          ${'●'.repeat(Math.max(0,5-Math.min(Number(client.priority || 0),5)))}
        </span>

      </td>

      <td>

        ${formatDate(client.last_message_at)}

      </td>

    </tr>

  `).join('');

}


async function runClientA3(chatId){
  const box = document.getElementById('clientA3Result');
  if (!box) return;

  box.innerHTML = '<div class="muted">A3 is analyzing...</div>';

  try{
    const result = await api(
      '/api/ai/analyst/' + encodeURIComponent(chatId),
      {
        method: 'POST',
        headers: {'Content-Type':'application/json'},
        body: JSON.stringify({
          question: 'Проанализируй текущего клиента для оператора ARES. Оцени стадию воронки, состояние диалога, намерение клиента, основные риски и точки трения, положительные сигналы и рекомендуемое следующее действие. Анализ должен быть только внутренним и read-only.'
        })
      }
    );

    if (!result || result.ok === false){
      throw new Error(result?.error || 'analysis_failed');
    }

    const esc = (v) => escapeHTML(String(v ?? '—'));
    const list = (items) => Array.isArray(items) && items.length
      ? '<ul>' + items.map(x => '<li>' + esc(x) + '</li>').join('') + '</ul>'
      : '<div class="muted">Нет данных</div>';

    box.innerHTML = `
      <div style="display:grid;gap:10px;">
        <div><b>Stage:</b> ${esc(result.stage_assessment)}</div>
        <div><b>Conversation health:</b> ${esc(result.conversation_health)}</div>
        <div><b>Intent:</b> ${esc(result.customer_intent)}</div>
        <div><b>Main risk:</b> ${esc(result.main_risk)}</div>
        <div>
          <b>Friction points</b>
          ${list(result.friction_points)}
        </div>
        <div>
          <b>Positive signals</b>
          ${list(result.positive_signals)}
        </div>
        <div><b>Next action:</b> ${esc(result.recommended_next_action)}</div>
        <div><b>Experiment hypothesis:</b> ${esc(result.experiment_hypothesis)}</div>
        <div><b>Confidence:</b> ${esc(result.confidence)}</div>
      </div>
    `;
  }catch(e){
    console.error('A3 client analysis failed', e);
    box.innerHTML =
      '<div class="muted">A3 analysis failed: ' +
      escapeHTML(e.message || 'unknown error') +
      '</div>';
  }
}


async function openClient(identifier){

  currentClient = identifier;

  document.getElementById('overlay').classList.add('active');
  document.getElementById('clientDrawer').classList.add('active');

  document.getElementById('drawerTitle').textContent =
    'Client 360';

  document.getElementById('drawerSub').textContent =
    'Loading profile...';

  document.getElementById('drawerBody').innerHTML =
    '<div class="empty">Loading...</div>';

  try{

    const data = await api(
      `/api/clients/${encodeURIComponent(identifier)}`
    );

    const c = data.client || {};
    const messages = data.messages || [];
    const events = data.events || [];
    const funnel = data.funnel || [];
    const attribution = c.attribution || {};

    const a3Block = `
      <div class="card" style="margin-top:16px;">
        <div style="display:flex;align-items:center;justify-content:space-between;gap:12px;">
          <div>
            <div style="font-weight:700;">A3 Analyst</div>
            <div class="muted">Read-only analysis of this client</div>
          </div>
          <button class="btn" onclick="runClientA3('${c.chat_id}')">
            RUN A3 ANALYSIS
          </button>
        </div>
        <div id="clientA3Result" style="margin-top:14px;">
          <div class="muted">Analysis not run yet.</div>
        </div>
      </div>
    `;

    document.getElementById('drawerTitle').textContent =
      c.client_id || `#${c.chat_id}`;

    document.getElementById('drawerSub').textContent =
      c.username
        ? '@' + c.username
        : (c.first_name || 'Client profile');

    const funnelStages = [
      'new',
      'visited',
      'registration_started',
      'registered',
      'card_added',
      'deposit_attempt',
      'deposited',
      'withdraw_request',
      'withdrawn',
      'rejected'
    ];

    const currentStage = c.stage || 'new';
    const currentIndex = funnelStages.indexOf(currentStage);

    const funnelHTML = `
      <div style="
        display:flex;
        flex-direction:column;
        gap:6px;
        margin-top:10px;
      ">

        ${funnelStages.map((stage,index)=>{

          const passed = currentIndex >= 0 && index < currentIndex;
          const current = stage === currentStage;

          return `
            <div style="
              display:flex;
              align-items:center;
              gap:10px;
              padding:8px 10px;
              border-radius:8px;
              background:${current ? 'rgba(255,255,255,.08)' : 'rgba(255,255,255,.025)'};
              border:1px solid ${current ? 'rgba(255,255,255,.18)' : 'rgba(255,255,255,.05)'};
            ">

              <div style="
                width:9px;
                height:9px;
                border-radius:50%;
                flex:none;
                background:${current || passed ? '#fff' : '#45474f'};
                box-shadow:${current ? '0 0 10px rgba(255,255,255,.45)' : 'none'};
              "></div>

              <div style="
                flex:1;
                font-size:10px;
                color:${current ? '#fff' : passed ? '#aaa' : '#555861'};
                text-transform:uppercase;
                letter-spacing:.04em;
              ">
                ${escapeHTML(stage)}
              </div>

              <div style="
                font-size:8px;
                color:${current ? '#aaa' : '#555861'};
              ">
                ${current ? 'CURRENT' : passed ? 'DONE' : '—'}
              </div>

            </div>
          `;

        }).join('')}

      </div>

      <div style="margin-top:14px">

        <div style="
          font-size:9px;
          color:#666;
          text-transform:uppercase;
          letter-spacing:.08em;
          margin-bottom:7px;
        ">
          Transition history
        </div>

        ${
          funnel.length
          ? funnel.map(item=>`

              <div class="event-small">

                <strong>
                  ${escapeHTML(item.old_stage || 'new')}
                  → ${escapeHTML(item.new_stage)}
                </strong>

                <div style="font-size:9px;color:#666;margin-top:3px">
                  ${escapeHTML(item.source || 'system')}
                  ${item.event ? ' · '+escapeHTML(item.event) : ''}
                  ${item.created_at ? ' · '+formatDate(item.created_at) : ''}
                </div>

              </div>

            `).join('')
          : '<div class="empty">No stage transitions yet.</div>'
        }

      </div>
    `;

    const eventsHTML = events.length
      ? events.map(event=>`

          <div class="event-small">

            <strong>
              ${escapeHTML(event.event)}
            </strong>

            ${event.amount != null
              ? ` · $${escapeHTML(String(event.amount))}`
              : ''
            }

            ${event.created_at
              ? `<div style="font-size:9px;color:#666;margin-top:3px">
                   ${formatDate(event.created_at)}
                 </div>`
              : ''
            }

          </div>

        `).join('')
      : '<div class="empty">No postbacks.</div>';

    const messagesHTML = messages.length
      ? messages.slice(-30).map(message=>`

          <div class="message ${message.role === 'user' ? 'user' : 'assistant'}">

            <div style="font-size:8px;color:#555861;margin-bottom:4px">
              ${escapeHTML(message.role)}
              ${message.created_at
                ? ' · '+formatDate(message.created_at)
                : ''
              }
            </div>

            ${escapeHTML(message.text)}

          </div>

        `).join('')
      : '<div class="empty">No messages.</div>';

    document.getElementById('drawerBody').innerHTML = `

      <div class="profile">

        <div class="profile-cell">

          <div class="profile-label">Client ID</div>

          <div class="profile-value">
            ${escapeHTML(c.client_id || '—')}
          </div>

        </div>

        <div class="profile-cell">

          <div class="profile-label">Stage</div>

          <div class="profile-value">
            ${escapeHTML(c.stage || 'new')}
          </div>

        </div>

        <div class="profile-cell">

          <div class="profile-label">Mode</div>

          <div class="profile-value">
            ${escapeHTML(c.regime || 'casual')}
          </div>

        </div>

        <div class="profile-cell">

          <div class="profile-label">Telegram</div>

          <div class="profile-value">
            #${escapeHTML(c.chat_id)}
          </div>

        </div>

        <div class="profile-cell">

          <div class="profile-label">Blocked</div>

          <div class="profile-value">
            ${c.blocked ? 'Yes' : 'No'}
          </div>

        </div>

        <div class="profile-cell">

          <div class="profile-label">Manual</div>

          <div class="profile-value">
            ${c.manual_mode ? 'Enabled' : 'Disabled'}
          </div>

        </div>

      </div>


      <div class="drawer-section">

      ${a3Block}

        <div class="drawer-section-title">
          Funnel
        </div>

        <div class="event-small">

          <strong>
            CURRENT: ${escapeHTML(c.stage || 'new')}
          </strong>

        </div>

        ${funnelHTML}

      </div>


      <div class="drawer-section">

        <div class="drawer-section-title">
          Attribution
        </div>

        <div style="color:#aaa;font-size:10px;line-height:1.8">

          <div>
            <strong>Source:</strong>
            ${escapeHTML(attribution.source || '—')}
          </div>

          <div>
            <strong>Campaign:</strong>
            ${escapeHTML(attribution.campaign || '—')}
          </div>

          <div>
            <strong>Placement:</strong>
            ${escapeHTML(attribution.placement || '—')}
          </div>

          <div>
            <strong>Creative:</strong>
            ${escapeHTML(attribution.creative || '—')}
          </div>

          <div>
            <strong>Click ID:</strong>
            ${escapeHTML(attribution.click_id || '—')}
          </div>

        </div>

      </div>


      <div class="drawer-section">

        <div class="drawer-section-title">
          Controls
        </div>

        <div class="controls">

          <button class="control-btn"
            onclick="patchClient('${escapeHTML(c.chat_id)}',{manual_mode:${!c.manual_mode}})">
            ${c.manual_mode ? 'Disable Manual' : 'Enable Manual'}
          </button>

          <button class="control-btn"
            onclick="patchClient('${escapeHTML(c.chat_id)}',{blocked:${!c.blocked}})">
            ${c.blocked ? 'Unblock' : 'Block'}
          </button>

          <button class="control-btn"
            onclick="cyclePriority('${escapeHTML(c.chat_id)}',${Number(c.priority || 0)})">
            Priority
          </button>

        </div>

      </div>


      <div class="drawer-section">

        <div class="drawer-section-title">
          Tags
        </div>

        <div style="color:#aaa;font-size:10px">
          ${escapeHTML(c.tags || 'No tags')}
        </div>

      </div>


      <div class="drawer-section">

        <div class="drawer-section-title">
          Postbacks
        </div>

        ${eventsHTML}

      </div>


      <div class="drawer-section">

        <div class="drawer-section-title">
          Messages
        </div>

        ${messagesHTML}

      </div>

    `;

  }catch(error){

    showToast(error.message);

  }

}


function closeClient(){

  document.getElementById('overlay').classList.remove('active');
  document.getElementById('clientDrawer').classList.remove('active');

  currentClient = null;

}


async function patchClient(id,data){

  try{

    await api(`/api/clients/${id}`,{
      method:'PATCH',
      body:JSON.stringify(data)
    });

    showToast('Client updated');

    await openClient(id);
    await loadClients();

  }catch(error){

    showToast(error.message);

  }

}


async function cyclePriority(id,current){

  const next = current >= 5 ? 0 : current + 1;

  await patchClient(id,{priority:next});

}


async function loadMessages(){

  try{

    const messages = await api('/api/messages');

    const box = document.getElementById('messagesList');

    if(!messages.length){

      box.innerHTML='<div class="empty">No messages yet.</div>';

      return;
    }

    box.innerHTML = messages.slice(0,100).map(message=>`

      <div class="message ${message.role === 'user' ? 'user' : 'assistant'}"
           onclick="openClient(${Number(message.chat_id)})"
           style="cursor:pointer">

        <div style="font-size:8px;color:#555861;margin-bottom:4px">
          #${escapeHTML(message.chat_id)} · ${escapeHTML(message.role)}
        </div>

        ${escapeHTML(message.text)}

      </div>

    `).join('');

  }catch(error){

    showToast(error.message);

  }

}


function loadModes(){

  const grid = document.getElementById('modesGrid');

  grid.innerHTML = Object.entries(MODELS).map(([name,model])=>`

    <div class="mode-card ${name === 'casual' ? 'active' : ''}">

      <div class="mode-card-name">
        ${name.toUpperCase()}
      </div>

      <div class="mode-card-model">
        ${escapeHTML(model)}
      </div>

      <div class="mode-card-desc">
        ${escapeHTML(MODE_DESCRIPTIONS[name])}
      </div>

      <div class="mode-card-status">
        ● CONFIGURED
      </div>

    </div>

  `).join('');

}


async function switchMode(mode){

  document.querySelectorAll('.mode').forEach(item=>{
    item.classList.toggle(
      'active',
      item.dataset.mode === mode
    );
  });

  document.getElementById('currentModel').textContent =
    MODELS[mode] || MODELS.casual;

  showToast(`Mode: ${mode.toUpperCase()}`);

}


async function toggleBot(){

  try{

    const result = await api('/api/bot/toggle',{
      method:'POST'
    });

    updateBotUI(result.enabled);

    showToast(
      result.enabled
      ? 'Bot enabled'
      : 'Bot paused'
    );

  }catch(error){

    showToast(error.message);

  }

}


async function loadPostbacks(){

  try{

    const rows = await api('/api/postbacks?limit=100');

    const tbody = document.getElementById('postbacksTable');

    if(!rows.length){

      tbody.innerHTML=`
        <tr>
          <td colspan="5">
            <div class="empty">No postbacks yet.</div>
          </td>
        </tr>
      `;

      return;

    }

    tbody.innerHTML = rows.map(row=>`

      <tr onclick="openClient(${Number(row.user_id)})">

        <td>${formatDate(row.created_at)}</td>

        <td>
          <span class="badge ${row.event === 'deposit_success' ? 'badge-hard' : 'badge-casual'}">
            ${escapeHTML(row.event)}
          </span>
        </td>

        <td>#${escapeHTML(row.user_id)}</td>

        <td>
          ${row.amount ? '$'+escapeHTML(row.amount) : '—'}
        </td>

        <td>
          <span style="color:var(--green)">● processed</span>
        </td>

      </tr>

    `).join('');

  }catch(error){

    showToast(error.message);

  }

}


async function loadAudit(){

  try{

    const rows = await api('/api/audit?limit=100');

    const tbody = document.getElementById('auditTable');

    if(!rows.length){

      tbody.innerHTML=`
        <tr>
          <td colspan="5">
            <div class="empty">No audit events yet.</div>
          </td>
        </tr>
      `;

      return;

    }

    tbody.innerHTML = rows.map(row=>`

      <tr>

        <td>${formatDate(row.created_at)}</td>

        <td>
          <span class="badge badge-casual">
            ${escapeHTML(row.action)}
          </span>
        </td>

        <td>
          ${row.user_id ? '#'+escapeHTML(row.user_id) : '—'}
        </td>

        <td>
          ${escapeHTML(row.ip || '—')}
        </td>

        <td>
          ${escapeHTML(row.details || '—')}
        </td>

      </tr>

    `).join('');

  }catch(error){

    showToast(error.message);

  }

}


function openCommand(){

  document.getElementById('commandModal').classList.add('active');

  setTimeout(()=>{
    document.getElementById('commandSearch').focus();
  },50);

}


function closeCommand(){

  document.getElementById('commandModal').classList.remove('active');

  document.getElementById('commandSearch').value='';

  filterCommands();

}


function command(tab){

  closeCommand();
  switchTab(tab);

}


function filterCommands(){

  const q =
    document.getElementById('commandSearch')
      .value
      .toLowerCase();

  document.querySelectorAll('.command-item').forEach(item=>{
    item.style.display =
      item.dataset.command.includes(q)
      ? 'flex'
      : 'none';
  });

}


function closeConfirm(){

  document.getElementById('confirmModal').classList.remove('active');

}


document.addEventListener('keydown',event=>{

  if((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === 'k'){

    event.preventDefault();

    openCommand();

  }

  if(event.key === 'Escape'){

    closeCommand();
    closeConfirm();
    closeClient();

  }

});



/* ============================================================
   VALERIA — REALTIME WEBSOCKET
============================================================ */
let realtimeSocket = null;
let realtimeRetryTimer = null;
let realtimeConnected = false;
function setRealtimeStatus(connected){
  realtimeConnected = connected;
  const el = document.getElementById('realtimeStatus');
  if(!el) return;
  el.textContent = connected ? 'LIVE' : 'SYNC';
  el.style.color = connected
    ? 'var(--green)'
    : 'var(--muted)';
}

function realtimeVisualPulse(selector){
  const elements = document.querySelectorAll(selector);
  elements.forEach(el => {
    el.classList.remove('realtime-pulse');
    void el.offsetWidth;
    el.classList.add('realtime-pulse');
    setTimeout(() => {
      el.classList.remove('realtime-pulse');
    }, 1300);
  });
}
function realtimeBadgePulse(id){
  const el = document.getElementById(id);
  if(!el) return;
  el.classList.remove('realtime-badge-pulse');
  void el.offsetWidth;
  el.classList.add('realtime-badge-pulse');
  setTimeout(() => {
    el.classList.remove('realtime-badge-pulse');
  }, 500);
}


function updateRealtimeKpi(id, value){
  const el = document.getElementById(id);
  if(!el) return;
  animateNumber(el, value);
  realtimeKpiPulse(id);
}
function realtimeKpiPulse(id){
  const el = document.getElementById(id);
  if(!el) return;
  const card =
    el.closest('.kpi') ||
    el.closest('.card') ||
    el.parentElement;
  if(!card) return;
  card.classList.remove('realtime-kpi-active');
  void card.offsetWidth;
  card.classList.add('realtime-kpi-active');
  setTimeout(() => {
    card.classList.remove('realtime-kpi-active');
  }, 650);
}
function animateNumber(el, target){
  if(!el) return;
  const end = Number(
    String(target ?? '').replace(/[^\d.-]/g,'')
  );
  if(!Number.isFinite(end)){
    el.textContent = target ?? '—';
    return;
  }
  const start = Number(
    String(el.textContent || '').replace(/[^\d.-]/g,'')
  ) || 0;
  if(start === end){
    el.textContent = String(end);
    return;
  }
  const duration = 480;
  const startTime = performance.now();
  function frame(now){
    const progress = Math.min(
      (now - startTime) / duration,
      1
    );
    const eased = 1 - Math.pow(1 - progress, 3);
    const value = Math.round(
      start + (end - start) * eased
    );
    el.textContent = value.toLocaleString();
    if(progress < 1){
      requestAnimationFrame(frame);
    }
  }
  requestAnimationFrame(frame);
}
function realtimeHighlightClient(userId){
  const id = String(userId || '');
  if(!id) return;
  const elements = document.querySelectorAll(
    `[data-user-id="${CSS.escape(id)}"]`
  );
  elements.forEach(el => {
    el.classList.remove('realtime-highlight');
    void el.offsetWidth;
    el.classList.add('realtime-highlight');
    setTimeout(() => {
      el.classList.remove('realtime-highlight');
    }, 1300);
  });
}

async function realtimeRefreshMessagesKpi(){
  try{
    const messages = await api('/api/messages');
    updateRealtimeKpi(
      'kpiMessages',
      messages.length ?? 0
    );
  }catch(error){
    console.warn('Realtime messages KPI:', error);
  }
}
async function realtimeRefreshLeadKpi(){
  try{
    const analytics = await api('/api/analytics');
    updateRealtimeKpi(
      'kpiLeads',
      analytics.leads ?? 0
    );
  }catch(error){
    console.warn('Realtime leads KPI:', error);
  }
}
async function realtimeRefreshFunnelKpi(){
  try{
    const analytics = await api('/api/analytics');
    updateRealtimeKpi(
      'kpiLeads',
      analytics.leads ?? 0
    );
    updateRealtimeKpi(
      'kpiDeposits',
      analytics.deposits ?? 0
    );
    updateRealtimeKpi(
      'kpiActive',
      analytics.active ?? 0
    );
    const conversion =
      document.getElementById('kpiConversion');
    if(conversion){
      conversion.textContent =
        `${analytics.conversion ?? 0}% conversion`;
    }
  }catch(error){
    console.warn('Realtime funnel KPI:', error);
  }
}
function realtimeMessagePulse(){
  const selectors = [
    '#messagesList',
    '#clientsList',
    '#activityList'
  ];
  selectors.forEach(selector => {
    const el = document.querySelector(selector);
    if(!el) return;
    el.classList.remove('realtime-message-in');
    void el.offsetWidth;
    el.classList.add('realtime-message-in');
    setTimeout(() => {
      el.classList.remove('realtime-message-in');
    }, 1300);
  });
}
function realtimePostbackPulse(){
  const table = document.getElementById('postbacksTable');
  if(!table) return;
  table.classList.remove('realtime-message-in');
  void table.offsetWidth;
  table.classList.add('realtime-message-in');
  setTimeout(() => {
    table.classList.remove('realtime-message-in');
  }, 1300);
}

/* ============================================================
   PREMIUM UI HELPERS
   ============================================================ */
function animateNumber(el, target){
  if(!el) return;
  target = Number(target) || 0;
  const current = Number(
    String(el.textContent || '0').replace(/[^\d.-]/g,'')
  ) || 0;
  if(current === target){
    el.textContent = target;
    return;
  }
  const start = performance.now();
  const duration = 420;
  function frame(now){
    const progress = Math.min(
      1,
      (now - start) / duration
    );
    const eased =
      1 - Math.pow(1 - progress, 3);
    const value =
      Math.round(current + (target - current) * eased);
    el.textContent = value.toLocaleString();
    if(progress < 1){
      requestAnimationFrame(frame);
    }
  }
  requestAnimationFrame(frame);
}
function updateRealtimeKpi(id, value){
  const el = document.getElementById(id);
  if(!el) return;
  const card = el.closest('.kpi');
  animateNumber(el, value);
  if(card){
    card.classList.remove('realtime-kpi-active');
    void card.offsetWidth;
    card.classList.add('realtime-kpi-active');
    setTimeout(() => {
      card.classList.remove('realtime-kpi-active');
    }, 700);
  }
}
function pulseElement(el){
  if(!el) return;
  el.classList.remove('realtime-highlight');
  void el.offsetWidth;
  el.classList.add('realtime-highlight');
  setTimeout(() => {
    el.classList.remove('realtime-highlight');
  }, 1300);
}
function animateNewRows(selector){
  document.querySelectorAll(selector).forEach((row,index)=>{
    if(index > 7) return;
    row.classList.remove('realtime-row-enter');
    void row.offsetWidth;
    row.classList.add('realtime-row-enter');
  });
}
function smoothRefresh(fn){
  if(typeof fn !== 'function') return;
  requestAnimationFrame(() => {
    Promise.resolve(fn()).catch(() => {});
  });
}

function handleRealtimeEvent(message){
  if(!message || !message.type) return;
  const data = message.data || {};
  switch(message.type){
    case 'connected':
      break;
    case 'auth_ok':
      setRealtimeStatus(true);
      showToast('Realtime connected');
      break;
    case 'auth_error':
      setRealtimeStatus(false);
      if(realtimeSocket){
        try{
          realtimeSocket.close();
        }catch(e){}
      }
      break;
    case 'new_lead':
      realtimeVisualPulse('.live');
      realtimeKpiPulse('kpiLeads');
      showToast('New lead');
      realtimeRefreshLeadKpi();
      if(currentTab === 'clients'){
        loadClients();
      }
      break;
    case 'postback':
      realtimeVisualPulse('.live');
      realtimeBadgePulse('postbackBadge');
      realtimePostbackPulse();
      showToast(
        data.event
          ? 'Postback: ' + data.event
          : 'New postback'
      );
      realtimeRefreshFunnelKpi();
      if(currentTab === 'postbacks'){
        loadPostbacks();
      }
      break;
    case 'client_updated':
      realtimeVisualPulse('.live');
      realtimeHighlightClient(data.user_id);
      if(currentTab === 'clients'){
        loadClients();
      }
      if(currentTab === 'dashboard'){
        loadDashboard();
      }
      break;
    case 'message':
      realtimeVisualPulse('.live');
      realtimeMessagePulse();
      realtimeRefreshMessagesKpi();
      if(currentTab === 'messages'){
        loadMessages();
      }
      if(currentTab === 'clients'){
        loadClients();
      }
      break;
    case 'bot_status':
      if(
        typeof data.enabled === 'boolean' &&
        typeof updateBotUI === 'function'
      ){
        updateBotUI(data.enabled);
      }
      break;
  }
}
function connectRealtime(){
  if(!token){
    setRealtimeStatus(false);
    return;
  }
  if(
    realtimeSocket &&
    (
      realtimeSocket.readyState === WebSocket.OPEN ||
      realtimeSocket.readyState === WebSocket.CONNECTING
    )
  ){
    return;
  }
  setRealtimeStatus(false);
  const protocol =
    window.location.protocol === 'https:'
      ? 'wss'
      : 'ws';
  const wsUrl =
    protocol + '://' + window.location.host + '/ws';
  try{
    realtimeSocket = new WebSocket(wsUrl);
    realtimeSocket.onopen = function(){
      realtimeSocket.send(
        JSON.stringify({
          type: 'auth',
          token: token
        })
      );
    };
    realtimeSocket.onmessage = function(event){
      try{
        const message =
          JSON.parse(event.data);
        handleRealtimeEvent(message);
      }catch(error){
        console.error(
          'Realtime message error:',
          error
        );
      }
    };
    realtimeSocket.onerror = function(){
      setRealtimeStatus(false);
    };
    realtimeSocket.onclose = function(){
      setRealtimeStatus(false);
      realtimeSocket = null;
      clearTimeout(realtimeRetryTimer);
      realtimeRetryTimer = setTimeout(
        connectRealtime,
        5000
      );
    };
  }catch(error){
    setRealtimeStatus(false);
    clearTimeout(realtimeRetryTimer);
    realtimeRetryTimer = setTimeout(
      connectRealtime,
      5000
    );
  }
}
async function boot(){

  if(!token){

    await login();
    return;

  }

  try{

    await loadDashboard();

  }catch(error){

    if(error.message === 'unauthorized'){
      return;
    }

  }

}

boot();

connectRealtime();

setInterval(()=>{

  if(token && currentTab === 'dashboard'){
    loadDashboard();
  }

},15000);


/* ============================================================
   VALERIA UI MOTION HELPERS
   ============================================================ */
function valeriaAnimateList(selector){
  const items = document.querySelectorAll(selector);
  items.forEach((el,index)=>{
    el.style.animationDelay = Math.min(index * 0.025, .25) + 's';
    el.classList.add('realtime-message-in');
    setTimeout(()=>{
      el.classList.remove('realtime-message-in');
      el.style.animationDelay = '';
    }, 650 + Math.min(index * 25, 250));
  });
}
function valeriaPageMotion(){
  requestAnimationFrame(()=>{
    document.querySelectorAll(
      '.view.active .card,' +
      '.view.active .kpi,' +
      '.view.active .security-item,' +
      '.view.active .mode'
    ).forEach((el,index)=>{
      el.style.animation = 'none';
      void el.offsetWidth;
      el.style.animation =
        `valeriaViewIn .34s cubic-bezier(.2,.8,.2,1) ${Math.min(index*.035,.28)}s both`;
    });
  });
}
function valeriaButtonLoading(button, loading){
  if(!button) return;
  if(loading){
    if(button.dataset.originalText === undefined){
      button.dataset.originalText = button.textContent;
    }
    button.disabled = true;
    button.classList.add('valeria-loading');
  }else{
    button.disabled = false;
    button.classList.remove('valeria-loading');
    if(button.dataset.originalText !== undefined){
      button.textContent = button.dataset.originalText;
      delete button.dataset.originalText;
    }
  }
}



/* ============================================================
   VALERIA LIVE OPS v2 — REALTIME EVENT BUS
   ============================================================ */

(function(){

  'use strict';

  if(window.__VALERIA_LIVE_OPS_V2__) return;
  window.__VALERIA_LIVE_OPS_V2__ = true;

  const state = {
    unread:{
      messages:0,
      postbacks:0,
      clients:0
    },
    seen:new Set(),
    queue:[],
    processing:false,
    lastEvent:null,
    reconnectAttempts:0
  };

  /* ---------- DOM ---------- */

  function ensureLiveContainer(){

    let box = document.getElementById('valeriaLiveEvents');

    if(!box){

      box = document.createElement('div');
      box.id = 'valeriaLiveEvents';

      document.body.appendChild(box);

    }

    return box;
  }

  function ensureUnreadBadge(tab, count){

    const nav = document.querySelector(
      `.nav-item[data-tab="${tab}"]`
    );

    if(!nav) return;

    let badge = nav.querySelector('.valeria-unread-badge');

    if(count <= 0){

      if(badge) badge.remove();
      return;

    }

    if(!badge){

      badge = document.createElement('span');
      badge.className = 'valeria-unread-badge';

      nav.appendChild(badge);

    }

    badge.textContent = count > 99 ? '99+' : String(count);

  }

  function syncBadges(){

    ensureUnreadBadge(
      'messages',
      state.unread.messages
    );

    ensureUnreadBadge(
      'postbacks',
      state.unread.postbacks
    );

    ensureUnreadBadge(
      'clients',
      state.unread.clients
    );

  }

  /* ---------- CONNECTION ---------- */

  function setConnectionState(status){

    const el = document.getElementById('realtimeStatus');

    if(!el) return;

    el.classList.remove(
      'live-state',
      'reconnecting-state',
      'offline-state'
    );

    if(status === 'live'){

      el.textContent = 'LIVE';
      el.classList.add('live-state');

    }else if(status === 'reconnecting'){

      el.textContent = 'RECONNECTING';
      el.classList.add('reconnecting-state');

    }else{

      el.textContent = 'OFFLINE';
      el.classList.add('offline-state');

    }

  }

  window.valeriaRealtimeState = setConnectionState;

  /* ---------- EVENT KEY ---------- */

  function eventKey(message){

    if(!message) return null;

    const data = message.data || {};

    return [
      message.type || '',
      data.id || '',
      data.user_id || '',
      data.message_id || '',
      data.created_at || '',
      data.timestamp || ''
    ].join('|');

  }

  function rememberEvent(message){

    const key = eventKey(message);

    if(!key) return true;

    if(state.seen.has(key)){
      return false;
    }

    state.seen.add(key);

    if(state.seen.size > 500){

      const first = state.seen.values().next().value;

      state.seen.delete(first);

    }

    return true;

  }

  /* ---------- EVENT LABEL ---------- */

  function describe(message){

    const data = message.data || {};

    switch(message.type){

      case 'new_lead':
        return {
          title:'New lead',
          meta:data.user_id
            ? `Client #${data.user_id}`
            : 'New client entered the funnel',
          tone:'green'
        };

      case 'postback':
        return {
          title:data.event
            ? `Postback · ${data.event}`
            : 'New postback',
          meta:data.user_id
            ? `Client #${data.user_id}`
            : 'Funnel event received',
          tone:'green'
        };

      case 'message':
        return {
          title:'New message',
          meta:data.user_id
            ? `Client #${data.user_id}`
            : 'Incoming conversation activity',
          tone:'green'
        };

      case 'client_updated':
        return {
          title:'Client updated',
          meta:data.user_id
            ? `Client #${data.user_id}`
            : 'Client state changed',
          tone:'yellow'
        };

      case 'bot_status':
        return {
          title:'Bot status changed',
          meta:typeof data.enabled === 'boolean'
            ? (data.enabled ? 'Autonomous processing enabled'
                            : 'Bot paused')
            : 'Bot state updated',
          tone:data.enabled ? 'green' : 'red'
        };

      default:
        return {
          title:message.type || 'Realtime event',
          meta:'System event received',
          tone:'yellow'
        };

    }

  }

  /* ---------- EVENT TOAST ---------- */

  function pushLiveEvent(message){

    const info = describe(message);
    const box = ensureLiveContainer();

    const item = document.createElement('div');
    item.className = 'valeria-live-event';

    const dot = document.createElement('div');
    dot.className =
      'valeria-live-event-dot ' + info.tone;

    const body = document.createElement('div');

    const title = document.createElement('div');
    title.className = 'valeria-live-event-title';
    title.textContent = info.title;

    const meta = document.createElement('div');
    meta.className = 'valeria-live-event-meta';
    meta.textContent = info.meta;

    body.appendChild(title);
    body.appendChild(meta);

    const time = document.createElement('div');
    time.className = 'valeria-live-event-time';
    time.textContent = 'now';

    item.appendChild(dot);
    item.appendChild(body);
    item.appendChild(time);

    box.prepend(item);

    while(box.children.length > 4){
      box.lastElementChild.remove();
    }

    setTimeout(function(){

      if(!item.isConnected) return;

      item.classList.add('leaving');

      setTimeout(function(){

        if(item.isConnected){
          item.remove();
        }

      },240);

    },4200);

  }

  /* ---------- LAST EVENT ---------- */

  function updateLastEvent(message){

    state.lastEvent = {
      type:message.type,
      at:Date.now()
    };

    const candidates = [
      '#lastEvent',
      '#lastEventText',
      '.last-event'
    ];

    let el = null;

    for(const selector of candidates){

      const found = document.querySelector(selector);

      if(found){
        el = found;
        break;
      }

    }

    if(!el) return;

    const info = describe(message);

    el.textContent = info.title;

    el.classList.remove('valeria-last-event');

    void el.offsetWidth;

    el.classList.add(
      'valeria-last-event',
      'flash'
    );

    setTimeout(function(){
      el.classList.remove('flash');
    },700);

  }

  /* ---------- UNREAD ---------- */

  function updateUnread(message){

    const current =
      typeof currentTab !== 'undefined'
        ? currentTab
        : '';

    switch(message.type){

      case 'message':

        if(current !== 'messages'){
          state.unread.messages++;
        }

        break;

      case 'postback':

        if(current !== 'postbacks'){
          state.unread.postbacks++;
        }

        break;

      case 'client_updated':

        if(current !== 'clients'){
          state.unread.clients++;
        }

        break;

    }

    syncBadges();

  }

  function clearUnread(tab){

    if(tab === 'messages'){
      state.unread.messages = 0;
    }

    if(tab === 'postbacks'){
      state.unread.postbacks = 0;
    }

    if(tab === 'clients'){
      state.unread.clients = 0;
    }

    syncBadges();

  }

  window.valeriaClearUnread = clearUnread;

  /* ---------- QUEUE ---------- */

  function enqueue(message){

    if(!message || !message.type) return;

    if(!rememberEvent(message)) return;

    state.queue.push(message);

    processQueue();

  }

  async function processQueue(){

    if(state.processing) return;

    state.processing = true;

    while(state.queue.length){

      const message = state.queue.shift();

      updateUnread(message);
      updateLastEvent(message);
      pushLiveEvent(message);

      await new Promise(function(resolve){
        setTimeout(resolve,45);
      });

    }

    state.processing = false;

  }

  /* ---------- KPI ---------- */

  function safeKpiPulse(id){

    try{

      if(typeof realtimeKpiPulse === 'function'){
        realtimeKpiPulse(id);
      }

    }catch(e){}

  }

  function refreshKpiForEvent(message){

    switch(message.type){

      case 'new_lead':
        safeKpiPulse('kpiLeads');
        break;

      case 'postback':
        safeKpiPulse('kpiDeposits');
        break;

      case 'message':
        safeKpiPulse('kpiMessages');
        break;

      case 'client_updated':
        safeKpiPulse('kpiActive');
        break;

    }

  }

  /* ---------- TAB WATCHER ---------- */

  function installTabWatcher(){

    if(typeof window.switchTab !== 'function'){
      return;
    }

    const original = window.switchTab;

    if(original.__valeriaWrapped) return;

    function wrappedSwitchTab(tab){

      const result = original.apply(this,arguments);

      clearUnread(tab);

      return result;

    }

    wrappedSwitchTab.__valeriaWrapped = true;

    window.switchTab = wrappedSwitchTab;

  }

  /* ---------- HANDLE EXISTING REALTIME ---------- */

  const originalHandler =
    window.handleRealtimeEvent;

  if(typeof originalHandler === 'function'){

    window.handleRealtimeEvent = function(message){

      try{

        if(message && message.type){

          enqueue(message);
          refreshKpiForEvent(message);

        }

      }catch(e){
        console.warn('VALERIA LIVE OPS:',e);
      }

      return originalHandler.apply(this,arguments);

    };

  }else{

    window.handleRealtimeEvent = function(message){

      enqueue(message);
      refreshKpiForEvent(message);

    };

  }

  /* ---------- INITIALIZATION ---------- */

  function init(){

    ensureLiveContainer();
    syncBadges();
    installTabWatcher();

    setConnectionState(
      'live'
    );

  }

  if(
    document.readyState === 'loading'
  ){

    document.addEventListener(
      'DOMContentLoaded',
      init,
      {once:true}
    );

  }else{

    init();

  }

  /* ---------- PUBLIC DEBUG API ---------- */

  window.valeriaLiveOps = {
    state,
    enqueue,
    clearUnread,
    setConnectionState,
    pushLiveEvent
  };

})();

</script>



<script>
(function(){

  function enhance(){

    // Add a subtle live state to existing connection indicators.
    const candidates = [
      '[data-connection]',
      '.connection-state',
      '.connection-status',
      '#connection-state'
    ];

    for(const selector of candidates){

      const el = document.querySelector(selector);

      if(!el) continue;

      el.classList.add('live-dot');

    }

    // Improve numeric rendering.
    document
      .querySelectorAll(
        '.kpi-value,.metric-value,.stat-value'
      )
      .forEach(el=>{
        el.style.fontVariantNumeric='tabular-nums';
      });

  }

  if(
    document.readyState === 'loading'
  ){
    document.addEventListener(
      'DOMContentLoaded',
      enhance,
      {once:true}
    );
  }else{
    enhance();
  }

})();
</script>


<!-- VALERIA UI 5.0 -->
<div id="valeria-ui-topbar">
  <div class="v-top-status"><span class="v-top-dot"></span><span id="v-system-status">SYSTEM ONLINE</span></div>
  <div class="v-top-sep"></div>
  <div id="v-ai-status">AI READY</div>
  <div class="v-top-sep"></div>
  <div id="v-clock">--:--:--</div>
</div>
<div id="valeria-command-palette">
  <div class="v-command-box">
    <input id="v-command-input" class="v-command-input" autocomplete="off" placeholder="Search Valeria…">
    <div class="v-command-items" id="v-command-items"></div>
  </div>
</div>
<div id="valeria-toast-stack"></div>
<script id="valeria-ui-50-js">
(function(){
  const commands = [
    ["Dashboard","Open dashboard","dashboard"],
    ["Clients","Open clients","clients"],
    ["Messages","Open messages","messages"],
    ["Modes","Open AI modes","modes"],
    ["Postbacks","Open postbacks","postbacks"],
    ["Audit","Open audit","audit"],
    ["Experiments","Open experiments","experiments"],
    ["AI Lab","Open AI analytics","ai"],
    ["Watchdog","Open system watchdog","watchdog"]
  ];
  const palette = document.getElementById("valeria-command-palette");
  const input = document.getElementById("v-command-input");
  const items = document.getElementById("v-command-items");
  function esc(v){return String(v||"").replace(/&/g,"&amp;").replace(/</g,"&lt;").replace(/>/g,"&gt;").replace(/"/g,"&quot;").replace(/'/g,"&#039;");}
  function renderCommands(f){f=f||"";var q=f.toLowerCase().trim();var filtered=commands.filter(function(c){return c[0].toLowerCase().includes(q)||c[1].toLowerCase().includes(q);});items.innerHTML=filtered.map(function(c){return'<div class="v-command-item" data-command="'+esc(c[2])+'"><span><strong>'+esc(c[0])+'</strong><span style="display:block;color:#667181;font-size:11px;margin-top:2px">'+esc(c[1])+'</span></span><span class="v-command-key">ENTER</span></div>';}).join("");items.querySelectorAll(".v-command-item").forEach(function(el){el.addEventListener("click",function(){runCommand(this.dataset.command);});});}
  function openPalette(){palette.classList.add("open");input.value="";renderCommands("");setTimeout(function(){input.focus();},30);}
  function closePalette(){palette.classList.remove("open");}
  function runCommand(c){closePalette();if(typeof window.switchTab==="function"){try{window.switchTab(c);return;}catch(e){}}var el=document.querySelector('.nav-item[data-tab="'+c+'"]');if(el){el.click();return;}toast("NAVIGATION","Section: "+c,"info");}
  function toast(t,m,type){type=type||"info";var stack=document.getElementById("valeria-toast-stack");if(!stack)return;var colors={error:"#ff6d7a",warning:"#f3ca68",info:"#65e6a0"};var node=document.createElement("div");node.className="v-toast";node.innerHTML='<div class="v-toast-title"><span style="color:'+(colors[type]||colors.info)+';">●</span>'+esc(t)+'</div><div class="v-toast-text">'+esc(m)+'</div>';stack.appendChild(node);setTimeout(function(){node.style.opacity="0";node.style.transform="translateY(8px)";node.style.transition=".2s ease";setTimeout(function(){if(node.parentNode)node.remove();},220);},4200);}
  function clock(){var el=document.getElementById("v-clock");if(!el)return;var now=new Date();el.textContent=now.toLocaleTimeString([],{hour:"2-digit",minute:"2-digit",second:"2-digit",hour12:false});}
  async function pingTower(){var status=document.getElementById("v-system-status");var ai=document.getElementById("v-ai-status");try{var response=await fetch("/api/control/tower",{method:"GET",credentials:"same-origin",cache:"no-store"});if(!response.ok)throw new Error("HTTP "+response.status);var payload=await response.json();var data=payload.data||{};if(status){status.textContent="SYSTEM ONLINE";status.style.color="#65e6a0";}if(ai){var a=data.ai||{};var calls=a.total_calls||0;var rate=a.success_rate??100;ai.textContent=calls>0?"AI "+rate+"%":"AI READY";}}catch(error){if(status){status.textContent="SYSTEM CHECK";status.style.color="#f3ca68";}if(ai){ai.textContent="AI CHECK";}}}
  document.addEventListener("keydown",function(e){if((e.metaKey||e.ctrlKey)&&e.key.toLowerCase()==="k"){e.preventDefault();openPalette();return;}if(e.key==="Escape"){closePalette();}if(palette.classList.contains("open")&&e.key==="Enter"){var first=items.querySelector(".v-command-item");if(first){runCommand(first.dataset.command);}}});
  if(input){input.addEventListener("input",function(){renderCommands(this.value);});}
  if(palette){palette.addEventListener("click",function(e){if(e.target===palette){closePalette();}});}
  window.ValeriaUI50={toast:toast,openPalette:openPalette,closePalette:closePalette,refresh:pingTower};
  renderCommands("");clock();setInterval(clock,1000);pingTower();setInterval(pingTower,15000);setTimeout(function(){toast("ARES","Control Center interface initialized.","success");},700);
})();
</script>


<!-- =========================================================
     ARES AI LIVE
========================================================= -->
<style>
#tab-ai-live{
  padding:24px;
}
.ares-live-head{
  display:flex;
  align-items:center;
  justify-content:space-between;
  margin-bottom:20px;
}
.ares-live-title{
  font-size:24px;
  font-weight:700;
}
.ares-live-status{
  display:flex;
  align-items:center;
  gap:8px;
  font-size:12px;
  opacity:.75;
}
.ares-live-dot{
  width:8px;
  height:8px;
  border-radius:50%;
  background:#65e6a0;
  box-shadow:0 0 12px rgba(101,230,160,.7);
}
.ares-live-grid{
  display:grid;
  gap:12px;
}
.ares-live-event{
  border:1px solid rgba(255,255,255,.07);
  background:rgba(255,255,255,.025);
  border-radius:12px;
  padding:16px;
}
.ares-live-event:hover{
  background:rgba(255,255,255,.04);
}
.ares-live-top{
  display:flex;
  align-items:center;
  gap:10px;
  margin-bottom:10px;
}
.ares-live-tier{
  font-weight:700;
  font-size:13px;
}
.ares-live-model{
  opacity:.55;
  font-size:12px;
}
.ares-live-time{
  margin-left:auto;
  opacity:.45;
  font-size:11px;
}
.ares-live-summary{
  font-size:14px;
  line-height:1.5;
}
.ares-live-details{
  margin-top:8px;
  opacity:.55;
  font-size:12px;
  white-space:pre-wrap;
}
.ares-live-meta{
  margin-top:12px;
  display:flex;
  gap:14px;
  font-size:11px;
  opacity:.5;
}
</style>
<div id="tab-ai-live" data-tab="ai-live" style="display:none">
  <div class="ares-live-head">
    <div>
      <div class="ares-live-title">AI LIVE</div>
      <div style="opacity:.5;font-size:12px;margin-top:4px">
        Real-time ARES AI activity
      </div>
    </div>
    <div class="ares-live-status">
      <span class="ares-live-dot"></span>
      LIVE
    </div>
  </div>
  <div id="ares-live-events" class="ares-live-grid">
    <div style="opacity:.45;padding:20px">
      Waiting for AI activity…
    </div>
  </div>
</div>
<script>
(function(){
  const box = document.getElementById('ares-live-events');
  if(!box) return;
  function esc(value){
    return String(value ?? '')
      .replace(/&/g,'&amp;')
      .replace(/</g,'&lt;')
      .replace(/>/g,'&gt;')
      .replace(/"/g,'&quot;')
      .replace(/'/g,'&#039;');
  }
  function formatTime(value){
    if(!value) return '';
    try{
      return new Date(value).toLocaleTimeString([], {
        hour:'2-digit',
        minute:'2-digit',
        second:'2-digit'
      });
    }catch(e){
      return '';
    }
  }
  function render(events){
    if(!events || !events.length){
      box.innerHTML =
        '<div style="opacity:.45;padding:20px">' +
        'Waiting for AI activity…' +
        '</div>';
      return;
    }
    box.innerHTML = events.map(event => {
      const tier = event.tier || 'AI';
      const model = event.model || 'unknown';
      return `
        <div class="ares-live-event">
          <div class="ares-live-top">
            <span class="ares-live-tier">
              ${esc(tier)}
            </span>
            <span class="ares-live-model">
              ${esc(model)}
            </span>
            <span class="ares-live-time">
              ${esc(formatTime(event.created_at))}
            </span>
          </div>
          <div class="ares-live-summary">
            ${esc(event.summary || event.event_type || 'AI activity')}
          </div>
          ${
            event.details
            ? `<div class="ares-live-details">${esc(event.details)}</div>`
            : ''
          }
          <div class="ares-live-meta">
            ${
              event.stage
              ? `<span>stage: ${esc(event.stage)}</span>`
              : ''
            }
            ${
              event.latency_ms != null
              ? `<span>${esc(event.latency_ms)} ms</span>`
              : ''
            }
            ${
              event.user_id != null
              ? `<span>user: ${esc(event.user_id)}</span>`
              : ''
            }
          </div>
        </div>
      `;
    }).join('');
  }
  async function refresh(){
    try{
      const result =
        await api('/api/ai/live');
      if(result && result.ok){
        render(result.events || []);
      }
    }catch(error){
      console.warn(
        'ARES AI LIVE:',
        error
      );
    }
  }
  window.aresAILiveRefresh = refresh;
  refresh();
  setInterval(refresh, 2000);
})();
</script>


<!-- =========================================================
     ARES AI LIVE — OPERATIONAL AI STREAM
========================================================= -->

<style>

#ares-ai-live-root{
    padding:24px;
    min-height:100%;
}

.ares-live-top{
    display:flex;
    justify-content:space-between;
    align-items:center;
    gap:16px;
    margin-bottom:20px;
}

.ares-live-title{
    font-size:24px;
    font-weight:700;
    letter-spacing:-.02em;
}

.ares-live-sub{
    margin-top:5px;
    color:#777;
    font-size:13px;
}

.ares-live-status{
    display:flex;
    align-items:center;
    gap:8px;
    font-size:12px;
    color:#8f8f8f;
}

.ares-live-dot{
    width:8px;
    height:8px;
    border-radius:50%;
    background:#30d158;
    box-shadow:0 0 12px rgba(48,209,88,.7);
}

.ares-live-grid{
    display:grid;
    grid-template-columns:repeat(4,minmax(0,1fr));
    gap:12px;
    margin-bottom:20px;
}

.ares-live-stat{
    padding:18px;
    border:1px solid rgba(255,255,255,.07);
    border-radius:14px;
    background:rgba(255,255,255,.025);
}

.ares-live-stat-label{
    color:#777;
    font-size:11px;
    text-transform:uppercase;
    letter-spacing:.08em;
}

.ares-live-stat-value{
    margin-top:7px;
    font-size:25px;
    font-weight:700;
}

.ares-live-toolbar{
    display:flex;
    gap:8px;
    margin-bottom:14px;
}

.ares-live-filter{
    border:1px solid rgba(255,255,255,.08);
    background:#101010;
    color:#aaa;
    border-radius:9px;
    padding:8px 12px;
    cursor:pointer;
}

.ares-live-filter.active{
    color:#fff;
    border-color:rgba(255,255,255,.2);
}

.ares-live-list{
    display:flex;
    flex-direction:column;
    gap:10px;
}

.ares-live-event{
    border:1px solid rgba(255,255,255,.07);
    border-radius:14px;
    background:#0d0d0d;
    padding:16px;
}

.ares-live-event.a3{
    border-color:rgba(255,190,70,.18);
}

.ares-live-event.a2{
    border-color:rgba(120,150,255,.16);
}

.ares-live-event.error{
    border-color:rgba(255,69,58,.3);
}

.ares-live-event-head{
    display:flex;
    justify-content:space-between;
    gap:15px;
}

.ares-live-tier{
    font-weight:700;
    font-size:12px;
}

.ares-live-tier.a1{
    color:#888;
}

.ares-live-tier.a2{
    color:#8fa8ff;
}

.ares-live-tier.a3{
    color:#ffbe46;
}

.ares-live-summary{
    margin-top:8px;
    color:#ddd;
    font-size:14px;
}

.ares-live-meta{
    margin-top:9px;
    display:flex;
    flex-wrap:wrap;
    gap:8px;
}

.ares-live-pill{
    padding:4px 8px;
    border-radius:7px;
    background:rgba(255,255,255,.045);
    color:#888;
    font-size:11px;
}

.ares-live-details{
    margin-top:12px;
    color:#777;
    font-size:12px;
    line-height:1.5;
    white-space:pre-wrap;
    word-break:break-word;
}

.ares-live-time{
    color:#666;
    font-size:11px;
    white-space:nowrap;
}

@media(max-width:900px){
    .ares-live-grid{
        grid-template-columns:repeat(2,minmax(0,1fr));
    }
}

</style>

<div id="tab-ai-live">

    <div id="ares-ai-live-root">

        <div class="ares-live-top">

            <div>
                <div class="ares-live-title">
                    AI LIVE
                </div>

                <div class="ares-live-sub">
                    Real-time operational activity of ARES AI
                </div>
            </div>

            <div class="ares-live-status">
                <span class="ares-live-dot"></span>
                LIVE
            </div>

        </div>

        <div class="ares-live-grid">

            <div class="ares-live-stat">
                <div class="ares-live-stat-label">
                    Total events
                </div>
                <div
                    class="ares-live-stat-value"
                    id="aresLiveTotal"
                >0</div>
            </div>

            <div class="ares-live-stat">
                <div class="ares-live-stat-label">
                    A1
                </div>
                <div
                    class="ares-live-stat-value"
                    id="aresLiveA1"
                >0</div>
            </div>

            <div class="ares-live-stat">
                <div class="ares-live-stat-label">
                    A2 Luna
                </div>
                <div
                    class="ares-live-stat-value"
                    id="aresLiveA2"
                >0</div>
            </div>

            <div class="ares-live-stat">
                <div class="ares-live-stat-label">
                    A3 Analyst
                </div>
                <div
                    class="ares-live-stat-value"
                    id="aresLiveA3"
                >0</div>
            </div>

        </div>

        <div class="ares-live-toolbar">

            <button
                class="ares-live-filter active"
                data-live-filter="ALL"
            >
                ALL
            </button>

            <button
                class="ares-live-filter"
                data-live-filter="A1"
            >
                A1
            </button>

            <button
                class="ares-live-filter"
                data-live-filter="A2"
            >
                A2
            </button>

            <button
                class="ares-live-filter"
                data-live-filter="A3"
            >
                A3
            </button>

        </div>

        <div id="aresLiveEvents"
             class="ares-live-list">
        </div>

    </div>

</div>

<script>

(function(){

    let currentFilter = 'ALL';
    let timer = null;

    function esc(value){

        return String(value ?? '')
            .replace(/&/g,'&amp;')
            .replace(/</g,'&lt;')
            .replace(/>/g,'&gt;')
            .replace(/"/g,'&quot;')
            .replace(/'/g,'&#039;');

    }

    function formatTime(value){

        if(!value) return '—';

        try{
            return new Date(value)
                .toLocaleTimeString();
        }catch(e){
            return value;
        }

    }

    function tierClass(tier){

        return String(tier || '')
            .toLowerCase();

    }

    function renderEvents(events){

        const root =
            document.getElementById(
                'aresLiveEvents'
            );

        if(!root) return;

        const filtered =
            currentFilter === 'ALL'
                ? events
                : events.filter(
                    x =>
                        String(x.tier || '')
                            .toUpperCase()
                        === currentFilter
                );

        if(!filtered.length){

            root.innerHTML = `
                <div class="ares-live-event">
                    <div class="ares-live-summary">
                        No AI activity yet.
                    </div>
                </div>
            `;

            return;
        }

        root.innerHTML =
            filtered.map(event => {

                const tier =
                    String(
                        event.tier || 'AI'
                    ).toUpperCase();

                const cls =
                    tierClass(tier) +
                    (
                        event.success === false
                            ? ' error'
                            : ''
                    );

                const model =
                    event.model || '—';

                const latency =
                    event.latency_ms != null
                        ? `${event.latency_ms} ms`
                        : '—';

                const user =
                    event.user_id != null
                        ? `user ${event.user_id}`
                        : 'system';

                return `

                    <div class="ares-live-event ${cls}">

                        <div
                            class="ares-live-event-head"
                        >

                            <div>

                                <span
                                    class="ares-live-tier ${tierClass(tier)}"
                                >
                                    ${esc(tier)}
                                </span>

                                <span
                                    class="ares-live-pill"
                                >
                                    ${esc(event.event_type)}
                                </span>

                            </div>

                            <div
                                class="ares-live-time"
                            >
                                ${esc(
                                    formatTime(
                                        event.created_at
                                    )
                                )}
                            </div>

                        </div>

                        <div class="ares-live-summary">
                            ${esc(
                                event.summary ||
                                'AI activity'
                            )}
                        </div>

                        <div class="ares-live-meta">

                            <span
                                class="ares-live-pill"
                            >
                                ${esc(model)}
                            </span>

                            <span
                                class="ares-live-pill"
                            >
                                ${esc(user)}
                            </span>

                            <span
                                class="ares-live-pill"
                            >
                                ${esc(latency)}
                            </span>

                            ${
                                event.stage
                                    ? `
                                    <span
                                      class="ares-live-pill"
                                    >
                                      stage:
                                      ${esc(event.stage)}
                                    </span>
                                    `
                                    : ''
                            }

                        </div>

                        ${
                            event.details
                                ? `
                                <div
                                  class="ares-live-details"
                                >
                                  ${esc(
                                      event.details
                                  )}
                                </div>
                                `
                                : ''
                        }

                    </div>

                `;

            }).join('');

    }


    async function loadStats(){

        try{

            const data =
                await api(
                    '/api/ai/live/stats'
                );

            if(!data || !data.ok) return;

            const set = (id,value) => {

                const el =
                    document.getElementById(id);

                if(el){
                    el.textContent =
                        Number(value || 0)
                            .toLocaleString();
                }

            };

            set(
                'aresLiveTotal',
                data.total
            );

            set(
                'aresLiveA1',
                data.a1
            );

            set(
                'aresLiveA2',
                data.a2
            );

            set(
                'aresLiveA3',
                data.a3
            );

        }catch(error){

            console.warn(
                'AI LIVE stats error',
                error
            );

        }

    }


    async function loadEvents(){

        try{

            const data =
                await api(
                    '/api/ai/live?limit=100'
                );

            if(
                data &&
                data.ok &&
                Array.isArray(data.events)
            ){

                renderEvents(
                    data.events
                );

            }

        }catch(error){

            console.warn(
                'AI LIVE events error',
                error
            );

        }

    }


    async function refresh(){

        await Promise.all([
            loadStats(),
            loadEvents()
        ]);

    }


    function start(){

        if(timer){
            clearInterval(timer);
        }

        refresh();

        timer =
            setInterval(
                refresh,
                3000
            );

    }


    document
        .querySelectorAll(
            '[data-live-filter]'
        )
        .forEach(button => {

            button.addEventListener(
                'click',
                function(){

                    document
                        .querySelectorAll(
                            '[data-live-filter]'
                        )
                        .forEach(
                            x =>
                                x.classList
                                 .remove('active')
                        );

                    this.classList
                        .add('active');

                    currentFilter =
                        this.dataset.liveFilter ||
                        'ALL';

                    loadEvents();

                }
            );

        });


    window.aresAILive = {
        refresh,
        start
    };


    setTimeout(
        start,
        500
    );

})();

</script>


</body>
</html>
"""

@app.get("/app", response_class=HTMLResponse)
async def panel():
    return HTMLResponse(content=PANEL_HTML)

@app.get("/api/analytics")
async def analytics(_=Depends(require_admin)):
    async with SessionLocal() as db:
        leads = await db.scalar(select(func.count(User.id))) or 0
        deposits = await db.scalar(select(func.count(func.distinct(PostbackEvent.user_id))).where(PostbackEvent.event == "deposit_success")) or 0
        conversion = round(deposits / leads * 100, 2) if leads else 0
        today = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0)
        active = await db.scalar(select(func.count()).select_from(User).where(User.last_message_at >= today)) or 0
    return {"leads": leads, "deposits": deposits, "conversion": conversion, "active": active}

@app.get("/api/clients")
async def clients(_=Depends(require_admin)):
    async with SessionLocal() as db:
        rows = (await db.execute(
            select(
                User.id,
                User.client_id,
                User.first_name,
                User.username,
                User.regime,
                User.stage,
                User.blocked,
                User.manual_mode,
                User.tags,
                User.last_message_at,
            )
            .order_by(User.last_message_at.desc().nullslast())
            .limit(min(100, 200))
        )).all()
    return [
        {
            "chat_id": r[0],
            "client_id": r[1],
            "first_name": r[2],
            "username": r[3],
            "regime": r[4],
            "stage": r[5],
            "blocked": r[6],
            "manual_mode": r[7],
            "tags": r[8],
            "last_message_at": r[9].isoformat() if r[9] else None,
        }
        for r in rows
    ]

@app.get("/api/clients/{identifier}")
async def client_detail(identifier: str, _=Depends(require_admin)):
    async with SessionLocal() as db:
        identifier = identifier.strip()

        if identifier.isdigit():
            user = await db.get(User, int(identifier))
        else:
            user = await db.scalar(
                select(User).where(User.client_id == identifier.upper())
            )

        if not user:
            raise HTTPException(404, "not found")

        chat_id = user.id

        msgs = (
            await db.execute(
                select(Dialog.role, Dialog.content, Dialog.created_at)
                .where(Dialog.user_id == chat_id)
                .order_by(Dialog.id.desc())
                .limit(100)
            )
        ).all()

        events = (
            await db.execute(
                select(
                    PostbackEvent.event,
                    PostbackEvent.amount,
                    PostbackEvent.created_at,
                )
                .where(PostbackEvent.user_id == chat_id)
                .order_by(PostbackEvent.id.desc())
                .limit(50)
            )
        ).all()

        funnel = (
            await db.execute(
                select(
                    FunnelEvent.id,
                    FunnelEvent.old_stage,
                    FunnelEvent.new_stage,
                    FunnelEvent.source,
                    FunnelEvent.event,
                    FunnelEvent.created_at,
                )
                .where(FunnelEvent.user_id == chat_id)
                .order_by(FunnelEvent.id.asc())
                .limit(100)
            )
        ).all()

    return {
        "client": {
            "chat_id": user.id,
            "client_id": user.client_id,
            "first_name": user.first_name,
            "last_name": user.last_name,
            "username": user.username,
            "regime": user.regime,
            "stage": user.stage,
            "blocked": user.blocked,
            "manual_mode": user.manual_mode,
            "tags": user.tags,
            "priority": user.priority,
            "created_at": user.created_at.isoformat() if user.created_at else None,
            "last_message_at": (
                user.last_message_at.isoformat()
                if user.last_message_at
                else None
            ),
            "last_event_at": (
                user.last_event_at.isoformat()
                if user.last_event_at
                else None
            ),
            "last_bot_message_at": (
                user.last_bot_message_at.isoformat()
                if user.last_bot_message_at
                else None
            ),
            "attribution": {
                "click_id": user.attribution_click_id,
                "source": user.attribution_source,
                "campaign": user.attribution_campaign,
                "placement": user.attribution_placement,
                "creative": user.attribution_creative,
            },
        },
        "messages": [
            {
                "role": r[0],
                "text": r[1],
                "created_at": r[2].isoformat() if r[2] else None,
            }
            for r in reversed(msgs)
        ],
        "events": [
            {
                "event": r[0],
                "amount": r[1],
                "created_at": r[2].isoformat() if r[2] else None,
            }
            for r in reversed(events)
        ],
        "funnel": [
            {
                "id": r[0],
                "old_stage": r[1],
                "new_stage": r[2],
                "source": r[3],
                "event": r[4],
                "created_at": r[5].isoformat() if r[5] else None,
            }
            for r in funnel
        ],
    }



@app.get("/api/clients/{identifier}/timeline")
async def client_timeline(identifier: str, _=Depends(require_admin)):
    """
    ARES Client Timeline v1.

    Единая хронологическая лента существующих событий клиента.
    Только чтение — production behavior не меняет.
    """
    async with SessionLocal() as db:
        identifier = identifier.strip()

        if identifier.isdigit():
            user = await db.get(User, int(identifier))
        else:
            user = await db.scalar(
                select(User).where(User.client_id == identifier.upper())
            )

        if not user:
            raise HTTPException(404, "not found")

        chat_id = user.id
        timeline = []

        # Dialog
        dialogs = (
            await db.execute(
                select(
                    Dialog.role,
                    Dialog.content,
                    Dialog.created_at,
                )
                .where(Dialog.user_id == chat_id)
                .order_by(Dialog.id.desc())
                .limit(100)
            )
        ).all()

        for role, content, created_at in dialogs:
            timeline.append({
                "type": "message",
                "source": "dialog",
                "timestamp": created_at.isoformat() if created_at else None,
                "summary": content[:500] if content else "",
                "details": {
                    "role": role,
                },
            })

        # AI Activity
        ai_events = (
            await db.execute(
                select(
                    AIActivity.event_type,
                    AIActivity.tier,
                    AIActivity.model,
                    AIActivity.stage,
                    AIActivity.summary,
                    AIActivity.details,
                    AIActivity.latency_ms,
                    AIActivity.success,
                    AIActivity.created_at,
                )
                .where(AIActivity.user_id == chat_id)
                .order_by(AIActivity.id.desc())
                .limit(100)
            )
        ).all()

        for (
            event_type,
            tier,
            model,
            stage,
            summary,
            details,
            latency_ms,
            success,
            created_at,
        ) in ai_events:
            timeline.append({
                "type": "ai",
                "source": tier or "ai",
                "timestamp": created_at.isoformat() if created_at else None,
                "summary": summary or event_type,
                "details": {
                    "event_type": event_type,
                    "model": model,
                    "stage": stage,
                    "details": details,
                    "latency_ms": latency_ms,
                    "success": success,
                },
            })

        # Funnel
        funnel_events = (
            await db.execute(
                select(
                    FunnelEvent.old_stage,
                    FunnelEvent.new_stage,
                    FunnelEvent.source,
                    FunnelEvent.event,
                    FunnelEvent.created_at,
                )
                .where(FunnelEvent.user_id == chat_id)
                .order_by(FunnelEvent.id.desc())
                .limit(100)
            )
        ).all()

        for old_stage, new_stage, source, event, created_at in funnel_events:
            timeline.append({
                "type": "funnel",
                "source": source or "system",
                "timestamp": created_at.isoformat() if created_at else None,
                "summary": event or f"{old_stage} → {new_stage}",
                "details": {
                    "old_stage": old_stage,
                    "new_stage": new_stage,
                    "event": event,
                },
            })

        # Postbacks
        postbacks = (
            await db.execute(
                select(
                    PostbackEvent.event,
                    PostbackEvent.event_id,
                    PostbackEvent.amount,
                    PostbackEvent.created_at,
                )
                .where(PostbackEvent.user_id == chat_id)
                .order_by(PostbackEvent.id.desc())
                .limit(100)
            )
        ).all()

        for event, event_id, amount, created_at in postbacks:
            timeline.append({
                "type": "postback",
                "source": "postback",
                "timestamp": created_at.isoformat() if created_at else None,
                "summary": event,
                "details": {
                    "event_id": event_id,
                    "amount": amount,
                },
            })

        # Attribution clicks already bound to this client
        attribution = (
            await db.execute(
                select(
                    AttributionClick.click_id,
                    AttributionClick.source,
                    AttributionClick.campaign,
                    AttributionClick.placement,
                    AttributionClick.creative,
                    AttributionClick.clicked_at,
                    AttributionClick.registered_at,
                    AttributionClick.converted_at,
                    AttributionClick.revenue,
                )
                .where(AttributionClick.user_id == chat_id)
                .order_by(AttributionClick.id.desc())
                .limit(100)
            )
        ).all()

        for (
            click_id,
            source,
            campaign,
            placement,
            creative,
            clicked_at,
            registered_at,
            converted_at,
            revenue,
        ) in attribution:
            timeline.append({
                "type": "attribution",
                "source": source or "attribution",
                "timestamp": clicked_at.isoformat() if clicked_at else None,
                "summary": f"click:{click_id}",
                "details": {
                    "click_id": click_id,
                    "campaign": campaign,
                    "placement": placement,
                    "creative": creative,
                    "registered_at": (
                        registered_at.isoformat()
                        if registered_at else None
                    ),
                    "converted_at": (
                        converted_at.isoformat()
                        if converted_at else None
                    ),
                    "revenue": revenue,
                },
            })

    timeline.sort(
        key=lambda item: item["timestamp"] or "",
        reverse=False,
    )

    return {
        "client": {
            "chat_id": user.id,
            "client_id": user.client_id,
            "stage": user.stage,
        },
        "count": len(timeline),
        "timeline": timeline,
    }


@app.patch("/api/clients/{chat_id}")
async def client_patch(chat_id: int, body: ClientPatchRequest, _=Depends(require_admin)):
    async with SessionLocal() as db:
        user = await db.get(User, chat_id)
        if not user:
            raise HTTPException(404, "not found")
        if body.stage is not None:
            await set_user_stage(
                db=db,
                user=user,
                new_stage=body.stage,
                source="admin",
                event="manual_stage_change",
            )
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


@app.post("/api/attribution/click")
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


@app.post("/api/attribution/bind")
async def attribution_bind(
    body: AttributionBindRequest,
):
    async with SessionLocal() as db:
        user = await get_or_create_user(db, body.user_id)

        bound = await bind_attribution_to_user(
            db=db,
            user=user,
            click_id=body.click_id,
        )

        if not bound:
            raise HTTPException(
                status_code=404,
                detail="click_id not found",
            )

        await db.commit()

    return {
        "ok": True,
        "click_id": body.click_id,
        "user_id": body.user_id,
    }


@app.get("/api/attribution/analytics")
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


@app.get("/api/attribution/clicks")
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


@app.post("/api/postback")
async def postback(request: Request, body: PostbackRequest):
    webhook_secret = os.getenv("POSTBACK_SECRET", "")
    secret = request.headers.get("X-Postback-Secret", "")

    if not webhook_secret:
        logger.error("POSTBACK_SECRET is not configured")
        await audit_log(
            "postback_secret_not_configured",
            ip=request.client.host if request.client else "unknown",
        )
        raise HTTPException(503, "Postback is not configured")

    if not secret or not hmac.compare_digest(secret, webhook_secret):
        await audit_log(
            "postback_invalid_secret",
            ip=request.client.host if request.client else "unknown",
        )
        raise HTTPException(403, "Invalid secret")

    now_ts = int(time.time())

    if body.timestamp <= 0:
        raise HTTPException(400, "Invalid timestamp")

    if abs(now_ts - body.timestamp) > 300:
        await audit_log(
            "postback_replay_attempt",
            ip=request.client.host if request.client else "unknown",
        )
        raise HTTPException(400, "Request timestamp too old")

    event = (body.event or "").strip()
    event_id = (body.event_id or "").strip()

    if event not in ALLOWED_EVENTS:
        raise HTTPException(400, f"Unknown event: {event}")

    if not event_id:
        raise HTTPException(400, "event_id is required")

    raw_dedup = f"{event_id}:{body.user_id}:{event}"
    dedup_key = hashlib.sha256(raw_dedup.encode("utf-8")).hexdigest()

    async with SessionLocal() as db:
        for attempt in range(3):
            try:
                existing = await db.scalar(
                    select(PostbackEvent.id).where(
                        PostbackEvent.idempotency_key == dedup_key
                    )
                )

                if existing:
                    return {
                        "ok": True,
                        "duplicate": True,
                    }

                user = await get_or_create_user(db, body.user_id)

                db.add(
                    PostbackEvent(
                        idempotency_key=dedup_key,
                        user_id=body.user_id,
                        event=event,
                        event_id=event_id,
                        payload=body.payload,
                        amount=body.amount,
                    )
                )

                mapped_stage = STAGE_MAP.get(event)
                if mapped_stage:
                    await set_user_stage(
                        db=db,
                        user=user,
                        new_stage=mapped_stage,
                        source="postback",
                        event=event,
                    )

                if event == "deposit_success":
                    user.regime = MODE_RETENTION

                user.last_event_at = datetime.now(timezone.utc)

                # Критически важно:
                # атрибуция идёт через User.attribution_click_id,
                # а не через "последний клик пользователя".
                await process_attribution_event(
                    db=db,
                    user_id=body.user_id,
                    event=event,
                    amount=body.amount,
                )

                await db.commit()

                await broadcast_event(
                    "postback",
                    event=event,
                    event_id=event_id,
                    user_id=body.user_id,
                    amount=body.amount,
                )

                await audit_log(
                    "postback_received",
                    user_id=body.user_id,
                    details=json.dumps(
                        {
                            "event": event,
                            "event_id": event_id,
                            "amount": body.amount,
                            "attribution_click_id": user.attribution_click_id,
                        },
                        ensure_ascii=False,
                    ),
                )

                return {
                    "ok": True,
                    "duplicate": False,
                    "event": event,
                    "event_id": event_id,
                    "user_id": body.user_id,
                    "attribution_click_id": user.attribution_click_id,
                }

            except IntegrityError:
                await db.rollback()

                existing = await db.scalar(
                    select(PostbackEvent.id).where(
                        PostbackEvent.idempotency_key == dedup_key
                    )
                )

                if existing:
                    return {
                        "ok": True,
                        "duplicate": True,
                    }

                if attempt == 2:
                    raise

                await asyncio.sleep(0.1)


@app.get("/api/ai/analyst/snapshot")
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


@app.post("/api/ai/analyst/{chat_id}")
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


@app.get("/api/control/overview")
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





@app.get("/api/ai/live/health")
async def ai_live_health(
    _=Depends(require_admin),
):
    """
    Real-time health state of ARES AI layers.
    """

    async with SessionLocal() as db:

        result = await db.execute(
            select(AIActivity)
            .order_by(AIActivity.created_at.desc())
            .limit(50)
        )

        events = result.scalars().all()

    def tier_state(tier):

        rows = [
            e for e in events
            if (e.tier or "").upper() == tier
        ]

        if not rows:
            return {
                "status": "idle",
                "events": 0,
                "last_model": None,
                "last_latency_ms": None,
            }

        latest = rows[0]

        failures = sum(
            1 for e in rows
            if not e.success
        )

        if failures >= 3:
            status = "degraded"
        elif not latest.success:
            status = "error"
        else:
            status = "online"

        return {
            "status": status,
            "events": len(rows),
            "failures": failures,
            "last_model": latest.model,
            "last_latency_ms": latest.latency_ms,
            "last_event": (
                latest.created_at.isoformat()
                if latest.created_at
                else None
            ),
        }

    return {
        "ok": True,
        "a1": tier_state("A1"),
        "a2": tier_state("A2"),
        "a3": tier_state("A3"),
    }

@app.get("/api/ai/live/stats")
async def api_ai_live_stats(
    _=Depends(require_admin),
):
    """
    Aggregated operational AI activity.
    """

    async with SessionLocal() as db:

        total = await db.scalar(
            select(func.count(AIActivity.id))
        )

        a1 = await db.scalar(
            select(func.count(AIActivity.id))
            .where(AIActivity.tier == "A1")
        )

        a2 = await db.scalar(
            select(func.count(AIActivity.id))
            .where(AIActivity.tier == "A2")
        )

        a3 = await db.scalar(
            select(func.count(AIActivity.id))
            .where(AIActivity.tier == "A3")
        )

        failed = await db.scalar(
            select(func.count(AIActivity.id))
            .where(
                AIActivity.success == False
            )
        )

        latest = await db.scalar(
            select(AIActivity.created_at)
            .order_by(
                AIActivity.id.desc()
            )
            .limit(1)
        )

    return {
        "ok": True,
        "total": int(total or 0),
        "a1": int(a1 or 0),
        "a2": int(a2 or 0),
        "a3": int(a3 or 0),
        "failed": int(failed or 0),
        "latest": (
            latest.isoformat()
            if latest
            else None
        ),
    }



@app.get("/api/ai/live")
async def ai_live(limit: int = 80, _=Depends(require_admin)):
    try:
        async with SessionLocal() as db:
            rows = (await db.execute(select(AIActivity).order_by(AIActivity.id.desc()).limit(limit))).scalars().all()
            return {"ok": True, "events": [{"id": row.id, "user_id": row.user_id, "tier": row.tier, "event_type": row.event_type, "model": row.model, "stage": row.stage, "summary": row.summary, "details": row.details, "latency_ms": row.latency_ms, "success": row.success, "created_at": row.created_at.isoformat() if row.created_at else None} for row in reversed(rows)]}
    except Exception:
        return {"ok": False, "error": "ai_live_failed", "events": []}

@app.get("/api/ai/live/stream")
async def ai_live_stream(after_id: int = 0, limit: int = 50, _=Depends(require_admin)):
    try:
        async with SessionLocal() as db:
            rows = (await db.execute(select(AIActivity).where(AIActivity.id > after_id).order_by(AIActivity.id.asc()).limit(limit))).scalars().all()
            return {"ok": True, "events": [{"id": row.id, "user_id": row.user_id, "tier": row.tier, "event_type": row.event_type, "model": row.model, "stage": row.stage, "summary": row.summary, "details": row.details, "latency_ms": row.latency_ms, "success": row.success, "created_at": row.created_at.isoformat() if row.created_at else None} for row in rows]}
    except Exception:
        return {"ok": False, "error": "ai_live_stream_failed", "events": []}
@app.get("/api/ai/analytics")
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



@app.get("/api/ai/health")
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


@app.get("/api/postbacks")
async def get_postbacks(_=Depends(require_admin), limit: int = 50):
    limit = max(1, min(limit, 200))
    async with SessionLocal() as db:
        rows = (await db.execute(
            select(PostbackEvent.user_id, PostbackEvent.event, PostbackEvent.amount, PostbackEvent.created_at)
            .order_by(PostbackEvent.id.desc())
            .limit(limit)
        )).all()
    return [{"user_id": r[0], "event": r[1], "amount": r[2], "created_at": r[3].isoformat() if r[3] else None} for r in rows]

@app.get("/api/bot/status")
async def bot_status(_=Depends(require_admin)):
    async with SessionLocal() as db:
        state = await db.get(BotState, "bot_enabled")
    return {"enabled": state.value.lower() != "false" if state else True}

@app.post("/api/bot/toggle")
async def bot_toggle(request: Request, _=Depends(require_admin)):
    async with SessionLocal() as db:
        state = await db.get(BotState, "bot_enabled")
        if not state:
            state = BotState(key="bot_enabled", value="true")
            db.add(state)
        else:
            state.value = "false" if state.value.lower() != "false" else "true"
        await db.commit()
        await audit_log("bot_toggle", ip=request.client.host if request.client else "unknown")
    return {"enabled": state.value.lower() != "false"}

@app.post("/api/glass/liquidate")
async def glass_liquidate(request: Request, body: LiquidateRequest, _=Depends(require_admin)):
    if not ALLOW_LIQUIDATE:
        raise HTTPException(403, "Liquidation disabled")
    if body.confirm != "DELETE" or body.second_confirm != "CONFIRM":
        raise HTTPException(400, "Confirmation required: DELETE and CONFIRM")
    async with SessionLocal() as db:
        try:
            await db.execute(Dialog.__table__.delete())
            await db.execute(PostbackEvent.__table__.delete())
            await db.execute(User.__table__.delete())
            await db.commit()
            await audit_log("glass_liquidate", ip=request.client.host if request.client else "unknown")
            return {"ok": True, "message": "glass liquidated"}
        except Exception as e:
            await db.rollback()
            logger.error(f"Liquidate error: {e}")
            raise HTTPException(500, f"Error: {e}")


@app.get("/api/audit")
async def get_audit(_=Depends(require_admin), limit: int = 100):
    limit = max(1, min(limit, 200))
    async with SessionLocal() as db:
        rows = (await db.execute(
            select(
                AuditLog.id,
                AuditLog.action,
                AuditLog.user_id,
                AuditLog.ip,
                AuditLog.details,
                AuditLog.created_at
            )
            .order_by(AuditLog.id.desc())
            .limit(limit)
        )).all()
    return [
        {
            "id": r[0],
            "action": r[1],
            "user_id": r[2],
            "ip": r[3],
            "details": r[4],
            "created_at": r[5].isoformat() if r[5] else None,
        }
        for r in rows
    ]
@app.get("/api/messages")
async def messages(_=Depends(require_admin)):
    async with SessionLocal() as db:
        rows = (await db.execute(select(Dialog.user_id, Dialog.role, Dialog.content).order_by(Dialog.id.desc()).limit(100))).all()
    return [{"chat_id": r[0], "role": r[1], "text": r[2]} for r in rows]


# ============================================================
# VALERIA EXPERIMENT API
# ============================================================

@app.get("/api/experiments")
async def api_experiments(_=Depends(require_admin)):
    try:
        async with SessionLocal() as db:
            return {"ok": True, "experiments": await experiment_snapshot(db)}
    except Exception as e:
        logger.exception("Experiment snapshot failed")
        return {"ok": False, "error": "experiment_snapshot_failed"}


@app.post("/api/experiments/{experiment_id}/toggle")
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

@app.get("/api/funnel/intelligence")
async def api_funnel_intelligence(_=Depends(require_admin)):
    try:
        return {"ok": True, **await funnel_intelligence_snapshot()}
    except Exception:
        logger.exception("Funnel intelligence failed")
        return {"ok": False, "error": "funnel_intelligence_failed"}


@app.get("/api/experiments/{experiment_id}/analysis")
async def experiment_analysis(
    experiment_id: int,
    _=Depends(require_admin),
):
    async with SessionLocal() as db:
        experiment = await db.get(
            Experiment,
            experiment_id,
        )

        if not experiment:
            raise HTTPException(
                404,
                "experiment_not_found",
            )

        stats = await get_experiment_stats(
            db,
            experiment.id,
        )

        normalized = {
            "control": stats.get(
                experiment.control_version,
                stats.get("control", {}),
            ),
            "test": stats.get(
                experiment.test_version,
                stats.get("test", {}),
            ),
        }

        decision = experiment_decision(
            normalized
        )

        return {
            "ok": True,
            "experiment": {
                "id": experiment.id,
                "name": experiment.name,
                "enabled": bool(experiment.enabled),
                "status": (
                    "DRAFT"
                    if not experiment.enabled
                    else (
                        "WINNER_PENDING_APPROVAL"
                        if decision["action"] == "ROLLOUT"
                        else (
                            "LOSER_PENDING_APPROVAL"
                            if decision["action"] == "ROLLBACK"
                            else "RUNNING"
                        )
                    )
                ),
                "traffic_percent":
                    experiment.traffic_percent,
                "control_version":
                    experiment.control_version,
                "test_version":
                    experiment.test_version,
            },
            "variants": stats,
            "decision": decision,
            "manual_approval_required": True,
        }


@app.get("/api/ai/analyst/decision")
async def api_analyst_decision(_=Depends(require_admin)):
    try:
        return await analyst_experiment_decision()
    except Exception:
        logger.exception("Analyst decision failed")
        return {"ok": False, "error": "analyst_decision_failed"}


# ============================================================


# ============================================================
# ARES FINANCE P&L / FX HELPERS
# ============================================================

FINANCE_BASE_CURRENCY = "USD"


async def _finance_fx_to_usd(
    db,
    amount,
    currency,
    operation_date,
):
    """
    Convert an amount to the Finance base currency.

    FX semantics:
    - base_currency is the target/base currency.
    - quote_currency is the source currency being converted.
    - rate means: 1 quote_currency = rate base_currency.
    - Example: USD/EUR row with rate=1.17 means
      1 EUR = 1.17 USD.
    - USD is always 1:1.
    - Exact historical FX rate for operation_date is preferred.
    - If no exact rate exists, use the latest rate on or before
      operation_date.
    - Never invent a rate.
    """
    amount = float(amount or 0)
    currency = (currency or FINANCE_BASE_CURRENCY).upper().strip()

    if currency == FINANCE_BASE_CURRENCY:
        return {
            "ok": True,
            "amount_usd": amount,
            "rate": 1.0,
            "currency": currency,
        }

    # FinanceFXRate semantics:
    # base_currency = target currency (USD)
    # quote_currency = source currency (EUR, BRL, PEN, etc.)
    # rate = base units per 1 quote unit.
    #
    # Example:
    # base_currency="USD"
    # quote_currency="EUR"
    # rate=1.17
    # means 1 EUR = 1.17 USD.
    result = await db.execute(
        select(FinanceFXRate)
        .where(
            FinanceFXRate.base_currency == FINANCE_BASE_CURRENCY,
            FinanceFXRate.quote_currency == currency,
            FinanceFXRate.rate_date <= operation_date,
        )
        .order_by(FinanceFXRate.rate_date.desc())
        .limit(1)
    )

    fx = result.scalars().first()

    if fx is None or not fx.rate or fx.rate <= 0:
        return {
            "ok": False,
            "amount_usd": None,
            "rate": None,
            "currency": currency,
            "error": "FX_RATE_MISSING",
        }

    rate = float(fx.rate)

    return {
        "ok": True,
        "amount_usd": amount * rate,
        "rate": rate,
        "currency": currency,
    }


def _finance_period_bounds(period):
    """
    Return inclusive start and exclusive end dates.
    """
    from datetime import timedelta

    today = date.today()

    if period == "today":
        return today, today + timedelta(days=1)

    if period == "current_month":
        start = today.replace(day=1)

        if start.month == 12:
            end = date(start.year + 1, 1, 1)
        else:
            end = date(start.year, start.month + 1, 1)

        return start, end

    if period == "previous_month":
        current_start = today.replace(day=1)

        if current_start.month == 1:
            start = date(current_start.year - 1, 12, 1)
        else:
            start = date(
                current_start.year,
                current_start.month - 1,
                1,
            )

        return start, current_start

    if period == "lifetime":
        return None, None

    raise ValueError(f"Unknown finance period: {period}")


async def _finance_revenue_total(db, start, end):
    query = select(FinanceRevenue)

    if start is not None:
        query = query.where(FinanceRevenue.revenue_date >= start)

    if end is not None:
        query = query.where(FinanceRevenue.revenue_date < end)

    result = await db.execute(query)
    rows = result.scalars().all()

    total = 0.0
    unconverted = 0.0
    missing_fx = []

    for row in rows:
        fx = await _finance_fx_to_usd(
            db,
            row.amount,
            row.currency,
            row.revenue_date,
        )

        if not fx["ok"]:
            unconverted += float(row.amount or 0)
            missing_fx.append({
                "id": row.id,
                "currency": fx["currency"],
                "date": str(row.revenue_date),
                "amount": row.amount,
            })
            continue

        total += fx["amount_usd"]

    return {
        "total_usd": round(total, 2),
        "unconverted": round(unconverted, 2),
        "missing_fx": missing_fx,
        "rows": len(rows),
    }


async def _finance_expense_total(db, start, end):
    query = select(FinanceExpense)

    if start is not None:
        query = query.where(FinanceExpense.expense_date >= start)

    if end is not None:
        query = query.where(FinanceExpense.expense_date < end)

    result = await db.execute(query)
    rows = result.scalars().all()

    total = 0.0
    unconverted = 0.0
    missing_fx = []

    for row in rows:
        fx = await _finance_fx_to_usd(
            db,
            row.amount,
            row.currency,
            row.expense_date,
        )

        if not fx["ok"]:
            unconverted += float(row.amount or 0)
            missing_fx.append({
                "id": row.id,
                "currency": fx["currency"],
                "date": str(row.expense_date),
                "amount": row.amount,
            })
            continue

        total += fx["amount_usd"]

    return {
        "total_usd": round(total, 2),
        "unconverted": round(unconverted, 2),
        "missing_fx": missing_fx,
        "rows": len(rows),
    }





# ============================================================
# ARES FINANCE RECURRING BURN
# ============================================================

async def _finance_subscription_burn(db):
    """
    Calculates normalized recurring subscription burn.

    This function is read-only:
    - does not create expense records
    - does not modify subscriptions
    - does not modify financial history

    Subscription amounts are normalized to USD.
    """

    result = await db.execute(
        select(FinanceSubscription)
        .where(FinanceSubscription.active == True)
        .order_by(FinanceSubscription.next_charge.asc())
    )

    subscriptions = result.scalars().all()

    monthly_burn = 0.0
    weekly_burn = 0.0
    daily_burn = 0.0

    unconverted = []
    upcoming = []

    for sub in subscriptions:
        period = (sub.period or "monthly").lower().strip()

        fx = await _finance_fx_to_usd(
            db,
            sub.amount,
            sub.currency,
            date.today(),
        )

        if not fx["ok"]:
            unconverted.append({
                "id": sub.id,
                "service": sub.service,
                "amount": float(sub.amount or 0),
                "currency": fx["currency"],
                "period": period,
                "error": "FX_RATE_MISSING",
            })
            continue

        amount_usd = float(fx["amount_usd"])

        if period in ("monthly", "month"):
            monthly_burn += amount_usd
            weekly_burn += amount_usd * 12 / 52
            daily_burn += amount_usd * 12 / 365

        elif period in ("weekly", "week"):
            weekly_burn += amount_usd
            monthly_burn += amount_usd * 52 / 12
            daily_burn += amount_usd / 7

        elif period in ("daily", "day"):
            daily_burn += amount_usd
            weekly_burn += amount_usd * 7
            monthly_burn += amount_usd * 365 / 12

        elif period in ("yearly", "annual", "year"):
            monthly_burn += amount_usd / 12
            weekly_burn += amount_usd / 52
            daily_burn += amount_usd / 365

        else:
            unconverted.append({
                "id": sub.id,
                "service": sub.service,
                "amount": float(sub.amount or 0),
                "currency": fx["currency"],
                "period": period,
                "error": "UNKNOWN_SUBSCRIPTION_PERIOD",
            })
            continue

        if sub.next_charge:
            upcoming.append({
                "id": sub.id,
                "service": sub.service,
                "amount_usd": round(amount_usd, 2),
                "original_amount": float(sub.amount or 0),
                "currency": fx["currency"],
                "period": period,
                "next_charge": str(sub.next_charge),
            })

    upcoming.sort(key=lambda item: item["next_charge"])

    return {
        "monthly_burn_usd": round(monthly_burn, 2),
        "weekly_burn_usd": round(weekly_burn, 2),
        "daily_burn_usd": round(daily_burn, 2),
        "active_subscriptions": len(subscriptions),
        "unconverted": unconverted,
        "upcoming": upcoming[:20],
    }




# ============================================================
# ARES FINANCE AI SPEND
# ============================================================

async def _finance_ai_spend(db, start=None, end=None):
    """
    Calculates AI usage cost for a Finance period.

    Read-only:
    - does not modify AI usage records
    - does not create expenses
    - does not modify revenue

    Cost is already stored in FinanceAIUsage.cost, so no FX
    conversion is applied here unless the stored currency
    differs from the Finance base currency.
    """

    query = select(FinanceAIUsage)

    if start is not None:
        query = query.where(
            FinanceAIUsage.usage_date >= start
        )

    if end is not None:
        query = query.where(
            FinanceAIUsage.usage_date < end
        )

    result = await db.execute(query)
    rows = result.scalars().all()

    total_usd = 0.0
    total_requests = 0
    total_input_tokens = 0
    total_output_tokens = 0

    by_model = {}
    unconverted = []

    for row in rows:
        currency = (
            row.currency
            or FINANCE_BASE_CURRENCY
        ).upper().strip()

        cost = float(row.cost or 0)

        total_requests += int(row.requests or 0)
        total_input_tokens += int(row.input_tokens or 0)
        total_output_tokens += int(row.output_tokens or 0)

        if currency == FINANCE_BASE_CURRENCY:
            cost_usd = cost
        else:
            fx = await _finance_fx_to_usd(
                db,
                cost,
                currency,
                row.usage_date,
            )

            if not fx["ok"]:
                unconverted.append({
                    "id": row.id,
                    "model": row.model,
                    "cost": cost,
                    "currency": currency,
                    "date": str(row.usage_date),
                    "error": "FX_RATE_MISSING",
                })
                continue

            cost_usd = float(fx["amount_usd"])

        total_usd += cost_usd

        model_name = row.model or "unknown"

        if model_name not in by_model:
            by_model[model_name] = {
                "model": model_name,
                "cost_usd": 0.0,
                "requests": 0,
                "input_tokens": 0,
                "output_tokens": 0,
            }

        by_model[model_name]["cost_usd"] += cost_usd
        by_model[model_name]["requests"] += int(
            row.requests or 0
        )
        by_model[model_name]["input_tokens"] += int(
            row.input_tokens or 0
        )
        by_model[model_name]["output_tokens"] += int(
            row.output_tokens or 0
        )

    models = []

    for item in by_model.values():
        item["cost_usd"] = round(
            item["cost_usd"],
            8,
        )

        models.append(item)

    models.sort(
        key=lambda item: item["cost_usd"],
        reverse=True,
    )


    total_tokens = (
        total_input_tokens
        + total_output_tokens
    )

    avg_cost_per_request_usd = (
        total_usd / total_requests
        if total_requests > 0
        else 0.0
    )

    cost_per_1k_tokens_usd = (
        total_usd / (total_tokens / 1000)
        if total_tokens > 0
        else 0.0
    )

    for item in models:
        item_tokens = (
            item["input_tokens"]
            + item["output_tokens"]
        )
        item_requests = item["requests"]

        item["avg_cost_per_request_usd"] = round(
            item["cost_usd"] / item_requests
            if item_requests > 0
            else 0.0,
            8,
        )

        item["cost_per_1k_tokens_usd"] = round(
            item["cost_usd"] / (item_tokens / 1000)
            if item_tokens > 0
            else 0.0,
            8,
        )

    today = date.today()
    month_start = today.replace(day=1)

    if start is None and end is None:
        month_rows = [
            row
            for row in rows
            if row.usage_date >= month_start
            and row.usage_date <= today
        ]
        today_rows = [
            row
            for row in month_rows
            if row.usage_date == today
        ]
    else:
        month_rows = []
        today_rows = []

    async def _sum_rows(rows_to_sum):
        total = 0.0
        for row in rows_to_sum:
            currency = (
                row.currency
                or FINANCE_BASE_CURRENCY
            ).upper().strip()
            cost = float(row.cost or 0)

            if currency == FINANCE_BASE_CURRENCY:
                total += cost
                continue

            fx = await _finance_fx_to_usd(
                db,
                cost,
                currency,
                row.usage_date,
            )
            if fx["ok"]:
                total += float(fx["amount_usd"])

        return total

    today_usd = await _sum_rows(today_rows)
    current_month_usd = await _sum_rows(month_rows)

    days_elapsed = today.day
    days_in_month = calendar.monthrange(
        today.year,
        today.month,
    )[1]

    daily_average_usd = (
        current_month_usd / days_elapsed
        if days_elapsed > 0
        else 0.0
    )

    projected_month_usd = (
        daily_average_usd * days_in_month
        if days_in_month > 0
        else 0.0
    )
    return {
        "avg_cost_per_request_usd": round(
            avg_cost_per_request_usd,
            8,
        ),
        "cost_per_1k_tokens_usd": round(
            cost_per_1k_tokens_usd,
            8,
        ),
        "total_tokens": total_tokens,
        "today_usd": round(today_usd, 8),
        "current_month_usd": round(current_month_usd, 8),
        "daily_average_usd": round(daily_average_usd, 8),
        "projected_month_usd": round(projected_month_usd, 8),
        "days_elapsed": days_elapsed,
        "days_in_month": days_in_month,
        "total_usd": round(total_usd, 8),
        "requests": total_requests,
        "input_tokens": total_input_tokens,
        "output_tokens": total_output_tokens,
        "rows": len(rows),
        "models": models,
        "unconverted": unconverted,
    }


# ARES FINANCE API 1.0
# ============================================================

@app.get("/api/finance/overview")
async def finance_overview(
    _: object = Depends(require_admin),
):
    async with SessionLocal() as db:
        periods = {}

        for period in (
            "today",
            "current_month",
            "previous_month",
            "lifetime",
        ):
            start, end = _finance_period_bounds(period)

            revenue = await _finance_revenue_total(
                db,
                start,
                end,
            )

            expenses = await _finance_expense_total(
                db,
                start,
                end,
            )

            ai = await _finance_ai_spend(
                db,
                start,
                end,
            )

            periods[period] = {
                "revenue_usd": revenue["total_usd"],
                "expenses_usd": expenses["total_usd"],
                "ai_cost_usd": ai["total_usd"],
                "net_profit_usd": round(
                    revenue["total_usd"]
                    - expenses["total_usd"]
                    - ai["total_usd"],
                    2,
                ),
                "revenue_unconverted": revenue["unconverted"],
                "expenses_unconverted": expenses["unconverted"],
                "ai_unconverted": ai["unconverted"],
                "missing_fx_revenue": len(
                    revenue["missing_fx"]
                ),
                "missing_fx_expenses": len(
                    expenses["missing_fx"]
                ),
                "missing_fx_ai": len(
                    ai["unconverted"]
                ),
            }

        burn = await _finance_subscription_burn(db)

        current_month = periods["current_month"]

        actual_total_cost = round(
            current_month["expenses_usd"]
            + current_month["ai_cost_usd"],
            8,
        )
        actual_net_profit = round(
            current_month["revenue_usd"]
            - actual_total_cost,
            8,
        )
        monthly_recurring_run_rate = round(
            burn["monthly_burn_usd"],
            8,
        )
        projected_monthly_cost = round(
            actual_total_cost
            + monthly_recurring_run_rate,
            8,
        )
        committed_total = projected_monthly_cost

        projected_net = round(
            current_month["revenue_usd"]
            - projected_monthly_cost,
            8,
        )

        ai_lifetime = await _finance_ai_spend(db)

        return {
            "ok": True,
            "base_currency": FINANCE_BASE_CURRENCY,

            "periods": periods,

            "recurring": {
                "monthly_burn_usd": burn["monthly_burn_usd"],
                "weekly_burn_usd": burn["weekly_burn_usd"],
                "daily_burn_usd": burn["daily_burn_usd"],
                "active_subscriptions": burn[
                    "active_subscriptions"
                ],
                "unconverted": burn["unconverted"],
                "upcoming": burn["upcoming"],
            },

            "ai": {
                "lifetime_cost_usd": ai_lifetime["total_usd"],
                "requests": ai_lifetime["requests"],
                "input_tokens": ai_lifetime["input_tokens"],
                "output_tokens": ai_lifetime["output_tokens"],
                "models": ai_lifetime["models"],
                "unconverted": ai_lifetime["unconverted"],
            },

            "forecast": {
                "current_month_actual_expenses_usd": current_month[
                    "expenses_usd"
                ],
                "current_month_ai_cost_usd": current_month[
                    "ai_cost_usd"
                ],
                "current_month_committed_recurring_usd": burn[
                    "monthly_burn_usd"
                ],
                "current_month_actual_total_cost_usd": actual_total_cost,
                "current_month_actual_net_profit_usd": actual_net_profit,
                "current_month_projected_monthly_cost_usd": projected_monthly_cost,
                "current_month_committed_total_usd": committed_total,
                "current_month_projected_net_usd": projected_net,
            },
        }


@app.get("/api/finance/expenses")
async def finance_expenses(
    _: object = Depends(require_admin),
):
    async with SessionLocal() as db:
        result = await db.execute(
            select(FinanceExpense)
            .order_by(FinanceExpense.expense_date.desc())
            .limit(500)
        )
        rows = result.scalars().all()

        return {
            "ok": True,
            "items": [
                {
                    "id": x.id,
                    "category": x.category,
                    "title": x.title,
                    "amount": x.amount,
                    "currency": x.currency,
                    "recurring": x.recurring,
                    "date": str(x.expense_date),
                    "note": x.note,
                }
                for x in rows
            ],
        }


@app.get("/api/finance/revenue")
async def finance_revenue(
    _: object = Depends(require_admin),
):
    async with SessionLocal() as db:
        result = await db.execute(
            select(FinanceRevenue)
            .order_by(FinanceRevenue.revenue_date.desc())
            .limit(500)
        )
        rows = result.scalars().all()

        return {
            "ok": True,
            "items": [
                {
                    "id": x.id,
                    "source": x.source,
                    "title": x.title,
                    "amount": x.amount,
                    "currency": x.currency,
                    "conversions": x.conversions,
                    "geo": x.geo,
                    "date": str(x.revenue_date),
                    "note": x.note,
                }
                for x in rows
            ],
        }


@app.get("/api/finance/subscriptions")
async def finance_subscriptions(
    _: object = Depends(require_admin),
):
    async with SessionLocal() as db:
        result = await db.execute(
            select(FinanceSubscription)
            .order_by(FinanceSubscription.next_charge.asc())
        )
        rows = result.scalars().all()

        return {
            "ok": True,
            "items": [
                {
                    "id": x.id,
                    "service": x.service,
                    "category": x.category,
                    "amount": x.amount,
                    "currency": x.currency,
                    "period": x.period,
                    "next_charge": (
                        str(x.next_charge)
                        if x.next_charge else None
                    ),
                    "active": x.active,
                    "budget_limit": x.budget_limit,
                    "note": x.note,
                }
                for x in rows
            ],
        }


@app.get("/api/finance/budgets")
async def finance_budgets(
    _: object = Depends(require_admin),
):
    async with SessionLocal() as db:
        result = await db.execute(
            select(FinanceBudget).where(
                FinanceBudget.active == True
            )
        )
        rows = result.scalars().all()

        return {
            "ok": True,
            "items": [
                {
                    "id": x.id,
                    "category": x.category,
                    "amount": x.amount,
                    "currency": x.currency,
                    "period": x.period,
                }
                for x in rows
            ],
        }


@app.get("/api/finance/ai")
async def finance_ai(
    _: object = Depends(require_admin),
):
    async with SessionLocal() as db:
        analytics = await _finance_ai_spend(db)

        result = await db.execute(
            select(FinanceAIUsage)
            .order_by(FinanceAIUsage.usage_date.desc())
            .limit(500)
        )
        rows = result.scalars().all()

        return {
            "ok": True,
            "total_cost": analytics["total_usd"],
            "today_usd": analytics["today_usd"],
            "current_month_usd": analytics["current_month_usd"],
            "daily_average_usd": analytics["daily_average_usd"],
            "projected_month_usd": analytics["projected_month_usd"],
            "days_elapsed": analytics["days_elapsed"],
            "days_in_month": analytics["days_in_month"],
            "requests": analytics["requests"],
            "input_tokens": analytics["input_tokens"],
            "output_tokens": analytics["output_tokens"],
            "total_tokens": analytics["total_tokens"],
            "avg_cost_per_request_usd": analytics[
                "avg_cost_per_request_usd"
            ],
            "cost_per_1k_tokens_usd": analytics[
                "cost_per_1k_tokens_usd"
            ],
            "models": analytics["models"],
            "unconverted": analytics["unconverted"],
            "items": [
                {
                    "id": x.id,
                    "model": x.model,
                    "requests": x.requests,
                    "input_tokens": x.input_tokens,
                    "output_tokens": x.output_tokens,
                    "cost": x.cost,
                    "currency": x.currency,
                    "date": str(x.usage_date),
                }
                for x in rows
            ],
        }


@app.get("/api/finance/watchdog")
async def finance_watchdog(
    _: object = Depends(require_admin),
):
    async with SessionLocal() as db:
        events = []

        result = await db.execute(
            select(FinanceBudget).where(
                FinanceBudget.active == True
            )
        )
        budgets = result.scalars().all()

        start, end = _finance_period_bounds("current_month")

        for budget in budgets:
            query = select(FinanceExpense).where(
                FinanceExpense.category == budget.category
            )

            if budget.period == "monthly":
                query = query.where(
                    FinanceExpense.expense_date >= start,
                    FinanceExpense.expense_date < end,
                )

            elif budget.period == "daily":
                today = date.today()
                query = query.where(
                    FinanceExpense.expense_date == today
                )

            elif budget.period == "weekly":
                from datetime import timedelta

                today = date.today()
                week_start = today - timedelta(
                    days=today.weekday()
                )

                query = query.where(
                    FinanceExpense.expense_date >= week_start,
                    FinanceExpense.expense_date <= today,
                )

            result = await db.execute(query)
            expenses = result.scalars().all()

            spent_usd = 0.0
            unconverted = 0.0
            missing_fx = 0

            for expense in expenses:
                fx = await _finance_fx_to_usd(
                    db,
                    expense.amount,
                    expense.currency,
                    expense.expense_date,
                )

                if not fx["ok"]:
                    unconverted += float(
                        expense.amount or 0
                    )
                    missing_fx += 1
                    continue

                spent_usd += fx["amount_usd"]

            budget_fx = await _finance_fx_to_usd(
                db,
                budget.amount,
                budget.currency,
                date.today(),
            )

            if not budget_fx["ok"]:
                events.append({
                    "category": budget.category,
                    "severity": "critical",
                    "title": "Budget FX rate missing",
                    "spent_usd": round(spent_usd, 2),
                    "budget_usd": None,
                    "usage_percent": None,
                    "unconverted": round(unconverted, 2),
                    "missing_fx": missing_fx,
                    "error": "FX_RATE_MISSING",
                })
                continue

            budget_usd = budget_fx["amount_usd"]

            if budget_usd <= 0:
                continue

            ratio = spent_usd / budget_usd

            if ratio >= 1:
                severity = "critical"
                title = "Budget exceeded"
            elif ratio >= 0.8:
                severity = "warning"
                title = "Budget warning"
            else:
                severity = "ok"
                title = "Budget normal"

            events.append({
                "category": budget.category,
                "period": budget.period,
                "severity": severity,
                "title": title,
                "spent_usd": round(spent_usd, 2),
                "budget_usd": round(budget_usd, 2),
                "usage_percent": round(ratio * 100, 1),
                "unconverted": round(unconverted, 2),
                "missing_fx": missing_fx,
            })

        return {
            "ok": True,
            "base_currency": FINANCE_BASE_CURRENCY,
            "items": events,
        }


@app.get("/health")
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

@app.post("/api/auth/login")
async def auth_login(request: Request, body: LoginRequest):
    ip = request.client.host if request.client else "unknown"
    if not check_login_rate(ip):
        await audit_log("login_failed_rate_limit", ip=ip)
        raise HTTPException(status_code=429, detail="Too many login attempts")
    if not hmac.compare_digest(body.password.encode(), ADMIN_PASSWORD.encode()):
        await audit_log("login_failed_wrong_password", ip=ip)
        raise HTTPException(status_code=401, detail="Wrong password")
    token = secrets.token_urlsafe(32)
    token_hash = hash_token(token)
    expires_at = datetime.now(timezone.utc) + timedelta(seconds=ADMIN_TOKEN_TTL)
    async with SessionLocal() as db:
        await db.execute(AdminSession.__table__.delete().where(AdminSession.expires_at < datetime.now(timezone.utc)))
        db.add(AdminSession(token_hash=token_hash, expires_at=expires_at))
        await db.commit()
    await audit_log("login_success", ip=ip)
    return {"token": token, "expires_at": expires_at.isoformat()}

@app.post("/api/auth/logout")
async def auth_logout(request: Request, _=Depends(require_admin)):
    token = request.headers.get("X-Admin-Token", "")
    if token:
        token_hash = hash_token(token)
        async with SessionLocal() as db:
            sess = await db.get(AdminSession, token_hash)
            if sess:
                await db.delete(sess)
                await db.commit()
                await audit_log("logout", ip=request.client.host if request.client else "unknown")
    return {"ok": True}



# ================= VALERIA 4.0 INTELLIGENCE PATCH =================
#
# Additive intelligence layer.
#
# IMPORTANT:
# - Does NOT replace customer-facing AI.
# - Does NOT automatically change funnel state.
# - Does NOT automatically rollout/rollback experiments.
# - Uses existing User / Dialog / AICall / PostbackEvent /
#   Experiment / ExperimentAssignment / SessionLocal objects.
#
# ==================================================================

import math
import statistics
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone

VALERIA_40_VERSION = "4.0.0"

try:
    from fastapi.responses import HTMLResponse
except Exception:
    HTMLResponse = None


# ------------------------------------------------------------------
# Generic helpers
# ------------------------------------------------------------------

def _v40_safe_int(value, default=0):
    try:
        return int(value)
    except Exception:
        return default


def _v40_safe_float(value, default=0.0):
    try:
        return float(value)
    except Exception:
        return default


def _v40_stage(value):
    value = str(value or "unknown").strip().lower()
    return value or "unknown"


def _v40_now():
    return datetime.now(timezone.utc)


def _v40_json(ok=True, data=None, error=None, request_id=None):
    import uuid

    return {
        "ok": bool(ok),
        "data": data if data is not None else {},
        "error": error,
        "request_id": request_id or uuid.uuid4().hex[:12],
        "version": VALERIA_40_VERSION,
    }


# ------------------------------------------------------------------
# Funnel intelligence
# ------------------------------------------------------------------

async def valeria40_funnel_intelligence():
    """
    Read-only funnel intelligence.

    Uses the existing User.stage values.
    """

    async with SessionLocal() as db:

        rows = (
            await db.execute(
                select(
                    User.stage,
                    func.count(User.id),
                )
                .group_by(User.stage)
            )
        ).all()

        total = sum(_v40_safe_int(count) for _, count in rows)

        stages = {
            _v40_stage(stage): _v40_safe_int(count)
            for stage, count in rows
        }

        ordered = [
            "new",
            "conversation",
            "qualified",
            "offer",
            "click",
            "registration",
            "deposit",
            "deposited",
            "converted",
            "lost",
            "reactivated",
        ]

        funnel = []

        for stage in ordered:
            count = stages.get(stage, 0)

            funnel.append({
                "stage": stage,
                "count": count,
                "share": round(
                    count / total * 100,
                    2
                ) if total else 0,
            })

        known = [x for x in funnel if x["stage"] in stages]

        transitions = []

        for index in range(len(known) - 1):
            current = known[index]
            nxt = known[index + 1]

            base = current["count"]
            target = nxt["count"]

            conversion = (
                target / base * 100
                if base
                else 0
            )

            transitions.append({
                "from": current["stage"],
                "to": nxt["stage"],
                "from_count": base,
                "to_count": target,
                "conversion": round(conversion, 2),
            })

        weakest = None

        if transitions:
            weakest = min(
                transitions,
                key=lambda x: x["conversion"]
            )

        return {
            "total_users": total,
            "stages": funnel,
            "transitions": transitions,
            "weakest_transition": weakest,
        }


# ------------------------------------------------------------------
# AI health
# ------------------------------------------------------------------

async def valeria40_ai_health():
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

        failed = total - successful

        fallback = (
            await db.scalar(
                select(func.count(AICall.id))
                .where(AICall.fallback == True)
            )
        ) or 0

        avg_latency = (
            await db.scalar(
                select(func.avg(AICall.latency_ms))
            )
        )

        recent_failed = (
            await db.scalar(
                select(func.count(AICall.id))
                .where(
                    AICall.success == False
                )
                .where(
                    AICall.id >= max(total - 100, 0)
                )
            )
        ) or 0

        models = (
            await db.execute(
                select(
                    AICall.model,
                    func.count(AICall.id),
                )
                .group_by(AICall.model)
                .order_by(
                    func.count(AICall.id).desc()
                )
            )
        ).all()

        return {
            "total_calls": total,
            "successful": successful,
            "failed": failed,
            "fallbacks": fallback,
            "success_rate": round(
                successful / total * 100,
                2
            ) if total else 100,
            "failure_rate": round(
                failed / total * 100,
                2
            ) if total else 0,
            "fallback_rate": round(
                fallback / total * 100,
                2
            ) if total else 0,
            "avg_latency_ms": round(
                float(avg_latency or 0),
                2,
            ),
            "recent_failures": _v40_safe_int(
                recent_failed
            ),
            "models": [
                {
                    "model": str(model or "unknown"),
                    "calls": _v40_safe_int(count),
                }
                for model, count in models
            ],
        }


# ------------------------------------------------------------------
# Watchdog
# ------------------------------------------------------------------

async def valeria40_watchdog():
    funnel = await valeria40_funnel_intelligence()
    ai = await valeria40_ai_health()

    alerts = []

    if ai["failure_rate"] >= 10:
        alerts.append({
            "severity": "critical",
            "type": "ai_failure_rate",
            "title": "High AI failure rate",
            "value": ai["failure_rate"],
            "threshold": 10,
            "recommendation": "Inspect LLM provider, API limits and fallback path.",
        })
    elif ai["failure_rate"] >= 5:
        alerts.append({
            "severity": "warning",
            "type": "ai_failure_rate",
            "title": "Elevated AI failure rate",
            "value": ai["failure_rate"],
            "threshold": 5,
            "recommendation": "Inspect recent failed AICall records.",
        })

    if ai["fallback_rate"] >= 20:
        alerts.append({
            "severity": "warning",
            "type": "fallback_rate",
            "title": "High fallback usage",
            "value": ai["fallback_rate"],
            "threshold": 20,
            "recommendation": "Review primary model availability and latency.",
        })

    if ai["avg_latency_ms"] >= 5000:
        alerts.append({
            "severity": "critical",
            "type": "llm_latency",
            "title": "Very high AI latency",
            "value": ai["avg_latency_ms"],
            "threshold": 5000,
            "recommendation": "Inspect provider latency and timeout configuration.",
        })
    elif ai["avg_latency_ms"] >= 2500:
        alerts.append({
            "severity": "warning",
            "type": "llm_latency",
            "title": "Elevated AI latency",
            "value": ai["avg_latency_ms"],
            "threshold": 2500,
            "recommendation": "Monitor model latency and fallback frequency.",
        })

    weakest = funnel.get("weakest_transition")

    if weakest and weakest["conversion"] < 5:
        alerts.append({
            "severity": "warning",
            "type": "funnel_drop",
            "title": "Weak funnel transition",
            "value": weakest["conversion"],
            "threshold": 5,
            "transition": (
                weakest["from"]
                + " → "
                + weakest["to"]
            ),
            "recommendation": (
                "Analyze conversations and experiment around this transition."
            ),
        })

    return {
        "status": (
            "critical"
            if any(x["severity"] == "critical" for x in alerts)
            else "warning"
            if alerts
            else "healthy"
        ),
        "alerts": alerts,
        "generated_at": _v40_now().isoformat(),
    }


# ------------------------------------------------------------------
# Client intelligence
# ------------------------------------------------------------------

async def valeria40_client_intelligence(chat_id: int):
    async with SessionLocal() as db:

        user = await db.get(User, chat_id)

        if not user:
            return {
                "ok": False,
                "error": "user_not_found",
            }

        rows = (
            await db.execute(
                select(
                    Dialog.role,
                    Dialog.content,
                )
                .where(
                    Dialog.user_id == user.id
                )
                .order_by(Dialog.id.desc())
                .limit(40)
            )
        ).all()

        messages = [
            {
                "role": str(role),
                "content": str(content or "")[:1000],
            }
            for role, content in reversed(rows)
        ]

        text = " ".join(
            x["content"].lower()
            for x in messages
            if x["role"] == "user"
        )

        objections = {
            "trust": [
                "no confio",
                "confiar",
                "estafa",
                "seguro",
                "scam",
            ],
            "price": [
                "caro",
                "precio",
                "dinero",
                "pagar",
            ],
            "time": [
                "después",
                "mañana",
                "luego",
                "ahora no",
            ],
            "withdrawal": [
                "retirar",
                "retiro",
                "withdraw",
                "sacar",
            ],
        }

        detected = []

        for name, words in objections.items():
            if any(word in text for word in words):
                detected.append(name)

        stage = _v40_stage(user.stage)

        hot_stages = {
            "qualified",
            "offer",
            "click",
            "registration",
            "deposit",
            "deposited",
        }

        probability = 35

        if stage in hot_stages:
            probability += 30

        if len(messages) >= 6:
            probability += 10

        if detected:
            probability -= 5

        probability = max(
            1,
            min(99, probability)
        )

        if probability >= 70:
            temperature = "HOT"
        elif probability >= 45:
            temperature = "WARM"
        else:
            temperature = "COLD"

        if detected:
            next_action = (
                "resolve_" + detected[0] + "_objection"
            )
        elif stage in {"offer", "action"}:
            next_action = "clarify_offer"
        elif stage in {"qualified", "conversation"}:
            next_action = "continue_qualification"
        else:
            next_action = "build_trust"

        return {
            "ok": True,
            "user_id": user.id,
            "stage": stage,
            "regime": str(user.regime or "casual"),
            "temperature": temperature,
            "conversion_probability": probability,
            "objections": detected,
            "next_best_action": next_action,
            "messages_analyzed": len(messages),
        }


# ------------------------------------------------------------------
# Experiment intelligence
# ------------------------------------------------------------------

async def valeria40_experiments():
    async with SessionLocal() as db:

        experiments = (
            await db.execute(
                select(Experiment)
                .order_by(
                    Experiment.id.desc()
                )
                .limit(100)
            )
        ).scalars().all()

        result = []

        for experiment in experiments:

            assignments = (
                await db.execute(
                    select(
                        ExperimentAssignment.variant,
                        func.count(
                            ExperimentAssignment.id
                        ),
                    )
                    .where(
                        ExperimentAssignment.experiment_id
                        == experiment.id
                    )
                    .group_by(
                        ExperimentAssignment.variant
                    )
                )
            ).all()

            variants = {
                str(variant): _v40_safe_int(count)
                for variant, count in assignments
            }

            result.append({
                "id": experiment.id,
                "name": experiment.name,
                "enabled": bool(experiment.enabled),
                "traffic_percent": experiment.traffic_percent,
                "control_version": experiment.control_version,
                "test_version": experiment.test_version,
                "variants": variants,
                "total_assigned": sum(
                    variants.values()
                ),
            })

        return result


# ------------------------------------------------------------------
# Decision engine
# ------------------------------------------------------------------

async def valeria40_decision():

    funnel = await valeria40_funnel_intelligence()
    ai = await valeria40_ai_health()
    experiments = await valeria40_experiments()

    alerts = []

    if ai["failure_rate"] >= 10:
        return {
            "action": "NO_CHANGE",
            "confidence": 95,
            "reason": "ai_failure_rate_too_high",
            "details": (
                "Do not evaluate funnel experiments while AI reliability "
                "is degraded."
            ),
        }

    weakest = funnel.get("weakest_transition")

    if weakest and weakest["conversion"] < 5:
        return {
            "action": "CREATE_EXPERIMENT",
            "confidence": 82,
            "reason": "weakest_funnel_transition",
            "target": (
                weakest["from"]
                + "_to_"
                + weakest["to"]
            ),
            "hypothesis": (
                "Improving the weakest funnel transition may increase "
                "downstream conversion."
            ),
            "current_conversion": weakest["conversion"],
        }

    active = [
        x for x in experiments
        if x["enabled"]
    ]

    if active:
        return {
            "action": "CONTINUE_EXPERIMENT",
            "confidence": 75,
            "reason": "active_experiment_requires_more_observation",
            "active_experiments": len(active),
        }

    return {
        "action": "NO_CHANGE",
        "confidence": 72,
        "reason": "no_actionable_anomaly",
    }


# ------------------------------------------------------------------
# Unified intelligence endpoint
# ------------------------------------------------------------------

@app.get("/api/control/intelligence")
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


@app.get("/api/control/watchdog")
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


@app.get("/api/control/ai-health")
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


@app.get("/api/control/funnel")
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


@app.get("/api/control/experiments-intelligence")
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


@app.get("/api/control/decision")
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


@app.get("/api/control/client-intelligence/{chat_id}")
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


# ------------------------------------------------------------------
# Control Center 4.0 UI
# ------------------------------------------------------------------

VALERIA_40_UI = r"""
<style id="valeria40-style">
#valeria40-overlay{
 position:fixed;
 right:18px;
 bottom:18px;
 z-index:999999;
 font-family:Inter,system-ui,-apple-system,BlinkMacSystemFont,sans-serif;
}
#valeria40-toggle{
 border:1px solid rgba(255,255,255,.14);
 background:#111318;
 color:#fff;
 padding:11px 15px;
 border-radius:12px;
 cursor:pointer;
 box-shadow:0 10px 40px rgba(0,0,0,.35);
 font-weight:700;
}
#valeria40-panel{
 display:none;
 position:fixed;
 inset:24px;
 background:#0b0d11;
 color:#e9edf5;
 border:1px solid rgba(255,255,255,.1);
 border-radius:18px;
 box-shadow:0 30px 100px rgba(0,0,0,.65);
 overflow:auto;
 padding:22px;
}
#valeria40-panel.open{display:block}
.v40-head{
 display:flex;
 justify-content:space-between;
 align-items:center;
 margin-bottom:20px;
}
.v40-title{font-size:23px;font-weight:800}
.v40-sub{font-size:12px;color:#8d96a8;margin-top:4px}
.v40-close{
 background:#191c23;color:#fff;border:0;border-radius:9px;
 padding:8px 12px;cursor:pointer;
}
.v40-grid{
 display:grid;
 grid-template-columns:repeat(4,minmax(0,1fr));
 gap:12px;
 margin-bottom:14px;
}
.v40-card{
 background:#11141a;
 border:1px solid rgba(255,255,255,.07);
 border-radius:14px;
 padding:15px;
}
.v40-label{
 color:#858fa2;
 font-size:11px;
 text-transform:uppercase;
 letter-spacing:.08em;
}
.v40-value{
 font-size:25px;
 font-weight:800;
 margin-top:7px;
}
.v40-good{color:#62d394}
.v40-warn{color:#f2c866}
.v40-bad{color:#f36b6b}
.v40-section{
 background:#101319;
 border:1px solid rgba(255,255,255,.07);
 border-radius:14px;
 padding:16px;
 margin-bottom:14px;
}
.v40-section h3{
 margin:0 0 12px;
 font-size:15px;
}
.v40-stage{
 display:flex;
 align-items:center;
 gap:8px;
 margin:8px 0;
}
.v40-stage-name{
 width:115px;
 color:#aab2c0;
 font-size:12px;
}
.v40-bar{
 flex:1;
 height:8px;
 background:#1b1f27;
 border-radius:99px;
 overflow:hidden;
}
.v40-bar>i{
 display:block;
 height:100%;
 background:#6f8cff;
 border-radius:99px;
}
.v40-count{
 width:70px;
 text-align:right;
 font-size:12px;
}
.v40-alert{
 padding:11px;
 border-radius:10px;
 background:#181b22;
 margin:7px 0;
 font-size:12px;
}
.v40-alert.critical{border-left:3px solid #f36b6b}
.v40-alert.warning{border-left:3px solid #f2c866}
.v40-alert.healthy{border-left:3px solid #62d394}
.v40-decision{
 background:#151923;
 border-radius:12px;
 padding:15px;
}
.v40-action{
 font-size:18px;
 font-weight:800;
 margin-bottom:6px;
}
.v40-table{
 width:100%;
 border-collapse:collapse;
 font-size:12px;
}
.v40-table td,.v40-table th{
 padding:9px;
 border-bottom:1px solid rgba(255,255,255,.06);
 text-align:left;
}
@media(max-width:900px){
 .v40-grid{grid-template-columns:repeat(2,1fr)}
 #valeria40-panel{inset:8px}
}
</style>

<div id="valeria40-overlay">
<button id="valeria40-toggle">VALERIA 4.0</button>
<div id="valeria40-panel">

<div class="v40-head">
<div>
<div class="v40-title">VALERIA Control Intelligence 4.0</div>
<div class="v40-sub">
Funnel · AI Health · Experiments · Watchdog · Decision Engine
</div>
</div>
<button class="v40-close" onclick="v40Close()">Close</button>
</div>

<div id="v40-content">
Loading intelligence…
</div>

</div>
</div>

<script id="valeria40-script">
(function(){

let v40Timer=null;

function esc(value){
 return String(value ?? '')
  .replace(/&/g,'&amp;')
  .replace(/</g,'&lt;')
  .replace(/>/g,'&gt;')
  .replace(/"/g,'&quot;');
}

function fmt(value){
 return Number(value || 0).toLocaleString();
}

function pct(value){
 return Number(value || 0).toFixed(2)+'%';
}

async function v40Load(){

 const box=document.getElementById('v40-content');

 if(!box)return;

 try{

  const response=await fetch('/api/control/intelligence',{
   credentials:'same-origin',
   headers:{'Accept':'application/json'}
  });

  const raw=await response.text();

  let data;

  try{
   data=JSON.parse(raw);
  }catch(e){
   throw new Error(
    'Invalid JSON response: HTTP '+response.status
   );
  }

  if(!response.ok || !data.ok){
   throw new Error(
    data.error || ('HTTP '+response.status)
   );
  }

  const d=data.data || {};
  const funnel=d.funnel || {};
  const ai=d.ai || {};
  const watchdog=d.watchdog || {};
  const decision=d.decision || {};
  const experiments=d.experiments || [];

  let html='';

  html+=`
   <div class="v40-grid">

    <div class="v40-card">
     <div class="v40-label">Users</div>
     <div class="v40-value">${fmt(funnel.total_users)}</div>
    </div>

    <div class="v40-card">
     <div class="v40-label">AI Success</div>
     <div class="v40-value ${
       ai.success_rate>=98?'v40-good':
       ai.success_rate>=95?'v40-warn':'v40-bad'
      }">${pct(ai.success_rate)}</div>
    </div>

    <div class="v40-card">
     <div class="v40-label">AI Latency</div>
     <div class="v40-value ${
       ai.avg_latency_ms<1500?'v40-good':
       ai.avg_latency_ms<3000?'v40-warn':'v40-bad'
      }">${fmt(ai.avg_latency_ms)}ms</div>
    </div>

    <div class="v40-card">
     <div class="v40-label">Watchdog</div>
     <div class="v40-value ${
       watchdog.status==='healthy'
       ?'v40-good'
       :watchdog.status==='warning'
       ?'v40-warn':'v40-bad'
      }">${esc(watchdog.status || 'unknown')}</div>
    </div>

   </div>
  `;

  html+=`
   <div class="v40-section">
    <h3>FUNNEL RADAR</h3>
  `;

  const stages=funnel.stages || [];

  for(const stage of stages){

   const share=Number(stage.share || 0);

   html+=`
    <div class="v40-stage">
     <div class="v40-stage-name">
      ${esc(stage.stage)}
     </div>

     <div class="v40-bar">
      <i style="width:${Math.min(100,Math.max(0,share))}%"></i>
     </div>

     <div class="v40-count">
      ${fmt(stage.count)}
     </div>
    </div>
   `;
  }

  html+=`</div>`;

  html+=`
   <div class="v40-section">
    <h3>AI HEALTH</h3>

    <table class="v40-table">
     <tr>
      <th>Metric</th>
      <th>Value</th>
     </tr>
     <tr>
      <td>Total calls</td>
      <td>${fmt(ai.total_calls)}</td>
     </tr>
     <tr>
      <td>Failed</td>
      <td>${fmt(ai.failed)}</td>
     </tr>
     <tr>
      <td>Fallbacks</td>
      <td>${fmt(ai.fallbacks)}</td>
     </tr>
     <tr>
      <td>Failure rate</td>
      <td>${pct(ai.failure_rate)}</td>
     </tr>
     <tr>
      <td>Fallback rate</td>
      <td>${pct(ai.fallback_rate)}</td>
     </tr>
    </table>
   </div>
  `;

  html+=`
   <div class="v40-section">
    <h3>WATCHDOG</h3>
  `;

  const alerts=watchdog.alerts || [];

  if(!alerts.length){

   html+=`
    <div class="v40-alert healthy">
     ✓ No active anomalies detected
    </div>
   `;

  }else{

   for(const alert of alerts){

    html+=`
     <div class="v40-alert ${esc(alert.severity)}">
      <strong>${esc(alert.title)}</strong><br>
      ${esc(alert.recommendation || '')}
      ${
       alert.value !== undefined
       ?'<br>Value: '+esc(alert.value)
       :''
      }
     </div>
    `;
   }
  }

  html+=`</div>`;

  html+=`
   <div class="v40-section">
    <h3>AI DECISION ENGINE</h3>

    <div class="v40-decision">
     <div class="v40-action">
      ${esc(decision.action || 'NO_CHANGE')}
     </div>

     <div>
      Confidence:
      <strong>${esc(decision.confidence || 0)}%</strong>
     </div>

     <div style="margin-top:6px;color:#929aaa">
      ${esc(decision.reason || '')}
     </div>

     ${
      decision.target
      ?'<div style="margin-top:8px">Target: <strong>'+
       esc(decision.target)+'</strong></div>'
      :''
     }

     ${
      decision.hypothesis
      ?'<div style="margin-top:8px">'+
       esc(decision.hypothesis)+'</div>'
      :''
     }
    </div>
   </div>
  `;

  html+=`
   <div class="v40-section">
    <h3>EXPERIMENT CENTER</h3>
  `;

  if(!experiments.length){

   html+=`
    <div style="color:#858fa2">
     No experiments found.
    </div>
   `;

  }else{

   html+=`
    <table class="v40-table">
     <tr>
      <th>Experiment</th>
      <th>Status</th>
      <th>Traffic</th>
      <th>Assigned</th>
     </tr>
   `;

   for(const ex of experiments){

    html+=`
     <tr>
      <td>${esc(ex.name)}</td>
      <td class="${ex.enabled?'v40-good':''}">
       ${ex.enabled?'RUNNING':'STOPPED'}
      </td>
      <td>${esc(ex.traffic_percent)}%</td>
      <td>${fmt(ex.total_assigned)}</td>
     </tr>
    `;
   }

   html+=`</table>`;
  }

  html+=`</div>`;

  html+=`
   <div style="
    color:#656d7d;
    font-size:10px;
    text-align:right;
    margin-top:10px;
   ">
    VALERIA ${esc(data.version || '4.0.0')}
    · read-only intelligence
    · auto refresh 10s
   </div>
  `;

  box.innerHTML=html;

 }catch(error){

  console.error(
   'VALERIA 4.0 intelligence:',
   error
  );

  box.innerHTML=`
   <div class="v40-alert critical">
    <strong>INTELLIGENCE REQUEST FAILED</strong><br>
    ${esc(error.message)}
    <br><br>
    <button
     onclick="v40Load()"
     style="
      background:#202531;
      color:#fff;
      border:0;
      padding:8px 12px;
      border-radius:8px;
      cursor:pointer;
     "
    >Retry</button>
   </div>
  `;
 }
}

window.v40Load=v40Load;

window.v40Close=function(){
 const panel=document.getElementById('valeria40-panel');
 if(panel){
  panel.classList.remove('open');
 }
 if(v40Timer){
  clearInterval(v40Timer);
  v40Timer=null;
 }
};

function v40Open(){

 const panel=document.getElementById('valeria40-panel');

 if(!panel)return;

 panel.classList.add('open');

 v40Load();

 if(v40Timer){
  clearInterval(v40Timer);
 }

 v40Timer=setInterval(
  v40Load,
  10000
 );
}

document.addEventListener(
 'DOMContentLoaded',
 function(){

  const button=
   document.getElementById('valeria40-toggle');

  if(button){
   button.addEventListener(
    'click',
    v40Open
   );
  }

 }
);

})();

async function loadA3Snapshot(){
    try{
        const token = localStorage.getItem('admin_token') || '';
           const r = await fetch('/api/analytics/unit-economics',{
               headers:{'X-Admin-Token': token}
           });
        if(!r.ok) return;

        const data = await r.json();
        if(!data.ok) return;

        const x = data.summary || {};

        document.getElementById('a3Revenue').textContent =
            '$' + Number(x.revenue_usd || 0).toFixed(2);

        document.getElementById('a3Profit').textContent =
            '$' + Number(x.net_profit_usd || 0).toFixed(2);

        document.getElementById('a3AICost').textContent =
            '$' + Number(x.ai_cost_usd || 0).toFixed(4);

        document.getElementById('a3Burn').textContent =
            '$' + Number(x.total_cost_usd || 0).toFixed(2);

        document.getElementById('a3Clicks').textContent =
            Number(x.clicks || 0).toLocaleString();

        document.getElementById('a3Registrations').textContent =
            Number(x.registrations || 0).toLocaleString();

        document.getElementById('a3Conversions').textContent =
            Number(x.conversions || 0).toLocaleString();

        document.getElementById('a3RPC').textContent =
            '$' + Number(x.revenue_per_click_usd || 0).toFixed(4);

    }catch(e){
        console.error('A3 snapshot failed', e);
    }
}

function a3List(id, items){
    const el = document.getElementById(id);

    if(!el) return;

    if(!Array.isArray(items) || !items.length){
        el.innerHTML = '<div class="ares-ai-empty">Нет данных</div>';
        return;
    }

    el.innerHTML = items.map(x =>
        '<div class="ares-ai-item">' +
        String(x) +
        '</div>'
    ).join('');
}


let experimentsCache = [];
let selectedExperimentId = null;

function experimentStatusClass(status) {
  if (status === 'WINNER_PENDING_APPROVAL') return 'status-warning';
  if (status === 'LOSER_PENDING_APPROVAL') return 'status-danger';
  if (status === 'RUNNING') return 'status-success';
  return 'status-muted';
}

function experimentStatusLabel(status) {
  const map = {
    DRAFT: 'DRAFT',
    RUNNING: 'RUNNING',
    WINNER_PENDING_APPROVAL: 'WINNER PENDING',
    LOSER_PENDING_APPROVAL: 'LOSER PENDING'
  };
  return map[status] || status || 'UNKNOWN';
}

function experimentPct(value) {
  const n = Number(value);
  if (!Number.isFinite(n)) return '—';
  return (n * 100).toFixed(2) + '%';
}

function experimentNum(value) {
  const n = Number(value);
  if (!Number.isFinite(n)) return '—';
  return n.toLocaleString();
}

function experimentPValue(value) {
  const n = Number(value);
  if (!Number.isFinite(n)) return '—';
  if (n < 0.0001) return '<0.0001';
  return n.toFixed(4);
}

function experimentLift(value) {
  const n = Number(value);
  if (!Number.isFinite(n)) return '—';
  return (n >= 0 ? '+' : '') + n.toFixed(2) + '%';
}

function experimentCi(value) {
  if (!Array.isArray(value) || value.length !== 2) return '—';
  const a = Number(value[0]);
  const b = Number(value[1]);
  if (!Number.isFinite(a) || !Number.isFinite(b)) return '—';
  return (a * 100).toFixed(2) + '% – ' + (b * 100).toFixed(2) + '%';
}

function experimentDecisionLabel(decision) {
  const map = {
    ROLLOUT: 'ROLLOUT',
    ROLLBACK: 'ROLLBACK',
    CONTINUE: 'CONTINUE',
    CREATE_EXPERIMENT: 'CREATE',
    STOP_EXPERIMENT: 'STOP',
    NO_CHANGE: 'NO CHANGE'
  };
  return map[decision] || decision || '—';
}

function renderExperimentTable(items) {
  const tbody = document.getElementById('experimentsTable');
  if (!tbody) return;

  if (!items.length) {
    tbody.innerHTML = `
      <tr>
        <td colspan="10">
          <div class="empty">No experiments configured.</div>
        </td>
      </tr>
    `;
    return;
  }

  tbody.innerHTML = items.map(exp => {
    const d = exp.decision || {};
    const stats = exp.variants || {};
    const control = stats.control || {};
    const test = stats.test || {};

    const controlRate = Number.isFinite(Number(control.rate))
      ? Number(control.rate)
      : Number(control.conversions || 0) / Math.max(Number(control.sample || 0), 1);

    const testRate = Number.isFinite(Number(test.rate))
      ? Number(test.rate)
      : Number(test.conversions || 0) / Math.max(Number(test.sample || 0), 1);

    const status = exp.status || 'DRAFT';

    return `
      <tr onclick="selectExperiment(${exp.id})" style="cursor:pointer;">
        <td>
          <div style="font-weight:700;">${escapeHtml(exp.name || ('Experiment #' + exp.id))}</div>
          <div class="muted">#${exp.id}</div>
        </td>
        <td>
          <span class="badge ${experimentStatusClass(status)}">
            ${experimentStatusLabel(status)}
          </span>
        </td>
        <td>${Number(exp.traffic_percent || 0)}%</td>
        <td>${experimentNum(control.sample)}</td>
        <td>${experimentNum(test.sample)}</td>
        <td>${experimentPct(controlRate)}</td>
        <td>${experimentPct(testRate)}</td>
        <td>${experimentLift(d.relative_lift_percent)}</td>
        <td>${experimentPValue(d.p_value)}</td>
        <td>
          <span class="badge">${experimentDecisionLabel(d.action)}</span>
        </td>
      </tr>
    `;
  }).join('');
}

function renderExperimentDetail(payload) {
  const box = document.getElementById('experimentDetail');
  if (!box) return;

  if (!payload || !payload.ok) {
    box.innerHTML = `
      <div class="card">
        <div class="empty">Failed to load experiment analysis.</div>
      </div>
    `;
    return;
  }

  const exp = payload.experiment || {};
  const stats = payload.variants || {};
  const d = payload.decision || {};

  const control = stats.control || {};
  const test = stats.test || {};

  const controlRate = Number.isFinite(Number(control.rate))
    ? Number(control.rate)
    : Number(control.conversions || 0) / Math.max(Number(control.sample || 0), 1);

  const testRate = Number.isFinite(Number(test.rate))
    ? Number(test.rate)
    : Number(test.conversions || 0) / Math.max(Number(test.sample || 0), 1);

  const pending =
    d.action === 'ROLLOUT' ||
    d.action === 'ROLLBACK';

  box.innerHTML = `
    <div class="card">
      <div style="display:flex;justify-content:space-between;align-items:flex-start;gap:16px;">
        <div>
          <h3 style="margin:0;">${escapeHtml(exp.name || ('Experiment #' + exp.id))}</h3>
          <div class="muted" style="margin-top:5px;">
            ${escapeHtml(exp.control_version || 'control')}
            vs
            ${escapeHtml(exp.test_version || 'test')}
          </div>
        </div>

        <span class="badge ${experimentStatusClass(exp.status)}">
          ${experimentStatusLabel(exp.status)}
        </span>
      </div>

      <div class="grid grid-4" style="margin-top:18px;">
        <div>
          <div class="muted">Control sample</div>
          <div class="kpi">${experimentNum(control.sample)}</div>
        </div>
        <div>
          <div class="muted">Test sample</div>
          <div class="kpi">${experimentNum(test.sample)}</div>
        </div>
        <div>
          <div class="muted">Control CR</div>
          <div class="kpi">${experimentPct(controlRate)}</div>
        </div>
        <div>
          <div class="muted">Test CR</div>
          <div class="kpi">${experimentPct(testRate)}</div>
        </div>
      </div>

      <div class="grid grid-4" style="margin-top:18px;">
        <div>
          <div class="muted">Absolute lift</div>
          <div class="kpi">${Number.isFinite(Number(d.absolute_lift)) ? (Number(d.absolute_lift) * 100).toFixed(2) + ' pp' : '—'}</div>
        </div>
        <div>
          <div class="muted">Relative lift</div>
          <div class="kpi">${experimentLift(d.relative_lift_percent)}</div>
        </div>
        <div>
          <div class="muted">p-value</div>
          <div class="kpi">${experimentPValue(d.p_value)}</div>
        </div>
        <div>
          <div class="muted">z-score</div>
          <div class="kpi">${Number.isFinite(Number(d.z_score)) ? Number(d.z_score).toFixed(3) : '—'}</div>
        </div>
      </div>

      <div style="margin-top:22px;">
        <div style="font-weight:700;margin-bottom:10px;">Statistical evidence</div>
        <div class="muted">
          Control CI: ${experimentCi(d.control_ci)}
        </div>
        <div class="muted" style="margin-top:5px;">
          Test CI: ${experimentCi(d.test_ci)}
        </div>
        <div class="muted" style="margin-top:5px;">
          Minimum sample: ${experimentNum(d.minimum_sample)}
        </div>
        <div class="muted" style="margin-top:5px;">
          Significance: ${d.significant ? 'YES' : 'NO'}
          · Alpha: ${Number.isFinite(Number(d.alpha)) ? Number(d.alpha).toFixed(2) : '—'}
        </div>
      </div>

      <div style="margin-top:22px;padding:16px;border-radius:12px;background:var(--panel);">
        <div style="font-weight:700;">Decision: ${experimentDecisionLabel(d.action)}</div>
        <div class="muted" style="margin-top:6px;">
          ${escapeHtml(d.reason || 'No additional decision reasoning available.')}
        </div>
      </div>

      ${pending ? `
        <div style="margin-top:18px;padding:16px;border:1px solid var(--border);border-radius:12px;">
          <div style="font-weight:700;">
            Manual approval required
          </div>
          <div class="muted" style="margin-top:6px;">
            Production rollout/rollback is intentionally not automated.
            Approval controls will remain disabled until real variant routing
            is connected to the production flow.
          </div>
          <button class="btn" disabled style="margin-top:12px;">
            ${d.action === 'ROLLOUT' ? 'APPROVE ROLLOUT' : 'APPROVE ROLLBACK'}
          </button>
        </div>
      ` : ''}
    </div>
  `;
}

async function loadExperiments(force = false) {
  try {
    const token = localStorage.getItem('admin_token') || '';

    const response = await fetch('/api/experiments', {
      headers: {
        'X-Admin-Token': token
      }
    });

    const data = await response.json();

    if (!data.ok) {
      throw new Error(data.error || 'experiments_failed');
    }

    experimentsCache = data.experiments || [];

    const total = experimentsCache.length;
    const running = experimentsCache.filter(
      x => x.status === 'RUNNING'
    ).length;

    const pending = experimentsCache.filter(
      x =>
        x.status === 'WINNER_PENDING_APPROVAL' ||
        x.status === 'LOSER_PENDING_APPROVAL'
    ).length;

    const traffic = experimentsCache
      .filter(x => x.status === 'RUNNING')
      .reduce((sum, x) => sum + Number(x.traffic_percent || 0), 0);

    const totalEl = document.getElementById('expTotal');
    const runningEl = document.getElementById('expRunning');
    const pendingEl = document.getElementById('expPending');
    const trafficEl = document.getElementById('expTraffic');

    if (totalEl) totalEl.textContent = total;
    if (runningEl) runningEl.textContent = running;
    if (pendingEl) pendingEl.textContent = pending;
    if (trafficEl) trafficEl.textContent = traffic + '%';

    renderExperimentTable(experimentsCache);

    if (experimentsCache.length) {
      const current =
        selectedExperimentId &&
        experimentsCache.find(x => x.id === selectedExperimentId);

      await selectExperiment(
        current ? current.id : experimentsCache[0].id,
        true
      );
    } else {
      const box = document.getElementById('experimentDetail');
      if (box) {
        box.innerHTML = `
          <div class="card">
            <div class="empty">
              No experiments configured yet.
            </div>
          </div>
        `;
      }
    }
  } catch (err) {
    console.error('loadExperiments failed', err);

    const tbody = document.getElementById('experimentsTable');
    if (tbody) {
      tbody.innerHTML = `
        <tr>
          <td colspan="10">
            <div class="empty">
              Failed to load experiments.
            </div>
          </td>
        </tr>
      `;
    }
  }
}

async function selectExperiment(id, silent = false) {
  selectedExperimentId = id;

  try {
    const token = localStorage.getItem('admin_token') || '';

    const response = await fetch(
      '/api/experiments/' + encodeURIComponent(id) + '/analysis',
      {
        headers: {
          'X-Admin-Token': token
        }
      }
    );

    const data = await response.json();

    if (!data.ok) {
      throw new Error(data.error || 'experiment_analysis_failed');
    }

    renderExperimentDetail(data);
  } catch (err) {
    console.error('selectExperiment failed', err);

    const box = document.getElementById('experimentDetail');
    if (box) {
      box.innerHTML = `
        <div class="card">
          <div class="empty">
            Failed to load experiment analysis.
          </div>
        </div>
      `;
    }
  }
}

async function runA3Analysis(){
    const btn = document.getElementById('aresA3Run');
    const status = document.getElementById('aresA3Status');

    btn.classList.add('loading');
    btn.textContent = 'ANALYZING…';
    status.textContent = 'Claude Opus 5 анализирует бизнес…';

    try{
        const token = localStorage.getItem('admin_token') || '';
        const r = await fetch('/api/ai/budget-recommend',{
            method:'POST',
            headers:{
                'Content-Type':'application/json',
                'X-Admin-Token': token
            },
            body:JSON.stringify({
                question:'Куда сейчас разумнее направлять бюджет? Проанализируй весь бизнес, трафик, воронку, экономику, динамику, риски и возможности. Дай конкретную рекомендацию по распределению бюджета.'
            })
        });

        const result = await r.json();

        if(!result.ok){
            throw new Error(result.error || 'analysis_failed');
        }

        const a = result.analysis || {};
        const c = result.context || {};
        const f = c.funnel || {};
        const fin = c.financial || {};
        const traffic = c.traffic || {};

        document.getElementById('a3Revenue').textContent =
            '$' + Number(fin.revenue_usd || 0).toFixed(2);

        document.getElementById('a3Profit').textContent =
            '$' + Number(fin.net_before_other_costs_usd || 0).toFixed(2);

        document.getElementById('a3AICost').textContent =
            '$' + Number(fin.ai_cost_usd || 0).toFixed(4);

        document.getElementById('a3Burn').textContent =
            '$' + Number(fin.operating_cost_usd || 0).toFixed(2);

        document.getElementById('a3Clicks').textContent =
            Number(f.clicks || 0).toLocaleString();

        document.getElementById('a3Registrations').textContent =
            Number(f.registrations || 0).toLocaleString();

        document.getElementById('a3Conversions').textContent =
            Number(f.conversions || 0).toLocaleString();

        document.getElementById('a3RPC').textContent =
            '$' + Number(f.revenue_per_click_usd || 0).toFixed(4);

        document.getElementById('a3Health').textContent =
            a.business_health || a.executive_summary || 'Нет вывода.';

        document.getElementById('a3Recommendation').textContent =
            a.budget_recommendation || 'Нет рекомендации.';

        document.getElementById('a3Confidence').textContent =
            String(a.confidence ?? '—') + '%';

        a3List('a3Opportunities', a.opportunities);
        a3List('a3Risks', a.risks);
        a3List('a3Anomalies', a.anomalies);
        a3List('a3Experiments', a.experiments);
        a3List('a3Actions', a.next_actions);
        a3List('a3DataGaps', a.data_gaps);

        const trafficEl = document.getElementById('a3Traffic');
        const allocations = Array.isArray(a.traffic_allocation)
            ? a.traffic_allocation
            : [];

        if(!allocations.length){
            trafficEl.innerHTML =
                '<div class="ares-ai-empty">A3 не дал распределение. Возможно, данных недостаточно.</div>';
        }else{
            trafficEl.innerHTML = allocations.map(x =>
                '<div class="ares-ai-traffic-row">' +
                    '<div><strong>' + String(x.source || 'unknown') + '</strong></div>' +
                    '<div>' + Number(x.share_percent || 0) + '%</div>' +
                    '<div class="ares-ai-decision">' + String(x.decision || 'hold') + '</div>' +
                    '<div>' + String(x.confidence || 0) + '%</div>' +
                '</div>'
            ).join('');
        }

        status.textContent =
            'Анализ завершён · ' +
            Number(result.latency_ms || 0) +
            ' ms';

    }catch(e){
        console.error('A3 analysis failed', e);
        status.textContent = 'Ошибка анализа: ' + String(e.message || e);
    }finally{
        btn.classList.remove('loading');
        btn.textContent = 'RUN DEEP ANALYSIS';
    }
}

</script>
"""


# ------------------------------------------------------------------
# UI injection middleware
# ------------------------------------------------------------------

try:

    @app.middleware("http")
    async def valeria40_ui_middleware(request, call_next):

        response = await call_next(request)

        try:

            path = str(request.url.path)

            if (
                path in {"/app", "/"}
                and response.status_code == 200
                and HTMLResponse is not None
            ):

                content_type = ""

                for key, value in response.headers.items():

                    if key.lower() == "content-type":
                        content_type = value.lower()

                if "text/html" in content_type:

                    body = b""

                    async for chunk in response.body_iterator:
                        body += chunk

                    try:
                        html = body.decode("utf-8")
                    except Exception:
                        return response

                    if "valeria40-style" not in html:

                        html = html.replace(
                            "</body>",
                            VALERIA_40_UI +
                            "\n</body>"
                        )

                    headers = dict(response.headers)

                    headers.pop(
                        "content-length",
                        None
                    )

                    return HTMLResponse(
                        content=html,
                        status_code=response.status_code,
                        headers=headers,
                    )

        except Exception:

            logger.exception(
                "VALERIA 4.0 UI middleware failed"
            )

        return response

except Exception:

    logger.exception(
        "VALERIA 4.0 middleware registration failed"
    )

# ================= VALERIA 4.0 END =================


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host="0.0.0.0", port=8080)

async def health_check():
    try:
        async with engine.connect() as conn:
            await conn.execute(text("SELECT 1"))
        return {"status": "ok", "database": "postgresql"}
    except Exception as e:
        return {"status": "error", "detail": str(e)}

# === VALERIA_41_CONTROL_TOWER_START ===

import os
import time
import uuid
import traceback
from datetime import datetime, timezone

VALERIA_41_VERSION = "4.1.0"

def _v41_request_id():
    return uuid.uuid4().hex[:12]

async def _v41_ai_health():
    """
    Read-only AI health metrics.
    Never changes routing or customer state.
    """
    try:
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

            failed = total - successful

            fallbacks = (
                await db.scalar(
                    select(func.count(AICall.id))
                    .where(AICall.fallback == True)
                )
            ) or 0

            avg_latency = (
                await db.scalar(
                    select(func.avg(AICall.latency_ms))
                )
            )

            rows = (
                await db.execute(
                    select(
                        AICall.model,
                        func.count(AICall.id),
                    )
                    .group_by(AICall.model)
                    .order_by(func.count(AICall.id).desc())
                )
            ).all()

            recent_failures = (
                await db.scalar(
                    select(func.count(AICall.id))
                    .where(
                        AICall.success == False
                    )
                    .where(
                        AICall.id >= max(total - 20, 0)
                    )
                )
            ) or 0

        return {
            "total_calls": total,
            "successful": successful,
            "failed": failed,
            "fallbacks": fallbacks,
            "success_rate": round(
                successful / total * 100,
                2,
            ) if total else 100,
            "failure_rate": round(
                failed / total * 100,
                2,
            ) if total else 0,
            "fallback_rate": round(
                fallbacks / total * 100,
                2,
            ) if total else 0,
            "avg_latency_ms": round(
                float(avg_latency or 0),
                2,
            ),
            "recent_failures": recent_failures,
            "models": [
                {
                    "model": str(model or "unknown"),
                    "calls": count,
                }
                for model, count in rows
            ],
        }
    except Exception as exc:
        return {
            "status": "error",
            "error": str(exc)[:500],
        }

async def _v41_funnel():
    """
    Read-only funnel intelligence.
    """
    try:
        async with SessionLocal() as db:
            total = (
                await db.scalar(
                    select(func.count(User.id))
                )
            ) or 0

            rows = (
                await db.execute(
                    select(
                        User.stage,
                        func.count(User.id),
                    )
                    .group_by(User.stage)
                )
            ).all()

        counts = {
            str(stage or "unknown"): count
            for stage, count in rows
        }

        known_stages = [
            "new",
            "conversation",
            "qualified",
            "offer",
            "click",
            "registration",
            "deposit",
            "deposited",
            "converted",
            "lost",
            "reactivated",
        ]

        stages = []

        for stage in known_stages:
            count = counts.get(stage, 0)
            stages.append({
                "stage": stage,
                "count": count,
                "share": round(
                    count / total * 100,
                    2,
                ) if total else 0,
            })

        return {
            "total_users": total,
            "stages": stages,
            "unknown": counts.get("unknown", 0),
        }
    except Exception as exc:
        return {
            "status": "error",
            "error": str(exc)[:500],
        }

async def _v41_experiments():
    """
    Read-only experiment intelligence.
    """
    try:
        async with SessionLocal() as db:
            experiments = (
                await db.execute(
                    select(Experiment)
                    .order_by(Experiment.id.desc())
                )
            ).scalars().all()

            result = []

            for experiment in experiments:
                assignments = (
                    await db.execute(
                        select(
                            ExperimentAssignment.variant,
                            func.count(
                                ExperimentAssignment.id
                            ),
                        )
                        .where(
                            ExperimentAssignment.experiment_id
                            == experiment.id
                        )
                        .group_by(
                            ExperimentAssignment.variant
                        )
                    )
                ).all()

                split = {
                    str(variant): count
                    for variant, count in assignments
                }

                result.append({
                    "id": experiment.id,
                    "name": experiment.name,
                    "enabled": bool(experiment.enabled),
                    "traffic_percent": experiment.traffic_percent,
                    "control_version": experiment.control_version,
                    "test_version": experiment.test_version,
                    "assignments": split,
                })

        return {
            "count": len(result),
            "experiments": result,
        }
    except Exception as exc:
        return {
            "status": "error",
            "error": str(exc)[:500],
        }

def _v41_watchdog(ai, funnel, experiments):
    """
    Conservative watchdog.
    It only reports anomalies.
    It never changes experiments or customer state.
    """
    alerts = []

    if ai.get("failure_rate", 0) >= 20:
        alerts.append({
            "level": "critical",
            "code": "AI_FAILURE_RATE_HIGH",
            "message": "AI failure rate is above 20%.",
        })
    elif ai.get("failure_rate", 0) >= 10:
        alerts.append({
            "level": "warning",
            "code": "AI_FAILURE_RATE_ELEVATED",
            "message": "AI failure rate is above 10%.",
        })

    if ai.get("avg_latency_ms", 0) >= 15000:
        alerts.append({
            "level": "warning",
            "code": "AI_LATENCY_HIGH",
            "message": "Average AI latency exceeds 15 seconds.",
        })

    if funnel.get("total_users", 0) == 0:
        alerts.append({
            "level": "info",
            "code": "NO_USERS",
            "message": "No users are currently present.",
        })

    for experiment in experiments.get("experiments", []):
        if experiment.get("enabled"):
            assignments = experiment.get("assignments", {})
            if not assignments:
                alerts.append({
                    "level": "warning",
                    "code": "EMPTY_EXPERIMENT",
                    "message": f"Experiment {experiment.get('name')} is enabled but has no assignments.",
                })

    status = "healthy"
    if any(alert["level"] == "critical" for alert in alerts):
        status = "critical"
    elif any(alert["level"] == "warning" for alert in alerts):
        status = "warning"

    return {
        "status": status,
        "alerts": alerts,
        "generated_at": datetime.now(timezone.utc).isoformat(),
    }

async def _v41_tower_data():
    started = time.monotonic()

    ai = await _v41_ai_health()
    funnel = await _v41_funnel()
    experiments = await _v41_experiments()
    watchdog = _v41_watchdog(ai, funnel, experiments)

    elapsed = int((time.monotonic() - started) * 1000)

    return {
        "version": VALERIA_41_VERSION,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "latency_ms": elapsed,
        "system": {
            "pid": os.getpid(),
            "python": os.sys.version.split()[0],
            "cwd": os.getcwd(),
        },
        "ai": ai,
        "funnel": funnel,
        "experiments": experiments,
        "watchdog": watchdog,
    }

@app.get("/api/control/tower")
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

@app.get("/api/control/tower/watchdog")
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

@app.get("/api/control/tower/ai")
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

@app.get("/api/control/tower/funnel")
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

@app.get("/api/control/tower/experiments")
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

# === VALERIA_41_CONTROL_TOWER_END ===



# ============================================================
# UNIT ECONOMICS HELPER
# ============================================================

async def get_unit_economics(
    from_date: Optional[datetime] = None,
    to_date: Optional[datetime] = None,
):
    """
    Read-only Unit Economics aggregator.

    Uses existing tables without any modifications.
    Returns revenue, costs, conversions, and derived metrics.
    """

    if to_date is None:
        to_date = datetime.now()
    if from_date is None:
        from_date = to_date - timedelta(days=30)

    async with SessionLocal() as db:

        # 1. Revenue from AttributionClick (no created_at, use click_id or join with users)
        revenue_result = await db.execute(
            select(
                func.coalesce(func.sum(AttributionClick.revenue), 0),
                func.count(AttributionClick.id),
            )
        )
        total_revenue, total_clicks = revenue_result.one()

        total_revenue = float(total_revenue or 0)
        total_clicks = int(total_clicks or 0)

        # 2. Registrations (users created in period)
        users_result = await db.execute(
            select(func.count(User.id))
            .where(User.created_at >= from_date)
            .where(User.created_at <= to_date)
        )
        total_registrations = int(users_result.scalar() or 0)

        # 3. Conversions (users with deposited stage)
        conversions_result = await db.execute(
            select(func.count(User.id))
            .where(User.stage == "deposited")
        )
        total_conversions = int(conversions_result.scalar() or 0)

        # 4. AI costs from FinanceAIUsage
        ai_cost_result = await db.execute(
            select(func.coalesce(func.sum(FinanceAIUsage.cost), 0))
            .where(FinanceAIUsage.created_at >= from_date)
            .where(FinanceAIUsage.created_at <= to_date)
        )
        ai_cost = float(ai_cost_result.scalar() or 0)

        # 5. Operating expenses from FinanceExpense
        op_cost_result = await db.execute(
            select(func.coalesce(func.sum(FinanceExpense.amount), 0))
            .where(FinanceExpense.created_at >= from_date)
            .where(FinanceExpense.created_at <= to_date)
        )
        operating_cost = float(op_cost_result.scalar() or 0)

        # 6. Revenue by source (using attribution fields on User)
        source_result = await db.execute(
            select(
                User.attribution_source,
                func.coalesce(func.sum(AttributionClick.revenue), 0),
                func.count(AttributionClick.id),
            )
            .join(AttributionClick, AttributionClick.user_id == User.id)
            .group_by(User.attribution_source)
            .order_by(func.sum(AttributionClick.revenue).desc())
        )
        by_source = []
        for source, rev, clicks in source_result.all():
            by_source.append({
                "source": source or "unknown",
                "revenue": float(rev or 0),
                "clicks": int(clicks or 0),
            })

        # 7. Revenue by campaign
        campaign_result = await db.execute(
            select(
                User.attribution_campaign,
                func.coalesce(func.sum(AttributionClick.revenue), 0),
                func.count(AttributionClick.id),
            )
            .join(AttributionClick, AttributionClick.user_id == User.id)
            .group_by(User.attribution_campaign)
            .order_by(func.sum(AttributionClick.revenue).desc())
            .limit(20)
        )
        by_campaign = []
        for campaign, rev, clicks in campaign_result.all():
            by_campaign.append({
                "campaign": campaign or "unknown",
                "revenue": float(rev or 0),
                "clicks": int(clicks or 0),
            })

    # Derived metrics
    registration_rate = (
        round(total_registrations / total_clicks * 100, 2)
        if total_clicks else 0
    )
    conversion_rate = (
        round(total_conversions / total_registrations * 100, 2)
        if total_registrations else 0
    )
    revenue_per_click = (
        round(total_revenue / total_clicks, 4)
        if total_clicks else 0
    )
    revenue_per_registration = (
        round(total_revenue / total_registrations, 2)
        if total_registrations else 0
    )
    revenue_per_conversion = (
        round(total_revenue / total_conversions, 2)
        if total_conversions else 0
    )

    total_cost = round(ai_cost + operating_cost, 2)
    net_profit = round(total_revenue - total_cost, 2)

    return {
        "ok": True,
        "period": {
            "from": from_date.isoformat(),
            "to": to_date.isoformat(),
        },
        "summary": {
            "revenue_usd": round(total_revenue, 2),
            "ai_cost_usd": round(ai_cost, 2),
            "operating_cost_usd": round(operating_cost, 2),
            "total_cost_usd": total_cost,
            "net_profit_usd": net_profit,
            "clicks": total_clicks,
            "registrations": total_registrations,
            "conversions": total_conversions,
            "registration_rate": registration_rate,
            "conversion_rate": conversion_rate,
            "revenue_per_click_usd": revenue_per_click,
            "revenue_per_registration_usd": revenue_per_registration,
            "revenue_per_conversion_usd": revenue_per_conversion,
        },
        "by_source": by_source,
        "by_campaign": by_campaign,
    }



@app.get("/api/analytics/unit-economics")
async def api_unit_economics(
    from_date: Optional[str] = None,
    to_date: Optional[str] = None,
    _=Depends(require_admin),
):
    """
    Read-only Unit Economics endpoint.

    Returns revenue, costs, conversions, and derived metrics.
    No changes to the database.
    """

    parsed_from = None
    parsed_to = None

    if from_date:
        try:
            parsed_from = datetime.fromisoformat(from_date)
        except ValueError:
            raise HTTPException(400, "invalid_from_date")
    
    if to_date:
        try:
            parsed_to = datetime.fromisoformat(to_date)
        except ValueError:
            raise HTTPException(400, "invalid_to_date")

    try:
        return await get_unit_economics(
            from_date=parsed_from,
            to_date=parsed_to,
        )
    except Exception as e:
        logger.exception("Unit Economics failed")
        return {
            "ok": False,
            "error": "unit_economics_failed",
            "message": str(e),
        }



@app.post("/api/ai/budget-recommend")
async def api_budget_recommend(
    request: Request,
    _=Depends(require_admin),
):
    """
    A3 Business Analyst endpoint.
    Read-only strategic analysis of the whole business.
    """
    try:
        body = await request.json()
    except Exception:
        body = {}

    question = body.get(
        "question",
        "Куда сейчас разумнее направлять бюджет и почему?"
    )

    try:
        return await analyst_business_generate(
            question=question,
        )
    except Exception as e:
        logger.exception("A3 Business analysis failed")
        return {
            "ok": False,
            "error": "business_analyst_failed",
            "message": str(e),
        }
