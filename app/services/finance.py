from app.models import Base, User, Dialog, AICall, PostbackEvent, Experiment, ExperimentAssignment, AttributionClick, BotState, AdminSession, AuditLog, ProcessedUpdate, ProcessedMessage, FinanceExpense, FinanceRevenue, FinanceSubscription, FinanceBudget, FinanceAIUsage, FinanceEvent
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

async def get_expenses(db: AsyncSession, limit: int = 50):
    result = await db.execute(
        select(FinanceExpense)
        .order_by(FinanceExpense.id.desc())
        .limit(limit)
    )
    return result.scalars().all()

async def get_revenue(db: AsyncSession, limit: int = 50):
    result = await db.execute(
        select(FinanceRevenue)
        .order_by(FinanceRevenue.id.desc())
        .limit(limit)
    )
    return result.scalars().all()
