"""判斷方式比較：給模型看「卡片負責回答的問題類型（代表問法）」而不是答案內容。只用開發題（已看過的題目）。"""
import json, os, sys
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))
from core import answer_cards
from agents.pipeline import llm
SYS = ("You match a user's question to a help-desk topic. You are given the user's question (Chinese) and example "
       "questions that one help-desk topic answers. Answer Yes only if the user is asking about the same thing as those "
       "examples; answer No if it is a different subject, even if related words appear. Reply with exactly one word: Yes or No.")
here = os.path.dirname(os.path.abspath(__file__))
qs = ["支援 Windows 容器嗎", "可以用 Kustomize 嗎", "可以用 Terraform 部署嗎", "支援 IPv6 嗎", "能不能用 ArgoCD 自己管",
      "可以開 SSH 進去容器嗎", "可以幫我設定 Redis 叢集模式嗎", "支援 GPU 嗎"]
qs += [a["q"] for f in ("acceptance_novice.json", "acceptance_novice2.json") for a in json.load(open(os.path.join(here, f), encoding="utf-8"))]
for q in qs:
    hits = answer_cards.match(q, top=8)
    best = None
    for c, s, e in hits:
        if s < 0.55: continue
        exs = "；".join(c["examples"][:5])
        p = llm.local_yes_prob(SYS, f"使用者的問題：{q}\n這個主題回答的問題例如：{exs}\n使用者問的是同一件事嗎？")
        if p is None: continue
        if best is None or p * s > best[0]: best = (p * s, c["id"], round(p, 2), round(s, 2))
    print(q, "->", best, flush=True)
