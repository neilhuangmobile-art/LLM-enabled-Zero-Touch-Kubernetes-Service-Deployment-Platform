"""2026-11-30 Healer 盲測（docs/bench_record/2026-11-30_Healer盲測.md）發現的問題的回歸測試。

1. 驗證失敗退回後，同一個修法不能再被自動重做（b01）
2. 調高記憶體後還是 OOMKilled：在上限內再調一次，不直接退回（b01）
3. 啟動太慢被健康檢查重啟：容器剛好是 Running 時也要抓到（b11、b12）
4. 診斷規則：指令路徑不存在 → fix_command；主機名稱查不到 → check_dependencies（b19、b20）
"""
import os
import sys
import time
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace as NS

from kubernetes import client as k8s

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from healer import guard, verify, pod_watcher  # noqa: E402
from healer.diagnose import diagnose_issue  # noqa: E402

remediate_module = sys.modules.get("healer.remediate") or __import__("healer.remediate", fromlist=["x"])


def _deploy(limit="64Mi", request="32Mi", ann=None):
    c = k8s.V1Container(name="app", image="python:3.11-slim",
                        resources=k8s.V1ResourceRequirements(limits={"memory": limit}, requests={"memory": request}))
    return k8s.V1Deployment(
        metadata=k8s.V1ObjectMeta(name="web", namespace="user-a", generation=3, annotations=dict(ann or {})),
        spec=k8s.V1DeploymentSpec(replicas=1, selector=k8s.V1LabelSelector(match_labels={"app": "web"}),
                                  template=k8s.V1PodTemplateSpec(spec=k8s.V1PodSpec(containers=[c]))))


class FakeApps:
    def __init__(self, deploy):
        self.deploy, self.sent = deploy, []

    def read_namespaced_deployment(self, name, ns):
        import copy
        return copy.deepcopy(self.deploy)

    def patch_namespaced_deployment(self, name, ns, body, dry_run=None):
        if not dry_run:
            self.sent.append(body)
            self.deploy = body
        return body

    replace_namespaced_deployment = patch_namespaced_deployment


# ── 1. 失敗過的修法不重做 ─────────────────────────────────────────
def test_failed_fix_mark_and_expiry():
    now = 1_000_000.0
    v = guard.failed_fix_mark({}, "increase_memory", now)
    ann = {guard.ANN_FAILED_FIXES: v}
    assert guard.failed_fix_recent(ann, "increase_memory", now + 60)
    assert not guard.failed_fix_recent(ann, "fix_probe", now + 60)
    assert not guard.failed_fix_recent(ann, "increase_memory", now + guard.FAILED_FIX_HOLD_S + 1)
    # 壞掉的值不會讓 Healer 出錯
    assert not guard.failed_fix_recent({guard.ANN_FAILED_FIXES: "not json"}, "increase_memory")


def test_rollback_records_failed_fix():
    apps = FakeApps(_deploy(limit="128Mi", request="64Mi"))
    snap = verify.snapshot(_deploy())
    r = verify.rollback(apps, {"namespace": "user-a", "deployment": "web", "snapshot": snap,
                               "rollback_allowed": True, "action": "increase_memory"})
    assert r["ok"]
    d = apps.deploy
    assert d.spec.template.spec.containers[0].resources.limits["memory"] == "64Mi"
    assert guard.failed_fix_recent(d.metadata.annotations, "increase_memory")


def test_remediate_refuses_to_repeat_failed_fix(monkeypatch):
    ann = {guard.ANN_FAILED_FIXES: guard.failed_fix_mark({}, "increase_memory")}
    monkeypatch.setattr(remediate_module, "_resolve_owner", lambda issue: {"kind": "Deployment", "name": "web"})
    monkeypatch.setattr(remediate_module, "_deployment_annotations", lambda issue: ann)
    called = []
    monkeypatch.setattr(remediate_module, "_guarded_increase_memory", lambda *a: called.append(1))
    monkeypatch.setitem(remediate_module._ACTION_HANDLERS, "increase_memory", lambda *a: called.append(1))
    # 退回後 Pod 的 reason 變成 CrashLoopBackOff（原本的 bug：key 不同就沒擋住）
    r = remediate_module.remediate({"pod_name": "web-x-y", "namespace": "user-a", "reason": "CrashLoopBackOff"},
                                   {"action": "increase_memory"})
    assert called == [] and r["action"] == "manual_inspect" and r["blocked_action"] == "increase_memory"
    assert "不會再自動重做" in r["message"]


def test_remediate_skips_revert_that_failed_before(monkeypatch):
    ann = {guard.ANN_FAILED_FIXES: guard.failed_fix_mark({}, "revert_recent_change")}
    monkeypatch.setattr(remediate_module, "_resolve_owner", lambda issue: {"kind": "Deployment", "name": "web"})
    monkeypatch.setattr(remediate_module, "_deployment_annotations", lambda issue: ann)
    called = []
    monkeypatch.setattr(remediate_module, "_guarded_revert_recent", lambda issue: called.append(1))
    remediate_module.remediate({"pod_name": "web-x-y", "namespace": "user-a", "reason": "CrashLoopBackOff"},
                               {"action": "manual_inspect"})
    assert called == []


# ── 2. 還是 OOM 就再調一次 ─────────────────────────────────────────
def test_evaluate_marks_oom():
    item = {"due": 0}
    assert verify._final(item, 10, "x", oom=True) == {"state": "fail", "why": "x", "oom": True}
    assert "oom" not in verify._final(item, 10, "x")
    cs = NS(state=NS(terminated=None), last_state=NS(terminated=NS(reason="OOMKilled")))
    assert verify._oom_killed(cs)
    assert not verify._oom_killed(NS(state=NS(terminated=None), last_state=NS(terminated=NS(reason="Error"))))


def _escalate_setup(monkeypatch, deploy):
    apps = FakeApps(deploy)
    monkeypatch.setattr(remediate_module, "_load_k8s_config", lambda: None)
    monkeypatch.setattr(remediate_module.k8s_client, "AppsV1Api", lambda: apps)
    monkeypatch.setattr(remediate_module, "_record_gitops", lambda issue, action: {"ok": True})
    verify.PENDING._items.clear()
    return apps


def test_escalate_memory_bumps_again_and_keeps_original_snapshot(monkeypatch):
    apps = _escalate_setup(monkeypatch, _deploy(limit="128Mi", request="64Mi", ann={guard.ANN_MEMORY_BUMPS: "1"}))
    original = verify.snapshot(_deploy())
    item = {"key": "user-a/web/oom", "namespace": "user-a", "deployment": "web", "action": "increase_memory",
            "snapshot": original, "rollback_allowed": True}
    r = remediate_module.escalate_memory(item, {"state": "fail", "why": "x", "oom": True})
    assert r and r["ok"] and r["details"] == {"old": "128Mi", "new": "256Mi"}
    assert apps.deploy.spec.template.spec.containers[0].resources.limits["memory"] == "256Mi"
    assert apps.deploy.metadata.annotations[guard.ANN_MEMORY_BUMPS] == "2"
    # 之後還是沒好 → 退回到 Healer 動手之前（64Mi），不是 128Mi
    p = verify.PENDING.items()[0]
    assert p["snapshot"] is original
    verify.PENDING._items.clear()


def test_escalate_memory_not_applicable(monkeypatch):
    _escalate_setup(monkeypatch, _deploy(limit="256Mi", ann={guard.ANN_MEMORY_BUMPS: "2"}))
    item = {"key": "k", "namespace": "user-a", "deployment": "web", "action": "increase_memory",
            "snapshot": None, "rollback_allowed": True}
    # 已經調過 2 次 → 不再調，照原本退回
    assert remediate_module.escalate_memory(item, {"state": "fail", "oom": True}) is None
    # 不是 OOM、不是記憶體動作 → 不適用
    assert remediate_module.escalate_memory(item, {"state": "fail"}) is None
    assert remediate_module.escalate_memory({**item, "action": "fix_probe"}, {"state": "fail", "oom": True}) is None
    assert verify.PENDING.items() == []


# ── 3. 被強制結束、反覆重啟（容器剛好是 Running）───────────────────
def _pod(exit_code, reason, restarts, minutes_ago=1):
    fin = datetime.now(timezone.utc) - timedelta(minutes=minutes_ago)
    cs = NS(name="app", restart_count=restarts, state=NS(waiting=None, terminated=None, running=NS()),
            last_state=NS(terminated=NS(reason=reason, exit_code=exit_code, finished_at=fin, message="")))
    return NS(metadata=NS(name="web-x-y", namespace="user-a"), status=NS(phase="Running", container_statuses=[cs]))


def test_probe_killed_running_container_is_reported():
    i = pod_watcher._check_pod(_pod(137, "Error", 3))
    assert i and i["reason"] == "Error" and i["exit_code"] == 137
    assert guard.problem_class(i["reason"]) == "crash"


def test_probe_killed_rules_are_narrow():
    assert pod_watcher._check_pod(_pod(137, "Error", 1)) is None          # 只重啟 1 次
    assert pod_watcher._check_pod(_pod(137, "Error", 3, 30)) is None      # 很久以前
    assert pod_watcher._check_pod(_pod(1, "Error", 5)) is None            # 程式自己結束（等 CrashLoopBackOff）
    assert pod_watcher._check_pod(_pod(137, "OOMKilled", 3))["reason"] == "OOMKilled"   # OOM 走原本那條


# ── 4. 診斷規則 ──────────────────────────────────────────────────
def _diag(message="", logs="", events="", reason="CrashLoopBackOff", exit_code=1):
    return diagnose_issue({"pod_name": "web-x-y", "namespace": "user-a", "container": "app", "reason": reason,
                           "message": message, "logs": logs, "events": events, "exit_code": exit_code,
                           "restart_count": 3}, use_llm=False)


def test_missing_absolute_command_is_fix_command():
    msg = ('failed to create containerd task: failed to create shim task: OCI runtime create failed: runc create failed: '
           'unable to start container process: exec: "/usr/local/bin/start-daemon": stat /usr/local/bin/start-daemon: '
           'no such file or directory: unknown')
    assert _diag(message=msg, reason="RunContainerError", exit_code=128)["action"] == "fix_command"


def test_app_missing_file_is_still_config():
    assert _diag(logs="FileNotFoundError: [Errno 2] No such file or directory: '/etc/app/config.yaml'")["action"] == "create_config"


def test_name_resolution_errors_are_dependency():
    for log in ["socket.gaierror: [Errno -2] Name does not resolve",
                "getaddrinfo EAI_AGAIN postgres-primary",
                "dial tcp: lookup db on 10.96.0.10:53: no such host",
                "ConnectionRefusedError: [Errno 111] Connection refused"]:
        assert _diag(logs="Traceback (most recent call last):\n" + log)["action"] == "check_dependencies", log


# ── 第二次盲測 b10：多副本滾動更新時，舊 Pod 的探針失敗事件不算「修完又壞」──────────
def _vpod(name, created, ready_since):
    t = lambda s: datetime.fromtimestamp(s, tz=timezone.utc)  # noqa: E731
    return NS(metadata=NS(name=name, creation_timestamp=t(created)),
              status=NS(conditions=[NS(type="Ready", status="True", last_transition_time=t(ready_since))],
                        container_statuses=[NS(restart_count=0)]))


def _vdeploy():
    d = _deploy()
    d.status = k8s.V1DeploymentStatus(available_replicas=1, updated_replicas=1, observed_generation=3,
                                      replicas=1, unavailable_replicas=None)
    return d


def _vcore(pods, events):
    from unittest.mock import MagicMock
    core = MagicMock()
    core.list_namespaced_pod.return_value = NS(items=pods)
    core.list_namespaced_event.return_value = NS(items=events)
    return core


def _ev(obj, ts, reason="Unhealthy", msg="Liveness probe failed: connection refused"):
    return NS(reason=reason, message=msg, involved_object=NS(name=obj),
              last_timestamp=datetime.fromtimestamp(ts, tz=timezone.utc), event_time=None)


def test_old_pod_probe_event_during_rollout_is_ignored():
    from unittest.mock import MagicMock
    apps = MagicMock()
    apps.read_namespaced_deployment.return_value = _vdeploy()
    item = {"key": "k", "namespace": "user-a", "deployment": "web", "action": "fix_probe", "snapshot": None,
            "rollback_allowed": True, "fixed_at": 1000.0, "due": 1090.0, "deadline": 1300.0}
    new = _vpod("web-new-1", created=1005, ready_since=1070)
    # 舊版 Pod（修復前建立）在修復後發出 Liveness probe failed：不算
    old = _vpod("web-old-1", created=900, ready_since=950)
    r = verify.evaluate(apps, _vcore([old, new], [_ev("web-old-1", 1050)]), item, now=1200)
    assert r["state"] == "ok", r
    # 新 Pod 發出的一樣要算
    r = verify.evaluate(apps, _vcore([new], [_ev("web-new-1", 1150)]), item, now=1200)
    assert r["state"] == "fail" and "Unhealthy" in r["why"]
