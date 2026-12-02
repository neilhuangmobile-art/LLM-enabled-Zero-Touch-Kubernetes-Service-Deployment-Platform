"""問答的單一回答機制：答案卡＋語意比對（2026-12-02）。

為什麼這樣做：
- 今天前幾輪用關鍵字規則判斷「這是什麼問題」，新手換個說法（「pod是啥」「OOM」「要錢嗎」「一樣嗎」）就對不上，
  只能回「沒有資料」；又為了不讓 3B 模型編造而關掉自由生成，結果補一個露一個。
- 改成：所有能回答的內容都是一張「答案卡」（平台功能、K8s 名詞、疑難排解、新手常問），每張卡附幾種
  新手的問法；問題用 bge-m3 跟所有問法比語意，最像的那張卡分數夠高就直接回卡片內容（抽取式，不經過模型，不會編造）。
  換說法靠語意比對處理，不再一條一條加關鍵字。
- 卡片內容的來源：core/platform_facts.py（README）、core/k8s_glossary.py（K8s 官方文件）、
  rag/knowledge/troubleshooting.yaml（疑難排解表），以及下面 NOVICE 這幾張（依 README 與平台實際行為）。

門檻依回歸題組（experiments/chat_grounding/regression.py）校準，最後用沒看過的新手題驗收。
"""
from __future__ import annotations

import os
import re
from typing import Dict, List, Optional, Tuple

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# ── 平台功能卡的問法（id 對應 core/platform_facts.FACTS）────────────────────────────
FACT_EXAMPLES = {
    "deploy_chat": ["怎麼部署", "要怎麼部署服務", "我要怎麼把程式放上去", "怎麼上線", "要怎麼開始部署", "部署要寫 YAML 嗎",
                    "可以部署資料庫嗎", "可以裝其他軟體嗎", "可以部署 Redis 嗎", "可以架部落格嗎", "支援哪些軟體"],
    "import": ["可以上傳 docker-compose 檔嗎", "我有 compose 檔可以用嗎", "可以上傳 YAML 嗎", "可以匯入設定檔嗎",
               "有現成的 docker-compose 怎麼辦"],
    "manage": ["怎麼調整副本數", "可以退回上一個版本嗎", "怎麼刪掉服務", "怎麼更新映像檔", "服務可以回到之前的版本嗎",
               "怎麼把服務關掉", "要怎麼管理我的服務"],
    "cron": ["可以每天自動跑程式嗎", "可以設定定時執行嗎", "可以每天半夜幫我清資料嗎", "可以每小時跑一次嗎", "有排程工作嗎",
             "可以每週自動跑一次嗎", "可以定期自動執行程式嗎"],
    "healer": ["服務壞掉會自己修嗎", "有自動修復嗎", "掛掉平台會處理嗎", "壞了要我自己修嗎", "自動修復會做什麼",
               "Healer 是什麼", "Healer 是幹嘛的", "自動修復是什麼"],
    "time_scale": ["可以白天多開幾個晚上少開嗎", "可以設定時段調整副本數嗎", "可以晚上自動少開幾個嗎", "有分時擴縮嗎",
                   "可以依時間自動擴縮嗎"],
    "sleep": ["服務沒人用會自動關掉嗎", "什麼是休眠", "我不想要服務自動睡覺可以嗎", "服務為什麼在睡覺", "可以不要休眠嗎",
              "休眠的服務怎麼叫醒"],
    "schedule": ["可以預約明天再部署嗎", "可以指定時間部署嗎", "可以排程部署嗎", "行事曆是做什麼的"],
    "monitor": ["有監控畫面嗎", "怎麼看 CPU 和記憶體用量", "可以看資源用量嗎", "有 Grafana 嗎", "怎麼看服務吃多少資源"],
    "report": ["有週報嗎", "可以產生報告嗎", "有月報嗎", "可以每週自動寄報告嗎", "可以設定每週一早上自動跑報表嗎"],
    "mobile": ["手機可以用嗎", "手機可以收到通知嗎", "有手機版嗎", "有推播嗎"],
    "cost": ["用這個要錢嗎", "部署要花多少錢", "怎麼知道要花多少錢", "費用怎麼算", "怎麼省錢", "會不會很貴"],
    "isolation": ["別人看得到我的服務嗎", "其他人可以改我的東西嗎", "帳號之間有隔離嗎"],
    "own_cluster": ["可以接我自己的 k8s 叢集嗎", "可以用我自己的叢集嗎", "可以接公司的 Kubernetes 嗎"],
    "storage": ["網站重開資料會不見嗎", "資料要怎麼保存", "重新啟動資料會不見嗎", "資料庫要怎麼設定才不會掉資料",
                "容器重啟後資料會不見嗎", "怎麼保存資料"],
    "security_check": ["部署前會檢查安全性嗎", "要怎麼讓服務更安全", "安全嗎", "密碼會被看到嗎"],
    "one_service": ["可以一次部署前端後端和資料庫嗎", "一次可以部署好幾個服務嗎", "可以同時部署多個服務嗎"],
    "no_domain": ["可以綁自己的網域嗎", "可以設定 SSL 憑證嗎", "可以用自己的網址嗎", "可以設定 Ingress 嗎", "有 HTTPS 嗎"],
    "no_mesh": ["有支援 Istio 嗎", "有服務網格嗎"],
    "no_elk": ["有 ELK 嗎", "有集中式 log 嗎", "可以裝 Kibana 嗎"],
    "no_ext_storage": ["可以掛 NFS 嗎", "可以用 EBS 嗎", "可以掛外部硬碟嗎"],
    "no_helm": ["可以用 Helm 嗎", "可以用 Helm chart 安裝嗎"],
    "no_rbac_netpol": ["可以設定 NetworkPolicy 嗎", "可以自己設 RBAC 嗎", "可以限制服務之間的連線嗎"],
    "no_iac": ["可以用 Terraform 部署嗎", "可以用 Ansible 嗎", "支援 Pulumi 嗎", "可以用 Terraform 管理嗎"],
    "no_backup": ["有自動備份嗎", "有沒有備份功能", "資料庫可以自動備份嗎", "要怎麼備份資料", "怎麼備份",
                  "可以每天自動幫我備份嗎", "怕資料不見可以定期備份嗎"],
}

# ── 新手常問、但不屬於上面任何一張的卡 ─────────────────────────────────────────
NOVICE = [
    {"id": "n:start",
     "text": "可以，不用會寫程式也能用。第一步：直接在對話裡說你要部署什麼，例如「幫我部署 nginx 網站，port 80」，或描述用途「我要一個給 50 人用的報名網站」。"
             "平台會產生部署單，經過安全、成本、效能審查，你確認後才會真的部署。部署好之後，到「我的服務」可以看狀態，"
             "有問題可以在對話問「服務名稱 有沒有壞」。",
     "examples": ["我剛註冊第一步要做什麼", "我是新手要怎麼開始", "這個平台怎麼用", "剛進來要幹嘛", "我什麼都不懂要從哪裡開始",
                  "教我怎麼用"]},
    {"id": "n:zero",
     "text": "服務變成 0 個，通常是「閒置休眠」：很久沒人連線時，平台會自動把服務降到 0 個副本省資源，不是壞掉。"
             "有人連進來時會自動叫醒，大約 30 秒到 1 分鐘。不想被休眠可以說「服務名稱 不要休眠」；"
             "想看某個服務的實際狀況，可以問「服務名稱 有沒有壞」。",
     "examples": ["為什麼我的服務都變成0個", "服務怎麼都變成 0", "為什麼副本數變 0", "我的服務是不是被關掉了", "服務怎麼都停了",
                  "為什麼我的服務沒有在跑"]},
    {"id": "n:logs",
     "text": "看程式有沒有出錯：到「我的服務」點開服務或 Pod，詳情裡有「最近的 log」和事件；"
             "或在對話說「服務名稱 有沒有壞」，平台會讀 log 幫你判斷原因。",
     "examples": ["我要怎麼看我的程式有沒有出錯", "怎麼看 log", "錯誤訊息在哪裡看", "怎麼知道我的程式壞在哪", "去哪裡看日誌"]},
    {"id": "n:down",
     "text": "網站打不開時：先在對話問「服務名稱 有沒有壞」，平台會檢查狀態並讀 log。如果服務在睡眠中，第一次連線要等 30 秒到"
             " 1 分鐘叫醒。剛部署完的服務，部署結果和「我的服務」會顯示連線方式。",
     "examples": ["網站打不開", "為什麼我的網頁連不上", "我的服務連不進去", "網站點了沒反應", "打開是空白的"]},
    {"id": "n:slow",
     "text": "服務很慢時：先問「服務名稱 有沒有壞」看有沒有在重啟或出錯，再到「資源總覽」看 CPU 和記憶體是不是快用滿。"
             "人多的話可以加副本，例如說「把 shop-web 調成 3 個」；只有特定時段人多，可以設定分時擴縮。",
     "examples": ["我的網站很慢怎麼辦", "服務好慢", "網站卡卡的", "我的服務一直很不穩怎麼辦", "人一多就很慢"]},
    {"id": "n:sizing",
     "text": "CPU 和記憶體不用自己算：部署時描述用途和大概人數，部署單會依那套軟體的建議值和你的情境填好，你可以在部署單上改。"
             "部署之後到「資源總覽」看實際用量，不夠再調整。",
     "examples": ["記憶體要給多少", "CPU 要開多少才夠", "要開幾個副本", "規格要怎麼設定", "資源要給多少"]},
    {"id": "n:find_image",
     "text": "常見的軟體不用自己找映像檔：直接說軟體名稱，例如「幫我部署 WordPress」，平台會從軟體目錄（77 套常見開源軟體）"
             "選對應的官方映像檔和版本。自己寫的程式要先打包成映像檔、放到 Docker Hub 這類映像檔倉庫，再告訴我映像檔名稱。",
     "examples": ["映像檔要去哪裡找", "我要用的軟體映像檔名稱是什麼", "不知道映像檔要填什麼", "我自己的程式要怎麼變成映像檔",
                  "去哪裡下載映像檔", "映像檔是圖片嗎", "上面要我填映像檔可是我沒有圖片"]},
    {"id": "n:connect",
     "text": "部署完成後，部署結果和「我的服務」會顯示連線方式。服務如果在睡眠中，第一次連線要等 30 秒到 1 分鐘叫醒。",
     "examples": ["部署完要去哪裡看網站", "怎麼連到我的服務", "網址在哪裡", "部署好了要怎麼打開"]},
    # 2026-12-02 ChatGPT 盲測2（評分後轉為開發題）：新手常問、但沒有卡能回答的概念。內容是 K8s 的基本事實和本平台的做法
    {"id": "n:replica_url",
     "text": "多個副本：網址還是同一個。副本是同一個服務多開幾份，平台用同一個連線入口（Service）把連進來的人分給這幾份，"
             "所以不會多出網址。好處是其中一份壞掉或更新時，其他份還能繼續服務。",
     "examples": ["兩個副本是不是有兩個網址", "開三個副本會有三個網站嗎", "副本多了網址會變嗎", "每個副本有自己的網址嗎"]},
    {"id": "n:replica_speed",
     "text": "加副本：不一定會變快。多開副本是讓更多人可以同時連進來（分攤人數），單一個人打開網頁的速度不會因此變快好幾倍；"
             "如果慢在資料庫、程式本身或外部服務，加副本沒有幫助。人一多就變慢時加副本才有用，可以先到「資源總覽」看 CPU、記憶體是不是快滿。",
     "examples": ["副本開越多網站就越快嗎", "把副本從1改成5會快五倍嗎", "多開副本可以加速嗎", "副本越多效能越好嗎"]},
    {"id": "n:container_vm",
     "text": "容器和虛擬機器：不用先裝虛擬機。虛擬機器要模擬一整台電腦、裝完整的作業系統；容器只打包程式和它需要的檔案，"
             "跟主機共用作業系統核心，所以比較輕、啟動快。在這個平台你只要說要部署什麼或提供映像檔，容器由平台在叢集上執行。",
     "examples": ["容器跟虛擬機器有什麼不一樣", "我要先裝虛擬機嗎", "container 跟 VM 差在哪", "容器是不是虛擬機"]},
    {"id": "n:windows",
     "text": "Windows：不行。平台的叢集跑的是 Linux 容器，不能在 Pod 裡安裝 Windows，也沒有 Windows 容器。"
             "Pod 不是一台可以自己裝系統的小電腦，而是執行一個（或幾個）容器的單位，裡面跑的是映像檔裡打包好的程式。",
     "examples": ["Pod 裡面可以裝 Windows 嗎", "可以跑 Windows 程式嗎", "Pod 是一台小電腦嗎", "可以在容器裡灌作業系統嗎"]},
    {"id": "n:replica_drop",
     "text": "副本數變少，常見原因有三個：設定了分時擴縮（某些時段自動調少）、很久沒人連線被自動休眠（會降到 0），"
             "或有人在「我的服務」或對話裡調整過。「部署紀錄」頁可以看每次變更；想看某個服務現在的狀況，可以問「服務名稱 有沒有壞」。",
     "examples": ["我開了三個副本怎麼變一個", "副本數怎麼自己變少了", "是誰改了我的副本數", "副本被調少了"]},
    {"id": "n:delete_data",
     "text": "刪除服務：會。刪除服務時，它的保存空間（PVC）和裡面的資料會一起刪掉，刪除前的確認畫面會說明。"
             "資料要留著的話，刪除前請自己先備份（平台沒有內建一鍵備份）。",
     "examples": ["刪掉服務資料會不見嗎", "把服務刪除資料也會刪掉嗎", "刪服務會連資料一起刪嗎", "刪除後資料還在嗎"]},
    # 2026-12-02 Gemini 盲測1（已評分、轉為開發題）發現沒有卡能回答的兩類問題
    {"id": "n:offline",
     "text": "電腦關機：會繼續運作。服務跑在平台的叢集上，不在你的電腦裡。你的電腦關機、瀏覽器關掉，服務都會繼續運作。"
             "要注意的是很久沒人連線時，平台會讓服務自動休眠省資源，有人連進來會自動叫醒（大約 30 秒到 1 分鐘）。",
     "examples": ["我電腦關機網站還在嗎", "關掉電腦服務會停嗎", "瀏覽器關掉服務還會跑嗎", "我不開電腦網站還能用嗎",
                  "服務是跑在我的電腦上嗎"]},
    {"id": "n:upload_folder",
     "text": "上傳資料夾：不行。平台不能直接上傳資料夾或程式碼檔案，部署的是映像檔。常見軟體直接說名稱就好，例如「幫我部署 nginx」；"
             "自己做的網頁或程式要先打包成映像檔、放到 Docker Hub 這類映像檔倉庫，再告訴我映像檔名稱。"
             "也可以匯入 docker-compose 檔或 Kubernetes YAML。",
     "examples": ["可以直接上傳網頁資料夾嗎", "我的程式碼可以直接丟上來嗎", "可以上傳 zip 檔部署嗎", "我只有 html 檔要怎麼部署",
                  "可以把專案資料夾拖進來嗎", "我自己寫好的網站要怎麼放上來", "電腦裡的專案要怎麼部署上來"]},
]

# ── K8s 名詞的問法（id 對應 core/k8s_glossary.TERMS），用固定句型產生 ─────────────────────
TERM_NAMES = {
    "pod": ["Pod", "pod"], "deployment": ["Deployment", "deployment"], "replicaset": ["ReplicaSet"],
    "replicas": ["副本數", "副本", "replicas"], "service": ["Service", "service"], "namespace": ["namespace", "命名空間"],
    "image": ["image", "映像檔", "tag"], "container": ["container", "容器"], "node": ["node", "節點", "叢集"],
    "resources": ["requests", "limits", "資源限制"], "configmap": ["ConfigMap", "configmap"], "secret": ["Secret", "secret"],
    "pvc": ["PVC", "PV", "persistent volume"], "storageclass": ["StorageClass"], "ingress": ["Ingress", "ingress"],
    "rolling": ["rolling update", "滾動更新"], "rollback": ["rollback", "回滾"], "probe": ["probe", "健康檢查", "liveness probe",
    "readiness probe", "startupProbe"], "hpa": ["HPA"], "job": ["Job", "CronJob"], "statefulset": ["StatefulSet"],
    "daemonset": ["DaemonSet"], "label": ["label", "selector", "標籤"], "yaml": ["YAML", "manifest"], "kubectl": ["kubectl"],
}
TERM_TEMPLATES = ["{n}是什麼", "{n}是啥", "什麼是{n}", "{n}是幹嘛的", "{n}有什麼用", "{n}是什麼意思", "what is {n}"]
PAIRS = [("deployment", "pod"), ("image", "container"), ("pod", "container"), ("replicas", "container"), ("secret", "configmap"), ("job", "job"), ("daemonset", "deployment"),
         ("statefulset", "deployment"), ("service", "ingress"), ("service", "pod"), ("pvc", "pvc"), ("resources", "resources"),
         ("probe", "probe")]
PAIR_NAMES = {("job", "job"): ("Job", "CronJob"), ("pvc", "pvc"): ("PV", "PVC"), ("resources", "resources"): ("requests", "limits"),
              ("probe", "probe"): ("readinessProbe", "startupProbe")}
PAIR_TEMPLATES = ["{a}跟{b}差在哪", "{a}和{b}有什麼不同", "{a}跟{b}一樣嗎", "{a}{b}差別", "difference between {a} and {b}",
                  "為什麼要用{a}不直接用{b}"]

# ── 疑難排解的問法（id 對應 troubleshooting.yaml）───────────────────────────────────
TROUBLE_NAMES = {
    "T01": ["CrashLoopBackOff", "一直重啟", "一直重新啟動", "一直當掉", "一直自己重開", "一直重開"], "T02": ["OOMKilled", "OOM", "記憶體不足", "Exit code 137",
    "記憶體爆掉"], "T03": ["ImagePullBackOff", "ErrImagePull", "映像檔拉不下來", "抓不到映像檔"], "T04": ["Pending", "一直 Pending",
    "排不進去"], "T05": ["Readiness probe failed", "服務不就緒"], "T06": ["Liveness probe failed"], "T07": ["Service 連不上"],
    "T08": ["CreateContainerConfigError"], "T09": ["資料重啟後消失"], "T10": ["CronJob 沒有執行"], "T11": ["資料庫連不上"],
    "T12": ["Evicted", "被驅逐"], "T13": ["Forbidden", "權限不足"], "T14": ["ContainerCreating", "一直停在 ContainerCreating"],
    "T15": ["Init:CrashLoopBackOff", "Init:Error"], "T16": ["Exit code 1", "Exit code 127", "Exit code 126"],
    "T17": ["exec format error"], "T18": ["連線被拒", "connection refused"], "T19": ["Permission denied"],
    "T20": ["HPA 顯示 unknown"], "T21": ["BackoffLimitExceeded", "Job 失敗"], "T22": ["404", "502"],
}
TROUBLE_TEMPLATES = ["{s}是什麼意思", "{s}怎麼辦", "為什麼會{s}", "{s}要怎麼處理", "出現{s}", "{s}是什麼"]


def _trouble_text(it: Dict) -> str:
    clean = lambda x: re.sub(r"（[^）]*kubectl[^）]*）|\([^)]*kubectl[^)]*\)", "", str(x)).strip()
    lines = [f"{it.get('symptom')}：{it.get('plain')}。"]
    causes = [clean(c) for c in it.get("causes") or [] if clean(c)]
    if causes:
        lines.append("常見原因：\n" + "\n".join(f"- {c}" for c in causes))
    fixes = [clean(f) for f in it.get("fix") or [] if clean(f) and "kubectl" not in clean(f)]
    if fixes:
        lines.append("處理方式：\n" + "\n".join(f"- {f}" for f in fixes))
    if it.get("healer"):
        lines.append(f"平台的自動修復：{it['healer']}。")
    lines.append("如果是你的某個服務出現這個狀況，可以說「服務名稱 有沒有壞」，我會讀它的 log 幫你判斷。")
    return "\n\n".join(lines)


_CARDS: Optional[List[Dict]] = None


def cards() -> List[Dict]:
    global _CARDS
    if _CARDS is not None:
        return _CARDS
    from core import k8s_glossary, platform_facts
    out = []
    for f in platform_facts.FACTS:
        out.append({"id": "f:" + f["id"], "text": f["text"], "examples": FACT_EXAMPLES.get(f["id"], [])})
    terms = {t["id"]: t for t in k8s_glossary.TERMS}
    for tid, names in TERM_NAMES.items():
        t = terms[tid]
        out.append({"id": "g:" + tid, "text": f"{t['text']}\n\n（說明依 Kubernetes 官方文件整理：{t['src']}）",
                    "examples": [tpl.format(n=n) for n in names for tpl in TERM_TEMPLATES]})
    for a, b in PAIRS:
        an, bn = PAIR_NAMES.get((a, b)) or (TERM_NAMES[a][0], TERM_NAMES[b][0])
        ta, tb = terms[a], terms[b]
        body = ta["text"] if a == b else f"{ta['text']}\n\n{tb['text']}"
        srcs = ta["src"] if a == b else f"{ta['src']}、{tb['src']}"
        out.append({"id": f"g:{a}+{b}", "text": f"{body}\n\n（說明依 Kubernetes 官方文件整理：{srcs}）",
                    "examples": [tpl.format(a=an, b=bn) for tpl in PAIR_TEMPLATES]})
    try:
        import yaml
        with open(os.path.join(_ROOT, "rag", "knowledge", "troubleshooting.yaml"), encoding="utf-8") as fh:
            for it in yaml.safe_load(fh) or []:
                names = TROUBLE_NAMES.get(it.get("id"), [str(it.get("symptom"))])
                out.append({"id": "t:" + it["id"], "text": _trouble_text(it),
                            "examples": [tpl.format(s=s) for s in names for tpl in TROUBLE_TEMPLATES]})
    except Exception as e:
        print(f"[答案卡] 讀疑難排解表失敗：{e}")
    out.extend(NOVICE)
    # 本機模型改寫、經過一致性篩選的新手問法（experiments/chat_grounding/augment_cards.py、filter_aug.py）
    try:
        import json
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "answer_cards_aug.json"), encoding="utf-8") as fh:
            aug = json.load(fh)
        for c in out:
            c["examples"] = c["examples"] + [s for s in aug.get(c["id"], []) if s not in c["examples"]]
    except Exception as e:
        print(f"[答案卡] 讀改寫問法失敗，只用原始問法：{e}")
    _CARDS = out
    return out


_INDEX = None   # (card_index_per_example, vectors)


def _index():
    global _INDEX
    if _INDEX is None:
        from rag.vector_store import _get_embedding_function
        owners, texts = [], []
        for i, c in enumerate(cards()):
            for ex in c["examples"]:
                owners.append(i)
                texts.append(ex)
        _INDEX = (owners, _get_embedding_function()(texts))
    return _INDEX


def match(message: str, top: int = 3) -> List[Tuple[Dict, float, str]]:
    """回傳最像的幾張卡：[(卡, 分數, 最像的問法)]，分數由高到低。"""
    from rag.vector_store import _get_embedding_function
    owners, vecs = _index()
    q = _get_embedding_function()([message or ""])[0]
    best: Dict[int, Tuple[float, str]] = {}
    exs = [ex for c in cards() for ex in c["examples"]]
    for k, (o, v) in enumerate(zip(owners, vecs)):
        s = sum(a * b for a, b in zip(q, v))
        if o not in best or s > best[o][0]:
            best[o] = (s, exs[k])
    ranked = sorted(best.items(), key=lambda x: -x[1][0])[:top]
    return [(cards()[i], s, ex) for i, (s, ex) in ranked]


# 只用向量相似度時的門檻（模型連不上時的退路；回歸題組：對到正確卡最低 0.817、對錯卡最高 0.781）
MIN_SCORE = 0.80
# 兩段式（2026-12-02 第七輪）：向量相似度取候選 → 本機模型逐張判斷「這張卡有沒有回答到問題」（P(Yes)，
# 跟部署流程選軟體同一個做法，逐張判斷不受候選順序影響；實測多選一時 3B/4B 模型永遠選第 1 個）。
# 分數＝P(Yes)×相似度。門檻依已看過的 50 題（驗收第一、二批，已轉為開發用）校準。
FAST_SCORE = 0.92      # 幾乎是原句：直接採用，不用問模型
MIN_CANDIDATE = 0.55   # 相似度低於這個的卡不當候選
MIN_COMBINED = 0.45    # P(Yes)×相似度 的門檻
_JUDGE_SYS = ("You check a help-desk answer. Given a user's question (in Chinese) and one candidate answer, decide whether "
              "the candidate answer directly answers what the user is asking. Reply with exactly one word: Yes or No.")
_CACHE: Dict[str, Optional[Dict]] = {}
# 給模型判斷時拿掉卡片開頭的「可以。／有。／會。」：第七輪回歸實測，模型看到「可以」就判斷有回答到，
# 「支援 Windows 容器嗎」「可以用 Terraform 嗎」被回成「自帶叢集：可以。…」。只影響判斷，顯示給使用者的內容不變。
_VERDICT_RE = re.compile(r"^([^：:]{1,20}[：:])\s*(?:可以|有|會|不行|沒有)[。，,]\s*")
SURE_SCORE = 0.60     # 兩段式分數低於這個：回答前先說「不確定有沒有完全回答到」（照實說，不當成肯定答案）


def _glossary_card(message: str) -> Optional[Dict]:
    """問意思、而且點到一個 K8s 名詞 → 那個名詞的卡（core/k8s_glossary.lookup，固定規則）。"""
    try:
        from core import k8s_glossary
        terms = k8s_glossary.lookup(message)
    except Exception:
        return None
    if len(terms) != 1:
        return None
    card = next((c for c in cards() if c["id"] == "g:" + terms[0]["id"]), None)
    if not card:
        return None
    return {"card_id": card["id"], "text": card["text"], "score": 0.0, "example": "", "how": "glossary"}


def answer(message: str) -> Optional[Dict]:
    """回 {card_id, text, score, example, how}；沒有能回答的卡回 None。同一句話會快取（意圖判斷和問答各問一次）。"""
    key = (message or "").strip()
    if key in _CACHE:
        return _CACHE[key]
    hits = match(key, top=8)
    result = None
    if hits:
        card, sim, ex = hits[0]
        if sim >= FAST_SCORE:
            result = {"card_id": card["id"], "text": card["text"], "score": round(sim, 3), "example": ex, "how": "fast"}
        else:
            try:
                from agents.pipeline import llm
            except Exception:
                llm = None
            best = None
            judged = False
            for c, s, e in hits:
                if s < MIN_CANDIDATE or llm is None:
                    continue
                judge_text = _VERDICT_RE.sub(r"\1", c["text"])[:350]
                p = llm.local_yes_prob(_JUDGE_SYS, f"問題：{key}\n候選答案：{judge_text}\n這個候選答案有直接回答問題嗎？")
                if p is None:
                    continue
                judged = True
                comb = p * s
                if best is None or comb > best[0]:
                    best = (comb, c, e, p)
            # 2026-12-02 ChatGPT 盲測1：「映像檔到底是什麼」選到中等分數的「上傳資料夾」卡。問意思而且點到 K8s 名詞時，
            # 中等分數（會加「不確定」）的卡不如名詞卡可靠，改用名詞卡
            if best and MIN_COMBINED <= best[0] < SURE_SCORE and not best[1]["id"].startswith("g:"):
                g = _glossary_card(key)
                if g:
                    best = None
                    result = g
            if best and best[0] >= MIN_COMBINED:
                comb, c, e, p = best
                text = c["text"] if comb >= SURE_SCORE else ("我不確定這有沒有完全回答到你的問題，跟你問的最相關的是：\n\n" + c["text"])
                result = {"card_id": c["id"], "text": text, "score": round(comb, 3), "example": e, "how": f"judge p={p:.2f}"}
            elif judged and result is None:
                # 2026-12-02 Gemini 盲測1（已評分、轉為開發題）：本機模型對口語、帶玩笑的問法判斷太保守
                # （「pod是什麼意思 吃的嗎」對「什麼是pod」只給 P=0.09）。用模型分數或相似度差距都分不開這種題和
                # 「支援 GPU 嗎」這類該說沒資料的題（實測 P 0.09 對 0.07），所以只加一條不靠模型的規則：
                # 句子在問「意思／是什麼」而且明確點到 K8s 名詞，就回那個名詞的官方說明卡。
                result = _glossary_card(key)
            elif not judged and sim >= MIN_SCORE:
                # 模型連不上：退回只看相似度
                result = {"card_id": card["id"], "text": card["text"], "score": round(sim, 3), "example": ex, "how": "sim_only"}
    if len(_CACHE) > 500:
        _CACHE.clear()
    _CACHE[key] = result
    return result
