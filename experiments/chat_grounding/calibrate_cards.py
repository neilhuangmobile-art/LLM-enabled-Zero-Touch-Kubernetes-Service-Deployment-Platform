"""答案卡門檻校準：回歸題組每題最像的卡和分數（只用回歸題組＝開發用；最後驗收用沒看過的題目）。"""
import os, sys
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))
from regression import Q
from core import answer_cards
for qid, q, kind, *_ in Q:
    h = answer_cards.match(q)
    (c1, s1, e1), (c2, s2, _) = h[0], h[1]
    print(f"{qid}\t{kind}\t{s1:.3f}\t{c1['id']}\t{s2:.3f}\t{c2['id']}\t{q}\t<- {e1}")
