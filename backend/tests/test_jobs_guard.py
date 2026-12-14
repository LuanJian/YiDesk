"""定时任务运行守护回归：超时告警 + 连续失败升级通知。

覆盖 _run_job 两个分支：
- 单轮耗时超过 soft_limit → warning（调度被拖慢的可见性）
- 连续失败 3 次 → 给全部 staff 升级通知（enqueue 入队）
- 成功一轮后计数清零
"""
from __future__ import annotations

from unittest.mock import patch

from app.jobs import scheduler


def _run(name, func, **kw):
    with patch("app.jobs.scheduler.logger") as log:
        scheduler._run_job(name, func, **kw)
    return log


def test_slow_job_warns():
    import time

    def slow():
        time.sleep(0.05)

    log = _run("demo_slow", slow, soft_limit=0.01)
    assert any("单轮耗时" in str(c) for c in log.warning.call_args_list)


def test_consecutive_failures_alert_after_three():
    def fail():
        raise RuntimeError("boom")

    last = None
    for _ in range(3):
        with patch("app.jobs.scheduler.logger") as log:
            scheduler._run_job("demo_fail", fail)
        last = log.exception.call_args_list

    assert any("demo_fail" in str(c) for c in last)
    assert scheduler._JOB_FAILURES["demo_fail"] == 3
    # 第三轮失败即升级通知（enqueue 入队）；mock session 需可 commit
    from app.services import notify_service

    class _Scalars:
        def all(self):
            return []

    class _Session:
        def scalars(self, *a, **kw):
            return _Scalars()

        def commit(self):
            return None

        def close(self):
            return None

    with patch.object(notify_service, "enqueue_for_users") as enq, patch("app.jobs.scheduler.create_session") as cs:
        cs.return_value = _Session()
        scheduler._run_job("demo_fail", fail)
        assert enq.called


def test_success_resets_failure_count():
    scheduler._JOB_FAILURES["demo_reset"] = 2

    def ok():
        return None

    _run("demo_reset", ok)
    assert "demo_reset" not in scheduler._JOB_FAILURES
