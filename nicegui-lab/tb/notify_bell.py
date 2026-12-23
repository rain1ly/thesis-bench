"""顶栏消息铃铛 + 可展开面板。

两条硬约束的实现位置：
· 师生隔离：收件箱按 (role, name) 双键查库（notify_store），铃铛每次 tick
  都用「当前身份」重新读数 —— 切身份即切收件箱，谁也看不到谁的。
· 不干扰主应用：整个组件只占顶栏一个 chip 位；面板是 absolute 定位的浮层，
  挂在顶栏（z-index 2100）自己的层叠上下文里，不会盖到别处；
  轮询是 3 秒一次的毫秒级查询，无推送、无全局状态。

放大缩小：两态 —— 收起是铃铛 + 红点数字，点开是通知面板；行末「全部已读」。
跳转：通知带记录 id，点击后 mark_read → run_javascript 滚到 #sec-qa 并展开
对应那条 .rec-x（Quasar 的展开项按 aria-expanded 判断，不盲点）。
"""

from __future__ import annotations

from nicegui import ui

from core import identity

from . import kit, notify_store, state

_KIND = {
    "advice": "老师建议",
    "accepted": "已入库",
    "rejected": "已退回",
    "new_question": "新提问",
}


def _rows_sig(actor, rows) -> tuple:
    """列表内容指纹：身份 + 每条 (id, 已读与否)。tick 只在指纹变化时重建 DOM。"""
    return (actor.role, actor.name, tuple((r["id"], r["read"]) for r in rows))


def _actor():
    return state.current_actor()


def _badge_html(count: int) -> str:
    if count <= 0:
        return '<span class="bell-badge" style="display:none"></span>'
    return f'<span class="bell-badge">{min(count, 99)}</span>'


def _jump_js(rid: int) -> str:
    """滚到答疑台，切到「我的问题」页签（记录面板只渲染活动页签），
    展开 #rid 那条记录并居中。找不到记录就只滚到分区。"""
    return f"""
    (async () => {{
      const sleep = (ms) => new Promise(r => setTimeout(r, ms));
      const sec = document.querySelector('#sec-qa');
      if (sec) sec.scrollIntoView({{behavior: 'smooth', block: 'start'}});
      await sleep(300);
      const find = () => [...document.querySelectorAll('.rec-x')]
        .find(x => (x.innerText || '').trim().startsWith('#{rid:03d}'));
      let target = find();
      if (!target) {{
        const tab = [...document.querySelectorAll('.q-tab')]
          .find(x => (x.innerText || '').includes('我的问题'));
        if (tab) {{ tab.click(); await sleep(600); }}
        target = find();
      }}
      if (target) {{
        const content = target.querySelector('.q-expansion-item__content');
        const header = target.querySelector('.q-item');
        if (content && !content.offsetParent && header) header.click();  // 收着才点开
        await sleep(380);
        target.scrollIntoView({{behavior: 'smooth', block: 'center'}});
      }}
    }})();
    """


def render() -> None:
    """在顶栏里占一个 chip 位。shell.header 调一次即可。"""
    actor = _actor()
    count = notify_store.unread(actor.role, actor.name)

    # 每个页面（客户端）各自一份开合状态与上次渲染指纹 —— 不再用模块级 _FLAG，
    # 否则两个标签页会互相开关面板。
    opened = {"v": False}
    last_sig = {"v": None}

    with ui.element("div").classes("bell-wrap"):
        btn = ui.element("div").classes("bell-btn")
        btn.on("click", lambda: toggle())
        # 站内准星适配：四个红角括号吸附到铃铛边框上（PAD=6，同 kit.line_button 手感）；
        # 标签带实时未读数，tick 里跟随刷新。铃铛是纯图标没文字，标签正好补位。
        _cursor_lbl = {"text": None}

        def set_cursor_label(n: int) -> None:
            text = f"通知 ／ {n} 未读" if n > 0 else "消息中心"
            if text != _cursor_lbl["text"]:
                _cursor_lbl["text"] = text
                btn.props(f'data-cursor-label="{text}"')

        set_cursor_label(count)
        with btn:
            ui.html(
                '<svg viewBox="0 0 24 24" width="13" height="13" fill="none" stroke="currentColor" '
                'stroke-width="2" stroke-linecap="round" stroke-linejoin="round">'
                '<path d="M18 8a6 6 0 0 0-12 0c0 7-3 9-3 9h18s-3-2-3-9"/><path d="M13.7 21a2 2 0 0 1-3.4 0"/></svg>'
            )
            badge = ui.html(_badge_html(count))

        panel = ui.element("div").classes("bell-panel")
        panel.style("display:none")

    def tick() -> None:
        """3 秒轮询：换身份自动换收件箱；面板开着且内容真的变了才重建。

        原来是「开着就无条件 fill_panel」——每 3 秒 clear 重建一次，
        scrollTop 被重置、高度瞬间塌陷，看着就是面板不断往上跳。"""
        a = _actor()
        n = notify_store.unread(a.role, a.name)
        badge.set_content(_badge_html(n))
        set_cursor_label(n)
        if opened["v"]:
            rows = notify_store.list_for(a.role, a.name)
            if _rows_sig(a, rows) != last_sig["v"]:
                fill_panel(rows)

    def toggle() -> None:
        opened["v"] = not opened["v"]
        panel.style("display:block" if opened["v"] else "display:none")
        if opened["v"]:
            last_sig["v"] = None      # 打开时必画一次
            fill_panel()

    def close() -> None:
        opened["v"] = False
        panel.style("display:none")

    def on_swipe(e: dict) -> None:
        """SwipeRow 的动作回传：del=滑到底删除；read=抽屉里的已读。
        删除延迟 250ms 再重建列表 —— 等折叠动画播完，不然行会瞬间消失。"""
        try:
            # NiceGUI 的 .on 回传：payload 在 e.args 里（和 shell.on_pick 同一形态）
            args = e.args if isinstance(e.args, dict) else {}
            nid = int(args.get("nid", 0))
            kind = args.get("kind")
            if kind == "del":
                notify_store.delete(nid)
            elif kind == "read":
                notify_store.mark_read(nid)
            else:
                return
        except Exception:
            return
        a = _actor()
        badge.set_content(_badge_html(notify_store.unread(a.role, a.name)))
        if opened["v"]:
            ui.timer(0.25, fill_panel, once=True)

    panel.on("tb-swipe", on_swipe, js_handler="(e) => emit(e.detail)")

    def fill_panel(rows=None) -> None:
        a = _actor()
        if rows is None:
            rows = notify_store.list_for(a.role, a.name)
        last_sig["v"] = _rows_sig(a, rows)
        # 重建会重置滚动位置：先让前端把 scrollTop 记到 window 上，重建后再贴回。
        ui.run_javascript(
            "window.__bellScroll = (document.querySelector('.bell-panel') || {}).scrollTop || 0;"
        )
        panel.clear()
        with panel:
            who = "老师收件箱" if a.is_teacher else "学生收件箱"
            ui.html(
                f'<div class="bell-panel-head"><span>{kit.esc(who)} ／ {kit.esc(a.name)}</span>'
                f'<span>{len(rows):02d} 条</span></div>'
            )
            if not rows:
                ui.html('<div class="bell-empty">还没有消息。</div>')
            for r in rows:
                unread_cls = "" if r["read"] else " unread"
                tag = _KIND.get(r["kind"], r["kind"])

                def open_row(nid=r["id"], rid=r["target_id"], sec=r["target_sec"] or "#sec-qa"):
                    notify_store.mark_read(nid)
                    close()
                    if rid:
                        ui.run_javascript(_jump_js(rid))
                    else:
                        ui.run_javascript(
                            "document.querySelector('%s').scrollIntoView({behavior:'smooth',block:'start'})" % sec
                        )
                    tick()

                # SwipeRow 壳：swipe-row.js 挂载成「往左滑露出 已读／删除」。
                # nid 走 data 属性，事件统一冒泡到面板级 handler（见 on_swipe）。
                host = ui.element("div").classes("sw").props(
                    f"data-nid={r['id']}" + (" data-unread=1" if not r["read"] else "")
                )
                with host:
                    with ui.element("div").classes(f"bell-row{unread_cls} sw-row").on("click", open_row):
                        ui.html(
                            f'<span class="bell-kind">{kit.esc(tag)}</span>'
                            f'<span class="bell-time">{kit.esc((r["created_at"] or "")[5:16])}</span>'
                        )
                        ui.html(f'<div class="bell-title">{kit.esc(r["title"])}</div>')
                        if r["body"]:
                            ui.html(f'<div class="bell-body">{kit.esc(r["body"])}</div>')

            if rows:
                def mark_all() -> None:
                    notify_store.mark_all_read(a.role, a.name)
                    fill_panel()

                ui.html('<div style="height:10px"></div>')
                kit.line_button("全部已读", on_click=mark_all)

        # 重建完成后把滚动位置贴回去（下一帧，等 DOM 补丁落地）。
        ui.run_javascript(
            "requestAnimationFrame(() => { const p = document.querySelector('.bell-panel');"
            " if (p && window.__bellScroll) { p.scrollTop = window.__bellScroll; } });"
        )

    # 轮询：3 秒一次。带 async 上下文的页面级 timer，客户端断开自动停。
    ui.timer(3.0, tick)
