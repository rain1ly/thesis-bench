"""答疑统计（#4）weekly_stats 纯函数测试 —— 用构造的 QARecord，不碰库。"""
from __future__ import annotations

from core.qa_store import QARecord, weekly_stats


def rec(cat="论文写作", created="2026-12-22 09:00", status="待审核", reviewed=""):
    return QARecord(
        id=1, student="陈同学", stage="开题", question="q", ai_draft="", answer="",
        status=status, tags="", reviewer_note="", created_at=created, reviewed_at=reviewed,
        category=cat,
    )


def test_week_boundary_monday():
    # 2026-12-23 是周三 → 本周一 = 2026-12-21
    st = weekly_stats([], today="2026-12-23")
    assert st["monday"] == "2026-12-21"


def test_week_asked_counts_from_monday_only():
    records = [
        rec(created="2026-12-20 23:00"),  # 上周日，不算
        rec(created="2026-12-21 00:10"),  # 周一，算
        rec(created="2026-12-23 10:00"),  # 周三，算
    ]
    st = weekly_stats(records, today="2026-12-23")
    assert st["week_asked"] == 2


def test_week_answered_requires_approved_and_reviewed_in_week():
    records = [
        rec(status="已通过", reviewed="2026-12-22 11:00"),   # 本周答复 ✓
        rec(status="已通过", reviewed="2026-12-18 11:00"),   # 上周答复，不算
        rec(status="已通过", reviewed=""),                   # 无答复时间，不算
        rec(status="已退回", reviewed="2026-12-22 11:00"),   # 退回不算答复
    ]
    st = weekly_stats(records, today="2026-12-23")
    assert st["week_answered"] == 1


def test_categories_all_time_and_week_subset():
    records = [
        rec(cat="论文写作", created="2026-12-01 09:00"),
        rec(cat="论文写作", created="2026-12-22 09:00"),
        rec(cat="格式规范", created="2026-12-23 09:00"),
    ]
    st = weekly_stats(records, today="2026-12-23")
    assert st["categories"] == {"论文写作": 2, "格式规范": 1}
    assert st["week_categories"] == {"论文写作": 1, "格式规范": 1}
