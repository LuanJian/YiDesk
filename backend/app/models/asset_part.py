"""部件级配置台账（硬件 BOM）：每台资产的 CPU/内存/硬盘/网卡等逐项登记型号与序列号。

与维修拆装留痕（asset_events.parts，单次动作的临时记录）互补：这里是资产的**当前配置快照**，
随资产存在，可随时增删改查，作为领用/回收/维修时核对的依据。
"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Integer, String, Text

from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.database import Base

from app.models.user import iso_z, utcnow

# 常见部件类型（前端下拉数据源；可扩展，不限于此处）

PART_TYPES = ["CPU", "内存", "硬盘", "显卡", "网卡", "主板", "电源", "其他"]


class AssetPart(Base):

    __tablename__ = "asset_parts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)

    asset_id: Mapped[int] = mapped_column(ForeignKey("assets.id"), index=True)

    part_type: Mapped[str] = mapped_column(String(32), default="其他")  # PART_TYPES 之一

    name: Mapped[str] = mapped_column(String(128))  # 部件名称/型号，如「Intel i5-12400」

    sn: Mapped[str] = mapped_column(String(128), default="")  # 序列号，可空

    note: Mapped[str] = mapped_column(Text, default="")

    sort_order: Mapped[int] = mapped_column(Integer, default=0)  # 展示顺序

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    asset: Mapped["Asset"] = relationship(foreign_keys=[asset_id])  # noqa: F821

    def to_dict(self) -> dict:

        return {

            "id": self.id,

            "asset_id": self.asset_id,

            "part_type": self.part_type,

            "name": self.name,

            "sn": self.sn,

            "note": self.note,

            "sort_order": self.sort_order,

            "created_at": iso_z(self.created_at),

            "updated_at": iso_z(self.updated_at),

        }
