"""列出回歸題與已看過的驗收題裡，改走「不確定＋最相關卡」（how=hedge）的題目，人工檢查有沒有答非所問（開發用）。"""
import glob, json, os, sys
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))
from core import answer_cards
here = os.path.dirname(os.path.abspath(__file__))
qs = [(a["id"], a["q"]) for a in json.load(open(os.path.join(here, "regression_questions.json"), encoding="utf-8"))]
for f in sorted(glob.glob(os.path.join(here, "acceptance_novice*.json"))):
    qs += [(os.path.basename(f)[18:-5] + ":" + a["id"], a["q"]) for a in json.load(open(f, encoding="utf-8"))]
qs += [("b1", q) for q in ["我只有一個網頁資料夾 可以直接丟上來嗎", "那個pod是什麼意思 吃的嗎", "上面寫要填映象檔 可是我沒有要放圖片欸",
       "欸我的網頁剛剛還可以看 現在點進去變一片白", "如果我電腦關機了 網站還會活著嗎", "副本數調成2是會幫我多備份一份的意思嗎"]]
n = 0
for i, q in qs:
    r = answer_cards.answer(q)
    if r and r["how"] == "hedge" or i == "b1":
        n += 1
        print(i, q, "->", r and (r["card_id"], r["score"], r["how"]), flush=True)
print("total", len(qs), "hedge/b1", n)
