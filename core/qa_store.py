"""答疑记录存储 —— 单文件 SQLite，零外部依赖。

为什么值得单独一层：
1. 答疑要长期沉淀，需要按学生、阶段、状态检索；
2. 导师审核要改状态，需要事务保证不出现「半改」；
3. SQLite 是文件级数据库，评委 clone 下来直接能跑，不用装服务。

表结构刻意保持扁平：这一阶段一个学生名就是字符串，不做用户体系。
等真的要多角色登录了再拆表——现在拆就是给自己挖坑。
"""
from __future__ import annotations

import json
import re
import sqlite3
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

DB_PATH = Path(__file__).resolve().parent.parent / "data" / "qa.db"

STAGES = ("开题", "中期", "定稿")
STATUSES = ("待审核", "已通过", "已退回")

CATEGORIES = ("论文写作", "数据分析", "代码实现", "系统使用", "格式规范", "其他")
VISIBILITIES = ("公开", "隐私")

SCHEMA = """
CREATE TABLE IF NOT EXISTS qa (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    student       TEXT NOT NULL,
    stage         TEXT NOT NULL DEFAULT '开题',
    question      TEXT NOT NULL,
    ai_draft      TEXT NOT NULL DEFAULT '',
    answer        TEXT NOT NULL DEFAULT '',
    status        TEXT NOT NULL DEFAULT '待审核',
    tags          TEXT NOT NULL DEFAULT '',
    reviewer_note TEXT NOT NULL DEFAULT '',
    created_at    TEXT NOT NULL,
    reviewed_at   TEXT NOT NULL DEFAULT '',
    category      TEXT NOT NULL DEFAULT '论文写作',
    visibility    TEXT NOT NULL DEFAULT '公开',
    assigned_to   TEXT NOT NULL DEFAULT '',
    thesis_title  TEXT NOT NULL DEFAULT '',
    source        TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_qa_student ON qa(student);
CREATE INDEX IF NOT EXISTS idx_qa_status  ON qa(status);
CREATE TABLE IF NOT EXISTS students (
    name         TEXT PRIMARY KEY,
    thesis_title TEXT NOT NULL DEFAULT '',
    advisor      TEXT NOT NULL DEFAULT '',
    major        TEXT NOT NULL DEFAULT '',
    created_at   TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS teachers (
    name       TEXT PRIMARY KEY,
    title      TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS meta (
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS reply_templates (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    owner      TEXT NOT NULL DEFAULT '',
    title      TEXT NOT NULL,
    content    TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS faq (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    question   TEXT NOT NULL,
    answer     TEXT NOT NULL,
    category   TEXT NOT NULL DEFAULT '格式规范',
    origin     TEXT NOT NULL DEFAULT '内置',
    created_by TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS office_hours (
    id      INTEGER PRIMARY KEY AUTOINCREMENT,
    owner   TEXT NOT NULL,
    weekday INTEGER NOT NULL,
    start   TEXT NOT NULL,
    end     TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS thesis_versions (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    student       TEXT NOT NULL,
    filename      TEXT NOT NULL DEFAULT '',
    char_count    INTEGER NOT NULL DEFAULT 0,
    section_count INTEGER NOT NULL DEFAULT 0,
    image_count   INTEGER NOT NULL DEFAULT 0,
    table_count   INTEGER NOT NULL DEFAULT 0,
    issue_count   INTEGER NOT NULL DEFAULT 0,
    severe_count  INTEGER NOT NULL DEFAULT 0,
    issues_json   TEXT NOT NULL DEFAULT '[]',
    created_at    TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS format_rules (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    owner      TEXT NOT NULL DEFAULT '',
    school     TEXT NOT NULL DEFAULT '',
    name       TEXT NOT NULL DEFAULT '',
    rules_json TEXT NOT NULL DEFAULT '{}',
    source     TEXT NOT NULL DEFAULT '',
    is_active  INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL DEFAULT ''
);
"""

# 老库补列：加用户体系之前建的 qa 表没有这四列，直接 ALTER 会报错，
# 所以先查 PRAGMA 缺哪补哪。迁移必须幂等 —— 应用每次启动都会走到这里。
MIGRATE_COLUMNS = (
    ("category", "TEXT NOT NULL DEFAULT '论文写作'"),
    ("visibility", "TEXT NOT NULL DEFAULT '公开'"),
    ("assigned_to", "TEXT NOT NULL DEFAULT ''"),
    ("thesis_title", "TEXT NOT NULL DEFAULT ''"),
    # source：这条问题是学生真问的，还是从公开社区摘来的示例。
    # 空字符串 = 系统内记录；非空 = 外部来源说明，界面必须显示出来。
    ("source", "TEXT NOT NULL DEFAULT ''"),
    # urgency（#1 批量与标签）：普通 / 紧急 —— 老师排序与筛选的一条轴
    ("urgency", "TEXT NOT NULL DEFAULT '普通'"),
)

# 学生进度看板（#8 论文进度看板）：学生可标记论文阶段并设截止日期。
MIGRATE_STUDENT_COLUMNS = (
    ("progress", "TEXT NOT NULL DEFAULT '未开始'"),
    ("deadline", "TEXT NOT NULL DEFAULT ''"),
    # grade（#1 批量与标签）：学生年级，如 大四 / 研二
    ("grade", "TEXT NOT NULL DEFAULT ''"),
)


def _migrate(conn: sqlite3.Connection) -> None:
    have = {row["name"] for row in conn.execute("PRAGMA table_info(qa)")}
    for name, ddl in MIGRATE_COLUMNS:
        if name not in have:
            conn.execute(f"ALTER TABLE qa ADD COLUMN {name} {ddl}")
    have_s = {row["name"] for row in conn.execute("PRAGMA table_info(students)")}
    for name, ddl in MIGRATE_STUDENT_COLUMNS:
        if name not in have_s:
            conn.execute(f"ALTER TABLE students ADD COLUMN {name} {ddl}")
    _seed_builtin_templates(conn)
    _seed_builtin_faq(conn)
    _seed_office_hours(conn)
    _seed_format_rules(conn)


# 内置常见问题知识库（FAQ）：高频格式/写作问题，学生先自助查询。
# 按 question 幂等播种 —— 每次启动都跑，已存在就跳过。
BUILTIN_FAQ: tuple[tuple[str, str, str], ...] = (
    (
        "参考文献著录格式怎么排？",
        "按 GB/T 7714—2015 著录：[1] 作者. 题名[J]. 刊名, 年, 卷(期): 起止页码（期刊）；"
        "[2] 作者. 书名[M]. 出版地: 出版社, 年: 页码（专著）；[3] 作者. 题名[D]. 城市: 学校, 年（学位论文）。"
        "正文按出现顺序编号引用，与文末列表一一对应。",
        "格式规范",
    ),
    (
        "图表编号和题注有什么规范？",
        "图题放在图下方、表题放在表上方，按「图 1」「表 1」全文连续编号；"
        "正文必须先引用后出现（如「如图 1 所示」），不得出现未被引用的图表，也不要先给图再在文字里补引用。",
        "格式规范",
    ),
    (
        "摘要要写什么、写多长？",
        "摘要 300–500 字，按「目的—方法—结果—结论」四步写；不引用文献、不出现图表编号、"
        "不写「本文认为」这类主观措辞。关键词 3–5 个，用分号隔开。",
        "论文写作",
    ),
    (
        "目录页码和正文对不上怎么办？",
        "先插分节符把封面、摘要、目录、正文分节，再对目录用「更新域」重新生成页码，不要手工敲目录页码。"
        "正文从第 1 页重新编号即可。",
        "格式规范",
    ),
    (
        "正文字号、行距和页边距一般怎么设？",
        "以学院模板为准；无模板时常用：正文小四宋体/1.5 倍行距，页边距上下 2.54cm、左右 3.17cm（Word 默认），"
        "章节标题黑体加粗。交稿前对照学校模板逐项核一遍。",
        "格式规范",
    ),
    (
        "口语化表述怎么改？",
        "把「我觉得」「很多人认为」改成客观陈述并给出依据或引用；用数据/文献替代「很多」「可能」这类模糊词；"
        "结论逐条对应前文分析，不引入新论据。",
        "论文写作",
    ),
    (
        "数据来源和样本量要怎么交代？",
        "写清数据来源、采集时间、采集方式与样本量，说明筛选口径（哪些字段剔除、为什么）；"
        "问卷 200 份有效、访谈 8 人这类数字要能在附录里对上。",
        "数据分析",
    ),
)


def _seed_builtin_faq(conn: sqlite3.Connection) -> None:
    for question, answer, category in BUILTIN_FAQ:
        conn.execute(
            "INSERT INTO faq (question, answer, category, origin, created_by, created_at)"
            " SELECT ?, ?, ?, '内置', '', ?"
            " WHERE NOT EXISTS (SELECT 1 FROM faq WHERE origin = '内置' AND question = ?)",
            (question, answer, category, _now(), question),
        )


# 内置快捷回复模板：owner 为空字符串 = 所有老师可见的公共模板。
# 按 title 幂等播种 —— 每次启动都跑，已存在就跳过。
BUILTIN_TEMPLATES: tuple[tuple[str, str], ...] = (
    (
        "参考文献著录格式（GB/T 7714）",
        "参考文献请按 GB/T 7714—2015 格式著录：期刊 [1] 作者. 题名[J]. 刊名, 年, 卷(期): 起止页码；"
        "专著 [2] 作者. 书名[M]. 版本. 出版地: 出版社, 年: 起止页码。"
        "正文按出现顺序编号引用，与文末列表一一对应。",
    ),
    (
        "图表编号与引用规范",
        "图题置于图下方、表题置于表上方，按「图 1」「表 1」全文连续编号；"
        "正文必须先引用后出现（如「如图 1 所示」），不得出现未被引用的图表。",
    ),
    (
        "语言学术化表述",
        "正文避免口语化表述（如「我觉得」「很多人认为」），改为客观陈述并给出依据或引用；"
        "结论段逐条对应前文的分析，不引入新论据。",
    ),
    (
        "数据来源与口径说明",
        "请补充数据的来源、采集时间与筛选口径；与结论无关的字段要说明剔除理由，"
        "避免答辩时被追问数据边界。",
    ),
)


def _seed_builtin_templates(conn: sqlite3.Connection) -> None:
    for title, content in BUILTIN_TEMPLATES:
        conn.execute(
            "INSERT INTO reply_templates (owner, title, content, created_at)"
            " SELECT '', ?, ?, ?"
            " WHERE NOT EXISTS (SELECT 1 FROM reply_templates WHERE owner = '' AND title = ?)",
            (title, content, _now(), title),
        )


@dataclass
class QARecord:
    id: int
    student: str
    stage: str
    question: str
    ai_draft: str
    answer: str
    status: str
    tags: str
    reviewer_note: str
    created_at: str
    reviewed_at: str
    category: str = "论文写作"
    visibility: str = "公开"
    assigned_to: str = ""
    thesis_title: str = ""
    source: str = ""
    urgency: str = "普通"

    @property
    def final_answer(self) -> str:
        """导师修订过就用导师的，否则用 AI 草稿。"""
        return self.answer or self.ai_draft

    @property
    def answered(self) -> bool:
        return self.status == "已通过" and bool(self.final_answer)

    @property
    def is_private(self) -> bool:
        return self.visibility == "隐私"

    @property
    def audience(self) -> str:
        """给界面看的一句话：这条问题归谁管。"""
        if self.assigned_to:
            return f"指定 {self.assigned_to}"
        return "公开池（任何老师可接）"

    @property
    def is_external(self) -> bool:
        """问题来自公开社区摘录，而不是这个学生本人提的。

        这类记录必须在界面上标出来 —— 挂名演示可以，冒充真提问不行。
        """
        return bool(self.source)


def _now() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M")


@contextmanager
def session(db_path: str | Path | None = None):
    """统一处理建表、提交、关闭，避免每处都写 try/finally。"""
    path = Path(db_path or DB_PATH)
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    try:
        conn.executescript(SCHEMA)
        _migrate(conn)
        yield conn
        conn.commit()
    finally:
        conn.close()


def add_question(
    student: str,
    question: str,
    stage: str = "开题",
    ai_draft: str = "",
    tags: str = "",
    category: str = "论文写作",
    visibility: str = "公开",
    assigned_to: str = "",
    thesis_title: str = "",
    source: str = "",
    db_path: str | Path | None = None,
) -> int:
    if visibility not in VISIBILITIES:
        raise ValueError(f"未知可见性：{visibility}")
    if category not in CATEGORIES:
        raise ValueError(f"未知分类：{category}")
    with session(db_path) as conn:
        cur = conn.execute(
            "INSERT INTO qa (student, stage, question, ai_draft, tags, category,"
            " visibility, assigned_to, thesis_title, source, created_at)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                student.strip(),
                stage,
                question.strip(),
                ai_draft,
                tags,
                category,
                visibility,
                assigned_to.strip(),
                thesis_title.strip(),
                source.strip(),
                _now(),
            ),
        )
        return int(cur.lastrowid)


def review(
    record_id: int,
    status: str,
    answer: str = "",
    note: str = "",
    db_path: str | Path | None = None,
) -> None:
    if status not in STATUSES:
        raise ValueError(f"未知状态：{status}")
    with session(db_path) as conn:
        conn.execute(
            "UPDATE qa SET status = ?, answer = ?, reviewer_note = ?, reviewed_at = ? WHERE id = ?",
            (status, answer, note, _now(), record_id),
        )


def list_records(
    student: str | None = None,
    status: str | None = None,
    keyword: str | None = None,
    category: str | None = None,
    visibility: str | None = None,
    assigned_to: str | None = None,
    db_path: str | Path | None = None,
) -> list[QARecord]:
    sql = "SELECT * FROM qa WHERE 1=1"
    args: list[object] = []
    if student:
        sql += " AND student = ?"
        args.append(student)
    if status:
        sql += " AND status = ?"
        args.append(status)
    if category:
        sql += " AND category = ?"
        args.append(category)
    if visibility:
        sql += " AND visibility = ?"
        args.append(visibility)
    if assigned_to:
        sql += " AND assigned_to = ?"
        args.append(assigned_to)
    if keyword:
        sql += " AND (question LIKE ? OR answer LIKE ? OR ai_draft LIKE ? OR tags LIKE ?)"
        args.extend([f"%{keyword}%"] * 4)
    sql += " ORDER BY id DESC"
    with session(db_path) as conn:
        rows = conn.execute(sql, args).fetchall()
    return [QARecord(**dict(r)) for r in rows]


def students(db_path: str | Path | None = None) -> list[str]:
    with session(db_path) as conn:
        rows = conn.execute("SELECT DISTINCT student FROM qa ORDER BY student").fetchall()
    return [r["student"] for r in rows]


def stats(db_path: str | Path | None = None) -> dict:
    with session(db_path) as conn:
        total = conn.execute("SELECT COUNT(*) AS c FROM qa").fetchone()["c"]
        rows = conn.execute("SELECT status, COUNT(*) AS c FROM qa GROUP BY status").fetchall()
        n_students = conn.execute("SELECT COUNT(DISTINCT student) AS c FROM qa").fetchone()["c"]
    by_status = {r["status"]: r["c"] for r in rows}
    return {
        "total": total,
        "students": n_students,
        "待审核": by_status.get("待审核", 0),
        "已通过": by_status.get("已通过", 0),
        "已退回": by_status.get("已退回", 0),
    }


# ---------------------------------------------------------------- 学生与教师档案
def upsert_student(
    name: str,
    thesis_title: str = "",
    advisor: str = "",
    major: str = "",
    db_path: str | Path | None = None,
) -> None:
    """学生档案。论文题目和指导老师是导师反馈里第一条要补的东西。

    没有它，「老师那边看不到论文题目」；也没有它，预演台在学生
    只问过一句格式问题时无题可出。
    """
    with session(db_path) as conn:
        conn.execute(
            "INSERT INTO students (name, thesis_title, advisor, major, created_at)"
            " VALUES (?, ?, ?, ?, ?)"
            " ON CONFLICT(name) DO UPDATE SET thesis_title = excluded.thesis_title,"
            " advisor = excluded.advisor, major = excluded.major",
            (name.strip(), thesis_title.strip(), advisor.strip(), major.strip(), _now()),
        )


def get_student(name: str, db_path: str | Path | None = None) -> dict:
    with session(db_path) as conn:
        row = conn.execute("SELECT * FROM students WHERE name = ?", (name,)).fetchone()
    return dict(row) if row else {}


def all_students(db_path: str | Path | None = None) -> list[dict]:
    """学生档案，按指导老师、姓名排。没建档的学生不在这个列表里 —— 用 names() 兜底。"""
    with session(db_path) as conn:
        rows = conn.execute("SELECT * FROM students ORDER BY advisor, name").fetchall()
    return [dict(r) for r in rows]


def thesis_of(name: str, db_path: str | Path | None = None) -> str:
    return get_student(name, db_path).get("thesis_title", "")


def upsert_teacher(name: str, title: str = "", db_path: str | Path | None = None) -> None:
    with session(db_path) as conn:
        conn.execute(
            "INSERT INTO teachers (name, title, created_at) VALUES (?, ?, ?)"
            " ON CONFLICT(name) DO UPDATE SET title = excluded.title",
            (name.strip(), title.strip(), _now()),
        )


def all_teachers(db_path: str | Path | None = None) -> list[dict]:
    with session(db_path) as conn:
        rows = conn.execute("SELECT * FROM teachers ORDER BY name").fetchall()
    return [dict(r) for r in rows]


def teacher_names(db_path: str | Path | None = None) -> list[str]:
    return [t["name"] for t in all_teachers(db_path)]


def student_names(db_path: str | Path | None = None) -> list[str]:
    """档案里有的 + 只在答疑记录里出现过的，合并去重。

    先有记录后建档是常态（学生先提问，档案后补），
    只读 students 表会漏人。
    """
    seen: list[str] = []
    for row in all_students(db_path):
        seen.append(row["name"])
    for name in students(db_path):
        if name not in seen:
            seen.append(name)
    return seen


# ---------------------------------------------------------------- 元信息与清空
def set_meta(key: str, value: str, db_path: str | Path | None = None) -> None:
    """键值表，只存「这份库是什么」这类事实，不当业务数据用。

    目前只有一个键：demo=1，表示库里是示例数据而不是真实学生记录。
    分不清真假数据，演示时就没法诚实地标注来源。
    """
    with session(db_path) as conn:
        conn.execute(
            "INSERT INTO meta (key, value) VALUES (?, ?)"
            " ON CONFLICT(key) DO UPDATE SET value = excluded.value",
            (key, value),
        )


def get_meta(key: str, default: str = "", db_path: str | Path | None = None) -> str:
    with session(db_path) as conn:
        row = conn.execute("SELECT value FROM meta WHERE key = ?", (key,)).fetchone()
    return row["value"] if row else default


def clear_all(db_path: str | Path | None = None) -> int:
    """删空答疑表，返回删除条数。

    这里不加保护条件 —— 判断「能不能删」是业务层的事（见 core.bootstrap），
    存储层只负责把事做干净，别在这里藏规则。
    """
    with session(db_path) as conn:
        n = conn.execute("SELECT COUNT(*) AS c FROM qa").fetchone()["c"]
        conn.execute("DELETE FROM qa")
        conn.execute("DELETE FROM meta")
        return int(n)


# ---------------------------------------------------------------- 重复问题检测
def _bigrams(text: str) -> set[str]:
    t = re.sub(r"[^\u4e00-\u9fa5A-Za-z0-9]", "", text or "")
    return {t[i : i + 2] for i in range(len(t) - 1)}


def find_similar(
    question: str,
    records: list[QARecord],
    threshold: float = 0.3,
    limit: int = 3,
) -> list[tuple[float, QARecord]]:
    """找出历史上问过的近似问题。

    用字符 bigram 的**重叠系数**（交集 / 较短集合大小），不用 Jaccard：
    学生追问时往往只说半句「那数据量不够怎么办」，
    长度差一大截，Jaccard 会被稀释到很低，重叠系数还能认出来。

    这个检测不需要模型 —— 导师最想要的第一件事就是
    「这个问题我答过」，而判断"答过没"本来就该是确定性的。
    """
    target = _bigrams(question)
    if not target:
        return []

    hits: list[tuple[float, QARecord]] = []
    for r in records:
        other = _bigrams(r.question)
        if not other:
            continue
        score = len(target & other) / min(len(target), len(other))
        if score >= threshold:
            hits.append((score, r))

    hits.sort(key=lambda x: -x[0])
    return hits[:limit]


# ---------------------------------------------------------------- 快捷回复模板
def add_template(
    owner: str,
    title: str,
    content: str,
    db_path: str | Path | None = None,
) -> int:
    """保存老师自己的快捷回复模板。内置模板（owner=''）不可被这个函数创建。"""
    title = title.strip()
    content = content.strip()
    if not title:
        raise ValueError("模板标题不能为空")
    if not content:
        raise ValueError("模板内容不能为空")
    with session(db_path) as conn:
        cur = conn.execute(
            "INSERT INTO reply_templates (owner, title, content, created_at) VALUES (?, ?, ?, ?)",
            (owner.strip(), title, content, _now()),
        )
        return int(cur.lastrowid)


def list_templates(owner: str = "", db_path: str | Path | None = None) -> list[dict]:
    """某位老师可用的全部模板 = 内置公共模板（owner=''）+ 本人私有的，内置在前。"""
    with session(db_path) as conn:
        rows = conn.execute(
            "SELECT id, owner, title, content FROM reply_templates"
            " WHERE owner = '' OR owner = ?"
            " ORDER BY CASE WHEN owner = '' THEN 0 ELSE 1 END, id",
            (owner,),
        ).fetchall()
    return [dict(r) for r in rows]


def get_template(template_id: int, db_path: str | Path | None = None) -> dict | None:
    with session(db_path) as conn:
        row = conn.execute(
            "SELECT id, owner, title, content FROM reply_templates WHERE id = ?",
            (template_id,),
        ).fetchone()
    return dict(row) if row else None


def delete_template(template_id: int, owner: str, db_path: str | Path | None = None) -> bool:
    """删除模板。只能删自己的；内置公共模板（owner=''）谁都不能删。"""
    with session(db_path) as conn:
        cur = conn.execute(
            "DELETE FROM reply_templates WHERE id = ? AND owner = ? AND owner != ''",
            (template_id, owner),
        )
        return cur.rowcount > 0


# ---------------------------------------------------------------- 常见问题知识库（FAQ）
def add_faq(
    question: str,
    answer: str,
    category: str = "格式规范",
    origin: str = "沉淀",
    created_by: str = "",
    db_path: str | Path | None = None,
) -> int:
    question = question.strip()
    answer = answer.strip()
    if not question:
        raise ValueError("FAQ 问题不能为空")
    if not answer:
        raise ValueError("FAQ 答案不能为空")
    with session(db_path) as conn:
        cur = conn.execute(
            "INSERT INTO faq (question, answer, category, origin, created_by, created_at)"
            " VALUES (?, ?, ?, ?, ?, ?)",
            (question, answer, category, origin, created_by.strip(), _now()),
        )
        return int(cur.lastrowid)


def list_faq(category: str | None = None, db_path: str | Path | None = None) -> list[dict]:
    sql = "SELECT * FROM faq"
    args: list[object] = []
    if category:
        sql += " WHERE category = ?"
        args.append(category)
    sql += " ORDER BY id"
    with session(db_path) as conn:
        rows = conn.execute(sql, args).fetchall()
    return [dict(r) for r in rows]


def search_faq(
    query: str,
    limit: int = 3,
    min_score: float = 0.2,
    db_path: str | Path | None = None,
) -> list[tuple[float, dict]]:
    """FAQ 搜索：字符 bigram 重叠系数，和查重同一把尺子（不需要模型）。

    query 短但 FAQ 问题长时没有偏置——重叠系数除以较短集合，
    学生打「参考文献格式」也能命中「参考文献著录格式怎么排？」。
    """
    target = _bigrams(query)
    if not target:
        return []
    hits: list[tuple[float, dict]] = []
    for row in list_faq(db_path=db_path):
        other = _bigrams(row["question"])
        if not other:
            continue
        score = len(target & other) / min(len(target), len(other))
        if score >= min_score:
            hits.append((score, row))
    hits.sort(key=lambda x: -x[0])
    return hits[:limit]


# ---------------------------------------------------------------- 论文进度看板
PROGRESS_STAGES = ("未开始", "初稿", "修改中", "待定稿")


def set_progress(
    student: str,
    status: str,
    deadline: str = "",
    db_path: str | Path | None = None,
) -> None:
    """学生标记论文阶段 + 设截止日期（YYYY-MM-DD，空串 = 未设置）。

    学生档案行不存在时（先动进度后建档）也自动补一行，
    不要求先 upsert_student —— 但不会动已有档案里的题目/导师字段。
    """
    if status not in PROGRESS_STAGES:
        raise ValueError(f"未知阶段：{status}")
    deadline = (deadline or "").strip()
    if deadline:
        from datetime import date

        try:
            date.fromisoformat(deadline)
        except ValueError as exc:
            raise ValueError(f"截止日期须为 YYYY-MM-DD：{deadline}") from exc
    with session(db_path) as conn:
        cur = conn.execute(
            "UPDATE students SET progress = ?, deadline = ? WHERE name = ?",
            (status, deadline, student.strip()),
        )
        if cur.rowcount == 0:
            conn.execute(
                "INSERT INTO students (name, progress, deadline, created_at) VALUES (?, ?, ?, ?)",
                (student.strip(), status, deadline, _now()),
            )


def get_progress(student: str, db_path: str | Path | None = None) -> dict:
    info = get_student(student, db_path)
    return {
        "progress": info.get("progress") or "未开始",
        "deadline": info.get("deadline") or "",
    }


def progress_alert(deadline: str, today: str | None = None) -> dict:
    """截止日期倒计时（纯函数，不碰库）：tone = ok / warn(≤7 天) / bad(逾期或今天) / none。

    today 可传入 YYYY-MM-DD 便于测试；不传取系统今天。
    """
    if not deadline:
        return {"tone": "none", "days": None, "text": "还没有设截止日期"}
    from datetime import date

    base = date.fromisoformat(today) if today else date.today()
    days = (date.fromisoformat(deadline) - base).days
    if days < 0:
        return {"tone": "bad", "days": days, "text": f"已逾期 {-days} 天"}
    if days == 0:
        return {"tone": "bad", "days": 0, "text": "今天截止"}
    if days <= 7:
        return {"tone": "warn", "days": days, "text": f"距截止还有 {days} 天（一周内）"}
    return {"tone": "ok", "days": days, "text": f"距截止还有 {days} 天"}


# ---------------------------------------------------------------- 答疑统计（#4）
def weekly_stats(records: list[QARecord], today: str | None = None) -> dict:
    """本周（周一起）答疑数量 + 常见问题分类分布。纯函数，便于测试。

    week_asked：本周新提问数；week_answered：本周内被「已通过」的条数（按 reviewed_at）；
    categories：全部答疑按问题分类的条数；week_categories：其中本周新增的按分类计数。
    """
    from datetime import date, timedelta

    base = date.fromisoformat(today) if today else date.today()
    monday = (base - timedelta(days=base.weekday())).isoformat()
    week_asked = 0
    week_answered = 0
    cats: dict[str, int] = {}
    week_cats: dict[str, int] = {}
    for r in records:
        cats[r.category] = cats.get(r.category, 0) + 1
        if (r.created_at or "")[:10] >= monday:
            week_asked += 1
            week_cats[r.category] = week_cats.get(r.category, 0) + 1
        if r.status == "已通过" and (r.reviewed_at or "")[:10] >= monday:
            week_answered += 1
    return {
        "monday": monday,
        "week_asked": week_asked,
        "week_answered": week_answered,
        "categories": cats,
        "week_categories": week_cats,
    }


# ---------------------------------------------------------------- 标签 / 紧急程度 / 批量回复（#1）
URGENCIES = ("普通", "紧急")


def set_tags(record_id: int, tags: str, db_path: str | Path | None = None) -> str:
    """老师给一条答疑打标签：逗号分隔，去空去重后存「a,b」格式。返回规范化后的值。"""
    parts = [t.strip() for t in (tags or "").replace("，", ",").split(",")]
    clean: list[str] = []
    for t in parts:
        if t and t not in clean:
            clean.append(t)
    value = ",".join(clean)
    with session(db_path) as conn:
        conn.execute("UPDATE qa SET tags = ? WHERE id = ?", (value, record_id))
    return value


def set_urgency(record_id: int, urgency: str, db_path: str | Path | None = None) -> None:
    if urgency not in URGENCIES:
        raise ValueError(f"未知紧急程度：{urgency}")
    with session(db_path) as conn:
        conn.execute("UPDATE qa SET urgency = ? WHERE id = ?", (urgency, record_id))


def batch_review(
    record_ids: list[int],
    answer: str,
    note: str = "",
    db_path: str | Path | None = None,
) -> int:
    """批量通过多条相似问题（共用一段答复）。语义上等价于逐条 review(..., '已通过')。

    空 ids / 空答复都拒绝 —— 批量是效率工具，不是放宽口径的借口。
    """
    body = (answer or "").strip()
    if not body:
        raise ValueError("批量答复不能为空")
    ids = sorted({int(i) for i in record_ids})
    if not ids:
        raise ValueError("没有选中任何问题")
    with session(db_path) as conn:
        for rid in ids:
            conn.execute(
                "UPDATE qa SET status = '已通过', answer = ?, reviewer_note = ?, reviewed_at = ? WHERE id = ?",
                (body, note, _now(), rid),
            )
    return len(ids)


def set_grade(name: str, grade: str, db_path: str | Path | None = None) -> None:
    """学生年级（大四 / 研二…）。学生档案行不存在时自动补行。"""
    with session(db_path) as conn:
        cur = conn.execute(
            "UPDATE students SET grade = ? WHERE name = ?", (grade.strip(), name.strip())
        )
        if cur.rowcount == 0:
            conn.execute(
                "INSERT INTO students (name, grade, created_at) VALUES (?, ?, ?)",
                (name.strip(), grade.strip(), _now()),
            )


# ---------------------------------------------------------------- 在线时段 / 排队（#6）
# 解的问题：老师上线时间不固定，学生留言容易石沉大海。
# 老师按「每周几 + 时段」登记在线窗口，学生提问前一眼看到；仍可离线留言，
# 留言按提交时间排队，学生能看到自己排第几。
WEEKDAYS = ("周一", "周二", "周三", "周四", "周五", "周六", "周日")

# 演示种子：只在新库播一次（meta 标记），不影响老师自己删改后的状态。
_SEED_OFFICE_HOURS = (
    ("张老师", ((1, "19:00", "21:00"), (3, "14:00", "16:00"))),
    ("刘老师", ((2, "19:00", "21:00"),)),
)


def _hhmm_to_min(value: str) -> int:
    m = re.fullmatch(r"([01]?\d|2[0-3]):([0-5]\d)", (value or "").strip())
    if not m:
        raise ValueError(f"时间须为 HH:MM（如 19:00）：{value}")
    return int(m.group(1)) * 60 + int(m.group(2))


def _min_to_hhmm(minutes: int) -> str:
    return f"{minutes // 60:02d}:{minutes % 60:02d}"


def add_office_hour(
    owner: str,
    weekday: int,
    start: str,
    end: str,
    db_path: str | Path | None = None,
) -> int:
    """老师登记一段每周在线窗口。weekday 0=周一 … 6=周日；start/end 为 HH:MM。"""
    name = (owner or "").strip()
    if not name:
        raise ValueError("老师姓名不能为空")
    if weekday not in range(7):
        raise ValueError("星期必须是 0（周一）到 6（周日）")
    s = _hhmm_to_min(start)
    e = _hhmm_to_min(end)
    if e <= s:
        raise ValueError("结束时间必须晚于开始时间")
    ss, ee = _min_to_hhmm(s), _min_to_hhmm(e)
    with session(db_path) as conn:
        dup = conn.execute(
            "SELECT 1 FROM office_hours WHERE owner = ? AND weekday = ? AND start = ? AND end = ?",
            (name, weekday, ss, ee),
        ).fetchone()
        if dup:
            raise ValueError(f"{WEEKDAYS[weekday]} {ss}–{ee} 的时段已经存在")
        cur = conn.execute(
            "INSERT INTO office_hours (owner, weekday, start, end) VALUES (?, ?, ?, ?)",
            (name, weekday, ss, ee),
        )
        return int(cur.lastrowid)


def list_office_hours(owner: str = "", db_path: str | Path | None = None) -> list[dict]:
    sql = "SELECT id, owner, weekday, start, end FROM office_hours"
    args: list[object] = []
    if owner:
        sql += " WHERE owner = ?"
        args.append(owner.strip())
    sql += " ORDER BY weekday, start, id"
    with session(db_path) as conn:
        rows = conn.execute(sql, args).fetchall()
    return [dict(r) for r in rows]


def delete_office_hour(hour_id: int, owner: str, db_path: str | Path | None = None) -> bool:
    """只能删自己的时段。"""
    with session(db_path) as conn:
        cur = conn.execute(
            "DELETE FROM office_hours WHERE id = ? AND owner = ?",
            (hour_id, (owner or "").strip()),
        )
        return cur.rowcount > 0


def _seed_office_hours(conn: sqlite3.Connection) -> None:
    flag = conn.execute("SELECT 1 FROM meta WHERE key = 'office_hours_seeded'").fetchone()
    if flag:
        return
    count = conn.execute("SELECT COUNT(*) AS c FROM office_hours").fetchone()["c"]
    if count == 0:
        for owner, slots in _SEED_OFFICE_HOURS:
            for wk, s, e in slots:
                conn.execute(
                    "INSERT INTO office_hours (owner, weekday, start, end) VALUES (?, ?, ?, ?)",
                    (owner, wk, s, e),
                )
    conn.execute("INSERT OR REPLACE INTO meta (key, value) VALUES ('office_hours_seeded', '1')")


def office_status(
    owner: str, now: datetime | None = None, db_path: str | Path | None = None
) -> dict:
    """某位老师此刻在不在线 + 下一个时段（纯计算，不写库；now 可传便于测试）。

    返回 {online, current(在线时段或 None), next(『周二 19:00』或 ''), slots(本周全部时段)}。
    """
    slots = list_office_hours(owner, db_path=db_path)
    now = now or datetime.now()
    wd = now.weekday()
    cur_min = now.hour * 60 + now.minute
    current = None
    for h in slots:
        if h["weekday"] == wd and _hhmm_to_min(h["start"]) <= cur_min < _hhmm_to_min(h["end"]):
            current = h
            break
    nxt = ""
    for offset in range(8):
        day = (wd + offset) % 7
        cands = [
            h for h in slots
            if h["weekday"] == day
            and (offset > 0 or _hhmm_to_min(h["start"]) > cur_min)
        ]
        if cands:
            pick = min(cands, key=lambda h: _hhmm_to_min(h["start"]))
            label = "今天" if offset == 0 else ("明天" if offset == 1 else WEEKDAYS[day])
            nxt = f"{label} {pick['start']}"
            break
    return {"online": current is not None, "current": current, "next": nxt, "slots": slots}


def queue_position(record_id: int, db_path: str | Path | None = None) -> dict:
    """一条待审核问题在所属队列里的位置（#6 排队）。

    队列口径与 identity.inbox 的分组一致：指派给某老师的问题排「该老师的队列」，
    未指派公开问题排「公开池」。按提交时间（同时间按 id）先到先得。
    返回 {waiting, ahead, total}；已答复（非待审核）waiting=False。
    """
    with session(db_path) as conn:
        row = conn.execute(
            "SELECT id, status, assigned_to FROM qa WHERE id = ?", (record_id,)
        ).fetchone()
        if not row:
            return {"waiting": False, "ahead": 0, "total": 0}
        if row["status"] != "待审核":
            return {"waiting": False, "ahead": 0, "total": 0}
        if row["assigned_to"]:
            peers = conn.execute(
                "SELECT id FROM qa WHERE status = '待审核' AND assigned_to = ?"
                " ORDER BY created_at, id",
                (row["assigned_to"],),
            ).fetchall()
        else:
            peers = conn.execute(
                "SELECT id FROM qa WHERE status = '待审核' AND assigned_to = ''"
                " AND visibility = '公开' ORDER BY created_at, id"
            ).fetchall()
    ids = [p["id"] for p in peers]
    if record_id not in ids:
        return {"waiting": False, "ahead": 0, "total": 0}
    return {"waiting": True, "ahead": ids.index(record_id), "total": len(ids)}


# ---------------------------------------------------------------- 论文版本管理（#5）
# 学生反复上传修改稿：每次上传留一版快照（问题清单 + 文档画像数值），
# 与上一版对比得出「本次解决了哪些问题、新引入了哪些问题」，形成修改轨迹。
# 关键是按「问题指纹」比对，而不是按条数 —— 总条数不变也可能是换了一批问题。
def _issue_to_dict(issue) -> dict:
    """兼容 Issue 数据类与已经序列化过的 dict。"""
    if isinstance(issue, dict):
        return {
            "category": str(issue.get("category", "")),
            "severity": str(issue.get("severity", "")),
            "location": str(issue.get("location", "")),
            "message": str(issue.get("message", "")),
            "evidence": str(issue.get("evidence", "")),
        }
    return {
        "category": str(getattr(issue, "category", "")),
        "severity": str(getattr(issue, "severity", "")),
        "location": str(getattr(issue, "location", "")),
        "message": str(getattr(issue, "message", "")),
        "evidence": str(getattr(issue, "evidence", "")),
    }


def issue_fingerprint(issue) -> str:
    """问题指纹：类别 + 位置 + 题面。同一类同一处同一句话算「同一条问题」。"""
    d = _issue_to_dict(issue)
    return f"{d['category']}|{d['location']}|{d['message']}"


def diff_issues(old_issues: list, new_issues: list) -> dict:
    """两版问题清单的差异（纯函数）。

    resolved   旧版有、新版没有 → 这次改好了
    introduced 旧版没有、新版有 → 这次新引入（或改出了新问题）
    unchanged  两版都有       → 还没处理
    返回 {"resolved": [...], "introduced": [...], "unchanged": [...]}，元素为 issue dict。
    """
    old = [_issue_to_dict(i) for i in old_issues]
    new = [_issue_to_dict(i) for i in new_issues]
    old_map = {issue_fingerprint(i): i for i in old}
    new_map = {issue_fingerprint(i): i for i in new}
    return {
        "resolved": [i for fp, i in old_map.items() if fp not in new_map],
        "introduced": [i for fp, i in new_map.items() if fp not in old_map],
        "unchanged": [i for fp, i in new_map.items() if fp in old_map],
    }


def save_version(
    student: str,
    filename: str,
    char_count: int,
    section_count: int,
    image_count: int,
    table_count: int,
    issues: list,
    db_path: str | Path | None = None,
) -> int:
    """保存一版上传快照；返回版本 id。

    连续两次上传结果完全一致（同一份文件重复传）不新增行，返回已有版本 id ——
    避免修改轨迹被重复上传刷屏。判定看：文件名 + 字数 + 图表数 + 问题清单。
    """
    name = (student or "").strip()
    if not name:
        raise ValueError("学生姓名不能为空")
    clean = [_issue_to_dict(i) for i in issues]
    issues_json = json.dumps(clean, ensure_ascii=False)
    severe = sum(1 for i in clean if i["severity"] == "严重")
    with session(db_path) as conn:
        last = conn.execute(
            "SELECT * FROM thesis_versions WHERE student = ? ORDER BY id DESC LIMIT 1", (name,)
        ).fetchone()
        if last and (
            last["filename"] == filename
            and last["char_count"] == int(char_count)
            and last["image_count"] == int(image_count)
            and last["table_count"] == int(table_count)
            and last["issues_json"] == issues_json
        ):
            return int(last["id"])
        cur = conn.execute(
            "INSERT INTO thesis_versions (student, filename, char_count, section_count,"
            " image_count, table_count, issue_count, severe_count, issues_json, created_at)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                name, filename, int(char_count), int(section_count),
                int(image_count), int(table_count), len(clean), severe,
                issues_json, _now(),
            ),
        )
        return int(cur.lastrowid)


def _version_row(row: sqlite3.Row) -> dict:
    d = dict(row)
    try:
        d["issues"] = json.loads(d.pop("issues_json") or "[]")
    except (ValueError, TypeError):
        d["issues"] = []
    return d


def list_versions(student: str, db_path: str | Path | None = None) -> list[dict]:
    """某学生的全部版本，最新在前。"""
    with session(db_path) as conn:
        rows = conn.execute(
            "SELECT * FROM thesis_versions WHERE student = ? ORDER BY id DESC",
            ((student or "").strip(),),
        ).fetchall()
    return [_version_row(r) for r in rows]


def version_track(student: str, db_path: str | Path | None = None) -> list[dict]:
    """修改轨迹：最新在前，每条带「相对上一版」的差异。

    返回 [{version, delta: None | {resolved, introduced, unchanged}, previous_id}]；
    最早一版 delta=None（基线，没有可比对象）。
    """
    versions = list_versions(student, db_path=db_path)   # 新 → 旧
    out: list[dict] = []
    for idx, v in enumerate(versions):
        older = versions[idx + 1] if idx + 1 < len(versions) else None
        delta = diff_issues(older["issues"], v["issues"]) if older else None
        out.append({"version": v, "delta": delta, "previous_id": older["id"] if older else None})
    return out


def clear_versions(student: str, db_path: str | Path | None = None) -> int:
    """清空某学生的版本历史（回退用），返回删除条数。"""
    with session(db_path) as conn:
        cur = conn.execute(
            "DELETE FROM thesis_versions WHERE student = ?", ((student or "").strip(),)
        )
        return cur.rowcount


# ---------------------------------------------------------------- 格式规则自定义（#3）
# 不同学校/院系格式要求不同：老师上传本校 Word 模板 → 解析成规则集存这里 →
# 启用哪套，写作台的格式项就按哪套比对（不是一套通用标准套所有人）。
_SEED_FORMAT_RULES = {
    "school": "示例学院 · 本科毕业论文",
    "name": "通用格式规范（演示）",
    "rules": {
        "body_font": "宋体",
        "body_size_pt": 12.0,
        "line_spacing": 1.5,
        "heading_font": "黑体",
        "heading_size_pt": 16.0,
        "margins": {"top": 2.54, "bottom": 2.54, "left": 3.0, "right": 2.6},
    },
}


def _seed_format_rules(conn: sqlite3.Connection) -> None:
    flag = conn.execute("SELECT 1 FROM meta WHERE key = 'format_rules_seeded'").fetchone()
    if flag:
        return
    count = conn.execute("SELECT COUNT(*) AS c FROM format_rules").fetchone()["c"]
    if count == 0:
        conn.execute(
            "INSERT INTO format_rules (owner, school, name, rules_json, source, is_active, created_at)"
            " VALUES ('', ?, ?, ?, '演示种子', 1, ?)",
            (
                _SEED_FORMAT_RULES["school"],
                _SEED_FORMAT_RULES["name"],
                json.dumps(_SEED_FORMAT_RULES["rules"], ensure_ascii=False),
                _now(),
            ),
        )
    conn.execute("INSERT OR REPLACE INTO meta (key, value) VALUES ('format_rules_seeded', '1')")


def _rule_row(row: sqlite3.Row) -> dict:
    d = dict(row)
    try:
        d["rules"] = json.loads(d.pop("rules_json") or "{}")
    except (ValueError, TypeError):
        d["rules"] = {}
    d["is_active"] = bool(d["is_active"])
    return d


def save_format_rules(
    owner: str,
    school: str,
    name: str,
    rules: dict,
    source: str = "",
    activate: bool = True,
    db_path: str | Path | None = None,
) -> int:
    """保存一套格式规范（校验交给 core.format_rules.normalize_rules）。"""
    from core.format_rules import normalize_rules

    clean = normalize_rules(rules)
    if not clean:
        raise ValueError("规则为空：至少填一项字体、字号、行距或页边距")
    title = (name or "").strip()
    if not title:
        raise ValueError("规范名称不能为空")
    with session(db_path) as conn:
        if activate:
            conn.execute("UPDATE format_rules SET is_active = 0")
        cur = conn.execute(
            "INSERT INTO format_rules (owner, school, name, rules_json, source, is_active, created_at)"
            " VALUES (?, ?, ?, ?, ?, ?, ?)",
            (
                (owner or "").strip(), (school or "").strip(), title,
                json.dumps(clean, ensure_ascii=False), (source or "").strip(),
                1 if activate else 0, _now(),
            ),
        )
        return int(cur.lastrowid)


def list_format_rules(db_path: str | Path | None = None) -> list[dict]:
    """全部格式规范，启用中的排最前。"""
    with session(db_path) as conn:
        rows = conn.execute(
            "SELECT * FROM format_rules ORDER BY is_active DESC, id DESC"
        ).fetchall()
    return [_rule_row(r) for r in rows]


def get_active_format_rules(db_path: str | Path | None = None) -> dict | None:
    """当前启用的那套格式规范；没有则 None（= 只跑四类确定性检查）。"""
    with session(db_path) as conn:
        row = conn.execute(
            "SELECT * FROM format_rules WHERE is_active = 1 ORDER BY id DESC LIMIT 1"
        ).fetchone()
    return _rule_row(row) if row else None


def activate_format_rules(rule_id: int, db_path: str | Path | None = None) -> bool:
    """启用指定规范（其余自动停用）。不存在返回 False。"""
    with session(db_path) as conn:
        exists = conn.execute("SELECT 1 FROM format_rules WHERE id = ?", (rule_id,)).fetchone()
        if not exists:
            return False
        conn.execute("UPDATE format_rules SET is_active = 0")
        conn.execute("UPDATE format_rules SET is_active = 1 WHERE id = ?", (rule_id,))
        return True


def delete_format_rules(rule_id: int, owner: str, db_path: str | Path | None = None) -> bool:
    """删除自己建的规范；内置演示规范（owner=''）谁都不能删。"""
    with session(db_path) as conn:
        cur = conn.execute(
            "DELETE FROM format_rules WHERE id = ? AND owner = ? AND owner != ''",
            (rule_id, (owner or "").strip()),
        )
        return cur.rowcount > 0
