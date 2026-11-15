"""数一条 CSS 选择器在真实页面里命中几个 —— 录屏取证用。

为什么需要它：
ui/theme.py 里曾用 `[data-baseweb="select"]`、`stVerticalBlockBorderWrapper`
这类选择器写样式，在 Streamlit 1.66 上**一个都不存在**，样式静默失效 ——
不报错、不警告，只是没效果。光看代码永远看不出来，只能在真实 DOM 上数。

用法：
    .venv\\Scripts\\python.exe scripts\\probe_selector.py [端口] [路径] [选择器...]
    .venv\\Scripts\\python.exe scripts\\probe_selector.py 8501 / "[data-baseweb]" ".tb-kpi"
"""

from __future__ import annotations

import sys

from playwright.sync_api import sync_playwright

DEFAULT_SELECTORS = [
    "[data-baseweb]",
    ".stVerticalBlockBorderWrapper",
    "[data-testid='stExpander']",
    ".tb-kpi",
    ".tb-sechead",
]


def main() -> None:
    port = sys.argv[1] if len(sys.argv) > 1 else "8501"
    path = sys.argv[2] if len(sys.argv) > 2 else "/"
    selectors = sys.argv[3:] or DEFAULT_SELECTORS

    with sync_playwright() as p:
        browser = p.chromium.launch(channel="msedge")
        page = browser.new_page(viewport={"width": 1440, "height": 1000})
        page.goto(f"http://localhost:{port}{path}", wait_until="networkidle", timeout=45000)
        page.wait_for_timeout(2500)

        print(f"页面：http://localhost:{port}{path}")
        print("-" * 52)
        for sel in selectors:
            n = page.eval_on_selector_all(sel, "els => els.length")
            mark = "✅" if n else "❌"
            print(f"{mark}  {sel:<34} 命中 {n}")
        print("-" * 52)
        print("命中 0 = 这条选择器在这版 Streamlit 上不存在，写多少 CSS 都不会生效。")

        browser.close()


if __name__ == "__main__":
    main()
