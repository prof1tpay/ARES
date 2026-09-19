# ARES AttributionClick model
from .base import Base, Mapped, mapped_column, BigInteger, Integer, String, DateTime, Float, func, Optional, datetime

class AttributionClick(Base):
    __tablename__ = "attribution_clicks"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    click_id: Mapped[str] = mapped_column(String(128), unique=True, index=True)
    source: Mapped[Optional[str]] = mapped_column(String(128), nullable=True, index=True)
    campaign: Mapped[Optional[str]] = mapped_column(String(128), nullable=True, index=True)
    placement: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    creative: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    user_id: Mapped[Optional[int]] = mapped_column(BigInteger, nullable=True, index=True)
    clicked_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    registered_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    converted_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    revenue: Mapped[float] = mapped_column(Float, default=0)
