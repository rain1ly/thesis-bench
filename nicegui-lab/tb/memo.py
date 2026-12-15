"""悬浮便签窗 —— 数据层。

备忘录是个人草稿，不是答疑事实：不进核心库，放 app.storage.user
（跟着签名 cookie 走）。键里带「角色|姓名」—— 切身份即切换清单，
师生互不可见（消息中心同一条硬约束）。

数据流是「客户端权威」：清单在 JS 内存里增/勾/删（弹簧动画不等服务端），
每次变更把全量 {items, side, topFrac} 发回来，这里只做校验和落盘，
不回流、不重建 DOM —— 回流会打断弹簧动画。
"""

from __future__ import annotations

import json

from nicegui import app, ui

from . import checklist, kit, state

_KEY = "memo::{role}|{name}"
_MAX_ITEMS = 100
_MAX_TEXT = 200


def _key(actor) -> str:
    return _KEY.format(role=actor.role, name=actor.name)


def load(actor) -> dict:
    raw = app.storage.user.get(_key(actor))
    if not isinstance(raw, dict):
        return {"items": [], "side": "right", "topFrac": 0.62}
    items = []
    for it in raw.get("items", [])[:_MAX_ITEMS]:
        if not isinstance(it, dict):
            continue
        text = str(it.get("text", ""))[:_MAX_TEXT].strip()
        if not text:
            continue
        items.append({"id": int(it.get("id", 0)), "text": text, "done": bool(it.get("done"))})
    side = "left" if raw.get("side") == "left" else "right"
    try:
        top = min(0.9, max(0.1, float(raw.get("topFrac", 0.62))))
    except (TypeError, ValueError):
        top = 0.62
    return {"items": items, "side": side, "topFrac": top}


def save(actor, payload) -> None:
    if not isinstance(payload, dict):
        return
    items = []
    for it in (payload.get("items") or [])[:_MAX_ITEMS]:
        if not isinstance(it, dict):
            continue
        text = str(it.get("text", ""))[:_MAX_TEXT].strip()
        if not text:
            continue
        try:
            items.append({"id": int(it.get("id", 0)), "text": text, "done": bool(it.get("done"))})
        except (TypeError, ValueError):
            continue
    side = "left" if payload.get("side") == "left" else "right"
    try:
        top = min(0.9, max(0.1, float(payload.get("topFrac", 0.62))))
    except (TypeError, ValueError):
        top = 0.62
    app.storage.user[_key(actor)] = {"items": items, "side": side, "topFrac": top}


def render(actor) -> None:
    """在页面里放一个固定定位的挂载点。app.py 调一次；切身份时随 on_identity 重建。"""
    data = load(actor)
    holder = ui.element("div").classes("memo-root").props('id="memo-root"')
    # 初始数据直接挂成 data 属性（_props 会同步成 DOM attribute）。
    # ui.html 里放 <script> 会被 NiceGUI 拒收（ValueError: must not contain script）。
    holder._props["data-memo"] = json.dumps(data, ensure_ascii=False)

    def on_memo(e) -> None:
        args = e.args if isinstance(e.args, dict) else {}
        try:
            save(actor, args)
        except Exception:
            pass  # 硬约束②：便签任何故障不得影响主应用

    def on_convert(e) -> None:
        """便签「转清单」：文本进准备清单的补充项（JS 侧已把条目从便签移除并 persist）。
        重复文本 checklist.add_extra 会拒收，提示语区分两种结果。"""
        args = e.args if isinstance(e.args, dict) else {}
        text = str(args.get("text", "")).strip()
        if not text:
            return
        try:
            moved = checklist.add_extra(actor.name, text)
            kit.notify(
                "已转入答辩准备清单（预演台可查看）" if moved else "准备清单里已经有这条了",
                type="positive",
            )
            state.refresh("rehearsal")   # 预演台的补充项区块跟着亮（钩子失效也不影响主流程）
        except Exception:
            pass  # 硬约束②：转清单失败也不许影响主应用

    holder.on("tb-memo", on_memo, js_handler="(e) => emit(e.detail)")
    holder.on("tb-memo-conv", on_convert, js_handler="(e) => emit(e.detail)")
