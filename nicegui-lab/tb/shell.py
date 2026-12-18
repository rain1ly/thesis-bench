"""外壳：顶栏、身份切换、页脚、数据与环境两块尾巴。

身份这一段是这个版本唯一有副作用的地方，所以写清楚：
Streamlit 用 `identity.ensure()` 消费一个"挂起标记"，因为控件一旦创建
就不能再写 state。NiceGUI 没有这个约束 —— 状态是我们的字典，
点确认就写进去，然后让各个区块自己刷新。
"""

from __future__ import annotations

import asyncio
import html
import json
from datetime import date, datetime

from nicegui import app, ui

from core import bootstrap, identity, qa_store, rehearsal
from core.ai_client import load_config, ping

from . import kit, notify_bell, state

# 导航项：宽屏渲染成左侧竖尺（rail），窄屏渲染成顶栏横向刻度（_nav）。
# data-sec 是滚动联动与锚点的唯一依据，两边共用同一份清单。
NAV_ITEMS = (
    ("sec-home", "01", "首页"),
    ("sec-qa", "02", "答疑台"),
    ("sec-writing", "03", "写作台"),
    ("sec-rehearsal", "04", "预演台"),
    # 第 5 项指向页底那块（数据来源 / 清空 / 环境自检）。
    # 它原先没有锚点，只能靠滚到底才看得见；给它一个门牌，尺子才算完整。
    ("sec-settings", "05", "设置"),
)


def _nav() -> str:
    """窄屏用的横向导航（顶栏里）。

    宽屏时它被 CSS 隐藏，换成左侧竖栏 —— 见 rail()。
    两个导航共用 .ls-item，滚动联动的 JS 会同时点亮它们。
    """
    items = "".join(
        f'<a class="ls-item" href="#{sec}" data-sec="{sec}" data-cursor-label="跳转 ／ {no}">'
        f'<i></i><span class="ls-k">{no}</span><span class="ls-t">{name}</span></a>'
        for sec, no, name in NAV_ITEMS
    )
    return f'<div class="tb-nav lsnav">{items}</div>'


NAV = _nav()


def rail() -> None:
    """左侧竖排导航 —— 按 LineSidebar 组件源码逐值实现。

    结构照组件：`nav > ul > li`，标尺线是 li 内部的绝对定位元素，放在**左侧**
    （组件用 `left: calc(-1*marker-length - marker-gap)`，nav 加同宽左内边距留槽），
    相邻两项之间再用 li::after 画一根短刻度。
    所有随动只由 li 上的 `--effect`（0→1）驱动，交给 CSS 的 color-mix / scaleX / translateX；
    数值平滑在 fx.js 的 mountRail 里做（指数趋近，100ms），和组件的 runFrame 一致。
    """
    items = "".join(
        f'<li class="rail-item" data-sec="{sec}">'
        f'<span class="rl-marker" aria-hidden="true"></span>'
        f'<a class="rl-link" href="#{sec}">'
        f'<span class="rl-no">{no}</span><span class="rl-label">{name}</span>'
        f"</a></li>"
        for sec, no, name in NAV_ITEMS
    )
    ui.html(f'<nav class="railnav"><ul class="rail-list">{items}</ul></nav>')


def inject(css: str, js: str) -> None:
    ui.add_head_html(f"<style>{css}</style>")
    ui.add_body_html(f"<script>{js}</script>")


# ---------------------------------------------------------------- 顶栏
def header(actor, on_change) -> None:
    with ui.element("div").classes("tb-head"):
        with ui.element("div").classes("tb-head-in"):
            ui.html(kit.wordmark())
            ui.html(NAV)
            # 宽屏时顶栏导航被隐藏，这一格负责把右边的 chip 与身份按钮推到最右
            ui.element("div").style("flex:1")
            demo_chip()
            notify_bell.render()
            identity_picker(actor, on_change)


def _role_pool() -> list[tuple[str, str, str]]:
    """全部可切换身份：(role, name, tag)。学生在前 —— 演示时绝大多数是学生视角。"""
    people = [(state.ROLE_STUDENT, n, "STUDENT") for n in identity.student_names()]
    people += [(state.ROLE_TEACHER, n, "TEACHER") for n in identity.teacher_names()]
    return people


def identity_picker(actor, on_change) -> None:
    """顶栏身份 chip —— 换成 vue-bits 的 GlideSelect（原生移植，见 glideselect.js）。

    为什么不再用「按钮 + 弹层 + 角色单选 + 确认」四步：
    六个身份本来就是一份扁平清单，选谁就是谁，中间那两步只是负担。
    现在点 chip → 面板从它右下角长出来 → 悬停药丸跟着指针滑 → 松手即切。

    服务端只收一件事：`tb-gs-pick` 事件里的 `value`（形如 `老师|张老师`）。
    选中的文案由 JS 自己改，所以顶栏不需要整块刷新；**真正要重算的是页面各区**，
    交给 on_change（app.py 的 on_identity：五个 refreshable 一起刷）。

    位置参数：align=right —— chip 在顶栏最右，面板必须往左长，否则出屏。
    placement=bottom，下方空间不够时组件自己翻到上方（顶栏下面就是正文，够用）。
    """
    options = [
        {"value": f"{role}|{name}", "label": f"{role} · {name}", "tag": tag}
        for role, name, tag in _role_pool()
    ]

    holder = ui.html(
        '<span class="idchip-slot" data-gs-key="identity" data-gs-label="切换身份" '
        f"data-gs-options=\"{html.escape(json.dumps(options, ensure_ascii=False), quote=True)}\" "
        f'data-gs-value="{html.escape(f"{actor.role}|{actor.name}", quote=True)}" '
        'data-gs-size="sm" data-gs-radius="4" data-gs-width="196" '
        'data-gs-placement="bottom" data-gs-align="right" '
        'data-gs-pop="180" data-gs-glide="220"></span>'
    )
    holder.classes("idchip-wrap")

    def on_pick(e) -> None:
        args = e.args if isinstance(e.args, dict) else {}
        raw = str(args.get("value") or "")
        if "|" not in raw:
            return
        role, name = raw.split("|", 1)
        if role not in (state.ROLE_STUDENT, state.ROLE_TEACHER):
            return
        state.set_actor(role, name)
        on_change()

    # 默认的 js_handler 会把整个 Event 序列化，拿不到 detail；这里只要 detail。
    holder.on("tb-gs-pick", on_pick, js_handler="(e) => emit(e.detail)")


def demo_chip() -> None:
    """顶栏里的示例数据标记。

    为什么放这里而不是页面顶部一行、也不是页脚：
    · 顶栏是 sticky 的，滚动到任何位置都看得见 —— 比页脚那行更难被漏掉；
    · 只占一个 chip 的位置，不抢首屏版面；
    · 关键是它仍然在**顶部**，所以技术文档 221 与部署说明 107
      里「页面顶部标明」那句话继续成立，材料不用改。

    详细口径（34 条 / 4 条公开来源 / 4 条虚构学生线）在页底「数据来源与清空」里，
    这里只给一句话 + 悬停提示。
    """
    if not bootstrap.is_demo():
        return
    ui.html(
        '<span class="demo-chip" data-cursor-label="示例数据 ／ 非真实访谈" '
        'title="虚构学生，非真实访谈。完整说明见页底「数据来源与清空」。">'
        '<i class="d"></i>当前为示例数据 · 非真实访谈</span>'
    )


# ---------------------------------------------------------------- 尾巴
def tail(on_reset=None) -> None:
    """两块评审会问的东西：数据能不能清、密钥到底通不通。

    它现在是导航里的「05 设置」，所以要有自己的锚点和扉页 —— 否则点了跳不过来，
    滚动联动也认不出这一区。
    """
    kit.section_open("settings")
    kit.section_head("05", "设置", "DATA ／ ENV")
    ui.html('<div class="tail-rule"></div>')
    with ui.element("div").classes("tail-grid"):
        _data_block(on_reset)
        _env_block()

    ui.html(
        '<div class="note" style="margin-top:18px">论文工坊 · ThesisBench ｜ 演示版：'
        "身份切换代替登录，生产环境接学校统一认证　·　数据为示例数据，页面已标明</div>"
    )


def _data_block(on_reset=None) -> None:
    """数据来源说明 + 清空入口。

    清空这一步改成弹窗二次确认：之前是"勾选 + 按钮"紧挨着展开面板，
    实测一次误触就能把演示库清成 0 条（还写了 demo_off，不会自动恢复）。
    删除不可逆，确认就必须是一次明确的阻断，而不是面板里的一个普通按钮。
    """
    with ui.dialog() as dlg, ui.card().classes("idcard"):
        ui.html('<div class="eyebrow">清空示例数据</div>')
        ui.html(
            '<div class="note" style="line-height:1.9;margin-top:8px">'
            "会删除全部答疑与预演记录，<b>且不会自动恢复</b> —— "
            "系统会记住你主动清过一次，之后按真实数据对待。"
            "想再回来只能手工跑 <code>scripts/reset_demo.py --yes</code>。</div>"
        )
        with ui.element("div").style("display:flex;gap:10px;margin-top:16px"):
            kit.line_button("取消", on_click=dlg.close)
            confirm = kit.line_button("确认清空", primary=True)

        def do_clear() -> None:
            n_qa, n_reh = bootstrap.clear_demo()
            dlg.close()
            kit.notify(f"已清空 {n_qa} 条答疑、{n_reh} 条预演记录", type="warning")
            if on_reset:
                on_reset()

        confirm.on_click(do_clear)

    # group=tail-info：NiceGUI Expansion 原生手风琴参数——开一个自动合另一个。
    # 必须走构造参数，.props() 后补的 group 在 JS 侧不注册（实测无效）。
    with ui.expansion("数据来源与清空", group="tail-info").classes("tail-box") as e_clear:
        if not bootstrap.is_demo():
            ui.html(
                '<div class="note">当前库<b>不是示例数据</b>，不提供一键清空。真实学生记录只能手工处理。</div>'
            )
            return None

        from core.qa_seed import EXTERNAL_QUESTIONS, SEED

        n = qa_store.stats()["total"]
        ui.html(
            '<div class="note" style="line-height:1.9;margin-bottom:10px">'
            f"当前库是<b>示例数据</b>：{n} 条答疑（示例集 {len(SEED)} 条），其中 "
            f"{len(EXTERNAL_QUESTIONS)} 条问题取自公开社区记录（已脱敏，非本人提问，界面已标注来源），"
            "另有 4 条虚构学生线。整库用于演示流程与冷启动，"
            "<b>不是真实访谈记录</b>，也不会写成真实记录。</div>"
        )
        kit.line_button("清空示例数据…", on_click=lambda: dlg.open())
        ui.html('<div class="note" style="margin-top:8px">清空之后，系统把这份库当真实数据对待，不会再自动载入。</div>')

    return e_clear


def _env_block() -> None:
    cfg = load_config()
    with ui.expansion("环境自检 · 密钥与模型连通性", group="tail-info").classes("tail-box") as e_env:
        tone = {"ok": ("ok", f"已读到密钥，来源：{cfg.source}"),
                "placeholder": ("warn", f"文件找到了（{cfg.source}），但里面还是模板原文，密钥没填进去。"),
                "invalid": ("warn", f"密钥只有 {len(cfg.api_key.strip())} 位，疑似复制不全。"),
                }.get(cfg.state, ("bad", "没有读到密钥（查找位置：.env、环境变量）"))
        ui.html(f'<div class="env-line {tone[0]}">{kit.esc(tone[1])}</div>')
        ui.html(f'<div class="note mono">模型：{kit.esc(cfg.model)}　|　接口：{kit.esc(cfg.base_url)}</div>')

        result = ui.html("")

        async def probe() -> None:
            result.set_content('<div class="note">正在发 8 token 探测…</div>')
            ok, msg = await asyncio.to_thread(ping, cfg)   # 网络调用，必须离开事件循环
            result.set_content(f'<div class="env-line {"ok" if ok else "bad"}">{kit.esc(msg)}</div>')

        kit.line_button("测试连通性（8 token 探测）", on_click=probe)

        # ── 低动效模式：低配机房的兜底，也是工程分的答辩话术 ──
        # 值存 app.storage.user（跟浏览器走，本机设置不该换个人就变）。
        # 生效靠 html.tb-lowfx 一个类：背景 display:none（IO 自动停帧）、
        # 火花与字标扫光在 JS 里见类即撤。
        ui.html('<div style="height:1px;background:var(--line);margin:12px 0"></div>')
        low = bool(app.storage.user.get("low_fx", False))
        ui.run_javascript(
            "document.documentElement.classList.toggle('tb-lowfx', " + ("true" if low else "false") + ")"
        )

        def on_low(v: bool) -> None:
            app.storage.user["low_fx"] = bool(v)
            ui.run_javascript(
                "document.documentElement.classList.toggle('tb-lowfx', " + ("true" if v else "false") + ")"
            )

        ui.switch("低动效模式", value=low, on_change=lambda e: on_low(e.value)).props("dense")
        ui.html('<div class="note">低配机房的兜底：暂停背景纤维、关闭按钮火花与字标扫光，'
                "其余功能不受影响。演示机卡顿时开这个。</div>")

    return e_env


def footer(actor, records) -> None:
    risks = rehearsal.build_profile(records)
    high = sum(1 for t in risks if t.level == "高")
    bits = [
        f"TC {datetime.now().strftime('%H:%M:%S')}",
        f"REC {len(records)}",
        f"STU {len({r.student for r in records})}",
        f"TCH {len(identity.teacher_names())}",
        f"HIGH {high}",
        f"MODE ／ {'TEACHER' if actor.is_teacher else 'STUDENT'}",
        date.today().strftime("%Y.%m.%d"),
    ]
    ui.html('<div class="foot-line">' + "　·　".join(kit.esc(b) for b in bits) + "</div>")
