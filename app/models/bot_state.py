# ARES BotState model
from .base import Base, Mapped, mapped_column, String, Text

class BotState(Base):
    __tablename__ = "bot_state"
    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    value: Mapped[str] = mapped_column(Text, default="")
