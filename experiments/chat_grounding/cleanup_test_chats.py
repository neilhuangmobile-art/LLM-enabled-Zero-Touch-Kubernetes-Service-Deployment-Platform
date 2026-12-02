"""刪掉測試在 zerotouch-demo 留下的對話（標題是測試題目的才刪；11-03 的原始對話保留）。每批測試跑完執行一次。"""
import glob, json, os, sqlite3

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
KEEP = {"chat_1793695393976", "chat_1793695957934", "chat_1793695302728", "chat_1793696221126", "chat_1793701138185"}
here = os.path.dirname(os.path.abspath(__file__))
qs = set()
for f in [os.path.join(here, "regression_questions.json")] + glob.glob(os.path.join(here, "acceptance_novice*.json")) + glob.glob(os.path.join(here, "results", "ui_blind_*.json")):
    for a in json.load(open(f, encoding="utf-8")):
        qs.add(a["q"][:28])
c = sqlite3.connect(os.path.join(ROOT, "data", "workspace.db"))
rows = c.execute("select id, title from chats where owner='zerotouch-demo'").fetchall()
dele = [i for i, t in rows if i not in KEEP and any((t or "").startswith(q) for q in qs)]
c.executemany("delete from chats where owner='zerotouch-demo' and id=?", [(i,) for i in dele])
c.commit()
print("刪除", len(dele), "剩下", c.execute("select count(*) from chats where owner='zerotouch-demo'").fetchone()[0])
