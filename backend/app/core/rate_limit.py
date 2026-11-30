"""持久化频率限制。超限时不记入本次，避免锁定窗口被重试不断推后。"""

from __future__ import annotations

from datetime import timedelta

from fastapi import HTTPException

from app.models.database import create_session
from app.models.user import utcnow

_COUNT = "SELECT COUNT(*) FROM rate_hits WHERE bucket = ? AND created_at >= ?"
_INSERT = "INSERT INTO rate_hits (bucket, created_at) VALUES (?, ?)"
_PURGE = "DELETE FROM rate_hits WHERE created_at < ?"


def _sql_dt(value) -> str:
    """与 SQLAlchemy 写入 SQLite DateTime 的文本格式一致，便于比较。"""
    return value.strftime("%Y-%m-%d %H:%M:%S.%f")


def enforce(bucket: str, limit: int, window_seconds: int, detail: str) -> None:
    now = utcnow()
    cutoff = now - timedelta(seconds=window_seconds)
    key = (bucket or "")[:128]
    db = create_session()
    try:
        conn = db.connection()
        count = conn.exec_driver_sql(_COUNT, (key, _sql_dt(cutoff))).scalar() or 0
        if int(count) >= limit:
            raise HTTPException(status_code=429, detail=detail)
        conn.exec_driver_sql(_INSERT, (key, _sql_dt(now)))
        if int(count) == 0:
            conn.exec_driver_sql(_PURGE, (_sql_dt(now - timedelta(days=2)),))
        db.commit()
    finally:
        db.close()
