"""試算「模型判斷這張卡有沒有回答到問題」的機率（P(Yes)），看能不能分開對與錯（只用已經看過的題目＝開發用）。"""
import json, os, sys, time
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))
from core import answer_cards
from agents.pipeline import llm

SYS = ("You check a help-desk answer. Given a user's question (in Chinese) and one candidate answer, decide whether "
       "the candidate answer directly answers what the user is asking. Reply with exactly one word: Yes or No.")
here = os.path.dirname(os.path.abspath(__file__))
qs = [a["q"] for f in ("acceptance_novice.json", "acceptance_novice2.json") for a in json.load(open(os.path.join(here, f), encoding="utf-8"))]
for q in qs:
    t = time.time()
    hits = answer_cards.match(q, top=6)
    scored = []
    for c, s, ex in hits:
        p = llm.local_yes_prob(SYS, f"問題：{q}\n候選答案：{c['text'][:350]}\n這個候選答案有直接回答問題嗎？")
        scored.append((round(p or -1, 3), round(s, 3), c["id"]))
    scored.sort(reverse=True)
    print(f"{q} ｜ {scored[:3]} ｜ {time.time()-t:.1f}s", flush=True)
