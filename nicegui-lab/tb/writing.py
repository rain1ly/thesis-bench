"""03 写作台 —— 四类确定性检查，不调模型。

为什么坚持不调模型：同一份文档永远得到同一份清单，评委当场换一份、
再跑一次，结果必须一模一样。这是这一层最强的卖点，不能被"看起来更聪明"换掉。
"""

from __future__ import annotations

import asyncio
import io
import os
from pathlib import Path

from nicegui import events, ui

from core import qa_store
from core.checker import run_all, summary
from core.parser import parse_docx

from . import kit, state

CORE_ROOT = Path(os.environ.get("TB_CORE", r"C:\Users\rei\Desktop\work")).resolve()

CHECK_GRID = [
    ("01", "文献双向引用", "正文引了 [1] 但参考文献里没有，或者列了却没在正文引用。"),
    ("02", "图表悬空", "写了「如图 3 所示」，但全文找不到图 3；或图片没有编号。"),
    ("03", "章节结构", "某章只有两三百字，或某一节字数占比异常，答辩时最容易被追问。"),
    ("04", "标题承诺", "标题写了「实验与分析」，下面却没有实验数据 —— 承诺没交付。"),
]


def render(actor, refresh) -> None:
    kit.section_open("writing")
    kit.section_head("03", "写作台", "4 RULES ／ DOCX")
    ui.html(
        '<div class="lede" style="margin:8px 0 0">四类确定性检查：文献双向引用、图表悬空、章节结构、'
        "标题承诺。同一份文档永远得到同一份清单，不调模型。</div>"
    )

    if not actor.is_teacher:
        _progress_card(actor)

    with ui.element("div").style("display:flex;gap:12px;align-items:center;flex-wrap:wrap;margin-top:14px"):
        # on_upload 把 refresh 一起带进去：refreshable 是每个客户端一份，
        # 存到模块级变量里会让 A 的上传去刷 B 的页面。
        # 学生上传时把姓名也带上：每次上传留一版快照进修改轨迹（#5 版本管理）。
        ui.upload(
            on_upload=lambda e: _on_upload(e, refresh, "" if actor.is_teacher else actor.name),
            auto_upload=True,
        ).props('accept=.docx flat bordered label="上传 docx"')
        ui.html('<span class="mono" style="color:#6B6B6B">上传后立即按四类规则检查，不调模型</span>')

    _result(refresh)
    if not actor.is_teacher:
        _versions_panel(actor)


def _progress_card(actor) -> None:
    """#8 论文进度看板：学生标记阶段（初稿/修改中/待定稿）+ 截止日期 + 倒计时提醒。"""

    @ui.refreshable
    def card() -> None:
        info = qa_store.get_progress(actor.name)
        alert = qa_store.progress_alert(info["deadline"])
        cls = {"ok": "ok-line", "warn": "warn-line", "bad": "warn-line", "none": "note"}[alert["tone"]]
        with ui.element("div").classes("card").style("margin-top:14px"):
            with ui.element("div").classes("inner"):
                ui.html('<div class="eyebrow">论文进度 ／ PROGRESS</div>')
                with ui.element("div").style(
                    "display:flex;gap:10px;align-items:center;flex-wrap:wrap;margin-top:8px"
                ):
                    st_sel = kit.select(
                        "当前阶段", list(qa_store.PROGRESS_STAGES),
                        value=info["progress"], width="150px",
                    )
                    dl_box = ui.input("截止日期", value=info["deadline"]).props(
                        "type=date outlined dense"
                    ).style("width:180px")
                    ui.html(f'<span class="{cls}">{kit.esc(alert["text"])}</span>')

                    def save() -> None:
                        try:
                            qa_store.set_progress(actor.name, st_sel.value or "未开始", dl_box.value or "")
                        except ValueError as ex:
                            kit.notify(str(ex), type="warning")
                            return
                        kit.notify("进度已保存", type="positive")
                        card.refresh()

                    kit.line_button("保存进度", on_click=save, primary=True)
                    ui.html('<span class="note" style="margin:0">老师端按阶段和截止日期看谁该催。</span>')

    card()


async def _on_upload(e: events.UploadEventArguments, refresh, student: str = "") -> None:
    """上传即检查。

    踩过的坑：NiceGUI 4 的 UploadEventArguments 只有 `.file`，没有旧的 `.content`。
    之前写 `hasattr(e.content, ...)` 时，取属性这一步本身就先抛 AttributeError，
    于是上传**静默失效** —— 页面停在空态，看着就像"这里只摆了固定说明"。
    """
    try:
        raw = await e.file.read()
    except Exception as exc:  # noqa: BLE001
        kit.notify(f"读取文件失败：{exc}", type="negative")
        return
    await _analyze(raw, e.file.name or "上传.docx", refresh, student)


async def _analyze(raw: bytes, name: str, refresh, student: str = "") -> None:
    # 解析一份 docx 是纯 CPU，但对 30 页文档也有几百毫秒；丢进线程，
    # 免得别人的页面跟着一起顿一下（NiceGUI 只有一个事件循环）。
    try:
        profile, issues = await asyncio.to_thread(_parse_and_check, raw)
        # parser 拿到的是文件流，filename 会退化成 "<io.BytesIO object at 0x…>"。
        # 界面上要显示真实文件名，所以这里回填。
        profile.filename = name
        # 版本管理（#5）：学生每次上传成功即留一版快照（同一份重复传不刷屏）
        version_id = None
        if student:
            version_id = await asyncio.to_thread(
                qa_store.save_version,
                student,
                name,
                profile.char_count,
                len(profile.sections),
                profile.image_count,
                profile.table_count,
                issues,
            )
        state.put(
            "writing",
            {
                "name": name, "profile": profile, "issues": issues, "error": "",
                "student": student, "version_id": version_id,
            },
        )
    except Exception as exc:  # noqa: BLE001
        state.put("writing", {"name": name, "profile": None, "issues": [], "error": f"{type(exc).__name__} — {exc}"})
    kit.notify(f"已检查：{name}", type="positive")
    refresh()


def _parse_and_check(raw: bytes):
    profile = parse_docx(io.BytesIO(raw))
    return profile, run_all(profile)


def _result(refresh) -> None:
    data = state.get("writing")
    if not data:
        ui.html(
            '<div class="grid4" style="margin-top:14px">'
            + "".join(
                f'<div class="card tile"><div class="inner"><div class="no">{no}</div>'
                f'<h3>{kit.esc(name)}</h3><p>{kit.esc(desc)}</p></div></div>'
                for no, name, desc in CHECK_GRID
            )
            + "</div>"
        )
        ui.html(
            '<div class="note" style="margin-top:10px">还没有上传文件。四栏是检查项说明，'
            "不是示例结果 —— 传一份 docx 进来，下面会换成这份文档的真实清单。</div>"
        )
        return

    if data.get("error"):
        kit.empty("这份文件解析失败", data["error"])
        return

    profile = data["profile"]
    issues = data["issues"]
    stat = summary(issues)
    kit.kpi(
        [
            (f"{profile.char_count:,}", "字数", "", "CHARS", "TOTAL"),
            (str(len(profile.sections)), "章节", "", "SECT", "STRUCT"),
            (str(profile.image_count), "图片", "", "FIG", f"TABLE {profile.table_count}"),
            (str(stat["total"]), "检出问题", "red" if stat["severe"] else "", "FIND", f"{stat['severe']} SEVERE" if stat["severe"] else "CLEAN"),
        ],
        head="KPI ／ 文档体检",
        right="DOCX ／ 4 RULES",
    )
    ui.html(f'<div class="mono" style="margin:10px 0 6px">{kit.esc(data["name"])}</div>')

    if not issues:
        ui.html('<div class="ok-line">没有发现结构性问题。</div>')
    else:
        ui.table(
            columns=[
                {"name": "级别", "label": "级别", "field": "级别", "align": "left"},
                {"name": "类别", "label": "类别", "field": "类别", "align": "left"},
                {"name": "位置", "label": "位置", "field": "位置", "align": "left"},
                {"name": "问题", "label": "问题", "field": "问题", "align": "left"},
                {"name": "说明", "label": "说明", "field": "说明", "align": "left"},
            ],
            rows=[
                {"级别": i.severity, "类别": i.category, "位置": i.location, "问题": i.message, "说明": i.evidence}
                for i in issues
            ],
            row_key="问题",
        ).props("dense flat bordered separator=horizontal wrap-cells").classes("w-full grid-tbl").style(
            "max-height:420px"
        )

    if profile.sections:
        # 原先这里有两个面板：「章节字数分布」（横条）和「章节明细」（表）——
        # 同一份数据摆两遍，用户还得展开两次。合成一张表：横条直接画在「字数」格子里。
        peak = max((s.char_count for s in profile.sections), default=1) or 1
        with ui.expansion("章节明细").classes("rec-x"):
            cols = (
                ("编号", "76px"),
                ("标题", None),          # 吃掉剩下的宽度
                ("字数", "190px"),        # 横条 + 数字
                ("段落数", "96px"),
            )
            table = ui.table(
                columns=[
                    {
                        "name": k, "label": k, "field": k, "align": "left",
                        **({"style": f"width:{w}", "headerStyle": f"width:{w}"} if w else {}),
                    }
                    for k, w in cols
                ],
                rows=[
                    {
                        "编号": s.number,
                        "标题": s.title,
                        "字数": s.char_count,
                        "段落数": len(s.body),
                        "占位": round(s.char_count / peak * 100, 1),   # 横条宽度，不显示
                    }
                    for s in profile.sections
                ],
                row_key="编号",
            ).props("dense flat bordered separator=horizontal").classes("w-full grid-tbl")
            table.add_slot(
                "body-cell-字数",
                """
                <q-td :props="props">
                  <div class="wcell">
                    <span class="bar-track"><span class="bar-fill" :style="'width:' + props.row.占位 + '%'"></span></span>
                    <span class="wnum">{{ props.row.字数 }}</span>
                  </div>
                </q-td>
                """,
            )

    ui.html(
        f'<div class="note" style="margin-top:10px">文件：{kit.esc(profile.filename)}　|　'
        "检查项：文献引用、图表悬空、章节结构、标题承诺</div>"
    )


def _issue_rows_html(items, prefix: str = "") -> str:
    """把差异里的问题条目渲染成「记录卡」样式的小行。"""
    return "".join(
        f'<div class="rec"><div class="q">{prefix}【{kit.esc(i["severity"])} · {kit.esc(i["category"])}】'
        f'{kit.esc(i["message"])}</div><div class="sub">{kit.esc(i["location"])}</div></div>'
        for i in items
    )


def _versions_panel(actor) -> None:
    """#5 论文版本管理：修改轨迹 —— 每次上传留一版，与上一版对比。"""
    track = qa_store.version_track(actor.name)
    ui.html('<div class="eyebrow" style="margin:16px 0 4px">修改轨迹 ／ VERSION TRACK</div>')
    if not track:
        ui.html(
            '<div class="note">每次上传自动留一版快照。传第二版起，这里会显示「这次解决了什么、'
            '新引入了什么」。</div>'
        )
        return
    total = len(track)

    # 最新一版的对比摘要（本次上传相对上一版）
    newest = track[0]
    if newest["delta"] is None:
        ui.html('<div class="note">这是第一版（基线版）。再传一版，这里就能看到这轮修改解决与新增的问题。</div>')
    else:
        d = newest["delta"]
        body = (
            f'<div class="mono">本次上传（{kit.esc(newest["version"]["filename"])}）对比上一版 V{total - 1}</div>'
            f'<div class="{"ok-line" if d["resolved"] else "note"}" style="margin-top:6px">'
            f'解决了 {len(d["resolved"])} 条　·　新引入 {len(d["introduced"])} 条　·　'
            f'仍存在 {len(d["unchanged"])} 条</div>'
        )
        if d["resolved"]:
            body += _issue_rows_html(d["resolved"], "✔ 已解决　")
        if d["introduced"]:
            body += _issue_rows_html(d["introduced"], "＋ 新引入　")
        if not d["resolved"] and not d["introduced"]:
            body += '<div class="note">问题清单与上一版完全相同 —— 没有改好，也没有改坏。</div>'
        ui.html(
            f'<div class="card" style="margin-top:8px"><div class="inner">'
            f'<div class="eyebrow">本次对比 ／ LATEST DIFF</div>{body}</div></div>'
        )

    for idx, item in enumerate(track):
        v = item["version"]
        d = item["delta"]
        no = total - idx
        if d is None:
            tail = "首版基线"
        else:
            tail = (
                f'解决 {len(d["resolved"])} 条 ／ 新引入 {len(d["introduced"])} 条 ／ '
                f'仍存在 {len(d["unchanged"])} 条'
            )
        head = f"V{no}　{v['created_at']}　{v['filename'][:26]}　·　{tail}"
        with ui.expansion(head).classes("rec-x"):
            kit.meta_line(
                [
                    f"{v['char_count']} 字",
                    f"{v['section_count']} 章",
                    f"{v['image_count']} 图",
                    f"{v['table_count']} 表",
                    f"问题 {v['issue_count']}（严重 {v['severe_count']}）",
                ]
            )
            if d is None:
                ui.html('<div class="note">首版基线，没有上一版可比。之后每次上传都会留下差异。</div>')
                continue
            if not d["resolved"] and not d["introduced"] and not d["unchanged"]:
                ui.html('<div class="ok-line">这一版没有检出问题。</div>')
            if d["resolved"]:
                ui.html(
                    f'<div class="ok-line" style="margin-top:6px">这次解决了 {len(d["resolved"])} 条：</div>'
                    + _issue_rows_html(d["resolved"])
                )
            if d["introduced"]:
                ui.html(
                    f'<div class="warn-line" style="margin-top:6px">这次新引入 {len(d["introduced"])} 条：</div>'
                    + _issue_rows_html(d["introduced"])
                )
            if d["unchanged"]:
                ui.html(
                    f'<div class="note" style="margin-top:6px">仍存在 {len(d["unchanged"])} 条：</div>'
                    + _issue_rows_html(d["unchanged"])
                )
