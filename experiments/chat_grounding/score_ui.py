"""評分：python score_ui.py <前綴> [<對照前綴>]   例：score_ui.py new base
讀 results/ui_<前綴>_*.json，用 regression.judge 判定，印出每題結果與總分；有對照時列出「原本過、現在不過」的題目。"""
import glob, json, os, sys
from regression import Q, judge

here = os.path.dirname(os.path.abspath(__file__))
BY_ID = {q[0]: q for q in Q}


def load(prefix):
    out = {}
    for f in glob.glob(os.path.join(here, "results", f"ui_{prefix}_*.json")):
        for r in json.load(open(f, encoding="utf-8")):
            out[r["id"]] = r
    return out


def score(prefix):
    res = load(prefix)
    rows = {}
    for qid, item in BY_ID.items():
        r = res.get(qid)
        ok, why = judge(item, r["reply"]) if r else (False, "沒有結果")
        rows[qid] = (ok, why, (r or {}).get("reply", ""))
    return rows


if __name__ == "__main__":
    a = score(sys.argv[1])
    b = score(sys.argv[2]) if len(sys.argv) > 2 else None
    for qid, (ok, why, reply) in a.items():
        mark = "過" if ok else "不過"
        extra = ""
        if b is not None:
            extra = "（對照：" + ("過" if b[qid][0] else "不過") + "）"
        if not ok or "-v" in sys.argv:
            print(f"{qid} {mark}{extra} {BY_ID[qid][1]} ｜ {why} ｜ {reply[:120]!r}")
    n = len(a); p = sum(1 for v in a.values() if v[0])
    print(f"\n{sys.argv[1]}：{p}/{n} 過")
    if b is not None:
        pb = sum(1 for v in b.values() if v[0])
        print(f"{sys.argv[2]}：{pb}/{n} 過")
        reg = [k for k in a if b[k][0] and not a[k][0]]
        print("原本過、現在不過：", reg or "無")
