"""改寫問法的一致性篩選：保留的條件是
1. 跟自己那張卡的原始問法最像的分數 ≥ 0.75（意思沒跑掉）
2. 在所有卡的原始問法裡，最像的是自己那張卡（不會跟別張卡搶）
3. 至少 5 個字、沒有簡體或粵語常見字
不符合的丟掉。結果覆寫 core/answer_cards_aug.json，並印出丟掉的句子供檢查。"""
import json, os, re, sys
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))
from core import answer_cards
from rag.vector_store import _get_embedding_function

path = os.path.join(os.path.dirname(answer_cards.__file__), "answer_cards_aug.json")
aug = json.load(open(path, encoding="utf-8"))
ef = _get_embedding_function()
cards = answer_cards.cards()
owners, texts = [], []
for c in cards:
    for e in c["examples"]:
        owners.append(c["id"]); texts.append(e)
V = ef(texts)
BAD_CHARS = re.compile(r"係|啲|咁|嘅|冇|显|么|这|说|们|为|会|没|对")
kept, dropped = {}, []
for cid, sents in aug.items():
    keep = []
    for s in sents:
        if len(s) < 5 or BAD_CHARS.search(s):
            dropped.append((cid, s, "字數或用字")); continue
        v = ef([s])[0]
        sims = [sum(a * b for a, b in zip(v, u)) for u in V]
        own = max(x for x, o in zip(sims, owners) if o == cid)
        best_owner = owners[max(range(len(sims)), key=lambda i: sims[i])]
        if own < 0.75 or best_owner != cid:
            dropped.append((cid, s, f"own={own:.2f} best={best_owner}")); continue
        keep.append(s)
    kept[cid] = keep
json.dump(kept, open(path, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print("保留", sum(len(v) for v in kept.values()), "句；丟掉", len(dropped), "句")
for d in dropped:
    print("丟掉", d)
