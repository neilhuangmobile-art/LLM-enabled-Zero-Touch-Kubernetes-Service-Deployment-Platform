"""部署單上的補充提醒（2026-12-02 組員刁鑽題實測後新增）。

題目：「我要辦一個 100 人同時在線的猜謎遊戲……前端用 nginx 就好，後端用 node 最新版，後端要連 postgres，
資料庫密碼就用 admin123 吧……預算一個月不要超過 20 美金，但不能卡」。實測部署單的問題：
- 一句話講了三個服務，只部署 nginx，卡片上方沒講清楚另外兩個不會部署
- 預算被丟進「沒辦法自動處理」，沒有拿來跟估計月費比
- 「不能卡」卻只開 1 個副本，沒有提醒
- 資料庫密碼 admin123 太簡單，沒有提醒

這裡全部是固定規則，不呼叫模型；只產生提醒文字，不改任何規格（規格由使用者在部署單上決定）。
"""
from __future__ import annotations

import re
from typing import List, Optional

# 常見軟體的說法 → 顯示名稱。只收不容易跟一般中文、英文單字撞名的名稱（不收 go、java 這類）
_SOFTWARE = [
    ("nginx", r"nginx"), ("httpd", r"httpd|apache"), ("node", r"node(?:\.?js)?"), ("python", r"python|flask|django|fastapi"),
    ("php", r"php"), ("postgres", r"postgres(?:ql)?|pg資料庫"), ("mysql", r"mysql"), ("mariadb", r"mariadb"),
    ("mongo", r"mongo(?:db)?"), ("redis", r"redis"), ("rabbitmq", r"rabbitmq"), ("kafka", r"kafka"),
    ("elasticsearch", r"elasticsearch"), ("wordpress", r"wordpress"), ("grafana", r"grafana"),
    ("prometheus", r"prometheus"), ("minio", r"minio"), ("tomcat", r"tomcat"),
]
_SOFTWARE_RE = [(n, re.compile(r"(?<![a-z0-9])(?:" + p + r")(?![a-z0-9])", re.I)) for n, p in _SOFTWARE]
DATABASES = {"postgres", "mysql", "mariadb", "mongo", "redis"}
_DISPLAY = {"postgres": "PostgreSQL", "mysql": "MySQL", "mariadb": "MariaDB", "mongo": "MongoDB", "redis": "Redis",
            "node": "Node.js", "python": "Python", "nginx": "nginx", "httpd": "Apache httpd", "php": "PHP"}


def display(name: str) -> str:
    return _DISPLAY.get(name, name)


def _family(image: str) -> str:
    """映像檔 → 上面表格裡的名稱（postgres:16 → postgres、bitnami/redis → redis）。對不上回空字串。"""
    base = str(image or "").lower().split("@")[0].split(":")[0].split("/")[-1]
    for n, rx in _SOFTWARE_RE:
        if rx.fullmatch(base) or base == n:
            return n
    return base


def mentioned_software(text: str) -> List[str]:
    """句子裡提到的軟體，照出現的順序、不重複。"""
    hits = []
    for n, rx in _SOFTWARE_RE:
        m = rx.search(text or "")
        if m:
            hits.append((m.start(), n))
    return [n for _, n in sorted(hits)]


def other_software(text: str, image: str) -> List[str]:
    """句子裡提到、但不是這次要部署的軟體。"""
    fam = _family(image)
    return [n for n in mentioned_software(text) if n != fam]


def multi_service_notice(text: str, image: str, app_name: str = "") -> Optional[str]:
    others = other_software(text, image)
    if not others or not image:
        return None
    names = "、".join(display(n) for n in others)
    db = next((n for n in others if n in DATABASES), None)
    example = (f"例如「幫我部署 {display(db)}，名字叫 {app_name or 'my'}-db，資料要保存」" if db
               else f"例如「幫我部署 {display(others[0])}」")
    return (f"一次只能部署一個服務：這張部署單只會部署 {display(_family(image))}"
            + (f"（{app_name}）" if app_name else "") + f"。你也提到 {names}，"
            f"這次不會一起部署，請在這個部署完成後再分別跟我說，{example}。")


# ── 預算 ──────────────────────────────────────────────────────────────
_BUDGET_CUE = re.compile(r"預算|不要超過|不超過|不能超過|以內|之內|最多|上限|控制在|頂多")
_USD_RE = re.compile(r"(?:US\s*)?\$\s*(\d+(?:\.\d+)?)|(\d+(?:\.\d+)?)\s*(?:塊)?\s*(?:美金|美元|usd|USD|刀)")


def budget_usd(text: str) -> Optional[float]:
    """句子裡講的每月預算（美金）。要有「預算／不超過／以內」這類說法，金額前後 20 個字內；沒有就回 None。"""
    text = text or ""
    for m in _USD_RE.finditer(text):
        around = text[max(0, m.start() - 20):m.end() + 6]
        if _BUDGET_CUE.search(around):
            try:
                v = float(m.group(1) or m.group(2))
            except (TypeError, ValueError):
                continue
            if v > 0:
                return v
    return None


def budget_notice(budget: Optional[float], monthly_usd, multi: bool = False) -> Optional[str]:
    if not budget or monthly_usd is None:
        return None
    try:
        est = float(monthly_usd)
    except (TypeError, ValueError):
        return None
    b = f"{budget:g}"
    tail = "；你提到的其他服務另外計費，加起來要一起算進預算" if multi else ""
    if est > budget:
        return (f"超過預算：你的預算是每月 {b} 美金，這份規格估計每月約 {est:g} 美金（依公有雲牌價粗估）。"
                f"可以在部署單減少副本數，或調低每個副本的 CPU、記憶體{tail}。")
    return f"預算：你的預算是每月 {b} 美金，這份規格估計每月約 {est:g} 美金（依公有雲牌價粗估），在預算內{tail}。"


# ── 只開 1 個副本卻要求不能中斷 ──────────────────────────────────────────
_NO_DOWNTIME_RE = re.compile(r"不能卡|不要卡|不可以卡|不能斷|不要斷|不能停|不要停|不能掛|不要掛|不中斷|不能中斷|"
                             r"高可用|穩定|不當機|不能當機|24\s*小時|全天")


def ha_notice(text: str, replicas, monthly_usd=None, budget: Optional[float] = None) -> Optional[str]:
    try:
        n = int(replicas or 1)
    except (TypeError, ValueError):
        return None
    m = _NO_DOWNTIME_RE.search(text or "")
    if n != 1 or not m:
        return None
    head = (f"你提到「{m.group(0)}」，但目前只開 1 個副本：它重新啟動或更新的時候，服務會中斷幾秒到幾十秒。"
            "建議在部署單把副本數改成 2")
    try:
        double = round(float(monthly_usd) * 2, 2) if monthly_usd is not None else None
    except (TypeError, ValueError):
        double = None
    if double is None:
        return head + "（費用大約變成兩倍）。"
    if budget and double > budget:
        # 不中斷和預算互相衝突：兩個都講清楚，讓使用者決定（不自動調）
        return (head + f"，但費用會變成每月約 {double:g} 美金，超過你的預算 {budget:g} 美金。"
                "可以改成 2 個副本、同時把每個副本的 CPU 和記憶體調低一半，費用大約不變；或接受偶爾中斷，維持 1 個副本。")
    return head + f"，費用會變成每月約 {double:g} 美金。"


# ── 「最新版」──────────────────────────────────────────────────────────
def latest_notice(image: str) -> Optional[str]:
    """映像檔沒寫版本或寫 latest：每次重新部署可能拿到不同版本，出問題時也換不回原本那一版（審查也會提醒）。"""
    img = str(image or "").split("@")[0]
    last = img.split("/")[-1]
    if not img or (":" in last and not last.endswith(":latest")):
        return None
    name = last.split(":")[0]
    return (f"映像檔 {img} 沒有固定版本（等於 latest，最新版）：每次重新部署可能拿到不同版本，出問題時也換不回原本那一版。"
            f"建議在部署單改成固定的版本號，例如 {name}:<版本號>（版本號可以在 Docker Hub 的 {name} 頁面查）。")


# ── 密碼強度 ──────────────────────────────────────────────────────────
_COMMON_PW = {"password", "passw0rd", "123456", "12345678", "123456789", "qwerty", "admin", "root", "test", "1234",
              "111111", "000000", "abc123", "letmein", "changeme"}
_WEAK_PW_RE = re.compile(r"^(?:admin|root|user|test|pass|password|qwerty|abc|demo|guest)\d{0,6}$|^\d+$|^[a-z]+$", re.I)


def weak_password(pw: str) -> bool:
    s = str(pw or "").strip()
    return bool(s) and (len(s) < 10 or s.lower() in _COMMON_PW or bool(_WEAK_PW_RE.match(s)))


WEAK_PASSWORD_NOTICE = ("你指定的資料庫密碼太簡單，很容易被猜到（例如 admin、123456 加幾個數字）。"
                        "建議在部署單把密碼欄位清空，讓系統自動產生一組隨機密碼，存在 Secret 裡。")


# ── 「其他描述」裡已經有別的地方處理過的 ───────────────────────────────
_CONCURRENCY_RE = re.compile(r"\d+\s*(?:個)?\s*(?:人|位|名|users?)|同時在線|同時上線|同時使用|在線", re.I)
_NAME_CUE_RE = re.compile(r"名字|名稱|叫做|取名|命名|叫「")


def covered_elsewhere(evidence: str, image: str) -> bool:
    """部署單上別的地方已經回應過的描述（不要再列進「沒辦法自動處理」，避免同一句話一邊說照做、一邊說沒處理）：
    講到這次部署的軟體本身、講到別的軟體（多服務提醒會說明）、預算（預算提醒）、人數（情境推算）、名稱（服務名稱欄位）。"""
    ev = str(evidence or "")
    if not ev:
        return False
    if mentioned_software(ev):
        return True
    return bool(budget_usd(ev) is not None or _BUDGET_CUE.search(ev) and _USD_RE.search(ev)
                or _CONCURRENCY_RE.search(ev) or _NAME_CUE_RE.search(ev))
