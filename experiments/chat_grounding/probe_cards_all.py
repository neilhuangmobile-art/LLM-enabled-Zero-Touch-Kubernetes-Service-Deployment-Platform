"""回歸題全部（只看答案卡選擇）：印出每題選到的卡，存成 results/cards_<名稱>.json，用來比對改卡前後哪些題目改變（開發用）。"""
import json, os, sys
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))
from core import answer_cards
here = os.path.dirname(os.path.abspath(__file__))
qs = json.load(open(os.path.join(here, "regression_questions.json"), encoding="utf-8"))
out = {}
for a in qs:
    r = answer_cards.answer(a["q"])
    out[a["id"]] = r["card_id"] if r else None
json.dump(out, open(os.path.join(here, "results", f"cards_{sys.argv[1]}.json"), "w", encoding="utf-8"), ensure_ascii=False)
print("done", len(out))
