"""
ARES Idempotency Layer.

Duplicate update/message protection.
Isolated extraction only.
"""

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
