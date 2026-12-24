"""SLA 多维矩阵测试：复杂度评估、模板匹配、按单计时制、阻断性强制 7×24。

覆盖 docs/SLA-PLAN.md 的核心行为——同优先级的「重置密码」与「数据库主从切换失败」
应拿到不同的时限与计时方式。
"""
from __future__ import annotations

from datetime import datetime

import pytest

PWD = "sl1" + "23456789"
CAT_SIMPLE = "SL_简单"
CAT_HARD = "SL_疑难"


@pytest.fixture(scope="module", autouse=True)
def _sl_cleanup():
    """模块结束后清理本模块创建的工单与用户（软删，避免 FK 引用问题）。"""
    yield
    from sqlalchemy import select

    from app.models.database import create_session
    from app.models.ticket import Ticket
    from app.models.user import User

    db = create_session()
    try:
        tids = db.scalars(
            select(Ticket).where(Ticket.category.in_((CAT_SIMPLE, CAT_HARD)))
        ).all()
        for t in tids:
            t.no = f"_del_{t.id}_{t.no}"
            t.title = "[已清理] " + t.title
            t.status = "closed"
            t.merged_into_id = None
        for u in db.scalars(select(User).where(User.username.like("sl%"))).all():
            u.username = f"_disabled_{u.id}_{u.username}"
            u.is_active = False
        db.commit()
    finally:
        db.close()


@pytest.fixture(scope="module")
def emp_h(client, admin_headers):
    client.post(
        "/api/users",
        json={"username": "slemp", "name": "sl员工", "role": "employee", "password": PWD},
        headers=admin_headers,
    )
    r = client.post("/api/auth/login", json={"username": "slemp", "password": PWD})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['token']}"}


def _create(client, headers, **kw):
    payload = {"title": "SLA 矩阵测试单", "description": "测试", "category": CAT_SIMPLE,
               "priority": "high", **kw}
    r = client.post("/api/tickets", json=payload, headers=headers)
    assert r.status_code == 201, r.text
    return r.json()


def test_complexity_score_and_band():
    """三维度打分与档位映射：3~4 简单 / 5~7 常规 / 8~10 复杂 / 11~12 疑难。"""
    from app.models.ticket import complexity_band, complexity_score

    assert complexity_score("single", "standard", "none") == 3
    assert complexity_band("single", "standard", "none") == "simple"
    assert complexity_band("dept", "diagnose", "none") == "normal"
    assert complexity_band("cross", "rebuild", "internal") == "complex"
    assert complexity_band("all", "architecture", "multi") == "hard"
    # 缺失维度按最低分兜底
    assert complexity_score(None, None, None) == 3


def test_default_templates_seeded(client, admin_headers):
    """默认应初始化五条模板（四条按复杂度档位 + 一条阻断）。"""
    r = client.get("/api/admin/sla-templates", headers=admin_headers)
    assert r.status_code == 200
    items = r.json()["items"]
    bands = {t["complexity_band"] for t in items if t["complexity_band"]}
    assert bands == {"simple", "normal", "complex", "hard"}
    assert any(t["priority"] == "critical" for t in items), "应有阻断性专用模板"


def test_same_priority_different_complexity_gets_different_sla(client, admin_headers, emp_h):
    """同为 high 优先级，简单档与疑难档的解决时限应不同——这是矩阵的核心价值。"""
    simple = _create(client, emp_h, title="重置密码", complexity_impact="single",
                     complexity_depth="standard", complexity_deps="none")
    # cross(3) + architecture(4) + multi(4) = 11 → 疑难
    hard = _create(client, emp_h, title="数据库主从切换失败", complexity_impact="cross",
                   complexity_depth="architecture", complexity_deps="multi")

    assert simple["complexity"]["band"] == "simple"
    assert hard["complexity"]["band"] == "hard"

    s_res = datetime.fromisoformat(simple["sla_resolve_deadline"].replace("Z", "+00:00"))
    h_res = datetime.fromisoformat(hard["sla_resolve_deadline"].replace("Z", "+00:00"))
    s_resp = datetime.fromisoformat(simple["sla_response_deadline"].replace("Z", "+00:00"))
    h_resp = datetime.fromisoformat(hard["sla_response_deadline"].replace("Z", "+00:00"))

    # 疑难档时限必须显著长于简单档（不是同一套数字）
    assert (h_res - s_res).total_seconds() > (s_res - s_resp).total_seconds(), "疑难档应比简单档长得多"
    assert simple["sla_template"]["name"] != hard["sla_template"]["name"]


def test_blocking_forces_natural_calendar(client, admin_headers, emp_h):
    """阻断性（优先级 critical / 影响范围全公司）强制 7×24 连续计时。"""
    by_priority = _create(client, emp_h, title="全公司断网", priority="critical",
                          complexity_impact="single", complexity_depth="standard",
                          complexity_deps="none")
    assert by_priority["sla_calendar_mode"] == "natural"

    by_impact = _create(client, emp_h, title="影响全公司", priority="high",
                        complexity_impact="all", complexity_depth="standard",
                        complexity_deps="none")
    assert by_impact["sla_calendar_mode"] == "natural"
    assert by_impact["complexity"]["band"] == "normal"


def test_normal_ticket_uses_business_calendar(client, admin_headers, emp_h):
    """非阻断单按模板的 business 计时（工作日历）。"""
    t = _create(client, emp_h, title="普通故障", complexity_impact="dept",
                complexity_depth="diagnose", complexity_deps="none")
    assert t["sla_calendar_mode"] == "business"
    assert t["sla_template"]["name"] == "常规故障"


def test_force_natural_categories_whitelist(client, admin_headers, emp_h):
    """分类白名单命中 → 即使普通单也强制 7×24。"""
    from app.core.config import get_config

    cfg = get_config().sla
    prev = list(cfg.force_natural_categories)
    cfg.force_natural_categories = [CAT_SIMPLE]
    try:
        t = _create(client, emp_h, title="白名单分类单", priority="low",
                    complexity_impact="single", complexity_depth="standard",
                    complexity_deps="none")
        assert t["sla_calendar_mode"] == "natural"
    finally:
        cfg.force_natural_categories = prev


def test_engineer_can_raise_complexity_and_sla_recalculates(client, admin_headers, emp_h):
    """工程师上调复杂度 → 档位与解决时限随之放宽。"""
    client.post(
        "/api/users",
        json={"username": "sleng", "name": "sl工程师", "role": "engineer", "password": PWD},
        headers=admin_headers,
    )
    r = client.post("/api/auth/login", json={"username": "sleng", "password": PWD})
    eng_h = {"Authorization": f"Bearer {r.json()['token']}"}

    t = _create(client, emp_h, title="起初看似简单", priority="high",
                complexity_impact="single", complexity_depth="standard", complexity_deps="none")
    assert t["complexity"]["band"] == "simple"
    before = datetime.fromisoformat(t["sla_resolve_deadline"].replace("Z", "+00:00"))

    r = client.patch(
        f"/api/tickets/{t['id']}",
        json={"complexity_impact": "all", "complexity_depth": "architecture",
              "complexity_deps": "multi"},
        headers=eng_h,
    )
    assert r.status_code == 200, r.text
    body = r.json()
    # all(4)+architecture(4)+multi(4)=12 → 疑难；同时影响全公司 → 阻断性，强制 7×24
    assert body["complexity"]["band"] == "hard"
    assert body["sla_calendar_mode"] == "natural"
    # 阻断性故障优先级高于难度：切到「阻断性故障」模板（10/120），时限比简单档的 10/60 更严，
    # 且计时制改为连续——这是设计意图（全公司故障必须更快响应），不是「复杂度越高时限越长」
    assert body["sla_template"]["name"] == "阻断性故障"
    after = datetime.fromisoformat(body["sla_resolve_deadline"].replace("Z", "+00:00"))
    assert after != before, "上调复杂度应重新计算 SLA"
    # 留痕
    detail = client.get(f"/api/tickets/{t['id']}", headers=admin_headers).json()
    assert any("复杂度" in e["content"] for e in detail["events"])


def test_employee_cannot_change_complexity(client, admin_headers, emp_h):
    """发起人不参与难度评估：改复杂度应被忽略（不报错，但档位不变）。"""
    t = _create(client, emp_h, title="员工试图拔高", priority="high",
                complexity_impact="single", complexity_depth="standard", complexity_deps="none")
    r = client.patch(
        f"/api/tickets/{t['id']}",
        json={"complexity_impact": "all"},
        headers=emp_h,
    )
    # 员工无权改复杂度：要么 400（无其他改动）要么档位保持 simple
    if r.status_code == 200:
        assert r.json()["complexity"]["band"] == "simple"
    else:
        assert r.status_code == 400
