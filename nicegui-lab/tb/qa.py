"""02 答疑台 —— 学生提问 + 老师审核，同一份库。

三个 Streamlit 时代的结论原样继承，因为它们是对的：
1. 提问时先定三件事：分类、交给谁、给谁看；
2. AI 只起草，导师改完才能入库（所以状态默认是「待审核」）；
3. 查重只在自己问过的问题里找 —— 不能拿别人的隐私记录当参照物。

换框架换掉的是写法，不是判断。
"""

from __future__ import annotations

import asyncio
from datetime import datetime, timedelta

from nicegui import ui

from core import identity, qa_store
from core.ai_client import STREAM_ERROR_MARK, chat_stream, load_config
from core.qa_store import CATEGORIES, STAGES

from . import kit, notify_store, state

QA_SYSTEM_PROMPT = """你是高校毕业论文指导助手，为导师起草答复草稿，不替导师做决定。

要求：
1. 直接回答学生的问题，不扩展到无关内容
2. 给可执行的具体建议，禁止「加强研究」「多读文献」这类空话
3. 涉及研究设计、数据可得性、结论可靠性的判断，明确写「这一点需要导师确认」
4. 200 字以内
5. 不代写论文正文，只给方向和方法
6. 如果给了论文题目和问题分类，回答要贴着这个题目来，不要泛泛而谈"""


def _build_qa_prompt(thesis: str, student: str, stage: str, category: str, question: str, similar) -> str:
    lines = []
    if thesis:
        lines.append(f"论文题目：{thesis}")
    lines += [f"学生：{student}", f"阶段：{stage}", f"问题分类：{category}", f"问题：{question}"]
    if similar:
        lines += ["", "历史相关答疑（避免重复，可在此基础上补充）："]
        for _score, r in similar:
            lines.append(f"- 问：{r.question}")
            lines.append(f"  答：{r.final_answer or '（尚未答复）'}")
    return "\n".join(lines)


# ================================================================== 入口
def render(actor, refresh) -> None:
    stat = qa_store.stats()
    kit.section_open("qa")
    kit.section_head("02", "答疑台", f"REC {stat['total']:02d} ／ PEND {stat['待审核']:02d}")
    ui.html(
        '<div class="lede" style="margin:8px 0 0">提问时先定三件事：属于哪类问题、交给哪位老师、给谁看。'
        "AI 起草，老师改完才入库。</div>"
    )
    if actor.is_teacher:
        _teacher(actor, refresh)
    else:
        _student(actor, refresh)


# ================================================================== 学生
def _student(actor, refresh) -> None:
    profile = qa_store.get_student(actor.name)
    thesis = profile.get("thesis_title", "")
    advisor = profile.get("advisor", "")
    edit = {"on": False}          # 档案卡是「看」还是「改」，只影响这一张卡

    @ui.refreshable
    def profile_card() -> None:
        """档案卡：抬头一行事实 + 右上角「修改」，点开是内联表单。

        早先这里是个灰色展开条（"修改论文题目 / 指导老师"），展开后两个输入框
        各自带一个 Quasar 浮动标签 —— 于是「论文题目」在一屏里出现三次
        （上方事实的标签、输入框里的浮动标签、说明文字），看着像三个人各写各的。
        现在：事实用 mono 小标签 + 值；点「修改」才出表单，字段名放在框**外面**；
        保存/取消并排，说明文字跟在按钮后面。
        """
        with ui.element("div").classes("card").style("margin-top:14px"):
            with ui.element("div").classes("inner"):
                with ui.element("div").classes("prof-head"):
                    ui.html('<span class="eyebrow">档案 ／ PROFILE</span>')
                    if not edit["on"]:
                        kit.line_button("修改", on_click=lambda: (edit.update(on=True), profile_card.refresh()))

                empty = " empty" if not thesis else ""
                ui.html(
                    '<div class="prof-facts">'
                    f'<div class="fact"><span class="k">论文题目</span>'
                    f'<span class="v{empty}">{kit.esc(thesis or "还没填 —— 老师看不到你的题目")}</span></div>'
                    f'<div class="fact"><span class="k">指导老师</span>'
                    f'<span class="v{"" if advisor else " empty"}">{kit.esc(advisor or "未分配")}</span></div>'
                    "</div>"
                )
                if not edit["on"]:
                    return

                ui.html('<div class="prof-rule"></div>')
                ui.html('<div class="flabel">论文题目</div>')
                title_box = kit.text_input("", value=thesis)
                teachers = identity.teacher_names()
                ui.html('<div class="flabel" style="margin-top:12px">指导老师</div>')
                adv_box = kit.select("", teachers, value=advisor if advisor in teachers else teachers[0])

                def save_profile() -> None:
                    qa_store.upsert_student(actor.name, title_box.value or "", adv_box.value or "", profile.get("major", ""))
                    edit["on"] = False
                    kit.notify("档案已保存", type="positive")
                    refresh()          # 下方提问表单也用这个题目，整块重算

                def cancel() -> None:
                    edit["on"] = False
                    profile_card.refresh()

                with ui.element("div").classes("form-actions"):
                    kit.line_button("保存档案", on_click=save_profile, primary=True)
                    kit.line_button("取消", on_click=cancel)
                    ui.html('<span class="note" style="margin:0">只改你自己的档案 · 预演台按答疑史出题，老师靠它认你的论文。</span>')

    profile_card()

    with ui.tabs().props("dense align=left").classes("tabs") as tabs:
        t_ask = ui.tab("我要提问")
        t_mine = ui.tab("我的问题")
        t_open = ui.tab("公开问答")

    with ui.tab_panels(tabs, value=t_ask).classes("w-full"):
        with ui.tab_panel(t_ask):
            _ask_form(actor, thesis, advisor, refresh)
        with ui.tab_panel(t_mine):
            _my_records(actor, refresh)
        with ui.tab_panel(t_open):
            _open_pool()


def _ask_form(actor, thesis: str, advisor: str, refresh) -> None:
    """提问表单。三组选择 + 一句问题 + 一个提交。

    路由（给谁）依赖可见性（给谁看）：公开才有「公开给所有老师」，
    所以路由那一列必须跟着可见性重建，不能一次渲染死。
    """
    holder: dict[str, str] = {"visibility": "公开", "route": "", "teacher": ""}

    # 刚生成的草稿：刷新会重建表单，草稿块得靠这里回显一次。
    # 和 Streamlit 版一样只显示一轮 —— 它已经入库，正式的定稿在「我的问题」里。
    last = state.get("qa_last")
    if last:
        state.drop("qa_last")
        with ui.expansion(f"刚生成的草稿：{last['q'][:28]}", value=True).classes("rec-x ok"):
            ui.html(f'<div class="answer"><div>{kit.esc(last["d"])}</div></div>')
            ui.html('<div class="note">草稿已入库，状态「待审核」。老师改完的定稿会显示在「我的问题」里。</div>')

    with ui.element("div").style("display:grid;grid-template-columns:1fr 1fr;gap:14px;margin-top:12px"):
        stage_box = kit.select("所处阶段", STAGES, value=STAGES[0])
        cat_box = kit.select("问题分类", CATEGORIES, value=CATEGORIES[0])

    with ui.element("div").classes("field-row"):
        with ui.element("div").style("width:230px;flex:0 0 230px"):
            ui.html('<div class="mono" style="margin-bottom:2px">可见性</div>')
            vis = ui.radio(["公开", "隐私"], value="公开").props("inline").classes("route")
        route_box = ui.element("div").style("flex:1")

    question_box = kit.text_area(
        "你的问题", height=92, placeholder="例如：我的问卷只回收了 62 份，够不够做因子分析？"
    )
    similar_box = ui.html("")

    def refresh_route() -> None:
        """路由依赖可见性：公开才有「公开给所有老师」。所以这块必须重建，不能一次渲染死。"""
        route_box.clear()
        options = []
        if advisor:
            options.append(f"我的指导老师（{advisor}）")
        options.append("指定其他老师")
        if holder["visibility"] == "公开":
            options.append("公开给所有老师")
        holder["route"] = options[0]
        with route_box:
            ui.html('<div class="mono" style="margin-bottom:2px">答疑老师</div>')
            route = ui.radio(options, value=options[0]).props("inline").classes("route")

            def on_route(e) -> None:
                holder["route"] = e.value or ""
                pick_holder.refresh()

            route.on_value_change(on_route)

            @ui.refreshable
            def pick_holder() -> None:
                if holder["route"] == "指定其他老师":
                    others = [t for t in identity.teacher_names() if t != advisor] or identity.teacher_names()
                    sel = kit.select("选择老师", others, value=others[0], width="320px")
                    sel.on_value_change(lambda e: holder.update(teacher=e.value or ""))
                    holder["teacher"] = others[0]
                elif holder["route"].startswith("我的指导老师"):
                    holder["teacher"] = advisor
                else:
                    holder["teacher"] = ""
                # 在线时段提示（#6）：选了哪位老师就显示谁的在线状态；公开池提示排队
                if holder["teacher"]:
                    _office_hint(holder["teacher"])
                else:
                    ui.html(
                        '<div class="note" style="margin-top:6px">公开给所有老师：问题进公开池，'
                        "任何在线老师都能接；提交后显示排队位置。</div>"
                    )

            pick_holder()

    def on_vis(e) -> None:
        holder["visibility"] = e.value or "公开"
        refresh_route()

    vis.on_value_change(on_vis)
    refresh_route()

    # 推荐池：公开且已通过的问答 —— 就是「公开问答」页签里的内容，无隐私泄漏面。
    # 表单渲染时取一次，打字期间不重复查库；排除本人的（本人的走下面查重那层）。
    pool = [
        r for r in qa_store.list_records(status="已通过")
        if not r.is_private and r.student != actor.name
    ]
    # 跳转不能走内联 onclick：NiceGUI 会把 ui.html 里的 onclick 属性清空（安全策略，
    # 实测 getAttribute('onclick') 是空串）。改成事件委托：渲染时注册一次全局监听，
    # 点任何 [data-sim-jump] 都切「公开问答」页签并滚回答疑台顶部。
    ui.run_javascript(
        """
        if (!window.__simJumpBound) {
          window.__simJumpBound = 1;
          document.addEventListener('click', function (e) {
            const j = e.target && e.target.closest ? e.target.closest('[data-sim-jump]') : null;
            if (!j) return;
            const t = [...document.querySelectorAll('.q-tab')]
              .find(x => (x.innerText || '').includes('公开问答'));
            if (t) t.click();
            const s = document.querySelector('#sec-qa');
            if (s) s.scrollIntoView({behavior: 'smooth', block: 'start'});
          });
        }
        """
    )

    def on_question(e) -> None:
        text = (e.value or "").strip()
        if len(text) < 5:
            similar_box.set_content("")
            return
        # 第零层：常见问题知识库（FAQ）—— 高频格式问题先自助，不用等老师
        faq_hits = qa_store.search_faq(text, limit=2)
        # 第一层：查重只在自己问过的问题里找（隐私边界，沿用老规矩）
        mine = qa_store.list_records(student=actor.name)
        hits = qa_store.find_similar(text, mine)
        # 第二层：公开沉淀库推荐 —— 已答复的公开问答对所有人可见，
        # 能直接抄走答案就不必排队等答复（别人的隐私记录依然不进参照物）。
        pool_hits = qa_store.find_similar(text, pool, limit=3)
        if not hits and not pool_hits and not faq_hits:
            similar_box.set_content("")
            return
        faq_html = ""
        if faq_hits:
            faq_rows = "".join(
                f'<div class="rec"><div class="q">（知识库 · {kit.esc(f["category"])}）{kit.esc(f["question"])}</div>'
                f'<div class="answer"><div>{kit.esc(f["answer"][:130])}'
                f'{"……" if len(f["answer"]) > 130 else ""}</div></div></div>'
                for _s, f in faq_hits
            )
            faq_html = f'<div class="ok-line">知识库命中 {len(faq_hits)} 条常见问题 —— 先看答案，不用等老师：</div>{faq_rows}'
        lib_html = ""
        if pool_hits:
            lib_rows = "".join(
                f'<div class="rec"><div class="q">（相似 {score:.0%} · {kit.esc(r.student)}）{kit.esc(r.question)}</div>'
                f'<div class="answer"><div class="mono">答复摘录</div><div>{kit.esc((r.final_answer or "")[:110])}'
                f'{"……" if len(r.final_answer or "") > 110 else ""}</div></div></div>'
                for score, r in pool_hits
            )
            lib_html = (
                f'<div class="ok-line">沉淀库里已有 {len(pool_hits)} 条类似解答 —— '
                "先看现成答案，不用排队等答复：</div>"
                f"{lib_rows}"
                f'<span class="sim-jump" data-sim-jump>去公开问答看完整答复 →</span>'
            )
        mine_html = ""
        if hits:
            mine_rows = "".join(
                f'<div class="rec"><div class="q">（相似 {score:.0%}）{kit.esc(r.question)}</div>'
                f'<div class="sub">{kit.esc(r.stage)} · {kit.esc(r.status)}</div>'
                f'<div class="note" style="margin-top:6px">{kit.esc(r.final_answer or "这条还挂着，暂时没有答复。")}</div></div>'
                for score, r in hits
            )
            mine_html = f'<div class="warn-line">这个问题你自己问过 {len(hits)} 次，先看有没有现成答案：</div>{mine_rows}'
        similar_box.set_content(faq_html + lib_html + mine_html)

    question_box.on_value_change(on_question)

    status_box = ui.html("")
    # 流式草稿的容器必须在这里建：事件处理器里现建的元素不会挂在当前位置
    live = ui.label("").classes("draft-live").style("display:none")

    async def submit() -> None:
        text = (question_box.value or "").strip()
        if not text:
            kit.notify("请先填写问题内容再提交", type="warning")
            return

        cfg = load_config()
        draft, warn = "", ""
        if cfg.configured:
            mine = qa_store.list_records(student=actor.name)
            similar = qa_store.find_similar(text, mine)
            prompt = _build_qa_prompt(thesis, actor.name, stage_box.value, cat_box.value, text, similar)
            status_box.set_content(
                '<div class="status-run"><div class="mono">AI 正在起草答复草稿…</div>'
                f'<div class="note">读取论文题目与问题分类（{kit.esc(cat_box.value)}）　·　'
                + (f"匹配到历史答疑 {len(similar)} 条，已并入上下文" if similar else "未匹配到历史答疑，按新问题起草")
                + "</div></div>"
            )
            await asyncio.sleep(0)
            live.style("display:block")
            live.text = ""
            stream = await kit.stream_into(live, chat_stream(cfg, QA_SYSTEM_PROMPT, prompt, max_tokens=700))
            if STREAM_ERROR_MARK in stream:
                err = stream.split(STREAM_ERROR_MARK)[-1].strip("：] ")
                warn = f"AI 起草失败：{err}（问题已记录，导师可手动答复）"
                draft = ""
                status_box.set_content(f'<div class="warn-line">草稿生成失败，问题已记录：{kit.esc(err)}</div>')
            else:
                draft = stream.strip()
                status_box.set_content(
                    f'<div class="status-ok">草稿完成 · {len(draft)} 字 · 等待老师审核</div>'
                )
        else:
            status_box.set_content('<div class="note">未配置模型密钥：提交后只做记录，导师需手动撰写答复。</div>')

        target = holder.get("teacher", "")
        rid = await asyncio.to_thread(
            qa_store.add_question,
            student=actor.name,
            question=text,
            stage=stage_box.value,
            ai_draft=draft,
            tags="",
            category=cat_box.value,
            visibility=holder["visibility"],
            assigned_to=target,
            thesis_title=thesis,
        )
        where = f"已派给 {target}" if target else "已放进公开池，任何老师都能接"
        # 排队位置（#6）：提交完立刻告诉学生前面还有几条，别干等
        q = qa_store.queue_position(rid)
        if q["waiting"]:
            where += f"，当前排在队列第 {q['ahead'] + 1} 位（队列共 {q['total']} 条待审核）"
        # 通知先写、且带兜底：handler 里任何一步 UI 操作都可能遇到
        # 「区块已被 refresh 删除」的竞态，通知绝不能因此丢失或拖垮主流程
        try:
            owners = [target] if target else identity.teacher_names()
            for owner in owners:
                notify_store.add(
                    "老师", owner, "new_question",
                    f"{actor.name} 提交了新问题 #{rid}",
                    text[:80], target_sec="#sec-qa", target_id=rid,
                )
        except Exception:
            pass
        kit.notify(f"已提交 #{rid}，{where}" + ("，已生成草稿待审核" if draft else ""), type="positive")
        if warn:
            kit.notify(warn, type="warning")
        if draft:
            state.put("qa_last", {"q": text, "d": draft})
        refresh()

    with ui.element("div").classes("form-actions"):
        kit.line_button("提交问题", on_click=submit, primary=True)
        ui.html('<span class="note">提交后进入「待审核」，老师改完才入库 —— 这是刻意的。</span>')


def _my_records(actor, refresh) -> None:
    rows = qa_store.list_records(student=actor.name)
    if not rows:
        kit.empty("你还没有提过问题。", "提交第一条之后，这里会显示状态与老师的答复。")
        if qa_store.stats()["total"] == 0:
            from core.qa_seed import SEED, load_seed

            def load() -> None:
                n = load_seed()
                kit.notify(f"已载入 {n} 条示例答疑", type="positive")
                refresh()

            kit.line_button(f"载入示例数据（{len(SEED)} 条）", on_click=load, primary=True)
        return

    done = sum(1 for r in rows if r.answered)
    kit.kpi(
        [
            (str(len(rows)), "提问总数", "", "REC", "TOTAL"),
            (str(done), "已答复", "", "ANS", "DONE"),
            (str(len(rows) - done), "还在等", "red" if len(rows) - done else "", "WAIT", "OPEN"),
        ],
        head="KPI ／ 我的提问",
        right="SORT ／ NEWEST",
    )

    # ── 导出：一整个 .md，学期末归档直接用 ──
    def export_md() -> None:
        parts = [
            f"# 答疑记录 · {actor.name}",
            "",
            f"- 导出时间：{datetime.now():%Y-%m-%d %H:%M}",
            f"- 共 {len(rows)} 条 ／ 已答复 {done} 条 ／ 待答复 {len(rows) - done} 条",
            "",
        ]
        for r in rows:
            parts.append(f"## #{r.id:03d}　{r.category} · {r.status} · {r.created_at}")
            parts.append("")
            parts.append(
                f"阶段：{r.stage}　·　可见性：{r.visibility}　·　答疑老师：{r.assigned_to or '公开池'}"
            )
            if r.is_external:
                parts.append(f"来源：{r.source}（非本人提问，仅用于演示）")
            parts.append("")
            parts.append(f"**问**：{r.question}")
            parts.append("")
            parts.append(f"**答**：{r.final_answer}" if r.final_answer else "**答**：（还没有答复）")
            if r.reviewer_note:
                parts.append("")
                parts.append(f"**老师备注**：{r.reviewer_note}")
            parts.append("")
        # ui.download 直调会把第一参当 URL（str 走 from_url 分支）——内容必须走 content 分支
        ui.download.content(
            "\n".join(parts), f"答疑记录-{actor.name}.md", media_type="text/markdown"
        )
        kit.notify(f"已导出 {len(rows)} 条记录，浏览器已开始下载", type="positive")

    with ui.element("div").style("margin:10px 0 2px;display:flex;align-items:center;gap:10px;flex-wrap:wrap"):
        kit.line_button("导出 Markdown", on_click=export_md)
        ui.html('<span class="note" style="margin:0">全部记录打包成一个 .md：题面、答复、备注、状态，'
                "学期末归档直接用。</span>")

    # ── 成长轨迹：每周提问与答复节奏（第二梯队④）──
    weeks: dict[str, list] = {}
    for r in rows:
        try:
            d = datetime.strptime(r.created_at[:10], "%Y-%m-%d")
        except ValueError:
            continue
        start = d - timedelta(days=d.weekday())
        weeks.setdefault(start.strftime("%m.%d"), []).append(r)
    if len(weeks) >= 2:
        ordered = sorted(weeks.items(), key=lambda kv: kv[0])
        with ui.expansion("成长轨迹 · 每周提问与答复").classes("rec-x"):
            kit.bars([
                (f"{k} 那周", len(rs), f"{sum(1 for r in rs if r.answered)}/{len(rs)} 答复")
                for k, rs in ordered
            ])
            ui.html('<div class="note">条越长提问越多，标签是那周的周一；'
                    "数字是「已答复/提问」。提问骤停的周，往往就是卡壳的周。</div>")

    # ── 筛选：分类 chips + 关键字（评委点名分类，3 秒内过滤出来）──
    cats = ["全部"] + sorted({r.category for r in rows})
    flt = {"cat": "全部", "kw": ""}

    def filtered() -> list:
        out = rows
        if flt["cat"] != "全部":
            out = [r for r in out if r.category == flt["cat"]]
        kw = flt["kw"].strip().lower()
        if kw:
            out = [r for r in out
                   if kw in r.question.lower() or kw in (r.final_answer or "").lower()]
        return out

    @ui.refreshable
    def chips() -> None:
        with ui.element("div").classes("chip-row"):
            for c in cats:
                # color=None：同 kit.line_button 的坑，别让 .text-primary 的蓝盖掉墨色
                btn = ui.button(c, on_click=lambda _, c=c: pick(c), color=None)
                btn.props("flat dense no-caps unelevated")
                btn.classes("cat-chip" + (" on" if flt["cat"] == c else ""))

    def pick(c: str) -> None:
        flt["cat"] = c
        chips.refresh()
        render_list()

    def render_row(r) -> None:
        kind = "ok" if r.answered else "wait"
        head = f"#{r.id:03d}　{r.category}　·　{'隐私' if r.is_private else '公开'}　·　{r.question[:30]}"
        with ui.expansion(head).classes(f"rec-x {kind}"):
            kit.meta_line([r.stage, r.audience, r.created_at, r.status])
            ui.html(f'<div class="q" style="margin-top:6px">{kit.esc(r.question)}</div>')
            if r.is_external:
                ui.html(f'<div class="src">来源：{kit.esc(r.source)}　·　非本人提问，仅用于演示</div>')
            if r.final_answer:
                ui.html(
                    f'<div class="answer"><div class="mono">答复</div>'
                    f'<div>{kit.esc(r.final_answer)}</div>'
                    + (f'<div class="note">老师备注：{kit.esc(r.reviewer_note)}</div>' if r.reviewer_note else "")
                    + "</div>"
                )
            else:
                ui.html('<div class="warn-line">还没有答复。</div>')
                if r.status == "待审核":
                    q = qa_store.queue_position(r.id)
                    if q["waiting"]:
                        ui.html(
                            f'<div class="note" style="margin-top:4px">排队中：前面还有 {q["ahead"]} 条'
                            f'（队列共 {q["total"]} 条待审核），先到先答。</div>'
                        )

    count_line = ui.html("")
    list_box = ui.element("div")

    def render_list() -> None:
        shown = filtered()
        count_line.set_content(
            f'<div class="mono" style="font-size:10px;color:var(--ink-3);margin:8px 0 2px">'
            f"命中 {len(shown)} ／ 共 {len(rows)} 条</div>")
        list_box.clear()
        with list_box:
            if not shown:
                kit.empty("没有命中的记录。", "换个分类，或清掉关键字再试。")
                return
            for r in shown[:20]:
                render_row(r)

    chips()
    kw_box = kit.text_input("关键字（题面或答复）", width="260px", placeholder="回车筛选")
    kw_box.on("keydown.enter", lambda: (flt.__setitem__("kw", kw_box.value), render_list()))
    render_list()


def _open_pool() -> None:
    pool = [r for r in qa_store.list_records(status="已通过") if r.visibility == "公开"]
    if not pool:
        kit.empty("还没有公开的问答沉淀。", "隐私问题不会出现在这里。")
        return
    cats = ["全部"] + sorted({r.category for r in pool})
    holder = {"cat": "全部"}
    box = ui.element("div")

    def render_table() -> None:
        box.clear()
        shown = [r for r in pool if holder["cat"] == "全部" or r.category == holder["cat"]]
        with box:
            ui.table(
                columns=[
                    {"name": "分类", "label": "分类", "field": "分类", "align": "left"},
                    {"name": "问题", "label": "问题", "field": "问题", "align": "left"},
                    {"name": "答复", "label": "答复", "field": "答复", "align": "left"},
                    {"name": "提问者", "label": "提问者", "field": "提问者", "align": "left"},
                    {"name": "来源", "label": "来源", "field": "来源", "align": "left"},
                    {"name": "时间", "label": "时间", "field": "时间", "align": "left"},
                ],
                rows=[
                    {
                        "分类": r.category,
                        "问题": r.question[:46],
                        "答复": r.final_answer[:46],
                        "提问者": r.student,
                        "来源": r.source or "系统内记录",
                        "时间": r.created_at,
                    }
                    for r in shown
                ],
                row_key="问题",
            ).props("dense flat bordered separator=horizontal wrap-cells").classes("w-full grid-tbl")

    sel = kit.select("按分类筛选", cats, value="全部", width="220px")
    sel.on_value_change(lambda e: (holder.update(cat=e.value or "全部"), render_table()))
    render_table()

    # ── 常见问题知识库（FAQ）：可搜索，学生先自助 ──
    def faq_html(q: str = "") -> str:
        hits = [f for _s, f in qa_store.search_faq(q, limit=6)] if q else qa_store.list_faq()[:8]
        if not hits:
            return '<div class="note">没有匹配的常见问题——换个说法再试，或者直接提问。</div>'
        return "".join(
            f'<div class="rec"><div class="q">{kit.esc(f["question"])} '
            f'<span class="note">· {kit.esc(f["category"])}</span></div>'
            f'<div class="answer"><div>{kit.esc(f["answer"])}</div></div></div>'
            for f in hits
        )

    with ui.expansion("常见问题知识库 · 先搜再问").classes("rec-x"):
        fsearch = kit.text_input("搜索知识库（例如：参考文献、图表编号、摘要）")
        fq_box = ui.html(faq_html(""))
        fsearch.on_value_change(lambda e: fq_box.set_content(faq_html((e.value or "").strip())))


# ================================================================== 老师
def _teacher(actor, refresh) -> None:
    records = qa_store.list_records()
    inbox = identity.inbox(records, actor.name)
    pool = identity.public_pool(records)

    kit.kpi(
        [
            (str(len(inbox)), "待我处理", "red" if inbox else "", "INBOX", "MINE"),
            (str(len(pool)), "公开池", "", "POOL", "OPEN"),
            (str(len(identity.my_students(actor.name, records))), "我的学生", "", "STU", "ROSTER"),
            (str(sum(1 for r in records if r.answered and r.visibility == "公开")), "已沉淀", "", "LIB", "PUBLIC"),
        ],
        head=f"KPI ／ 老师台面 ／ {sum(1 for r in inbox if r.is_private)} 隐私",
        right="SORT ／ PRIVATE FIRST",
    )

    with ui.tabs().props("dense align=left").classes("tabs") as tabs:
        t_todo = ui.tab("待办")
        t_dash = ui.tab("班情")
        t_stu = ui.tab("我的学生")
        t_arc = ui.tab("沉淀库")
        t_hours = ui.tab("在线时段")

    with ui.tab_panels(tabs, value=t_todo).classes("w-full"):
        with ui.tab_panel(t_todo):
            _todo(inbox, actor, refresh)
        with ui.tab_panel(t_dash):
            _dashboard(actor, records)
        with ui.tab_panel(t_stu):
            _students(actor, records)
        with ui.tab_panel(t_arc):
            _archive(records)
        with ui.tab_panel(t_hours):
            _office_hours(actor)


def _office_hours(actor) -> None:
    """老师每周在线时段（#6 预约/排队）：学生提问前就能看到你什么时候在线。"""

    @ui.refreshable
    def hours_body() -> None:
        st = qa_store.office_status(actor.name)
        if st["online"]:
            cur = st["current"]
            state_html = (
                f'<div class="ok-line">● 当前在线（{kit.esc(cur["start"])}–{kit.esc(cur["end"])}）'
                "—— 学生此刻提问响应最快。</div>"
            )
        elif st["next"]:
            state_html = (
                f'<div class="note">○ 当前不在线　·　下一时段 {kit.esc(st["next"])}。'
                "不在线时学生也能留言，留言进待办队列按先后排。</div>"
            )
        else:
            state_html = '<div class="warn-line">还没有设置在线时段 —— 学生端看不到你的在线时间。</div>'
        ui.html(state_html)
        slots = qa_store.list_office_hours(actor.name)
        if not slots:
            kit.empty("还没有在线时段。", "加一两段你常在线的时间，学生提问前就能看到。")
            return
        for s in slots:
            with ui.element("div").style(
                "display:flex;justify-content:space-between;align-items:center;"
                "gap:12px;max-width:460px;margin-top:6px"
            ):
                ui.html(
                    f'<div class="mono">周{kit.esc(qa_store.WEEKDAYS[s["weekday"]][1:])}　'
                    f'{kit.esc(s["start"])}–{kit.esc(s["end"])}</div>'
                )

                def rm(hid=s["id"], label=f'{qa_store.WEEKDAYS[s["weekday"]]} {s["start"]}–{s["end"]}'):
                    qa_store.delete_office_hour(hid, actor.name)
                    kit.notify(f"已删除时段 {label}", type="positive")
                    hours_body.refresh()

                kit.line_button("删除", on_click=rm)

    ui.html('<div class="eyebrow" style="margin:10px 0 4px">每周在线时段 ／ OFFICE HOURS</div>')
    ui.html('<div class="note">学生提问前就能看到你什么时候在线；不在线时留言照常进待办排队。</div>')
    hours_body()
    with ui.element("div").style(
        "display:flex;gap:10px;flex-wrap:wrap;align-items:flex-end;margin-top:12px"
    ):
        wd_box = kit.select("星期", list(qa_store.WEEKDAYS), value="周二", width="120px")
        start_box = kit.text_input("开始 (HH:MM)", value="19:00", width="140px")
        end_box = kit.text_input("结束 (HH:MM)", value="21:00", width="140px")

        def add() -> None:
            try:
                qa_store.add_office_hour(
                    actor.name,
                    qa_store.WEEKDAYS.index(wd_box.value),
                    start_box.value,
                    end_box.value,
                )
            except ValueError as ex:
                kit.notify(str(ex), type="warning")
                return
            kit.notify(f"已添加：{wd_box.value} {start_box.value}–{end_box.value}", type="positive")
            hours_body.refresh()

        kit.line_button("添加时段", on_click=add, primary=True)


def _office_hint(teacher: str) -> None:
    """学生端：所选老师此刻在不在线 + 本周在线时段（提问前一眼可见）。"""
    st = qa_store.office_status(teacher)
    slots_txt = "、".join(
        f'{qa_store.WEEKDAYS[h["weekday"]]} {h["start"]}–{h["end"]}' for h in st["slots"]
    )
    if st["online"]:
        cur = st["current"]
        ui.html(
            f'<div class="ok-line" style="margin-top:6px">● {kit.esc(teacher)} 现在在线'
            f'（{kit.esc(cur["start"])}–{kit.esc(cur["end"])}）—— 现在提问响应最快。'
            + (f'<span class="note">　在线时段：{kit.esc(slots_txt)}</span>' if slots_txt else "")
            + "</div>"
        )
    elif st["slots"]:
        ui.html(
            f'<div class="note" style="margin-top:6px">○ {kit.esc(teacher)} 现在不在线　·　'
            f'下一时段 {kit.esc(st["next"])}　·　在线时段：{kit.esc(slots_txt)}。'
            "不在线也能提问，留言会按先后排队。</div>"
        )
    else:
        ui.html(
            f'<div class="note" style="margin-top:6px">○ {kit.esc(teacher)} 还没设置在线时段'
            " —— 留言照常进待办队列。</div>"
        )
        with ui.tab_panel(t_hours):
            _office_hours(actor)


def _question_clusters(records, threshold: float = 0.45, top: int = 5):
    """把题面两两聚簇：同一簇 = 一批人在问同一件事。

    复用 find_similar 的 bigram 重叠系数，阈值从查重的 0.3 调高到 0.45 ——
    「该开会集中讲」是公开动作，宁可漏聚不可错聚。
    """
    leftover = list(records)
    out = []
    while leftover and len(out) < top * 4:
        r = leftover.pop(0)
        hits = qa_store.find_similar(r.question, leftover, threshold=threshold, limit=12)
        if len(hits) + 1 >= 2:
            members = [r] + [h for _s, h in hits]
            used = {m.id for m in members}
            leftover = [x for x in leftover if x.id not in used]
            out.append((r, members))
    out.sort(key=lambda cr: -len(cr[1]))
    return out[:top]


def _dashboard(actor, records) -> None:
    """班情扫描：晾置、沉默、高频。老师要的不是更多数据，是「现在该管谁」。"""
    now = datetime.now()

    # 晾置：待审核超过 3 天的，最老的在前
    stale = []
    for r in records:
        if r.status != "待审核":
            continue
        try:
            d = datetime.strptime(r.created_at[:16], "%Y-%m-%d %H:%M")
        except ValueError:
            continue
        days = (now - d).days
        if days >= 3:
            stale.append((days, r))
    stale.sort(key=lambda x: -x[0])

    # 沉默：一次没问过的；掉队：两周没动静的
    students = identity.my_students(actor.name, records)
    silent = [s for s in students if s["提问数"] == 0]
    quiet = []
    for s in students:
        if s["提问数"] and s["最近提问"]:
            try:
                dd = datetime.strptime(s["最近提问"][:16], "%Y-%m-%d %H:%M")
            except ValueError:
                continue
            if (now - dd).days >= 14:
                quiet.append(s)
    quiet.sort(key=lambda s: s["最近提问"])

    clusters = _question_clusters(records)

    kit.kpi(
        [
            (str(len(stale)), "晾置 >3 天", "red" if stale else "", "STALE", "REPLY"),
            (str(len(silent)), "还没提问的学生", "red" if silent else "", "SILENT", "CARE"),
            (str(len(quiet)), "两周没动静", "red" if quiet else "", "QUIET", "14D+"),
            (str(len(clusters)), "高频问题簇", "", "HOT", "CLUSTER"),
        ],
        head=f"KPI ／ 班情扫描 ／ {actor.name}",
        right="NEEDS ／ ACTION",
    )

    # ── 答疑统计（#4）：本周数量 + 常见问题分布，了解学生集中痛点 ──
    st = qa_store.weekly_stats(records)
    ui.html(f'<div class="eyebrow" style="margin:14px 0 4px">本周答疑统计 ／ 自周一 {kit.esc(st["monday"])}</div>')
    ui.html(
        f'<div class="trail">· 本周新提问 <b>{st["week_asked"]}</b> 条　·　'
        f'本周已答复 <b>{st["week_answered"]}</b> 条</div>'
    )
    if st["categories"]:
        total = sum(st["categories"].values())
        rows = sorted(st["categories"].items(), key=lambda kv: -kv[1])
        kit.bars([(cat, n, f"{n} 条 · {n / total * 100:.0f}%") for cat, n in rows])
        week_note = ""
        if st["week_categories"]:
            week_note = "　本周新增：" + "、".join(
                f"{c}×{n}" for c, n in sorted(st["week_categories"].items(), key=lambda kv: -kv[1])
            )
        ui.html(
            '<div class="note" style="margin-top:4px">常见问题分布（全部答疑按问题分类）—— '
            f"哪类最多，班会就先讲哪类。{kit.esc(week_note)}</div>"
        )
    else:
        ui.html('<div class="note">还没有答疑记录。</div>')

    ui.html('<div class="eyebrow" style="margin:12px 0 4px">晾置预警 ／ 待审核超过 3 天的问题</div>')
    if stale:
        for days, r in stale[:8]:
            with ui.expansion(f"晾了 {days} 天　#{r.id:03d}　{r.student} · {r.question[:26]}").classes("rec-x wait"):
                kit.meta_line([r.category, "隐私" if r.is_private else "公开", r.created_at, r.audience])
                ui.html(f'<div class="q">{kit.esc(r.question)}</div>')
        if len(stale) > 8:
            ui.html(f'<div class="note">还有 {len(stale) - 8} 条没展开 —— 先把最老的清掉。</div>')
    else:
        ui.html('<div class="ok-line">3 天内的待审核都清完了，节奏没问题。</div>')

    ui.html('<div class="eyebrow" style="margin:14px 0 4px">该关怀的 ／ 没开过口 + 两周没动静</div>')
    if not silent and not quiet:
        ui.html('<div class="ok-line">人人都有提问、人人都在节奏上。</div>')
    else:
        for s in silent:
            thesis = s.get("论文题目") or "（未填写题目）"
            ui.html(f'<div class="trail">· <b>{kit.esc(s["学生"])}</b>　一次都没问过　·　论文：{kit.esc(thesis)}</div>')
        for s in quiet:
            ui.html(
                f'<div class="trail">· <b>{kit.esc(s["学生"])}</b>　'
                f"最近提问 {kit.esc((s['最近提问'] or '')[:10])}，之后就没动静了</div>"
            )
        ui.html(
            '<div class="note">没开口 ≠ 没问题：多半是不知道问什么，或者怕问题太浅。'
            "点谁的名，就到「我的学生」页签里看他卡在哪。</div>"
        )

    ui.html('<div class="eyebrow" style="margin:14px 0 4px">高频问题簇 ／ 值得班会集中讲一次的</div>')
    if not clusters:
        ui.html('<div class="ok-line">没有成簇的重复问题 —— 面上还健康。</div>')
    else:
        for rep, members in clusters:
            ids = " ".join(f"#{m.id:03d}" for m in members)
            with ui.expansion(f"×{len(members)}　{rep.question[:30]}").classes("rec-x ok"):
                kit.meta_line([rep.category, ids])
                for m in members:
                    ui.html(
                        f'<div class="note">· {kit.esc(m.student)} · {kit.esc(m.status)}：'
                        f"{kit.esc(m.question[:40])}</div>"
                    )
        ui.html(
            '<div class="note">同一簇 ≥2 条说明不是个别人的困惑。开题班会讲一次，'
            "比逐条答复十次省时间 —— 这是这页最值钱的结论。</div>"
        )


GATE: dict[int, bool] = {}      # 记录 id → 导师是否已核对。刷新不丢，入库后清掉


def _todo(inbox, actor, refresh) -> None:
    if not inbox:
        ui.html('<div class="ok-line">没有待处理的问题。</div>')
        return
    holder = {"cat": "全部", "urg": "全部", "grade": "全部", "pick": set()}
    grades = sorted({s.get("grade") or "" for s in qa_store.all_students()} - {""})

    def keep(r) -> bool:
        if holder["cat"] != "全部" and r.category != holder["cat"]:
            return False
        if holder["urg"] != "全部" and r.urgency != holder["urg"]:
            return False
        if holder["grade"] != "全部":
            if (qa_store.get_student(r.student).get("grade") or "") != holder["grade"]:
                return False
        return True

    # ── 筛选：问题类型 / 紧急程度 / 学生年级（#1）──
    with ui.element("div").style("display:flex;gap:10px;flex-wrap:wrap;margin:8px 0 4px;align-items:center"):
        cat_sel = kit.select("问题类型", ["全部"] + list(qa_store.CATEGORIES), value="全部", width="150px")
        urg_sel = kit.select("紧急程度", ["全部"] + list(qa_store.URGENCIES), value="全部", width="130px")
        grd_sel = (
            kit.select("学生年级", ["全部"] + grades, value="全部", width="130px") if grades else None
        )
        ui.html('<span class="note" style="margin:0">筛选即时生效；展开面板里可勾选多条做批量回复。</span>')

    # ── 批量回复：一段统一答复，一次通过所有已勾选的相似问题 ──
    with ui.element("div").style("display:flex;gap:10px;flex-wrap:wrap;align-items:flex-end;margin:4px 0 8px"):
        batch_box = kit.text_area("批量回复（已勾选的相似问题共用这段答复，同样须核对过内容）", height=56).style("min-width:420px;flex:1")

        def do_batch():
            ids = sorted(holder["pick"])
            if not ids:
                kit.notify("先在下方展开面板里勾选要批量回复的问题", type="warning")
                return
            try:
                n = qa_store.batch_review(ids, batch_box.value or "")
            except ValueError as ex:
                kit.notify(str(ex), type="warning")
                return
            holder["pick"].clear()
            kit.notify(f"已批量通过 {n} 条，答复已入库", type="positive")
            todo_body.refresh()

        kit.line_button("批量通过所选", on_click=do_batch, primary=True)

    cat_sel.on_value_change(lambda e: (holder.update(cat=e.value or "全部"), todo_body.refresh()))
    urg_sel.on_value_change(lambda e: (holder.update(urg=e.value or "全部"), todo_body.refresh()))
    if grd_sel:
        grd_sel.on_value_change(lambda e: (holder.update(grade=e.value or "全部"), todo_body.refresh()))

    @ui.refreshable
    def todo_body() -> None:
        fresh = identity.inbox(qa_store.list_records(), actor.name)
        shown = [r for r in fresh if keep(r)]
        ui.html(f'<div class="note" style="margin:8px 0">排序：点名找你的在前，隐私优先于公开，同组内按提交时间倒序。　　当前显示 {len(shown)}/{len(fresh)} 条。</div>')
        if not shown:
            ui.html('<div class="ok-line">没有符合筛选条件的问题 —— 把筛选切回「全部」试试。</div>')
            return
        for r in shown:
            kind = "priv" if r.is_private else "pub"
            mark = ("★紧急 " if r.urgency == "紧急" else "") + (f"[{r.tags}] " if r.tags else "")
            head = f"{mark}#{r.id:03d}　{r.student}　·　{r.category}　·　{r.question[:30]}"
            with ui.expansion(head, value=len(inbox) == 1).classes(f"rec-x {kind}"):
                thesis = r.thesis_title or qa_store.thesis_of(r.student)
                kit.meta_line(
                    [
                        "隐私" if r.is_private else "公开",
                        f"点名 {actor.name}" if r.assigned_to else "公开池",
                        r.stage,
                        r.created_at,
                        "AI 已起草" if r.ai_draft else "无草稿",
                    ]
                )
                ui.html(f'<div class="q" style="margin-top:6px">{kit.esc(r.question)}</div>')
                ui.html(f'<div class="note">论文题目：{kit.esc(thesis or "（学生未填写）")}</div>')

                # ── 批量选择 + 标签 / 紧急程度（#1）──
                cb = ui.checkbox("加入批量回复", value=(r.id in holder["pick"]))
                cb.on_value_change(
                    lambda e, rid=r.id: holder["pick"].add(rid) if e.value else holder["pick"].discard(rid)
                )
                with ui.element("div").style("display:flex;gap:8px;flex-wrap:wrap;align-items:center;margin-top:6px"):
                    tag_box = kit.text_input("标签（逗号分隔，如：格式,参考文献）", value=r.tags or "")
                    urg_sw = ui.switch("紧急", value=(r.urgency == "紧急")).props("dense")

                    def save_meta(rid=r.id, tb=tag_box, sw=urg_sw):
                        v = qa_store.set_tags(rid, tb.value or "")
                        qa_store.set_urgency(rid, "紧急" if sw.value else "普通")
                        kit.notify(f"#{rid} 已保存：{v or '无标签'} · {'紧急' if sw.value else '普通'}", type="positive")
                        todo_body.refresh()

                    kit.line_button("保存标签", on_click=save_meta)

                if r.ai_draft:
                    ui.html(
                        '<div class="draft"><div class="mono">AI 草稿（仅供参考，可直接改）</div>'
                        f'<div>{kit.esc(r.ai_draft)}</div></div>'
                    )

                ans = kit.text_area("答复（可直接修改草稿）", value=r.final_answer or "", height=130)
                note_box = kit.text_input("备注（学生可见，可选）")

                # ── 快捷回复模板：内置公共 + 本人私有；点按钮整段插入，好的答复也能存成模板 ──
                with ui.dialog() as tpl_save_dlg, ui.card().classes("idcard"):
                    ui.html('<div class="eyebrow">存为我的快捷模板</div>')
                    tpl_title = kit.text_input("模板标题（如：参考文献著录格式）")
                    with ui.element("div").style("display:flex;gap:10px;margin-top:12px"):
                        kit.line_button("取消", on_click=tpl_save_dlg.close)

                        def tpl_do_save(owner=actor.name, box=ans, tt=tpl_title):
                            try:
                                qa_store.add_template(owner, tt.value, (box.value or "").strip())
                            except ValueError as ex:
                                kit.notify(str(ex), type="warning")
                                return
                            kit.notify("已保存到「我的模板」，刷新面板后生效", type="positive")
                            tpl_save_dlg.close()

                        kit.line_button("保存", on_click=tpl_do_save, primary=True)

                with ui.dialog() as tpl_mgr_dlg, ui.card().classes("idcard"):
                    ui.html('<div class="eyebrow">我的快捷模板</div>')
                    _mine = [t for t in qa_store.list_templates(actor.name) if t["owner"]]
                    if not _mine:
                        ui.html('<div class="note">还没有私有模板。写好答复后点「存为我的模板」。</div>')
                    for t in _mine:
                        with ui.element("div").style(
                            "display:flex;justify-content:space-between;gap:12px;align-items:center;margin-top:8px"
                        ):
                            ui.html(f'<div class="note">{kit.esc(t["title"])}</div>')

                            def tpl_rm(tid=t["id"]):
                                qa_store.delete_template(tid, actor.name)
                                tpl_mgr_dlg.close()
                                tpl_mgr_dlg.open()

                            kit.line_button("删除", on_click=tpl_rm)
                    kit.line_button("关闭", on_click=tpl_mgr_dlg.close)

                # 模板直接渲染成一排按钮：点一下即插入，不做下拉（q-select 的选值同步不可靠）
                with ui.element("div").style("display:flex;gap:8px;flex-wrap:wrap;align-items:center;margin-top:8px"):
                    ui.html('<div class="note" style="flex-basis:100%">快捷模板（点一下整段插入）：</div>')
                    for t in qa_store.list_templates(actor.name):

                        def tpl_insert(t=t, box=ans):
                            cur = (box.value or "").rstrip()
                            box.value = (cur + "\n\n" + t["content"]) if cur else t["content"]

                        ui.button(
                            ("★ " if not t["owner"] else "") + t["title"][:14],
                            on_click=tpl_insert,
                        ).props("outline dense size=sm")
                    kit.line_button("存为我的模板", on_click=tpl_save_dlg.open)
                    kit.line_button("管理我的模板", on_click=tpl_mgr_dlg.open)

                with ui.element("div").style("display:flex;gap:10px;align-items:center;margin-top:8px;flex-wrap:wrap"):
                    gate_btn = kit.line_button(
                        "✓ 已核对，可以入库" if GATE.get(r.id) else "我已核对这条答复"
                    )
                    if GATE.get(r.id):
                        gate_btn.classes(add="gate-on")
                    ok_btn = kit.line_button("通过并入库", primary=True)
                    back_btn = kit.line_button("退回重问")
                    hint = ui.html(
                        "" if GATE.get(r.id) else '<div class="note">入库前先点「我已核对这条答复」。</div>'
                    )

                def toggle_gate(rid: int = r.id, btn=gate_btn, tip=hint) -> None:
                    GATE[rid] = not GATE.get(rid)
                    btn.text = "✓ 已核对，可以入库" if GATE[rid] else "我已核对这条答复"
                    if GATE[rid]:
                        btn.classes(add="gate-on")
                        tip.set_content("")
                    else:
                        btn.classes(remove="gate-on")
                        tip.set_content('<div class="note">入库前先点「我已核对这条答复」。</div>')

                gate_btn.on_click(toggle_gate)

                if r.ai_draft:
                    fill = kit.line_button("填入草稿")

                    def use_draft(box=ans) -> None:
                        box.value = r.ai_draft

                    fill.on_click(use_draft)
                    ui.html('<div class="note">草稿只是起点，改完才算你的答复。</div>')

                async def approve(rid: int = r.id, student: str = r.student, box=ans, nb=note_box) -> None:
                    if not GATE.get(rid):
                        kit.notify("先点「我已核对这条答复」再入库", type="warning")
                        return
                    body = (box.value or "").strip()
                    if not body:
                        kit.notify("答复不能为空，写一句再通过", type="warning")
                        return
                    await asyncio.to_thread(qa_store.review, rid, "已通过", body, nb.value or "")
                    GATE.pop(rid, None)
                    try:
                        note = (nb.value or "").strip()
                        notify_store.add(
                            "学生", student, "accepted",
                            f"老师答复了你的问题 #{rid}",
                            body[:100] + (f"｜建议：{note}" if note else ""),
                            target_sec="#sec-qa", target_id=rid,
                        )
                    except Exception:
                        pass
                    kit.notify(f"#{rid} 已通过，答复已入库", type="positive")
                    refresh()

                async def send_back(rid: int = r.id, student: str = r.student, box=ans, nb=note_box) -> None:
                    await asyncio.to_thread(
                        qa_store.review, rid, "已退回", (box.value or "").strip(), nb.value or ""
                    )
                    GATE.pop(rid, None)
                    try:
                        notify_store.add(
                            "学生", student, "rejected",
                            f"问题 #{rid} 被退回，改完再交一次",
                            (nb.value or "").strip()[:100] or "老师觉得还不行——具体看备注。",
                            target_sec="#sec-qa", target_id=rid,
                        )
                    except Exception:
                        pass
                    kit.notify(f"#{rid} 已退回", type="warning")
                    refresh()

                ok_btn.on_click(approve)
                back_btn.on_click(send_back)


    todo_body()

def _students(actor, records) -> None:
    rows = identity.my_students(actor.name, records)
    if not rows:
        kit.empty("名下还没有学生。", "示例数据里陈同学、王同学归张老师，李同学、赵同学归刘老师。")
        return
    ui.table(
        columns=[{"name": k, "label": k, "field": k, "align": "left"} for k in ("学生", "论文题目", "提问数", "未答复", "最近提问", "风险")],
        rows=rows,
        row_key="学生",
    ).props("dense flat bordered separator=horizontal wrap-cells").classes("w-full grid-tbl")

    ui.html('<div class="note">风险口径与答疑台一致：未答复 ≥3 高、≥1 中、0 低。两个地方不能给出两个答案。</div>')
    detail_box = ui.element("div").style("margin-top:10px")

    def render_detail(name: str) -> None:
        detail_box.clear()
        detail = qa_store.list_records(student=name)
        with detail_box:
            if not detail:
                kit.empty("这名学生还没有提问记录。")
                return
            ui.table(
                columns=[{"name": k, "label": k, "field": k, "align": "left"} for k in ("编号", "分类", "可见性", "问题", "来源", "状态", "答复", "时间")],
                rows=[
                    {
                        "编号": d.id,
                        "分类": d.category,
                        "可见性": d.visibility,
                        "问题": d.question[:40],
                        "来源": d.source or "—",
                        "状态": d.status,
                        "答复": (d.final_answer[:40] or "—"),
                        "时间": d.created_at,
                    }
                    for d in detail
                ],
                row_key="编号",
            ).props("dense flat bordered separator=horizontal wrap-cells").classes("w-full grid-tbl")

    sel = kit.select("查看某个学生的问题", [r["学生"] for r in rows], value=rows[0]["学生"], width="260px")
    sel.on_value_change(lambda e: render_detail(e.value))
    render_detail(rows[0]["学生"])


def _archive(records) -> None:
    counts = identity.category_counts(records)
    if counts:
        ui.html('<div class="eyebrow" style="margin:10px 0 6px">问题分类分布 · 按条数排</div>')
        total = sum(counts.values()) or 1
        kit.bars([(k, v, f"{v} 条") for k, v in counts.items()])
        ui.html(
            '<div class="note">分类是学生提问时自选的。哪类多，下学期的开题指导就该往那补 —— '
            "这是导师能拿走的结论。</div>"
        )

    done = [r for r in records if r.answered]
    if not done:
        kit.empty("还没有已通过的问答。")
        return

    cats = ["全部"] + sorted({r.category for r in done})
    holder = {"cat": "全部"}
    box = ui.element("div").style("margin-top:12px")

    def render_list() -> None:
        box.clear()
        shown = [r for r in done if holder["cat"] == "全部" or r.category == holder["cat"]]
        kw = kw_state["kw"].strip().lower()
        if kw:
            shown = [r for r in shown
                     if kw in r.question.lower() or kw in (r.final_answer or "").lower()]
        if not shown:
            with box:
                kit.empty("没有命中的问答。", "换个分类，或清掉关键字再试。")
            return
        with box:
            for r in shown[:15]:
                with ui.expansion(f"{r.student} · {r.category} · {r.question[:30]}").classes("rec-x ok"):
                    ui.html(f'<div class="answer"><div>{kit.esc(r.final_answer)}</div></div>')
                    kit.meta_line([r.stage, r.visibility, r.created_at])

    kw_state = {"kw": ""}

    sel = kit.select("按分类筛选", cats, value="全部", width="220px")
    sel.on_value_change(lambda e: (holder.update(cat=e.value or "全部"), render_list()))
    kw_box = kit.text_input("关键字（题面或答复）", width="240px", placeholder="回车筛选")
    kw_box.on("keydown.enter", lambda: (kw_state.__setitem__("kw", kw_box.value), render_list()))
    render_list()
