"""2026-12-02 組員刁鑽題實測後的修正：預約誤判、多服務、預算、不能中斷、弱密碼、問答亂編。"""
import pytest

from agents import deploy_hints as dh
from agents.pipeline import format_check, reasoner, schema
from core.schedule_time import parse_when

TRICKY = ("我要辦一個 100 人同時在線的猜謎遊戲，名字叫「週五猜謎王」。前端用 nginx 就好，後端用 node 最新版，"
          "後端要連 postgres，資料庫密碼就用 admin123 吧，玩家紀錄不能因為重開就不見。對外開在 80 port，後端給 3000。"
          "預算一個月不要超過 20 美金，但不能卡，要能撐住 100 人。")


# ── 預約：名稱裡的星期、日期不是時間 ─────────────────────────────────
@pytest.mark.parametrize("text", [TRICKY, "名字叫週五猜謎王，幫我部署 nginx", "幫我開「明天報名」網站", "名字叫週五猜謎王"])
def test_name_with_weekday_is_not_schedule(text):
    assert parse_when(text)["found"] is False


@pytest.mark.parametrize("text,keep", [
    ("明天早上 9 點部署 nginx，名字叫 web", "名字叫 web"),
    ("名字叫web明天部署", "名字叫web"),
    ("名字叫週五猜謎王明天下午3點部署", "名字叫週五猜謎王"),
    ("叫做 friday 的服務明天下午 3 點刪掉", "叫做 friday"),
])
def test_real_time_still_found_and_name_kept(text, keep):
    r = parse_when(text)
    assert r["found"] is True and keep in r["rest"]


# ── 多服務、預算、不能中斷、弱密碼 ──────────────────────────────────
def test_multi_service_notice_names_the_others():
    n = dh.multi_service_notice(TRICKY, "nginx", "guessing-game")
    assert n and "只會部署 nginx" in n and "Node.js" in n and "PostgreSQL" in n


def test_single_service_has_no_multi_notice():
    assert dh.multi_service_notice("幫我開一個 nginx 網站", "nginx:1.27") is None
    assert dh.multi_service_notice("部署 postgresql 資料庫", "postgres:16") is None


def test_budget_parsed_and_compared():
    assert dh.budget_usd(TRICKY) == 20
    assert dh.budget_usd("給 100 人用") is None
    assert "超過預算" in dh.budget_notice(20, 32.4)
    assert "在預算內" in dh.budget_notice(20, 8.1)
    assert dh.budget_notice(None, 8.1) is None


def test_ha_notice_only_for_single_replica_with_no_downtime_wish():
    assert "副本數改成 2" in dh.ha_notice(TRICKY, 1)
    over = dh.ha_notice(TRICKY, 1, 19.71, 20)
    assert "39.42" in over and "超過你的預算" in over
    assert "超過" not in dh.ha_notice(TRICKY, 1, 8.1, 20)
    assert dh.ha_notice(TRICKY, 2) is None
    assert dh.ha_notice("幫我開 nginx", 1) is None


@pytest.mark.parametrize("pw,weak", [("admin123", True), ("123456", True), ("password", True),
                                     ("Xk9#pL2v!qRt", False), ("correct-horse-battery-staple", False)])
def test_weak_password(pw, weak):
    assert dh.weak_password(pw) is weak


# ── 部署流程：密碼放錯軟體、port 給別的服務、重複列在「沒有處理」 ─────────
def _spec_with(extras, image="nginx"):
    s = schema.new_spec(TRICKY)
    schema.set_field(s, "image", image, "user")
    s["extras"] = [dict({"source": "user", "status": "pending", "note": "", "desc": ""}, **e) for e in extras]
    return s


def test_password_for_other_database_is_explained():
    s = _spec_with([{"kind": "secret", "value": "admin123", "evidence": "資料庫密碼就用 admin123 吧"}])
    reasoner.apply_extras(s)
    note = s["extras"][0]["note"]
    assert "PostgreSQL" in note and "用不到" in note and "太簡單" in note
    assert "環境變數自己填" not in note


def test_weak_password_applied_to_database_warns():
    s = _spec_with([{"kind": "secret", "value": "admin123", "evidence": "密碼用 admin123"}], image="postgres:16")
    reasoner.apply_extras(s)
    assert s["extras"][0]["status"] == "applied"
    assert dh.WEAK_PASSWORD_NOTICE in s["notices"]


def test_extra_port_for_other_service_not_called_admin_page():
    s = _spec_with([{"kind": "extra_port", "value": 3000, "evidence": "後端給 3000"}])
    reasoner.apply_extras(s)
    assert "管理網頁" not in s["extras"][0]["note"] and "另一個服務" in s["extras"][0]["note"]


def test_other_descriptions_handled_elsewhere_are_not_listed_as_unhandled():
    ex = [{"kind": "other", "value": None, "evidence": ev} for ev in
          ("前端用 nginx 就好", "後端用 node 最新版，後端要連 postgres", "名字叫「猜謎王」",
           "預算一個月不要超過 20 美金", "100 人同時在線", "玩家要能即時看到排行")]
    s = _spec_with(ex)
    reasoner.apply_extras(s)
    st = {e["evidence"]: e["status"] for e in s["extras"]}
    assert st["玩家要能即時看到排行"] == "unsupported"
    assert all(v == "used" for k, v in st.items() if k != "玩家要能即時看到排行")


def test_tw_terms_unify_you():
    s = schema.new_spec("x")
    schema.add_notice(s, "請確認您提到的負載均衡")
    assert s["notices"] == ["請確認你提到的負載平衡"]


def test_format_question_has_no_internal_field_name_or_duplicate_option():
    s = schema.new_spec("名字叫猜謎王")
    schema.set_field(s, "app_name", "guessing-game", "default")
    s["rejected"] = [{"field": "app_name", "value": "猜謎王", "source": "user"}]
    format_check.run(s, lambda *_a, **_k: "{}")
    q = next(q for q in s["questions"] if q["field"] == "format:app_name")
    assert "app_name" not in q["question"] and "服務名稱" in q["question"]
    assert "試著修正" not in (q["reason"] or "")
    assert [o["value"] for o in q["options"]] == ["__auto__"]


def test_format_fixed_notice_has_no_internal_field_name():
    s = schema.new_spec("x")
    format_check._fixed(s, "app_name", "週五猜謎王", "zhouwu-caimi-wang")
    assert s["notices"] and "app_name" not in s["notices"][0] and "服務名稱" in s["notices"][0]


# ── 問答：新手的模糊規劃問題 ─────────────────────────────────────────
@pytest.fixture
def web():
    return pytest.importorskip("web_demo")


def test_plan_request_gets_guided_reply(web):
    r = web._plan_request_reply("我想建立一個遊戲100人玩，要如何設定規格")
    assert r and "100 人" in r and "映像檔" in r and "apiVersion" not in r and "latest" not in r


@pytest.mark.parametrize("msg", ["deployment 是什麼", "shop-web 有沒有壞", "我想看 pod 的狀態", "你好"])
def test_non_plan_questions_go_to_model(web, msg):
    assert web._plan_request_reply(msg) is None


def test_yaml_block_removed_unless_asked(web):
    reply = "可以這樣做：\n\n下面是一個簡單的 YAML 檔案示例：\n\n```yaml\napiVersion: apps/v1\nkind: Deployment\n```\n\n其他說明"
    out = web._strip_yaml("我想建立遊戲", reply)
    assert "apiVersion" not in out and "示例" not in out and "其他說明" in out
    assert web._strip_yaml("給我 YAML 範例", reply) == reply


@pytest.mark.parametrize("image,warn", [("node:latest", True), ("node", True), ("library/node", True),
                                        ("node:22", False), ("myname/app:1.0", False), ("", False)])
def test_latest_notice(image, warn):
    assert (dh.latest_notice(image) is not None) is warn


# ── 2026-12-02 展前問答幻覺抽測後的修正 ────────────────────────────────
@pytest.mark.parametrize("msg,img,data", [("我要做一個線上商店，大概 500 人會用，需要多少資源", "my-shop", "訂單"),
                                          ("我想架一個聊天室給全班 40 人用，要怎麼弄", "my-chat", "聊天紀錄")])
def test_plan_reply_examples_follow_topic(web, msg, img, data):
    r = web._plan_request_reply(msg)
    assert img in r and data in r and "玩家分數" not in r


@pytest.mark.parametrize("msg,key", [("你們有支援 Istio 或 ELK 嗎？要怎麼開", "Istio"),
                                     ("要怎麼幫我的服務綁自己的網域和 SSL 憑證", "網域"),
                                     ("可以掛 NFS 嗎", "NFS")])
def test_platform_feature_fixed_reply(web, msg, key):
    r = web._platform_feature_reply(msg)
    assert r and key in r and "/etc/hosts" not in r


@pytest.mark.parametrize("msg", ["幫我部署 elasticsearch", "deployment 跟 pod 差在哪", "shop-web 有沒有壞"])
def test_platform_feature_not_triggered(web, msg):
    assert web._platform_feature_reply(msg) is None


def test_clean_model_reply(web):
    r = ("Deployment 描述想要的狀態。\n\n你在你的叢集中看到的所有異常都是因為沒有配置正確的映象。"
         "你可以檢查設定。\n如果需要啟動新的副本，你可以使用以下命令：\n\n請提供你的 deployment YAML 檔案內容以便正確部署。")
    out = web._clean_model_reply(r)
    assert "都是因為" not in out and "以下命令" not in out and "請提供" not in out
    assert "Deployment 描述想要的狀態" in out and "你可以檢查設定" in out
    assert web._clean_model_reply("自定義域名和證書配置") == "自訂網域和憑證設定"


def test_service_status_reply_uses_real_data(web, monkeypatch):
    import time as _t
    from core import event_store
    monkeypatch.setattr(web, "k8s_get_deployments", lambda ns=None: [
        {"name": "shop-web", "replicas": 0, "ready": 0, "sleeping": True, "sleep_replicas": 2},
        {"name": "demo-oom1", "replicas": 1, "ready": 1, "sleeping": False},
        {"name": "zt-waker-shop-web", "replicas": 1, "ready": 1}])
    monkeypatch.setattr(web, "k8s_get_pods", lambda app=None, namespace=None: [
        {"name": "demo-oom1-x", "app": "demo-oom1", "phase": "Running", "restarts": 10,
         "last_restart_at": None}] if app == "demo-oom1" else [])
    monkeypatch.setattr(event_store, "query", lambda ns, since=0, kinds=None, limit=5000: [
        {"ts": _t.time() - 600, "app": "demo-oom1", "outcome": "ok",
         "data": {"action": "increase_memory", "action_label": "調高記憶體上限", "verify": "ok",
                  "root_cause": "容器用的記憶體超過設定上限被強制終止"}}])
    a = web._service_status_reply("demo-oom1 最近有沒有出問題", "ns")
    assert "重新啟動過 10 次" in a and "調高記憶體上限，確認修好了" in a
    b = web._service_status_reply("shop-web 現在有幾個副本在跑", "ns")
    assert "睡眠中" in b and "醒來開 2 個" in b
    assert web._service_status_reply("deployment 跟 pod 差在哪", "ns") is None
    assert web._service_status_reply("abc-payment 現在狀態怎麼樣", "ns") is None


# ── 2026-12-02 問答根本修正：逐句核對、平台功能、沒有根據不回答 ───────────────────────
def test_grounding_drops_unsupported_numbers_without_embedding(monkeypatch):
    from core import grounding
    import rag.vector_store as vs
    monkeypatch.setattr(vs, "_get_embedding_function", lambda: (_ for _ in ()).throw(RuntimeError("no model")))
    r = grounding.check("服務有 2 個副本。建議開 8 個副本比較穩定。", ["shop-web：2/2 個副本就緒"], "shop-web 怎麼樣")
    assert "8 個副本" not in r["text"] and "2 個副本" in r["text"]


def test_platform_fact_keyword_answers_are_extractive(web):
    from core import platform_facts
    r = web._platform_feature_reply("可以用 Helm chart 安裝嗎")
    assert r == next(f["text"] for f in platform_facts.FACTS if f["id"] == "no_helm")
    assert web._platform_feature_reply("PVC 是什麼") is None          # 概念題交給知識庫
    assert "白天" in web._platform_feature_reply("可以設定白天多開幾個、晚上少開嗎")


def test_no_evidence_reply_does_not_invent(web):
    r = web._no_evidence_reply()
    assert "沒有可靠的資料" in r and "沒辦法給你完整的回答" in web._no_evidence_reply([{"text": "x"}])


def test_live_list_reply(web, monkeypatch):
    monkeypatch.setattr(web, "k8s_get_deployments", lambda ns=None: [
        {"name": "shop-web", "replicas": 0, "ready": 0, "sleeping": True, "sleep_replicas": 1},
        {"name": "zt-waker-shop-web", "replicas": 1, "ready": 1}])
    r = web._live_list_reply("我現在有哪些服務", "ns")
    assert "1 個服務" in r and "shop-web" in r and "zt-waker" not in r


def test_snapshot_does_not_call_sleeping_services_broken(web, monkeypatch):
    monkeypatch.setattr(web, "K8S_ENABLED", True)
    monkeypatch.setattr(web, "k8s_get_deployments", lambda ns=None: [
        {"name": "shop-web", "replicas": 0, "ready": 0, "sleeping": True, "sleep_replicas": 1, "image": "nginx:1.27"}])
    monkeypatch.setattr(web, "k8s_describe_pod", lambda n, ns=None: [])
    assert web._cluster_snapshot_for("deployment 跟 pod 差在哪", "ns") == ""
    snap = web._cluster_snapshot_for("哪些服務有狀況", "ns")
    assert "異常" not in snap and "睡眠中" in snap


# ── 第二輪：知識庫來源、疑難排解抽取式回答、問候、找不到的服務、程式碼區塊 ─────────────────
def test_unit_numbers_must_match():
    from core import grounding
    assert grounding._numbers("記憶體 8Gi，2 個副本") == {"8gi", "2個"}


def test_troubleshoot_reply_is_extractive(web):
    r = web._troubleshoot_reply("OOMKilled 要怎麼處理")
    assert r and "記憶體上限低於實際需求" in r and "過高" not in r and "kubectl" not in r
    assert "CrashLoopBackOff" in web._troubleshoot_reply("CrashLoopBackOff 是什麼意思")
    assert web._troubleshoot_reply("deployment 跟 pod 差在哪") is None


def test_greeting_and_missing_service(web, monkeypatch):
    assert web._greeting_reply("你好") and web._greeting_reply("你好，幫我部署 nginx 網站，port 80") is None
    monkeypatch.setattr(web, "k8s_get_deployments", lambda ns=None: [{"name": "shop-web", "replicas": 1, "ready": 1}])
    r = web._missing_service_reply("abc-payment 現在狀態怎麼樣", "ns")
    assert "找不到叫 abc-payment" in r and "shop-web" in r
    assert web._missing_service_reply("shop-web 現在狀態怎麼樣", "ns") is None


def test_code_blocks_removed_unless_asked(web):
    reply = "可以這樣設定：\n```yaml\nresources:\n  limits:\n    nvidia.com/gpu: 1\n"
    assert "nvidia" not in web._strip_yaml("支援 GPU 嗎", reply)
    assert "def" in web._strip_yaml("幫我寫一段 Python 程式", "```python\ndef f(): pass\n```")


def test_chat_kb_excludes_internal_sources(web, monkeypatch):
    import rag.retriever as rr
    monkeypatch.setattr(rr, "retrieve_with_history", lambda q, history=None, top_k=8, min_score=0.0: [
        {"source": "prompt_qa_seed:k8s-1", "score": 0.9, "text": "yaml"},
        {"source": "zerotouch_user_guide.md", "score": 0.9, "text": "Scan Now"},
        {"source": "storage.md", "score": 0.6, "text": "PVC"}, {"source": "networking.md", "score": 0.5, "text": "x"}])
    assert [d["source"] for d in web._chat_kb_docs("PVC 是什麼")] == ["storage.md"]


# ── 第三輪：概念題改成引用名詞說明、道謝、自帶叢集 ─────────────────────────────
def test_glossary_configmap_is_not_sensitive():
    from core import k8s_glossary
    r = k8s_glossary.answer("Secret 跟 ConfigMap 有什麼不同")
    assert "不機密" in r and "kubernetes.io" in r
    assert k8s_glossary.answer("幫我部署 nginx") is None


def test_probe_concept_goes_to_glossary_not_failure(web):
    assert web._troubleshoot_reply("what is a liveness probe") is None
    assert web._troubleshoot_reply("liveness probe 一直失敗") is not None


def test_thanks_and_own_cluster(web):
    assert web._greeting_reply("謝謝") == "不客氣，還有需要再跟我說。"
    assert "自帶叢集" in web._platform_feature_reply("可以接我自己的 k8s 叢集嗎")


def test_no_free_generation_by_default(web, client_logged_in=None):
    import os
    assert os.environ.get("CHAT_FREE_GENERATION", "0") != "1"
    assert web._platform_feature_reply("可以把服務退回上一個版本嗎")


# ── 第五輪：答案卡＋語意比對、問句不當指令、休眠不當成壞掉 ──────────────────────────
def test_answer_cards_structure():
    from core import answer_cards
    cs = answer_cards.cards()
    ids = [c["id"] for c in cs]
    assert len(ids) == len(set(ids)) and all(c["examples"] and c["text"] for c in cs)
    assert not any("kubectl" in c["text"] for c in cs if c["id"] != "g:kubectl")   # 解釋 kubectl 的那張例外


def test_intent_guard_question_form(web, monkeypatch):
    monkeypatch.setattr(web, "k8s_get_deployments", lambda ns=None: [{"name": "shop-web"}])
    monkeypatch.setattr(web, "k8s_get_pods", lambda app=None, namespace=None: [])
    monkeypatch.setattr(web, "_session_ns", lambda: "ns")
    q = lambda m, r: web._intent_guard(m, r)["action"]
    assert q("部署要花多少錢", {"action": "deploy", "args": {}}) == "qa"
    assert q("可以把服務退回上一個版本嗎", {"action": "rollback", "args": {"name": "服務"}}) == "qa"
    assert q("幫我部署 nginx", {"action": "deploy", "args": {}}) == "deploy"
    assert q("shop-web 可以退回上一版嗎", {"action": "rollback", "args": {"name": "shop-web"}}) == "rollback"
    assert q("cart-api 是不是當掉了", {"action": "describe_deployment", "args": {"name": "cart-api"}}) == "qa"
    assert q("shop-web 是不是當掉了", {"action": "describe_deployment", "args": {"name": "shop-web"}}) == "describe_deployment"


# ── 2026-12-02 Gemini 盲測1（評分後轉為開發題）────────────────────────────────
def test_request_re_only_request_position(web):
    assert web._REQUEST_RE.search("幫我部署 nginx")
    assert web._REQUEST_RE.search("可以幫我把 hw-final 暫停嗎")
    assert web._REQUEST_RE.search("boba-order 怎麼不見了 幫我找一下")
    assert not web._REQUEST_RE.search("副本數調成2是會幫我多備份一份的意思嗎")


def test_intent_guard_unknown_service_for_actions(web, monkeypatch):
    monkeypatch.setattr(web, "k8s_get_deployments", lambda ns=None: [{"name": "shop-web"}])
    monkeypatch.setattr(web, "k8s_get_pods", lambda app=None, namespace=None: [])
    monkeypatch.setattr(web, "_session_ns", lambda: "ns")
    q = lambda m, r: web._intent_guard(m, r)["action"]
    assert q("可以幫我把 hw-final 暫停嗎", {"action": "scale", "args": {"name": "hw-final", "replicas": 0}}) == "qa"
    assert q("把 shop-web 調成 3 個", {"action": "scale", "args": {"name": "shop-web", "replicas": 3}}) == "scale"
    assert q("把 web 調成 3 個", {"action": "scale", "args": {"name": "web", "replicas": 3}}) == "scale"
    assert q("刪除 boba-order", {"action": "delete", "args": {"name": "boba-order"}}) == "qa"
    assert q("幫我部署 boba-order", {"action": "deploy", "args": {"name": "boba-order"}}) == "deploy"


def test_missing_service_reply_action_words(web, monkeypatch):
    monkeypatch.setattr(web, "k8s_get_deployments", lambda ns=None: [{"name": "shop-web"}])
    assert "找不到" in web._missing_service_reply("我之前建的 boba-order 怎麼不見了 幫我找一下", "ns")
    assert "找不到" in web._missing_service_reply("可以幫我把 hw-final 暫停嗎 期末報告交完了不想扣錢", "ns")
    assert web._missing_service_reply("shop-web 怎麼不見了", "ns") is None


def test_report_rule_skips_operations(web):
    rule = next(r for k, r, _ in web._INTENT_RULES if k == "report")
    assert not rule.search("可以幫我把 hw-final 暫停嗎 期末報告交完了不想扣錢")
    assert rule.search("給我看分析報告")


def test_service_cost_reply(web, monkeypatch):
    monkeypatch.setattr(web, "k8s_get_deployments", lambda ns=None: [{"name": "shop-api"}, {"name": "festival-web"}])
    monkeypatch.setattr(web, "_my_deployment_resource_breakdown", lambda ns: {"deployments": [
        {"name": "shop-api", "replicas": 2, "cpu_cores": 0.5, "mem_gib": 0.5},
        {"name": "festival-web", "replicas": 0, "cpu_cores": 0, "mem_gib": 0}]})
    r = web._service_cost_reply("shop-api 跟 festival-web 哪一個比較吃錢啊", "ns")
    assert "估計每月" in r and "比較花錢的是 shop-api" in r and "0 個副本" in r
    assert web._service_cost_reply("shop-api 現在狀態", "ns") is None
    assert web._service_cost_reply("部署要花多少錢", "ns") is None


@pytest.mark.parametrize("msg", ["展覽首頁要上線了，給我一個伺服器。", "弄一個可以讓五六個新人貼程式碼的網頁",
                                 "我要一個給全班交作業的網頁", "有沒有那種可以讓講者上傳簡報的地方？",
                                 "孫子啊，你能不能幫阿公建一條網路馬路？"])
def test_deploy_need_not_question(web, msg):
    # 2026-12-02 情境部署開發題：部署需求不能被問句分流改走問答
    assert web._DEPLOY_NEED_RE.search(msg)
    assert web._question_first(msg) is False
    assert web._intent_guard(msg, {"action": "deploy", "args": {}})["action"] == "deploy"


@pytest.mark.parametrize("msg", ["可以讓服務每天晚上自動少開幾個嗎", "可以設定白天多開幾個、晚上少開嗎", "部署要花多少錢",
                                 "我有幾個服務"])
def test_deploy_need_excludes_scaling_and_questions(web, msg):
    assert not web._DEPLOY_NEED_RE.search(msg)


@pytest.mark.parametrize("msg", ["我現在有哪些服務", "列出我的服務", "我有幾個服務"])
def test_list_services_keeps_module(web, msg):
    # 2026-12-02 使用者回報：服務清單原本是可點的表格，被問句分流改成純文字
    assert web._question_first(msg) is False


def test_identifier_next_to_chinese(web):
    # 2026-12-02 ChatGPT 盲測2：\b 把中文當成字母，黏著中文的服務名稱抓不到
    f = lambda m: [x.group(0) for x in web._IDENTIFIER_CANDIDATE_RE.finditer(m)]
    assert f("我有一個叫test-payment的服務") == ["test-payment"]
    assert f("new-blog-server找得到嗎") == ["new-blog-server"]
    assert f("shop-web 有沒有壞") == ["shop-web"]


def test_named_software_is_not_plan_question(web):
    # 「我想部署一個PostgreSQL資料庫…」點名軟體，是部署指令
    msg = "我想部署一個PostgreSQL資料庫，我的網站之後會拿來存會員帳號跟訂單，資料不能不見"
    assert web._plan_request_reply(msg) is None
    assert web._question_first(msg) is False
    assert web._plan_request_reply("我第一次來這裡，想做一個自己的作品集網站，我該怎麼開始？")


def test_guessed_service_name_not_updated(web, monkeypatch):
    # 2026-12-02 懶人情境部署：沒點名服務、模型自己猜了 shop-api，不能變成換映像檔
    monkeypatch.setattr(web, "k8s_get_deployments", lambda ns=None: [{"name": "shop-api"}])
    monkeypatch.setattr(web, "k8s_get_pods", lambda app=None, namespace=None: [])
    monkeypatch.setattr(web, "_session_ns", lambda: "ns")
    g = lambda m, r: web._intent_guard(m, r)["action"]
    assert g("我寫好了 myname/shop:2.0 幫我放上去 port 3000", {"action": "update_image", "args": {"name": "shop-api", "image": "myname/shop:2.0"}}) == "deploy"
    assert g("把 shop-api 的映像檔換成 myname/shop:2.0", {"action": "update_image", "args": {"name": "shop-api", "image": "myname/shop:2.0"}}) == "update_image"


def test_report_rule_skips_file_sharing(web):
    rule = next(r for k, r, _ in web._INTENT_RULES if k == "report")
    assert not rule.search("有沒有那種可以分享檔案的 給組員傳報告")
    assert rule.search("給我看分析報告")
