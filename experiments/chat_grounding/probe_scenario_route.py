"""情境部署開發題（docs/bench_blind/dev_scenario.jsonl，200 題，調整用）：今天加的問句分流會不會把部署需求改走問答。
changed = _question_first 為 True，或 _intent_guard 會把 deploy 改成 qa（問句、沒有請求、沒有部署需求字樣）。
另外列出回歸題裡符合部署需求字樣的題目（路線會改走意圖判斷）。"""
import json, os, re, sys
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, ROOT)
import web_demo as w
w._session_ns = lambda: "user-zerotouch-demo"
deps = w.k8s_get_deployments("user-zerotouch-demo") or []
w.k8s_get_deployments = lambda ns=None: deps
items = [json.loads(l) for l in open(os.path.join(ROOT, "docs", "bench_blind", "dev_scenario.jsonl"), encoding="utf-8") if l.strip()]
n = 0
for it in items:
    q = it["text"]
    g = w._intent_guard(q, {"action": "deploy", "args": {}})["action"] != "deploy"
    qf = (not g) and w._question_first(q) if "--full" in sys.argv else False
    if g or qf:
        n += 1
        print(it["id"], "guard" if g else "qfirst", "|", q[:70], flush=True)
print("total", len(items), "changed", n)
sys.path.insert(0, os.path.dirname(__file__))
from regression import Q
print("回歸題符合部署需求字樣：", [(a, b) for a, b, *_ in Q if w._DEPLOY_NEED_RE.search(b)])
