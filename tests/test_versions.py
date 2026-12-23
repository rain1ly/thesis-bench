"""#5 论文版本管理测试 —— 版本快照、问题指纹差异、修改轨迹。"""
from __future__ import annotations

import pytest

from core import qa_store
from core.schemas import Issue


@pytest.fixture()
def db(tmp_path):
    return tmp_path / "test_versions.db"


def _issue(cat="引用", sev="严重", loc="参考文献", msg="第 3 条文献在正文中未被引用"):
    return {"category": cat, "severity": sev, "location": loc, "message": msg, "evidence": "e"}


def _save(db, name="陈同学", fname="paper.docx", chars=1000, sections=4, images=2, tables=1, issues=()):
    return qa_store.save_version(name, fname, chars, sections, images, tables, list(issues), db_path=db)


def test_issue_fingerprint_accepts_dataclass_and_dict():
    obj = Issue(category="引用", severity="严重", location="参考文献", message="m")
    assert qa_store.issue_fingerprint(obj) == qa_store.issue_fingerprint(
        {"category": "引用", "severity": "严重", "location": "参考文献", "message": "m"}
    )


def test_diff_issues_resolved_introduced_unchanged():
    old = [_issue(msg="A"), _issue(msg="B")]
    new = [_issue(msg="B"), _issue(cat="图表", msg="C")]
    d = qa_store.diff_issues(old, new)
    assert [i["message"] for i in d["resolved"]] == ["A"]
    assert [i["message"] for i in d["introduced"]] == ["C"]
    assert [i["message"] for i in d["unchanged"]] == ["B"]


def test_diff_same_count_different_items_is_not_unchanged():
    """总条数不变但换了一批问题：必须识别为「解决 1 / 新增 1」而不是没变。"""
    d = qa_store.diff_issues([_issue(msg="旧问题")], [_issue(msg="新问题")])
    assert len(d["resolved"]) == 1 and len(d["introduced"]) == 1 and d["unchanged"] == []


def test_save_version_dedupes_consecutive_identical(db):
    a = _save(db, issues=[_issue()])
    b = _save(db, issues=[_issue()])           # 同一份重复上传
    assert a == b
    assert len(qa_store.list_versions("陈同学", db_path=db)) == 1


def test_save_version_same_issues_different_content_not_deduped(db):
    a = _save(db, fname="v1.docx", issues=[_issue()])
    b = _save(db, fname="v2.docx", chars=1200, issues=[_issue()])
    assert a != b
    assert len(qa_store.list_versions("陈同学", db_path=db)) == 2


def test_save_version_requires_student(db):
    with pytest.raises(ValueError):
        qa_store.save_version("  ", "a.docx", 1, 1, 0, 0, [], db_path=db)


def test_list_versions_newest_first_and_isolated_by_student(db):
    _save(db, fname="v1.docx", issues=[_issue()])
    _save(db, fname="v2.docx", chars=1500, issues=[])
    _save(db, name="李同学", fname="other.docx", issues=[])
    mine = qa_store.list_versions("陈同学", db_path=db)
    assert [v["filename"] for v in mine] == ["v2.docx", "v1.docx"]
    assert mine[0]["issue_count"] == 0 and mine[1]["severe_count"] == 1
    assert len(qa_store.list_versions("李同学", db_path=db)) == 1


def test_version_track_delta_chain(db):
    _save(db, fname="v1.docx", issues=[_issue(msg="A"), _issue(msg="B")])
    _save(db, fname="v2.docx", chars=1300, issues=[_issue(msg="B"), _issue(cat="图表", msg="C")])
    _save(db, fname="v3.docx", chars=1400, issues=[])
    track = qa_store.version_track("陈同学", db_path=db)
    assert [t["version"]["filename"] for t in track] == ["v3.docx", "v2.docx", "v1.docx"]
    assert track[0]["delta"]["resolved"][0]["message"] == "B"
    assert len(track[0]["delta"]["resolved"]) == 2
    assert track[0]["delta"]["introduced"] == []
    assert track[1]["delta"]["resolved"][0]["message"] == "A"
    assert track[1]["delta"]["introduced"][0]["message"] == "C"
    assert track[2]["delta"] is None and track[2]["previous_id"] is None
    assert track[1]["previous_id"] == track[2]["version"]["id"]


def test_clear_versions(db):
    _save(db, issues=[_issue()])
    _save(db, fname="v2.docx", chars=1100, issues=[])
    assert qa_store.clear_versions("陈同学", db_path=db) == 2
    assert qa_store.list_versions("陈同学", db_path=db) == []


def test_versions_store_dataclass_issues(db):
    obj = Issue(category="结构", severity="提示", location="2.1", message="章节过短")
    vid = _save(db, issues=[obj])
    v = qa_store.list_versions("陈同学", db_path=db)[0]
    assert v["id"] == vid and v["issues"][0]["message"] == "章节过短"
