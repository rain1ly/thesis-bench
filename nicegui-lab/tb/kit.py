"""排版与渲染工具 —— 只产出 HTML 片段和小控件，不含任何业务判断。

为什么还要保留这一层：纸底黑框这套视觉有一批重复出现的骨架
（区块扉页、KPI、元信息行、横条图、标题逐字）。散在各页面里，
改一次字号要改八处；收在这里就只有一处。
"""

from __future__ import annotations

import asyncio
import html as _html
import threading
from typing import Iterable, Sequence

from nicegui import ui

# ---------------------------------------------------------------- 基元


def esc(v: object) -> str:
    return _html.escape(str(v if v is not None else ""), quote=True)


def wordmark() -> str:
    """THESIS·BENCH：BENCH 是黑边镂空（描边、无填充）。

    BENCH 的小写字母要留这件"空心"外衣，THESIS 保持实心，两者对比才是字标；
    早先逐字拆 span 的那套（悬停每个字母变虚线轮廓，复刻 TechText）已经去掉，
    现在就是一个普通的 span，不挂伪元素、不响应鼠标。
    """
    return '<div class="tt">THESIS<span class="dash">·</span><span class="out">BENCH</span></div>'


def eyebrow(text: str) -> None:
    ui.html(f'<div class="eyebrow">{esc(text)}</div>')


def section_head(no: str, title: str, meta: str) -> None:
    ui.html(
        f'<div class="sec-head"><span class="no">{esc(no)}</span>'
        f"<h2>{esc(title)}</h2><span class=\"meta\">{esc(meta)}</span></div>"
    )


def section_open(sid: str) -> None:
    """区块锚点。导航用原生 #hash，浏览器自己滚，不走服务端。"""
    ui.html(f'<div class="sec" id="sec-{esc(sid)}"></div>')


def kpi(items: Sequence[Sequence[str]], head: str = "KPI", right: str = "") -> None:
    """数字概览，做成一张**台账**：表头 + 细线分行 + 右侧小标签。

    items：[(值, 中文标签, 附加类, 红色代号, 右侧标签)]，后两项可省。
    附加类只允许 ''/'red'（'red' 同时把代号和右侧标签标红）。

    为什么不再是一排四个大数字：四个等宽格子把数字和标签压成"仪表盘"，
    而这一页其余部分（待办队列、审核列表）都是"一行一件事"的台账语气 ——
    两套语言并排，格子那块就成了最扎眼的一块。现在它和队列同构：
    `34  REC  答疑记录 …… ALL`，一行读一条，眼睛顺着细线往下走。
    """
    rows = []
    for item in items:
        v, label, cls = item[0], item[1], item[2] if len(item) > 2 else ""
        code = item[3] if len(item) > 3 else ""
        badge = item[4] if len(item) > 4 else ""
        hot = " hot" if cls == "red" else ""
        vcls = " red" if cls == "red" else ""
        rows.append(
            f'<div class="kpi-row{hot}"><span class="v{vcls}">{esc(v)}</span>'
            f'<span class="code">{esc(code)}</span>'
            f'<span class="k">{esc(label)}</span>'
            + ('<span class="lead"></span>'
               f'<span class="badge">{esc(badge)}</span>' if badge else "")
            + "</div>"
        )
    head_html = (
        f'<div class="kpi-head"><span>{esc(head)}</span><span class="sort">{esc(right)}</span></div>'
        if head else ""
    )
    ui.html(f'<div class="kpi">{head_html}{"".join(rows)}</div>')


def meta_line(parts: Iterable[object]) -> None:
    body = "　·　".join(esc(p) for p in parts if p)
    ui.html(f'<div class="sub">{body}</div>')


def chip(text: str, kind: str = "") -> str:
    return f'<span class="chip {kind}">{esc(text)}</span>'


def bars(rows: Sequence[tuple[str, float, str]], unit: str = "") -> None:
    """横条图。rows: [(标签, 0–1 的值, 右侧文字)]。

    不用图表库：这些图只有一条数据维度，<div> 就能画完，
    外加的 300KB 依赖换不来任何信息量。
    """
    if not rows:
        return
    peak = max((v for _l, v, _r in rows), default=1) or 1
    body = "".join(
        f'<div class="bar-row"><span class="bar-label">{esc(label)}</span>'
        f'<span class="bar-track"><span class="bar-fill" style="width:{v / peak * 100:.1f}%"></span></span>'
        f'<span class="bar-num">{esc(right)}</span></div>'
        for label, v, right in rows
    )
    ui.html(f'<div class="bars">{body}</div>')


def notify(message: object, **kwargs) -> None:
    """站内提示统一从**右上角**弹出（Time.toast 的位置就是这里）。

    为什么不逐个 `ui.notify(..., position=...)`：NiceGUI 的 position 默认是 `bottom`，
    15 个调用点各写一遍，漏一个就从底下冒出来 —— 底部正好压着提问框和主按钮，
    提示会挡住用户下一步要点的东西。位置收在这一处，样式（`.tb-toast`）跟着类走。
    """
    ui.notify(message, position="top-right", classes="tb-toast", **kwargs)


def empty(title: str, hint: str = "") -> None:
    ui.html(
        f'<div class="rec empty"><div class="q">{esc(title)}</div>'
        f'<div class="sub">{esc(hint)}</div></div>'
    )


def note(text_html: str) -> None:
    ui.html(f'<div class="note">{text_html}</div>')


# ---------------------------------------------------------------- 流式


async def stream_into(label: ui.label, gen, prefix: str = "") -> str:
    """把同步生成器逐块刷进一个 label，且**不阻塞事件循环**。

    为什么不能直接 `for chunk in gen`：NiceGUI 是单 asyncio 循环，
    同步迭代期间卡在网络上，整个站点的所有用户都会冻住（Streamlit 不会，
    它每会话一线程）。所以整条流丢进独立线程，用队列把片段送回循环。
    """
    queue: asyncio.Queue = asyncio.Queue()
    loop = asyncio.get_running_loop()

    def worker() -> None:
        try:
            for chunk in gen:
                loop.call_soon_threadsafe(queue.put_nowait, chunk)
        except Exception as exc:  # noqa: BLE001 - 线程里的异常必须带回界面
            loop.call_soon_threadsafe(queue.put_nowait, f"\n\n[生成中断：{exc}]")
        finally:
            loop.call_soon_threadsafe(queue.put_nowait, None)

    threading.Thread(target=worker, daemon=True).start()
    buf = prefix
    label.text = buf
    while True:
        chunk = await queue.get()
        if chunk is None:
            break
        buf += chunk
        label.text = buf
        await asyncio.sleep(0)      # 让出一次循环，前端才会看到逐字效果
    return buf


# ---------------------------------------------------------------- 小控件


def line_button(text: str, on_click=None, primary: bool = False) -> ui.button:
    """线框按钮。Quasar 的默认填充色会把纸感打散，所以统一走这一类。

    三件鼠标反馈（CSS + fx.js 各一半）：
      data-fx=spark        按下时爆一簇红线头
      data-cursor-snap     站内准星的四个角括号收到按钮边框上（不给文字标签，按钮自己写着）
      hover/active 的抬起、压进纸里 —— 见 theme.css「按钮的鼠标反馈」
    """
    # color=None 不能省：默认 primary 会给根节点挂上 .text-primary，
    # 而 Quasar/NiceGUI 那条规则在 @layer 里 —— 带 !important 的分层声明
    # 优先级高于我们这种不分层的 !important，字色会被硬按成主色蓝，
    # 黑底按钮上就是"蓝字黑底"（hover 变红底后更难认）。颜色一律由 theme.css 说了算。
    btn = ui.button(text, on_click=on_click, color=None)
    btn.props("flat dense no-caps unelevated data-fx=spark data-cursor-snap")
    btn.classes("line primary" if primary else "line")
    return btn


def text_input(label: str, value: str = "", width: str = "100%", placeholder: str = "") -> ui.input:
    box = ui.input(label, value=value, placeholder=placeholder).props("outlined dense")
    box.style(f"width:{width}")
    return box


def text_area(label: str, value: str = "", height: int = 100, placeholder: str = "") -> ui.textarea:
    box = ui.textarea(label, value=value, placeholder=placeholder).props("outlined dense")
    box.style(f"width:100%;--ta-h:{height}px")
    box.classes("ta")
    return box


def select(label: str, options: Sequence[str], value: str = "", width: str = "100%", on_change=None) -> ui.select:
    box = ui.select(list(options), value=value or None, label=label, on_change=on_change)
    box.props("outlined dense")
    box.style(f"width:{width}")
    return box
