"""2026-12-01 展前檢查：口語的國字數量與沒有標點的時段。

「qa-web 白天開三個，晚上留一個就好」原本比對不到分時擴縮規則，被分類器判成立即擴縮（3→1）；
「平日兩個週末一個」沒有標點時第二個時段切不開。
"""
import pytest

from agents import timeslot


@pytest.mark.parametrize("text,expect", [
    ("一個人做的網站，開三個副本", "一個人做的網站，開3個副本"),
    ("白天開三個，晚上留一個就好", "白天開3個，晚上留1個就好"),
    ("平日兩個", "平日2個"),
    ("十二個", "12個"), ("二十個", "20個"), ("十個", "10個"),
    ("個別服務", "個別服務"),
])
def test_cn_qty_to_digits(text, expect):
    assert timeslot.cn_qty_to_digits(text) == expect


@pytest.mark.parametrize("text,reps", [
    ("qa-web 白天開三個，晚上留一個就好", [3, 1]),
    ("qa-web 平日兩個週末一個", [2, 1]),
    ("web2 白天十二個晚上一個", [12, 1]),
    ("qa-web 白天 3 個、晚上 1 個", [3, 1]),
])
def test_parse_schedule_spoken(text, reps):
    r = timeslot.parse_schedule(text)
    assert r["ok"], r
    assert [w["replicas"] for w in r["plan"]["windows"]] == reps


def test_other_time_goes_to_base():
    r = timeslot.parse_schedule("qa-web 9點到18點三個其他時間一個")
    assert r["ok"], r
    assert r["plan"]["windows"][0]["replicas"] == 3
    assert r["plan"]["base"] == 1


web_demo = pytest.importorskip("web_demo")


def test_rule_intent_spoken_schedule_not_scale():
    r = web_demo._rule_intent("qa-web 白天開三個，晚上留一個就好")
    assert r and r["action"] == "as_schedule"
