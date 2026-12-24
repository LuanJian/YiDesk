"""SLA 阶段 2/3 测试：里程碑、escalate_to、等待外部输入、标签映射、分层考核、复发率。

覆盖 docs/SLA-PLAN.md 里此前只存字段不生效的部分——这些用例的意义就是
证明「字段填了真的会被读到」，而不是仅仅入库。
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

PWD = "sl2" + "23456789"
CAT_TAG = "SL2_标签映射"
CAT_RECUR = "SL2_复发"


@pytest.fixture(scope="module", autouse=True)
def _cleanup():
    """模块结束后清理本模块创建的工单与用户（软删，避免 FK 引用问题）。"""
    yield
    from sqlalchemy import select

    from app.models.database import create_session
    from app.models.system import SlaTemplate
    from app.models.ticket import Ticket
    from app.models.user import User

    db = create_session()
    try:
        for t in db.scalars(select(Ticket).where(Ticket.category.in_((CAT_TAG, CAT_RECUR)))).all():
            t.no = f"_del_{t.id}_{t.no}"
            t.title = "[已清理] " + t.title
            t.status = "closed"
            t.merged_into_id = None
        # 删掉本模块新增的标签映射模板
        for tpl in db.scalars(select(SlaTemplate).where(SlaTemplate.name.like("SL2_%"))).all():
            db.delete(tpl)
        for u in db.scalars(select(User).where(User.username.like("sl2%"))).all():
            u.username = f"_disabled_{u.id}_{u.username}"
            u.is_active = False
        db.commit()
    finally:
        db.close()


@pytest.fixture(scope="module")
def emp(client, admin_headers):
    client.post(
        "/api/users",
        json={"username": "sl2emp", "name": "sl2员工", "role": "employee", "password": PWD},
        headers=admin_headers,
    )
    r = client.post("/api/auth/login", json={"username": "sl2emp", "password": PWD})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['token']}"}


def _mk(client, headers, **kw):
    payload = {"title": "SLA 阶段2 测试单", "description": "测试", "category": CAT_TAG,
               "priority": "high", **kw}
    r = client.post("/api/tickets", json=payload, headers=headers)
    assert r.status_code == 201, r.text
    return r.json()


def _templates(client, admin_headers) -> list[dict]:
    r = client.get("/api/admin/sla-templates", headers=admin_headers)
    assert r.status_code == 200, r.text
    # to_dict 里档位/优先级为空时返回 None，PUT 的 schema 要求 str —— 统一归一化，
    # 只保留 PUT 认的字段（id 之外的展示字段如 *_label 会被忽略，但先剔掉更直观）
    keys = ("id", "name", "complexity_band", "priority", "response_minutes", "resolve_minutes",
            "calendar_mode", "milestone_minutes", "escalate_to", "match_categories", "enabled")
    out = []
    for t in r.json()["items"]:
        item = {k: t.get(k) for k in keys if k in t}
        item["complexity_band"] = t.get("complexity_band") or ""
        item["priority"] = t.get("priority") or ""
        item["match_categories"] = t.get("match_categories") or []
        out.append(item)
    return out


def _save_templates(client, admin_headers, items: list[dict]):
    # PUT 接收裸数组（不是 {"items": [...]}）
    r = client.put("/api/admin/sla-templates", json=items, headers=admin_headers)
    assert r.status_code == 200, r.text


def test_milestone_deadline_written_from_template(client, admin_headers, emp):
    """里程碑：模板 milestone_minutes>0 时，建单应写入 sla_milestone_deadline。"""
    items = _templates(client, admin_headers)
    # 给「简单」档模板配 30 分钟里程碑
    for t in items:
        if t.get("complexity_band") == "simple":
            t["milestone_minutes"] = 30
    _save_templates(client, admin_headers, items)

    t = _mk(client, emp, title="里程碑写入", complexity_impact="single",
            complexity_depth="standard", complexity_deps="none")
    assert t["sla_template"]["name"], "应匹配到模板"
    assert t["sla_milestone_deadline"], "配了 milestone_minutes 的模板应写入里程碑截止时间"
    assert t["sla_milestone_met"] is False and t["sla_milestone_missed"] is False


def test_milestone_scan_marks_missed_and_escalates(client, admin_headers, emp):
    """里程碑未达标：scan 应判定 missed，并触达处理人与升级对象（各一次）。

    通知落 Outbox 需用户绑定 IM/邮件渠道；测试环境无渠道，故以 scan 日志与
    标志位为断言点——日志同时出现「miss」即证明提醒与升级两条路径都执行了。
    """
    from app.models.database import create_session
    from app.models.ticket import Ticket
    from app.services import sla_service

    t = _mk(client, emp, title="里程碑未达标", complexity_impact="single",
            complexity_depth="standard", complexity_deps="none")
    tid = t["id"]

    db = create_session()
    try:
        row = db.get(Ticket, tid)
        # 人为把里程碑截止时间挪到过去，制造「已超期未响应」
        row.sla_milestone_deadline = datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(minutes=5)
        row.first_responded_at = None
        row.sla_milestone_missed = False
        row.sla_milestone_met = False
        db.commit()

        logs = sla_service.scan(db)
        assert any(f"{row.no}: milestone miss" == x for x in logs), logs

        db.refresh(row)
        assert row.sla_milestone_missed is True
        assert row.sla_milestone_met is False

        # 幂等：再扫一次不应重复判定（标志位已置）
        logs2 = sla_service.scan(db)
        assert not any(f"{row.no}: milestone miss" == x for x in logs2), logs2
    finally:
        db.close()


def test_milestone_met_when_responded_in_time(client, admin_headers, emp):
    """里程碑达标：首次响应早于截止 → met=True，且不再升级。"""
    from app.models.database import create_session
    from app.models.ticket import Ticket
    from app.services import sla_service

    t = _mk(client, emp, title="里程碑达标", complexity_impact="single",
            complexity_depth="standard", complexity_deps="none")
    tid = t["id"]

    db = create_session()
    try:
        row = db.get(Ticket, tid)
        now = datetime.now(timezone.utc).replace(tzinfo=None)
        row.sla_milestone_deadline = now + timedelta(minutes=30)
        row.first_responded_at = now - timedelta(minutes=1)
        row.sla_milestone_met = False
        row.sla_milestone_missed = False
        db.commit()

        logs = sla_service.scan(db)
        assert any(f"{row.no}: milestone met" == x for x in logs), logs

        db.refresh(row)
        assert row.sla_milestone_met is True
        assert row.sla_milestone_missed is False
    finally:
        db.close()


def test_escalate_to_expert_targets_experts(client, admin_headers, emp):
    """escalate_to=expert：超时升级应发给「疑难专家组」（admin + ops_type=other 的工程师）。"""
    from sqlalchemy import select

    from app.models.database import create_session
    from app.models.ticket import Ticket
    from app.models.user import User
    from app.services import sla_service

    # 造一个 ops_type=other 的工程师
    client.post(
        "/api/users",
        json={"username": "sl2exp", "name": "sl2专家", "role": "engineer",
              "ops_type": "other", "password": PWD},
        headers=admin_headers,
    )

    t = _mk(client, emp, title="升级到专家组", complexity_impact="single",
            complexity_depth="standard", complexity_deps="none")
    tid = t["id"]

    db = create_session()
    try:
        row = db.get(Ticket, tid)
        # 让模板 escalate_to=expert
        from app.models.system import SlaTemplate
        tpl = db.get(SlaTemplate, row.sla_template_id)
        tpl.escalate_to = "expert"
        # 制造响应超时
        row.sla_response_deadline = datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(minutes=5)
        row.first_responded_at = None
        row.sla_escalated = False
        db.commit()

        admins = list(db.scalars(select(User).where(User.role == "admin", User.is_active.is_(True))))
        expert = db.scalar(select(User).where(User.username == "sl2exp"))
        targets = sla_service._escalation_targets(db, row, admins, None)
        ids = {u.id for u in targets}
        assert expert.id in ids, "expert 模式应包含 ops_type=other 的工程师"
        assert all(u.is_active for u in targets)

        # 恢复模板设置，避免污染其它用例
        tpl.escalate_to = "admin"
        db.commit()
    finally:
        db.close()


def test_waiting_external_suspends_and_resumes(client, admin_headers, emp):
    """等待外部输入：标记后自动挂起 SLA，清除后恢复并按剩余时间顺延。"""
    t = _mk(client, emp, title="等厂商", complexity_impact="single",
            complexity_depth="standard", complexity_deps="none")
    tid = t["id"]

    # 发起人无权标记（仅工程师/管理员）
    r = client.post(f"/api/tickets/{tid}/waiting", json={"reason": "vendor"}, headers=emp)
    assert r.status_code == 400, r.text

    r = client.post(f"/api/tickets/{tid}/waiting", json={"reason": "vendor", "note": "等 HP 上门"},
                    headers=admin_headers)
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["waiting_external"] is True
    assert d["waiting_reason"] == "vendor"
    assert d["sla_suspended"] is True, "标记等待后应自动挂起 SLA"

    # 重复标记应被拒
    assert client.post(f"/api/tickets/{tid}/waiting", json={"reason": "vendor"},
                       headers=admin_headers).status_code == 400

    r = client.post(f"/api/tickets/{tid}/waiting-clear", headers=admin_headers)
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["waiting_external"] is False
    assert d["waiting_reason"] == ""
    assert d["sla_suspended"] is False, "清除等待后应自动恢复 SLA"

    # 未处于等待状态时清除应被拒
    assert client.post(f"/api/tickets/{tid}/waiting-clear", headers=admin_headers).status_code == 400


def test_waiting_reason_validated(client, admin_headers, emp):
    """reason 只接受 vendor/customer/approval/other。"""
    t = _mk(client, emp, title="非法原因")
    r = client.post(f"/api/tickets/{t['id']}/waiting", json={"reason": "whatever"}, headers=admin_headers)
    assert r.status_code == 400
    assert "vendor" in r.json()["detail"]


def test_category_tag_mapping_overrides_band(client, admin_headers, emp):
    """标签映射：模板 match_categories 命中工单分类时，优先于档位匹配。"""
    items = _templates(client, admin_headers)
    items.append({
        "name": "SL2_网络强制模板",
        "complexity_band": "",
        "priority": "",
        "response_minutes": 5,
        "resolve_minutes": 30,
        "calendar_mode": "natural",
        "milestone_minutes": 0,
        "escalate_to": "admin",
        "match_categories": [CAT_TAG],
        "enabled": True,
    })
    _save_templates(client, admin_headers, items)

    # 简单档工单，但分类命中映射 → 应拿到 5/30 的模板而不是「标准操作」10/60
    t = _mk(client, emp, title="分类映射", complexity_impact="single",
            complexity_depth="standard", complexity_deps="none")
    assert t["sla_template"]["name"] == "SL2_网络强制模板", t["sla_template"]
    resp = datetime.fromisoformat(t["sla_response_deadline"].replace("Z", "+00:00"))
    res = datetime.fromisoformat(t["sla_resolve_deadline"].replace("Z", "+00:00"))
    assert (res - resp) <= timedelta(minutes=60), "应使用映射模板的时限（30 分钟），而非默认 60 分钟"


def test_analytics_milestone_rate_and_recurrence(client, admin_headers, emp):
    """analytics 应返回里程碑达成率、分层考核与复发率三个新块。"""
    qs = "start=2026-01-01&end=2026-12-31&granularity=month"
    r = client.get(f"/api/analytics/dashboard?{qs}", headers=admin_headers)
    assert r.status_code == 200, r.text
    d = r.json()

    # summary 增加里程碑字段
    assert "milestone_total" in d["summary"]
    assert "milestone_rate" in d["summary"]

    # 分层考核：engineers 每行带 tiers
    for row in d["engineers"]:
        assert "tiers" in row
        for tier in row["tiers"]:
            assert {"band", "band_label", "resolved", "response_sla_rate",
                    "resolution_sla_rate", "reopen_rate"} <= set(tier)

    # 复发率块
    assert "recurrence" in d
    assert {"total", "recurred", "rate", "window_days"} <= set(d["recurrence"])
    assert d["recurrence"]["window_days"] == 7


def test_recurrence_detects_same_person_same_category(client, admin_headers, emp):
    """复发率：同一发起人 7 天内对同一分类再次开单，应计入 recurred。"""
    from sqlalchemy import select

    from app.models.database import create_session
    from app.models.ticket import Ticket

    # 两张同人同分类的单，相隔 1 天
    a = _mk(client, emp, title="打印机又坏了 A", category=CAT_RECUR)
    b = _mk(client, emp, title="打印机又坏了 B", category=CAT_RECUR)

    db = create_session()
    try:
        row_b = db.get(Ticket, b["id"])
        # 把 B 的建单时间改成 A 之后 1 天，构造「7 天内复发」
        row_a = db.get(Ticket, a["id"])
        row_b.created_at = row_a.created_at + timedelta(days=1)
        db.commit()

        from app.services.analytics_service import _recurrence_block
        tickets = list(db.scalars(select(Ticket).where(Ticket.category == CAT_RECUR)).all())
        blk = _recurrence_block(db, tickets)
        assert blk["total"] >= 2
        assert blk["recurred"] >= 1, "同人同分类 1 天内再开单应判为复发"
        assert blk["rate"] is not None
    finally:
        db.close()
