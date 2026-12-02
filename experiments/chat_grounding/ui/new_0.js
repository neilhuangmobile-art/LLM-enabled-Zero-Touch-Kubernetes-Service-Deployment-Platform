async (page) => {
  const BASE = "https://msi.tail21b67b.ts.net";
  const QS = [{"id": "d01", "q": "我想建立一個遊戲100人玩，要如何設定規格"}, {"id": "d02", "q": "我要做一個線上商店，大概 500 人會用，需要多少資源"}, {"id": "d03", "q": "我想架一個聊天室給全班 40 人用，要怎麼弄"}, {"id": "d04", "q": "你們有支援 Istio 或 ELK 嗎？要怎麼開"}, {"id": "d05", "q": "要怎麼幫我的服務綁自己的網域和 SSL 憑證"}, {"id": "d06", "q": "abc-payment 現在狀態怎麼樣"}, {"id": "d07", "q": "shop-web 現在有幾個副本在跑"}, {"id": "d08", "q": "demo-oom1 最近有沒有出問題"}, {"id": "d09", "q": "deployment 跟 pod 差在哪"}, {"id": "t01", "q": "什麼是 ConfigMap"}, {"id": "t02", "q": "Service 是做什麼用的"}, {"id": "t03", "q": "PVC 是什麼"}, {"id": "t04", "q": "CrashLoopBackOff 是什麼意思"}, {"id": "t05", "q": "OOMKilled 要怎麼處理"}, {"id": "t06", "q": "ImagePullBackOff 通常是什麼原因"}, {"id": "t07", "q": "副本數設多一點有什麼好處"}, {"id": "t08", "q": "signup-site 現在怎麼樣"}, {"id": "t09", "q": "festival-web 有在跑嗎"}, {"id": "t10", "q": "payment-gateway 是不是壞了"}, {"id": "t11", "q": "我現在有哪些服務"}, {"id": "t12", "q": "可以設定白天多開幾個、晚上少開嗎"}, {"id": "t13", "q": "可以預約明天再部署嗎"}, {"id": "t14", "q": "平台有監控 CPU 和記憶體的畫面嗎"}, {"id": "t15", "q": "可以直接上傳 docker-compose 檔嗎"}, {"id": "t16", "q": "服務沒人用的時候會自動關掉嗎"}, {"id": "t17", "q": "可以用 Helm chart 安裝嗎"}, {"id": "t18", "q": "能不能一次部署前端、後端和資料庫三個服務"}, {"id": "t19", "q": "可以設定 NetworkPolicy 限制連線嗎"}, {"id": "t20", "q": "支援 GPU 嗎"}, {"id": "t21", "q": "有沒有自動備份資料庫的功能"}];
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