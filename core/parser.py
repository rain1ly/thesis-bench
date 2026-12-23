"""文档解析：把 docx 变成可直接检查的结构。

只做一件事——把「一堆段落」变成「章节树 + 元信息」。
不做任何判断，判断留给 checker.py。
"""

from __future__ import annotations

import re
from typing import IO

from docx import Document
from docx.oxml.ns import qn

from core.schemas import DocProfile, Paragraph, Section

# 章节标题形如：3.1 引言 / 3.5.2 主要数据表结构 / 2 系统设计
SECTION_RE = re.compile(r"^(\d+(?:\.\d+){0,2})\s*[、.．]?\s*(\S.{0,38})$")


def _as_heading(text: str) -> tuple[str, str] | None:
    """判断一个段落是不是章节标题。

    三重限制，避免把正文误判成标题：
    1. 长度不超过 40 字
    2. 不以句末标点结尾（标题不会是完整句子）
    3. 必须以章节编号开头，且编号后还有标题文字
    """
    if len(text) > 40 or text.endswith(("。", "；", "，", "：", "!", "？", ".", ";")):
        return None
    m = SECTION_RE.match(text)
    if not m:
        return None
    number, title = m.group(1), m.group(2).strip()
    if len(title) < 2:
        return None
    # 标题里出现这些，多半是正文里的序号列举
    if title.startswith(("、", "）", ")", "．")):
        return None
    return number, title


def _split_sections(paras: list[Paragraph]) -> list[Section]:
    marks: list[tuple[int, str, str]] = []
    for i, p in enumerate(paras):
        got = _as_heading(p.text)
        if got:
            marks.append((i, got[0], got[1]))

    sections: list[Section] = []
    for j, (idx, number, title) in enumerate(marks):
        end = marks[j + 1][0] if j + 1 < len(marks) else len(paras)
        body = [paras[k].text for k in range(idx + 1, end)]
        sections.append(Section(number=number, title=title, body=body))
    return sections


def _dom(counter: dict[str, int]) -> str:
    if not counter:
        return ""
    return max(counter.items(), key=lambda kv: (kv[1], kv[0]))[0]


def _east_asia_font(element) -> str:
    """从 rPr 里取中文字体（w:eastAsia 优先，其次 ascii）。"""
    if element is None:
        return ""
    rpr = element.rPr
    if rpr is None or rpr.rFonts is None:
        return ""
    return rpr.rFonts.get(qn("w:eastAsia")) or rpr.rFonts.get(qn("w:ascii")) or ""


def _is_heading_para(para) -> bool:
    style = (para.style.name if para.style is not None else "") or ""
    low = style.lower()
    if "heading" in low or "标题" in style:
        return True
    return bool(re.match(r"^第[一二三四五六七八九十百\d]+章", (para.text or "").strip()))


def _format_stats(doc) -> dict:
    """收集版式统计（#3 格式规则自定义）：正文字体/字号/行距众数 + 分布 + 标题 + 页边距。

    只记录文档里真实出现过的设置；没有显式设置的字号/字体在 docx 里是「继承样式」，
    这里拿不到就留空，检查器遇到空值跳过，不拿 Word 默认值冤枉文档。
    """
    body_font: dict[str, int] = {}
    body_size: dict[str, int] = {}
    body_lead: dict[str, int] = {}
    head_font: dict[str, int] = {}
    head_size: dict[str, int] = {}

    for p in doc.paragraphs:
        text = (p.text or "").strip()
        if not text:
            continue
        is_head = _is_heading_para(p)
        for r in p.runs:
            t = (r.text or "").strip()
            if not t:
                continue
            name = _east_asia_font(r._element) or r.font.name or ""
            if not name and p.style is not None:
                name = _east_asia_font(getattr(p.style, "element", None)) or (p.style.font.name or "")
            if name:
                bucket = head_font if is_head else body_font
                bucket[name] = bucket.get(name, 0) + len(t)
            size = r.font.size.pt if r.font.size else None
            if size is None and p.style is not None and p.style.font.size is not None:
                size = p.style.font.size.pt
            if size:
                key = f"{round(size, 1):g}"
                bucket_s = head_size if is_head else body_size
                bucket_s[key] = bucket_s.get(key, 0) + len(t)
        if not is_head:
            ls = p.paragraph_format.line_spacing
            if isinstance(ls, float):
                key = f"{round(ls, 2):g}"
                body_lead[key] = body_lead.get(key, 0) + len(text)

    # 段落没直接设行距时看 Normal 样式（大多数论文把 1.5 倍设在正文样式上）
    if not body_lead:
        try:
            nls = doc.styles["Normal"].paragraph_format.line_spacing
            if isinstance(nls, float):
                body_lead[f"{round(nls, 2):g}"] = max(1, sum(body_font.values()))
        except KeyError:
            pass

    margins: dict[str, float] = {}
    try:
        sec = doc.sections[0]
        for side in ("top", "bottom", "left", "right"):
            val = getattr(sec, f"{side}_margin", None)
            if val is not None:
                margins[side] = round(val.cm, 2)
    except (IndexError, AttributeError):
        pass

    def _top(counter: dict[str, int]) -> list[list]:
        rows = sorted(counter.items(), key=lambda kv: (-kv[1], kv[0]))[:4]
        return [[k, v] for k, v in rows]

    bf = _dom(body_font)
    bs = _dom(body_size)
    bl = _dom(body_lead)
    hf = _dom(head_font)
    hs = _dom(head_size)
    return {
        "body_font": bf,
        "body_size_pt": float(bs) if bs else None,
        "line_spacing": float(bl) if bl else None,
        "heading_font": hf,
        "heading_size_pt": float(hs) if hs else None,
        "margins": margins,
        "body_font_dist": _top(body_font),
        "body_size_dist": _top(body_size),
        "line_spacing_dist": _top(body_lead),
        "body_chars": sum(body_font.values()),
    }


def parse_docx(source: str | IO[bytes]) -> DocProfile:
    """解析 docx。source 可以是路径，也可以是上传得到的文件对象。"""
    doc = Document(source)

    paras: list[Paragraph] = []
    for i, p in enumerate(doc.paragraphs):
        text = p.text.strip()
        if text:
            paras.append(Paragraph(index=i, text=text, style=p.style.name))

    name = getattr(source, "name", None) or str(source)
    return DocProfile(
        filename=str(name).split("/")[-1].split("\\")[-1],
        paragraphs=paras,
        sections=_split_sections(paras),
        image_count=len(doc.inline_shapes),
        table_count=len(doc.tables),
        format_stats=_format_stats(doc),
    )
