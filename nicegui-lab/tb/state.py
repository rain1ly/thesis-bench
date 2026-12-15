"""会话状态 —— 身份、临时结果。

Streamlit 版靠 `st.session_state`（每会话一份，刷新即失）。
NiceGUI 没有这个东西，等价物是：
    app.storage.user   —— 跟随浏览器 cookie，刷新后还在（需要 storage_secret）
    app.storage.tab    —— 跟随标签页

身份放 user：演示时刷新页面不该把身份洗回去，那会被看成 bug。
草稿、题单这类一次性结果放 tab：换个学生就该重来。
"""

from __future__ import annotations

from typing import Any
from uuid import uuid4

from nicegui import app

from core import identity

ROLE_STUDENT = "学生"
ROLE_TEACHER = "老师"


def _user() -> dict:
    return app.storage.user


def roster(role: str) -> list[str]:
    return identity.teacher_names() if role == ROLE_TEACHER else identity.student_names()


def current_actor() -> identity.Actor:
    """当前身份。存储里没有、或那个人已经从库里消失时，落到名单第一个。"""
    role = _user().get("role") or ROLE_STUDENT
    if role not in (ROLE_STUDENT, ROLE_TEACHER):
        role = ROLE_STUDENT
    pool = roster(role)
    name = _user().get("name")
    if name not in pool:
        name = pool[0]
        _user()["name"] = name
    _user()["role"] = role
    return identity.Actor(role=role, name=name)


def set_actor(role: str, name: str) -> identity.Actor:
    _user()["role"] = role
    _user()["name"] = name
    return identity.Actor(role=role, name=name)


# ---------------------------------------------------------------- 临时结果
_TAB: dict[str, dict[str, Any]] = {}


def tab_id() -> str:
    """标签页级 id。拿不到 tab storage 时退化成单槽，行为不变（单人演示）。"""
    try:
        key = app.storage.tab.get("k")
        if not key:
            key = uuid4().hex[:8]
            app.storage.tab["k"] = key
        return key
    except Exception:  # noqa: BLE001 - 没有 storage_secret 时不该让页面崩
        return "default"


def get(key: str, default: Any = None) -> Any:
    return _TAB.setdefault(tab_id(), {}).get(key, default)


def put(key: str, value: Any) -> None:
    _TAB.setdefault(tab_id(), {})[key] = value


def drop(key: str) -> None:
    _TAB.setdefault(tab_id(), {}).pop(key, None)


# ---------------------------------------------------------------- 区块刷新钩子
# refreshable 句柄是 index() 里的局部量，深处的事件处理器（如便签转清单要刷预演台）
# 拿不到。app.py 页面构建时把各区块的 refresh 挂到这里，按客户端连接隔离。
# 注意键不能用 tab_id()：app.storage.tab 在**页面构建阶段**抛异常退化成 "default"，
# 事件处理器里却是真实键 —— 两边对不上钩子就永远查不到。client id 两头都可靠。
_HOOKS: dict[str, dict[str, Any]] = {}


def _conn_key() -> str:
    try:
        from nicegui import context
        return str(context.client.id)
    except Exception:
        return "default"


def set_refresh(name: str, fn: Any) -> None:
    _HOOKS.setdefault(_conn_key(), {})[name] = fn


def refresh(name: str) -> None:
    fn = _HOOKS.get(_conn_key(), {}).get(name)
    if fn:
        try:
            fn()
        except Exception:
            pass  # 钩子失效（页面已重连/区块已删）不许带崩调用方
