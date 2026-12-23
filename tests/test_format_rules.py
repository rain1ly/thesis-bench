"""#3 格式规则自定义测试 —— 模板解析、规则校验、版式统计、格式比对、规范存取。"""
from __future__ import annotations

from io import BytesIO

import pytest
from docx import Document
from docx.oxml.ns import qn
from docx.shared import Cm, Pt

from core import format_rules, qa_store
from core.checker import check_format, run_all
from core.parser import parse_docx


@pytest.fixture()
def db(tmp_path):
    return tmp_path / "test_rules.db"


def _make_doc(
    font="宋体",
    size=12,
    spacing=1.5,
    margins=(2.54, 2.54, 3.0, 2.6),
    heading_font="黑体",
    heading_size=16,
) -> bytes:
    doc = Document()
    top, bottom, left, right = margins
    for sec in doc.sections:
        sec.top_margin = Cm(top)
        sec.bottom_margin = Cm(bottom)
        sec.left_margin = Cm(left)
        sec.right_margin = Cm(right)
    normal = doc.styles["Normal"]
    normal.font.name = font
    normal.font.size = Pt(size)
    normal.element.get_or_add_rPr().get_or_add_rFonts().set(qn("w:eastAsia"), font)
    normal.paragraph_format.line_spacing = spacing
    h1 = doc.styles["Heading 1"]
    h1.font.name = heading_font
    h1.font.size = Pt(heading_size)
    h1.element.get_or_add_rPr().get_or_add_rFonts().set(qn("w:eastAsia"), heading_font)

    doc.add_heading("第1章 绪论", level=1)
    doc.add_paragraph("研究背景与意义：本文围绕课程目标达成度展开分析，讨论数据来源与样本口径。")
    doc.add_paragraph("国内外研究现状：已有工作多聚焦于评价指标体系，缺少过程性证据的支撑。")
    buf = BytesIO()
    doc.save(buf)
    return buf.getvalue()


# ---------------------------------------------------------------- 模板解析 / 校验
def test_parse_template_extracts_rules():
    rules = format_rules.parse_template(_make_doc())
    assert rules["body_font"] == "宋体"
    assert rules["body_size_pt"] == 12.0
    assert rules["line_spacing"] == 1.5
    assert rules["heading_font"] == "黑体"
    assert rules["heading_size_pt"] == 16.0
    assert rules["margins"] == {"top": 2.54, "bottom": 2.54, "left": 3.0, "right": 2.6}


def test_parse_template_rejects_garbage():
    with pytest.raises(Exception):
        format_rules.parse_template(b"not a docx file")


def test_normalize_rules_keeps_only_valid_keys():
    out = format_rules.normalize_rules(
        {"body_font": " 宋体 ", "body_size_pt": "12", "line_spacing": "", "margins": {"left": 3}}
    )
    assert out == {"body_font": "宋体", "body_size_pt": 12.0, "margins": {"left": 3.0}}


def test_normalize_rules_rejects_out_of_range():
    with pytest.raises(ValueError):
        format_rules.normalize_rules({"body_size_pt": 999})
    with pytest.raises(ValueError):
        format_rules.normalize_rules({"line_spacing": 0.1})
    with pytest.raises(ValueError):
        format_rules.normalize_rules({"margins": {"left": 50}})
    with pytest.raises(ValueError):
        format_rules.normalize_rules({"body_size_pt": "abc"})


def test_rules_summary_is_readable():
    rows = dict(format_rules.rules_summary({"body_size_pt": 12.0, "line_spacing": 1.5}))
    assert rows["正文字号"] == "12pt（小四）" and rows["行距"] == "1.5 倍"


# ---------------------------------------------------------------- 解析器版式统计
def test_parse_docx_collects_format_stats():
    profile = parse_docx(BytesIO(_make_doc()))
    fs = profile.format_stats
    assert fs["body_font"] == "宋体" and fs["body_size_pt"] == 12.0
    assert fs["line_spacing"] == 1.5
    assert fs["heading_font"] == "黑体" and fs["heading_size_pt"] == 16.0
    assert fs["margins"]["left"] == 3.0


# ---------------------------------------------------------------- 格式比对
def _profile(**kw):
    return parse_docx(BytesIO(_make_doc(**kw)))


def test_check_format_matching_spec_no_issue():
    rules = format_rules.parse_template(_make_doc())
    assert check_format(_profile(), rules) == []


def test_check_format_reports_mismatches():
    rules = format_rules.parse_template(_make_doc())
    bad = _profile(font="仿宋", size=10.5, spacing=1.0, margins=(2.54, 2.54, 2.0, 2.6), heading_size=14)
    issues = check_format(bad, rules)
    cats = {i.category for i in issues}
    assert cats == {"格式"}
    text = " ".join(i.message for i in issues)
    assert "正文字体以「仿宋」为主" in text and "宋体" in text
    assert "正文字号为 10.5pt" in text and "小四" in text
    assert "正文行距为 1 倍" in text and "1.5 倍" in text
    assert "左边距 2cm" in text
    assert "标题字号为 14pt" in text
    assert all(i.severity == "提示" for i in issues)


def test_check_format_skips_unset_rules():
    assert check_format(_profile(font="仿宋"), {"body_size_pt": 12.0}) == []
    assert check_format(_profile(), None) == []
    assert check_format(_profile(), {}) == []


def test_run_all_without_rules_has_no_format_issues():
    profile = _profile(font="仿宋", size=10.5, spacing=1.0)
    issues = run_all(profile)
    assert not any(i.category == "格式" for i in issues)
    with_rules = run_all(profile, format_rules.parse_template(_make_doc()))
    assert any(i.category == "格式" for i in with_rules)


# ---------------------------------------------------------------- 规范存取
def test_default_seed_active_rule(db):
    active = qa_store.get_active_format_rules(db_path=db)
    assert active is not None and active["name"] == "通用格式规范（演示）"
    assert active["rules"]["body_size_pt"] == 12.0
    assert len(qa_store.list_format_rules(db_path=db)) == 1


def test_save_activates_new_and_deactivates_old(db):
    rid = qa_store.save_format_rules(
        "张老师", "计算机学院", "计算机学院规范",
        {"body_font": "仿宋", "body_size_pt": 10.5}, activate=True, db_path=db,
    )
    active = qa_store.get_active_format_rules(db_path=db)
    assert active["id"] == rid and active["name"] == "计算机学院规范"
    assert active["rules"] == {"body_font": "仿宋", "body_size_pt": 10.5}
    rows = qa_store.list_format_rules(db_path=db)
    assert rows[0]["id"] == rid and rows[0]["is_active"]
    assert sum(1 for r in rows if r["is_active"]) == 1


def test_activate_switches_back(db):
    rid = qa_store.save_format_rules("张老师", "X院", "新规", {"body_size_pt": 11}, db_path=db)
    seed_id = [r for r in qa_store.list_format_rules(db_path=db) if r["id"] != rid][0]["id"]
    assert qa_store.activate_format_rules(seed_id, db_path=db)
    assert qa_store.get_active_format_rules(db_path=db)["id"] == seed_id
    assert not qa_store.activate_format_rules(99999, db_path=db)


def test_save_format_rules_validation(db):
    with pytest.raises(ValueError):
        qa_store.save_format_rules("张老师", "X院", "  ", {"body_size_pt": 12}, db_path=db)
    with pytest.raises(ValueError):
        qa_store.save_format_rules("张老师", "X院", "空规则", {"body_font": " "}, db_path=db)


def test_delete_only_own_and_not_builtin(db):
    rid = qa_store.save_format_rules("张老师", "X院", "临时规范", {"body_size_pt": 11}, db_path=db)
    assert not qa_store.delete_format_rules(rid, "刘老师", db_path=db)
    assert qa_store.delete_format_rules(rid, "张老师", db_path=db)
    seed = [r for r in qa_store.list_format_rules(db_path=db) if r["owner"] == ""][0]
    assert not qa_store.delete_format_rules(seed["id"], "张老师", db_path=db)
