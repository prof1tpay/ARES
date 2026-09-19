from app.models import Base, User, Dialog, AICall, PostbackEvent, Experiment, ExperimentAssignment, AttributionClick, BotState, AdminSession, AuditLog, ProcessedUpdate, ProcessedMessage, FinanceExpense, FinanceRevenue, FinanceSubscription, FinanceBudget, FinanceAIUsage, FinanceEvent
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

async def get_attribution_clicks(db: AsyncSession, user_id: int):
    result = await db.execute(
        select(AttributionClick)
        .where(AttributionClick.user_id == user_id)
        .order_by(AttributionClick.id.desc())
    )
    return result.scalars().all()

async def record_click(db: AsyncSession, click_id: str, source: str, campaign: str):
    click = AttributionClick(
        click_id=click_id,
        source=source,
        campaign=campaign,
    )
    db.add(click)
    await db.commit()
