"""hedge 題目：最像那張卡的 P(Yes)、第二名相似度（開發用）。"""
import os, sys
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))
from core import answer_cards
from agents.pipeline import llm
for q in ["支援 GPU 嗎", "支援 IPv6 嗎", "我的網站被攻擊怎麼辦", "可以幫我設定 Redis 叢集模式嗎", "能不能設定 HPA 依 CPU 自動擴縮",
          "每個月大概要花多少", "我想架一個簡單的個人網站要從哪開始", "那個pod是什麼意思 吃的嗎",
          "欸我的網頁剛剛還可以看 現在點進去變一片白", "副本數調成2是會幫我多備份一份的意思嗎"]:
    h = answer_cards.match(q, top=3)
    c, s, e = h[0]
    txt = answer_cards._VERDICT_RE.sub(r"\1", c["text"])[:350]
    p = llm.local_yes_prob(answer_cards._JUDGE_SYS, f"問題：{q}\n候選答案：{txt}\n這個候選答案有直接回答問題嗎？")
    print(q, c["id"], round(s, 3), "p", round(p, 3), "2nd", h[1][0]["id"], round(h[1][1], 3), flush=True)
