"""生成《作品介绍》Word 文档 —— NiceGUI 版（v2）。

基于 make_intro_docx.py 的排版骨架，内容对齐 NiceGUI 版：
  · 图 1–11 直接嵌入 素材-ng/ 下的实拍截图（原有 7 张 + 8 项增量功能 4 张）
  · 时间线补 P45–P50（消息中心 / 便签 / 四功能 / 升正 / 宽屏适配）
  · 使用方式、技术选型、设计系统、依赖与部署全部按 NiceGUI 版事实改写
  · 两个会变的数字（提交数 / 测试数）仍从仓库现读

用法：
    .venv-nicegui\\Scripts\\python.exe scripts\\make_intro_docx_ng.py
输出：工作区 素材-ng\\作品介绍-NiceGUI版.docx（不覆盖桌面旧版）
"""

from __future__ import annotations

import sys
from pathlib import Path

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

# 输出到工作区素材目录；截图也在那里
WORKSPACE = Path(r"C:\Users\rei\WorkBuddy\2026-10-24-13-03-59")
IMG_DIR = WORKSPACE / "素材-ng"
OUT = IMG_DIR / "作品介绍-NiceGUI版.docx"

REPO = Path(__file__).resolve().parent.parent
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

HEI = "微软雅黑"
SONG = "宋体"
INK = RGBColor(0x1A, 0x1A, 0x1A)
GRAY = RGBColor(0x6B, 0x6B, 0x6B)


# ---------------------------------------------------------------- 基础排版
def cn_font(run, name: str = SONG) -> None:
    run.font.name = name
    run._element.rPr.rFonts.set(qn("w:eastAsia"), name)


def body(doc, text: str, indent: bool = True, bold_prefix: str = ""):
    p = doc.add_paragraph()
    fmt = p.paragraph_format
    fmt.line_spacing = 1.5
    fmt.space_after = Pt(4)
    if indent:
        fmt.first_line_indent = Cm(0.74)
    if bold_prefix:
        r = p.add_run(bold_prefix)
        r.bold = True
        r.font.size = Pt(10.5)
        r.font.color.rgb = INK
        cn_font(r)
    r = p.add_run(text)
    r.font.size = Pt(10.5)
    r.font.color.rgb = INK
    cn_font(r)
    return p


def h1(doc, text: str):
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(16)
    p.paragraph_format.space_after = Pt(8)
    r = p.add_run(text)
    r.bold = True
    r.font.size = Pt(15)
    r.font.color.rgb = INK
    cn_font(r, HEI)
    pPr = p._p.get_or_add_pPr()
    borders = OxmlElement("w:pBdr")
    bottom = OxmlElement("w:bottom")
    bottom.set(qn("w:val"), "single")
    bottom.set(qn("w:sz"), "6")
    bottom.set(qn("w:color"), "1A1A1A")
    borders.append(bottom)
    pPr.append(borders)
    return p


def h2(doc, text: str):
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(10)
    p.paragraph_format.space_after = Pt(4)
    r = p.add_run(text)
    r.bold = True
    r.font.size = Pt(12)
    r.font.color.rgb = INK
    cn_font(r, HEI)
    return p


def bullet(doc, text: str, bold_prefix: str = ""):
    p = doc.add_paragraph(style="List Bullet")
    p.paragraph_format.line_spacing = 1.4
    p.paragraph_format.space_after = Pt(3)
    if bold_prefix:
        r = p.add_run(bold_prefix)
        r.bold = True
        r.font.size = Pt(10.5)
        cn_font(r)
    r = p.add_run(text)
    r.font.size = Pt(10.5)
    cn_font(r)
    return p


def numbered(doc, text: str):
    p = doc.add_paragraph(style="List Number")
    p.paragraph_format.line_spacing = 1.4
    p.paragraph_format.space_after = Pt(3)
    r = p.add_run(text)
    r.font.size = Pt(10.5)
    cn_font(r)
    return p


def quote(doc, text: str):
    p = doc.add_paragraph()
    p.paragraph_format.left_indent = Cm(0.8)
    p.paragraph_format.space_before = Pt(4)
    p.paragraph_format.space_after = Pt(6)
    p.paragraph_format.line_spacing = 1.4
    pPr = p._p.get_or_add_pPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:fill"), "F6F5F1")
    pPr.append(shd)
    r = p.add_run(text)
    r.font.size = Pt(10)
    r.font.color.rgb = RGBColor(0x33, 0x33, 0x33)
    cn_font(r)
    return p


def table(doc, headers: list[str], rows: list[list[str]], widths: list[float] | None = None,
          font_size: float = 9):
    t = doc.add_table(rows=1, cols=len(headers))
    t.style = "Table Grid"
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    t.autofit = True

    hdr = t.rows[0].cells
    for i, h in enumerate(headers):
        hdr[i].text = ""
        p = hdr[i].paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        r = p.add_run(h)
        r.bold = True
        r.font.size = Pt(font_size + 0.5)
        r.font.color.rgb = INK
        cn_font(r, HEI)
        shd = OxmlElement("w:shd")
        shd.set(qn("w:fill"), "F2F1EC")
        hdr[i]._tc.get_or_add_tcPr().append(shd)

    for row in rows:
        cells = t.add_row().cells
        for i, val in enumerate(row):
            cells[i].text = ""
            p = cells[i].paragraphs[0]
            p.paragraph_format.line_spacing = 1.25
            r = p.add_run(val)
            r.font.size = Pt(font_size)
            r.font.color.rgb = INK
            cn_font(r)

    if widths:
        for row in t.rows:
            for i, w in enumerate(widths):
                row.cells[i].width = Cm(w)
    doc.add_paragraph().paragraph_format.space_after = Pt(2)
    return t


def img(doc, filename: str, caption_text: str, width_cm: float = 15.4):
    """嵌入真实截图 + 图注。截图缺失时降级为占位提示，不中断生成。"""
    path = IMG_DIR / filename
    if path.exists():
        p = doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.add_run().add_picture(str(path), width=Cm(width_cm))
    else:
        t = doc.add_table(rows=1, cols=1)
        t.style = "Table Grid"
        cell = t.cell(0, 0)
        p = cell.paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        r = p.add_run(f"［截图缺失：{filename}］")
        r.font.size = Pt(10.5)
        r.font.color.rgb = RGBColor(0x99, 0x99, 0x99)
        cn_font(r, HEI)
    cap = doc.add_paragraph()
    cap.alignment = WD_ALIGN_PARAGRAPH.CENTER
    cap.paragraph_format.space_after = Pt(10)
    r = cap.add_run(caption_text)
    r.font.size = Pt(9)
    r.font.color.rgb = GRAY
    cn_font(r)


def footer_page_number(doc):
    footer = doc.sections[0].footer
    p = footer.paragraphs[0]
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = p.add_run()
    for tag, attr, text in (
        ("w:fldChar", "begin", None),
        ("w:instrText", None, " PAGE "),
        ("w:fldChar", "end", None),
    ):
        el = OxmlElement(tag)
        if attr:
            el.set(qn("w:fldCharType"), attr)
        if text:
            el.set(qn("xml:space"), "preserve")
            el.text = text
        run._r.append(el)
    run.font.size = Pt(9)
    cn_font(run)


# ---------------------------------------------------------------- 动态数字
def commit_count() -> str:
    import subprocess

    repo = Path(__file__).resolve().parent.parent
    try:
        out = subprocess.run(
            ["git", "rev-list", "--count", "HEAD"],
            cwd=repo, capture_output=True, text=True, timeout=5,
        )
        n = out.stdout.strip()
        return n if n.isdigit() else "50 余"
    except Exception:
        return "50 余"


def test_count() -> str:
    import re
    import subprocess

    repo = Path(__file__).resolve().parent.parent
    try:
        out = subprocess.run(
            [sys.executable, "-m", "pytest", "--collect-only", "-q"],
            cwd=repo, capture_output=True, text=True, timeout=120,
        )
        m = re.search(r"(\d+) tests? collected", out.stdout)
        if m:
            return m.group(1)
    except Exception:
        pass
    total = 0
    for f in sorted((repo / "tests").glob("test_*.py")):
        total += len(re.findall(r"^def test_", f.read_text(encoding="utf-8"), re.M))
    return str(total or "若干")


# ---------------------------------------------------------------- 文档
def build() -> None:
    doc = Document()

    sec = doc.sections[0]
    sec.page_width, sec.page_height = Cm(21.0), Cm(29.7)
    sec.top_margin = Cm(2.4)
    sec.bottom_margin = Cm(2.2)
    sec.left_margin = Cm(2.6)
    sec.right_margin = Cm(2.6)
    footer_page_number(doc)

    normal = doc.styles["Normal"]
    normal.font.name = SONG
    normal.font.size = Pt(10.5)
    normal._element.rPr.rFonts.set(qn("w:eastAsia"), SONG)

    commits = commit_count()
    tests = test_count()

    from core.qa_seed import EXTERNAL_QUESTIONS, SEED

    n_seed = len(SEED)
    n_ext = len(EXTERNAL_QUESTIONS)

    # ══════════════════════════════════ 封面
    for _ in range(3):
        doc.add_paragraph()

    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = p.add_run("论文工坊 · ThesisBench")
    r.bold = True
    r.font.size = Pt(26)
    r.font.color.rgb = RGBColor(0x1A, 0x1A, 0x1A)
    cn_font(r, HEI)

    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = p.add_run("作 品 介 绍")
    r.font.size = Pt(16)
    r.font.color.rgb = INK
    cn_font(r, HEI)

    doc.add_paragraph()
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = p.add_run("学位论文导学协同系统（NiceGUI 版 · 含 8 项增量功能）")
    r.font.size = Pt(11)
    r.font.color.rgb = GRAY
    cn_font(r)

    for _ in range(5):
        doc.add_paragraph()

    for line in (
        "2026 第九届传智杯全国大学生数智创新与 AI 应用大赛",
        "AI 创新应用挑战赛（技术应用赛 · 个人赛 · B 组）",
        "",
        "2026 年 12 月",
    ):
        p = doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        r = p.add_run(line)
        r.font.size = Pt(11)
        r.font.color.rgb = INK if line else GRAY
        cn_font(r)

    doc.add_page_break()

    # ══════════════════════════════════ 阅读指引
    h1(doc, "本材料与评审维度的对应关系")

    body(
        doc,
        "为便于评审，本材料按评审维度的权重组织章节。下表可直接用于索引："
        "每个维度都能在指定章节找到对应的事实、数据与可验证材料。",
    )
    table(
        doc,
        ["评审维度", "权重", "对应章节", "该章提供的关键证据"],
        [
            [
                "过程可复现性与演进链路",
                "25%",
                "第三章",
                f"{commit_count()} 次提交、Streamlit→NiceGUI 的升正记录、"
                "三次推翻记录、Prompt 归档",
            ],
            [
                "解题有效性与实用价值",
                "25%",
                "第一、二章",
                "痛点定义、完整闭环（答疑→诊断→预演→回流）、"
                "消息中心 / 便签 / 班情仪表盘三个黏合件，以及 12 月八项增量功能（见 2.5）",
            ],
            [
                "方法创新性与意图控制",
                "20%",
                "第三章 3.3、第四章",
                "用答疑史出题的方法、Prompt 逐条约束、AI 职责边界的四次否决",
            ],
            [
                "工程质量与架构设计",
                "15%",
                "第四章",
                f"关键决策、{tests} 条测试 + 全链路 E2E、隐私可见性规则、"
                "三依赖冷启动",
            ],
            [
                "用户体验与产品精细度",
                "15%",
                "第五章",
                "纸墨设计系统、宽屏等比缩放、canvas 字标与准星特效、"
                "对比度与低动效支持",
            ],
        ],
        widths=[4.6, 1.4, 3.0, 6.2],
    )

    body(
        doc,
        "所有数字（提交次数、测试条数、示例数据条数）均可在仓库中复现，方法见第三章 3.6。",
    )

    # ══════════════════════════════════ 一
    h1(doc, "一、问题定义与定位")

    h2(doc, "1.1 一个具体的场景")
    body(
        doc,
        "学生陈某在开题时问「我的数据从哪来才可信」，导师答了一次；"
        "中期他又问了一遍，导师又答了一遍；到定稿前他第三次问，"
        "这次问的是「我之前说的那个数据集和我的传感器对不上」。",
    )
    body(
        doc,
        "（本场景取自系统内置示例数据，是按真实提问模式合成的典型情形，非真实访谈记录。"
        "合成所依据的问题类型来自公开社区 2004—2024 年间的毕设求助记录：问卷有效样本不足、"
        "访谈不知何时算够、题目被指「太大」、下发的源码跑不通、格式反复被打回——覆盖方法、"
        "流程、工程三类卡点。引用时只保留问题本身，不含可识别个人的信息；"
        f"其中 {n_ext} 条已作为示例记录接入系统，界面标注来源，见 7.3。"
        "来源清单与核实情况见 docs/真实提问候选清单.md。）",
        indent=False,
    )
    body(doc, "三个问题分别出现，看起来都不算大。但把它们连起来看，会发现三件事同时发生了：")
    bullet(doc, "学生没有记录自己问过什么，于是同样的问题反复出现；", bold_prefix="一是　")
    bullet(doc, "导师不知道这个问题已经答过两次，每次都要重新组织语言；", bold_prefix="二是　")
    bullet(doc, "直到答辩前，谁都没发现「数据边界」这件事其实一直没想清楚。", bold_prefix="三是　")

    h2(doc, "1.2 三件事没人做")
    body(
        doc,
        "现有的论文管理系统，从格式合规到查重流程都很完整，但它们都在处理「交上去之后」的问题。"
        "上面那三件事发生在「写出来的过程中」，目前没有工具管：",
    )
    bullet(doc, "学生的困惑史没有被记录，所以「他卡在哪」无法被分析；", bold_prefix="记录　")
    bullet(doc, "导师的重复劳动没有被复用，同样的答复每次重写；", bold_prefix="复用　")
    bullet(doc, "学生在答辩前无法自查「哪些地方其实说不清」。", bold_prefix="自查　")

    h2(doc, "1.3 与合规系统的边界")
    table(
        doc,
        ["维度", "合规审查系统（如维普）", "论文工坊（本项目）"],
        [
            ["输入数据", "论文成品", "论文 + 学生的答疑记录"],
            ["介入时点", "提交之后", "写作过程 + 答辩之前"],
            ["输出", "合规报告（查重率、格式项）", "诊断清单 + 答辩预演题单"],
            ["判断依据", "比对库 + 格式规范", "确定性规则 + 学生自己的困惑记录"],
        ],
        widths=[3.2, 5.6, 6.4],
    )
    body(doc, "本项目明确不做三件事：不查重、不代写、不管流程。")

    h2(doc, "1.4 一句定位")
    body(
        doc,
        "合规系统管「交上去之后合不合规」，本项目管「写出来之前卡在哪、能不能过答辩」。",
        indent=False,
    )

    # ══════════════════════════════════ 二
    h1(doc, "二、系统闭环与使用方式")

    h2(doc, "2.1 一条链，三层")
    body(doc, "三个模块不是并列功能，而是一条链：上一层的产出是下一层的输入。")
    quote(
        doc,
        "① 答疑台（学生端 / 老师端 / 班情仪表盘）\n"
        "    学生提问 → AI 起草 → 导师审核 → 入库沉淀\n"
        "                    ↓\n"
        "② 写作台（诊断）\n"
        "    上传 docx → 四类规则检查 → 问题清单\n"
        "                    ↓\n"
        "③ 预演台\n"
        "    答疑史 → 主题风险画像 → 出题 → 作答 → 要点覆盖判分\n"
        "                    ↓\n"
        "    发现缺口 → 带着新问题回到①",
    )

    h2(doc, "2.2 三个模块与三个黏合件")
    body(
        doc,
        "提问时先定三件事：问题分类（论文写作 / 数据分析 / 代码实现 / 系统使用 / 格式规范 / 其他）、"
        "交给哪位老师（我的导师 / 指定其他老师 / 公开给所有老师）、可见性（公开 / 隐私）。"
        "AI 起草答复草稿，导师审核修改后才入库。学生提交前，系统会实时比对历史记录与公开沉淀库，"
        "相似问题直接给出历史答复——不用排队等，也不用重复问。",
        bold_prefix="① 答疑台 · 学生端　",
    )
    body(
        doc,
        "待办按「点名找我的 → 公开池」排序，隐私问题优先；「我的学生」一栏显示每人论文题目、"
        "提问数、未答复数与风险等级；「沉淀库」按分类查看已通过的公开问答并统计分布；"
        "「班情」仪表盘给出四个管理指标——晾置超 3 天的问题、还没提问的学生、"
        "两周没动静的学生、高频问题簇（相似问题自动聚类），导师打开就知道该先处理谁。",
        bold_prefix="① 答疑台 · 老师端　",
    )
    body(
        doc,
        "上传 .docx，执行四类确定性检查：文献双向引用、图表悬空、章节结构失衡、标题承诺未兑现，"
        "输出问题清单与章节字数分布。同一份文档永远得到同一份结果。",
        bold_prefix="② 写作台　",
    )
    body(
        doc,
        "按该学生的答疑记录计算主题风险分，生成答辩预演题单；作答后给出要点覆盖反馈；"
        "可调用 AI 扮演评委追问；逐题轨迹记录「1/3 → 3/3」的改进过程。",
        bold_prefix="③ 预演台　",
    )
    body(
        doc,
        "三层链之外还有三个黏合件：消息中心（导师答复 / 退回时顶栏红点实时亮起，点击直达）；"
        "悬浮便签（答辩要点随手记，可拖拽吸附屏幕边缘，一键转入答辩准备清单）；"
        "记录导出（全部答疑记录一键导出 Markdown，含导师答复与备注）。",
        bold_prefix="黏合件　",
    )

    h2(doc, "2.3 双身份与可见性")
    body(
        doc,
        "系统区分学生与老师两种身份，切换收在顶栏右端的身份牌里（按住滑到目标身份松手即切）。"
        "学生只能看到自己的问题与已通过的公开问答；"
        "老师只能看到指派给自己的、以及公开池中的问题。",
    )
    body(
        doc,
        "一条硬规则：隐私问题永不进入公开池——包括「标记为隐私但未指定老师」的异常数据，"
        "系统选择让谁都看不见，而不是越权派发给其他老师。这条规则有专门的测试用例。",
    )

    h2(doc, "2.4 使用方式")
    table(
        doc,
        ["步骤", "操作"],
        [
            ["1", "双击 nicegui-lab\\run.bat（或 python app.py），首次打开自动载入示例数据；"
                  "浏览器打开 http://localhost:8600"],
            ["2", "按住顶栏右端身份牌、滑到目标身份松手：学生 / 老师（不跳页）"],
            ["3", "学生：填写论文题目与导师 → 提问（相似问题实时推荐）→ 查看答复 → 打开预演台自测"],
            ["4", "老师：处理待办 → 查看班情仪表盘 → 查看名下学生 → 浏览沉淀库"],
            ["5", "上传论文到写作台，获得结构性问题清单；便签要点一键转入答辩准备清单"],
        ],
        widths=[2.0, 13.2],
    )

    img(doc, "ng-acc-1-home.png", "图 1　首页总览——canvas 字标、三段链条、要点覆盖圆环与示例数据台账")

    # ────────────────────────── 2.5 八项增量功能
    h2(doc, "2.5 八项增量功能：12 月增补")
    body(
        doc,
        "12 月又收到 8 条来自真实使用痛点的增量需求：批量筛选与标签、快捷回复模板、"
        "本校格式规则、答疑统计、论文版本管理、在线时段与排队、常见问题知识库、论文进度看板。"
        "没有按提出顺序开工，而是按「纯增量 → 独立 → 轻交互 → 重交互 → 重解析」排序逐条落地，"
        "每条独立提交、独立测试、用隔离数据实例做端到端验证——演示库零写入。"
        "八项共补 66 条测试，全套测试从 75 条增至 "
        f"{tests} 条。逐条对照（需求原文 / 实现 / 取舍 / 证据）另见《需求分析与功能实现清单》。",
    )
    table(
        doc,
        ["编号", "需求", "实现要点", "验证"],
        [
            ["R1", "批量查看与标签分类",
             "老师待办新增问题类型 / 紧急程度 / 学生年级筛选（即时生效并显示 N/M 条）；每条可打标签（规范化去重）、"
             "标紧急；勾选多条用一段共用答复「批量通过所选」；折叠标题直接显示 ★紧急 与 [标签]",
             "6 条测试 + 隔离 E2E"],
            ["R2", "模板与快捷回复",
             "内置 4 条公共模板（GB/T 7714 著录、图表编号、学术化表述、数据口径）+ 老师私有模板；"
             "答复框下方按钮排点一下整段插入；「存为我的模板 / 管理我的模板」",
             "8 条测试 + 界面实测"],
            ["R3", "格式规则自定义",
             "老师上传本校 Word 模板 → 确定性读出正文字体/字号/行距、标题字体/字号、页边距（读不到的项不猜）→ "
             "保存并启用；此后上传论文的格式项按启用规范比对，脚注标注「格式项依据」",
             "15 条测试 + 隔离 E2E"],
            ["R4", "答疑统计",
             "班情页 KPI 之后新增「本周答疑统计」：本周新提问 / 已答复（周一为界、退回不计）+ 常见问题分类分布横条",
             "4 条测试 + 界面实测"],
            ["R5", "论文版本管理",
             "学生每次上传自动留一版快照；按「问题指纹」（类别 + 位置 + 题面）比对上一版，"
             "输出「已解决 / 新引入 / 仍存在」明细与历史版本列表（V1…Vn），形成修改轨迹",
             "10 条测试 + 隔离 E2E"],
            ["R6", "预约 / 排队留言",
             "老师端新增「在线时段」页签（每周时段增删）；学生提问表单实时显示所选老师是否在线与下一时段；"
             "提交与「我的问题」显示队列位置（指派队列 / 公开池分开，先到先答）",
             "9 条测试 + 隔离 E2E"],
            ["R7", "常见问题知识库",
             "内置 7 条高频格式问答 + bigram 搜索；提问框打字即搜「知识库命中」；"
             "公开问答页签内「常见问题知识库 · 先搜再问」展开面板，输入即过滤",
             "8 条测试 + 隔离 E2E"],
            ["R8", "论文进度看板",
             "学生标记阶段（未开始 / 初稿 / 修改中 / 待定稿）并设截止日期；倒计时四态"
             "（逾期 / 今天 / 一周内 / 正常）提醒；写作台顶部卡片保存后即时刷新",
             "6 条测试 + 界面实测"],
        ],
        widths=[1.0, 2.7, 9.5, 2.2],
        font_size=8,
    )

    img(doc, "ng-v3-07-faq.png", "图 2　答疑台 · 提问即搜（R7）：输入「参考文献怎么著录」，先命中知识库、再给沉淀库与历史记录")
    img(doc, "ng-v3-01-todo.png", "图 3　老师待办（R1）：问题类型 / 紧急程度 / 学生年级筛选 + 批量回复卡")
    img(doc, "ng-v3-03-rules.png", "图 4　写作台 · 格式规则（R3）：当前启用规范、上传本校 Word 模板入口与已保存规范")
    img(doc, "ng-v3-05-versions.png", "图 5　写作台 · 修改轨迹（R5）：本次对比「解决了 6 条 · 新引入 6 条 · 仍存在 2 条」与逐条明细")

    # ══════════════════════════════════ 三
    h1(doc, "三、开发过程与 AI 协作")

    body(
        doc,
        "本项目由一名零编程基础的学生（作者本人）在 AI 辅助下完成。"
        "AI 承担编码，作者承担判断。本章记录判断发生在哪里。",
    )

    h2(doc, "3.1 开发时间线")
    body(
        doc,
        "下表按开发阶段排列。P 编号与 git 提交信息的末尾编号一致，可用 git log 逐条核对；"
        "P45 之后的功能迭代记录在开发工作日志中，随 v2.0-nicegui 标签入库。",
    )
    table(
        doc,
        ["阶段", "时间", "做了什么", "为什么现在做"],
        [
            ["P01–P06", "10-22 ~ 10-23", "规则检查、答疑台、存储层、环境自检", "先把不依赖模型的链路跑通，模型出错时才能判断是代码问题还是提示词问题"],
            ["P07", "10-24", "预演台：风险画像、题库、要点判分", "有了答疑史才能出题，顺序不能反"],
            ["P08", "10-24", "总览页与启动自愈", "空库时第一屏是空的，演示价值为零"],
            ["P09–P12", "10-24", "技术文档、部署说明、视频脚本、分镜表", "作品需要能被复现，不只是能跑"],
            ["P13", "10-29", "学生导师绑定、可见性规则、老师端", "**导师现场反馈推翻了原有判断**，见 3.2"],
            ["P14–P16", "10-29", "设计系统、图标缺陷修复、身份状态缺陷修复", "界面是最先被看见的部分；两处缺陷由使用者实测发现"],
            ["P20–P22", "11-11", "Prompt 归档、作品介绍按评审维度重排、提交数改为仓库现读", "预提交 73 分，丢分不在功能，在过程材料看不见"],
            ["P23–P35", "11-11 ~ 11-14", "流式输出与确认勾选；融合版设计系统；多页改单页滚动；预演台按身份分形态", "三条由使用者实测暴露；内页与首页两套视觉切换像换产品"],
            ["P36–P38", "12-12 前", "接入 4 条公开社区真实提问（示例库 30→34）；技术文档按细则重做；字标逐字虚线扫描", "示例数据标注来源；过程材料对齐当前版本"],
            ["P39–P44", "12-12", "区块滚动入场、链条锁定框、TargetCursor 准星、特效运行时（?fx=off 总开关）", "桌面级交互是 v2 界面方向的第一块拼图"],
            ["P45–P46", "12-13 ~ 12-14", "消息中心（红点 / 已读 / 通知存储）、悬浮便签（拖拽吸附 / 热区弹出 / 滑动删除）", "答辩要点随手记与导师答复触达是流程里缺的两环"],
            ["P47", "12-15", "四功能：提问前相似推荐、便签一键转准备清单、答疑记录导出 Markdown、老师班情仪表盘", "四个缺口都来自自己全流程彩排时的卡顿点"],
            ["P48", "12-15", "**v2 升正**：NiceGUI 版独立可运行（3 依赖冷启动验证）、Streamlit v1.x 归档、tag v2.0-nicegui", "确定国赛交 NiceGUI 版；原版归档保留退路"],
            ["P49–P50", "12-18", "宽屏等比缩放（基准 1920×1.25，宽高双约束）；连修 zoom 坐标系三坑（rail 高度 / 刻度坐标 / canvas 背衬与命中）", "2560 屏上等比分布偏离基准；视口量测在 zoom 容器里必须换算"],
            ["P51", "12-18 夜 ~ 12-19", "细节修复：小刻度特效坐标、身份下拉行命中、面板手风琴互斥与网格不拉伸、纸底加深、消息面板视觉尺寸与缩放解耦", "2560 全屏下逐个暴露的错位与观感问题，由使用者实测连续报出"],
            ["P52", "12-23", "八项增量功能：FAQ 知识库、快捷模板、进度看板、周统计、批量筛选 / 标签 / 批量回复、在线时段与排队、版本修改轨迹、本校格式规则", "8 条需求按「纯增量 → 独立 → 轻交互 → 重交互 → 重解析」排序逐条落地；每条独立提交并补测试，测试总数增至 141 条"],
        ],
        widths=[2.0, 2.6, 5.4, 5.2],
    )

    h2(doc, "3.2 四次由人的判断推翻 AI 方案")
    body(
        doc,
        "这几件事比功能清单更能说明协作是真实的——因为只有真人会否决 AI。",
        indent=False,
    )

    body(
        doc,
        "AI 给出的第一版方案是「结构 / 方法 / 数据 / 论证 / 规范 / 创新」六维打分，"
        "功能更完整、演示更好看。作者否掉了：分数不可验证，学生会为分数辩护而不是为内容改进；"
        "而且这套评分与合规系统正面重叠，我们没有数据优势。最终改为「只报要点覆盖、不打分」，"
        "并规定答题前不显示考察要点。",
        bold_prefix="其一 · 否掉六维评分　",
    )
    body(
        doc,
        "最初的定位是「学位论文预评审平台」——查漏、评分、押题。作者判断这条赛道"
        "无法取胜：对方有采购渠道和比对库。于是整体转向「导学协同」，把「答疑史」当成核心数据资产，"
        "定位从「更好的检测工具」变成「别人做不了的事」。",
        bold_prefix="其二 · 重做整个选题定位　",
    )
    body(
        doc,
        "技术文档原本写着「刻意不做用户体系，等真要多角色登录了再拆」。"
        "指导教师看完系统后当场指出四件事：学生与导师没有绑定、老师看不到论文题目、"
        "公开与隐私没有边界、提问没有分类。作者判断这不是「技术复杂度」而是"
        "**数据模型缺了东西**，补关系的成本远小于让整个场景不成立。最终为答疑表新增四列、"
        "新建学生与教师两张表、新增老师端页面。**原判断连同推翻依据一起留在技术文档里，不删旧结论。**",
        bold_prefix="其三 · 导师反馈推翻文档判断　",
    )
    body(
        doc,
        "宽屏适配时，AI 连续给出三版「按宽度等比放大」的实现，逐版被实际观感否掉："
        "固定倍率在 2560 屏上不是过大就是过小，只看宽度又会把窗口压矮时的一屏内容量搞错。"
        "最终确立「以网页全屏帧为唯一基准、宽高双约束」的公式，并顺藤摸出 zoom 容器里"
        "三处视口量测没有换算的真Bug。**方案的最终形态由使用者的屏幕决定，不由代码决定。**",
        bold_prefix="其四 · 否掉三版宽屏缩放公式　",
    )

    h2(doc, "3.3 Prompt 工程：以「评委追问」为例")
    body(doc, "全系统只有两处调用大模型，两处 Prompt 的全部约束如下（追问场景）：")
    table(
        doc,
        ["#", "约束", "不加会怎样"],
        [
            ["1", "只针对空泛、前后不一致、未交代清楚处追问", "模型会追问细枝末节，那不是评委的问法"],
            ["2", "输出 2 条，每条不超过 40 字", "不限条数会输出五六条，学生看不过来"],
            ["3", "答得完整时只输出「暂无可追问」", "不给出路，模型为凑满条数会硬编问题，学生一眼识破"],
            ["4", "评委不打分，只继续问", "否则输出必然滑向「回答得比较完整，但可以更具体」这类泛泛点评"],
            ["5", "不复述答案、不给建议", "复述使追问变长而信息量为零；给建议则越界成了导师"],
        ],
        widths=[1.0, 6.6, 7.6],
    )
    body(
        doc,
        "第 3 条是这套 Prompt 里最关键的一条：**给模型一个「不做事」的出口**。"
        "不给出口，它一定会为了完成任务而编造——而学生识破一次，整套预演的可信度就没了。",
    )
    body(
        doc,
        "实测（问题：「你的数据从哪来的，为什么可信？」；学生答「来自公开数据集，但和我的传感器对不上，"
        "只保留了能对上的字段」）：",
    )
    quote(
        doc,
        "1. 公开数据集具体是哪个名称、哪个版本，如何核查？\n"
        "2. 对不上的字段占多少比例，只保留能对上的字段会带来什么偏差？",
    )

    h2(doc, "3.4 什么交给 AI，什么不交")
    table(
        doc,
        ["不做", "原因"],
        [
            ["不生成答辩参考答案", "答辩没有标准答案；模型一给，学生就背"],
            ["不给论文打分", "分数不可验证，会诱导学生为分数辩护"],
            ["不裁决学术判断", "涉及研究设计、数据可得性的结论必须由导师确认，Prompt 中强制输出这句话"],
            ["不做语义判定的最终结论", "规则能判的（引用、结构、要点）全部用纯函数，可复现、出错可定位"],
        ],
        widths=[5.0, 10.2],
    )
    body(
        doc,
        "这四条的共同依据：**判断能不能交给 AI，取决于答错的代价谁承担。**",
        indent=False,
    )

    h2(doc, "3.5 过程材料索引")
    table(
        doc,
        ["材料", "位置", "内容"],
        [
            ["提交历史", f"git log（{commit_count()} 次，含 v2.0-nicegui 标签）", "每次提交对应一个可验证的功能范围"],
            ["Prompt 归档", "prompts/（4 份）", "两处 Prompt 全文、逐条约束来历、实测核对、哪些已验证/未验证"],
            ["AI 协作说明", "docs/AI协作说明.md", "分工表、推翻记录、四件不做的事"],
            ["技术文档", "docs/技术文档.md", "含「一次被推翻的判断」整节，保留原结论"],
            ["回归测试", f"tests/（{tests} 条）+ 全链路 E2E 脚本", "core 断言设计承诺；E2E 覆盖身份切换→提问→推荐→答复→班情→导出全流程"],
            ["提问来源", "docs/真实提问候选清单.md", "8 条已核实的公开提问、2 条仅作背景、三条使用纪律"],
            ["开发工作日志", "工作区 .workbuddy/memory/（按日）", "P45 之后功能迭代的过程记录与实测数据"],
            ["需求分析与功能实现清单", "素材-ng/需求分析与功能实现清单.docx", "8 条增量需求逐条对照需求原文 / 实现 / 取舍 / 证据，含追溯矩阵与诚实边界"],
            ["视频演示分镜表", "素材-ng/视频演示分镜表.docx", "主剪 3 分 50 秒分镜、口播全文、90 秒 / 3 分钟剪法与开录检查清单"],
        ],
        widths=[3.0, 5.0, 7.2],
    )

    h2(doc, "3.6 三条可自行验证的线索")
    numbered(doc, "git log --oneline 与 git tag：提交是否按功能递进，v2.0-nicegui 标签是否对应升正提交。")
    numbered(doc, "docs/技术文档.md 第 2.3.1 节：被推翻的判断是否真的保留着原话与推翻依据。")
    numbered(doc, f"pytest -q：{tests} 条测试是否真的全绿。")
    body(
        doc,
        "如果这三条查不出问题，说明过程是真的。反过来也成立：一次全量提交、看不出迭代痕迹的仓库，"
        "功能做得再多也解释不了它是怎么来的。",
    )

    img(doc, "ng-acc-2-teacher.png", "图 6　老师台面——班情指标、待办队列与名下学生一览")

    # ══════════════════════════════════ 四
    h1(doc, "四、工程质量与可验证性")

    h2(doc, "4.1 关键决策")
    body(doc, "技术选型只记录「有取舍」的部分，其余实现细节不属于评审关注点。")
    table(
        doc,
        ["决策", "选择", "为什么不是另一个"],
        [
            [
                "界面框架",
                "NiceGUI（v2 升正）",
                "v1 用 Streamlit 快速验证了流程，但每次交互整页重跑，做不了单页锚点导航、"
                "悬浮便签拖拽吸附、canvas 字标这类桌面级交互；NiceGUI 事件级局部刷新，"
                "业务层 core/ 原样复用，89 条旧测试不重写",
            ],
            [
                "语义判断与数值计算分离",
                "规则引擎（纯函数）+ 模型（仅两处）",
                "全部交给模型则结果不可复现、出错无法定位；全部用规则则「这句话空不空」判不出来",
            ],
            [
                "重复问题检测",
                "字符 bigram 重叠系数",
                "不用 Jaccard：学生追问常只说半句，长度差会稀释并集，重叠系数除以较短集合仍可识别",
            ],
            [
                "数据存储",
                "单文件 SQLite + 幂等迁移",
                "评委拿到文件夹无需安装数据库服务；老库通过 PRAGMA 判列存在后逐列 ALTER，历史数据不丢",
            ],
            [
                "界面定制",
                "设计 token + CSS 注入 + canvas 字标，系统字体栈",
                "不引外部字体：断网演示不出现字体闪烁或方框；canvas 字标与准星特效零依赖实现",
            ],
            [
                "论文版本对比",
                "问题指纹（类别 + 位置 + 题面）差异，不存 docx 原文副本",
                "文本 diff 噪音大、答不出「改好了什么」；指纹法能给出已解决 / 新引入 / 仍存在的结构化清单，且可测试；题面改写的边界如实写在 7.3",
            ],
            [
                "格式规范自定义",
                "上传本校 Word 模板 → 确定性读出字体 / 字号 / 行距 / 页边距；没写明的项不猜",
                "一套通用标准套所有学校不成立；而拿 Word 默认值补模板没写明的项，会冤枉按导师要求改了格式的学生",
            ],
        ],
        widths=[3.4, 4.4, 7.4],
    )

    h2(doc, "4.2 测试：断言的是设计承诺")
    body(
        doc,
        f"{tests} 条自动化测试（全部使用临时数据库，不触碰演示数据），"
        "外加一条覆盖全流程的端到端脚本：切身份 → 提问（相似推荐命中）→ 跳转公开问答 → "
        "导出记录 → 便签转清单 → 老师班情仪表盘，逐项断言落盘内容与页面状态，"
        "并以「演示库零写入」为验收条件。其中代表性断言：",
    )
    bullet(doc, "导师答案必须盖过 AI 草稿——AI 只起草不裁决的兜底；")
    bullet(doc, "跨阶段重复的风险必须高于同阶段重复——出题优先级的依据；")
    bullet(doc, "题单必须能追回答疑记录编号——「用你的困惑出题」的唯一证据；")
    bullet(doc, "隐私但未指派的问题宁可谁都不可见，也不越权派发；")
    bullet(doc, "清空示例数据之后不许自动回流——否则清空按钮形同虚设；")
    bullet(doc, "同条数换一批问题必须识别为「解决 + 新增」——修改轨迹不能只看总条数；")
    bullet(doc, "格式规范里没写明的项一律跳过——宁可漏报，不拿默认值冤枉学生。")

    h2(doc, "4.3 数据安全与边界处理")
    bullet(doc, "隐私问题永不进入公开池，异常数据（隐私但未指派）宁可不可见也不越权派发；")
    bullet(doc, "密钥全程脱敏展示，不进日志、不进界面；")
    bullet(doc, "模型异常分类为中文原因（密钥无效 / 余额不足 / 模型不存在 / 限流 / 超时），"
                "避免把「要换密钥」和「要充值」混成一句「调用失败」；")
    bullet(doc, "AI 不可用不阻塞业务：问题照常入库，只是没有草稿，导师手写；")
    bullet(doc, "运行依赖仅 3 个（nicegui / python-docx / openai），openai 为懒加载——"
                "不装也能跑通全站，AI 功能降级为「记录问题、导师手答」。")

    img(doc, "ng-acc-5-writing.png", "图 7　写作台——四类规则检查，同一份文档永远得到同一份清单")

    # ══════════════════════════════════ 五
    h1(doc, "五、用户体验与产品精细度")

    h2(doc, "5.1 设计系统")
    body(
        doc,
        "视觉不是逐页手调的，而是由一套 token 统一控制——否则第四个区块开始就走样。",
    )
    table(
        doc,
        ["项", "取值", "理由"],
        [
            ["纸底 / 墨色 / 强调", "#EAE8E1 / #111111 / #E30613", "纸墨档案感；红色只用于「需要行动」的元素（待办、红点、预警）"],
            ["正文字号", "13.5px / 行高 1.75", "信息密度优先：这是工作台不是宣传页"],
            ["字体", "系统中文栈 + 等宽字体编号", "不引外部字体，断网演示也不出现方框"],
            ["宽屏等比缩放", "zoom = min(宽÷1536, 高÷864)", "以网页全屏帧为唯一基准：任何宽屏的分布都与基准一致，且一屏内容量恒定"],
            ["响应式", "1540 / 1340 / 1150 三档", "窄屏版心居中、侧栏隐藏；宽屏左锚定右铺满"],
            ["动效", "prefers-reduced-motion 全局支持；?fx=off 总开关", "演示与录屏可一键关闭全部动效"],
        ],
        widths=[3.0, 5.6, 6.6],
    )
    body(
        doc,
        "canvas 字标与准星特效在 zoom 环境下需要专门的坐标换算（背衬密度、指针命中、"
        "视口高度三处），这类问题以「zoom 容器内视口量测四件套」清单化，新增组件逐条核对。",
    )

    h2(doc, "5.2 AI 响应状态与失败提示")
    body(
        doc,
        "AI 调用是系统里唯一「不一定成功」的环节，因此状态提示被当成功能而不是装饰：",
    )
    bullet(doc, "密钥状态四态区分：未配置 / 占位符 / 无效 / 正常，每种给不同的处理建议；")
    bullet(doc, "「环境自检」提供一键连通性测试，返回模型原话而不是「连接成功」；")
    bullet(doc, "起草与追问均为逐字流式返回，失败时给出可操作原因，而不是「出错了」；")
    bullet(doc, "无密钥时两处 AI 功能降级，但整个系统仍可完整演示。")

    h2(doc, "5.3 交互细节")
    bullet(doc, "答题前不显示考察要点——显示了就是给答案；要点折叠并写明这个理由；")
    bullet(doc, "提问框输入即比对沉淀库，相似历史答复直接给出——同样的题不用等第二次回答；")
    bullet(doc, "便签悬停出现「转清单」——答辩要点从随手记进入正式准备清单只需一次点击；")
    bullet(doc, "老师班情仪表盘默认按「晾置最久」排序——打开就知道先处理谁；")
    bullet(doc, "身份切换是「按住滑到目标松手」的物理手感，切换后全页数字随之变化；")
    bullet(doc, "老师端「通过并入库」需先勾选「我已核对这条答复」——把 AI 草稿转成正式答复是语义操作，"
                "用勾选而非弹窗，是为了不打断操作节奏。")
    bullet(doc, "老师待办先筛选再批量：类型 / 紧急 / 年级三个下拉即时过滤并显示「当前显示 N/M 条」；"
                "打标签直接在展开面板里输入，不弹窗、不跳页；")
    bullet(doc, "修改轨迹先看变化再看清单：「解决了 N 条 · 新引入 N 条 · 仍存在 N 条」一行给出结论，"
                "已解决与新引入逐条附在卡内，历史版本折叠收起；")
    bullet(doc, "格式规则只认模板里读得出的项，上传模板即生成规则、可保存多套一键切换——"
                "不做逐项手填表单，把「上传本校模板即可用」这条主路径做短。")

    img(doc, "ng-acc-6-rehearsal.png", "图 8　预演台——风险画像、题单与要点覆盖反馈")

    # ══════════════════════════════════ 六
    h1(doc, "六、界面实拍")

    body(doc, "以下截图均为当前版本实拍（原有七图为 1920×1080；新增功能截图为 2560×1440 网页全屏），与交付版本一致。")
    img(doc, "ng-acc-3-mine.png", "图 9　我的提问——答疑记录、状态与导出入口")
    img(doc, "ng-acc-4-open.png", "图 10　公开问答——沉淀库按分类可见，隐私永不入池")
    img(doc, "ng-acc-7-notify.png", "图 11　消息中心——导师答复 / 退回实时红点，点击直达对应问题")

    # ══════════════════════════════════ 七
    h1(doc, "七、项目来源、边界与后续")

    h2(doc, "7.1 来源说明")
    body(doc, "本项目为独立开发，未复用第三方项目代码。")
    bullet(doc, "开发起点：2026 年 10 月 22 日，全部代码在本仓库内从零编写；")
    bullet(doc, "第三方依赖均为通用开源库：NiceGUI（界面框架）、python-docx（文档解析）、"
                "openai SDK（模型调用，懒加载）；")
    bullet(doc, "不涉及对商业论文系统的逆向或数据抓取。")

    h2(doc, "7.2 三次目标调整")
    table(
        doc,
        ["阶段", "初始设想", "调整原因", "结果"],
        [
            ["v1", "预评审平台：六维评分、答辩押题", "与合规系统正面重叠，缺乏数据优势", "放弃评分功能"],
            ["v2", "导学协同：答疑沉淀 → 诊断 → 预演", "找到别人没有的数据（答疑史）", "确立三层闭环"],
            ["v3", "双身份 + 可见性分级；界面升级 NiceGUI 单页版", "导师反馈指出数据模型缺失；Streamlit 交互上限", "补关系模型；v2.0-nicegui 升正"],
        ],
        widths=[1.4, 5.2, 5.4, 3.2],
    )

    h2(doc, "7.3 已知边界")
    bullet(doc, f"示例数据由作者合成（4 条虚构学生线、{n_seed} 条答疑），页面与文档均已标明，不伪装为真实采集；"
                f"其中 {n_ext} 条问题取自公开社区记录并已脱敏，界面与沉淀库均标注来源，"
                "这些记录不是真实访谈或真实提交；")
    bullet(doc, "要点判分为关键词匹配，属保守下限，同义表述可能漏判，界面固定提示「自查清单，非成绩单，可人工修正」；")
    bullet(doc, "演示版以身份切换代替登录，未实现密码与会话；接入学校统一认证时仅需替换一个函数；")
    bullet(doc, "预演台题库当前硬编码于代码，切换至差异较大的学科需调整题目配置；")
    bullet(doc, "8 项增量功能的边界：FAQ 有 7 条内置与沉淀接口、暂无老师端编辑界面；"
                "在线时段按周循环，未支持单日请假 / 调课，排队给出位置提示而不锁名额；"
                "版本对比按问题指纹，同一问题题面改写会记为「解决 + 新增」，历史版本只存检查摘要不存 docx 原文；"
                "格式规范只查模板读得出的项（正文字体 / 字号 / 行距、标题字体 / 字号、第一节页边距），"
                "不查页眉页脚与题注字体，暂不支持逐项手工改规则；统计为「周一为界 + 分类分布」口径；"
                "进度看板由学生自报，老师端暂无跨学生截止日期汇总；")
    bullet(doc, "宽屏等比缩放以 16:9 屏幕为基准设计，极端长宽比的窗口纵向可见内容会有增减。")

    h2(doc, "7.4 下一版计划")
    numbered(doc, "云端部署（当前交付形态为本地一键启动，云端地址在准备中）；")
    numbered(doc, "评委追问支持多轮（当前为一轮，学生答完可再追一层）；")
    numbered(doc, "题库外置为配置文件，支持跨学科替换；")
    numbered(doc, "FAQ 管理后台与格式规则逐项手工编辑；在线时段支持单日调整；老师端跨学生截止日期汇总；")
    numbered(doc, "引入真实脱敏答疑样本，替换部分模拟数据。")

    # ══════════════════════════════════ 附录
    h1(doc, "附录　运行环境")
    table(
        doc,
        ["项目", "说明"],
        [
            ["语言与框架", "Python 3.13、NiceGUI 4.2、python-docx、openai SDK（懒加载，可降级）"],
            ["运行依赖", "仅 3 个，pip install -r requirements.txt 即可；无数据库服务、无外部字体"],
            ["数据存储", "单文件 SQLite，首次启动自动载入示例数据"],
            ["启动方式", "双击 nicegui-lab\\run.bat，或 python app.py；浏览器打开 localhost:8600"],
            ["测试", f"pytest {tests} 条（全部临时数据库）+ 全链路 E2E 脚本 verify_1234.py"],
            ["访问方式", "浏览器打开即可；宽屏（≥1540）自动等比缩放，窄屏响应式布局"],
        ],
        widths=[3.2, 12.0],
    )

    doc.save(OUT)
    print(f"已生成：{OUT}　（{OUT.stat().st_size / 1024:.0f} KB）")


if __name__ == "__main__":
    build()
