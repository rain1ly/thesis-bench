"""答辩准备清单 —— 预演结果的一页纸出口。

「覆盖度」只是个数字，学生带不走。这个模块把预演库里"还没扎实"的题
排成一份可打印的清单：每条带优先级、缺的要点、来源答疑编号、自测追问。
覆盖度从 60% 涨上去的那条曲线，靠的就是照着这张纸练。

排优先级（谁排前面）：
  ① 状态差者优先：有缺口 / 未作答 排在 基本 前面；
  ② 同状态的按命中率升序 —— 错得更多的先练；
  ③ 再按练习次数少的优先 —— 一次都没开口的别沉底；
  ④ 最后按时间正序 —— 被晾得最久的先翻出来。

数据全部来自 core/rehearsal_store（只读），一行业务不重写。
出口是一份自包含的 A4 打印页（Ctrl+P 直接出 PDF），纸墨配色与主站同源。
"""

from __future__ import annotations

import html as _html
from datetime import date

from nicegui import app

from core import rehearsal, rehearsal_store

_PAPER = "#F2F1EC"
_INK = "#111111"
_RED = "#E30613"
_GRAY = "#6B6B66"
_LINE = "#D8D5CC"

# ── 手动补充项：便签「转清单」进来的待办 ──
# 键只按姓名（不带角色）：预演台老师代学生导出时，取的是「这名学生」的补充项。
# 存 app.storage.user（跟签名 cookie 走），与便签同一套隐私边界：只属于登录者。
_EXTRA_KEY = "checklist_extra::{name}"
_EXTRA_MAX = 50
_EXTRA_LEN = 200


def load_extra(student: str) -> list[str]:
    raw = app.storage.user.get(_EXTRA_KEY.format(name=student))
    if not isinstance(raw, list):
        return []
    out = []
    for it in raw:
        t = str(it).strip()
        if t:
            out.append(t[:_EXTRA_LEN])
    return out[:_EXTRA_MAX]


def add_extra(student: str, text: str) -> bool:
    """转入一条；重复文本不收（便签上连点两下不该变两条）。"""
    t = (text or "").strip()[:_EXTRA_LEN]
    if not t:
        return False
    items = load_extra(student)
    if t in items:
        return False
    items.insert(0, t)
    app.storage.user[_EXTRA_KEY.format(name=student)] = items[:_EXTRA_MAX]
    return True


def remove_extra(student: str, text: str) -> None:
    items = [x for x in load_extra(student) if x != text]
    app.storage.user[_EXTRA_KEY.format(name=student)] = items


_LEVEL_RANK = {"有缺口": 0, "未作答": 1, "基本": 2}
_ADVICE = {
    "有缺口": "先把缺的要点补进答案，再整题重答一遍——别只背缺的那几句。",
    "未作答": "这题还没开过口。先照着题目完整答一遍，别背稿，答完看缺什么。",
    "基本": "整题再练一遍冲「扎实」；练习时先自测下面的追问，再展开回答。",
}


def _esc(v) -> str:
    return _html.escape(str(v if v is not None else ""), quote=True)


def _rid_badges(source_ids: str) -> str:
    """把来源答疑编号（字符串里的数字）渲染成 #036 式的小标签。"""
    ids = []
    for tok in (source_ids or "").replace("，", ",").replace("#", ",").split(","):
        tok = tok.strip()
        if tok.isdigit():
            ids.append(int(tok))
    if not ids:
        return '<span class="mut">（无答疑来源，老师建议自拟）</span>'
    return "".join(f'<span class="rid">#{i:03d}</span>' for i in ids)


def _bank_lookup(topic: str, question_text: str):
    """从题库里找回这道题的元数据（追问 / 评委为什么问）。找不到就给空。"""
    for q in rehearsal.BANK.get(topic, ()):
        if q.text == question_text:
            return q
    return None


def build_html(actor) -> tuple[str, int]:
    """生成清单 HTML。返回 (html, 未扎实题数)。全部扎实时 n=0，页面给完成态。"""
    student = actor.name
    attempts = rehearsal_store.list_attempts(student=student)
    latest = rehearsal_store.latest_by_question(attempts)
    stat = rehearsal_store.stats(student=student)

    open_rows = [a for a in latest.values() if not a.passed]
    attempts_by_q: dict[str, int] = {}
    for a in attempts:
        attempts_by_q[a.question] = attempts_by_q.get(a.question, 0) + 1

    def sort_key(a):
        return (
            _LEVEL_RANK.get(a.level, 3),
            a.ratio,                                   # 错得多先练
            attempts_by_q.get(a.question, 0),          # 练得少先练
            a.id,                                      # 晾得久先练
        )

    open_rows.sort(key=sort_key)

    cov = f"{stat['coverage']:.0%}" if stat["points_total"] else "—"

    # 备忘录转入的补充项：跟预演题同一张纸带走，练完手动勾掉
    extra = load_extra(student)
    extra_html = ""
    if extra:
        lis = "".join(
            f'<div class="extra-item"><span class="box"></span>{_esc(t)}</div>'
            for t in extra
        )
        extra_html = (
            '<div class="extra"><div class="extra-h">备忘录转入 ／ 便签待办，练完手动勾掉</div>'
            + lis
            + "</div>"
        )

    rows_html = []
    if not open_rows:
        if stat["questions"]:
            rows_html.append(
                '<div class="done">这一套全部「扎实」——可以直接约模拟答辩了。<br>'
                '<span class="mut">保持手感：隔三天再随机抽两题自测。</span></div>'
            )
        else:
            rows_html.append(
                '<div class="done">预演还没开始。<br>'
                '<span class="mut">先练下面备忘录转入的待办，或回预演台生成题单。</span></div>'
            )
    for i, a in enumerate(open_rows, 1):
        q = _bank_lookup(a.topic, a.question)
        pri = "P1" if a.level in ("有缺口", "未作答") else "P2"
        miss = a.missing or "—"
        why = q.why if q else ""
        follow = q.follow_up if q else ""
        advice = _ADVICE.get(a.level, "整题再练一遍。")
        note = (a.ai_note or "").strip()
        note_html = f'<div class="ai">AI 旁注：{_esc(note)}</div>' if note else ""
        self_test = f'<div class="self">自测追问：{_esc(follow)}</div>' if follow else ""
        rows_html.append(f"""
    <div class="item">
      <div class="head"><span class="pri">{pri}</span><span class="no">{i:02d}</span>
        <span class="q">{_esc(a.question)}</span><span class="tag">{_esc(a.topic)}</span></div>
      <div class="meta">命中 <b>{a.hit}/{a.total}</b>　缺：<span class="miss">{_esc(miss)}</span>
        　来源 {_rid_badges(a.source_ids)}</div>
      <div class="advice">怎么练：{_esc(advice)}</div>
      {self_test}{note_html}
    </div>""")

    html = f"""<!DOCTYPE html>
<html lang="zh">
<head>
<meta charset="utf-8">
<title>答辩准备清单 · {_esc(student)}</title>
<style>
  @page {{ size: A4; margin: 14mm 16mm; }}
  body {{ background: {_PAPER}; color: {_INK}; margin: 0;
         font: 14px/1.75 "Source Han Serif SC","Noto Serif SC",SimSun,serif; }}
  .page {{ max-width: 800px; margin: 24px auto; padding: 28px 34px 20px;
          background: {_PAPER}; border: 2px solid {_INK}; position: relative; }}
  .head {{ display: flex; align-items: baseline; justify-content: space-between;
          border-bottom: 2px solid {_INK}; padding-bottom: 10px; }}
  .brand {{ font-family: Consolas,monospace; font-size: 11px; letter-spacing: .2em; color: {_GRAY}; }}
  .stamp {{ position: absolute; top: 62px; right: 34px; border: 2px solid {_RED}; color: {_RED};
           font-size: 13px; padding: 4px 10px; letter-spacing: .3em; transform: rotate(6deg); }}
  h1 {{ font-size: 24px; margin: 16px 0 2px; letter-spacing: .04em; }}
  .sub {{ color: {_GRAY}; font-size: 12px; margin-bottom: 14px; }}
  .sub b {{ color: {_INK}; }}
  .cov {{ font-family: Consolas,monospace; font-size: 11px; color: {_GRAY}; margin-bottom: 16px; }}
  .cov b {{ color: {_INK}; font-size: 15px; }}
  .item {{ border-bottom: 1px solid {_LINE}; padding: 12px 2px; }}
  .item .head {{ display: flex; align-items: baseline; gap: 8px; }}
  .pri {{ font-family: Consolas,monospace; font-size: 11px; color: {_RED};
         border: 1px solid {_RED}; padding: 0 6px; letter-spacing: .1em; }}
  .no {{ font-family: Consolas,monospace; font-size: 11px; color: {_GRAY}; }}
  .q {{ font-weight: bold; font-size: 15px; }}
  .tag {{ font-family: Consolas,monospace; font-size: 10px; color: {_GRAY};
         border: 1px solid {_GRAY}; padding: 0 5px; margin-left: auto; }}
  .meta {{ font-size: 12.5px; margin-top: 5px; }}
  .meta b {{ font-family: Consolas,monospace; }}
  .miss {{ color: {_RED}; }}
  .rid {{ font-family: Consolas,monospace; font-size: 11px; color: {_RED};
         border: 1px solid {_RED}; padding: 0 4px; margin-right: 4px; }}
  .advice {{ font-size: 13px; margin-top: 4px; }}
  .self, .ai {{ font-size: 12px; color: {_GRAY}; margin-top: 3px; }}
  .mut {{ color: {_GRAY}; }}
  .done {{ font-size: 16px; padding: 30px 0; text-align: center; }}
  .extra {{ margin-top: 18px; border: 1.5px solid {_INK}; padding: 10px 14px; }}
  .extra-h {{ font-family: Consolas,monospace; font-size: 11px; letter-spacing: .15em;
             color: {_GRAY}; margin-bottom: 6px; }}
  .extra-item {{ font-size: 14px; padding: 4px 0; border-bottom: 1px dashed {_LINE}; }}
  .extra-item:last-child {{ border-bottom: 0; }}
  .extra-item .box {{ display: inline-block; width: 12px; height: 12px;
                     border: 1.5px solid {_INK}; margin-right: 8px; vertical-align: -1px; }}
  .foot {{ margin-top: 14px; font-family: Consolas,monospace; font-size: 10px;
          color: {_GRAY}; letter-spacing: .1em; }}
  @media print {{ body {{ background: #fff; }} .page {{ border-width: 1.5px; margin: 0; }} }}
</style>
</head>
<body>
  <div class="page">
    <div class="stamp">练</div>
    <div class="head"><span class="brand">THESIS · BENCH ｜ 论文工坊</span>
      <span class="brand">{_esc(date.today().strftime("%Y.%m.%d"))}</span></div>
    <h1>答辩准备清单</h1>
    <div class="sub">{_esc(student)} ／ 共 {_esc(stat["questions"])} 题，待补 <b>{len(open_rows)}</b> 题 ／
      按状态差 → 命中低 → 练得少 → 晾得久排序</div>
    <div class="cov">要点覆盖 <b>{stat["points_hit"]}</b>/{stat["points_total"]}（{cov}）　·
      目标：待补清零，覆盖 ≥ 80%</div>
    {''.join(rows_html)}
    {extra_html}
    <div class="foot">GENERATED BY THESISBENCH · {_esc(date.today().isoformat())} · 数据来自预演记录，可审计可复现</div>
  </div>
</body>
</html>"""
    return html, len(open_rows)
