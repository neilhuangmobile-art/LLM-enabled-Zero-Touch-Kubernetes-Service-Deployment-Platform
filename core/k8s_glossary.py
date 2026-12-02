"""Kubernetes 名詞說明：問答「X 是什麼」「A 跟 B 差在哪」的抽取式回答來源（2026-12-02）。

為什麼有這個檔：展前問答實測，模型把 ConfigMap 和 Secret 說成「都是用來儲存敏感資訊」。原因是 K8s 官方文件
（rag/knowledge/k8s_official/）沒有建進問答用的索引，模型手上沒有資料只能憑記憶答；而這類「意思答反」的錯誤，
逐句的向量相似度核對抓不到（句子主題跟資料很像）。所以概念題改成直接回這裡寫好、對照過官方文件的說明，不經過模型。

內容依 Kubernetes 官方概念文件（https://kubernetes.io/docs/concepts/）改寫成新手看得懂的話，每條附官方網址；
「在這個平台」那一句依 core/platform_facts 與 README。改這裡時兩邊要一致。
"""
from __future__ import annotations

import re
from typing import Dict, List

_DOC = "https://kubernetes.io/docs/concepts/"
TERMS: List[Dict] = [
    {"id": "pod", "alias": r"(?<![a-z])pods?(?![a-z])",
     "text": "Pod 是 Kubernetes 裡最小的執行單位，裡面裝著一個（有時多個）容器，也就是實際在跑的程式。"
             "Pod 壞掉或重建後，名稱和內部 IP 都會換新的，所以通常不會直接管理 Pod，而是交給 Deployment 管。",
     "src": _DOC + "workloads/pods/"},
    {"id": "deployment", "alias": r"deployments?(?![a-z])",
     "text": "Deployment 描述「我想要的狀態」，例如用哪個映像檔、要維持幾個副本。Kubernetes 會照它建立 Pod，"
             "Pod 壞掉就自動補一個，更新映像檔時會逐步替換舊的 Pod（滾動更新），也可以退回上一版。"
             "在這個平台，你部署的每個服務就是一個 Deployment。",
     "src": _DOC + "workloads/controllers/deployment/"},
    {"id": "replicaset", "alias": r"replicasets?",
     "text": "ReplicaSet 由 Deployment 自動建立，負責讓 Pod 的數量維持在指定的副本數。一般不需要直接管它。",
     "src": _DOC + "workloads/controllers/replicaset/"},
    {"id": "replicas", "alias": r"副本數?|replicas?(?![a-z])",
     "text": "副本數是要同時開幾個一模一樣的 Pod。開多個的好處：其中一個壞掉或更新時，其他的還能繼續服務；"
             "流量大時可以分攤負載。代價是資源和費用跟著變多。在這個平台可以說「把 shop-web 調成 3 個」來調整。",
     "src": _DOC + "workloads/controllers/deployment/"},
    {"id": "service", "alias": r"(?<![a-z])services?(?![a-z])",
     "text": "Service 給一組 Pod 一個固定的名稱和位址，流量會自動轉給後面還活著的 Pod，不用管 Pod 的 IP 怎麼換。"
             "預設類型 ClusterIP 只在叢集內部連得到；要從外面連，要用 NodePort 或 LoadBalancer 類型。"
             "在這個平台，部署時會自動建立 Service。",
     "src": _DOC + "services-networking/service/"},
    {"id": "namespace", "alias": r"namespaces?|命名空間",
     "text": "Namespace（命名空間）是叢集裡用來分隔資源的「資料夾」，不同專案或不同使用者的東西可以分開放、分開設限制。"
             "在這個平台，每個帳號有自己的命名空間和資源配額，只看得到、也只改得到自己的服務。",
     "src": _DOC + "overview/working-with-objects/namespaces/"},
    {"id": "image", "alias": r"映[像象]檔|鏡像|(?<![a-z])images?(?![a-z])|(?<![a-z])tag(?![a-z])",
     "text": "映像檔（image）是打包好的「程式＋執行環境」，例如 nginx:1.27。冒號後面是版本標籤（tag），"
             "沒寫就等於 latest，每次重新部署可能拿到不同版本，所以建議寫固定版本。",
     "src": _DOC + "containers/images/"},
    {"id": "container", "alias": r"容器|containers?(?![a-z])",
     "text": "容器（container）是用映像檔跑起來的程式，Pod 裡面實際執行的就是容器。容器重新啟動後，"
             "裡面沒有存到保存空間的檔案都會消失。",
     "src": _DOC + "containers/"},
    {"id": "node", "alias": r"節點|(?<![a-z])nodes?(?![a-z])|叢集|cluster",
     "text": "叢集（cluster）是整套 Kubernetes，由一台或多台機器組成；節點（node）是其中一台機器，Pod 會被排到某個節點上執行。",
     "src": _DOC + "architecture/nodes/"},
    {"id": "resources", "alias": r"requests?(?![a-z])|limits?(?![a-z])|資源限制|資源請求",
     "text": "requests 是容器「至少需要」的 CPU 和記憶體，排程時會用它找有足夠空間的節點；"
             "limits 是「最多能用」的上限：CPU 超過會被限速，記憶體超過會被強制停止（OOMKilled）。"
             "在這個平台，部署單會依軟體和使用情境建議這兩個值，你可以在部署單上改。",
     "src": _DOC + "configuration/manage-resources-containers/"},
    {"id": "configmap", "alias": r"configmaps?",
     "text": "ConfigMap 用來存放「不機密」的設定，例如網址、功能開關、設定檔內容，讓設定和程式分開，"
             "改設定不用重新打包映像檔。密碼、金鑰這類機密資料不要放 ConfigMap，要用 Secret。",
     "src": _DOC + "configuration/configmap/"},
    {"id": "secret", "alias": r"secrets?(?![a-z])",
     "text": "Secret 用來存放密碼、金鑰、憑證這類機密資料，跟 ConfigMap 分開管理、可以設定更嚴格的存取權限。"
             "在這個平台，部署時講到的密碼會自動存成 Secret，沒指定的話平台會產生一組隨機密碼。",
     "src": _DOC + "configuration/secret/"},
    {"id": "pvc", "alias": r"(?<![a-z])pvc|(?<![a-z])pv(?![a-z])|persistent\s*volume|保存空間|持久(?:化)?儲存",
     "text": "PVC（PersistentVolumeClaim）是「申請一塊保存空間」，Kubernetes 會配一塊 PV（實際的儲存空間）給它，"
             "掛進容器之後，資料在容器重新啟動後還會在。在這個平台，部署時說「資料要保存」就會自動建立 PVC。",
     "src": _DOC + "storage/persistent-volumes/"},
    {"id": "storageclass", "alias": r"storageclass",
     "text": "StorageClass 定義保存空間要用哪一種儲存方式，PVC 會照它自動建立實際的儲存空間。",
     "src": _DOC + "storage/storage-classes/"},
    {"id": "ingress", "alias": r"ingress",
     "text": "Ingress 用網址和路徑把外部的 HTTP 流量轉給不同的 Service。"
             "在這個平台，對外連線方式由平台管理，上傳的 YAML 裡如果有 Ingress 不會套用。",
     "src": _DOC + "services-networking/ingress/"},
    {"id": "rolling", "alias": r"rolling\s*update|滾動更新|滾動升級",
     "text": "滾動更新是更新時不一次換掉全部，而是逐步用新版 Pod 取代舊版 Pod，新版就緒了才關掉舊的，"
             "所以更新期間服務可以不中斷（前提是副本數至少 2 個）。新版有問題時可以退回上一版。",
     "src": _DOC + "workloads/controllers/deployment/#rolling-update-deployment"},
    {"id": "rollback", "alias": r"rollback|回滾|退回上一版",
     "text": "Rollback（回滾）是把服務退回上一個版本的設定。在這個平台，可以在「我的服務」或對話裡說「把 shop-web 退回上一版」。",
     "src": _DOC + "workloads/controllers/deployment/#rolling-back-a-deployment"},
    {"id": "probe", "alias": r"probes?|探針|健康檢查|liveness|readiness|startup\s*probe",
     "text": "健康檢查（probe）有三種：liveness 檢查程式是不是還活著，失敗會被重新啟動；"
             "readiness 檢查程式是不是準備好接流量，失敗時不會把流量送給它；"
             "startupProbe 給啟動很慢的程式更多時間，通過之前不做另外兩種檢查。",
     "src": _DOC + "configuration/liveness-readiness-startup-probes/"},
    {"id": "hpa", "alias": r"(?<![a-z])hpa(?![a-z])|horizontal\s*pod\s*autoscal",
     "text": "HPA（Horizontal Pod Autoscaler）會依 CPU 等使用量自動增減副本數。"
             "這個平台提供的是「分時擴縮」：依你設定的時段調整副本數，例如「shop-web 白天 3 個、晚上 1 個」。",
     "src": _DOC + "workloads/autoscaling/horizontal-pod-autoscale/"},
    {"id": "job", "alias": r"cronjobs?|(?<![a-z])jobs?(?![a-z])|定時工作",
     "text": "Job 是跑完就結束的工作（例如一次性的資料轉換）；CronJob 是依排程定期建立 Job（例如每天備份）。"
             "在這個平台，說「每天凌晨 3 點跑 xxx」會部署成定時執行的工作。",
     "src": _DOC + "workloads/controllers/cron-jobs/"},
    {"id": "statefulset", "alias": r"statefulsets?",
     "text": "StatefulSet 跟 Deployment 類似，但每個 Pod 有固定的名稱和自己的保存空間，適合資料庫這類需要穩定身分的服務。",
     "src": _DOC + "workloads/controllers/statefulset/"},
    {"id": "daemonset", "alias": r"daemonsets?",
     "text": "DaemonSet 會在每個節點各跑一個 Pod，常用在收集 log、監控這類每台機器都要有的程式。",
     "src": _DOC + "workloads/controllers/daemonset/"},
    {"id": "label", "alias": r"labels?(?![a-z])|selectors?|標籤",
     "text": "標籤（label）是貼在資源上的鍵值對，例如 app=shop-web；Service 和 Deployment 用 selector 依標籤找到要管理的 Pod。",
     "src": _DOC + "overview/working-with-objects/labels/"},
    {"id": "yaml", "alias": r"(?<![a-z])yaml|manifest",
     "text": "YAML（manifest）是描述 Kubernetes 資源的設定檔。在這個平台不用自己寫：用一句話描述要部署什麼，"
             "平台會產生部署單給你確認；已經有 YAML 或 docker-compose 檔的話也可以直接上傳。",
     "src": _DOC + "overview/working-with-objects/"},
    {"id": "kubectl", "alias": r"kubectl",
     "text": "kubectl 是操作 Kubernetes 的命令列工具。在這個平台不需要用它，部署、調整、查狀態都可以在對話或「我的服務」頁完成。",
     "src": "https://kubernetes.io/docs/reference/kubectl/"},
]
_ALIAS = [(t, re.compile(t["alias"], re.I)) for t in TERMS]
# 2026-12-02 Gemini 盲測1：「副本數調成2是…的意思嗎」「namespace是啥」也是在問意思
_CONCEPT_RE = re.compile(r"是什麼|什麼是|什麼意思|意思|是啥|是指|是幹嘛|做什麼用|有什麼用|差在哪|差別|差異|不同|區別|"
                         r"what\s+is|what's|difference|有什麼好處|好處", re.I)


def lookup(message: str) -> List[Dict]:
    """概念題對到的名詞（依句子裡出現的順序，最多 2 個）。不是概念題回空 list。"""
    msg = message or ""
    if len(msg) > 80 or not _CONCEPT_RE.search(msg):
        return []
    hits = []
    for t, rx in _ALIAS:
        m = rx.search(msg)
        if m:
            hits.append((m.start(), -len(m.group(0)), t))
    hits.sort(key=lambda x: (x[0], x[1]))
    out = []
    for _, _, t in hits:
        if t not in out:
            out.append(t)
    return out[:2]


def answer(message: str):
    terms = lookup(message)
    if not terms:
        return None
    body = "\n\n".join(t["text"] for t in terms)
    srcs = "、".join(t["src"] for t in terms)
    return f"{body}\n\n（說明依 Kubernetes 官方文件整理：{srcs}）"
