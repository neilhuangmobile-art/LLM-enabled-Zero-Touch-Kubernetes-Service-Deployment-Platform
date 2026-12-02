"""用 answer_cards.answer（正式的兩段式）跑已看過的 50 題（開發用），印出選到的卡。"""
import json, os, sys
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))
from core import answer_cards
here = os.path.dirname(os.path.abspath(__file__))
for f in ("acceptance_novice.json", "acceptance_novice2.json"):
    for a in json.load(open(os.path.join(here, f), encoding="utf-8")):
        r = answer_cards.answer(a["q"])
        print(a["id"], a["q"], "->", (r["card_id"], r["score"], r["how"]) if r else None, flush=True)
