from app.models import Base, User, Dialog, AICall, PostbackEvent, Experiment, ExperimentAssignment, AttributionClick, BotState, AdminSession, AuditLog, ProcessedUpdate, ProcessedMessage, FinanceExpense, FinanceRevenue, FinanceSubscription, FinanceBudget, FinanceAIUsage, FinanceEvent
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

async def get_experiments(db: AsyncSession):
    result = await db.execute(
        select(Experiment)
        .order_by(Experiment.id.desc())
    )
    return result.scalars().all()

async def get_experiment_assignments(db: AsyncSession, experiment_id: int):
    result = await db.execute(
        select(ExperimentAssignment)
        .where(ExperimentAssignment.experiment_id == experiment_id)
    )
    return result.scalars().all()
