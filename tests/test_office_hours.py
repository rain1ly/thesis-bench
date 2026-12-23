"""#6 在线时段 / 排队 存储层测试 —— 校验、在线判定、下一时段、队列位置。"""
from __future__ import annotations

from datetime import datetime

import pytest

from core import qa_store


@pytest.fixture()
def db(tmp_path):
    return tmp_path / "test_office.db"


def test_seeded_office_hours_for_new_db(db):
    # 新库播种：张老师 2 段、刘老师 1 段；重复打开不翻倍
    a = qa_store.list_office_hours(db_path=db)
    b = qa_store.list_office_hours(db_path=db)
    assert len(a) == len(b) == 3
    assert any(h["owner"] == "张老师" for h in a)


def test_add_and_list_own_slots(db):
    qa_store.add_office_hour("张老师", 4, "9:00", "11:30", db_path=db)
    mine = qa_store.list_office_hours("张老师", db_path=db)
    assert any(h["weekday"] == 4 and h["start"] == "09:00" and h["end"] == "11:30" for h in mine)


def test_add_validation(db):
    with pytest.raises(ValueError):
        qa_store.add_office_hour("张老师", 7, "09:00", "10:00", db_path=db)
    with pytest.raises(ValueError):
        qa_store.add_office_hour("张老师", 4, "25:00", "10:00", db_path=db)
    with pytest.raises(ValueError):
        qa_store.add_office_hour("张老师", 4, "10:00", "10:00", db_path=db)
    with pytest.raises(ValueError):
        qa_store.add_office_hour("张老师", 4, "10:00", "09:00", db_path=db)
    with pytest.raises(ValueError):
        qa_store.add_office_hour("  ", 4, "09:00", "10:00", db_path=db)
    # 同一时段重复登记被拒（9:00 与 09:00 归一后相同）
    qa_store.add_office_hour("张老师", 5, "09:00", "10:00", db_path=db)
    with pytest.raises(ValueError):
        qa_store.add_office_hour("张老师", 5, "9:00", "10:00", db_path=db)


def test_delete_only_own(db):
    h = qa_store.add_office_hour("张老师", 4, "09:00", "10:00", db_path=db)
    assert not qa_store.delete_office_hour(h, "刘老师", db_path=db)
    assert qa_store.delete_office_hour(h, "张老师", db_path=db)
    assert not qa_store.delete_office_hour(h, "张老师", db_path=db)


def test_office_status_online_and_next(db):
    # 张老师种子：周二 19–21、周四 14–16。2026-12-24 是周四
    on = qa_store.office_status("张老师", datetime(2026, 12, 24, 14, 30), db_path=db)
    assert on["online"] and on["current"]["start"] == "14:00"
    off = qa_store.office_status("张老师", datetime(2026, 12, 24, 16, 0), db_path=db)
    assert not off["online"]
    # 周四 16:00 之后 → 下个时段周二 19:00（跨多天，按周几标注）
    assert off["next"].endswith("19:00") and "周二" in off["next"]
    # 周二 18:00（当天稍后）→ 今天 19:00
    soon = qa_store.office_status("张老师", datetime(2026, 12, 22, 18, 0), db_path=db)
    assert soon["next"] == "今天 19:00"
    # 周二 20:00 → online；周二 21:00 边界已结束
    assert qa_store.office_status("张老师", datetime(2026, 12, 22, 20, 0), db_path=db)["online"]
    assert not qa_store.office_status("张老师", datetime(2026, 12, 22, 21, 0), db_path=db)["online"]


def test_office_status_no_slots(db):
    st = qa_store.office_status("没设时段的老师", datetime(2026, 12, 24, 10, 0), db_path=db)
    assert st["online"] is False and st["next"] == "" and st["slots"] == []


def test_queue_position_assigned_fifo(db):
    a = qa_store.add_question("陈同学", "q1", assigned_to="张老师", db_path=db)
    b = qa_store.add_question("李同学", "q2", assigned_to="张老师", db_path=db)
    c = qa_store.add_question("王同学", "q3", assigned_to="刘老师", db_path=db)
    assert qa_store.queue_position(a, db_path=db) == {"waiting": True, "ahead": 0, "total": 2}
    assert qa_store.queue_position(b, db_path=db)["ahead"] == 1
    assert qa_store.queue_position(c, db_path=db)["total"] == 1


def test_queue_position_pool_separate_from_assigned(db):
    qa_store.add_question("陈同学", "私信张老师", assigned_to="张老师", db_path=db)
    p1 = qa_store.add_question("陈同学", "公开 q1", db_path=db)
    p2 = qa_store.add_question("李同学", "公开 q2", db_path=db)
    assert qa_store.queue_position(p1, db_path=db) == {"waiting": True, "ahead": 0, "total": 2}
    assert qa_store.queue_position(p2, db_path=db)["ahead"] == 1


def test_queue_position_not_waiting_after_review(db):
    rid = qa_store.add_question("陈同学", "q", assigned_to="张老师", db_path=db)
    qa_store.review(rid, "已通过", "答复", db_path=db)
    assert qa_store.queue_position(rid, db_path=db) == {"waiting": False, "ahead": 0, "total": 0}
    assert qa_store.queue_position(99999, db_path=db) == {"waiting": False, "ahead": 0, "total": 0}
