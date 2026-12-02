"""問答回覆的逐句核對（2026-12-02）。

根據：
- Joren et al., "Sufficient Context: A New Lens on Retrieval Augmented Generation Systems"（ICLR 2025）：
  資料不夠時，模型傾向編答案而不是放棄回答 → 資料不夠就不讓模型自由回答（web_demo 的「資料夠不夠」閘門）。
- Dhuliawala et al., "Chain-of-Verification Reduces Hallucination in LLMs"（ACL Findings 2024）、
  NLI 逐句歸因（每句當假設、根據資料當前提）→ 回覆送出前逐句核對，沒有根據的句子刪掉。

這裡用 bge-m3 向量相似度代替 NLI 模型（本機沒有中文 NLI 模型，加一個模型展前來不及驗證）。
已知比 NLI／大模型裁判弱（Auto-GDA, arXiv 2410.03461：輕量判斷器比大模型低約 20% ROC-AUC），
所以另外加一條確定性的數字檢查：回覆裡的數字一定要在根據資料或問題裡出現過。
"""
from __future__ import annotations

import re
from typing import Dict, List

SIM_MIN = 0.72          # 開發題校準：沒根據的句子 0.585～0.68、有根據的 0.763～0.951（11 句，experiments/chat_grounding/calibrate.py）
_SENT_SPLIT = re.compile(r"(?<=[。！？!?])|\n+")
_NUM_RE = re.compile(r"\d+(?:\.\d+)?")
_SKIP_RE = re.compile(r"^[\s\-*#>•\d.、)）]*$")
# 不是事實陳述的句子：問句、客套、引導（「請到…」「可以跟我說…」）不核對
_NON_CLAIM_RE = re.compile(r"[？?]\s*$|^(?:你好|嗨|哈囉|謝謝|不客氣|好的|沒問題)|請(?:到|在|說|告訴|直接)|跟我說|告訴我|"
                           r"可以說「|例如「")


def split_sentences(text: str) -> List[str]:
    return [s.strip() for s in _SENT_SPLIT.split(text or "") if s and s.strip() and not _SKIP_RE.match(s)]


_LIST_MARK_RE = re.compile(r"(?m)^\s*(?:\d+[.、)）]|[-*•])\s*")


_NUM_UNIT_RE = re.compile(r"(\d+(?:\.\d+)?)\s*(Gi|Mi|Ki|GB|MB|KB|m(?![a-z])|%|個|人|台|核|秒|分鐘|小時|天|週|月|美金|美元|次)?", re.I)


def _numbers(s: str) -> set:
    """句子裡的「數字＋單位」（條列編號「1.」「2、」不算）。單位要一起對：根據資料寫 1Gi、回覆寫 8Gi 不算有根據，
    單獨一個數字 8 在別的地方出現過也不能拿來撐「8Gi」（2026-12-02 第二輪：GPU 題的編造 YAML）。"""
    return {(n + (u or "").lower()) for n, u in _NUM_UNIT_RE.findall(_LIST_MARK_RE.sub("", s or ""))}


def check(reply: str, evidence: List[str], question: str = "") -> Dict:
    """逐句核對。回傳 {kept, dropped, ratio_dropped, text}。evidence 是根據資料的片段（平台功能、現況、知識庫）。

    embedding 不能用時，只做數字檢查（不因為核對工具壞掉就把整段回答刪掉）。
    """
    sents = split_sentences(reply)
    units = [u for e in evidence for u in split_sentences(e) if len(u) >= 4]
    ev_text = "\n".join(evidence) + "\n" + (question or "")
    ev_nums = _numbers(ev_text)
    claims = [s for s in sents if len(s) >= 8 and not _NON_CLAIM_RE.search(s)]
    sims = {}
    if claims and units:
        try:
            from rag.vector_store import _get_embedding_function
            ef = _get_embedding_function()
            uv = ef(units + [question] if question else units)
            cv = ef(claims)
            for s, v in zip(claims, cv):
                sims[s] = max(sum(a * b for a, b in zip(v, u)) for u in uv)
        except Exception:
            sims = {}
    kept, dropped = [], []
    for s in sents:
        bad_num = bool(_numbers(s) - ev_nums)
        weak = s in sims and sims[s] < SIM_MIN
        if s in claims and (bad_num or weak):
            dropped.append({"sentence": s, "sim": round(sims.get(s, -1), 3), "bad_number": bad_num})
        else:
            kept.append(s)
    n_claims = max(1, len(claims))
    text = reply or ""
    for d in dropped:   # 從原文拿掉，保留原本的段落和清單格式
        text = text.replace(d["sentence"], "")
    text = re.sub(r"(?m)^[ \t]*(?:[-*•]|\d+[.、)])?[ \t]*$\n?", "", text)
    text = re.sub(r"\n{3,}", "\n\n", text).strip()
    return {"kept": kept, "dropped": dropped, "ratio_dropped": len(dropped) / n_claims,
            "sims": {k: round(v, 3) for k, v in sims.items()}, "text": text}
