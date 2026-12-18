"""论文工坊 · ThesisBench ｜ NiceGUI 转正版

单页 + 锚点导航，和 Streamlit 版同一套叙事顺序：
首页 → 答疑台 → 写作台 → 预演台 → 数据与环境。

**这一版和 Streamlit 版的关系**
业务逻辑一行没有重写：`core/` 原样 import，读的是同一个 `data/qa.db`。
被重写的只有界面层，所以 89 条测试仍然只覆盖 core，不需要为界面再写一套。

**为什么每段都是 @ui.refreshable**
NiceGUI 的一次事件只重画被改动的元素，不会整页重跑（这是它比 Streamlit
强的地方）。所以"提交完刷新哪一块"必须显式指定 —— 区块各管自己，
切身份时才一起刷。

跑法：run.bat，或 `.venv-nicegui\\Scripts\\python.exe app.py`
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

LAB = Path(__file__).resolve().parent
# core 层在仓库根（nicegui-lab 的上一级）。默认相对定位 —— 整个文件夹拷到任何
# 机器都能跑；TB_CORE 环境变量仍可覆盖（隔离测试 / 双版本共存时用）。
CORE_ROOT = Path(os.environ.get("TB_CORE") or LAB.parent).resolve()
if str(CORE_ROOT) not in sys.path:
    sys.path.insert(0, str(CORE_ROOT))

from nicegui import ui  # noqa: E402

from core import bootstrap, qa_store  # noqa: E402
from tb import home, memo, qa, rehearsal, shell, state, writing  # noqa: E402

# 数据目录可替换：TB_DATA 指向一个目录时，答疑库与预演库都改到那里。
# 用途是**让写入测试不污染演示库** —— 演示库里「34 条 / 陈同学 15 条」是文档
# 和录像脚本引用的不变量，随手点一次提交就会把它变成 35 条，然后对不上了。
_DATA = os.environ.get("TB_DATA")
if _DATA:
    from core import rehearsal_store
    from tb import notify_store

    _dir = Path(_DATA)
    qa_store.DB_PATH = _dir / "qa.db"
    rehearsal_store.DB_PATH = _dir / "rehearsal.db"
    notify_store.DB_PATH = _dir / "notify.db"

CSS = (LAB / "theme.css").read_text(encoding="utf-8")
# 四段脚本拼成一份注入：fx.js 是通用特效层，techtext.js 只负责首页字标，
# glideselect.js 只负责顶栏身份下拉，ghostfibers.js 负责全页浅色墨纤背景
# （都是 vue-bits 组件的原生移植）。分开存是为了各自好读；
# 前三者的挂载统一由 fx.js 的 mountAll 触发，背景是自挂载。
JS = "\n".join(
    (LAB / name).read_text(encoding="utf-8")
    for name in ("fx.js", "techtext.js", "glideselect.js", "ghostfibers.js", "swipe-row.js", "memo-widget.js", "widescreen.js")
)

# 空库自动长出来：云端容器重启、评委刚 clone，都不该看到空页面。
# 放在进程启动时做一次，不放进页面函数 —— 否则每个客户端连上来都写一次库。
bootstrap.ensure_demo()


@ui.page("/")
async def index() -> None:
    # 主题色必须走 ui.colors：它把 --q-* 写成 body 的行内样式，
    # 而 theme.css 里 body{--q-primary:…} 根本压不过 Quasar 的 body.body--light 与
    # NiceGUI 自己的默认值（实测长期是 #5898d4 的蓝）。结果单选/复选/输入框聚焦
    # 全是蓝的，跟纸感打架。行内样式优先级最高，这一句就够。
    ui.colors(
        primary="#111111", secondary="#3D3D3D", accent="#E30613",
        dark="#111111", positive="#1F6B3A", negative="#E30613",
    )

    shell.inject(CSS, JS)

    # ── 各区块：各自刷新，互不牵连 ─────────────────────────────
    @ui.refreshable
    def home_section() -> None:
        home.render(state.current_actor(), home_section.refresh)

    @ui.refreshable
    def qa_section() -> None:
        qa.render(state.current_actor(), qa_section.refresh)

    @ui.refreshable
    def writing_section() -> None:
        writing.render(state.current_actor(), writing_section.refresh)

    @ui.refreshable
    def rehearsal_section() -> None:
        rehearsal.render(state.current_actor(), rehearsal_section.refresh)

    # 便签「转清单」在答疑台/任何位置发生，预演台的补充项区块必须跟着亮 ——
    # 处理器拿不到 rehearsal_section.refresh（局部量），页面构建时挂个钩子给它。
    state.set_refresh("rehearsal", rehearsal_section.refresh)

    @ui.refreshable
    def memo_section() -> None:
        """悬浮便签：固定定位，不在版面流里；放版面之后渲染即可。"""
        memo.render(state.current_actor())

    @ui.refreshable
    def tail_section() -> None:
        shell.tail(on_reset=on_reset_data)
        shell.footer(state.current_actor(), qa_store.list_records())

    def on_reset_data() -> None:
        """清空示例数据：核心库由各 store 自己处理，通知一并清掉，红点不残留。"""
        try:
            from tb import notify_store
            notify_store.clear_all()
        except Exception:
            pass
        on_identity()

    def on_identity() -> None:
        """身份是页面级状态：切完所有区块都得重算，否则会看到上一个人的数字。"""
        for section in (home_section, qa_section, writing_section, rehearsal_section, tail_section, memo_section):
            section.refresh()

    shell.header(state.current_actor(), on_identity)

    with ui.element("div").classes("wrap"):
        with ui.element("div").classes("layout"):
            with ui.element("aside").classes("rail"):
                shell.rail()
            with ui.element("div").classes("main"):
                home_section()
                qa_section()
                writing_section()
                rehearsal_section()
                tail_section()

    # 悬浮便签：fixed 定位，放版面外（切身份时随 on_identity 重建换清单）
    memo_section()

    # ── 临时诊断条（排查宽屏缩放用，定位后删）──
    ui.run_javascript("""
      const b = document.createElement('div');
      b.style.cssText = 'position:fixed;left:8px;bottom:8px;z-index:99999;' +
        'background:#111;color:#F2F1EC;font:12px Consolas;padding:5px 10px';
      const upd = () => {
        const w = document.querySelector('.wrap');
        b.textContent = 'innerWidth=' + window.innerWidth +
          '  zoom=' + (w ? (getComputedStyle(w).zoom || '1') : '?');
      };
      window.addEventListener('resize', upd);
      setInterval(upd, 800);
      upd();
      document.body.appendChild(b);
    """)


if __name__ in {"__main__", "__mp_main__"}:
    ui.run(
        title="论文工坊 · ThesisBench",
        port=int(os.environ.get("TB_PORT", "8600")),
        reload=False,
        show=False,
        favicon="📄",
        # app.storage.user 靠它签名 cookie。换到真实环境必须换掉这个值。
        storage_secret="thesisbench-lab-local-only",
    )
