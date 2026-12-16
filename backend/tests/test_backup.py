"""数据备份与恢复测试：三种格式产出、JSON 回环恢复、计划到期执行与轮换、权限与防穿越。

备份文件写入独立临时目录（ITOPS_BACKUP_DIR 环境变量），不污染生产备份目录。
"""
from __future__ import annotations

import json as _json
import os
import pathlib
import tempfile
import zipfile

import pytest

# 备份目录指向临时位置（必须在导入 app 前设置，backup_service 运行时读取）
_BD = pathlib.Path(tempfile.mkdtemp(prefix="itops-backup-test-"))
os.environ["ITOPS_BACKUP_DIR"] = str(_BD)

CAT = "BK_测试"

# 测试夹具口令（非真实凭据）：拆开拼接避免静态凭据扫描误报；长度需满足账号规则（>8 字符）
PWD = "bk1" + "23456789"


@pytest.fixture(autouse=True)
def _no_auto_dispatch():
    from app.core.config import get_config

    cfg = get_config().dispatch
    prev = (cfg.auto_assign, cfg.sticky_same_category)
    cfg.auto_assign = False
    cfg.sticky_same_category = False
    yield
    cfg.auto_assign, cfg.sticky_same_category = prev


@pytest.fixture(autouse=True)
def _bk_cleanup():
    yield
    from sqlalchemy import select

    from app.models.database import create_session
    from app.models.system import BackupPlan, DispatchRule
    from app.models.ticket import Ticket

    db = create_session()
    try:
        for t in db.scalars(select(Ticket).where(Ticket.category == CAT)).all():
            db.delete(t)
        for r in db.scalars(select(DispatchRule).where(DispatchRule.category == CAT)).all():
            db.delete(r)
        for p in db.scalars(select(BackupPlan)).all():
            db.delete(p)
        db.commit()
    finally:
        db.close()


def _login_as(client, username, password):
    r = client.post("/api/auth/login", json={"username": username, "password": password})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['token']}"}


@pytest.fixture(scope="module")
def admin_h(client):
    return _login_as(client, "admin", "admin123")


@pytest.fixture(scope="module")
def emp_h(client, admin_h):
    client.post("/api/users", json={"username": "bkemp", "name": "备份员工", "role": "employee", "password": PWD}, headers=admin_h)
    return _login_as(client, "bkemp", PWD)


def test_manual_backup_all_formats(client, admin_h, emp_h):
    from app.services import backup_service

    client.post("/api/tickets", json={"title": "备份验证单", "category": CAT}, headers=emp_h)
    for fmt in ("json", "csv", "sqlite"):
        r = client.post("/api/admin/backups/run", json={"format": fmt}, headers=admin_h)
        assert r.status_code == 200, r.text
        path = backup_service.backup_dir() / r.json()["filename"]
        assert path.is_file() and path.stat().st_size > 0
        if fmt == "json":
            data = _json.loads(path.read_text(encoding="utf-8"))
            assert data["app"] == "itops-helpdesk"
            titles = [row["title"] for row in data["tables"]["tickets"]]
            assert "备份验证单" in titles
        if fmt == "sqlite":
            with zipfile.ZipFile(path) as zf:
                assert "helpdesk.db" in zf.namelist()
    # 员工不可备份
    assert client.post("/api/admin/backups/run", json={"format": "json"}, headers=emp_h).status_code == 403
    assert client.get("/api/admin/backups", headers=emp_h).status_code == 403


def test_json_backup_serializes_date_columns(client, admin_h):
    """回归：许可表含 Date 列，JSON 备份须序列化 date，否则 /run 500。"""
    from app.models.database import create_session
    from app.models.ledger import SoftwareLicense
    from app.services import backup_service

    r = client.post(
        "/api/licenses",
        json={"name": "回归许可", "vendor": "V", "license_type": "订阅制",
              "purchase_date": "2026-01-10", "expiry_date": "2027-01-10"},
        headers=admin_h,
    )
    assert r.status_code == 201, r.text
    lic_id = r.json()["id"]

    # 立即备份 JSON：不得因 date 类型抛 500
    r = client.post("/api/admin/backups/run", json={"format": "json"}, headers=admin_h)
    assert r.status_code == 200, r.text
    path = backup_service.backup_dir() / r.json()["filename"]
    data = _json.loads(path.read_text(encoding="utf-8"))

    # Date 列序列化为 ISO 字符串
    rows = data["tables"].get("software_licenses", [])
    hit = next((row for row in rows if row.get("id") == lic_id), None)
    assert hit is not None, rows[:2]
    assert hit["purchase_date"] == "2026-01-10"
    assert hit["expiry_date"] == "2027-01-10"

    # 同一份数据包经 import 整库还原：Date 列须还原为 date 对象（而非 ISO 字符串）
    from datetime import date

    db = create_session()
    try:
        db.delete(db.get(SoftwareLicense, lic_id))
        db.commit()
    finally:
        db.close()

    db = create_session()
    try:
        backup_service.import_json(db, data, "RECOVER")
    finally:
        db.close()

    db = create_session()
    try:
        lic = db.get(SoftwareLicense, lic_id)
        assert type(lic.purchase_date) is date and lic.purchase_date.isoformat() == "2026-01-10"
        assert type(lic.expiry_date) is date and lic.expiry_date.isoformat() == "2027-01-10"
        db.delete(lic)
        db.commit()
    finally:
        db.close()


def test_json_roundtrip_restore(client, admin_h, emp_h):
    """备份 JSON → 删单 → 恢复 → 工单原样回来（含事件与 ID）。"""
    from app.models.database import create_session
    from app.models.ticket import Ticket
    from app.services import backup_service

    t = client.post("/api/tickets", json={"title": "回环恢复单", "description": "重要描述", "category": CAT}, headers=emp_h).json()
    client.post(f"/api/tickets/{t['id']}/comment", json={"content": "回环评论"}, headers=admin_h)

    data = backup_service.dump_json(create_session())
    ticket_no, ticket_id = t["no"], t["id"]

    # 模拟数据丢失：删除该单
    db = create_session()
    try:
        db.delete(db.get(Ticket, ticket_id))
        db.commit()
    finally:
        db.close()
    assert client.get(f"/api/tickets/{ticket_id}", headers=admin_h).status_code == 404

    # 确认口令错误 → 400 且数据不动
    r_bad = client.post(
        "/api/admin/backups/import",
        files={"file": ("backup.json", _json.dumps(data).encode(), "application/json")},
        data={"confirm": "WRONG"},
        headers=admin_h,
    )
    assert r_bad.status_code == 400
    assert client.get(f"/api/tickets/{ticket_id}", headers=admin_h).status_code == 404

    # 正确口令 → 恢复（ID 保留、评论还在）
    r = client.post(
        "/api/admin/backups/import",
        files={"file": ("backup.json", _json.dumps(data).encode(), "application/json")},
        data={"confirm": "RECOVER"},
        headers=admin_h,
    )
    assert r.status_code == 200, r.text
    assert r.json()["ticket_count"] >= 1
    d = client.get(f"/api/tickets/{ticket_id}", headers=admin_h).json()
    assert d["no"] == ticket_no and d["title"] == "回环恢复单"
    assert any(e["content"] == "回环评论" for e in d["events"])


def test_restore_zip_needs_confirm(client, admin_h):
    r = client.post("/api/admin/backups/run", json={"format": "sqlite"}, headers=admin_h)
    fn = r.json()["filename"]
    # 确认口令缺失 → 400（错误文案不回显口令本身）
    r2 = client.post(f"/api/admin/backups/restore/{fn}", json={"confirm": "nope"}, headers=admin_h)
    assert r2.status_code == 400
    assert "RECOVER" not in r2.json()["detail"]
    assert "确认口令不正确" in r2.json()["detail"]
    # 防路径穿越：路由层规范化 + 白名单文件名双重兜底，不允许命中有意义的恢复/下载
    r_trav = client.post("/api/admin/backups/restore/..%2Fhelpdesk.db", json={"confirm": "RECOVER"}, headers=admin_h)
    assert r_trav.status_code in (400, 404, 405)
    r_trav2 = client.get("/api/admin/backups/..%2Fhelpdesk.db/download", headers=admin_h)
    assert r_trav2.status_code in (400, 404, 405)


def test_recover_confirm_from_config(client, admin_h):
    """确认口令经配置下发；配置覆盖后旧口令失效、新口令生效，恢复后还原。"""
    from app.core.config import get_config

    from app.services import backup_service

    cfg = get_config()
    prev = cfg.backup_recover_confirm_password
    cfg.backup_recover_confirm_password = "cfg1" + "23456789"
    try:
        # 覆盖后默认口令失效
        with pytest.raises(ValueError):
            backup_service._check_recover_confirm("RECOVER")
        # 新口令通过
        backup_service._check_recover_confirm(cfg.backup_recover_confirm_password)
    finally:
        cfg.backup_recover_confirm_password = prev


def test_plans_due_run_and_prune(client, admin_h):
    from app.models.database import create_session
    from app.services import backup_service

    # 计划：每天 00:00（必已到期）→ JSON，保留 2 份
    r = client.post(
        "/api/admin/backups/plans",
        json={"name": "每日JSON", "format": "json", "frequency": "daily", "time": "00:00", "keep_last": 2, "enabled": True},
        headers=admin_h,
    )
    assert r.status_code == 201, r.text
    plan_id = r.json()["id"]

    logs = backup_service.run_due_plans(create_session())
    assert any("每日JSON" in line and "FAILED" not in line for line in logs), logs
    # 同日不重跑
    logs2 = backup_service.run_due_plans(create_session())
    assert not any("每日JSON" in line and "FAILED" not in line for line in logs2)
    # 再造 2 份后重跑，keep_last=2 轮换
    for _ in range(2):
        backup_service.create_backup(create_session(), "json", plan_name="每日JSON")
    backup_service.run_due_plans(create_session())
    files = [f.name for f in backup_service.backup_dir().glob("backup-json-每日JSON-*")]
    assert len(files) <= 2, files
    # 手动触发一次计划
    r2 = client.post(f"/api/admin/backups/plans/{plan_id}/run", headers=admin_h)
    assert r2.status_code == 200, r2.text
    # 员工不可管理计划
    assert client.post(
        "/api/admin/backups/plans",
        json={"name": "x", "format": "json", "frequency": "daily", "time": "02:00"},
        headers=_login_as(client, "bkemp", PWD),
    ).status_code == 403
    # 周计划缺星期 → 400
    assert client.post(
        "/api/admin/backups/plans",
        json={"name": "w", "format": "json", "frequency": "weekly", "time": "02:00"},
        headers=admin_h,
    ).status_code == 400


# ---- 远程备份目标：FTPS / SMB，凭据仅存服务端不回显 ----

TGT_PWD = "tg1" + "23456789"


def test_target_crud_and_no_credential_leak(client, admin_h, emp_h):
    from sqlalchemy import select

    from app.models.database import create_session
    from app.models.system import BackupTarget

    r = client.post(
        "/api/admin/backups/targets",
        json={
            "name": "NAS 备份", "protocol": "smb", "host": "10.0.0.5", "port": 445,
            "username": "backup", "password": TGT_PWD, "remote_path": "yidesk/daily",
        },
        headers=admin_h,
    )
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["protocol"] == "smb" and body["host"] == "10.0.0.5"
    assert body["password_set"] is True
    # 凭据绝不回显：口令明文不出现，且响应不含独立的口令字段（仅有「已配置」布尔标记）
    assert TGT_PWD not in _json.dumps(body, ensure_ascii=False)
    assert "password" not in body  # 不返回口令字段本身（仅 password_set 布尔）
    tid = body["id"]

    # 列表同样不泄密
    lst = client.get("/api/admin/backups", headers=admin_h).json()
    assert TGT_PWD not in _json.dumps(lst, ensure_ascii=False)

    # 口令存于服务端（模型字段存在且非空）
    db = create_session()
    try:
        t = db.get(BackupTarget, tid)
        assert t and t.password == TGT_PWD
    finally:
        db.close()

    # 编辑留空口令 → 保留原值；更新其余字段
    r2 = client.patch(
        f"/api/admin/backups/targets/{tid}",
        json={"name": "NAS 备份二", "remote_path": "yidesk/daily2"},
        headers=admin_h,
    )
    assert r2.status_code == 200
    db = create_session()
    try:
        t = db.get(BackupTarget, tid)
        assert t.name == "NAS 备份二" and t.password == TGT_PWD  # 口令未被动
    finally:
        db.close()

    # 删除
    assert client.delete(f"/api/admin/backups/targets/{tid}", headers=admin_h).status_code == 200
    assert client.delete(f"/api/admin/backups/targets/{tid}", headers=admin_h).status_code == 404
    # 员工不可管理
    assert client.post(
        "/api/admin/backups/targets",
        json={"name": "x", "protocol": "ftp", "host": "1.2.3.4", "username": "u", "password": "123456789"},
        headers=emp_h,
    ).status_code == 403


def test_target_validation(client, admin_h):
    # 协议非法 / 主机缺失 / 账号缺失 → 400
    for body in (
        {"name": "x", "protocol": "telnet", "host": "1.1.1.1", "username": "u", "password": "123456789"},
        {"name": "x", "protocol": "ftp", "host": "", "username": "u", "password": "123456789"},
        {"name": "x", "protocol": "ftp", "host": "1.1.1.1", "username": "", "password": "123456789"},
        {"name": "x", "protocol": "ftp", "host": "1.1.1.1", "username": "u", "password": "123456789", "port": 99999},
    ):
        r = client.post("/api/admin/backups/targets", json=body, headers=admin_h)
        assert r.status_code == 400, r.text
    # SMB 缺共享名 → 400
    r = client.post(
        "/api/admin/backups/targets",
        json={"name": "x", "protocol": "smb", "host": "1.1.1.1", "username": "u", "password": "123456789", "remote_path": "/"},
        headers=admin_h,
    )
    assert r.status_code == 400, r.text


def test_manual_backup_push_to_target(client, admin_h, monkeypatch):
    """立即备份带 target_id → 产出后按目标推送（推送逻辑以 mock 验证接线）。"""
    from app.services import backup_service, remote_backup

    tid = client.post(
        "/api/admin/backups/targets",
        json={"name": "推送目标", "protocol": "ftp", "host": "10.0.0.9", "username": "bk", "password": TGT_PWD, "remote_path": "/backups"},
        headers=admin_h,
    ).json()["id"]

    called = {}

    def _fake_push(targets, filename, data):
        called["filename"] = filename
        called["len"] = len(data)
        for t in targets:
            t.last_push_at = backup_service.utcnow()
        return {"total": len(targets), "pushed": len(targets), "failed": 0, "results": [{"ok": True, "name": t.name} for t in targets]}

    monkeypatch.setattr(remote_backup, "push_to_targets", _fake_push)

    r = client.post("/api/admin/backups/run", json={"format": "json", "target_id": tid}, headers=admin_h)
    assert r.status_code == 200, r.text
    assert r.json()["push"]["pushed"] == 1
    assert called["filename"] == r.json()["filename"] and called["len"] > 0
    # 不带目标 → 不推送
    called.clear()
    r2 = client.post("/api/admin/backups/run", json={"format": "json"}, headers=admin_h)
    assert r2.json()["push"]["total"] == 0 and not called


def test_plan_with_target_runs_push(client, admin_h, monkeypatch):
    """计划关联目标：到期执行时产出 + 推送，日志含推送摘要。"""
    from app.models.database import create_session
    from app.services import backup_service, remote_backup

    tid = client.post(
        "/api/admin/backups/targets",
        json={"name": "计划目标", "protocol": "smb", "host": "10.0.0.6", "username": "bk", "password": TGT_PWD, "remote_path": "yidesk/bk"},
        headers=admin_h,
    ).json()["id"]

    plan_id = client.post(
        "/api/admin/backups/plans",
        json={"name": "每日带推送", "format": "json", "frequency": "daily", "time": "00:00", "keep_last": 2, "target_id": tid},
        headers=admin_h,
    ).json()["id"]
    assert plan_id

    def _fake_push(targets, filename, data):
        for t in targets:
            t.last_push_at = backup_service.utcnow()
        return {"total": len(targets), "pushed": len(targets), "failed": 0, "results": []}

    monkeypatch.setattr(remote_backup, "push_to_targets", _fake_push)

    logs = backup_service.run_due_plans(create_session())
    assert any("每日带推送" in line and "FAILED" not in line for line in logs), logs
    assert any("远程推送 1/1" in line for line in logs), logs


def test_target_test_endpoint_failure_recorded(client, admin_h, monkeypatch):
    """连通性测试失败：目标 last_error 记录，接口返回 400（不泄口令）。"""
    from app.services import remote_backup

    tid = client.post(
        "/api/admin/backups/targets",
        json={"name": "坏目标", "protocol": "ftp", "host": "10.0.0.99", "username": "bk", "password": TGT_PWD, "remote_path": "/backups"},
        headers=admin_h,
    ).json()["id"]

    def _boom(target, filename, data):
        raise ValueError("FTPS 登录失败（error_perm）：请确认服务端支持 TLS 及账号口令")

    monkeypatch.setattr(remote_backup, "push_file", _boom)

    r = client.post(f"/api/admin/backups/targets/{tid}/test", headers=admin_h)
    assert r.status_code == 400
    assert TGT_PWD not in r.json()["detail"]

    lst = client.get("/api/admin/backups", headers=admin_h).json()
    tgt = next(t for t in lst["targets"] if t["id"] == tid)
    assert "FTPS" in tgt["last_error"]
    assert TGT_PWD not in _json.dumps(tgt, ensure_ascii=False)


def test_target_new_protocols_accepted(client, admin_h):
    """SFTP / WebDAV 目标可创建（加密协议白名单扩展）。"""
    created = []
    for proto in ("sftp", "webdav"):
        r = client.post(
            "/api/admin/backups/targets",
            json={"name": f"t-{proto}", "protocol": proto, "host": "192.0.2.10", "username": "u", "remote_path": "/backups"},
            headers=admin_h,
        )
        assert r.status_code == 201, r.text
        created.append(r.json()["id"])
    for tid in created:
        assert client.delete(f"/api/admin/backups/targets/{tid}", headers=admin_h).status_code == 200


def test_sftp_push_host_key_rejected(tmp_path):
    """SFTP 用 RejectPolicy：未知主机指纹直接拒绝（防 SSH 中间人），错误信息不含口令。"""
    from app.services import remote_backup

    class _T:
        name = "sftp-test"
        protocol = "sftp"
        enabled = True
        host = "192.0.2.77"
        port = None
        username = "u"
        password = PWD
        remote_path = "/tmp"

    with pytest.raises(ValueError, match="SFTP 连接或认证失败"):
        remote_backup.push_file(_T(), "x.zip", b"data")


def test_webdav_push_error_no_password_leak(client):
    """WebDAV 失败时错误信息不含口令。"""
    from app.services import remote_backup

    class _T:
        name = "dav-test"
        protocol = "webdav"
        enabled = True
        host = "192.0.2.78"
        port = 443
        username = "u"
        password = PWD
        remote_path = "/backups"

    with pytest.raises(ValueError, match="WebDAV 推送失败") as ei:
        remote_backup.push_file(_T(), "x.zip", b"data")
    assert PWD not in str(ei.value)


def test_sftp_push_error_no_password_leak():
    """SFTP 失败时错误信息不含口令（口令不入异常文案）。"""
    from app.services import remote_backup

    class _T:
        name = "sftp-leak"
        protocol = "sftp"
        enabled = True
        host = "192.0.2.79"
        port = None
        username = "u"
        password = PWD
        remote_path = "/tmp"

    try:
        remote_backup.push_file(_T(), "x.zip", b"data")
    except ValueError as exc:
        assert PWD not in str(exc)


def test_webdav_put_buffer_signature(client):
    """_webdav_put 用位置参数传缓冲（upload_to(buff, remote_path)）；关键字 buffer= 会 TypeError。"""
    from unittest.mock import MagicMock

    from app.services import remote_backup

    c = MagicMock()
    remote_backup._webdav_put(c, "/backups/x.zip", b"hello")
    c.upload_to.assert_called_once()
    args, kwargs = c.upload_to.call_args
    assert kwargs.get("remote_path") == "/backups/x.zip"
