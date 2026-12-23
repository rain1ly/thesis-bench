"""站内通知存储 —— 独立的小库 notify.db，与答疑库同目录。

为什么单独一层：
· 实验版原则：不动主程序仓库的 core/。通知不是答疑事实，只是提醒，
  独立成文件，清掉也不伤任何核心数据。
· 老师和学生的收件箱靠 (role, name) 双键隔离 —— 老师的角色收老师的、
  学生收学生的，切身份即切收件箱，天然不串（用户的第一条硬要求）。

写入点只有三处（都在 tb/qa.py）：
  学生提交问题 → 通知对应老师（新待办）
  老师通过并入库 → 通知该学生（答复已入库，可含建议）
  老师退回重问   → 通知该学生

读取点：顶栏铃铛 3 秒轮询未读数 + 面板列表。都是毫秒级查询，
每次调用独立开连接（NiceGUI 的 timer/事件不在同一线程，共享连接反而危险）。
"""

from __future__ import annotations

import sqlite3
from pathlib import Path

# app.py 会按 TB_DATA 环境变量覆盖这个路径（与 qa_store 同一规矩）
DB_PATH = Path(__file__).resolve().parent.parent.parent / "data" / "notify.db"

_SCHEMA = """
CREATE TABLE IF NOT EXISTS notifications(
  id         INTEGER PRIMARY KEY AUTOINCREMENT,
  role       TEXT NOT NULL,
  name       TEXT NOT NULL,
  kind       TEXT NOT NULL,
  title      TEXT NOT NULL,
  body       TEXT DEFAULT '',
  target_sec TEXT DEFAULT '',
  target_id  INTEGER,
  created_at TEXT DEFAULT (datetime('now', 'localtime')),
  read       INTEGER DEFAULT 0
);
CREATE INDEX IF NOT EXISTS idx_notify_to ON notifications(role, name, read);
"""


def _conn() -> sqlite3.Connection:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.executescript(_SCHEMA)
    return conn


def add(role: str, name: str, kind: str, title: str,
        body: str = "", target_sec: str = "", target_id: int | None = None) -> None:
    with _conn() as conn:
        conn.execute(
            "INSERT INTO notifications(role, name, kind, title, body, target_sec, target_id)"
            " VALUES(?,?,?,?,?,?,?)",
            (role, name, kind, title, body[:200], target_sec, target_id),
        )


def unread(role: str, name: str) -> int:
    with _conn() as conn:
        return conn.execute(
            "SELECT COUNT(*) FROM notifications WHERE role=? AND name=? AND read=0",
            (role, name),
        ).fetchone()[0]


def list_for(role: str, name: str, limit: int = 30) -> list[sqlite3.Row]:
    with _conn() as conn:
        return conn.execute(
            "SELECT * FROM notifications WHERE role=? AND name=?"
            " ORDER BY id DESC LIMIT ?",
            (role, name, limit),
        ).fetchall()


def mark_read(notify_id: int) -> None:
    with _conn() as conn:
        conn.execute("UPDATE notifications SET read=1 WHERE id=?", (notify_id,))


def delete(notify_id: int) -> None:
    """SwipeRow 滑到底删除一条通知。"""
    with _conn() as conn:
        conn.execute("DELETE FROM notifications WHERE id=?", (notify_id,))


def mark_all_read(role: str, name: str) -> None:
    with _conn() as conn:
        conn.execute("UPDATE notifications SET read=1 WHERE role=? AND name=?", (role, name))


def clear_all() -> None:
    """清空示例数据时一并清通知，红点不残留。"""
    with _conn() as conn:
        conn.execute("DELETE FROM notifications")
