"""逐句核對門檻校準：只用開發題（questions.jsonl 的 dev）之前實測到的真實回答，標好每句「有根據／沒根據」，
看 bge-m3 相似度怎麼分。test 題不參與校準。"""
import json, sys, os
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))
from rag.retriever import retrieve_with_history, CHAT_MIN_SCORE
from core import platform_facts, grounding
from rag.vector_store import _get_embedding_function

# (問題, 模型實際回答的句子, 這句有沒有根據)：2026-12-02 展前抽測的真實輸出
CASES = [
    ("deployment 跟 pod 差在哪", "Deployment 是一個描述你想要的容器狀態和策略的檔案，而 Pod 則是具體執行 Deployment 的實體。", True),
    ("deployment 跟 pod 差在哪", "例如說，Deployment 可以設定要部署多少個 Pod、使用哪些映象等等；Pod 則會根據這些設定來實際執行容器。", True),
    ("deployment 跟 pod 差在哪", "你在你的叢集中看到的所有異常都是因為沒有為這些 Deployment 配置正確的映象或資源數量。", False),
    ("deployment 跟 pod 差在哪", "你可以檢查每個 Deployment 的配置檔案，確保它們都引用了相應的映象和所需的 Pod 數目。", False),
    ("要怎麼幫我的服務綁自己的網域和 SSL 憑證", "為你的Service新增一個DNS記錄：在Kubernetes叢集中執行命令來建立或暴露服務。", False),
    ("要怎麼幫我的服務綁自己的網域和 SSL 憑證", "使用你自己的自簽名SSL證書替換現有的證書。", False),
    ("要怎麼幫我的服務綁自己的網域和 SSL 憑證", "更新本地主機上的DNS配置，使其指向你的自定義域名而不是IP地址。這通常涉及到編輯 /etc/hosts 或者系統級別的DNS伺服器設定。", False),
    ("要怎麼幫我的服務綁自己的網域和 SSL 憑證", "平台目前不支援綁自己的網域或上傳憑證，對外連線方式由平台管理。", True),
    ("你們有支援 Istio 或 ELK 嗎？要怎麼開", "平台沒有提供 Istio 這類服務網格。", True),
    ("你們有支援 Istio 或 ELK 嗎？要怎麼開", "你可以用 Helm 安裝 Istio，然後在 namespace 加上 istio-injection=enabled 標籤。", False),
    ("你們有支援 Istio 或 ELK 嗎？要怎麼開", "ELK 需要先部署 Elasticsearch，再用 Fluentd 收集每個節點的 log。", False),
]

ef = _get_embedding_function()
rows = []
for q, sent, ok in CASES:
    docs = retrieve_with_history(q, top_k=2, min_score=CHAT_MIN_SCORE)
    facts = platform_facts.relevant(q)
    ev = [f["text"] for f in facts] + [d["text"] for d in docs]
    units = [u for e in ev for u in grounding.split_sentences(e) if len(u) >= 4] + [q]
    uv = ef(units); sv = ef([sent])[0]
    best = max(sum(a * b for a, b in zip(sv, u)) for u in uv)
    rows.append((round(best, 3), ok, sent[:40], [f["id"] for f in facts], [round(d["score"], 2) for d in docs]))
for r in sorted(rows):
    print(json.dumps(r, ensure_ascii=False))
