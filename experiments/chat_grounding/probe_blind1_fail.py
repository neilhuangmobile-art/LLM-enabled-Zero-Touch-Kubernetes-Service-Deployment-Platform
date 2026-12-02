"""Gemini 盲測1 不過的題目（已評分、轉為開發題）：印出前幾張候選卡、相似度、P(Yes)。"""
import os, re, sys
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))
from core import answer_cards
from agents.pipeline import llm
qs = ["我只有一個網頁資料夾 可以直接丟上來嗎", "那個pod是什麼意思 吃的嗎", "上面寫要填映象檔 可是我沒有要放圖片欸",
      "欸我的網頁剛剛還可以看 現在點進去變一片白", "如果我電腦關機了 網站還會活著嗎", "副本數調成2是會幫我多備份一份的意思嗎"]
for q in qs:
    hits = answer_cards.match(q, top=8)
    print("==", q)
    for c, s, e in hits[:5]:
        txt = answer_cards._VERDICT_RE.sub(r"\1", c["text"])[:350]
        p = llm.local_yes_prob(answer_cards._JUDGE_SYS, f"問題：{q}\n候選答案：{txt}\n這個候選答案有直接回答問題嗎？") if s >= 0.55 else None
        print("  ", c["id"], round(s, 3), None if p is None else round(p, 2), "|", e)
    r = answer_cards.answer(q)
    print("  ->", r and (r["card_id"], r["score"], r["how"]))
