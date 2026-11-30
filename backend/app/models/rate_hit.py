"""频率限制命中记录。持久化，进程重启后仍然有效。"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import DateTime, Integer, String

from sqlalchemy.orm import Mapped, mapped_column

from app.models.database import Base
from app.models.user import utcnow


class RateHit(Base):

    __tablename__ = "rate_hits"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)

    bucket: Mapped[str] = mapped_column(String(128), index=True)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
