"""gate 准入入口限流测试。

/gate/{key} 按 IP 限流 20 次/分钟，防密钥遍历。
清理 fixture 保证本测试不与其他 gate 测试（test_gate_key / test_auth_hardening）
共享限流预算，避免执行顺序影响结果。
"""
from __future__ import annotations

import pytest


def _purge_gate_bucket():
    from sqlalchemy import delete

    from app.models.database import create_session
    from app.models.rate_hit import RateHit

    db = create_session()
    try:
        db.query(RateHit).filter(RateHit.bucket.like("gate-entry:%")).delete()
        db.commit()
    finally:
        db.close()


@pytest.fixture(scope="module", autouse=True)
def _clean_gate_rate_bucket():
    _purge_gate_bucket()  # 前置：清除历史预算
    yield
    _purge_gate_bucket()  # 后置：不留残余影响其他测试


def test_gate_entry_rate_limited(client):
    seen = set()
    for i in range(25):
        r = client.get("/gate/probe-" + "key" + str(i))
        seen.add(r.status_code)
        if r.status_code == 429:
            break
    assert 429 in seen
