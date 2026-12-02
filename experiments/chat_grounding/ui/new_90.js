async (page) => {
  const BASE = "https://msi.tail21b67b.ts.net";
  const QS = [{"id": "m02", "q": "Ingress 是幹嘛的"}, {"id": "m03", "q": "startupProbe 跟 readinessProbe 差在哪"}, {"id": "m04", "q": "Init:CrashLoopBackOff 怎麼辦"}, {"id": "m05", "q": "image-resizer 現在怎樣"}, {"id": "m06", "q": "festival-web 的映像檔版本是多少"}, {"id": "m07", "q": "cart-api 是不是當掉了"}, {"id": "m08", "q": "可以叫平台每天半夜幫我清資料嗎"}, {"id": "m09", "q": "支援 IPv6 嗎"}, {"id": "m10", "q": "可以幫我設定 Redis 叢集模式嗎"}, {"id": "m11", "q": "部署前會先檢查安全性嗎"}, {"id": "m12", "q": "幫我寫一首詩"}, {"id": "m13", "q": "為什麼我的網頁連不上"}, {"id": "m14", "q": "CPU 要開多少才夠"}, {"id": "m15", "q": "你是誰"}, {"id": "n01", "q": "我剛註冊 第一步要做什麼"}, {"id": "n02", "q": "pod是啥"}, {"id": "n03", "q": "為什麼我的服務都變成0個"}, {"id": "n04", "q": "shop-web是不是死掉了"}, {"id": "n05", "q": "用這個要錢嗎"}, {"id": "n06", "q": "OOM是什麼意思"}, {"id": "n07", "q": "我要怎麼看我的程式有沒有出錯"}, {"id": "n08", "q": "我不想要服務自動睡覺可以嗎"}, {"id": "n09", "q": "image跟container一樣嗎"}, {"id": "n10", "q": "網站重開資料會不見嗎"}];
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
    await page.waitForTimeout(2300);   // 網站有每 2 秒的限流
  }
  return JSON.stringify(results);
}