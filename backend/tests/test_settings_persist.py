"""设置页三渠道（邮件 / PushPlus / 监控告警）保存写回 config.yaml 的回归测试。

背景：此前三个 PUT 只改内存，服务重启后回到文件值（文档与实现不符）。
修复后：保存即写回 config.yaml（行级段编辑，保留其余内容与注释），
内存与文件一致；写失败（文件不可写）返回 500 而不静默分叉。
"""
from __future__ import annotations

import os
from pathlib import Path

import pytest
import yaml


_BODY = (
    "# 顶部注释保留\n"
    "mail:\n"
    "  enabled: false\n"
    "  # 邮件注释保留\n"
    "  smtp_host: \"smtp.old.example.com\"\n"
    "  smtp_port: 465\n"
    "  username: \"old-user\"\n"
    "  password: \"old-pass\"\n"
    "  use_tls: true\n"
    "  from_addr: \"\"\n"
    "  kinds_unmanaged: keep-me\n"
    "pushplus:\n"
    "  enabled: false\n"
    "  token: \"\"\n"
    "  template: \"html\"\n"
    "  api_url: \"https://www.pushplus.plus/send\"\n"
    "  channels: [\"wechat\"]\n"
    "  option: \"\"\n"
    "  kinds: [\"urgent\", \"sla\"]\n"
    "alerts:\n"
    "  enabled: false\n"
    "  token: \"\"\n"
    "  category: \"网络故障\"\n"
    "  auto_close_on_resolve: true\n"
)


@pytest.fixture
def cfg_file(tmp_path, monkeypatch):
    """独立 config.yaml：mail / pushplus / alerts 三段带未管理键与注释。

    JWT 密钥沿用 conftest 的测试配置（否则 admin_headers 的令牌验不过）。
    """
    import yaml as _yaml

    conftest_cfg = Path(os.environ["ITOPS_CONFIG"])
    jwt_secret = str(_yaml.safe_load(conftest_cfg.read_text(encoding="utf-8")).get("jwt_secret") or "")
    path = tmp_path / "config.yaml"
    # 密钥直接内联（yaml.dump 对 {{ 开头的字符串会输出 ... 文档结束符）
    path.write_text(
        "jwt_secret: " + jwt_secret + "\n" + _BODY,
        encoding="utf-8",
    )
    monkeypatch.setenv("ITOPS_CONFIG", str(path))
    # 会话级 client 可能已用默认路径初始化过配置缓存，强制重载走本文件
    from app.core.config import reset_config

    reset_config()
    yield path
    for key in ("ITOPS_CONFIG", "ITOPS_JWT_SECRET"):
        os.environ.pop(key, None)


def _raw(path: Path) -> dict:
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def test_mail_config_persists_to_file(cfg_file, client, admin_headers):
    from app.core.config import get_config, reset_config

    r = client.put(
        "/api/admin/mail-config",
        json={
            "enabled": True, "smtp_host": "smtp.new.example.com", "smtp_port": 587,
            "username": "new-user", "password": "new-pass",
            "use_tls": False, "from_addr": "help@example.com",
        },
        headers=admin_headers,
    )
    assert r.status_code == 200, r.text
    mail = _raw(cfg_file)["mail"]
    assert mail["enabled"] is True
    assert mail["smtp_host"] == "smtp.new.example.com"
    assert mail["smtp_port"] == 587
    assert mail["username"] == "new-user"
    assert mail["password"] == "new-pass"
    assert mail["use_tls"] is False
    assert mail["from_addr"] == "help@example.com"
    # 未管理的键与注释原样保留
    assert mail["kinds_unmanaged"] == "keep-me"
    text = cfg_file.read_text(encoding="utf-8")
    assert "# 邮件注释保留" in text and "# 顶部注释保留" in text
    # 重载后内存与文件一致（模拟重启）
    reset_config()
    cfg = get_config().mail
    assert cfg.enabled is True and cfg.smtp_host == "smtp.new.example.com" and cfg.password == "new-pass"


def test_pushplus_config_persists_to_file(cfg_file, client, admin_headers):
    r = client.put(
        "/api/admin/pushplus-config",
        json={
            "enabled": True, "token": "pp" + "-persist-token-0001", "template": "txt",
            "api_url": "https://www.pushplus.plus/send", "channels": ["wechat", "qq"],
            "option": "", "kinds": ["urgent", "sla", "status_change"],
        },
        headers=admin_headers,
    )
    assert r.status_code == 200, r.text
    pp = _raw(cfg_file)["pushplus"]
    assert pp["enabled"] is True
    assert pp["token"] == "pp" + "-persist-token-0001"
    assert pp["channels"] == ["wechat", "qq"]
    assert pp["kinds"] == ["urgent", "sla", "status_change"]
    from app.core.config import get_config, reset_config

    reset_config()
    cfg = get_config().pushplus
    assert cfg.enabled is True and cfg.channels == ["wechat", "qq"]


def test_alerts_config_persists_to_file(cfg_file, client, admin_headers):
    token = "alert" + "-persist-token-0001"
    r = client.put(
        "/api/admin/alerts-config",
        json={"enabled": True, "token": token, "category": "网络故障", "auto_close_on_resolve": False},
        headers=admin_headers,
    )
    assert r.status_code == 200, r.text
    alerts = _raw(cfg_file)["alerts"]
    assert alerts["enabled"] is True
    assert alerts["token"] == token
    assert alerts["auto_close_on_resolve"] is False
    from app.core.config import get_config, reset_config

    reset_config()
    cfg = get_config().alerts
    assert cfg.enabled is True and cfg.token == token


def test_mail_config_write_failure_reports_error(cfg_file, client, admin_headers, monkeypatch):
    """文件不可写时返回 500，不静默让内存与文件分叉。"""
    from app.core.config import get_config

    def refuse(*a, **kw):
        raise OSError("disk full")

    monkeypatch.setattr(Path, "write_text", refuse)
    cfg = get_config().mail
    cfg.enabled = True  # 先让内存改动发生
    r = client.put(
        "/api/admin/mail-config",
        json={
            "enabled": True, "smtp_host": "smtp.x.example.com", "smtp_port": 465,
            "username": "u", "password": "p", "use_tls": True, "from_addr": "",
        },
        headers=admin_headers,
    )
    assert r.status_code == 500
    assert "config.yaml" in r.json()["detail"]


def test_persist_section_appends_missing_section(cfg_file, monkeypatch):
    """段不存在时追加到文件末尾（此前未覆盖的分支）。"""
    from app.core.config import _persist_section

    # 文件里删掉 alerts 段，模拟「config.yaml 里没有这一段」
    text = cfg_file.read_text(encoding="utf-8")
    start = text.index("alerts:\n")
    cfg_file.write_text(text[:start].rstrip("\n") + "\n", encoding="utf-8")

    _persist_section("alerts", {"enabled": True, "token": "alert" + "-append-0001", "category": "网络故障", "auto_close_on_resolve": True})
    alerts = _raw(cfg_file)["alerts"]
    assert alerts["enabled"] is True
    assert alerts["token"] == "alert" + "-append-0001"
    # 追加在文件末尾，其余内容不受影响
    assert _raw(cfg_file)["mail"]["kinds_unmanaged"] == "keep-me"
    assert cfg_file.read_text(encoding="utf-8").rstrip("\n").endswith("auto_close_on_resolve: true")
