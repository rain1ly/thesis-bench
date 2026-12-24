"""04 预演台 —— 用他自己的困惑出题，只报要点覆盖，不打分。

三个不能被"优化"掉的设计：
1. 题单不调模型：没配密钥也能出题，评委换成任何学生都能当场跑；
2. 答题前不给要点：要点就是答案，先看见等于抄；
3. 判分给的是「漏了哪几条」，不是百分制 —— 78 分是假精确，学生只会盯分数。
"""

from __future__ import annotations

import asyncio

from nicegui import ui

from core import identity, qa_store, rehearsal, rehearsal_store
from core.ai_client import STREAM_ERROR_MARK, chat_stream, load_config

from . import checklist, kit, state

FOLLOWUP_SYSTEM_PROMPT = """你是答辩现场的评委，正在听这名学生回答你提的问题。

规则：
1. 只针对他回答里空泛、前后不一致、没交代清楚的地方追问
2. 输出 2 条追问，每条不超过 40 字，用「1. 」「2. 」开头
3. 如果他确实答得完整，只输出四个字：暂无可追问
4. 不评价他答得好不好。评委不打分，只继续问
5. 不要复述他的答案，不要给建议"""


def _followup_user(question: str, points: tuple[str, ...], answer: str) -> str:
    return "\n".join(
        [
            f"我问的问题：{question}",
            f"我原本期待他答到这几点：{'、'.join(points)}",
            "",
            f"他的回答：{answer}",
        ]
    )


def render(actor, refresh) -> None:
    records_all = qa_store.list_records()
    stat_all = rehearsal_store.stats()
    kit.section_open("rehearsal")
    kit.section_head("04", "预演台", f"Q {stat_all['questions']:02d} ／ {stat_all['coverage']:.0%}" if stat_all["points_total"] else f"Q {stat_all['questions']:02d} ／ 未预演")
    ui.html(
        '<div class="lede" style="margin:8px 0 0">出题依据是答疑记录，不是通用题库。'
        "只报要点覆盖、不打分；答题前不给要点 —— 那是答案。</div>"
    )

    box = ui.element("div").style("margin-top:12px")
    if actor.is_teacher:
        names = [n for n, _s in rehearsal.student_risk(records_all)]
        if not names:
            kit.empty("还没有答疑记录，出不了题。", "先去「答疑台」录入几条，或在那边的记录页载入示例数据。")
            return
        sel = kit.select(
            "选择学生（按「最该练」排序：取该生风险最高的主题打分，不是按姓名排）",
            names,
            value=names[0],
            width="360px",
        )
        body_box = ui.element("div")

        def show(e=None) -> None:
            body_box.clear()
            with body_box:
                _body(actor, (e.value if e else names[0]) or names[0], refresh)

        sel.on_value_change(show)
        show(None)
    else:
        # 学生视角：没有「选择学生」—— 你只能预演自己的答辩。
        if not qa_store.list_records(student=actor.name):
            kit.empty(
                "你还没有答疑记录",
                "预演台按你的答疑史出题 —— 先去上方「答疑台」提几个问题，这里才能生成你的预演题单。",
            )
            return
        with ui.element("div"):
            _body(actor, actor.name, refresh)


def _body(actor, student: str, refresh) -> None:
    records = qa_store.list_records(student=student)
    profile = rehearsal.build_profile(records)
    stat = rehearsal_store.stats(student=student)
    high = sum(1 for t in profile if t.level == "高")

    kit.kpi(
        [
            (str(len(records)), "答疑记录", "", "REC", "TOTAL"),
            (str(len(profile)), "涉及主题", "red" if high else "", "TOPIC", f"{high} HIGH" if high else "OK"),
            (str(stat["questions"]), "预演题数", "", "Q", "ASKED"),
            (f"{stat['coverage']:.0%}" if stat["points_total"] else "—", "要点覆盖", "", "COV", "LOWER"),
        ],
        head="KPI ／ 预演进度",
        right="Q ／ COVERAGE",
    )

    # 答辩准备清单：预演结果的一页纸出口（覆盖度的可修实体）。
    # ui.download 走 content 分支，浏览器直接落一个自包含的 A4 打印页。
    def export_checklist() -> None:
        stat_now = rehearsal_store.stats(student=student)
        n_extra = len(checklist.load_extra(student))
        if not stat_now["questions"] and not n_extra:
            kit.notify("还没有预演记录，也没有从便签转入的补充项——清单没内容可排。", type="warning")
            return
        html, n_open = checklist.build_html(actor)
        # ui.download 直调会把第一参当 URL（str 走 from_url 分支）→ 服务端 404。
        # 字符串内容必须显式走 content 分支。
        ui.download.content(html, f"答辩准备清单-{student}.html", media_type="text/html")
        kit.notify(
            f"清单已生成：待补 {n_open} 题" + (f" + {n_extra} 条备忘录补充项" if n_extra else "")
            + "，浏览器已开始下载。" + ("" if n_open or n_extra else "全部扎实，可以约模拟答辩了。"),
            type="positive",
        )

    with ui.element("div").style("margin-top:10px"):
        kit.line_button("生成答辩准备清单", on_click=export_checklist)
        ui.html('<div class="note" style="display:inline-block;margin-left:10px">'
                "还没「扎实」的题排成一页纸：优先级、缺的要点、来源答疑编号、自测追问。"
                "下载后直接 Ctrl+P 打成 PDF 带走。</div>")

    # 清单补充项：便签「转清单」进来的待办（备忘录 ↔ 准备清单打通）
    extra = checklist.load_extra(student)
    if extra:
        ui.html(f'<div class="eyebrow" style="margin:14px 0 4px">清单补充项 ／ {len(extra):02d} 条（便签「转清单」进来的）</div>')
        for t in extra:
            with ui.element("div").style("display:flex;gap:8px;align-items:center;margin:3px 0"):
                ui.html(f'<span style="font-size:12.5px">{kit.esc(t)}</span>')

                def rm(t=t) -> None:
                    checklist.remove_extra(student, t)
                    refresh()

                kit.line_button("移除", on_click=rm)
        ui.html('<div class="note">这些项会一起进「生成答辩准备清单」导出的那一页纸；练完在这里移除。</div>')

    with ui.expansion("风险画像 · 这张表就是出题依据").classes("rec-x"):
        ui.table(
            columns=[{"name": k, "label": k, "field": k, "align": "left"} for k in ("主题", "提问次数", "涉及阶段", "未答复", "风险", "最近一次提问")],
            rows=[
                {
                    "主题": t.topic,
                    "提问次数": t.count,
                    "涉及阶段": "、".join(t.stages),
                    "未答复": t.unanswered,
                    "风险": t.level,
                    "最近一次提问": t.latest_question[:40],
                }
                for t in profile
            ],
            row_key="主题",
        ).props("dense flat bordered separator=horizontal wrap-cells").classes("w-full grid-tbl")
        ui.html(
            '<div class="note">风险 = 次数 ×1.0 + 跨阶段数 ×1.5 + 未答复 ×1.2。'
            "从开题一路问到定稿的主题，说明中间那几次答复没真正解决问题。</div>"
        )

    latest = rehearsal_store.latest_by_question(rehearsal_store.list_attempts(student=student))

    with ui.tabs().props("dense align=left").classes("tabs") as tabs:
        t_plan = ui.tab("出题与作答")
        t_log = ui.tab("预演记录")

    with ui.tab_panels(tabs, value=t_plan).classes("w-full"):
        with ui.tab_panel(t_plan):
            _plan_panel(student, records, latest, refresh)
        with ui.tab_panel(t_log):
            _log_panel(student)


def _plan_panel(student: str, records, latest, refresh) -> None:
    def build_plan() -> None:
        state.put(
            "plan",
            {"student": student, "items": rehearsal.draft(records, 6), "token": f"{student}-{len(records)}-{id(records)}"},
        )
        state.drop("last")
        refresh()

    kit.line_button("生成题单（按风险排序，6 题）", on_click=build_plan, primary=True)

    plan = state.get("plan")
    if plan and plan["student"] != student:
        plan = None
    if not plan:
        ui.html('<div class="note" style="margin-top:10px">点上面的按钮出题。题单不调模型，所以没配密钥也能用。</div>')
        return

    ui.html(
        '<div class="note" style="margin-top:10px">每题用三句话、60 秒内说完。组织语言本身就是预演的一部分 ——'
        "心里懂和嘴上说得清是两回事。答题前不显示考察要点，那是答案。</div>"
    )
    last_idx = state.get("last")

    for idx, item in enumerate(plan["items"], start=1):
        q = item.question
        prev = latest.get(q.text)
        state_name = "done" if prev else "todo"
        head = f"{idx:02d}　【风险 {item.priority} · {q.topic}】{q.text[:32]}　·　{'已预演' if prev else '未预演'}"
        with ui.expansion(head, value=(last_idx == idx or (not prev and idx == 1))).classes(f"rec-x {state_name}"):
            ui.html(f'<div class="q">{kit.esc(q.text)}</div>')
            kit.meta_line([f"风险 {item.priority}", q.topic, "已预演" if prev else "未预演"])
            ui.html(f'<div class="note">评委为什么问这个：{kit.esc(q.why)}</div>')
            for reason in item.reasons:
                ui.html(f'<div class="note">· 为什么挑这道：{kit.esc(reason)}</div>')

            if prev:
                ui.html(
                    f'<div class="last"><span class="mono">最近一次：{kit.esc(prev.level)}</span>'
                    f'　要点覆盖 <b>{prev.hit}/{prev.total}</b>　·　{kit.esc(prev.created_at)}</div>'
                    + (f'<div class="warn-line">漏掉的要点：{kit.esc(prev.missing)}</div>' if prev.missing else "")
                    + (
                        f'<div class="draft"><div class="mono">AI 评委追问（AI 生成，仅供参考）</div>'
                        f"<div>{kit.esc(prev.ai_note)}</div></div>"
                        if prev.ai_note
                        else ""
                    )
                )

            ans = kit.text_area(
                "你的回答" if not prev else "再答一遍（上一次的记录不会被覆盖）",
                height=100,
                placeholder="先说结论，再说依据。别写「我认为很重要」这种话。",
            )

            with ui.element("div").style("display:flex;gap:10px;align-items:center;margin-top:6px"):
                sub_btn = kit.line_button("提交自评", primary=True)
                cfg = load_config()
                ai_btn = kit.line_button("让 AI 评委追问")
                if not (prev and cfg.configured):
                    ai_btn.disable()
                if not cfg.configured:
                    ui.html('<span class="note">AI 追问需要先配置模型密钥</span>')
                elif not prev:
                    ui.html('<span class="note">提交之后才能追问</span>')

            out = ui.html("")
            live = ui.label("").classes("draft-live").style("display:none")

            async def submit(_e=None, i=idx, answer_box=ans, question=q, item=item, out_box=out) -> None:
                text = (answer_box.value or "").strip()
                if not text:
                    kit.notify("先写点什么再提交，哪怕只有一句结论", type="warning")
                    return
                g = rehearsal.grade(text, question)
                await asyncio.to_thread(
                    rehearsal_store.save,
                    student=student,
                    question=question.text,
                    answer=text,
                    hit=g.hit,
                    total=g.total,
                    level=g.level,
                    topic=question.topic,
                    missing="、".join(g.missing),
                    source_ids=item.source_ids,
                )
                out_box.set_content(
                    f'<div class="grade"><b>{g.hit}/{g.total}</b> · {kit.esc(g.level)}'
                    + (f'<div class="warn-line">漏掉的要点：{kit.esc("、".join(g.missing))}</div>' if g.missing else "")
                    + "</div>"
                )
                state.put("last", i)
                kit.notify(f"已记录：{g.hit}/{g.total} · {g.level}", type="positive")
                refresh()

            sub_btn.on_click(submit)

            # 注意：这里必须用「默认参数」把本题的 q / out / live / 按钮绑死在当前这一轮，
            # 不能直接引用循环变量 —— 循环结束后 q 指向最后一题，之前所有按钮点下去
            # 都去查最后一题的作答（查到 None → 永远提示「先提交一次作答」），
            # 流式输出也会打到最后一题的元素上（线上 bug：预演台 AI 追问没反应）。
            async def ask_ai(_e=None, out_box=out, question=q, live_el=live, btn_el=ai_btn) -> None:
                attempt = rehearsal_store.latest_by_question(
                    rehearsal_store.list_attempts(student=student)
                ).get(question.text)
                if not attempt:
                    kit.notify("先提交一次作答，AI 才有东西可追问", type="warning")
                    return
                # 防误触（第二梯队⑥）：生成期间禁用，文本同步变化
                btn_el.disable()
                btn_el.text = "评委思考中…"
                try:
                    out_box.set_content('<div class="note">评委正在读你的回答，逐字返回…</div>')
                    await asyncio.sleep(0)
                    live_el.style("display:block")
                    live_el.text = ""
                    text = await kit.stream_into(
                        live_el,
                        chat_stream(
                            load_config(),
                            FOLLOWUP_SYSTEM_PROMPT,
                            _followup_user(
                                question.text,
                                tuple(p.name for p in question.points),
                                attempt.answer,
                            ),
                            max_tokens=300,
                            temperature=0.4,
                        ),
                    )
                    live_el.style("display:none")
                    if STREAM_ERROR_MARK in text:
                        out_box.set_content('<div class="warn-line">追问生成失败，可以先看下面的考察要点自查。</div>')
                        return
                    await asyncio.to_thread(rehearsal_store.attach_ai_note, attempt.id, text.strip())
                    out_box.set_content(
                        f'<div class="draft"><div class="mono">AI 评委追问（AI 生成，仅供参考）</div>'
                        f"<div>{kit.esc(text.strip())}</div></div>"
                    )
                finally:
                    live_el.style("display:none")
                    btn_el.enable()
                    btn_el.text = "让 AI 评委追问"

            ai_btn.on_click(ask_ai)

            with ui.expansion("查看考察要点").classes("rec-x"):
                ui.html('<div class="note">真答完再对照，才知道盲区在哪。答之前看等于抄答案。</div>')
                ui.html("".join(f'<div class="point">· {kit.esc(p.name)}</div>' for p in q.points))
                ui.html(f'<div class="note">可能的追问：{kit.esc(q.follow_up)}</div>')


def _log_panel(student: str) -> None:
    rows = rehearsal_store.list_attempts(student=student)
    if not rows:
        kit.empty("还没有作答记录。")
        return

    ui.table(
        columns=[{"name": k, "label": k, "field": k, "align": "left"} for k in ("时间", "主题", "题目", "覆盖", "评级", "漏掉", "AI 追问")],
        rows=[
            {
                "时间": a.created_at,
                "主题": a.topic,
                "题目": a.question[:34],
                "覆盖": f"{a.hit}/{a.total}",
                "评级": a.level,
                "漏掉": a.missing or "—",
                "AI 追问": "有" if a.ai_note else "—",
            }
            for a in rows
        ],
        row_key="时间",
    ).props("dense flat bordered separator=horizontal wrap-cells").classes("w-full grid-tbl")

    ui.html('<div class="eyebrow" style="margin:16px 0 6px">逐题轨迹 · 答辩前最该看的不是分数，是这条线在不在往上走</div>')

    by_q: dict[str, list] = {}
    for a in reversed(rows):
        by_q.setdefault(a.question, []).append(a)

    for question, tries in list(by_q.items())[:8]:
        trail = " → ".join(f"{t.hit}/{t.total}" for t in tries)
        ui.html(f'<div class="trail"><span class="mono">{kit.esc(question[:30])}</span>　{trail}</div>')
        if len(tries) > 1 and tries[-1].hit <= tries[0].hit:
            ui.html('<div class="note">　改了但没进步：多半是漏的那条要点还没想明白，不是表达问题。</div>')

    ui.html(
        '<div class="note" style="margin-top:14px">判分说明：要点靠关键词匹配，是保守下限。'
        "换个说法可能漏判，导师可人工修正 —— 这里给的是自查清单，不是成绩单。</div>"
    )
