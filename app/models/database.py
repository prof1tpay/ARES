from sqlalchemy import (
    BigInteger,
    Boolean,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    JSON,
    Numeric,
    String,
    Text,
    Time,
    UniqueConstraint,
    Index,
    Enum,
    LargeBinary,
    func,
    select,
    text,
)
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship
from sqlalchemy.pool import NullPool
from typing import Optional, List, Dict, Any
from datetime import datetime, timezone, timedelta, date, time

"""
ARES Database Models

Автоматически извлечённый слой моделей из production main.py.

ВАЖНО:
Этот файл является частью постепенной миграции.
Production main.py пока остаётся source of truth.
"""

class Base(DeclarativeBase):
    pass

class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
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
async def init_db():
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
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
            "max_tokens": 800,
        }

        started_at = time.monotonic()

        async with self._request_sem:
            for attempt in range(LLM_RETRIES):
                try:
                    session = await self._get_session()

                    async with session.post(
                        f"{LLM_BASE.rstrip('/')}/chat/completions",
                        headers={
                            "Authorization": f"Bearer {LLM_KEY}",
                            "Content-Type": "application/json",
                            "HTTP-Referer": "http://localhost",
                            "X-Title": "Valeria Bot",
                        },
                        json=payload,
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

                        if len(content) > 4000:
                            content = content[:4000].rstrip()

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
ANALYST_MAX_OUTPUT = 5000


async def analyst_generate(
    user_id: int,
    question: str = "",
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
Ты — внутренний аналитик операционной системы Valeria.

Ты НЕ общаешься с клиентом и НЕ должен генерировать сообщение клиенту.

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

    result = result[:ANALYST_MAX_OUTPUT]

    return {
        "ok": True,
        "user_id": user_id,
        "model": LLM_MODEL_ANALYST,
        "latency_ms": latency,
        "analysis": result,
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
ANALYST_MAX_OUTPUT = 5000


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
):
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
                )
            )

            await db.commit()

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
):
    """
    Основной AI pipeline.

    Primary -> Casual fallback.

    Возвращает:
        reply, used_model, used_fallback
    """

    # Analyst is read-only and must never answer a customer.
    if regime == MODE_ANALYST:
        regime = MODE_CASUAL
        system, model = get_ai_config(regime)

    # Analyst is read-only and must never answer a customer.
    if regime == MODE_ANALYST:
        regime = MODE_CASUAL
        system, model = get_ai_config(regime)

    # Analyst is read-only and must never answer a customer.
    if regime == MODE_ANALYST:
        regime = MODE_CASUAL
        system, model = get_ai_config(regime)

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
        await record_ai_call(
            user_id=user_id,
            regime=regime,
            model=model,
            success=True,
            fallback=False,
            latency_ms=latency,
            input_messages=len(history),
            output_chars=len(reply),
        )

        return reply, model, False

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
        user = User(id=user_id, username=username, first_name=first_name)
        db.add(user)
        try:
            await db.flush()
        except IntegrityError:
            await db.rollback()
            user = await db.get(User, user_id)
    return user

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
            # AI GENERATION
            # ========================================================

            reply, used_model, used_fallback = await generate_ai_reply(
                user_id=chat_id,
                history=history,
                regime=regime,
                system=system,
                model=model,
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
            "Return operational experiment decisions only."
        ),
        model=LLM_MODEL_ANALYST,
    )
    
    if not result:
        return {"ok": False, "error": "analyst_failed"}
    
    try:
        parsed = json.loads(result)
    except json.JSONDecodeError:
        return {"ok": False, "error": "analyst_invalid_json", "raw": result[:5000]}
    
    validation = validate_analyst_decision(parsed)
    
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
    assignments = (
        await db.execute(
            select(
                ExperimentAssignment.variant,
                func.count(ExperimentAssignment.id),
            )
            .where(ExperimentAssignment.experiment_id == experiment_id)
            .group_by(ExperimentAssignment.variant)
        )
    ).all()
    
    variants = {}
    for variant, count in assignments:
        variants[str(variant)] = {
            "assigned": int(count or 0),
            "converted": 0,
            "conversion_rate": 0,
        }
    
    # User conversion is based on current funnel state.
    rows = (
        await db.execute(
            select(
                ExperimentAssignment.variant,
                User.stage,
            )
            .join(User, User.id == ExperimentAssignment.user_id)
            .where(ExperimentAssignment.experiment_id == experiment_id)
        )
    ).all()
    
    for variant, stage in rows:
        variant = str(variant)
        if variant not in variants:
            variants[variant] = {"assigned": 0, "converted": 0, "conversion_rate": 0}
        if stage in {"converted", "deposited"}:
            variants[variant]["converted"] += 1
    
    for data in variants.values():
        assigned = data["assigned"]
        converted = data["converted"]
        data["conversion_rate"] = round(converted / assigned * 100, 2) if assigned else 0
    
    return variants

def experiment_decision(variants, minimum_sample=30):
    control = variants.get("control")
    test = variants.get("test")
    
    if not control or not test:
        return {"action": "CONTINUE_EXPERIMENT", "reason": "missing_variants", "confidence": 0}
    
    control_n = control["assigned"]
    test_n = test["assigned"]
    
    if control_n < minimum_sample or test_n < minimum_sample:
        return {"action": "CONTINUE_EXPERIMENT", "reason": "minimum_sample_not_reached", "confidence": 0}
    
    control_rate = control["conversion_rate"]
    test_rate = test["conversion_rate"]
    
    if control_rate == 0 and test_rate == 0:
        return {"action": "CONTINUE_EXPERIMENT", "reason": "no_conversions_yet", "confidence": 0}
    
    if test_rate > control_rate:
        lift = ((test_rate - control_rate) / control_rate * 100) if control_rate else 100
        if lift >= 20:
            return {
                "action": "ROLLOUT",
                "reason": "test_outperforms_control",
                "confidence": min(95, 60 + lift),
                "lift_percent": round(lift, 2),
            }
    
    if test_rate < control_rate:
        loss = ((control_rate - test_rate) / control_rate * 100) if control_rate else 0
        if loss >= 20:
            return {
                "action": "ROLLBACK",
                "reason": "test_underperforms_control",
                "confidence": min(95, 60 + loss),
                "loss_percent": round(loss, 2),
            }
    
    return {
        "action": "CONTINUE_EXPERIMENT",
        "reason": "result_not_decisive",
        "confidence": 50,
        "control_rate": control_rate,
        "test_rate": test_rate,
    }

async def experiment_snapshot(db):
    experiments = (
        await db.execute(select(Experiment).order_by(Experiment.id.desc()))
    ).scalars().all()
    
    result = []
    for experiment in experiments:
        stats = await get_experiment_stats(db, experiment.id)
        decision = experiment_decision(stats)
        result.append({
            "id": experiment.id,
            "name": experiment.name,
            "enabled": bool(experiment.enabled),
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


# ============================================================
# ARES FINANCE TABLE INITIALIZATION
# ============================================================

def init_ares_finance_tables():
    """
    Creates only missing finance tables.
    Existing database tables are untouched.
    """
    try:
        Base.metadata.create_all(bind=engine)
        logger.info("ARES FINANCE: tables ready")
    except Exception:
        logger.exception("ARES FINANCE: table initialization failed")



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
