from __future__ import annotations

import base64
import logging
import os
import re
import tempfile
from io import BytesIO
from pathlib import Path

from bs4 import BeautifulSoup, NavigableString, Tag
from docx import Document as DocxDocument
from docx.enum.section import WD_SECTION_START
from docx.enum.text import WD_PARAGRAPH_ALIGNMENT, WD_TAB_ALIGNMENT
from docx.oxml.ns import qn
from docx.oxml import OxmlElement
from docx.shared import Cm, Pt, RGBColor
from lxml import etree

from app.core.config import settings
from app.services.image_utils import VECTOR_IMAGE_EXTS, placeholder_png, vector_to_png

logger = logging.getLogger(__name__)

TEMPLATE_PATH = Path(__file__).parent.parent / \
    "templates" / "docx" / "standard_gov.docx"

# Government document formatting constants (GB/T 9704)
BODY_FONT = "仿宋_GB2312"
BODY_SIZE_PT = 16.0

TITLE_FONT = "长城小标宋体A"
TITLE_SIZE_PT = 22.0
# 发文机关标志（红头）默认大字号
ORG_MARK_SIZE_PT = 30.0

HEADING2_FONT = "黑体"
HEADING3_FONT = "楷体_GB2312"
HEADING4_FONT = "仿宋_GB2312"
HEADING_SIZE_PT = 16.0

LINE_SPACING_PT = 28.0

# HTML data-align → Word 段落对齐（图片 figure 与图片行共用）
_ALIGNMENT_MAP = {
    "left": WD_PARAGRAPH_ALIGNMENT.LEFT,
    "center": WD_PARAGRAPH_ALIGNMENT.CENTER,
    "right": WD_PARAGRAPH_ALIGNMENT.RIGHT,
}

# Chinese ideographic numbering lookup
DEFAULT_NUMBERING_FORMATS: dict[int, str] = {
    2: "cjk-comma",
    3: "cjk-paren",
    4: "arabic-period",
    5: "arabic-paren",
}


def derive_numbering_formats(format_rules: dict | None) -> dict[int, str]:
    """从文档 metadata.format_rules 推导 h2-h5 编号格式（缺省回落 GB/T 默认）。

    与前端 headingNumbering.numberingConfigFromRules 同口径——此前 docx 导出
    硬编码 GB/T 编号，模板选「无编号」导出仍带号，与编辑器/大纲/打印不一致。
    """
    fmts = dict(DEFAULT_NUMBERING_FORMATS)
    if isinstance(format_rules, dict):
        for level in (2, 3, 4, 5):
            section = format_rules.get(f"h{level}")
            value = section.get("numbering") if isinstance(section, dict) else None
            if value:
                fmts[level] = str(value)
    return fmts


# GB/T 9704 导出默认字体/行距（无 format_rules 可推导时的回落值）
_GBT_FONT_DEFAULTS: dict = {
    "title_font": TITLE_FONT,
    "title_size": TITLE_SIZE_PT,
    "h2_font": HEADING2_FONT,
    "h2_size": HEADING_SIZE_PT,
    "h3_font": HEADING3_FONT,
    "h3_size": HEADING_SIZE_PT,
    "h4_font": HEADING4_FONT,
    "h4_size": HEADING_SIZE_PT,
    "h5_font": HEADING4_FONT,
    "h5_size": HEADING_SIZE_PT,
    "heading_size": HEADING_SIZE_PT,
    "body_font": BODY_FONT,
    "body_size": BODY_SIZE_PT,
    # 行距（磅）：固定值
    "line_spacing": LINE_SPACING_PT,
}


def _first_font_family(stack) -> str | None:
    """取 CSS 字体栈的首选字体（导出 run.font.name 只需要一个字体名）。"""
    if not stack:
        return None
    first = re.split(r"[,，]", str(stack).strip())[0].strip().strip("'\" ")
    return first or None


def _parse_size_pt(value) -> float | None:
    if value is None:
        return None
    m = re.search(r"([\d.]+)", str(value))
    return float(m.group(1)) if m else None


def derive_font_defaults(format_rules: dict | None) -> dict:
    """从文档 metadata.format_rules 推导导出字体/字号/行距默认。

    与 derive_numbering_formats 同口径：通用写作文档在编辑器应用商务风
    模板后，未携带 inline style 的段落（用户新敲的段、列表项、表格单元
    格）导出也跟随模板，而不是回落 GB/T 仿宋。行距支持固定值（'28pt'）
    与倍数（'1.5'，按正文字号折算）。返回空 dict 表示无可推导规则。
    """
    fonts: dict = {}
    if not isinstance(format_rules, dict):
        return fonts

    def pick(section: str, key: str):
        sec = format_rules.get(section)
        return sec.get(key) if isinstance(sec, dict) else None

    mapping = {
        "title_font": _first_font_family(pick("h1", "fontFamily")),
        "title_size": _parse_size_pt(pick("h1", "fontSize")),
        "h2_font": _first_font_family(pick("h2", "fontFamily")),
        "h2_size": _parse_size_pt(pick("h2", "fontSize")),
        "h3_font": _first_font_family(pick("h3", "fontFamily")),
        "h3_size": _parse_size_pt(pick("h3", "fontSize")),
        "h4_font": _first_font_family(pick("h4", "fontFamily")),
        "h4_size": _parse_size_pt(pick("h4", "fontSize")),
        "h5_font": _first_font_family(pick("h5", "fontFamily")),
        "h5_size": _parse_size_pt(pick("h5", "fontSize")),
        "body_font": _first_font_family(pick("p", "fontFamily")),
        "body_size": _parse_size_pt(pick("p", "fontSize")),
    }
    for key, value in mapping.items():
        if value:
            fonts[key] = value

    lh = pick("p", "lineHeight")
    if lh is not None:
        m = re.fullmatch(r"\s*([\d.]+)\s*(pt)?\s*", str(lh))
        if m:
            v = float(m.group(1))
            if m.group(2):
                fonts["line_spacing"] = v
            else:
                # 倍数行距：同时保留原始倍数（line_spacing_multiple），convert()
                # 探测到正文实际字号（导入物化的 inline 字号）时可重折算——
                # 此处按 16pt 兜底折算对 12pt 正文虚高 33%
                body_size = fonts.get("body_size", BODY_SIZE_PT)
                fonts["line_spacing"] = round(body_size * v, 1)
                fonts["line_spacing_multiple"] = v
    return fonts


# Chinese ideographic numbering lookup
_CJK_DIGITS = ["〇", "一", "二", "三", "四", "五", "六", "七", "八", "九"]


def _cjk_number(n: int) -> str:
    """Convert integer to Chinese ideographic number string（通用进制法，
    「三十」以上不再混排阿拉伯数字：第 31 个标题 → 三十一）。"""
    if not 0 <= n < 100:
        return str(n)
    if n < 10:
        return _CJK_DIGITS[n]
    if n < 20:
        return "十" + (_CJK_DIGITS[n % 10] if n % 10 else "")
    tens, ones = divmod(n, 10)
    return _CJK_DIGITS[tens] + "十" + (_CJK_DIGITS[ones] if ones else "")


class DocxExportService:
    """Convert editor HTML to DOCX with government document formatting.

    Supports: h1-h5 (with auto-numbering), p, ul/ol/li, table/tr/td,
    img (base64), bold, italic, underline, strikethrough, color, font-size.
    """

    def __init__(self):
        # Auto-numbering counters (reset per export)
        self._h2_counter = 0
        self._h3_counter = 0
        self._h4_counter = 0
        self._h5_counter = 0
        # 连续编号模式（convert 的 numbering_mode 参数置 True）
        self._numbering_continue = False
        # 各级编号格式（convert 的 numbering_formats 参数；缺省 GB/T）
        self._numbering_formats: dict[int, str] = dict(DEFAULT_NUMBERING_FORMATS)
        # 列表编号 abstractNum 缓存（ol/ul → abstractNumId）
        self._list_abstract_ids: dict[str, int] = {}
        # 字体/字号/行距默认（convert 的 font_defaults 参数覆盖；缺省 GB/T）
        self._fonts: dict = dict(_GBT_FONT_DEFAULTS)
        self._page_layout = self._default_page_layout()
        self._active_section_id = "section-1"

    def convert(
        self,
        html: str,
        watermark: str | None = None,
        include_track_changes: bool = False,
        comments: list[dict] | None = None,
        page_layout: dict | None = None,
        page_margins: dict | None = None,
        numbering_mode: str = "restart",
        numbering_formats: dict[int, str] | None = None,
        font_defaults: dict | None = None,
    ) -> bytes:
        self._include_track_changes = include_track_changes
        # 编号模式：continue = 低层计数不随高层重置（与编辑态 computeHeadingNumbering 对齐）
        self._numbering_continue = numbering_mode == "continue"
        # 编号格式：模板 format_rules 推导（derive_numbering_formats），与
        # 编辑器正文 CSS / 大纲 / 打印同一份口径
        if numbering_formats:
            self._numbering_formats = numbering_formats
        else:
            self._numbering_formats = dict(DEFAULT_NUMBERING_FORMATS)
        # 字体默认：模板 format_rules 推导（derive_font_defaults），
        # 通用写作文档导出跟随其排版模板而非 GB/T 仿宋
        self._fonts = {**_GBT_FONT_DEFAULTS, **(font_defaults or {})}
        # 行距兜底字号探测：font_defaults 未带正文字号且行距是倍数折算时，
        # 从导入物化的 inline 字号统计正文主导字号重折算——按 GB/T 16pt 兜底
        # 对 12pt 正文行距虚高 33%
        multiple = self._fonts.get("line_spacing_multiple")
        if multiple and "body_size" not in (font_defaults or {}):
            probed = self._probe_inline_body_size(html)
            if probed:
                self._fonts["body_size"] = probed
                self._fonts["line_spacing"] = round(probed * multiple, 1)
        # 修订标记 w:id 全文档递增（每次导出重置）
        self._track_change_id = 0
        # 批注：cid -> 序号，遇到锚点时懒分配；仅被正文引用的批注才写入 comments.xml
        self._comment_defs = {str(c.get("id")): c for c in (comments or [])}
        self._comment_num_map: dict[str, int] = {}
        self._comment_order: list[str] = []
        self._page_layout = self._normalize_page_layout(page_layout)
        self._page_margins = page_margins if isinstance(page_margins, dict) else None
        self._active_section_id = self._page_layout["sections"][0]["id"]
        if TEMPLATE_PATH.exists():
            doc = DocxDocument(str(TEMPLATE_PATH))
            # Remove placeholder paragraphs from template
            for p in list(doc.paragraphs):
                if not p.text.strip():
                    try:
                        doc.element.body.remove(p._element)
                    except Exception:
                        pass
        else:
            doc = DocxDocument()
            self._setup_page(doc, page_margins)

        self._apply_section_layout(doc, doc.sections[0], self._active_section_id)

        soup = BeautifulSoup(html, "html.parser")

        for element in soup.children:
            if isinstance(element, NavigableString):
                text = str(element).strip()
                if text:
                    self._add_paragraph(doc, "p", text)
            elif isinstance(element, Tag):
                self._process_tag(doc, element)

        if watermark:
            self._add_watermark(doc, watermark)
        buf = BytesIO()
        doc.save(buf)
        data = buf.getvalue()
        if self._comment_order:
            data = self._inject_comments(data)
        return data

    def _add_watermark(self, doc: DocxDocument, text: str) -> None:
        """在 header 注入平铺对角文字水印（多个小 VML shape 网格平铺，对齐前端预览）；失败则回退 header 段落文字。"""
        import logging

        try:
            section = doc.sections[0]
            header = section.header
            header.is_linked_to_previous = False
            safe = text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")

            # A4 页面约 595pt × 842pt；按前端 tile(440×280px ≈ 330×210pt) 密度平铺 2 列 × 4 行
            # WordArt 文字会拉伸填满 shape，高度即字高：取 18pt 贴近前端 22px 的观感；
            # 宽度按字符数估算（中文 1em、ASCII 0.55em），避免不同长度文字被拉伸或压扁
            shape_h = 18
            em = sum(1.0 if ord(ch) > 0x2E7F else 0.55 for ch in text)
            shape_w = max(60, int(shape_h * em))
            cols = [60, 350]
            rows = [60, 270, 480, 690]
            shapes = []
            idx = 0
            for top in rows:
                for left in cols:
                    idx += 1
                    shapes.append(
                        '<w:r><w:pict>'
                        f'<v:shape id="WaterMark{idx}" type="#_x0000_t136"'
                        f' style="position:absolute;margin-left:{left}pt;margin-top:{top}pt;'
                        f'width:{shape_w}pt;height:{shape_h}pt;rotation:-30;z-index:-251654144;'
                        'mso-position-horizontal-relative:page;mso-position-vertical-relative:page"'
                        ' fillcolor="#c0c0c0" stroked="f">'
                        '<v:fill opacity=".5"/>'
                        "<v:textpath style=\"font-family:'宋体';font-size:1pt\""
                        f' string="{safe}"/>'
                        "</v:shape></w:pict></w:r>"
                    )
            vml = (
                '<w:p xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'
                ' xmlns:v="urn:schemas-microsoft-com:vml"'
                ' xmlns:o="urn:schemas-microsoft-com:office:office"'
                ' xmlns:w10="urn:schemas-microsoft-com:office:word">'
                + "".join(shapes)
                + "</w:p>"
            )
            from lxml import etree

            header._element.append(etree.fromstring(vml))
        except Exception as e:
            logging.getLogger(__name__).warning("VML watermark failed, fallback to header text: %s", e)
            try:
                p = header.paragraphs[0] if header.paragraphs else header.add_paragraph()
                p.text = text
            except Exception:
                pass

    def _process_tag(self, doc: DocxDocument, tag: Tag):
        tag_name = tag.name.lower() if tag.name else ""

        if tag.get("data-gov-page-break"):
            self._add_flow_break(doc, page_section=tag.get("data-gov-break-kind") == "page-section", section_id=tag.get("data-gov-section-id"), section_break=False)
            return

        if tag.get("data-gov-section-break"):
            self._add_flow_break(doc, page_section=False, section_id=tag.get("data-gov-section-id"), section_break=True)
            return

        if tag_name in ("h1", "h2", "h3", "h4", "h5"):
            inner_html = self._get_inner_html(tag)
            if not inner_html.strip():
                return
            self._add_paragraph(doc, tag_name, inner_html, tag)

        elif tag_name == "p":
            inner_html = self._get_inner_html(tag)
            if not inner_html.strip():
                # 空段落 = 原文的排版空行，保留（round-trip 段落数一致）；
                # 行距同样读自身 line-height（倍数按段落字号折算）——用文种
                # 默认会让空行高度与原文不一致
                para = doc.add_paragraph()
                pf = para.paragraph_format
                style = tag.get("style", "") if tag is not None else ""
                lh_m = re.search(r'line-height:\s*([\d.]+)\s*(pt|px)?\s*[;"]', style + '"')
                lh_pt = None
                if lh_m:
                    lh_v = float(lh_m.group(1))
                    if lh_m.group(2) == "px":
                        lh_pt = round(lh_v * 0.75, 1)
                    elif lh_m.group(2) == "pt":
                        lh_pt = lh_v
                    else:
                        fs_m = re.search(r'font-size:\s*([\d.]+)\s*(pt|px)?', style)
                        fs_v = float(fs_m.group(1)) if fs_m else self._fsize("body_size")
                        if fs_m and fs_m.group(2) == "px":
                            fs_v = round(fs_v * 0.75, 2)
                        lh_pt = round(fs_v * lh_v, 1)
                pf.line_spacing = Pt(lh_pt if lh_pt is not None else self._fonts.get("line_spacing", LINE_SPACING_PT))
                return
            self._add_paragraph(doc, "p", inner_html, tag)

        elif tag_name in ("ul", "ol"):
            list_type = "ul" if tag_name == "ul" else "ol"
            # 每个列表一个独立 num 实例：多组列表各自从 1 起（round-trip 保真）
            # <ol start="n">（编辑器跨页拆分的续号列表）：用 startOverride 延续编号
            start_val = None
            if list_type == "ol":
                try:
                    parsed = int(str(tag.get("start") or "").strip())
                    start_val = parsed if parsed > 1 else None
                except ValueError:
                    start_val = None
            # 项目符号字符（导入自 Wingdings ✓ 等）：写回 lvlText 原字符
            marker = None
            if list_type == "ul":
                m = re.search(r"list-style-type:\s*'([^']+)'", tag.get("style") or "")
                if m and m.group(1):
                    marker = m.group(1)
            # 公文多级列表（编辑器 gov-ml 类）：同一编号实例四层 lvlText，导出后仍是 Word 列表对象
            gov_ml = list_type == "ol" and "gov-ml" in (tag.get("class") or "")
            if gov_ml:
                gov_abs = self._ensure_gov_ml_abstract(doc)
                num_id = self._new_list_instance(doc, gov_abs, start_val) if gov_abs is not None else None
                for li in tag.find_all("li", recursive=False):
                    self._add_list_item(doc, li, num_id, gov_ml=True)
                return
            abs_id = self._ensure_list_abstract(doc, list_type, marker)
            num_id = self._new_list_instance(doc, abs_id, start_val) if abs_id is not None else None
            for li in tag.find_all("li", recursive=False):
                self._add_list_item(doc, li, num_id)

        elif tag_name == "table":
            self._add_table(doc, tag)

        elif tag_name == "img":
            self._add_image(doc, tag)

        elif tag_name == "figcaption":
            # 图题（题注）：默认五号黑体居中，DOM 顺序天然保证在图片前/后；
            # data-caption-font/size/bold/italic 为用户自定义的题注格式
            text = tag.get_text().strip()
            if text:
                cap = doc.add_paragraph()
                cap.alignment = WD_PARAGRAPH_ALIGNMENT.CENTER
                run = cap.add_run(text)
                size_str = tag.get("data-caption-size") or ""
                try:
                    size_pt = float(size_str.replace("pt", "").strip()) if size_str else 10.5
                except ValueError:
                    size_pt = 10.5
                self._set_run_font(run, tag.get("data-caption-font") or "黑体", size_pt)
                if tag.get("data-caption-bold") == "true":
                    run.bold = True
                if tag.get("data-caption-italic") == "true":
                    run.italic = True

        elif tag_name == "span" and tag.find(["figure", "img", "table"]):
            # 修订留痕的 mark span：包裹块级对象（图片/表格）时必须递归，
            # 否则走文本兜底取不到文本会把整个图片丢弃
            for child in tag.children:
                if isinstance(child, Tag):
                    self._process_tag(doc, child)
                elif isinstance(child, NavigableString):
                    text = str(child).strip()
                    if text:
                        self._add_paragraph(doc, "p", text)

        elif tag_name == "div" and tag.get("data-image-row"):
            # 图片行：无边框表格承载，一图一列，题注落在各自图片正下方。
            # 不能用同段内联图片：Word 的行宽取整与编辑器不同，临界宽度下
            # 图片会掉到第二行，且题注只能整行后补、无法跟随各自图片。
            figures = tag.find_all("figure", recursive=False)
            if figures:
                self._add_image_row_table(doc, tag, figures)
            else:
                imgs = tag.find_all("img")
                if imgs:
                    para = doc.add_paragraph()
                    para.alignment = _ALIGNMENT_MAP.get(tag.get("data-align") or "center", WD_PARAGRAPH_ALIGNMENT.CENTER)
                    for img in imgs:
                        self._add_inline_image(para, img)
                    for cap in tag.find_all("figcaption"):
                        self._process_tag(doc, cap)

        elif tag_name in ("div", "section", "article", "header", "footer", "main", "figure"):
            # Recurse into container elements.
            # figure 必须递归：编辑器插图（GovImage）渲染为 <figure><img>+<figcaption>，
            # 若走兜底分支取纯文本，无文本时图片会被整体丢弃。
            for child in tag.children:
                if isinstance(child, Tag):
                    self._process_tag(doc, child)
                elif isinstance(child, NavigableString):
                    text = str(child).strip()
                    if text:
                        self._add_paragraph(doc, "p", text)

        else:
            text = tag.get_text().strip()
            if text:
                self._add_paragraph(doc, "p", self._get_inner_html(tag))

    def _format_number(self, fmt: str, n: int) -> str:
        """按编号格式生成序号串（none = 无编号，返回空）。"""
        if fmt == "cjk-comma":
            return f"{_cjk_number(n)}、"
        if fmt == "cjk-paren":
            return f"（{_cjk_number(n)}）"
        if fmt == "arabic-period":
            return f"{n}."
        if fmt == "arabic-paren":
            return f"（{n}）"
        if fmt == "zh-chapter":
            return f"第{_cjk_number(n)}章　"
        if fmt == "zh-article":
            return f"第{_cjk_number(n)}条　"
        return ""

    def _get_numbering_prefix(self, tag_type: str) -> str:
        """Generate auto-numbering prefix based on heading level and counters.

        计数推进/重置与格式渲染分离：restart 模式低层计数随高层重置，
        continue 模式不重置；序号串按 _numbering_formats 的模板格式生成
        （此前硬编码 GB/T，与编辑器/大纲/打印不一致）。
        """
        if tag_type == "h2":
            self._h2_counter += 1
            if not self._numbering_continue:
                self._h3_counter = 0
                self._h4_counter = 0
                self._h5_counter = 0
            counter, level = self._h2_counter, 2
        elif tag_type == "h3":
            self._h3_counter += 1
            if not self._numbering_continue:
                self._h4_counter = 0
                self._h5_counter = 0
            counter, level = self._h3_counter, 3
        elif tag_type == "h4":
            self._h4_counter += 1
            if not self._numbering_continue:
                self._h5_counter = 0
            counter, level = self._h4_counter, 4
        elif tag_type == "h5":
            self._h5_counter += 1
            counter, level = self._h5_counter, 5
        else:
            return ""
        return self._format_number(self._numbering_formats.get(level, "cjk-comma"), counter)

    @staticmethod
    def _probe_inline_body_size(html: str) -> float | None:
        """从 HTML inline 字号统计正文主导字号（众数）。

        导入管线把规则物化为块级 inline 样式，正文段数量占优、标题个数少，
        众数即正文字号；剔除 >18pt 的标题/红头候选。无 inline 字号返回 None。"""
        from collections import Counter

        sizes = re.findall(r"font-size:\s*([\d.]+)pt", html or "")
        values = [float(s) for s in sizes if 0 < float(s) <= 18]
        if not values:
            return None
        return Counter(values).most_common(1)[0][0]

    def _font(self, key: str) -> str:
        """导出用字体名（font_defaults 缺项回落 GB/T 常量）。"""
        return self._fonts.get(key) or _GBT_FONT_DEFAULTS[key]

    def _fsize(self, key: str) -> float:
        """导出用字号；标题级缺项时回落通用标题字号。"""
        value = self._fonts.get(key)
        if value is None and key not in ("title_size", "body_size"):
            value = self._fonts.get("heading_size")
        return float(value if value is not None else _GBT_FONT_DEFAULTS.get(key, HEADING_SIZE_PT))

    def _add_paragraph(self, doc: DocxDocument, tag_type: str, inner_html: str, tag: Tag | None = None):
        para = doc.add_paragraph()

        # Determine font and formatting
        outline_level = None  # 0=h1, 1=h2, etc.
        if tag_type == "h1":
            font_name = self._font("title_font")
            font_size = self._fsize("title_size")
            align_center = True
            indent = False
            prefix = ""
            outline_level = 0
        elif tag_type == "h2":
            font_name = self._font("h2_font")
            font_size = self._fsize("h2_size")
            align_center = False
            indent = False
            prefix = self._get_numbering_prefix("h2")
            outline_level = 1
        elif tag_type == "h3":
            font_name = self._font("h3_font")
            font_size = self._fsize("h3_size")
            align_center = False
            indent = False
            prefix = self._get_numbering_prefix("h3")
            outline_level = 2
        elif tag_type == "h4":
            font_name = self._font("h4_font")
            font_size = self._fsize("h4_size")
            align_center = False
            indent = False
            prefix = self._get_numbering_prefix("h4")
            outline_level = 3
        elif tag_type == "h5":
            font_name = self._font("h5_font")
            font_size = self._fsize("h5_size")
            align_center = False
            indent = False
            prefix = self._get_numbering_prefix("h5")
            outline_level = 4
        else:
            font_name = self._font("body_font")
            font_size = self._fsize("body_size")
            align_center = False
            indent = True
            prefix = ""

        # 公文版头/版记要素段（data-gov-role）：按 GB/T 9704 版头/版记规格渲染
        gov_role = str(tag.get("data-gov-role") or "") if tag is not None else ""
        if gov_role:
            align_center = False
            indent = False
            if gov_role == "org":
                # 发文机关标志：红色小标宋大字居中
                font_name, font_size, align_center = TITLE_FONT, ORG_MARK_SIZE_PT, True
            elif gov_role in ("secret", "urgent"):
                # 密级顶标 / 紧急程度：3号黑体
                font_name, font_size = HEADING2_FONT, HEADING_SIZE_PT
            elif gov_role in ("docno", "signer", "redline"):
                # 发文字号 / 签发人 / 红色分隔线：3号仿宋
                font_name, font_size = BODY_FONT, HEADING_SIZE_PT
            elif gov_role in ("copyto", "printinfo", "blackline"):
                # 版记：4号仿宋
                font_name, font_size = BODY_FONT, 14.0

        # 用户在线上改的字体/字号优先于文种默认（h1-h5/p 标签的 inline style）
        line_spacing: float | None = None
        line_spacing_multiple: float | None = None
        block_color: str | None = None
        block_bold = False
        if tag is not None:
            style = tag.get("style", "")
            # 块级颜色/加粗作为 run 默认：导入把样式级格式物化在 run span 上，
            # 用户新敲的文字没有 span，落块级默认才不至黑体直在一色标题里
            color_m = re.search(r"(?<![-\w])color:\s*([^;]+)", style)
            if color_m:
                block_color = self._css_color_to_hex(color_m.group(1))
            weight_m = re.search(r"font-weight:\s*(bold|normal|[1-9]\d{2})\b", style, re.IGNORECASE)
            if weight_m:
                weight_value = weight_m.group(1).lower()
                block_bold = weight_value == "bold" or (weight_value.isdigit() and int(weight_value) >= 600)
            ff = self._extract_font_family(style)
            if ff:
                font_name = ff
            size_m = re.search(r'font-size:\s*([\d.]+)\s*(pt|px)?', style)
            if size_m:
                # 编辑器保存的 html 字号可能是 px（CSSOM 归一）：px→pt ×0.75
                font_size = float(size_m.group(1))
                if size_m.group(2) == "px":
                    font_size = round(font_size * 0.75, 2)
            # inline line-height：'28pt' 固定值 / '1.5' 倍数（按本段字号折算）/ px（×0.75 折磅）
            lh_m = re.search(r'line-height:\s*([\d.]+)\s*(pt|px)?\s*[;"]', (style or "") + '"')
            if lh_m:
                lh_v = float(lh_m.group(1))
                if lh_m.group(2) == "px":
                    line_spacing = round(lh_v * 0.75, 1)
                elif lh_m.group(2) == "pt":
                    line_spacing = lh_v
                else:
                    # 倍数行距按 MULTIPLE 语义导出（裸 float 即倍数），随行内
                    # 内容自动伸缩：此前折算固定磅值落 exact，行内大图/上下标
                    # 一律被裁切
                    line_spacing_multiple = lh_v

        # Apply heading style FIRST (for WPS outline), then override formatting
        if outline_level is not None:
            self._set_heading_style(doc, para, outline_level)
            self._set_outline_level(para, outline_level)

        # Direct paragraph formatting (overrides style)
        pf = para.paragraph_format
        if line_spacing_multiple is not None:
            pf.line_spacing = line_spacing_multiple
        else:
            pf.line_spacing = Pt(line_spacing if line_spacing is not None
                                 else self._fonts.get("line_spacing", LINE_SPACING_PT))
        pf.space_before = Pt(0)
        pf.space_after = Pt(0)
        pf.left_indent = Pt(0)
        pf.first_line_indent = Pt(font_size * 2) if indent else Pt(0)
        if align_center:
            para.alignment = WD_PARAGRAPH_ALIGNMENT.CENTER
        # 段落级 text-align（来自编辑器 TextAlign 扩展 <p style="text-align:...">）覆盖默认对齐
        if tag is not None:
            p_style = tag.get("style", "")
            ta_m = re.search(r'text-align:\s*(left|center|right|justify)', p_style)
            if ta_m:
                _align_map = {
                    "left": WD_PARAGRAPH_ALIGNMENT.LEFT,
                    "center": WD_PARAGRAPH_ALIGNMENT.CENTER,
                    "right": WD_PARAGRAPH_ALIGNMENT.RIGHT,
                    "justify": WD_PARAGRAPH_ALIGNMENT.JUSTIFY,
                }
                para.alignment = _align_map.get(ta_m.group(1), para.alignment)
                # 分散对齐（导入侧 text-align-last:justify ↔ w:jc="distribute"）：
                # 公文成文日期署名的两端撑满，只写 justify 末行左聚、与原文不符
                if ta_m.group(1) == "justify" and re.search(r"text-align-last:\s*justify", p_style):
                    jc = para._p.get_or_add_pPr().find(qn("w:jc"))
                    if jc is not None:
                        jc.set(qn("w:val"), "distribute")

        # 版头/版记角色的对齐与分隔线
        if gov_role == "urgent":
            para.alignment = WD_PARAGRAPH_ALIGNMENT.RIGHT
        elif gov_role == "signer":
            # 签发人居右空一字（上行文）
            para.alignment = WD_PARAGRAPH_ALIGNMENT.RIGHT
            pf.right_indent = Pt(HEADING_SIZE_PT)
        elif gov_role == "redline":
            # 版头红色分隔线：空段落 + 红色下边框
            self._set_paragraph_bottom_border(para, "C00000", 12)
            return
        elif gov_role == "blackline":
            # 版记分隔线：空段落 + 黑色细下边框
            self._set_paragraph_bottom_border(para, "000000", 6)
            return

        # Add numbering prefix as the first run
        if prefix:
            run = para.add_run(prefix)
            self._set_run_font(run, font_name, font_size, block_color, block_bold)

        # Parse inner HTML and add runs
        soup = BeautifulSoup(inner_html, "html.parser")
        self._add_runs(doc, para, soup, font_name, font_size, block_color, block_bold)
        # 发文机关标志整体套红
        if gov_role == "org":
            for run in para.runs:
                run.font.color.rgb = RGBColor(0xC0, 0x00, 0x00)

    @staticmethod
    def _set_paragraph_bottom_border(para, color_hex: str, width_eighths: int):
        """给段落加下边框（版头红线 / 版记线）。width 单位为 1/8 磅。"""
        pPr = para._element.get_or_add_pPr()
        pBdr = pPr.find(qn("w:pBdr"))
        if pBdr is None:
            pBdr = OxmlElement("w:pBdr")
            pPr.append(pBdr)
        bottom = OxmlElement("w:bottom")
        bottom.set(qn("w:val"), "single")
        bottom.set(qn("w:sz"), str(width_eighths))
        bottom.set(qn("w:space"), "1")
        bottom.set(qn("w:color"), color_hex)
        pBdr.append(bottom)

    # ---- 列表编号：ol/ul 导出为真正的 Word 编号列表（round-trip 保真） ----

    def _ensure_list_abstract(self, doc: DocxDocument, list_type: str, marker: str | None = None) -> int | None:
        """取/建列表类型的 abstractNum（ol=decimal，ul=bullet），返回 abstractNumId。

        ul 可传项目符号字符（导入自 Wingdings ✓ 等）：不同字符建独立
        abstractNum 并以字符作 lvlText，Word 里还原原符号。
        numbering part 缺失（模板异常）时返回 None，退回普通段落。
        """
        cache_key = f"{list_type}:{marker or ''}"
        cached = self._list_abstract_ids.get(cache_key)
        if cached is not None:
            return cached
        try:
            numbering = doc.part.numbering_part.element
        except Exception:  # noqa: BLE001
            return None
        existing = {e.get(qn("w:abstractNumId")) for e in numbering.findall(qn("w:abstractNum"))}
        abs_id = next(i for i in range(1000, 10000) if str(i) not in existing)
        abstract = OxmlElement("w:abstractNum")
        abstract.set(qn("w:abstractNumId"), str(abs_id))
        bullet_text = marker if (list_type == "ul" and marker) else "•"
        # 0-2 级编号定义：嵌套列表（li 内嵌 ol/ul）按 ilvl 取对应层级样式；
        # ol 多级用 %1. / %1.%2. / %1.%2.%3.，缩进逐级 +420 twips
        for level in range(3):
            lvl = OxmlElement("w:lvl")
            lvl.set(qn("w:ilvl"), str(level))
            for tag_name, val in (("w:start", "1"),
                                  ("w:numFmt", "decimal" if list_type == "ol" else "bullet"),
                                  ("w:lvlText", bullet_text if list_type == "ul" else
                                   (".".join(f"%{k + 1}" for k in range(level + 1)) + ".")),
                                  ("w:lvlJc", "left")):
                el = OxmlElement(tag_name)
                el.set(qn("w:val"), val)
                lvl.append(el)
            pPr = OxmlElement("w:pPr")
            ind = OxmlElement("w:ind")
            ind.set(qn("w:left"), str(420 * (level + 1)))
            ind.set(qn("w:hanging"), "420")
            pPr.append(ind)
            lvl.append(pPr)
            abstract.append(lvl)
        # schema 顺序：abstractNum 必须位于所有 w:num 之前
        first_num = numbering.find(qn("w:num"))
        if first_num is not None:
            first_num.addprevious(abstract)
        else:
            numbering.append(abstract)
        self._list_abstract_ids[cache_key] = abs_id
        return abs_id

    def _ensure_gov_ml_abstract(self, doc: DocxDocument) -> int | None:
        """公文多级列表 abstractNum（一、（一）、1.、（1）四层，同一实例按 ilvl 取层）。

        与 _ensure_list_abstract 的「逐层拼接 %1.%2.」不同：公文式每层是独立的
        中文/带括号编号，必须用 lvlText 占位符逐层定义。"""
        cache_key = "gov-ml"
        cached = self._list_abstract_ids.get(cache_key)
        if cached is not None:
            return cached
        try:
            numbering = doc.part.numbering_part.element
        except Exception:  # noqa: BLE001
            return None
        existing = {e.get(qn("w:abstractNumId")) for e in numbering.findall(qn("w:abstractNum"))}
        abs_id = next(i for i in range(1000, 10000) if str(i) not in existing)
        abstract = OxmlElement("w:abstractNum")
        abstract.set(qn("w:abstractNumId"), str(abs_id))
        level_defs = (
            ("chineseCounting", "%1、"),
            ("chineseCounting", "（%2）"),
            ("decimal", "%3."),
            ("decimal", "（%4）"),
        )
        for level, (fmt, text) in enumerate(level_defs):
            lvl = OxmlElement("w:lvl")
            lvl.set(qn("w:ilvl"), str(level))
            for tag_name, val in (("w:start", "1"), ("w:numFmt", fmt), ("w:lvlText", text), ("w:lvlJc", "left")):
                el = OxmlElement(tag_name)
                el.set(qn("w:val"), val)
                lvl.append(el)
            pPr = OxmlElement("w:pPr")
            ind = OxmlElement("w:ind")
            ind.set(qn("w:left"), str(420 * (level + 1)))
            ind.set(qn("w:hanging"), "420")
            pPr.append(ind)
            lvl.append(pPr)
            abstract.append(lvl)
        numbering.append(abstract)
        self._list_abstract_ids[cache_key] = abs_id
        return abs_id

    def _new_list_instance(self, doc: DocxDocument, abs_id: int, start: int | None = None) -> int:
        """为单个 <ol>/<ul> 建编号实例（numId → abstractNum）。

        start>1 时挂 lvlOverride/startOverride，Word 从 start 起号——
        编辑器跨页拆分的续号列表导出后编号不断档。
        """
        numbering = doc.part.numbering_part.element
        existing = {int(e.get(qn("w:numId"))) for e in numbering.findall(qn("w:num"))}
        num_id = next(i for i in range(1000, 10000) if i not in existing)
        num = OxmlElement("w:num")
        num.set(qn("w:numId"), str(num_id))
        abs_el = OxmlElement("w:abstractNumId")
        abs_el.set(qn("w:val"), str(abs_id))
        num.append(abs_el)
        if start is not None:
            override = OxmlElement("w:lvlOverride")
            override.set(qn("w:ilvl"), "0")
            start_override = OxmlElement("w:startOverride")
            start_override.set(qn("w:val"), str(start))
            override.append(start_override)
            num.append(override)
        numbering.append(num)
        return num_id

    def _add_list_item(self, doc: DocxDocument, li: Tag, num_id: int | None, ilvl: int = 0, gov_ml: bool = False):
        para = doc.add_paragraph()
        pf = para.paragraph_format
        pf.line_spacing = Pt(self._fonts.get("line_spacing", LINE_SPACING_PT))
        pf.space_before = Pt(0)
        pf.space_after = Pt(0)
        if num_id is not None:
            # Word 编号列表：编号定义自带悬挂缩进；无编号定义时退回首行缩进段落
            pPr = para._p.get_or_add_pPr()
            numPr = OxmlElement("w:numPr")
            ilvl_el = OxmlElement("w:ilvl")
            ilvl_el.set(qn("w:val"), str(ilvl))
            nid = OxmlElement("w:numId")
            nid.set(qn("w:val"), str(num_id))
            numPr.append(ilvl_el)
            numPr.append(nid)
            pPr.append(numPr)
        else:
            pf.first_line_indent = Pt(self._fsize("body_size") * 2)

        # li 行内样式（导入时落盘的字体字号）优先于文种默认
        font_name = self._font("body_font")
        font_size = self._fsize("body_size")
        style = li.get("style", "")
        ff = self._extract_font_family(style)
        if ff:
            font_name = ff
        size_m = re.search(r"font-size:\s*([\d.]+)\s*pt", style)
        if size_m:
            font_size = float(size_m.group(1))

        inner_soup = BeautifulSoup(self._get_inner_html(li), "html.parser")
        # 嵌套列表先从 run 渲染中摘除（避免内联兜底重复渲染成一段文字），
        # 再逐项递归为本项之后的编号段落——此前层级与编号全部丢失
        for nested in inner_soup.find_all(["ol", "ul"]):
            nested.decompose()
        self._add_runs(doc, para, inner_soup, font_name, font_size)

        # li 上的嵌套列表（可能多层）：递归降级 ilvl 落为编号段落
        for nested in li.find_all(["ol", "ul"], recursive=False):
            if gov_ml and nested.name == "ol":
                # 公文多级：同一编号实例按深度取 ilvl（真多级列表，编号全文连续）
                for sub_li in nested.find_all("li", recursive=False):
                    self._add_list_item(doc, sub_li, num_id, min(ilvl + 1, 3), gov_ml=True)
                continue
            nested_type = "ul" if nested.name == "ul" else "ol"
            nested_marker = None
            if nested_type == "ul":
                m_marker = re.search(r"list-style-type:\s*'([^']+)'", nested.get("style") or "")
                if m_marker and m_marker.group(1):
                    nested_marker = m_marker.group(1)
            n_abs = self._ensure_list_abstract(doc, nested_type, nested_marker)
            n_num = self._new_list_instance(doc, n_abs) if n_abs is not None else None
            for sub_li in nested.find_all("li", recursive=False):
                self._add_list_item(doc, sub_li, n_num, ilvl + 1)

    def _add_table(self, doc: DocxDocument, table_tag: Tag):
        # PM 序列化的表格可能带 tbody（浏览器 DOM 路径）也可能不带（getHTML 路径）
        container = table_tag.find("tbody") or table_tag
        rows = container.find_all("tr", recursive=False)
        if not rows:
            return

        # 网格坐标推算：rowspan>1 的格子在其覆盖的行里不占物理位置，
        # 后续行的 DOM 单元格序号会与网格列号错位，必须用「列游标跳过占用列」计算
        occupied: dict[int, int] = {}
        grid: list[list[tuple[int, int, int, Tag]]] = []
        max_cols = 0
        for tr in rows:
            col = 0
            row_cells: list[tuple[int, int, int, Tag]] = []
            for td in tr.find_all(["td", "th"], recursive=False):
                while occupied.get(col, 0) > 0:
                    col += 1
                rowspan = max(1, int(td.get("rowspan", 1) or 1))
                colspan = max(1, int(td.get("colspan", 1) or 1))
                row_cells.append((col, rowspan, colspan, td))
                for w in range(colspan):
                    occupied[col + w] = occupied.get(col + w, 0) + rowspan
                col += colspan
            for c in list(occupied.keys()):
                occupied[c] = max(0, occupied[c] - 1)
            grid.append(row_cells)
            max_cols = max(max_cols, col)

        if max_cols == 0:
            return

        table = doc.add_table(rows=len(rows), cols=max_cols)
        table.style = "Table Grid"

        # 编辑器 colwidth（colgroup > col 的 width 样式）还原为列宽，丢失时保持 Word 默认
        col_widths = self._read_colgroup_widths(table_tag, max_cols)
        if col_widths:
            for j, width in enumerate(col_widths):
                table.columns[j].width = width

        # w:tblHeader 两种来源：① 编辑器明确开启「跨页重复表头」（data-repeat-header）；
        # ② 首行全为 th——Word 没有「表头不跨页重复」的概念，导入端（含本项目导入器）
        # 也以 w:tblHeader 还原 th 语义，不写回则表头行导出→导入后退化为普通行。
        repeat_header = table_tag.get("data-repeat-header") == "true"
        header_row_all_th = bool(
            grid and grid[0] and all(td.name == "th" for (_, _, _, td) in grid[0])
        )
        if (repeat_header or header_row_all_th) and grid and grid[0]:
            self._set_row_as_table_header(table.rows[0])

        # 行级「不允许跨页断行」（data-cant-split → w:trPr/cantSplit），与导入端对称
        for row_index, tr in enumerate(rows):
            if tr.get("data-cant-split") == "true" and row_index < len(table.rows):
                self._set_row_cant_split(table.rows[row_index])

        for i, row_cells in enumerate(grid):
            for gcol, rowspan, colspan, td in row_cells:
                cell = table.cell(i, gcol)
                for p in cell.paragraphs:
                    p.clear()

                inner_html = self._get_inner_html(td)
                if inner_html.strip():
                    soup = BeautifulSoup(inner_html, "html.parser")
                    # 单元格内的块级子节点各成一段（round-trip 保真：原文单元格
                    # 多段落此前被压成一段，段落边界丢失）
                    blocks = [c for c in soup.children if isinstance(c, Tag) and c.name]
                    if not blocks:
                        blocks = [soup]
                    used_first = False
                    for block in blocks:
                        if not used_first and cell.paragraphs:
                            para = cell.paragraphs[0]
                        else:
                            para = cell.add_paragraph()
                        used_first = True
                        pf = para.paragraph_format
                        # docDefaults 带 after=200（10pt 段后），不清零会把每个单元格
                        # 行垫高 10pt（正文路径 _add_paragraph 有同款显式清零）
                        pf.space_before = Pt(0)
                        pf.space_after = Pt(0)
                        # 单元格段落行距：读块级 line-height（导入物化的单倍/倍数），
                        # 无则回落文种默认——写死固定值会让导出表格高度失真
                        style_attr = block.get("style", "") or ""
                        # 块级字号：既作 run 默认字号，也作倍数行距的折算基准
                        # （span 级字号优先于块级 style，缺省回落正文字号）
                        fs_m = re.search(r'font-size:\s*([\d.]+)\s*(pt|px)?', style_attr)
                        if not fs_m:
                            fs_m = re.search(r'font-size:\s*([\d.]+)\s*(pt|px)?', inner_html or "")
                        run_size = self._fsize("body_size")
                        if fs_m:
                            run_size = float(fs_m.group(1))
                            if fs_m.group(2) == "px":
                                run_size = round(run_size * 0.75, 2)
                        lh_m = re.search(r'line-height:\s*([\d.]+)\s*(pt|px)?\s*[;"]', style_attr + '"')
                        if lh_m:
                            lh_v = float(lh_m.group(1))
                            if lh_m.group(2) == "px":
                                pf.line_spacing = Pt(round(lh_v * 0.75, 1))
                            elif lh_m.group(2) == "pt":
                                pf.line_spacing = Pt(lh_v)
                            else:
                                # 倍数行距按实际文字字号折算成磅值。必须包 Pt()：
                                # 裸 float 会被 python-docx 当「倍数」写出 240×倍数
                                # 的 w:line（如 10.5×1.3 → 13.7 倍=3288），预览行高
                                # 被放大十倍级（kkfileview 表格行特别高的根因）
                                pf.line_spacing = Pt(round(run_size * lh_v, 1))
                        else:
                            pf.line_spacing = Pt(self._fonts.get("line_spacing", LINE_SPACING_PT))
                        self._add_runs(doc, para, block, self._font("body_font"), run_size)

                # 表头单元格（th）整格加粗：编辑器 th 靠 CSS 加粗区分（内容 run 无加粗），
                # DOCX 无 CSS，用 run 级加粗承载语义——导入端据此与 w:tblHeader 还原 th
                if td.name == "th":
                    for cell_para in cell.paragraphs:
                        for run in cell_para.runs:
                            run.font.bold = True

                # 横向/纵向合并统一用对角矩形 merge（rowspan×colspan 区域一次到位）
                if rowspan > 1 or colspan > 1:
                    try:
                        end_cell = table.cell(i + rowspan - 1, gcol + colspan - 1)
                        cell.merge(end_cell)
                    except Exception:
                        pass

                # 单元格垂直对齐（编辑器 vertical-align: top|middle|bottom → w:vAlign）
                m_v = re.search(r"vertical-align:\s*(top|middle|bottom)", td.get("style", "") or "")
                if m_v:
                    word_val = {"top": "top", "middle": "center", "bottom": "bottom"}[m_v.group(1)]
                    v_align = OxmlElement("w:vAlign")
                    v_align.set(qn("w:val"), word_val)
                    cell._tc.get_or_add_tcPr().append(v_align)

                # 单元格底纹与框线（编辑器底纹/框线样式 → w:shd / w:tcBorders）
                self._write_cell_shading(cell, td)
                self._write_cell_borders(cell, td)

                # 单元格内边距（padding px → w:tcMar dxa=px×15@96dpi）：原文
                # 常见上下 0、左右 108 twips，不写回则 Word 用默认边距撑高表格
                m_pad = re.search(r"padding:\s*([^;]+)", td.get("style", "") or "")
                if m_pad:
                    parts = m_pad.group(1).split()
                    if len(parts) == 1:
                        t = r = b = l = parts[0]
                    elif len(parts) == 2:
                        t = b = parts[0]
                        r = l = parts[1]
                    elif len(parts) == 3:
                        t = parts[0]
                        r = l = parts[1]
                        b = parts[2]
                    else:
                        t, r, b, l = parts[:4]
                    tc_mar = OxmlElement("w:tcMar")
                    for side, val in (("top", t), ("left", l), ("bottom", b), ("right", r)):
                        m_px = re.match(r"([\d.]+)px", val)
                        dxa = round(float(m_px.group(1)) * 15) if m_px else 0
                        el = OxmlElement(f"w:{side}")
                        el.set(qn("w:w"), str(dxa))
                        el.set(qn("w:type"), "dxa")
                        tc_mar.append(el)
                    cell._tc.get_or_add_tcPr().append(tc_mar)

        # 行高（编辑器行框拖拽写入 tr style height，px → dxa=1/20pt，96dpi 下 ×15）
        for i, tr in enumerate(rows):
            if i >= len(table.rows):
                break
            m_h = re.search(r"height:\s*([\d.]+)px", tr.get("style", "") or "")
            if not m_h:
                continue
            dxa = int(float(m_h.group(1)) * 15)
            if dxa <= 0:
                continue
            tr_height = OxmlElement("w:trHeight")
            tr_height.set(qn("w:val"), str(dxa))
            table.rows[i]._tr.get_or_add_trPr().append(tr_height)

    @staticmethod
    def _read_colgroup_widths(table_tag: Tag, max_cols: int) -> list:
        """读取列宽（px→EMU）：优先 colgroup，缺失时兜底首行单元格 data-colwidth
        （编辑器 resizable 表的列宽载体）。数量不齐时返回空（保持默认）。"""
        from docx.shared import Emu

        def px_list_to_emu(values: list[str]) -> list:
            out = []
            for v in values:
                try:
                    out.append(Emu(int(float(v) * 9525)))  # 96dpi px → EMU
                except (TypeError, ValueError):
                    return []
            return out

        cols = table_tag.select("colgroup > col")
        if cols and len(cols) == max_cols:
            widths = px_list_to_emu([re.search(r"width:\s*([\d.]+)px", c.get("style", "")).group(1) if re.search(r"width:\s*([\d.]+)px", c.get("style", "")) else "" for c in cols])
            if widths and all(widths):
                return widths
        # 兜底：首行单元格 colwidth（本项目 tiptap 的列宽属性，逗号分隔、
        # 跨列多值；兼容 data-colwidth 连字符旧格式）。数量不齐返回空。
        first_tr = table_tag.find("tr") or (table_tag.find("tbody").find("tr") if table_tag.find("tbody") else None)
        if first_tr is not None:
            values: list[str] = []
            for td in first_tr.find_all(["td", "th"], recursive=False):
                cw = str(td.get("colwidth") or td.get("data-colwidth") or "")
                if not cw:
                    return []
                values.extend(cw.replace("-", ",").split(","))
            if len(values) == max_cols:
                widths = px_list_to_emu(values)
                if widths and all(widths):
                    return widths
        return []

    @staticmethod
    def _set_row_as_table_header(row):
        """w:tblHeader：跨页表格在每页顶部重复该行。"""
        trPr = row._tr.get_or_add_trPr()
        trPr.append(OxmlElement("w:tblHeader"))

    @staticmethod
    def _set_row_cant_split(row):
        """w:cantSplit：行不允许跨页断行（整行保持在一页内）。"""
        trPr = row._tr.get_or_add_trPr()
        trPr.append(OxmlElement("w:cantSplit"))

    @staticmethod
    def _css_color_to_hex(value: str) -> str | None:
        """CSS 颜色 → 6 位 HEX（不带 #）。rgb()/rgba()/#rgb/#rrggbb → rrggbb。"""
        value = (value or "").strip()
        if not value or value in ("transparent", "initial", "inherit"):
            return None
        if value.startswith("#"):
            hex6 = value[1:]
            if len(hex6) == 3:
                hex6 = "".join(ch * 2 for ch in hex6)
            return hex6.lower() if len(hex6) == 6 else None
        m = re.search(r"rgba?\(\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)", value)
        if m:
            return f"{int(m.group(1)):02x}{int(m.group(2)):02x}{int(m.group(3)):02x}"
        return None

    @classmethod
    def _write_cell_shading(cls, cell, td: Tag):
        """单元格底纹：background-color → w:shd fill。"""
        m = re.search(r"background-color:\s*([^;]+)", td.get("style", "") or "")
        if not m:
            return
        fill = cls._css_color_to_hex(m.group(1))
        if not fill:
            return
        shd = OxmlElement("w:shd")
        shd.set(qn("w:val"), "clear")
        shd.set(qn("w:color"), "auto")
        shd.set(qn("w:fill"), fill)
        cell._tc.get_or_add_tcPr().append(shd)

    @classmethod
    def _write_cell_borders(cls, cell, td: Tag):
        """单元格框线：per-side border-top/right/bottom/left 优先，其次
        border-width + border-color（全边统一），→ w:tcBorders。"""
        style = td.get("style", "") or ""
        sides: dict[str, str] = {}
        for side in ("top", "right", "bottom", "left"):
            m = re.search(rf"border-{side}:\s*([^;]+)", style)
            if m:
                sides[side] = m.group(1).strip()
        if not sides:
            m_w = re.search(r"border-width:\s*([^;]+)", style)
            m_c = re.search(r"border-color:\s*([^;]+)", style)
            if not m_w:
                return
            width = m_w.group(1).strip()
            color = cls._css_color_to_hex(m_c.group(1)) if m_c else "39424e"
            if color is None:
                color = "39424e"
            sides = {side: f"{width} solid #{color}" for side in ("top", "right", "bottom", "left")}
        tc_borders = OxmlElement("w:tcBorders")
        for side in ("top", "left", "bottom", "right"):
            spec = sides.get(side)
            el = OxmlElement(f"w:{side}")
            is_zero = bool(re.match(r"^\s*0(?:\.0+)?(?:px|pt)?(?:\s|$)", spec or "", re.IGNORECASE))
            if not spec or is_zero or spec.strip().lower() in ("none", "hidden"):
                el.set(qn("w:val"), "nil")
            else:
                m_w = re.search(r"([\d.]+)\s*(pt|px)", spec)
                width_pt = float(m_w.group(1)) * (0.75 if (m_w and m_w.group(2) == "px") else 1.0) if m_w else 0.75
                m_c = re.search(r"#([0-9a-fA-F]{3,6})|rgba?\([^)]*\)", spec)
                color = cls._css_color_to_hex(m_c.group(0)) if m_c else "39424e"
                el.set(qn("w:val"), "single")
                # w:sz 单位是 1/8 磅
                el.set(qn("w:sz"), str(max(2, round(width_pt * 8))))
                el.set(qn("w:color"), color or "39424e")
            tc_borders.append(el)
        cell._tc.get_or_add_tcPr().append(tc_borders)

    def _resolve_image(self, img_tag: Tag) -> tuple[bytes, str] | None:
        """Resolve image bytes and file extension from an <img> tag.

        Supports data: URIs and /uploads/ disk paths.
        Returns (image_bytes, ext) or None on failure.
        """
        src = img_tag.get("src", "")
        if src.startswith("data:"):
            try:
                match = re.match(r"data:([^;]+);base64,(.+)", src, re.DOTALL)
                if not match:
                    return None
                image_bytes = base64.b64decode(match.group(2))
                ext_map = {
                    "image/png": ".png",
                    "image/jpeg": ".jpg",
                    "image/gif": ".gif",
                    "image/bmp": ".bmp",
                    "image/tiff": ".tiff",
                }
                ext = ext_map.get(match.group(1), ".png")
                return image_bytes, ext
            except Exception:
                logger.warning("Failed to decode base64 image in export", exc_info=True)
                return None

        elif src.startswith(f"{settings.ASSET_URL_PREFIX}/uploads/"):
            uploads_prefix = f"{settings.ASSET_URL_PREFIX}/uploads/"
            abs_path = os.path.join(
                os.path.abspath(settings.UPLOAD_DIR),
                src[len(uploads_prefix):],
            )
            if os.path.isfile(abs_path):
                image_bytes = Path(abs_path).read_bytes()
                ext = Path(abs_path).suffix or ".png"
                # EMF/WMF 兜底：python-docx 不识别矢量图字节，add_picture 会抛
                # UnrecognizedImageError 后图片被静默丢弃。转 PNG；失败落占位图
                if ext.lower() in VECTOR_IMAGE_EXTS:
                    converted = vector_to_png(image_bytes, ext.lower())
                    if converted is None:
                        converted = placeholder_png()
                    image_bytes = converted
                    ext = ".png"
                return image_bytes, ext
            logger.warning("Image file not found on disk: %s", abs_path)
            return None

        return None

    def _add_image(self, doc: DocxDocument, img_tag: Tag):
        """Add a top-level image as its own paragraph."""
        resolved = self._resolve_image(img_tag)
        if resolved is None:
            return
        image_bytes, ext = resolved

        try:
            with tempfile.NamedTemporaryFile(suffix=ext, delete=False) as tmp:
                tmp.write(image_bytes)
                tmp_path = tmp.name

            self._insert_picture(doc, tmp_path, img_tag, inline=False)
            Path(tmp_path).unlink(missing_ok=True)
        except Exception:
            logger.warning("Failed to add image to DOCX in export", exc_info=True)

    def _add_image_row_table(self, doc: DocxDocument, row_tag: Tag, figures: list[Tag]):
        """图片行导出为无边框表格：一行一条视觉行，题注在各自图下。

        与编辑器 flex-wrap 同一套换行语义：按图片宽度贪心装行，超出内容宽
        的图换到下一“行”（独立表格）；调整任何一张图不影响其它图的尺寸。
        单张图自身超过内容宽时仅钳制这一张。
        """
        from docx.shared import Cm, Emu

        gap = int(914400 / 96 * 14)  # 行内图间距与编辑器一致（14px）

        def img_emu(fig: Tag) -> int:
            img = fig.find("img")
            width = img.get("width") if img else None
            try:
                return int(int(width) * 914400 / 96) if width else int(Cm(5))
            except (TypeError, ValueError):
                return int(Cm(5))

        px = lambda v: int(914400 / 96 * v)  # CSS px → EMU
        gap = px(14)  # 行内图间距与编辑器一致（14px）
        # 行预算必须按编辑器的 px 几何计算（页面 794px 含 2px 边框，边距按 mm 四舍五入
        # 到 px），而不是 Word 侧厘米换算——两者相差 ~2.5px，会把压线行的换行决策翻转
        try:
            section = doc.sections[-1]
            left_px = round(float(section.left_margin.cm) * 96 / 2.54)
            right_px = round(float(section.right_margin.cm) * 96 / 2.54)
            content_px = 794 - 2 - left_px - right_px
        except Exception:
            content_px = 587
        budget = px(content_px - 1)  # Chrome 在恰好压线时判定放不下，留 1px 余量对齐
        pack_widths = [min(img_emu(fig) + px(8), px(content_px)) for fig in figures]
        img_widths = [min(img_emu(fig), px(content_px) - px(8)) for fig in figures]

        # 贪心装行：编辑器 flex-wrap 的换行决策即 first-fit
        lines: list[list[int]] = []
        current: list[int] = []
        current_w = 0
        for index, width in enumerate(pack_widths):
            add = width + (gap if current else 0)
            if current and current_w + add > budget:
                lines.append(current)
                current, current_w = [index], width
            else:
                current.append(index)
                current_w += add
        if current:
            lines.append(current)

        align = _ALIGNMENT_MAP.get(row_tag.get("data-align") or row_tag.get("align") or "center", WD_PARAGRAPH_ALIGNMENT.CENTER)
        for line in lines:
            table = doc.add_table(rows=1, cols=len(line))
            table.alignment = align
            self._strip_table_borders(table)
            for cell, fig_index in zip(table.rows[0].cells, line):
                fig = figures[fig_index]
                cell.width = Emu(img_widths[fig_index])
                para = cell.paragraphs[0]
                para.alignment = WD_PARAGRAPH_ALIGNMENT.CENTER
                para.paragraph_format.space_before = Pt(2)
                para.paragraph_format.space_after = Pt(2)
                caption = fig.find("figcaption")
                caption_above = (fig.get("data-caption-position") or "below") == "above"
                if caption and caption_above:
                    self._add_caption_into_cell(cell, caption)
                img = fig.find("img")
                if img is not None:
                    self._add_inline_image(para, img)
                if caption and not caption_above:
                    self._add_caption_into_cell(cell, caption)

    @staticmethod
    def _strip_table_borders(table):
        """显式清除全部边框：不依赖模板默认表格样式，与编辑器“无边框图片行”一致。"""
        tbl_pr = table._tbl.tblPr
        borders = OxmlElement("w:tblBorders")
        for edge in ("top", "left", "bottom", "right", "insideH", "insideV"):
            el = OxmlElement(f"w:{edge}")
            el.set(qn("w:val"), "none")
            el.set(qn("w:sz"), "0")
            el.set(qn("w:space"), "0")
            borders.append(el)
        tbl_pr.append(borders)

    def _add_caption_into_cell(self, cell, caption: Tag):
        """把 figcaption 作为单元格内的居中段落（小五号黑体，对齐编辑器题注样式）。"""
        text = caption.get_text().strip()
        if not text:
            return
        para = cell.add_paragraph()
        para.alignment = WD_PARAGRAPH_ALIGNMENT.CENTER
        run = para.add_run(text)
        self._set_run_font(run, "黑体", 9)

    def _add_inline_image(self, para, img_tag: Tag):
        """Add an image inline within the current paragraph via run.add_picture."""
        resolved = self._resolve_image(img_tag)
        if resolved is None:
            return
        image_bytes, ext = resolved

        try:
            with tempfile.NamedTemporaryFile(suffix=ext, delete=False) as tmp:
                tmp.write(image_bytes)
                tmp_path = tmp.name

            self._insert_picture(para, tmp_path, img_tag, inline=True)
            Path(tmp_path).unlink(missing_ok=True)
        except Exception:
            logger.warning("Failed to add inline image to DOCX in export", exc_info=True)

    @staticmethod
    def _insert_picture(target, tmp_path: str, img_tag: Tag, *, inline: bool):
        """Insert picture either inline (into paragraph run) or as new paragraph."""
        from docx.shared import Emu

        width = img_tag.get("width")
        height = img_tag.get("height")

        if width:
            size = Emu(int(int(width) * 914400 / 96))
            if inline:
                target.add_run().add_picture(tmp_path, width=size)
            else:
                target.add_picture(tmp_path, width=size)
        elif height:
            size = Emu(int(int(height) * 914400 / 96))
            if inline:
                target.add_run().add_picture(tmp_path, height=size)
            else:
                target.add_picture(tmp_path, height=size)
        else:
            if inline:
                target.add_run().add_picture(tmp_path, width=Cm(15.6))
            else:
                target.add_picture(tmp_path, width=Cm(15.6))

        # 块级图片段落对齐：读取所属 figure 的 data-align（GovImage 渲染层写入），
        # 居中图导出后必须仍居中，否则与编辑区所见不一致。导入的裸 <img> 无
        # figure 包裹时不设置对齐，维持原有默认行为。
        if not inline:
            figure = img_tag.find_parent("figure")
            align_attr = figure.get("data-align", "") if figure else ""
            align = _ALIGNMENT_MAP.get(align_attr)
            if align is not None and target.paragraphs:
                target.paragraphs[-1].alignment = align

    def _add_runs(self, doc: DocxDocument, para, soup, default_font: str, default_size: float,
                  default_color: str | None = None, default_bold: bool = False):
        """Recursively process soup children and add runs to paragraph.

        default_color/default_bold 是块级（h1-h5/p style）颜色与 font-weight
        默认，run 未被 span/<strong> 显式声明时继承（Word 样式语义）。
        """
        for child in soup.children:
            if isinstance(child, NavigableString):
                text = str(child)
                if text:
                    run = para.add_run(text)
                    self._set_run_font(run, default_font, default_size, default_color, default_bold)
            elif isinstance(child, Tag):
                if child.name == "br":
                    run = para.add_run()
                    run.add_break()
                else:
                    self._process_inline_tag(
                        doc, para, child, default_font, default_size,
                        default_color, default_bold)

    def _process_inline_tag(self, doc: DocxDocument, para, tag: Tag, default_font: str, default_size: float,
                            default_color: str | None = None, default_bold: bool = False):
        # 该 inline 标签自带的字体/字号/颜色/加粗覆盖默认，递归子标签继承。
        # 颜色/加粗不下传会在 <strong> 嵌进带色 span 时整条丢色（父链检查
        # 只认 strong/em 等语义标签，不认 span 样式）。
        style = tag.get("style", "")
        ff = self._extract_font_family(style)
        if ff:
            default_font = ff
        size_m = re.search(r'font-size:\s*([\d.]+)\s*(pt|px)?', style)
        if size_m:
            # 编辑器保存的 html 字号可能是 px（CSSOM 归一）：px→pt ×0.75
            default_size = float(size_m.group(1))
            if size_m.group(2) == "px":
                default_size = round(default_size * 0.75, 2)
        color_m = re.search(r"(?<![-\w])color:\s*([^;]+)", style)
        if color_m:
            color_hex = self._css_color_to_hex(color_m.group(1))
            if color_hex:
                default_color = color_hex
        weight_m = re.search(r"font-weight:\s*(bold|normal|[1-9]\d{2})\b", style, re.IGNORECASE)
        if weight_m:
            value = weight_m.group(1).lower()
            default_bold = value == "bold" or (value.isdigit() and int(value) >= 600)

        track_change = tag.get("data-track-change")
        if tag.name == "ins":
            track_change = "inserted"
        elif tag.name == "del":
            track_change = "deleted"
        if track_change == "deleted" and not getattr(self, "_include_track_changes", False):
            return

        # Handle nested inline elements by recursing
        if tag.name == "img":
            self._add_inline_image(para, tag)
            return

        # 批注锚点：在该 span 的 run 前后包 commentRangeStart/End + reference
        comment_num = None
        cid = tag.get("data-comment-id")
        if cid and str(cid) in self._comment_defs:
            cid = str(cid)
            if cid not in self._comment_num_map:
                self._comment_num_map[cid] = len(self._comment_order)
                self._comment_order.append(cid)
            comment_num = self._comment_num_map[cid]
            para._p.append(self._make_comment_range("start", comment_num))

        # For tags with children, process recursively to handle nesting
        has_children_tags = any(isinstance(c, Tag) for c in tag.children)
        run_start = len(para.runs)
        if has_children_tags:
            # Process children, carrying formatting from this tag
            for child in tag.children:
                if isinstance(child, NavigableString):
                    text = str(child)
                    if text:
                        run = para.add_run(text)
                        self._set_run_font(run, default_font, default_size, default_color, default_bold)
                        self._apply_tag_formatting(run, tag)
                        self._apply_track_change(run, track_change, tag.get("data-track-author"))
                elif isinstance(child, Tag):
                    self._process_inline_tag(
                        doc, para, child, default_font, default_size,
                        default_color, default_bold)
        else:
            text = tag.get_text()
            if text:
                run = para.add_run(text)
                self._set_run_font(run, default_font, default_size, default_color, default_bold)
                self._apply_tag_formatting(run, tag)
                self._apply_track_change(run, track_change, tag.get("data-track-author"))

        # 超链接：把本标签产生的 runs 包进原生 w:hyperlink（external
        # relationship），链接导出不再退化为纯文本。锚点链接（#x）无外部
        # 关系可挂，保持普通文本由 Word 容错。run 生成复用上方常规链路，
        # 字体/颜色/修订留痕与普通文本同口径。
        if tag.name == "a":
            href = (tag.get("href") or "").strip()
            if href and not href.startswith("#"):
                produced = para.runs[run_start:]
                if produced:
                    from docx.opc.constants import RELATIONSHIP_TYPE as RT

                    r_id = para.part.relate_to(href, RT.HYPERLINK, is_external=True)
                    hl = OxmlElement("w:hyperlink")
                    hl.set(qn("r:id"), r_id)
                    produced[0]._element.addprevious(hl)
                    for r in produced:
                        hl.append(r._element)

        if comment_num is not None:
            para._p.append(self._make_comment_range("end", comment_num))
            para._p.append(self._make_comment_reference(comment_num))

    @staticmethod
    def _make_comment_range(kind: str, num: int):
        el = OxmlElement("w:commentRangeStart" if kind == "start" else "w:commentRangeEnd")
        el.set(qn("w:id"), str(num))
        return el

    @staticmethod
    def _make_comment_reference(num: int):
        run = OxmlElement("w:r")
        rpr = OxmlElement("w:rPr")
        rstyle = OxmlElement("w:rStyle")
        rstyle.set(qn("w:val"), "CommentReference")
        rpr.append(rstyle)
        run.append(rpr)
        ref = OxmlElement("w:commentReference")
        ref.set(qn("w:id"), str(num))
        run.append(ref)
        return run

    def _build_comments_xml(self) -> str:
        """根据被引用的批注构造 word/comments.xml（正文+回复扁平为多个段落）。"""
        from xml.sax.saxutils import escape

        def _iso(val) -> str:
            if val is None:
                return ""
            return val.isoformat() if hasattr(val, "isoformat") else str(val)

        def _para(text: str) -> str:
            return f'<w:p><w:r><w:t xml:space="preserve">{escape(text or "")}</w:t></w:r></w:p>'

        blocks = []
        for num, cid in enumerate(self._comment_order):
            c = self._comment_defs.get(cid, {})
            author = escape(str(c.get("author_name") or "批注"))
            date = escape(_iso(c.get("created_at")))
            paras = [_para(c.get("content") or "")]
            for reply in c.get("replies") or []:
                r_author = reply.get("author_name") or ""
                paras.append(_para(f"↳ 回复（{r_author}）：{reply.get('content') or ''}"))
            blocks.append(
                f'<w:comment w:id="{num}" w:author="{author}" w:date="{date}" w:initials="">'
                + "".join(paras)
                + "</w:comment>"
            )
        return (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<w:comments xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
            + "".join(blocks)
            + "</w:comments>"
        )

    def _inject_comments(self, docx_bytes: bytes) -> bytes:
        """将 comments.xml 及其关系/内容类型注入已生成的 docx 包。"""
        import zipfile

        ct_ns = "http://schemas.openxmlformats.org/package/2006/content-types"
        rel_ns = "http://schemas.openxmlformats.org/package/2006/relationships"
        comments_type = "application/vnd.openxmlformats-officedocument.wordprocessingml.comments+xml"
        comments_rel_type = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/comments"

        comments_xml = self._build_comments_xml().encode("utf-8")
        zin = zipfile.ZipFile(BytesIO(docx_bytes))
        out_buf = BytesIO()
        zout = zipfile.ZipFile(out_buf, "w", zipfile.ZIP_DEFLATED)
        for item in zin.infolist():
            data = zin.read(item.filename)
            if item.filename == "[Content_Types].xml":
                root = etree.fromstring(data)
                if not any(el.get("PartName") == "/word/comments.xml" for el in root):
                    override = etree.SubElement(root, f"{{{ct_ns}}}Override")
                    override.set("PartName", "/word/comments.xml")
                    override.set("ContentType", comments_type)
                data = etree.tostring(root, xml_declaration=True, encoding="UTF-8", standalone=True)
            elif item.filename == "word/_rels/document.xml.rels":
                root = etree.fromstring(data)
                existing = {el.get("Id") for el in root}
                new_id = "rIdComments"
                if new_id in existing:
                    n = 1
                    while f"rIdComments{n}" in existing:
                        n += 1
                    new_id = f"rIdComments{n}"
                rel = etree.SubElement(root, f"{{{rel_ns}}}Relationship")
                rel.set("Id", new_id)
                rel.set("Type", comments_rel_type)
                rel.set("Target", "comments.xml")
                data = etree.tostring(root, xml_declaration=True, encoding="UTF-8", standalone=True)
            zout.writestr(item, data)
        zout.writestr("word/comments.xml", comments_xml)
        zout.close()
        return out_buf.getvalue()

    def _apply_track_change(self, run, track_change: str | None, author: str | None = None) -> None:
        """Wrap a run in native OOXML revision markup when requested."""
        if track_change not in {"inserted", "deleted"}:
            return
        from datetime import datetime, timezone

        run_element = run._element
        parent = run_element.getparent()
        if parent is None:
            return
        if track_change == "deleted":
            for text_node in run_element.findall(qn("w:t")):
                text_node.tag = qn("w:delText")
            wrapper = OxmlElement("w:del")
        else:
            wrapper = OxmlElement("w:ins")
        self._track_change_id = getattr(self, "_track_change_id", 0) + 1
        wrapper.set(qn("w:id"), str(self._track_change_id))
        wrapper.set(qn("w:author"), author or settings.APP_NAME)
        wrapper.set(qn("w:date"), datetime.now(timezone.utc).isoformat())
        parent.replace(run_element, wrapper)
        wrapper.append(run_element)

    def _apply_tag_formatting(self, run, tag: Tag):
        """Apply formatting based on tag name and style attributes."""
        name = tag.name.lower() if tag.name else ""

        if name in ("strong", "b"):
            run.bold = True
        elif name in ("em", "i"):
            run.italic = True
        elif name == "u":
            run.underline = True
        elif name in ("s", "del", "strike"):
            run.font.strike = True
        elif name == "sup":
            run.font.superscript = True
        elif name == "sub":
            run.font.subscript = True
        elif name == "mark":
            # 背景色高亮（Tiptap Highlight 扩展：<mark data-color="#..."> 或 <mark style="background-color:...">）
            hl = tag.get("data-color") or tag.get("style", "")
            hl_m = re.search(r'#([0-9a-fA-F]{6})', hl)
            if hl_m:
                rgb_hex = hl_m.group(1)
                run.font.highlight_color = None  # 原生枚举色有限，改用底纹 shading
                self._apply_run_shading(run, rgb_hex)

        # Check for inline style attributes
        style = tag.get("style", "")
        if style:
            # 用负向回顾断言排除 background-color，只取独立 color（文字色）。
            # 编辑器保存的 html 颜色是 CSSOM 归一化的 rgb(r, g, b) 形式——只认
            # #rrggbb 会把全部着色文字导出成黑色。
            color_match = re.search(r"(?<![-\w])color:\s*([^;]+)", style)
            if color_match:
                rgb_hex = self._css_color_to_hex(color_match.group(1))
                if rgb_hex:
                    run.font.color.rgb = RGBColor.from_string(rgb_hex.upper())

            size_match = re.search(r"font-size:\s*([\d.]+)\s*pt", style)
            if size_match:
                run.font.size = Pt(float(size_match.group(1)))

        # Also check parent tags for formatting (e.g., <strong><em>text</em></strong>)
        parent = tag.parent
        while parent and parent.name:
            pname = parent.name.lower()
            if pname in ("strong", "b"):
                run.bold = True
            elif pname in ("em", "i"):
                run.italic = True
            elif pname == "u":
                run.underline = True
            elif pname in ("s", "del", "strike"):
                run.font.strike = True
            elif pname == "sup":
                run.font.superscript = True
            elif pname == "sub":
                run.font.subscript = True
            elif pname == "mark":
                hl = parent.get("data-color") or parent.get("style", "")
                hl_m = re.search(r'#([0-9a-fA-F]{6})', hl)
                if hl_m:
                    self._apply_run_shading(run, hl_m.group(1))
            parent = parent.parent

    @staticmethod
    def _extract_font_family(style: str) -> str | None:
        """Pull the first font-family from an inline style string, if any."""
        if not style:
            return None
        m = re.search(r'font-family:\s*([^;]+)', style)
        if not m:
            return None
        name = m.group(1).strip().strip('"\'').split(',')[0].strip()
        return name or None

    @staticmethod
    def _apply_run_shading(run, rgb_hex: str):
        """给 run 加底纹（背景色），映射 <mark> 高亮到 DOCX w:shd。"""
        rPr = run._element.get_or_add_rPr()
        shd = rPr.find(qn("w:shd"))
        if shd is None:
            shd = etree.SubElement(rPr, qn("w:shd"))
        shd.set(qn("w:val"), "clear")
        shd.set(qn("w:color"), "auto")
        shd.set(qn("w:fill"), rgb_hex)

    @staticmethod
    def _apply_east_asia_font(run, font_name: str):
        """Set font name across eastAsia/ascii/hAnsi via XML (covers CJK glyphs)."""
        run.font.name = font_name
        rPr = run._element.get_or_add_rPr()
        rFonts = rPr.find(qn("w:rFonts"))
        if rFonts is None:
            rFonts = etree.SubElement(rPr, qn("w:rFonts"))
        rFonts.set(qn("w:eastAsia"), font_name)
        rFonts.set(qn("w:ascii"), font_name)
        rFonts.set(qn("w:hAnsi"), font_name)

    def _set_run_font(self, run, font_name: str, size_pt: float,
                      color_hex: str | None = None, bold_default: bool = False):
        """Set font name (including eastAsia), size, color, bold on a run.

        color_hex 为空落黑色（Word 颜色 auto 语义）；bold_default 承载块级
        font-weight（导入物化的标题样式级加粗），run 级 <strong> 随后覆盖。
        """
        run.font.size = Pt(size_pt)
        if color_hex:
            run.font.color.rgb = RGBColor.from_string(color_hex.upper())
        else:
            run.font.color.rgb = RGBColor(0, 0, 0)
        run.bold = bold_default
        run.italic = False  # 防止从模板段落/Normal 样式继承斜体
        self._apply_east_asia_font(run, font_name)

    def _set_outline_level(self, para, level: int):
        """Set paragraph outline level so headings appear in WPS/Word navigation pane."""
        pPr = para._element.get_or_add_pPr()
        outline = pPr.find(qn("w:outlineLvl"))
        if outline is None:
            outline = OxmlElement("w:outlineLvl")
            pPr.append(outline)
        outline.set(qn("w:val"), str(level))

    def _set_heading_style(self, doc: DocxDocument, para, level: int):
        """Apply built-in heading style so WPS shows headings in navigation pane."""
        style_name = f"Heading {level + 1}"
        try:
            style = doc.styles[style_name]
            para.style = style
        except KeyError:
            pass

    @staticmethod
    def _default_page_layout() -> dict:
        return {
            "version": 1,
            "sections": [{
                "id": "section-1",
                "name": "第 1 节",
                "linkedToPrevious": False,
                "differentFirstPage": False,
                "differentOddEven": False,
                "header": {"content": "", "alignment": "center"},
                "firstHeader": {"content": "", "alignment": "center"},
                "evenHeader": {"content": "", "alignment": "center"},
                "footer": {"content": "", "alignment": "center"},
                "firstFooter": {"content": "", "alignment": "center"},
                "evenFooter": {"content": "", "alignment": "center"},
                "showHeaderRule": True,
                "headerDistance": 15,
                "footerDistance": 15,
                "pageNumber": {
                    "enabled": True,
                    "position": "footer-outside",
                    "mode": "restart",
                    "startAt": 1,
                    "format": "arabic",
                    "showDash": True,
                },
            }],
        }

    def _normalize_page_layout(self, value: dict | None) -> dict:
        import copy

        fallback = self._default_page_layout()
        source = value if isinstance(value, dict) else {}
        raw_sections = source.get("sections") if isinstance(source.get("sections"), list) else []
        sections = []
        seen: set[str] = set()
        for index, raw in enumerate(raw_sections):
            item = raw if isinstance(raw, dict) else {}
            base = copy.deepcopy(fallback["sections"][0])
            base["id"] = f"section-{index + 1}"
            base["name"] = f"第 {index + 1} 节"
            for key in ("id", "name", "linkedToPrevious", "differentFirstPage", "differentOddEven", "showHeaderRule", "headerDistance", "footerDistance"):
                if key in item:
                    base[key] = item[key]
            for key in ("header", "firstHeader", "evenHeader", "footer", "firstFooter", "evenFooter"):
                if isinstance(item.get(key), dict):
                    base[key].update({k: v for k, v in item[key].items() if k in {"content", "alignment", "html"}})
            if isinstance(item.get("pageNumber"), dict):
                base["pageNumber"].update({k: v for k, v in item["pageNumber"].items() if k in {"enabled", "position", "mode", "startAt", "format", "showDash"}})
            # 节几何（纸张宽高/方向/边距/分栏/文字方向/背景）：导入逐节还原，
            # 导出按节写 pgSz/pgMar/w:cols/textDirection
            if isinstance(item.get("geometry"), dict):
                base["geometry"] = {k: v for k, v in item["geometry"].items()
                                    if k in {"size", "widthMm", "heightMm", "orientation", "margins", "columns", "textDirection", "background"}}
            section_id = str(base["id"] or f"section-{index + 1}")
            if section_id in seen:
                continue
            seen.add(section_id)
            sections.append(base)
        if not sections:
            sections = fallback["sections"]
        return {"version": 1, "sections": sections}

    def _section_config(self, section_id: str) -> dict:
        sections = self._page_layout.get("sections") or []
        for section in sections:
            if section.get("id") == section_id:
                return section
        return sections[0] if sections else self._default_page_layout()["sections"][0]

    def _resolved_section_config(self, section_id: str) -> dict:
        sections = self._page_layout.get("sections") or []
        own_index = next((i for i, item in enumerate(sections) if item.get("id") == section_id), 0)
        index = own_index
        visited: set[int] = set()
        while index > 0 and sections[index].get("linkedToPrevious") and index not in visited:
            visited.add(index)
            index -= 1
        if not sections:
            return self._default_page_layout()["sections"][0]
        resolved = sections[index]
        own = sections[own_index]
        if resolved is own:
            return resolved
        # “同前节”只继承页眉页脚内容；页码域（pgNumType）与节几何（pgSz/pgMar/
        # 分栏/文字方向）是节独立属性，始终用本节自身配置，与前端
        # resolvePageSectionChrome 语义一致。
        merged = dict(resolved)
        merged["pageNumber"] = own.get("pageNumber") or resolved.get("pageNumber") or {}
        merged["geometry"] = own.get("geometry") or resolved.get("geometry")
        return merged

    @staticmethod
    def _mm(value, fallback: float) -> float:
        try:
            return max(0.0, float(value))
        except (TypeError, ValueError):
            return fallback

    def _apply_page_geometry(self, section, page_margins: dict | None = None, geometry: dict | None = None):
        """节页面几何：纸张宽高/方向取节 geometry（导入逐节还原），边距
        geometry.margins 优先、回落文档级 page_margins，最后 GB/T 默认值。"""
        geometry = geometry if isinstance(geometry, dict) else {}
        geometry_margins = geometry.get("margins") if isinstance(geometry.get("margins"), dict) else None
        margins = geometry_margins or (page_margins if isinstance(page_margins, dict) else {}) or {}
        width_mm = self._mm(geometry.get("widthMm"), 210.0)
        height_mm = self._mm(geometry.get("heightMm"), 297.0)
        if width_mm <= 0:
            width_mm = 210.0
        if height_mm <= 0:
            height_mm = 297.0
        if str(geometry.get("orientation") or "portrait") == "landscape" and height_mm > width_mm:
            width_mm, height_mm = height_mm, width_mm
        section.page_width = Cm(width_mm / 10)
        section.page_height = Cm(height_mm / 10)
        section.top_margin = Cm(self._mm(margins.get("top"), 37) / 10)
        section.bottom_margin = Cm(self._mm(margins.get("bottom"), 35) / 10)
        section.left_margin = Cm(self._mm(margins.get("left"), 28) / 10)
        section.right_margin = Cm(self._mm(margins.get("right"), 26) / 10)
        self._apply_section_columns(section, geometry)
        self._apply_section_text_direction(section, geometry)

    @staticmethod
    def _apply_section_columns(section, geometry: dict | None):
        """分栏：栏数写 sectPr/w:cols（Word 标准多栏），1 栏清除显式栏数。"""
        try:
            count = int((geometry or {}).get("columns") or 1)
        except (TypeError, ValueError):
            count = 1
        sect_pr = section._sectPr
        cols = sect_pr.find(qn("w:cols"))
        if count >= 2:
            if cols is None:
                cols = OxmlElement("w:cols")
                sect_pr.append(cols)
            cols.set(qn("w:num"), str(count))
            cols.set(qn("w:space"), "425")
        elif cols is not None:
            for attr in (qn("w:num"), qn("w:space")):
                if cols.get(attr) is not None:
                    del cols.attrib[attr]

    @staticmethod
    def _apply_section_text_direction(section, geometry: dict | None):
        """文字方向：vertical 写 sectPr/w:textDirection=tbRlV（自右向左竖排）。"""
        direction = str((geometry or {}).get("textDirection") or "horizontal")
        sect_pr = section._sectPr
        existing = sect_pr.find(qn("w:textDirection"))
        if direction == "vertical":
            if existing is None:
                existing = OxmlElement("w:textDirection")
                sect_pr.append(existing)
            existing.set(qn("w:val"), "tbRlV")
        elif existing is not None:
            sect_pr.remove(existing)

    @staticmethod
    def _clear_story(story):
        for child in list(story._element):
            story._element.remove(child)
        return story.add_paragraph()

    def _append_page_field(self, para, config: dict):
        page_number = config.get("pageNumber") or {}
        if page_number.get("showDash", True):
            prefix = para.add_run("— ")
            self._set_run_font(prefix, "宋体", 14)
        begin = para.add_run()
        begin_el = OxmlElement("w:fldChar")
        begin_el.set(qn("w:fldCharType"), "begin")
        begin._element.append(begin_el)
        instr = para.add_run()
        instr_el = OxmlElement("w:instrText")
        instr_el.set(qn("xml:space"), "preserve")
        instr_el.text = " PAGE "
        instr._element.append(instr_el)
        end = para.add_run()
        end_el = OxmlElement("w:fldChar")
        end_el.set(qn("w:fldCharType"), "end")
        end._element.append(end_el)
        for run in (begin, instr, end):
            self._set_run_font(run, "宋体", 14)
        if page_number.get("showDash", True):
            suffix = para.add_run(" —")
            self._set_run_font(suffix, "宋体", 14)

    def _build_story(self, story, setting: dict, config: dict, number_align: str | None, is_header: bool = False, content_width_cm: float = 15.6):
        """构建页眉/页脚段落：文字与页码各自独立定位（对齐 WPS）。

        段落左对齐 + 中心/右两个制表位；内容按自身对齐落到左/中/右，
        页码按 number_align 落位，两者同槽时用全角空格连接。
        number_align 为 None 表示该 story 不含页码。
        """
        para = self._clear_story(story)
        para.alignment = WD_PARAGRAPH_ALIGNMENT.LEFT
        fmt = para.paragraph_format
        fmt.tab_stops.add_tab_stop(Cm(content_width_cm / 2.0), WD_TAB_ALIGNMENT.CENTER)
        fmt.tab_stops.add_tab_stop(Cm(content_width_cm), WD_TAB_ALIGNMENT.RIGHT)

        content = str(setting.get("content") or "")
        content_align = str(setting.get("alignment") or "left")
        page_number = config.get("pageNumber") or {}
        include_number = number_align is not None and bool(page_number.get("enabled", True))

        def slot_index(align: str) -> int:
            return {"left": 0, "center": 1, "right": 2}.get(align, 0)

        parts: list[tuple[str, int]] = []
        if content:
            parts.append(("content", slot_index(content_align)))
        if include_number:
            parts.append(("number", slot_index(number_align or "center")))

        # 同槽合并（内容在前，全角空格连接）；不同槽按位置升序排放
        merged_same_slot = len(parts) == 2 and parts[0][1] == parts[1][1]
        if not merged_same_slot:
            parts.sort(key=lambda item: item[1])

        position = 0
        for index, (kind, target) in enumerate(parts):
            for _ in range(target - position):
                tab = para.add_run("\t")
                self._set_run_font(tab, "宋体", 14)
            position = target
            if merged_same_slot and index == 1:
                separator = para.add_run("　")
                self._set_run_font(separator, "宋体", 14)
            if kind == "content":
                rich = str(setting.get("html") or "")
                if rich:
                    self._append_chrome_rich_runs(para, rich)
                else:
                    run = para.add_run(content)
                    self._set_run_font(run, "宋体", 14)
            else:
                self._append_page_field(para, config)

        if is_header and config.get("showHeaderRule"):
            p_pr = para._p.get_or_add_pPr()
            borders = p_pr.find(qn("w:pBdr"))
            if borders is None:
                borders = OxmlElement("w:pBdr")
                p_pr.append(borders)
            bottom = borders.find(qn("w:bottom"))
            if bottom is None:
                bottom = OxmlElement("w:bottom")
                borders.append(bottom)
            bottom.set(qn("w:val"), "single")
            bottom.set(qn("w:sz"), "4")
            bottom.set(qn("w:space"), "4")
            bottom.set(qn("w:color"), "CBD5E1")

    def _append_chrome_rich_runs(self, para, rich_html: str):
        """页眉页脚受限富文本 html → 带格式 runs（与导入 _runs_to_chrome_html 对称：
        b/i/u + span style color/font-size/font-family）。"""
        from docx.shared import RGBColor

        try:
            fragments = BeautifulSoup(rich_html, "html.parser")
        except Exception:
            run = para.add_run(rich_html)
            self._set_run_font(run, "宋体", 14)
            return

        def style_of(el):
            style = {}
            raw = el.get("style") if hasattr(el, "get") else None
            if raw:
                for part in str(raw).split(";"):
                    if ":" not in part:
                        continue
                    key, value = part.split(":", 1)
                    style[key.strip().lower()] = value.strip()
            return style

        def walk(node, fmt):
            for child in node.children:
                if isinstance(child, NavigableString):
                    text = str(child)
                    if not text:
                        continue
                    run = para.add_run(text)
                    # 先写基础字体（_set_run_font 会重置字号），再叠加富文本格式
                    size = fmt.get("font-size")
                    pt = fmt.get("pt", 14)
                    if size:
                        try:
                            pt = float(re.sub(r"[^0-9.]", "", size)) or pt
                        except Exception:
                            pass
                    family = fmt.get("font-family") or "宋体"
                    self._set_run_font(run, family.strip("'\""), pt)
                    if fmt.get("bold"):
                        run.bold = True
                    if fmt.get("italic"):
                        run.italic = True
                    if fmt.get("underline"):
                        run.underline = True
                    color = fmt.get("color")
                    if color:
                        try:
                            run.font.color.rgb = RGBColor.from_string(color.lstrip("#").upper()[:6])
                        except Exception:
                            pass
                    continue
                if not isinstance(child, Tag):
                    continue
                tag = child.name.lower()
                next_fmt = dict(fmt)
                if tag in ("b", "strong"):
                    next_fmt["bold"] = True
                elif tag in ("i", "em"):
                    next_fmt["italic"] = True
                elif tag == "u":
                    next_fmt["underline"] = True
                elif tag == "span":
                    for key, value in style_of(child).items():
                        if key in ("color", "font-size", "font-family") and value:
                            next_fmt[key] = value
                walk(child, next_fmt)

        walk(fragments, {})

    def _set_section_page_numbering(self, section, config: dict):
        page_number = config.get("pageNumber") or {}
        sect_pr = section._sectPr
        pg_num = sect_pr.find(qn("w:pgNumType"))
        if pg_num is None:
            pg_num = OxmlElement("w:pgNumType")
            sect_pr.append(pg_num)
        format_map = {
            "arabic": "decimal",
            "circle": "decimalEnclosedCircle",
            "dash": "numberInDash",
            "chinese": "chineseCounting",
            "upper-roman": "upperRoman",
            "lower-roman": "lowerRoman",
        }
        pg_num.set(qn("w:fmt"), format_map.get(page_number.get("format"), "decimal"))
        if page_number.get("mode", "restart") == "restart":
            try:
                start_at = max(1, int(page_number.get("startAt") or 1))
            except (TypeError, ValueError):
                start_at = 1
            pg_num.set(qn("w:start"), str(start_at))
        else:
            pg_num.attrib.pop(qn("w:start"), None)

    def _apply_section_layout(self, doc: DocxDocument, section, section_id: str):
        raw_config = self._section_config(section_id)
        config = self._resolved_section_config(section_id)
        # 节几何（纸张/方向/边距/分栏/文字方向）：导入逐节还原，导出逐节写回；
        # 无 geometry 的旧文档回落文档级 page_margins + A4 默认
        geometry = config.get("geometry") if isinstance(config.get("geometry"), dict) else None
        self._apply_page_geometry(section, self._page_margins, geometry)
        page_number = config.get("pageNumber") or {}
        position = str(page_number.get("position") or "footer-outside")
        in_header = position.startswith("header")
        needs_even = bool(config.get("differentOddEven")) or position.endswith("outside")
        settings = doc.settings.element
        even_marker = settings.find(qn("w:evenAndOddHeaders"))
        if needs_even and even_marker is None:
            settings.append(OxmlElement("w:evenAndOddHeaders"))

        section.different_first_page_header_footer = bool(config.get("differentFirstPage"))
        section.header_distance = Cm(self._mm(config.get("headerDistance"), 15) / 10)
        section.footer_distance = Cm(self._mm(config.get("footerDistance"), 15) / 10)

        linked = bool(raw_config.get("linkedToPrevious")) and len(doc.sections) > 1
        def story_setting(normal_key: str, first_key: str, even_key: str, *, first=False, even=False):
            if first and config.get("differentFirstPage"):
                source = config.get(first_key) or {}
            elif even and config.get("differentOddEven"):
                source = config.get(even_key) or {}
            else:
                source = config.get(normal_key) or {}
            return dict(source)

        # 页码独立于文字定位：外侧页码奇数页居右、偶数页居左（Word 需开启奇偶页不同）
        def number_align_for(even: bool = False):
            if position.endswith("outside"):
                return "left" if even else "right"
            return "center"

        try:
            content_width_cm = float(section.page_width.cm) - float(section.left_margin.cm) - float(section.right_margin.cm)
        except Exception:
            content_width_cm = 15.6

        stories = [
            (section.header, story_setting("header", "firstHeader", "evenHeader"), in_header, True, False),
            (section.footer, story_setting("footer", "firstFooter", "evenFooter"), not in_header, False, False),
        ]
        if hasattr(section, "first_page_header"):
            stories.extend([
                (section.first_page_header, story_setting("header", "firstHeader", "evenHeader", first=True), in_header, True, False),
                (section.first_page_footer, story_setting("footer", "firstFooter", "evenFooter", first=True), not in_header, False, False),
            ])
        if hasattr(section, "even_page_header"):
            stories.extend([
                (section.even_page_header, story_setting("header", "firstHeader", "evenHeader", even=True), in_header, True, True),
                (section.even_page_footer, story_setting("footer", "firstFooter", "evenFooter", even=True), not in_header, False, True),
            ])

        for story, setting, has_number, is_header, is_even_story in stories:
            story.is_linked_to_previous = linked
            if not linked:
                self._build_story(
                    story,
                    setting,
                    config,
                    number_align_for(even=is_even_story) if has_number else None,
                    is_header=is_header,
                    content_width_cm=content_width_cm,
                )

        self._set_section_page_numbering(section, config)

    def _add_flow_break(self, doc: DocxDocument, page_section: bool, section_id: str | None, section_break: bool):
        if section_break:
            section = doc.add_section(WD_SECTION_START.CONTINUOUS)
        elif page_section:
            section = doc.add_section(WD_SECTION_START.NEW_PAGE)
        else:
            doc.add_page_break()
            return
        self._active_section_id = str(section_id or self._active_section_id or "section-1")
        self._apply_section_layout(doc, section, self._active_section_id)

    def _setup_page(self, doc: DocxDocument, page_margins: dict | None = None):
        section = doc.sections[0]
        self._apply_page_geometry(section, page_margins)

    def _add_page_number_footer(self, doc: DocxDocument, section):
        """GB/T 9704 页码：4号宋体、一字线「— N —」；奇偶页脚分开，单页码居右空一字、双页码居左空一字。"""
        # 开启奇偶页不同页脚
        settings = doc.settings.element
        if settings.find(qn("w:evenAndOddHeaders")) is None:
            settings.append(OxmlElement("w:evenAndOddHeaders"))

        def build_footer(footer, align, indent_attr):
            footer.is_linked_to_previous = False
            para = footer.paragraphs[0] if footer.paragraphs else footer.add_paragraph()
            para.text = ""
            para.alignment = align
            # 「空一字」：4号字宽约 14pt
            if indent_attr == "right":
                para.paragraph_format.right_indent = Pt(14)
            else:
                para.paragraph_format.left_indent = Pt(14)

            prefix = para.add_run("— ")
            self._set_run_font(prefix, "宋体", 14)
            # PAGE 域三段式：begin / instrText / end
            r_begin = para.add_run()
            fld_begin = OxmlElement("w:fldChar")
            fld_begin.set(qn("w:fldCharType"), "begin")
            r_begin._element.append(fld_begin)
            r_instr = para.add_run()
            instr = OxmlElement("w:instrText")
            instr.set(qn("xml:space"), "preserve")
            instr.text = " PAGE "
            r_instr._element.append(instr)
            r_end = para.add_run()
            fld_end = OxmlElement("w:fldChar")
            fld_end.set(qn("w:fldCharType"), "end")
            r_end._element.append(fld_end)
            for r in (r_begin, r_instr, r_end):
                self._set_run_font(r, "宋体", 14)
            suffix = para.add_run(" —")
            self._set_run_font(suffix, "宋体", 14)

        build_footer(section.footer, WD_PARAGRAPH_ALIGNMENT.RIGHT, "right")
        if hasattr(section, "even_page_footer"):
            build_footer(section.even_page_footer, WD_PARAGRAPH_ALIGNMENT.LEFT, "left")

    def _get_inner_html(self, tag: Tag) -> str:
        return tag.decode_contents()
