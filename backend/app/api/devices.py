"""网络设备台账 API（staff 维护与查看；探活手动/定时）。"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException

from pydantic import BaseModel, Field

from sqlalchemy import or_, select

from sqlalchemy.orm import Session

from app.core.config import get_config

from app.core.permissions import require_perm

from app.models.database import get_db

from app.models.ledger import DEVICE_TYPES, DEVICE_STATUS, NetworkDevice

from app.models.user import User, utcnow

from app.services import ledger_service

router = APIRouter()

class DeviceIn(BaseModel):

    # 名称不再由用户填写：设备标识统一为「资产编号 + 品牌 + 型号」。
    # 列保留（老数据仍可读出、审计与通知文案兼容），新写入为空串。
    name: str = ""

    device_type: str = "交换机"

    # 品牌与型号为设备管理的必填项（前端必填 + 后端校验，缺一即 400）
    vendor: str = Field(min_length=1, max_length=64)

    model: str = Field(min_length=1, max_length=64)

    ip: str = Field(min_length=7, max_length=64)

    mgmt_port: int | None = Field(default=None, ge=1, le=65535)

    location: str = ""

    serial_no: str = ""

    firmware: str = ""

    status: str = "备用"

    probe_enabled: bool = True

    # 统一设备台账——资产编号（唯一）与保修到期日

    asset_tag: str = ""

    expire_date: str | None = None

    notes: str = ""

def _validate(body: DeviceIn):

    if body.device_type not in DEVICE_TYPES:

        raise HTTPException(status_code=400, detail=f"设备类型必须是 {DEVICE_TYPES} 之一")

    if body.status not in DEVICE_STATUS:

        raise HTTPException(status_code=400, detail=f"状态必须是 {DEVICE_STATUS} 之一")

@router.get("")

def list_devices(

    q: str | None = None,

    device_type: str | None = None,

    status: str | None = None,

    db: Session = Depends(get_db),

    _: User = Depends(require_perm("devices.read")),

):

    stmt = select(NetworkDevice).order_by(NetworkDevice.id)

    if q:

        like = f"%{q}%"

        # 搜索扩展至 名称/IP/位置/品牌/型号/资产编号

        stmt = stmt.where(or_(

            NetworkDevice.name.contains(like), NetworkDevice.ip.contains(like), NetworkDevice.location.contains(like),

            NetworkDevice.vendor.contains(like), NetworkDevice.model.contains(like), NetworkDevice.asset_tag.contains(like),

        ))

    if device_type:

        stmt = stmt.where(NetworkDevice.device_type == device_type)

    if status:

        stmt = stmt.where(NetworkDevice.status == status)

    items = list(db.scalars(stmt).all())

    return {

        "items": [d.to_dict() for d in items],

        "total": len(items),

        "summary": ledger_service.device_summary(db),

        "device_types": DEVICE_TYPES,

        "statuses": DEVICE_STATUS,

    }

@router.post("", status_code=201)

def create_device(body: DeviceIn, db: Session = Depends(get_db), _: User = Depends(require_perm("devices.write"))):

    _validate(body)

    fields = body.model_dump()

    # 名称字段已从设备管理移除：新登记恒写空串，标识统一为「资产编号 + 品牌 + 型号」

    fields["name"] = ""

    # 资产编号留空自动生成（与前端占位提示一致；之前空串直接入库导致编号缺失）

    if not fields["asset_tag"].strip():

        fields["asset_tag"] = ledger_service.next_device_tag(db)

    d = NetworkDevice(**fields)

    db.add(d)

    db.commit()

    db.refresh(d)

    return d.to_dict()

@router.patch("/{device_id}")

def update_device(device_id: int, body: DeviceIn, db: Session = Depends(get_db), _: User = Depends(require_perm("devices.write"))):

    d = db.get(NetworkDevice, device_id)

    if not d:

        raise HTTPException(status_code=404, detail="设备不存在")

    _validate(body)

    fields = body.model_dump()

    # name 不参与更新：字段已从设备管理移除，编辑时保留老库里的原值（不显示、不影响业务）

    fields.pop("name", None)

    # 资产编号被清空时同样自动生成（与创建口径一致，避免空串破坏唯一约束）

    if not fields["asset_tag"].strip():

        fields["asset_tag"] = ledger_service.next_device_tag(db)

    for field, val in fields.items():

        setattr(d, field, val)

    db.commit()

    db.refresh(d)

    return d.to_dict()

@router.delete("/{device_id}")

def delete_device(device_id: int, db: Session = Depends(get_db), _: User = Depends(require_perm("devices.write"))):

    d = db.get(NetworkDevice, device_id)

    if not d:

        raise HTTPException(status_code=404, detail="设备不存在")

    db.delete(d)

    db.commit()

    return {"ok": True}

@router.post("/probe-all")

def probe_all(db: Session = Depends(get_db), _: User = Depends(require_perm("devices.write"))):

    result = ledger_service.probe_all_devices(db)

    return result

@router.post("/{device_id}/probe")

def probe_one(device_id: int, db: Session = Depends(get_db), _: User = Depends(require_perm("devices.write"))):

    d = db.get(NetworkDevice, device_id)

    if not d:

        raise HTTPException(status_code=404, detail="设备不存在")

    ok = ledger_service.probe_device(d, float(get_config().network.probe_timeout_seconds))

    d.last_checked_at = utcnow()

    if ok:

        d.status = "在线"

        d.last_seen_at = d.last_checked_at

    else:

        d.status = "失联"

    db.commit()

    return {"ok": ok, "status": d.status, "ip": d.ip}
