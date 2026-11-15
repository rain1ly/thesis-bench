"""把 docs/技术文档.md 排成 A4 PDF —— 参赛材料要求 PDF、不超过 30 页。

为什么不手排 Word：正文改一次就要重排一次，改到第五轮必然出现
「这页标题孤零零在页底」「表格跨页断在标题上」这类问题。
用脚本排，规则固定，改完重跑即可。

支持的 Markdown 子集（够用就行，不引第三方解析器）：
    标题 # ## ### ####、段落、无序/有序列表、表格、代码块、引用块、行内 **粗体** 与 `代码`

用法：
    .venv\\Scripts\\python.exe scripts\\make_techdoc_pdf.py
    .venv\\Scripts\\python.exe scripts\\make_techdoc_pdf.py --pages   # 只报页数
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.enums import TA_JUSTIFY, TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (
    BaseDocTemplate,
    Frame,
    PageTemplate,
    Paragraph,
    Preformatted,
    Spacer,
    Table,
    TableStyle,
)

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "docs" / "技术文档.md"
OUT = Path.home() / "Desktop" / "技术文档.pdf"

FONT_DIR = Path("C:/Windows/Fonts")
pdfmetrics.registerFont(TTFont("YaHei", str(FONT_DIR / "msyh.ttc"), subfontIndex=0))
pdfmetrics.registerFont(TTFont("Hei", str(FONT_DIR / "simhei.ttf")))
pdfmetrics.registerFontFamily("YaHei", normal="YaHei", bold="Hei", italic="YaHei", boldItalic="Hei")

INK = colors.HexColor("#1A1A1A")
MUTED = colors.HexColor("#5F5E5A")
LINE = colors.HexColor("#C9C7BE")
CODE_BG = colors.HexColor("#F5F4EF")
TH_BG = colors.HexColor("#EDEDE7")
QUOTE_BG = colors.HexColor("#FAF8F2")

# 中文正文用 10.5pt / 行高 1.7，接近 Word 五号 1.5 倍行距的观感
BODY = ParagraphStyle(
    "body", fontName="YaHei", fontSize=10.5, leading=18, textColor=INK,
    alignment=TA_JUSTIFY, spaceAfter=4, wordWrap="CJK",
)
H1 = ParagraphStyle("h1", fontName="Hei", fontSize=17, leading=24, textColor=INK,
                    spaceBefore=14, spaceAfter=8)
H2 = ParagraphStyle("h2", fontName="Hei", fontSize=13.5, leading=20, textColor=INK,
                    spaceBefore=12, spaceAfter=5)
H3 = ParagraphStyle("h3", fontName="Hei", fontSize=11.5, leading=17, textColor=INK,
                    spaceBefore=9, spaceAfter=4)
H4 = ParagraphStyle("h4", fontName="Hei", fontSize=10.5, leading=16, textColor=MUTED,
                    spaceBefore=7, spaceAfter=3)
LI = ParagraphStyle("li", parent=BODY, leftIndent=12, bulletIndent=2, spaceAfter=2)
OL = ParagraphStyle("ol", parent=BODY, leftIndent=14, bulletIndent=2, spaceAfter=2)
NOTE = ParagraphStyle("note", parent=BODY, fontSize=9, leading=14, textColor=MUTED)
QUOTE = ParagraphStyle("quote", parent=BODY, fontSize=9.5, leading=15, textColor=MUTED,
                       leftIndent=10, rightIndent=6, spaceBefore=2, spaceAfter=2)
CODE = ParagraphStyle("code", fontName="YaHei", fontSize=8.6, leading=13, textColor=INK,
                      backColor=CODE_BG, borderPadding=(4, 5, 4, 5), leftIndent=6)
CELL = ParagraphStyle("cell", fontName="YaHei", fontSize=8.4, leading=12.5,
                      textColor=INK, wordWrap="CJK")
CELL_H = ParagraphStyle("cellh", fontName="Hei", fontSize=8.6, leading=12.5,
                        textColor=INK, wordWrap="CJK")


def inline(text: str) -> str:
    """行内标记：先转义，再换 <b> 与等宽。顺序不能反，否则会吃掉自己生成的标签。"""
    t = text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    t = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", t)
    t = re.sub(r"`([^`]+)`", r'<font color="#A33B2D">\1</font>', t)
    return t


def parse(md: str) -> list:
    """把 markdown 切成块，再逐块变成 flowable。"""
    lines = md.splitlines()
    flow: list = []
    i = 0
    n = len(lines)

    while i < n:
        line = lines[i]
        raw = line.rstrip()

        if not raw.strip():
            i += 1
            continue

        # 代码块
        if raw.startswith("```"):
            i += 1
            buf = []
            while i < n and not lines[i].startswith("```"):
                buf.append(lines[i])
                i += 1
            i += 1
            flow.append(Preformatted("\n".join(buf), CODE))
            flow.append(Spacer(1, 3))
            continue

        # 表格
        if raw.lstrip().startswith("|"):
            rows = []
            while i < n and lines[i].lstrip().startswith("|"):
                cells = [c.strip() for c in lines[i].strip().strip("|").split("|")]
                if not all(re.fullmatch(r":?-{2,}:?", c) for c in cells):
                    rows.append(cells)
                i += 1
            if rows:
                cols = max(len(r) for r in rows)
                rows = [r + [""] * (cols - len(r)) for r in rows]
                data = [[Paragraph(inline(c), CELL_H) for c in rows[0]]]
                data += [[Paragraph(inline(c), CELL) for c in r] for r in rows[1:]]
                width = A4[0] - 40 * mm
                # 首列窄一点：中文表格首列多是名词
                first = width * (0.20 if cols > 2 else 0.30)
                rest = (width - first) / (cols - 1) if cols > 1 else width
                widths = [first] + [rest] * (cols - 1)
                t = Table(data, colWidths=widths, repeatRows=1)
                t.setStyle(TableStyle([
                    ("BACKGROUND", (0, 0), (-1, 0), TH_BG),
                    ("GRID", (0, 0), (-1, -1), 0.4, LINE),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ("LEFTPADDING", (0, 0), (-1, -1), 4),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 4),
                    ("TOPPADDING", (0, 0), (-1, -1), 3),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
                ]))
                flow.append(t)
                flow.append(Spacer(1, 5))
            continue

        # 标题
        m = re.match(r"^(#{1,4})\s+(.*)$", raw)
        if m:
            level, text = len(m.group(1)), m.group(2).strip()
            flow.append(Paragraph(inline(text), {1: H1, 2: H2, 3: H3, 4: H4}[level]))
            i += 1
            continue

        # 引用
        if raw.lstrip().startswith(">"):
            buf = []
            while i < n and lines[i].lstrip().startswith(">"):
                buf.append(lines[i].lstrip()[1:].strip())
                i += 1
            # 引用块按行保留：实测输出是多行，合并成一段就丢掉了「两条」的形状
            flow.append(Paragraph("<br/>".join(inline(x) for x in buf), QUOTE))
            continue

        # 列表
        if re.match(r"^\s*[-*]\s+", raw):
            buf = []
            while i < n and re.match(r"^\s*[-*]\s+", lines[i]):
                buf.append(re.sub(r"^\s*[-*]\s+", "", lines[i]).strip())
                i += 1
            for item in buf:
                flow.append(Paragraph(inline(item), LI, bulletText="·"))
            flow.append(Spacer(1, 2))
            continue

        if re.match(r"^\s*\d+\.\s+", raw):
            buf = []
            while i < n and re.match(r"^\s*\d+\.\s+", lines[i]):
                idx = re.match(r"^\s*(\d+)\.\s+", lines[i]).group(1)
                buf.append((idx, re.sub(r"^\s*\d+\.\s+", "", lines[i]).strip()))
                i += 1
            for idx, item in buf:
                flow.append(Paragraph(inline(item), OL, bulletText=f"{idx}."))
            flow.append(Spacer(1, 2))
            continue

        # 分隔线
        if re.fullmatch(r"-{3,}", raw.strip()):
            flow.append(Spacer(1, 6))
            i += 1
            continue

        # 普通段落（连续非空行合并）
        buf = []
        while i < n and lines[i].strip() and not re.match(
            r"^(#{1,4}\s|\s*[-*]\s|\s*\d+\.\s|```|\||>)", lines[i]
        ):
            buf.append(lines[i].strip())
            i += 1
        if buf:
            flow.append(Paragraph(inline("".join(buf)), BODY))

    return flow


def build() -> int:
    md = SRC.read_text(encoding="utf-8")

    doc = BaseDocTemplate(
        str(OUT), pagesize=A4,
        leftMargin=20 * mm, rightMargin=20 * mm,
        topMargin=18 * mm, bottomMargin=16 * mm,
        title="论文工坊 · ThesisBench 技术文档",
        author="论文工坊 ThesisBench",
    )
    frame_w, frame_h = A4[0] - 40 * mm, A4[1] - 34 * mm

    def deco(canvas, doc_):
        canvas.saveState()
        canvas.setFont("YaHei", 7.5)
        canvas.setFillColor(MUTED)
        canvas.drawString(20 * mm, 10 * mm, "论文工坊 · ThesisBench　技术文档")
        canvas.drawRightString(A4[0] - 20 * mm, 10 * mm, f"{doc_.page}")
        canvas.setStrokeColor(LINE)
        canvas.setLineWidth(0.4)
        canvas.line(20 * mm, 13 * mm, A4[0] - 20 * mm, 13 * mm)
        canvas.restoreState()

    doc.addPageTemplates([
        PageTemplate(id="main", frames=[Frame(20 * mm, 16 * mm, frame_w, frame_h, id="f")], onPage=deco)
    ])
    doc.build(parse(md))

    try:
        import pypdfium2 as pdfium

        pages = len(pdfium.PdfDocument(str(OUT)))
    except Exception:
        # 兜底：PDF 里每个页面对象都带 /Type /Page
        pages = OUT.read_bytes().count(b"/Type /Page") - OUT.read_bytes().count(b"/Type /Pages")
    print(f"已生成：{OUT}　{pages} 页　{OUT.stat().st_size / 1024:.0f} KB")
    if pages > 30:
        print("⚠️ 超过 30 页上限，需要压缩：先删附录或合并表格")
    return pages


if __name__ == "__main__":
    sys.exit(0 if build() else 0)
