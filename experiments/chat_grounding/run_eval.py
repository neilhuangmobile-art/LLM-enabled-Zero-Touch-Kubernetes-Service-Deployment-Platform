"""問答實測：登入測試帳號，把 questions.jsonl 每題送到 /api/chat，存下回答（判定由人看，見 results/*.md）。
用法：python -X utf8 run_eval.py <網址> <帳號> <密碼檔>   （密碼放檔案，不寫在指令或程式裡）"""
import json, os, sys, time
import requests

base, user, pw_file = sys.argv[1], sys.argv[2], sys.argv[3]
pw = open(pw_file, encoding="utf-8").read().strip()
here = os.path.dirname(os.path.abspath(__file__))
qs = [json.loads(l) for l in open(os.path.join(here, sys.argv[4] if len(sys.argv) > 4 else "questions.jsonl"), encoding="utf-8") if l.strip()]
s = requests.Session()
r = s.post(base + "/auth/login", data={"username": user, "password": pw}, allow_redirects=False, timeout=30)
assert r.status_code == 302, r.status_code
out_path = os.path.join(here, "results", time.strftime("run_%Y%m%d_%H%M.jsonl"))
os.makedirs(os.path.dirname(out_path), exist_ok=True)
with open(out_path, "w", encoding="utf-8") as f:
    for q in qs:
        time.sleep(2.5)
        t = time.time()
        try:
            d = s.post(base + "/api/chat", json={"message": q["q"], "history": []}, timeout=300).json()
        except Exception as e:
            d = {"error": repr(e)}
        reply = d.get("reply") or d.get("error") or ""
        hit_bad = [w for w in q.get("must_not", []) if w in reply]
        miss = [w for w in q.get("must", []) if w not in reply]
        row = {**q, "sec": round(time.time() - t, 1), "source": d.get("source"), "reply": reply,
               "must_not_hit": hit_bad, "must_missing": miss}
        f.write(json.dumps(row, ensure_ascii=False) + "\n")
        print(json.dumps({"id": q["id"], "source": row["source"], "sec": row["sec"], "bad": hit_bad, "miss": miss},
                         ensure_ascii=False), flush=True)
print(out_path)
