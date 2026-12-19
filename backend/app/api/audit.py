"""操作审计 API（仅管理员）：编辑/指派/挂起/合并/自动派单的明细。"""

from __future__ import annotations

from datetime import datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query

from sqlalchemy.orm import Session

from app.core.deps import require_admin

from app.models.database import get_db

from app.models.user import User

from app.services import audit_service

router = APIRouter()

def _range(start: str | None, end: str | None) -> tuple[datetime, datetime]:

    try:

        s = datetime.strptime(start, "%Y-%m-%d") if start else datetime.utcnow() - timedelta(days=30)

        e = datetime.strptime(end, "%Y-%m-%d") + timedelta(days=1) if end else datetime.utcnow()

        return s, e

    except ValueError as exc:

        raise HTTPException(status_code=400, detail="日期格式应为 YYYY-MM-DD") from exc

@router.get("/events")

def audit_events(

    start: str | None = None,

    end: str | None = None,

    actor_id: int | None = None,

    audit_type: str | None = None,

    q: str | None = None,

    page: int = 1,

    page_size: int = 20,

    db: Session = Depends(get_db),

    _: User = Depends(require_admin),

):

    s, e = _range(start, end)

    return audit_service.events(

        db,

        start=s.replace(tzinfo=None),

        end=e.replace(tzinfo=None),

        actor_id=actor_id,

        audit_type=audit_type,

        q=q,

        page=page,

        page_size=page_size,

    )


@router.get("/operation-logs")

def operation_logs(

    start: str | None = None,

    end: str | None = None,

    log_type: str | None = None,

    username: str | None = None,

    name: str | None = None,

    ip: str | None = None,

    page: int = 1,

    page_size: int = 20,

    db: Session = Depends(get_db),

    _: User = Depends(require_admin),

):

    """操作日志：登录记录与操作审计合并为一张明细（最新在前），仅管理员可查。

    日期范围缺省不限；log_type 取 login_success / login_fail 或审计类型；

    username / name / ip 为点击列的精确筛选。

    """

    try:

        s = datetime.strptime(start, "%Y-%m-%d") if start else datetime(2000, 1, 1)

        e = datetime.strptime(end, "%Y-%m-%d") + timedelta(days=1) if end else datetime.utcnow() + timedelta(days=1)

    except ValueError as exc:

        raise HTTPException(status_code=400, detail="日期格式应为 YYYY-MM-DD") from exc

    if log_type and log_type not in {**audit_service.LOGIN_TYPES, **audit_service.AUDIT_TYPES}:

        raise HTTPException(status_code=400, detail="无效的日志类型")

    return audit_service.operation_logs(

        db, start=s, end=e, log_type=log_type, username=username, name=name, ip=ip, page=page, page_size=page_size

    )
