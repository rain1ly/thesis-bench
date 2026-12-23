"""快捷回复模板存储层测试 —— 内置模板幂等播种、私有模板隔离与删除保护。"""
from __future__ import annotations

import pytest

from core import qa_store


@pytest.fixture()
def db(tmp_path):
    return tmp_path / "test_tpl.db"


def test_builtin_templates_seeded_for_everyone(db):
    """内置模板对任何老师可见，且幂等播种——重复打开不会翻倍。"""
    a = qa_store.list_templates("张老师", db_path=db)
    b = qa_store.list_templates("张老师", db_path=db)
    assert len(a) == len(b) == len(qa_store.BUILTIN_TEMPLATES)
    assert all(t["owner"] == "" for t in a)


def test_builtin_templates_shared_not_duplicated_per_owner(db):
    """内置模板是公共的：换一位老师看到的还是同一批，不会每人复制一份。"""
    assert len(qa_store.list_templates("张老师", db_path=db)) == len(
        qa_store.list_templates("刘老师", db_path=db)
    )


def test_add_and_list_private_template(db):
    qa_store.add_template("张老师", "查重提醒", "提交前先自查重复率。", db_path=db)
    mine = qa_store.list_templates("张老师", db_path=db)
    assert any(t["title"] == "查重提醒" for t in mine)
    assert any(t["owner"] == "张老师" for t in mine)


def test_private_template_isolated_between_teachers(db):
    qa_store.add_template("张老师", "张老师私有", "只给张老师用。", db_path=db)
    assert not any(t["title"] == "张老师私有" for t in qa_store.list_templates("刘老师", db_path=db))


def test_add_template_requires_title_and_content(db):
    with pytest.raises(ValueError):
        qa_store.add_template("张老师", "  ", "内容", db_path=db)
    with pytest.raises(ValueError):
        qa_store.add_template("张老师", "标题", "   ", db_path=db)


def test_cannot_delete_builtin_template(db):
    builtin = qa_store.list_templates("张老师", db_path=db)[0]
    assert builtin["owner"] == ""
    assert not qa_store.delete_template(builtin["id"], "张老师", db_path=db)
    assert any(t["id"] == builtin["id"] for t in qa_store.list_templates("张老师", db_path=db))


def test_can_delete_own_template(db):
    tid = qa_store.add_template("张老师", "临时", "内容", db_path=db)
    assert qa_store.delete_template(tid, "张老师", db_path=db)
    assert not any(t["id"] == tid for t in qa_store.list_templates("张老师", db_path=db))


def test_cannot_delete_others_template(db):
    tid = qa_store.add_template("张老师", "张老师私有", "内容", db_path=db)
    assert not qa_store.delete_template(tid, "刘老师", db_path=db)
    assert any(t["id"] == tid for t in qa_store.list_templates("张老师", db_path=db))
