"""格式规则自定义（#3）—— 本校/院系格式规范的解析、校验与描述。

背景：不同学校、院系的论文格式要求不一样（字体字号、行距、页边距……），
一套通用标准套所有人不成立。这里让老师上传本校的 Word 模板，
从模板里**确定性**读出格式基线（正文字体/字号/行距/页边距/标题字体字号），
存成一条可启用的「格式规范」；写作台检查时按当前启用的规范匹配。

边界：
- 只做能从模板里直接读出来的项，不猜没有写明的规则；读不到的项为 None，
  检查时跳过（宁可漏报，不可拿模板默认值冤枉学生）。
- 不调模型，同一份模板永远解析出同一组规则。
"""

from __future__ import annotations

import re
from io import BytesIO
from pathlib import Path
from typing import IO

from docx import Document
from docx.oxml.ns import qn

# 中文字号名 → 磅值（用于把 12.0 显示成「小四」）
PT_NAMES = {
    42: "初号", 36: "小初", 26: "一号", 24: "小一", 22: "二号", 18: "小二",
    16: "三号", 15: "小三", 14: "四号", 12: "小四", 10.5: "五号", 9: "小五",
    7.5: "六号", 6.5: "小六",
}

MARGIN_SIDES = ("top", "bottom", "left", "right")
MARGIN_LABELS = {"top": "上边距", "bottom": "下边距", "left": "左边距", "right": "右边距"}

_HEADING_TEXT_RE = re.compile(r"^第[一二三四五六七八九十百\d]+章")
_HEADING_STYLE_HINTS = ("heading", "标题")


def fmt_pt(pt: float) -> str:
    """12.0 → '12pt（小四）'；找不到中文名就只写磅值。"""
    name = PT_NAMES.get(round(float(pt), 1))
    return f"{float(pt):g}pt（{name}）" if name else f"{float(pt):g}pt"


def _num(value: object, key: str, lo: float, hi: float) -> float:
    try:
        v = float(value)  # type: ignore[arg-type]
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{key} 须为数字") from exc
    if not (lo <= v <= hi):
        raise ValueError(f"{key} 超出合理范围（{lo:g}–{hi:g}）：{v:g}")
    return round(v, 2)


def normalize_rules(raw: dict) -> dict:
    """校验并规范化一组格式规则；非法值抛 ValueError。

    允许的键：body_font / body_size_pt / line_spacing / heading_font /
    heading_size_pt / margins{top,bottom,left,right}（单位 cm）。
    空值/None 直接丢掉（= 不检查该项）。
    """
    if not isinstance(raw, dict):
        raise ValueError("规则须为字典")
    out: dict = {}
    for key, label, lo, hi in (
        ("body_size_pt", "正文字号", 5, 72),
        ("heading_size_pt", "标题字号", 5, 72),
    ):
        v = raw.get(key)
        if v not in (None, ""):
            out[key] = _num(v, label, lo, hi)
    v = raw.get("line_spacing")
    if v not in (None, ""):
        out["line_spacing"] = _num(v, "行距", 0.8, 4.0)
    for key, label in (("body_font", "正文字体"), ("heading_font", "标题字体")):
        v = (raw.get(key) or "").strip() if isinstance(raw.get(key), str) else ""
        if v:
            out[key] = v
    margins = raw.get("margins") or {}
    if isinstance(margins, dict):
        cleaned = {}
        for side in MARGIN_SIDES:
            v = margins.get(side)
            if v not in (None, ""):
                cleaned[side] = _num(v, MARGIN_LABELS[side], 0.5, 10)
        if cleaned:
            out["margins"] = cleaned
    return out


# ---------------------------------------------------------------- 模板解析
def _east_asia_font(element) -> str:
    """从 rPr 里取中文字体（w:eastAsia 优先，其次 ascii）。"""
    if element is None:
        return ""
    rpr = element.rPr
    if rpr is None or rpr.rFonts is None:
        return ""
    return rpr.rFonts.get(qn("w:eastAsia")) or rpr.rFonts.get(qn("w:ascii")) or ""


def _dom(counter: dict[str, int]) -> str:
    if not counter:
        return ""
    return max(counter.items(), key=lambda kv: (kv[1], kv[0]))[0]


def _is_heading_para(para) -> bool:
    style = (para.style.name if para.style is not None else "") or ""
    low = style.lower()
    if any(h in low for h in _HEADING_STYLE_HINTS):
        return True
    return bool(_HEADING_TEXT_RE.match((para.text or "").strip()))


def parse_template(source: str | Path | bytes | bytearray | IO[bytes]) -> dict:
    """从 Word 模板里确定性读出格式基线（规则 dict）。

    读不到的项为 None/缺省，不编造。整份模板一项都读不出来时报 ValueError。
    """
    if isinstance(source, (bytes, bytearray)):
        doc = Document(BytesIO(bytes(source)))
    elif isinstance(source, (str, Path)):
        doc = Document(str(source))
    else:
        doc = Document(source)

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
            name = _east_asia_font(r._element)
            if not name:
                name = r.font.name or _east_asia_font(getattr(p.style, "element", None))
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

    # 兜底：模板正文没直接设字体/字号时看 Normal 样式
    try:
        normal = doc.styles["Normal"]
        if not body_font:
            nf = _east_asia_font(normal.element) or (normal.font.name or "")
            if nf:
                body_font[nf] = max(1, len(doc.paragraphs))
        if not body_size and normal.font.size:
            body_size[f"{round(normal.font.size.pt, 1):g}"] = max(1, len(doc.paragraphs))
        if not body_lead:
            nls = normal.paragraph_format.line_spacing
            if isinstance(nls, float):
                body_lead[f"{round(nls, 2):g}"] = max(1, len(doc.paragraphs))
    except KeyError:
        pass

    margins: dict[str, float] = {}
    try:
        sec = doc.sections[0]
        for side in MARGIN_SIDES:
            val = getattr(sec, f"{side}_margin", None)
            if val is not None:
                margins[side] = round(val.cm, 2)
    except (IndexError, AttributeError):
        pass

    raw: dict = {
        "body_font": _dom(body_font) or None,
        "body_size_pt": _dom(body_size) or None,
        "line_spacing": _dom(body_lead) or None,
        "heading_font": _dom(head_font) or None,
        "heading_size_pt": _dom(head_size) or None,
        "margins": margins or None,
    }
    rules = normalize_rules(raw)
    if not rules:
        raise ValueError(
            "模板里没有读出任何可用的格式规则（字体、字号、行距、页边距都没写明）——"
            "请换一份带正文样式的 Word 模板"
        )
    return rules


def rules_summary(rules: dict) -> list[tuple[str, str]]:
    """把规则 dict 变成界面可读的 [(项目, 值)] 列表。"""
    rows: list[tuple[str, str]] = []
    if rules.get("body_font"):
        rows.append(("正文字体", rules["body_font"]))
    if rules.get("body_size_pt") is not None:
        rows.append(("正文字号", fmt_pt(rules["body_size_pt"])))
    if rules.get("line_spacing") is not None:
        rows.append(("行距", f"{float(rules['line_spacing']):g} 倍"))
    if rules.get("heading_font"):
        rows.append(("标题字体", rules["heading_font"]))
    if rules.get("heading_size_pt") is not None:
        rows.append(("标题字号", fmt_pt(rules["heading_size_pt"])))
    margins = rules.get("margins") or {}
    if margins:
        parts = [
            f"{MARGIN_LABELS[s][:1]}{margins[s]:g}"
            for s in MARGIN_SIDES
            if s in margins
        ]
        rows.append(("页边距", "　".join(parts) + " cm"))
    return rows
