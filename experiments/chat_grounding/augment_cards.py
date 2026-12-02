"""答案卡問法擴充：用本機 Qwen2.5-3B（llama-server 8771）把每張卡的問法改寫成更多新手說法，存成
core/answer_cards_aug.json。這是對所有卡一起做的資料擴充，不是針對特定題目補（2026-12-02）。
只用來比對問題，不會顯示給使用者；回答內容仍是卡片原文。"""
import json, os, re, sys, urllib.request
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))
from core import answer_cards
from agents.pipeline.schema import tw_terms

URL = "http://127.0.0.1:8771/v1/chat/completions"
SYS = ("你在幫忙整理客服問答。給你幾個使用者問題，請用台灣「完全不懂技術的新手」會講的口語，"
       "另外寫 6 種意思相同、但用字和句型都不一樣的問法。可以很口語、可以有錯字或不完整。"
       "每行一句，不要編號、不要解釋、不要加引號，全部用繁體中文。")


def ask(examples):
    body = json.dumps({"messages": [{"role": "system", "content": SYS},
                                    {"role": "user", "content": "\n".join(examples)}],
                       "temperature": 0.7, "max_tokens": 300}).encode()
    req = urllib.request.Request(URL, data=body, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=120) as r:
        txt = json.loads(r.read())["choices"][0]["message"]["content"]
    out = []
    for line in txt.splitlines():
        line = re.sub(r"^[\s\-*•\d.、)）]+", "", line).strip().strip("「」\"'")
        if 3 <= len(line) <= 40:
            out.append(tw_terms(line))
    return out[:6]


aug = {}
cards = answer_cards.cards()
for i, c in enumerate(cards):
    base = [e for e in c["examples"] if not e.startswith(("what is", "difference"))][:4]
    if not base:
        continue
    try:
        aug[c["id"]] = ask(base)
    except Exception as e:
        print(c["id"], "失敗", e)
    print(i + 1, "/", len(cards), c["id"], aug.get(c["id"]), flush=True)
path = os.path.join(os.path.dirname(answer_cards.__file__), "answer_cards_aug.json")
json.dump(aug, open(path, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print("寫入", path, sum(len(v) for v in aug.values()), "句")
