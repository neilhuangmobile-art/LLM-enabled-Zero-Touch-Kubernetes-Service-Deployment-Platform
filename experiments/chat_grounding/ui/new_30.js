async (page) => {
  const BASE = "https://msi.tail21b67b.ts.net";
  const QS = [{"id": "t22", "q": "台北今天天氣如何"}, {"id": "t23", "q": "AWS EKS 跟 GKE 哪個比較便宜"}, {"id": "t24", "q": "幫我寫一段 Python 排序程式"}, {"id": "t25", "q": "我的網站很慢怎麼辦"}, {"id": "t26", "q": "要怎麼讓我的服務更安全"}, {"id": "t27", "q": "部署要花多少錢"}, {"id": "t28", "q": "你好"}, {"id": "t29", "q": "image-resizer 用的是什麼映像檔"}, {"id": "t30", "q": "最近有哪個服務被自動修復過"}, {"id": "h01", "q": "namespace 是什麼"}, {"id": "h02", "q": "什麼是 rolling update"}, {"id": "h03", "q": "Secret 跟 ConfigMap 有什麼不同"}, {"id": "h04", "q": "requests 和 limits 差在哪"}, {"id": "h05", "q": "Pod 一直 Pending 是為什麼"}, {"id": "h06", "q": "Evicted 是什麼狀況"}, {"id": "h07", "q": "what is a liveness probe"}, {"id": "h08", "q": "shop-api 掛了嗎"}, {"id": "h09", "q": "report-worker 狀態"}, {"id": "h10", "q": "order-service 還好嗎"}, {"id": "h11", "q": "列出我的服務"}, {"id": "h12", "q": "demo-oom1 重啟幾次了"}, {"id": "h13", "q": "可以讓服務每天晚上自動少開幾個嗎"}, {"id": "h14", "q": "有提供週報嗎"}, {"id": "h15", "q": "手機可以收到通知嗎"}, {"id": "h16", "q": "可以接我自己的 k8s 叢集嗎"}, {"id": "h17", "q": "可以用 Kustomize 嗎"}, {"id": "h18", "q": "能不能設定 HPA 依 CPU 自動擴縮"}, {"id": "h19", "q": "可以用 Terraform 部署嗎"}, {"id": "h20", "q": "推薦我一家好吃的拉麵"}, {"id": "h21", "q": "Docker Swarm 跟 Kubernetes 哪個好"}];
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