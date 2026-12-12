"""特效运行时 —— 统一入口。

为什么所有效果共用一个 iframe，而不是每个效果一个：
1. 每个 components.html 都是一次独立的 iframe 创建 / 重建，切身份时全部重来；
2. 多个 iframe 各自往父页面插监听，容易互相抢事件，还没有统一开关；
3. 一个 runtime 里按 data-fx 分发，新增效果只改 JS，Python 侧不用动。

用法（app.py 里调一次）：
    from ui import fx
    fx.mount()

页面侧只负责打标记：
    <a data-fx="magnet">…</a>
    <text data-fx="countup" data-to="67">67</text>
"""

from __future__ import annotations

from pathlib import Path

import streamlit.components.v1 as components

_RUNTIME = Path(__file__).with_name("runtime.js")


def mount() -> None:
    """挂载到页面底部，高度 0，不占版面。"""
    js = _RUNTIME.read_text(encoding="utf-8")
    components.html(f"<script>{js}</script>", height=0, scrolling=False)
