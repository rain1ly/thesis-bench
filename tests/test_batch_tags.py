"""#1 批量查看与标签分类：标签规范化、紧急程度、批量回复、学生年级。"""
from __future__ import annotations

import pytest

from core import qa_store


@pytest.fixture()
def db(tmp_path):
    return tmp_path / "test_batch.db"


def test_set_tags_normalizes_and_dedupes(db):
    rid = qa_store.add_question("陈同学", "参考文献格式？", db_path=db)
    v = qa_store.set_tags(rid, " 格式 , 参考文献，格式 ", db_path=db)
    assert v == "格式,参考文献"
    assert qa_store.list_records(db_path=db)[0].tags == "格式,参考文献"


def test_set_tags_empty_clears(db):
    rid = qa_store.add_question("陈同学", "q", db_path=db)
    qa_store.set_tags(rid, "格式", db_path=db)
    assert qa_store.set_tags(rid, " , ", db_path=db) == ""


def test_default_urgency_and_set_urgency(db):
    rid = qa_store.add_question("陈同学", "q", db_path=db)
    assert qa_store.list_records(db_path=db)[0].urgency == "普通"
    qa_store.set_urgency(rid, "紧急", db_path=db)
    assert qa_store.list_records(db_path=db)[0].urgency == "紧急"


def test_batch_review_marks_all_approved_with_shared_answer(db):
    a = qa_store.add_question("陈同学", "图表编号怎么排？", db_path=db)
    b = qa_store.add_question("李同学", "图表编号从 1 还是从 0？", db_path=db)
    n = qa_store.batch_review([a, b], "按「图 1」全文连续编号，先引用后出现。", db_path=db)
    assert n == 2
    for r in qa_store.list_records(db_path=db):
        assert r.status == "已通过" and r.answered
        assert "先引用后出现" in r.answer
        assert r.reviewed_at


def test_batch_review_rejects_empty(db):
    rid = qa_store.add_question("陈同学", "q", db_path=db)
    with pytest.raises(ValueError):
        qa_store.batch_review([], "答复", db_path=db)
    with pytest.raises(ValueError):
        qa_store.batch_review([rid], "   ", db_path=db)
    # 被拒后状态没被动过
    assert qa_store.list_records(db_path=db)[0].status == "待审核"


def test_set_grade_and_persistence(db):
    qa_store.set_grade("陈同学", "大四", db_path=db)
    assert qa_store.get_student("陈同学", db_path=db)["grade"] == "大四"
    qa_store.set_grade("王同学", "研二", db_path=db)
    assert qa_store.get_student("王同学", db_path=db)["grade"] == "研二"
