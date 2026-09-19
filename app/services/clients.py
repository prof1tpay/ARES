from app.models import Base, User, Dialog, AICall, PostbackEvent, Experiment, ExperimentAssignment, AttributionClick, BotState, AdminSession, AuditLog, ProcessedUpdate, ProcessedMessage, FinanceExpense, FinanceRevenue, FinanceSubscription, FinanceBudget, FinanceAIUsage, FinanceEvent
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from typing import Optional

async def get_or_create_user(db: AsyncSession, user_id: int, username: Optional[str] = None, first_name: Optional[str] = None) -> User:
    user = await db.get(User, user_id)
    if not user:
        user = User(id=user_id, username=username, first_name=first_name)
        db.add(user)
        await db.flush()
    return user

async def get_user(db: AsyncSession, user_id: int) -> Optional[User]:
    return await db.get(User, user_id)

async def update_user_stage(db: AsyncSession, user_id: int, stage: str) -> Optional[User]:
    user = await db.get(User, user_id)
    if user:
        user.stage = stage
        await db.commit()
    return user
