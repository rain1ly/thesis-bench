"""常见问题知识库（FAQ）存储层测试 —— 内置播种、搜索排序、人工沉淀。"""
from __future__ import annotations

import pytest

from core import qa_store


@pytest.fixture()
def db(tmp_path):
    return tmp_path / "test_faq.db"


def test_builtin_faq_seeded_idempotently(db):
    a = qa_store.list_faq(db_path=db)
    b = qa_store.list_faq(db_path=db)
    assert len(a) == len(b) == len(qa_store.BUILTIN_FAQ)
    assert all(f["origin"] == "内置" for f in a)


def test_search_hits_relevant_faq_first(db):
    hits = qa_store.search_faq("参考文献怎么著录", db_path=db)
    assert hits and "参考文献" in hits[0][1]["question"]

    hits2 = qa_store.search_faq("图表编号", db_path=db)
    assert hits2 and "图表" in hits2[0][1]["question"]


def test_search_short_query_within_long_question(db):
    """学生只打半句「摘要」也要命中「摘要要写什么、写多长？」。"""
    hits = qa_store.search_faq("摘要", db_path=db)
    assert any("摘要" in f["question"] for _s, f in hits)


def test_search_irrelevant_returns_empty(db):
    assert qa_store.search_faq("xyz_不存在的主题_abc", db_path=db) == []
    assert qa_store.search_faq("", db_path=db) == []


def test_search_respects_limit(db):
    hits = qa_store.search_faq("格式", limit=1, db_path=db)
    assert len(hits) <= 1


def test_add_faq_and_searchable(db):
    fid = qa_store.add_faq("正文字号字号怎么设？", "正文小四宋体，1.5 倍行距。",
                           category="格式规范", created_by="张老师", db_path=db)
    assert fid > 0
    row = [f for f in qa_store.list_faq(db_path=db) if f["id"] == fid][0]
    assert row["origin"] == "沉淀" and row["created_by"] == "张老师"
    hits = qa_store.search_faq("正文字号怎么设", db_path=db)
    assert any(f["id"] == fid for _s, f in hits)


def test_add_faq_validation(db):
    with pytest.raises(ValueError):
        qa_store.add_faq("  ", "答案", db_path=db)
    with pytest.raises(ValueError):
        qa_store.add_faq("问题", "  ", db_path=db)


def test_list_faq_category_filter(db):
    qa_store.add_faq("综述怎么写？", "按主题脉络组织，不要罗列文献。", category="论文写作", db_path=db)
    writing = qa_store.list_faq(category="论文写作", db_path=db)
    assert any(f["question"] == "综述怎么写？" for f in writing)
    assert all(f["category"] == "论文写作" for f in writing)
