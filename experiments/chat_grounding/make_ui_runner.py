"""產生 Playwright 在網站介面上逐題送出的程式（每題開新對話、等回覆穩定後抓整段回覆文字），
結果 POST 給 collector.py（127.0.0.1:5099）存成 results/ui_<名稱>.json。
用法：python make_ui_runner.py <網址> <起> <迄> <輸出.js> <名稱>
（登入要先在瀏覽器完成；這裡不放帳號密碼）"""
import json, os, sys

here = os.path.dirname(os.path.abspath(__file__))
base, start, end, out, name = sys.argv[1], int(sys.argv[2]), int(sys.argv[3]), sys.argv[4], sys.argv[5]
qs = json.load(open(os.path.join(here, sys.argv[6] if len(sys.argv) > 6 else "regression_questions.json"), encoding="utf-8"))[start:end]
TEMPLATE = r"""async (page) => {
  const BASE = __BASE__;
  const QS = __QS__;
  const NAME = __NAME__;
  if (!page.url().startsWith(BASE)) { await page.goto(BASE + '/'); }
  const results = [];
  for (const item of QS) {
    await page.getByRole('button', { name: '新對話' }).click();
    await page.waitForTimeout(400);
    const box = page.getByRole('textbox', { name: '輸入訊息' });
    await box.fill(item.q);
    await box.press('Enter');
    const t0 = Date.now();
    let last = '', stable = 0, text = '';
    while (Date.now() - t0 < 120000) {
      await page.waitForTimeout(700);
      text = await page.evaluate(() => {
        const msgs = document.getElementById('chat-messages');
        if (!msgs) return '';
        const kids = Array.from(msgs.children);
        let idx = -1;
        kids.forEach((k, i) => { if (k.classList.contains('user')) idx = i; });
        const typing = !!document.getElementById('typing-indicator');
        const after = kids.slice(idx + 1).filter(k => k.id !== 'typing-indicator').map(k => k.innerText.trim()).join('\n---\n');
        return (typing ? '__TYPING__' : '') + after;
      });
      if (text && !text.startsWith('__TYPING__') && text === last) { stable++; if (stable >= 2) break; } else { stable = 0; }
      last = text;
    }
    results.push({ id: item.id, q: item.q, reply: text.replace('__TYPING__', ''), ms: Date.now() - t0 });
    await page.waitForTimeout(4000);   // 網站有每 2 秒的限流（意圖判斷＋問答算兩次）
  }
  const r = await page.request.post('http://127.0.0.1:5099/' + NAME, { data: JSON.stringify(results), headers: { 'Content-Type': 'application/json' } });
  return NAME + ' ' + results.length + ' 題，' + (await r.text());
}"""
js = (TEMPLATE.replace("__BASE__", json.dumps(base))
      .replace("__QS__", json.dumps(qs, ensure_ascii=False))
      .replace("__NAME__", json.dumps(name)))
open(out, "w", encoding="utf-8").write(js)
print(out, len(qs))
