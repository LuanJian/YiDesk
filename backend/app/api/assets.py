"""资产台账：列表/事件需 assets.read（staff）；建单选设备走 /options（登录即可）；写操作需 assets.write。"""

from __future__ import annotations

import json

from fastapi import APIRouter, Depends, HTTPException

from pydantic import BaseModel

from sqlalchemy import or_, select

from sqlalchemy.exc import IntegrityError

from sqlalchemy.orm import Session

from app.core.deps import get_current_user

from app.core.permissions import require_perm

from app.models.asset_event import AssetEvent

from app.models.asset_part import PART_TYPES, AssetPart

from app.models.database import get_db

from app.models.knowledge import Asset

from app.models.user import User

from app.schemas.common import AssetIn, AssetPartIn, AssetPartPatchIn

router = APIRouter()

def _log_event(db: Session, asset_id: int, action: str, operator_id: int | None, note: str = "") -> None:

    db.add(AssetEvent(asset_id=asset_id, action=action, note=note.strip()[:500], operator_id=operator_id))

@router.get("")

def list_assets(

    q: str | None = None,

    status: str | None = None,

    category: str | None = None,

    categories: str | None = None,  # 设备管理页签过滤：逗号分隔多值，如 电脑,显示器

    db: Session = Depends(get_db),

    _: User = Depends(require_perm("assets.read")),

):

    stmt = select(Asset).order_by(Asset.id.desc())

    if q:

        like = f"%{q}%"

        # 搜索扩展至 编号/名称/位置/品牌/型号

        stmt = stmt.where(or_(

            Asset.asset_tag.contains(like), Asset.name.contains(like), Asset.location.contains(like),

            Asset.vendor.contains(like), Asset.model.contains(like),

        ))

    if status:

        stmt = stmt.where(Asset.status == status)

    if category and category.strip():

        stmt = stmt.where(Asset.category == category.strip())

    if categories:

        cats = [c.strip() for c in categories.split(",") if c.strip()]

        if cats:

            stmt = stmt.where(Asset.category.in_(cats))

    assets = list(db.scalars(stmt).all())

    return {"items": [a.to_dict() for a in assets], "total": len(assets)}

@router.get("/options")

def asset_options(db: Session = Depends(get_db), _: User = Depends(get_current_user)):

    """员工建单选设备用精简选项（登录即可）：仅 id/编号/品牌/型号/展示标签，不含位置/状态等台账详情。"""

    rows = db.scalars(select(Asset).order_by(Asset.asset_tag)).all()

    return {"items": [
        {"id": a.id, "asset_tag": a.asset_tag, "vendor": a.vendor or "",
         "model": a.model or "", "label": a.display_label()}
        for a in rows
    ]}

@router.post("", status_code=201)

def create_asset(body: AssetIn, db: Session = Depends(get_db), operator: User = Depends(require_perm("assets.write"))):

    if db.scalar(select(Asset).where(Asset.asset_tag == body.asset_tag.strip())):

        raise HTTPException(status_code=400, detail="资产编号已存在")

    a = Asset(

        asset_tag=body.asset_tag.strip(),

        # 名称字段已从设备管理移除：设备标识统一为「资产编号 + 品牌 + 型号」，新登记恒写空串
        name="",

        category=body.category,

        location=body.location.strip(),

        status=body.status if body.status in Asset.STATUS else "在用",

        owner_id=body.owner_id,

        note=body.note,

        ip_address=(body.ip_address or "").strip(),

        model=(body.model or "").strip(),

        vendor=(body.vendor or "").strip(),

        driver_url=(body.driver_url or "").strip(),

        expire_date=(body.expire_date or "").strip() or None,

        expire_warned=False,

    )

    db.add(a)

    db.flush()

    _log_event(db, a.id, "create", operator.id, f"登记资产（{a.status}）")

    db.commit()

    db.refresh(a)

    return a.to_dict()

@router.patch("/{asset_id}")

def update_asset(asset_id: int, body: AssetIn, db: Session = Depends(get_db), operator: User = Depends(require_perm("assets.write"))):

    a = db.get(Asset, asset_id)

    if not a:

        raise HTTPException(status_code=404, detail="资产不存在")

    changes: list[str] = []

    if a.status != (body.status if body.status in Asset.STATUS else a.status):

        changes.append(f"状态 {a.status} → {body.status}")

    if a.owner_id != body.owner_id:

        changes.append("使用人变更")

    a.asset_tag = body.asset_tag.strip()

    # name 不再写入：字段已从设备管理移除，编辑时保留老库里的原值（不显示、不影响业务）

    a.category = body.category

    a.location = body.location.strip()

    a.status = body.status if body.status in Asset.STATUS else a.status

    a.owner_id = body.owner_id

    a.note = body.note

    a.ip_address = (body.ip_address or "").strip()

    a.model = (body.model or "").strip()

    a.vendor = (body.vendor or "").strip()

    a.driver_url = (body.driver_url or "").strip()

    # 到期日变更时重置提醒标记（改期后重新提醒一次）

    new_expire = (body.expire_date or "").strip() or None

    if a.expire_date != new_expire:

        changes.append(f"到期日 {a.expire_date or '-'} → {new_expire or '-'}")

        a.expire_date = new_expire

        a.expire_warned = False

    else:

        a.expire_date = new_expire

    _log_event(db, a.id, "update", operator.id, "；".join(changes) or "信息更新")

    db.commit()

    db.refresh(a)

    return a.to_dict()

@router.delete("/{asset_id}")

def delete_asset(asset_id: int, db: Session = Depends(get_db), _: User = Depends(require_perm("assets.write"))):

    a = db.get(Asset, asset_id)

    if not a:

        raise HTTPException(status_code=404, detail="资产不存在")

    try:

        db.delete(a)

        db.commit()

    except IntegrityError:

        db.rollback()

        raise HTTPException(status_code=400, detail="该资产已被工单关联，无法删除") from None

    return {"ok": True}

class RecoverIn(BaseModel):

    note: str = ""

@router.post("/{asset_id}/recover")

def recover_asset(

    asset_id: int,

    body: RecoverIn,

    db: Session = Depends(get_db),

    operator: User = Depends(require_perm("assets.write")),

):

    """资产回收（现场运维）：清空使用人 → 状态改闲置 → 备注与操作记录留痕。"""

    from app.models.user import utcnow

    a = db.get(Asset, asset_id)

    if not a:

        raise HTTPException(status_code=404, detail="资产不存在")

    if a.status == "报废":

        raise HTTPException(status_code=400, detail="报废资产无需回收")

    record = (

        f"【回收】{utcnow():%Y-%m-%d %H:%M} 操作人：{operator.name or operator.username}"

        + (f"；说明：{body.note.strip()}" if body.note.strip() else "")

    )

    a.owner_id = None

    a.status = "闲置"

    a.note = ((a.note + "\n") if a.note else "") + record

    _log_event(db, a.id, "recover", operator.id, body.note)

    db.commit()

    db.refresh(a)

    return a.to_dict()

@router.post("/detect-all")

def detect_all_assets(db: Session = Depends(get_db), _: User = Depends(require_perm("assets.write"))):

    """批量探活：所有登记了 IP 的非报废资产，online/last_checked_at 持久化（顶部「全部探活」按钮与定时任务共用）。"""

    from app.services.ledger_service import probe_all_assets

    return probe_all_assets(db)

@router.post("/{asset_id}/detect")

def detect_asset(asset_id: int, db: Session = Depends(get_db), _: User = Depends(require_perm("assets.write"))):

    """单资产 TCP 探活（打印机 JetDirect 9100 / IPP 631 / Web 80·443 / SSH 22），1 秒超时，在线状态持久化。

    写库操作（改 online / last_checked_at），权限与 detect-all 及其他写操作一致用 assets.write。
    """

    from app.services.ledger_service import probe_asset

    from app.models.user import utcnow

    a = db.get(Asset, asset_id)

    if not a:

        raise HTTPException(status_code=404, detail="资产不存在")

    if not a.ip_address.strip():

        raise HTTPException(status_code=400, detail="该资产未登记 IP 地址，无法检测")

    online = probe_asset(a, 1.0)

    # 在线状态与最近检测时间持久化（在线列直接展示，无需前端临态）

    a.online = online

    a.last_checked_at = utcnow()

    db.commit()

    return {"id": a.id, "ip": a.ip_address.strip(), "online": online}

class ActionIn(BaseModel):

    action: str  # assign / return / repair / repair_done / scrap / note

    note: str = ""

    owner_id: int | None = None

    parts: list[dict] = []  # 维修拆装部件 [{name, sn, direction: add|remove, note}]

ACTION_EFFECTS = {

    "assign": ("在用", True),     # (状态, 是否设置使用人为操作目标)

    "return": ("闲置", False),

    "repair": ("维修中", False),

    "repair_done": ("在用", False),

    "scrap": ("报废", False),

}

@router.post("/{asset_id}/action")

def asset_action(

    asset_id: int,

    body: ActionIn,

    db: Session = Depends(get_db),

    operator: User = Depends(require_perm("assets.write")),

):

    """资产生命周期动作：领用/归还/送修/修复完成/报废/备注，全部留痕。"""

    a = db.get(Asset, asset_id)

    if not a:

        raise HTTPException(status_code=404, detail="资产不存在")

    if body.action not in ACTION_EFFECTS and body.action != "note":

        raise HTTPException(status_code=400, detail="无效的操作")

    if body.action == "scrap" and a.status == "报废":

        raise HTTPException(status_code=400, detail="资产已报废")

    status, _set_owner = ACTION_EFFECTS.get(body.action, (a.status, False))

    a.status = status

    if body.action == "assign" and body.owner_id is not None:

        a.owner_id = body.owner_id

    if body.action == "scrap":

        a.owner_id = None

    # 维修拆装部件留痕：parts 里每条 {name, sn, direction: add|remove, note}

    parts = [p for p in body.parts if isinstance(p, dict) and str(p.get("name", "")).strip()]

    for p in parts:

        if p.get("direction") not in ("add", "remove"):

            raise HTTPException(status_code=400, detail="部件方向 direction 必须是 add（加装）或 remove（拆卸）")

    ev_note = body.note

    ev = AssetEvent(

        asset_id=a.id,

        action="note" if body.action == "note" else body.action,

        note=ev_note.strip()[:500],

        operator_id=operator.id,

        parts=json.dumps(parts, ensure_ascii=False) if parts else "[]",

    )

    if parts:

        ev.action = body.action if body.action in ("repair", "repair_done") else "part_change"

    db.add(ev)

    db.commit()

    db.refresh(a)

    # 设备状态变更 IM 推送——送修/修复完成/报废时通知使用人与全部 IT（管理员/工程师）

    NOTIFY_ACTIONS = {

        "repair": "已送修",

        "repair_done": "维修完成，恢复在用",

        "scrap": "已报废处置",

    }

    if body.action in NOTIFY_ACTIONS:

        from app.services import notify_service as _ns

        targets = [u for u in db.scalars(select(User).where(User.role.in_(("admin", "engineer")), User.is_active.is_(True))).all()]

        if a.owner_id:

            owner = db.get(User, a.owner_id)

            if owner and owner.is_active and all(u.id != owner.id for u in targets):

                targets.insert(0, owner)

        _ns.enqueue_for_users(

            db, targets, ticket_id=None, kind="status_change",

            title=f"设备状态变更：{a.display_label()}",

            content=f"「{a.display_label()}」{NOTIFY_ACTIONS[body.action]}（操作人：{operator.name or operator.username}）"

                    + (f"，备注：{body.note.strip()[:100]}" if body.note.strip() else ""),

            url="",

        )

    return a.to_dict()

@router.get("/{asset_id}/events")

def asset_events(asset_id: int, db: Session = Depends(get_db), _: User = Depends(require_perm("assets.read"))):

    """资产生命周期时间线（staff 可查）。"""

    if not db.get(Asset, asset_id):

        raise HTTPException(status_code=404, detail="资产不存在")

    rows = list(

        db.scalars(select(AssetEvent).where(AssetEvent.asset_id == asset_id).order_by(AssetEvent.id.desc())).all()

    )

    return {"items": [e.to_dict() for e in rows]}


@router.get("/{asset_id}/parts")

def list_parts(asset_id: int, db: Session = Depends(get_db), _: User = Depends(require_perm("assets.read"))):

    """部件配置台账（BOM）：某资产的全部部件，按顺序展示（staff 可查）。"""

    if not db.get(Asset, asset_id):

        raise HTTPException(status_code=404, detail="资产不存在")

    rows = list(

        db.scalars(

            select(AssetPart).where(AssetPart.asset_id == asset_id).order_by(AssetPart.sort_order, AssetPart.id)

        ).all()

    )

    return {"items": [p.to_dict() for p in rows]}


@router.post("/{asset_id}/parts", status_code=201)

def create_part(asset_id: int, body: AssetPartIn, db: Session = Depends(get_db), operator: User = Depends(require_perm("assets.write"))):

    """新增部件：登记 CPU/内存/硬盘等的型号与序列号。"""

    asset = db.get(Asset, asset_id)

    if not asset:

        raise HTTPException(status_code=404, detail="资产不存在")

    if body.part_type not in PART_TYPES:

        raise HTTPException(status_code=400, detail=f"部件类型无效（可选：{'/'.join(PART_TYPES)}）")

    part = AssetPart(

        asset_id=asset_id,

        part_type=body.part_type,

        name=body.name,

        sn=body.sn,

        note=body.note,

        sort_order=body.sort_order,

    )

    db.add(part)

    db.commit()

    db.refresh(part)

    return part.to_dict()


@router.patch("/{asset_id}/parts/{part_id}")

def update_part(asset_id: int, part_id: int, body: AssetPartPatchIn, db: Session = Depends(get_db), operator: User = Depends(require_perm("assets.write"))):

    """修改部件信息（型号/序列号/备注/顺序）。"""

    part = db.scalar(select(AssetPart).where(AssetPart.id == part_id, AssetPart.asset_id == asset_id))

    if not part:

        raise HTTPException(status_code=404, detail="部件不存在")

    if body.part_type not in PART_TYPES:

        raise HTTPException(status_code=400, detail=f"部件类型无效（可选：{'/'.join(PART_TYPES)}）")

    part.part_type = body.part_type

    part.name = body.name

    part.sn = body.sn

    part.note = body.note

    part.sort_order = body.sort_order

    db.commit()

    db.refresh(part)

    return part.to_dict()


@router.delete("/{asset_id}/parts/{part_id}")

def delete_part(asset_id: int, part_id: int, db: Session = Depends(get_db), operator: User = Depends(require_perm("assets.write"))):

    """删除部件记录（从当前配置中移除，不影响历史维修留痕）。"""

    part = db.scalar(select(AssetPart).where(AssetPart.id == part_id, AssetPart.asset_id == asset_id))

    if not part:

        raise HTTPException(status_code=404, detail="部件不存在")

    db.delete(part)

    db.commit()

    return {"ok": True}
