"""接收 Playwright 回傳的逐題結果，存成 results/ui_<名稱>.json（只綁 127.0.0.1）。
2026-12-02：加 GET /blind/<名稱>，把盲測題檔交給瀏覽器端的測試程式讀，題目不會出現在測試程式碼或工具輸出裡
（盲測題由 Gemini 出，開發者不看內容）。盲測題路徑用環境變數 BLIND_FILE 指定。"""
import json, os
from http.server import BaseHTTPRequestHandler, HTTPServer

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "results")
os.makedirs(OUT, exist_ok=True)
BLIND = os.environ.get("BLIND_FILE", "")


def _load_blind():
    raw = open(BLIND, "rb").read()
    for enc in ("utf-8-sig", "utf-16", "cp950"):
        try:
            txt = raw.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    # 從聊天介面複製存檔時，可能帶有行尾的反斜線（Markdown 換行）和 HTML 字元編碼（&#x7B; 這類），先還原
    import html, re
    txt = html.unescape(re.sub(r"\\\s*\n", "\n", txt))
    s, e = txt.find("["), txt.rfind("]")
    items = json.loads(txt[s:e + 1])
    return [{"id": str(x.get("id") or f"g{i+1:02d}"), "q": str(x.get("q") or "")} for i, x in enumerate(items) if x.get("q")]


class H(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path.startswith("/blind") and BLIND:
            body = json.dumps(_load_blind(), ensure_ascii=False).encode("utf-8")
            self.send_response(200); self.send_header("Content-Type", "application/json"); self.end_headers()
            self.wfile.write(body)
        else:
            self.send_response(404); self.end_headers()

    def do_POST(self):
        name = os.path.basename(self.path.strip("/")) or "x"
        body = self.rfile.read(int(self.headers.get("Content-Length") or 0)).decode("utf-8")
        json.loads(body)  # 確認是 JSON
        with open(os.path.join(OUT, f"ui_{name}.json"), "w", encoding="utf-8") as f:
            f.write(body)
        self.send_response(200); self.end_headers(); self.wfile.write(b"saved")

    def log_message(self, *a):
        pass


HTTPServer(("127.0.0.1", 5099), H).serve_forever()
