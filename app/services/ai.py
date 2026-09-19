from app.models import Base, User, Dialog, AICall, PostbackEvent, Experiment, ExperimentAssignment, AttributionClick, BotState, AdminSession, AuditLog, ProcessedUpdate, ProcessedMessage, FinanceExpense, FinanceRevenue, FinanceSubscription, FinanceBudget, FinanceAIUsage, FinanceEvent
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

async def get_ai_calls(db: AsyncSession, user_id: int, limit: int = 50):
    result = await db.execute(
        select(AICall)
        .where(AICall.user_id == user_id)
        .order_by(AICall.id.desc())
        .limit(limit)
    )
    return result.scalars().all()

async def record_ai_call(db: AsyncSession, user_id: int, model: str, success: bool, latency_ms: int):
    call = AICall(
        user_id=user_id,
        model=model,
        success=success,
        latency_ms=latency_ms,
    )
    db.add(call)
    await db.commit()
