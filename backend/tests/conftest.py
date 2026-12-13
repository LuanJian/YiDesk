"""pytest 配置：独立测试库 + 测试配置文件（必须在导入 app 之前设置）。"""
from __future__ import annotations

import os
import pathlib
import socket
import tempfile

_TMP = pathlib.Path(tempfile.mkdtemp(prefix="itops-helpdesk-test-"))
_CFG = _TMP / "config.yaml"
_CFG.write_text(
    "app_name: IT运维工单台(测试)\n"
    f"database_url: sqlite:///{_TMP / 'test.db'}\n"
    "jwt_secret: test-jwt-secret-for-itops-helpdesk-unit-tests\n"
    "admin_username: admin\n"
    "admin_password: admin123\n"
    "public_base_url: http://test.local:8300\n",
    encoding="utf-8",
)
os.environ["ITOPS_CONFIG"] = str(_CFG)

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402


@pytest.fixture(scope="session")
def client():
    from app.main import app

    with TestClient(app) as c:
        yield c


@pytest.fixture
def closed_loopback_port() -> int:
    """已绑定但从不监听的回环端口：连接一定被拒绝，用例运行期间也不会被别的进程占用。

    探活类用例用它替代「127.0.0.1 的 9100/631/80/443/22 等端口无人监听」这种依赖主机的假设
    （云端主机的 22 端口通常有 sshd）。
    """
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    try:
        yield sock.getsockname()[1]
    finally:
        sock.close()


def _login(client: TestClient, username: str, password: str) -> dict:
    r = client.post("/api/auth/login", json={"username": username, "password": password})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['token']}"}


@pytest.fixture(scope="session")
def admin_headers(client) -> dict:
    return _login(client, "admin", "admin123")


@pytest.fixture(scope="session")
def engineer_headers(client, admin_headers) -> dict:
    # 账号规则：用户名仅字母数字且 >4 字符；密码 >8 字符
    r = client.post(
        "/api/users",
        json={"username": "eng01", "name": "工程师一号", "role": "engineer", "password": "eng123456", "department": "IT部"},
        headers=admin_headers,
    )
    assert r.status_code == 201, r.text
    return _login(client, "eng01", "eng123456")


@pytest.fixture(scope="session")
def employee_headers(client, admin_headers) -> dict:
    r = client.post(
        "/api/users",
        json={"username": "emp01", "name": "员工一号", "role": "employee", "password": "emp123456", "department": "业务部"},
        headers=admin_headers,
    )
    assert r.status_code == 201, r.text
    return _login(client, "emp01", "emp123456")
