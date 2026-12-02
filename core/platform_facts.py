"""平台能做什麼、不能做什麼：問答的唯一事實來源（2026-12-02）。

為什麼有這個檔：展前問答抽測 9 題有 6 題出問題，根本原因之一是「模型不知道這個平台有什麼功能」，
被問到網域、ELK、Istio 時只能用一般 K8s 常識編步驟（改 /etc/hosts、自簽憑證）。
內容依 README「系統功能簡介」「已知限制」與程式實際行為整理；README 改了這裡也要跟著改。

每一條是一段可以直接給使用者看的話，用途有兩個：
1. 問題明確對到某一條（關鍵字命中）→ 直接回這段話，不經過模型（抽取式回答，不可能編造）。
2. 其他問題 → 挑最相關的幾條放進 [平台功能] 給模型當根據，回覆再經 core/grounding 逐句核對。
"""
from __future__ import annotations

import re
from typing import Dict, List

# supported: True 有、False 沒有、"partial" 部分
FACTS: List[Dict] = [
    # ── 有的功能 ─────────────────────────────────────────────
    {"id": "deploy_chat", "supported": True,
     "kw": r"怎麼部署|如何部署|要怎麼上線",
     "text": "部署：可以部署常見的開源軟體（平台的軟體目錄有 77 套，例如 nginx、WordPress、MySQL、PostgreSQL、Redis），也可以部署你自己打包好的映像檔。直接在對話裡說要部署什麼，例如「幫我部署 WordPress」或「幫我部署 nginx 網站，port 80」。平台會產生部署單，"
             "經過安全、成本、效能三項審查和試跑驗證，你確認後才部署。不用自己寫 YAML。"},
    {"id": "import", "supported": True,
     "kw": r"docker[- ]?compose|compose\s*檔|上傳.{0,6}(?:yaml|yml|設定檔)|匯入",
     "text": "匯入設定檔：可以。可以上傳 docker-compose 檔或 Kubernetes YAML，平台會轉成部署單，一樣經過審查、確認後才部署。"
             "compose 檔裡有好幾個服務時，會逐一列出讓你確認。"},
    {"id": "manage", "supported": True,
     "kw": r"調整副本|改副本|更新映像檔|換版本|回到上一(?:個)?版(?:本)?|退回上一(?:個)?版(?:本)?|刪除服務|rollback",
     "text": "服務管理：可以。「我的服務」頁可以看每個服務的狀態、最近的 log 和事件，也可以調整副本數、更新映像檔、回到上一版或刪除。"
             "也可以在對話裡直接說，例如「把 shop-web 調成 3 個」，平台會先顯示確認畫面。"},
    {"id": "cron", "supported": True,
     "kw": r"定時執行|每天.{0,6}(?:跑|執行)|每小時|排程工作|cron",
     "text": "定時執行：可以。每天、每週或每小時要自動跑的程式（例如每天早上抓資料、每週清資料），在對話裡說清楚時間，平台會部署成定時執行的工作，以台灣時間計算，"
             "間隔至少 5 分鐘、每次最多執行 1 小時。"},
    {"id": "healer", "supported": True,
     "kw": r"自動修復|healer|壞了會自己修|自己修好",
     "text": "自動修復（Healer）：會。平台每 30 秒掃描一次服務。記憶體不夠會調高記憶體上限、映像檔拉不下來會退回上一版、"
             "健康檢查太早會加長等待時間、一直重啟會重建 Pod；連不上資料庫、缺設定檔、權限不足這類問題不會動手，只通知原因和建議。"
             "每次處理都會記錄並推播到手機。"},
    {"id": "time_scale", "supported": True,
     "kw": r"白天.{0,10}晚上|晚上.{0,10}白天|分時|時段.{0,6}(?:副本|擴縮)|自動擴縮|擴縮",
     "text": "分時擴縮：可以。可以說「shop-web 白天 3 個、晚上 1 個」，平台會照時段自動調整副本數。"
             "累積 7 天流量後，平台也會建議時段，按「套用」才生效。"},
    {"id": "sleep", "supported": True,
     "kw": r"休眠|睡眠|沒人用.{0,8}(?:關|停|省)|閒置|自動關掉|喚醒",
     "text": "閒置休眠：服務很久沒人連線時，平台會自動降到 0 個副本省資源（不是壞掉），有人連進來再自動喚醒，大約 30 秒到 1 分鐘。"
             "不想被休眠可以說「shop-web 不要休眠」。"},
    {"id": "schedule", "supported": True,
     "kw": r"預約|明天.{0,8}部署|行事曆|指定時間",
     "text": "預約任務：可以。「明天早上 9 點幫我部署 xxx」會變成預約任務並顯示在行事曆上。時間到時平台會先提醒，你確認後才執行。"},
    {"id": "monitor", "supported": True,
     "kw": r"監控|cpu|記憶體用量|資源用量|prometheus|grafana|儀表板",
     "text": "監控：有。資源總覽頁顯示叢集和每個服務的 CPU、記憶體用量，資料來自叢集裡的 Prometheus，也可以打開 Grafana 看更細的圖表。"},
    {"id": "report", "supported": True,
     "kw": r"報告|週報|月報|整理.{0,6}狀況",
     "text": "分析報告：有。說「幫我整理這週的狀況」會產生報告，內容有部署、問題、自動修復次數，可以下載 PDF。每週一早上 9 點也會自動產生上週報告。"},
    {"id": "mobile", "supported": True,
     "kw": r"手機|推播|通知",
     "text": "手機版：有。用手機打開平台會進入手機監控版，可以看服務狀態、資源用量和修復紀錄，但不能部署或修改。加到主畫面後可以收推播。"},
    {"id": "cost", "supported": True,
     "kw": r"(?:部署|服務|平台|網站|副本|開|跑|用).{0,8}多少錢|費用|成本|預算|省錢",
     "text": "費用：部署單會依公有雲牌價粗估每月費用；描述使用人數和活動天數時，平台會推算需要的規格並估算能省多少。"
             "實際金額要看部署單上的規格，部署時才算得出來。"},
    {"id": "isolation", "supported": True,
     "kw": r"別人.{0,6}(?:看到|改)|隔離|資源配額|quota",
     "text": "帳號隔離：每個帳號有自己的命名空間和資源配額，只看得到、也只改得到自己的服務。"},
    {"id": "own_cluster", "supported": True,
     "kw": r"自己的.{0,8}(?:叢集|cluster)|自帶叢集|接上?.{0,8}(?:叢集|cluster)|flux",
     "text": "自帶叢集：可以。有自己 Kubernetes 叢集的人可以用一行安裝指令接上平台。平台不連進客戶叢集，變更寫成 Git 紀錄，由叢集裡的 Flux 拉取套用。"},
    {"id": "storage", "supported": True,
     "kw": r"資料.{0,4}保存|保存資料|永久保存|pvc|持久",
     "text": "保存資料：沒有設定保存的話，服務重新啟動後容器裡的資料會不見。部署時說「資料要保存」，平台會自動建立保存空間（PVC），之後重新啟動資料也還在。"},
    {"id": "security_check", "supported": True,
     "kw": r"安全|資安|特權",
     "text": "安全：部署前會檢查特權模式、掛載主機目錄、以系統管理員身分執行這類危險設定，太危險的會擋下；"
             "密碼會存成 Secret，太簡單的密碼會提醒你改。"},
    # ── 沒有／部分支援 ─────────────────────────────────────────
    {"id": "one_service", "supported": "partial",
     "kw": r"一次.{0,8}(?:部署|開).{0,12}(?:多個|幾個|三個|兩個|前端.{0,6}後端)|前端.{0,8}後端.{0,8}資料庫",
     "text": "一次只能部署一個服務：前端、後端、資料庫要分開部署，一個一個跟我說。例外是上傳 docker-compose 檔，可以一次列出多個服務逐一確認。"},
    {"id": "no_domain", "supported": False,
     "kw": r"網域|域名|domain|ssl|tls|憑證|證書|ingress|cert-?manager",
     "text": "自訂網域和 SSL 憑證：平台目前不支援綁自己的網域或上傳憑證，對外連線方式由平台管理，上傳的 YAML 裡如果有 Ingress 也不會套用。"
             "服務部署完成後，部署結果和「我的服務」會顯示連線方式。"},
    {"id": "no_mesh", "supported": False,
     "kw": r"istio|service\s*mesh|服務網格|linkerd",
     "text": "服務網格：平台沒有提供 Istio 這類服務網格。同一個帳號裡的服務可以直接用服務名稱互相連線（例如 http://shop-api:3000）。"},
    {"id": "no_elk", "supported": False,
     "kw": r"(?<![a-z])elk(?![a-z])|kibana|logstash|fluentd|fluent\s*bit|loki|集中.{0,4}(?:log|日誌)|日誌系統",
     "text": "集中式 log：平台沒有提供 ELK 這類集中式 log 系統。要看 log，到「我的服務」點開 Pod 看「最近的 log」，"
             "或在對話說「服務名稱 有沒有壞」，平台會讀 log 幫你判斷。"},
    {"id": "no_ext_storage", "supported": False,
     "kw": r"(?<![a-z])(?:nfs|ebs)(?![a-z])|ceph|共享儲存|共用硬碟",
     "text": "外部儲存：平台不能掛 NFS、EBS 這類外部儲存。要保存資料，部署時說「資料要保存」，平台會自動建立保存空間。"},
    {"id": "no_helm", "supported": False,
     "kw": r"(?<![a-z])helm(?![a-z])",
     "text": "Helm：平台不使用 Helm。直接用一句話描述要部署什麼，或上傳 YAML、docker-compose 檔。"},
    {"id": "no_rbac_netpol", "supported": False,
     "kw": r"networkpolicy|network\s*policy|網路政策|限制連線|rbac|serviceaccount|權限設定",
     "text": "NetworkPolicy、RBAC：平台不讓使用者自訂這些設定，上傳的 YAML 裡有也不會套用。帳號之間的隔離由平台的命名空間和配額處理。"},
    {"id": "no_iac", "supported": False,
     "kw": r"terraform|pulumi|ansible",
     "text": "Terraform 這類工具：平台沒有串接 Terraform、Pulumi、Ansible 這類基礎設施工具。在這個平台部署的方式是在對話裡描述要部署什麼，"
             "或上傳 docker-compose 檔、Kubernetes YAML。"},
    {"id": "no_backup", "supported": "partial",
     "kw": r"備份",
     "text": "備份：平台沒有內建一鍵備份。可以把備份做成定時執行的工作（例如「每天凌晨 3 點跑我的備份程式」），程式要自己提供。"},
]
_KW = [(f, re.compile(f["kw"], re.I)) for f in FACTS]


def keyword_hits(message: str) -> List[Dict]:
    """關鍵字明確對到的條目（依 FACTS 順序）。"""
    msg = message or ""
    return [f for f, rx in _KW if rx.search(msg)]


_vecs = None


def _fact_vectors():
    global _vecs
    if _vecs is None:
        from rag.vector_store import _get_embedding_function
        _vecs = _get_embedding_function()([f["text"] for f in FACTS])
    return _vecs


def relevant(message: str, top_k: int = 3, min_score: float = 0.55) -> List[Dict]:
    """關鍵字命中的優先，其次用 bge-m3 相似度補到 top_k（分數低於 min_score 不收；0.55 依開發題校準：不相關最高 0.50、相關 0.55～0.73）。embedding 不能用時只回關鍵字命中。"""
    hits = keyword_hits(message)
    try:
        from rag.vector_store import _get_embedding_function
        q = _get_embedding_function()([message or ""])[0]
        scored = sorted(((sum(a * b for a, b in zip(q, v)), f) for v, f in zip(_fact_vectors(), FACTS)),
                        key=lambda x: -x[0])
        for s, f in scored:
            if len(hits) >= top_k:
                break
            if s >= min_score and f not in hits:
                hits.append(f)
    except Exception:
        pass
    return hits[:top_k]
