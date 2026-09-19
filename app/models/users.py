# ARES User model
from .base import Base, Mapped, mapped_column, BigInteger, String, Boolean, DateTime, Integer, func, Optional, datetime

class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    username: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    first_name: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    last_name: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    regime: Mapped[str] = mapped_column(String(16), default="casual")
    stage: Mapped[str] = mapped_column(String(32), default="new")
    blocked: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    last_message_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    manual_mode: Mapped[bool] = mapped_column(Boolean, default=False)
    tags: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    priority: Mapped[int] = mapped_column(Integer, default=0)
    last_event_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    last_bot_message_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    attribution_click_id: Mapped[Optional[str]] = mapped_column(String(128), nullable=True, index=True)
    attribution_source: Mapped[Optional[str]] = mapped_column(String(128), nullable=True, index=True)
    attribution_campaign: Mapped[Optional[str]] = mapped_column(String(128), nullable=True, index=True)
    attribution_placement: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    attribution_creative: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
