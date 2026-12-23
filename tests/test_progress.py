"""论文进度看板（#8）存储层与倒计时测试 —— 临时数据库，不碰演示数据。"""
from __future__ import annotations

import pytest

from core import qa_store


@pytest.fixture()
def db(tmp_path):
    return tmp_path / "test_progress.db"


def test_default_progress(db):
    p = qa_store.get_progress("陈同学", db_path=db)
    assert p == {"progress": "未开始", "deadline": ""}


def test_set_progress_persists_and_keeps_profile(db):
    qa_store.upsert_student("陈同学", "智能制造监控系统", "张老师", "自动化", db_path=db)
    qa_store.set_progress("陈同学", "初稿", "2026-12-26", db_path=db)
    p = qa_store.get_progress("陈同学", db_path=db)
    assert p == {"progress": "初稿", "deadline": "2026-12-26"}
    # 档案字段不能被进度写入覆盖（UPDATE 只动两列）
    info = qa_store.get_student("陈同学", db_path=db)
    assert info["thesis_title"] == "智能制造监控系统"
    assert info["advisor"] == "张老师"


def test_set_progress_creates_row_for_new_student(db):
    qa_store.set_progress("新同学", "修改中", "", db_path=db)
    p = qa_store.get_progress("新同学", db_path=db)
    assert p == {"progress": "修改中", "deadline": ""}


def test_invalid_stage_rejected(db):
    with pytest.raises(ValueError):
        qa_store.set_progress("陈同学", "瞎写的阶段", "", db_path=db)


def test_invalid_deadline_rejected(db):
    with pytest.raises(ValueError):
        qa_store.set_progress("陈同学", "初稿", "2026/12/26", db_path=db)


def test_progress_alert_states():
    overdue = qa_store.progress_alert("2026-12-20", today="2026-12-23")
    assert overdue["tone"] == "bad" and overdue["days"] == -3 and "逾期 3 天" in overdue["text"]

    today = qa_store.progress_alert("2026-12-23", today="2026-12-23")
    assert today["tone"] == "bad" and today["text"] == "今天截止"

    soon = qa_store.progress_alert("2026-12-26", today="2026-12-23")
    assert soon["tone"] == "warn" and soon["days"] == 3 and "一周内" in soon["text"]

    far = qa_store.progress_alert("2027-01-05", today="2026-12-23")
    assert far["tone"] == "ok" and far["days"] == 13 and "13 天" in far["text"]

    none = qa_store.progress_alert("", today="2026-12-23")
    assert none["tone"] == "none" and none["days"] is None
