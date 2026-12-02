"""以答案內容判斷，但給模型看的內容拿掉開頭的「可以。／有。／會。」（只影響判斷，不影響顯示）。開發題。"""
import json, os, re, sys
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))
from core import answer_cards
from agents.pipeline import llm
SYS = answer_cards._JUDGE_SYS
VERDICT = re.compile(r"^([^：:]{1,20}[：:])\s*(?:可以|有|會|不行|沒有)[。，,]\s*")
here = os.path.dirname(os.path.abspath(__file__))
qs = ["支援 Windows 容器嗎", "可以用 Kustomize 嗎", "可以用 Terraform 部署嗎", "支援 IPv6 嗎", "能不能用 ArgoCD 自己管",
      "可以開 SSH 進去容器嗎", "可以幫我設定 Redis 叢集模式嗎", "支援 GPU 嗎"]
for f in ("acceptance_novice.json", "acceptance_novice2.json", "acceptance_novice3.json"):
    qs += [a["q"] for a in json.load(open(os.path.join(here, f), encoding="utf-8"))]
for q in qs:
    hits = answer_cards.match(q, top=8)
    if hits and hits[0][1] >= answer_cards.FAST_SCORE:
        print(q, "-> fast", hits[0][0]["id"]); continue
    best = None
    for c, s, e in hits:
        if s < 0.55: continue
        txt = VERDICT.sub(r"\1", c["text"])[:350]
        p = llm.local_yes_prob(SYS, f"問題：{q}\n候選答案：{txt}\n這個候選答案有直接回答問題嗎？")
        if p is None: continue
        if best is None or p * s > best[0]: best = (round(p * s, 3), c["id"], round(p, 2), round(s, 2))
    print(q, "->", best, flush=True)
