async (page) => {
  const BASE = "https://msi.tail21b67b.ts.net";
  const QS = [{"id": "h22", "q": "我的服務一直很不穩怎麼辦"}, {"id": "h23", "q": "怎麼省錢"}, {"id": "h24", "q": "謝謝"}, {"id": "h25", "q": "Exit code 137 是什麼意思"}, {"id": "k01", "q": "StatefulSet 是什麼"}, {"id": "k02", "q": "label 跟 selector 是做什麼用的"}, {"id": "k03", "q": "為什麼要用 Service 不直接連 Pod"}, {"id": "k04", "q": "什麼是 sidecar"}, {"id": "k05", "q": "CreateContainerConfigError 是什麼"}, {"id": "k06", "q": "容器重啟後資料會不見嗎"}, {"id": "k07", "q": "what is the difference between a Job and a CronJob"}, {"id": "k08", "q": "festival-cache 正常嗎"}, {"id": "k09", "q": "user-db 有在跑嗎"}, {"id": "k10", "q": "我有幾個服務"}, {"id": "k11", "q": "shop-cache 用什麼映像檔"}, {"id": "k12", "q": "可以設定每週一早上自動跑報表嗎"}, {"id": "k13", "q": "服務壞掉平台會自己修嗎"}, {"id": "k14", "q": "可以把服務退回上一個版本嗎"}, {"id": "k15", "q": "能不能用 ArgoCD 自己管"}, {"id": "k16", "q": "支援 Windows 容器嗎"}, {"id": "k17", "q": "可以開 SSH 進去容器嗎"}, {"id": "k18", "q": "幫我翻譯這句英文 I love you"}, {"id": "k19", "q": "比特幣現在多少錢"}, {"id": "k20", "q": "網站打不開"}, {"id": "k21", "q": "資料庫要怎麼設定才不會掉資料"}, {"id": "k22", "q": "嗨"}, {"id": "k23", "q": "ErrImagePull 怎麼辦"}, {"id": "k24", "q": "DaemonSet 跟 Deployment 差別"}, {"id": "k25", "q": "記憶體要給多少"}, {"id": "m01", "q": "ReplicaSet 是什麼"}];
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