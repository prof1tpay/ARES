from app.models import Base, User, Dialog, AICall, PostbackEvent, Experiment, ExperimentAssignment, AttributionClick, BotState, AdminSession, AuditLog, ProcessedUpdate, ProcessedMessage, FinanceExpense, FinanceRevenue, FinanceSubscription, FinanceBudget, FinanceAIUsage, FinanceEvent
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

async def get_postbacks(db: AsyncSession, limit: int = 50):
    result = await db.execute(
        select(PostbackEvent)
        .order_by(PostbackEvent.id.desc())
        .limit(limit)
    )
    return result.scalars().all()

async def create_postback(db: AsyncSession, user_id: int, event: str, event_id: str, amount: float = None):
    postback = PostbackEvent(
        user_id=user_id,
        event=event,
        event_id=event_id,
        amount=amount,
    )
    db.add(postback)
    await db.commit()
