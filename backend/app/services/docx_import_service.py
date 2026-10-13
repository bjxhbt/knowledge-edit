from __future__ import annotations

import html as html_mod
import logging
import os
import re
from dataclasses import dataclass, field
from io import BytesIO
from uuid import uuid4

from docx import Document
from docx.oxml.ns import qn
from lxml import etree

from app.core.config import settings
from app.services.image_utils import VECTOR_IMAGE_EXTS, placeholder_png, vector_to_png

logger = logging.getLogger(__name__)

# run 级分页符（w:br type=page）在 _render_single_run 输出的段内占位标记：
# _process_paragraph 据此切段并把符落为块级分页符节点（与编辑器序列化形态一致）。
# 用私用区字符避免与正文冲突（html.escape 不改写）。
DOCX_PAGE_BREAK_MARK = "\uE000PGBRK\uE001"


@dataclass
class ImportResult:
    html: str
    detected_title: str | None
    compressed_images: list[str] = field(default_factory=list)
    format_rules: dict | None = None
    page_layout: dict | None = None
    page_margins: dict | None = None
    # 知情降级提示：本管线不保留的物件清单（文本框/脚注/目录域…），空 = 无损失
    conversion_report: list[str] = field(default_factory=list)


class DocxImportService:
    """Convert DOCX to HTML for the web editor.

    Walks doc.element.body children directly to preserve paragraph/table/list
    interleaving order. Supports headings, lists, tables, images, color,
    font-size, strikethrough, bold, italic, underline.

    Heading detection uses two strategies:
    1. Style name matching (Heading 1, 标题 2, etc.)
    2. Font+size heuristics for documents that don't use built-in heading styles

    Auto-numbering patterns in heading text are stripped so that the CSS
    ::before counters take over without double-numbering.
    """

    # Regex patterns for stripping existing heading numbering
    # h2 style: 一、二、三、... (Chinese ideographic + comma)
    _RE_H2_NUM = re.compile(r'^[一二三四五六七八九十]+、\s*')
    # h3 style: （一）（二）... or (一)(二)...
    _RE_H3_NUM = re.compile(r'^[（(][一二三四五六七八九十]+[）)]\s*')
    # h4 style: 1. 2. 3. ... or 1、 2、 3、 ...
    _RE_H4_NUM = re.compile(r'^\d+[.、．]\s*')
    # h5 style: （1）（2）... or (1)(2)...
    _RE_H5_NUM = re.compile(r'^[（(]\d+[）)]\s*')

    # Font name → heading level mapping (for heuristic detection)
    # These are common font names used in Chinese government documents
    _TITLE_FONTS = {"长城小标宋体", "长城小标宋体A", "方正小标宋", "方正小标宋体",
                    "华文中宋", "小标宋体"}
    _H2_FONTS = {"黑体", "SimHei", "华文中宋"}
    _H3_FONTS = {"楷体_GB2312", "楷体", "KaiTi", "KaiTi_GB2312", "华文楷体"}

    # Images larger than this threshold are auto-compressed
    COMPRESS_THRESHOLD = 2 * 1024 * 1024

    def __init__(self) -> None:
        self._image_dir: str | None = None
        self._compressed_images: list[str] = []
        # 当前 import 的节序（0 基）：段落级 sectPr 边界递增；run 级分页符
        # 落节点时用它写所属节 id（普通分页符不换节）
        self._import_section_index: int = 0
        # 各标题级被剥离的手打编号格式（level → NumberingFormat）：原文编号
        # 剥离后由编号体系按原格式重建，其余层级显式 none
        self._stripped_numbering: dict[int, str] = {}
        # 样式级标题编号计数器（abstractNumId → {ilvl: 当前值}）
        self._heading_num_counters: dict[str, dict[int, int]] = {}
        # ul 分组键 → 项目符号字符（Wingdings 等映射后）
        self._list_marker_cache: dict[str, str] = {}
        # numId → 是否公文式多级编号（gov-ml 映射判定缓存）
        self._gov_ml_num_cache: dict[str, bool] = {}
        # 列表分组键 → 缩进像素（原文 w:ind left，编号贴边 + 悬挂缩进语义）
        self._list_padding_cache: dict[str, int] = {}
        # 段落样式名 → run 级格式默认值（样式链解析缓存）
        self._run_style_cache: dict[str, dict] = {}
        # 段落样式名 → 生效字体（样式链 + 主题解析缓存）
        self._style_font_cache: dict[str, str] = {}
        # word/theme 字体表缓存（None = 本轮未解析）
        self._theme_font_cache: dict | None = None
        # 当前 convert 的 Document（run 级主题字体解析用）
        self._current_doc: Document | None = None
        # 脚注/尾注转括注的状态（convert() 每次重置）
        self._footnote_texts: dict[str, str] = {}
        self._endnote_texts: dict[str, str] = {}
        self._footnote_used: list[str] = []
        self._endnote_used: list[str] = []

    def convert(self, data: bytes, upload_dir: str | None = None) -> ImportResult:
        if upload_dir:
            self._image_dir = os.path.join(upload_dir, "images")
            os.makedirs(self._image_dir, exist_ok=True)
        else:
            self._image_dir = None
        self._compressed_images = []
        self._stripped_numbering = {}
        self._heading_num_counters = {}
        self._list_marker_cache = {}
        self._list_padding_cache = {}
        self._gov_ml_num_cache = {}
        self._run_style_cache = {}
        self._style_font_cache = {}
        self._theme_font_cache = None
        self._unwrapped_ins_count = 0
        # 脚注/尾注：id → 纯文本，正文引用转文末括注；_footnote_used 记出现顺序
        self._footnote_texts: dict[str, str] = {}
        self._endnote_texts: dict[str, str] = {}
        self._footnote_used: list[str] = []
        self._endnote_used: list[str] = []

        doc = Document(BytesIO(data))
        self._current_doc = doc
        self._footnote_texts = self._load_notes_part(doc, "/word/footnotes.xml")
        self._endnote_texts = self._load_notes_part(doc, "/word/endnotes.xml")
        parts: list[str] = []
        detected_title: str | None = None
        # 列表装配：连续同 numId+ilvl 的项并入当前层，ilvl 变化构建嵌套
        # （多级列表 1./1.1. 此前被拍平成同级，层级语义丢失）
        open_stack: list[dict] = []

        def close_one() -> None:
            entry = open_stack.pop()
            parts.append(entry["close"])

        def close_all_lists() -> None:
            while open_stack:
                close_one()

        def open_level(list_key: str, ilvl: int) -> None:
            style = ""
            pad = self._list_padding_cache.get(list_key)
            if pad is not None:
                style += f"padding-left: {pad}px;"
            list_tag = "ol" if list_key.startswith("ol:") else "ul"
            if list_tag == "ul":
                marker = self._list_marker_cache.get(list_key)
                if marker:
                    style += f"list-style-type: '{marker}';"
            # 公文式多级编号（一、（一）、1.、（1））→ 顶层 ol 挂 gov-ml：编号
            # 由编辑器 CSS 计数器接管，导出再还原为 Word 真多级列表对象（与
            # 编辑器内开启多级列表、docx_export 的 gov_ml 分支同一语义）。
            # 仅挂顶层（ilvl==0 开启时）：嵌套 ol 是 gov-ml 的层级结构，类放
            # 外层即可；仅编号法键（ol:<numId>:<ilvl>）参与，样式法列表无编号
            # 定义可查。同一 numId 被正文打断再续的两组，Word 语义续号而编辑器
            # CSS 计数器按列表重计——极端场景，暂不处理。
            cls = ""
            if list_tag == "ol" and ilvl == 0:
                key_parts = list_key.split(":")
                if len(key_parts) >= 3 and key_parts[1].isdigit() and self._is_gov_multilevel_list(key_parts[1], doc):
                    cls = ' class="gov-ml"'
            if style:
                open_tag = f'<{list_tag}{cls} style="{style.rstrip("; ")}">'
            else:
                open_tag = f"<{list_tag}{cls}>"
            close_tag = f"</{list_tag}>"
            if open_stack and ilvl > open_stack[-1]["ilvl"]:
                # 嵌套层：塞进上一个 li 的内部（摘掉其收尾，关闭时补回）
                last = parts[-1].rstrip() if parts else ""
                if last.endswith("</li>"):
                    parts[-1] = last[: last.rfind("</li>")]
                    close_tag += "</li>"
            parts.append(open_tag)
            open_stack.append({"ilvl": ilvl, "close": close_tag, "group": list_key.rsplit(":", 1)[0]})

        def emit(html_str: str | None, list_key: str | None) -> None:
            if html_str is None:
                return
            if list_key is None:
                close_all_lists()
                parts.append(html_str)
                return
            group, _, ilvl_str = list_key.rpartition(":")
            try:
                ilvl = int(ilvl_str)
            except ValueError:
                # 样式法列表键尾段是样式名（如 ol:style:List Number）：组名保持
                # rpartition 结果、ilvl 兜底 0——不能把整个键当组名，否则与
                # open_level 记录的组不一致，每个条目都会被关闭重开成单条目列表
                ilvl = 0
                if not group:
                    group = list_key
            while open_stack and (open_stack[0]["group"] != group or ilvl < open_stack[-1]["ilvl"]):
                close_one()
            if not open_stack or open_stack[-1]["group"] != group or ilvl > open_stack[-1]["ilvl"]:
                open_level(list_key, ilvl)
            parts.append(html_str)

        body = doc.element.body
        # 修订（Track Changes）导入语义 = 接受全部修订：w:ins（插入）原地解包为
        # 子元素，覆盖段内 run、正文级整段、表格内所有层级——此前 w:ins 包裹的
        # 插入文本整段被静默跳过（主循环只认 p/tbl/sdt）。w:del（删除）不解：
        # 其文本是 w:delText，渲染只读 w:t 天然排除，正文级 w:del 仍被主循环跳过。
        self._unwrapped_ins_count = self._unwrap_insert_revisions(body)
        self._import_section_index = 0
        for child in body:
            tag = etree.QName(child).localname
            # 文本框/形状文字（红头、版记框常用载体）：run 渲染只认 w:t 直属子节点，
            # txbxContent 内的段落本来会静默丢失——线性化为锚点块之后的普通段落
            textbox_htmls = self._extract_textbox_paragraphs(child, doc)

            if tag == "p":
                # 段落级 sectPr = 节边界（该段是前一节的末段）：
                # 输出分节符 div 供编辑器/导出按节切分（WPS 导入语义）。
                # w:type 缺省即 nextPage：普通分节符 → 分页分节符（强制换页）；
                # continuous → 连续分节符（仅换节不换页）。
                p_sect = child.find(qn("w:pPr") + "/" + qn("w:sectPr"))
                html_str, list_key = self._process_paragraph(child, doc)
                if html_str is not None:
                    emit(html_str, list_key)
                    # Title detection: first h1
                    if detected_title is None and html_str.startswith("<h1>"):
                        detected_title = self._extract_text(child)
                    elif detected_title is None and self._extract_text(child).strip():
                        detected_title = self._extract_text(child)
                if p_sect is not None:
                    close_all_lists()
                    self._import_section_index += 1
                    section_id = f"section-{self._import_section_index + 1}"
                    sect_type = p_sect.find(qn("w:type"))
                    is_continuous = sect_type is not None and sect_type.get(qn("w:val")) == "continuous"
                    if is_continuous:
                        parts.append(f'<div data-gov-section-break="true" data-gov-section-id="{section_id}"></div>')
                    else:
                        parts.append(
                            f'<div data-gov-page-break="true" data-gov-break-kind="page-section" '
                            f'data-gov-section-id="{section_id}"></div>'
                        )

            elif tag == "tbl":
                close_all_lists()
                table_html = self._process_table(child, doc)
                if table_html:
                    parts.append(table_html)

            elif tag == "sdt":
                # Structured document tag — process inner content
                close_all_lists()
                sdt_content = child.find(qn("w:sdtContent"))
                if sdt_content is not None:
                    for sdt_child in sdt_content:
                        sdt_tag = etree.QName(sdt_child).localname
                        if sdt_tag == "p":
                            html_str, list_key = self._process_paragraph(sdt_child, doc)
                            if html_str is not None:
                                emit(html_str, list_key)
                        elif sdt_tag == "tbl":
                            close_all_lists()
                            table_html = self._process_table(sdt_child, doc)
                            if table_html:
                                parts.append(table_html)

            for tb_html in textbox_htmls:
                emit(tb_html, None)

        close_all_lists()

        # 脚注/尾注转文末括注：正文引用处已落 [N] 角标，此处按出现顺序追加内容段落
        for used, texts in ((self._footnote_used, self._footnote_texts), (self._endnote_used, self._endnote_texts)):
            for i, note_id in enumerate(used, 1):
                note_text = (texts.get(note_id) or "").strip()
                if note_text:
                    parts.append(f"<p>[{i}] {html_mod.escape(note_text)}</p>")

        html = "\n".join(parts)
        rules = self._extract_format_rules(body, doc)
        rules = self._enrich_rules_with_style_defaults(rules, doc)
        # 视觉保真：把规则物化为块级 inline 样式——编辑器/导出/嵌入页三端
        # 都按原文字号行距渲染，不再回落 GB/T 默认（否则 2 页文档撑成 6 页）
        if rules:
            html = self._materialize_inline_styles(html, rules)
        return ImportResult(
            html=html,
            detected_title=detected_title,
            compressed_images=self._compressed_images,
            format_rules=rules,
            page_layout=self._parse_page_layout(doc),
            page_margins=self._parse_page_margins(doc),
            conversion_report=self._scan_unsupported_parts(doc),
        )

    def _scan_unsupported_parts(self, doc) -> list[str]:
        """转换报告：盘点本管线不保留/改形态的物件，把静默丢弃变成知情降级
        （WPS/Word 导入均有同类提示）。只在确有损失时产出条目。"""
        report: list[str] = []
        body = doc.element.body
        # 文本框/形状文字：主循环已把含文字的线性化为普通段落；纯图形（无文字）
        # 无从转换，仍是损失
        textboxes = body.findall(".//" + qn("w:txbxContent"))
        with_text = [
            tc for tc in textboxes if "".join(t.text or "" for t in tc.findall(".//" + qn("w:t"))).strip()
        ]
        if with_text:
            report.append(f"{len(with_text)} 个文本框已转为普通段落（框线/环绕位置不保留）")
        pure_shapes = len(textboxes) - len(with_text)
        if pure_shapes:
            report.append(f"{pure_shapes} 个图形对象未转换")
        ole_count = len(body.findall(".//" + qn("w:object"))) + len(body.findall(".//" + qn("w:oleObject")))
        if ole_count:
            report.append(f"{ole_count} 个嵌入对象（公式/OLE）未转换")
        # 目录域：缓存文本已随段落导出，但「更新目录」能力不保留
        toc_instrs = [t for t in body.findall(".//" + qn("w:instrText")) if (t.text or "").strip().upper().startswith("TOC")]
        if toc_instrs:
            report.append("目录域已转为静态文本（内容保留，自动更新不保留）")
        # 脚注/尾注：引用处落 [N] 角标、文末追加括注段落（页面位置不保留）
        if self._footnote_used or self._endnote_used:
            report.append(f"{len(self._footnote_used) + len(self._endnote_used)} 个脚注/尾注已转为文末括注段落")
        return report

    @staticmethod
    def _load_notes_part(doc: Document, partname: str) -> dict[str, str]:
        """读 word/footnotes.xml 或 endnotes.xml：id → 纯文本（-1/0 是分隔符定义，
        跳过）。供脚注/尾注引用转文末括注；部件缺失或解析失败返回空（与无脚注同路）。"""
        from lxml import etree

        try:
            notes_part = next(p for p in doc.part.package.iter_parts() if str(p.partname) == partname)
            root = etree.fromstring(notes_part.blob)
        except (StopIteration, etree.XMLSyntaxError, AttributeError, OSError):
            return {}
        texts: dict[str, str] = {}
        for fn in root.findall(qn("w:footnote")):
            fid = fn.get(qn("w:id"))
            if fid in (None, "-1", "0"):
                continue
            paras = [
                "".join(t.text or "" for t in p.findall(".//" + qn("w:t")))
                for p in fn.findall(qn("w:p"))
            ]
            text = " ".join(t for t in paras if t.strip()).strip()
            if text:
                texts[fid] = text
        return texts

    def _extract_textbox_paragraphs(self, elem: etree._Element, doc: Document) -> list[str]:
        """提取元素内全部文本框（w:txbxContent）中的段落，线性化为普通段落 HTML。

        红头文件的红头、版记、印章说明常装在文本框里，主循环的 run 渲染只读
        w:t 直属子节点、不进 txbxContent——不提取即整块静默丢失。位置/框线
        无法保留（线性化）；含无文字的纯图形由转换报告另行盘点。"""
        results: list[str] = []
        try:
            boxes = elem.findall(".//" + qn("w:txbxContent"))
        except Exception:  # noqa: BLE001
            return results
        for box in boxes:
            for p_elem in box.findall(qn("w:p")):
                try:
                    html_str, _list_key = self._process_paragraph(p_elem, doc)
                except Exception:  # noqa: BLE001
                    continue
                if html_str:
                    results.append(html_str)
        return results

    # ---- 视觉保真：样式默认值物化 ----

    _RULES_STYLE_MAP = {"p": "Normal", "h1": "Heading 1", "h2": "Heading 2", "h3": "Heading 3", "h4": "Heading 4", "h5": "Heading 5"}

    def _style_chain_spacing(self, doc: Document, style_name: str) -> dict:
        """沿 basedOn 链收集样式级 w:spacing（行距/段前/段后）。

        Word 文档的行距与段间距多定义在样式上（如 Normal 的 line=288 auto
        即 1.2 倍行距、afterLines=20 即段后 0.2 行），段落直接格式里没有——
        只读段落会全部漏掉。沿链取第一个显式值，与字号继承同语义。
        """
        try:
            node = doc.styles[style_name]
        except (KeyError, ValueError):
            return {}
        found: dict[str, str] = {}
        want = ("beforeLines", "afterLines", "before", "after", "line", "lineRule")
        while node is not None:
            try:
                pPr = node.element.find(qn("w:pPr"))
                spacing = pPr.find(qn("w:spacing")) if pPr is not None else None
                if spacing is not None:
                    for attr in want:
                        if attr not in found and spacing.get(qn(f"w:{attr}")):
                            found[attr] = spacing.get(qn(f"w:{attr}"))
                if len(found) == len(want):
                    break
            except Exception:  # noqa: BLE001
                pass
            node = node.base_style
        return found

    @staticmethod
    def _font_natural_line_factor(font_family: str | None) -> float:
        """字体自然单倍行高系数（行高/字号）。

        Word/WPS 的「N 倍行距」= N × 字体自然单倍行高，而 CSS line-height
        的倍数直接乘字号——直接把 Word 的 1.2 倍写成 CSS 1.2 会比原文密
        约 20%（宋体 12pt 实测：原文行距 21.8pt = 1.2 × 1.514 × 12）。
        系数按主流中文字体实测标定：宋体/仿宋/楷体/黑体 1.514（WPS 渲染），
        微软雅黑 1.32（字体 hhea 度量），未知字体维持此前 CSS 近似 1.3。
        """
        fam = (font_family or "").strip()
        if "雅黑" in fam or "YaHei" in fam:
            return 1.32
        if any(k in fam for k in ("宋", "仿宋", "FangSong", "楷", "KaiTi", "黑", "SimHei", "SimSun")):
            return 1.514
        return 1.3

    def _enrich_rules_with_style_defaults(self, rules: dict | None, doc: Document) -> dict | None:
        """规则补齐样式链继承值（字号/字体/行距/段前段后）。

        Word 里段落字号多继承自样式链（run 无显式 sz），此前规则收集不到
        fontSize——编辑器便回落 GB/T 三号 16pt，视觉完全走样。行距、段前段后
        同理定义在样式链上，直接收集拿不到，需沿链解析后物化。
        """
        if rules is None:
            return None
        rules = dict(rules)
        default_fam, default_sz = self._doc_default_font(doc)
        for tag, style_name in self._RULES_STYLE_MAP.items():
            bucket = rules.get(tag)
            if bucket is None and tag != "p":
                continue
            bucket = dict(bucket or {})
            try:
                style = doc.styles[style_name]
            except (KeyError, ValueError):
                style = None
            # 字体沿链解析（raw rFonts + 主题引用，eastAsia 优先）；字号沿用
            # python-docx 字号语义（sz 显式值沿链继承）
            fam = self._style_chain_font(doc, style_name)
            node = style
            sz = None
            while node is not None:
                try:
                    if sz is None and node.font.size:
                        sz = node.font.size.pt
                except Exception:  # noqa: BLE001
                    pass
                if sz:
                    break
                node = node.base_style
            # 样式链无字号时回退 docDefaults rPrDefault（很多模板——含
            # python-docx 默认模板——的生效字号只定义在这里）；此前缺失时
            # 列表等无直接格式的段落回落 GB 16pt，与原文 11pt 差一档
            if sz is None and default_sz is not None:
                sz = default_sz
            if fam is None and default_fam:
                fam = default_fam
            if not bucket.get("fontSize") and sz:
                bucket["fontSize"] = f"{sz:g}pt"
            if not bucket.get("fontFamily") and fam:
                bucket["fontFamily"] = fam
            # 字号归一化：收集自 run 的值可能是裸数字（CSS font-size:12 无效）
            fs_val = bucket.get("fontSize")
            if fs_val and re.fullmatch(r"[\d.]+", str(fs_val)):
                bucket["fontSize"] = f"{fs_val}pt"
            # 行距/段前段后：段落直接格式缺省时沿样式链取值。Word/WPS 的
            # 「N 倍行距」相对字体自然单倍行高，CSS 倍数直接乘字号——须乘
            # 字体自然行高系数才与原文渲染一致（宋体 1.2 倍 → CSS 1.817）
            factor = self._font_natural_line_factor(bucket.get("fontFamily"))
            spacing = self._style_chain_spacing(doc, style_name)
            raw_lh = bucket.get("lineHeight")
            if raw_lh and re.fullmatch(r"[\d.]+", str(raw_lh)):
                # 收集自段落直接格式的 auto 行距是 Word 倍数，同样乘系数
                bucket["lineHeight"] = f"{round(float(raw_lh) * factor, 3):g}"
            if not bucket.get("lineHeight") and spacing.get("line"):
                try:
                    lv = int(spacing["line"])
                    if spacing.get("lineRule") in ("exact", "atLeast"):
                        bucket["lineHeight"] = f"{lv / 20:g}pt"
                    else:
                        bucket["lineHeight"] = f"{round(lv / 240 * factor, 3):g}"
                except ValueError:
                    pass
            if not bucket.get("lineHeight"):
                bucket["lineHeight"] = f"{factor:g}"
            # 段前/段后：行单位（beforeLines/afterLines 百分之几行）按
            # 「1 行 = 文档默认字号 12pt」折算（WPS/Word 中文文档行单位实测：
            # 段前 0.5 行在 14pt 标题上渲染 6pt = 0.5×12，而非 0.5×自身字号
            # ×行距系数）；无默认字号信息时按自身字号兜底
            font_pt = sz
            fs_match = re.fullmatch(r"([\d.]+)pt", str(bucket.get("fontSize") or ""))
            if fs_match:
                font_pt = float(fs_match.group(1))
            if font_pt:
                try:
                    normal_style = doc.styles["Normal"]
                    normal_sz = normal_style.font.size.pt if normal_style.font.size else (default_sz or 12.0)
                except (KeyError, ValueError, AttributeError):
                    normal_sz = default_sz or 12.0

                def _lines_to_em(lines: float) -> str:
                    return f"{round(lines * normal_sz / font_pt, 3):g}em"

                if spacing.get("beforeLines") and not bucket.get("marginTop"):
                    bucket["marginTop"] = _lines_to_em(int(spacing["beforeLines"]) / 100)
                if spacing.get("afterLines") and not bucket.get("marginBottom"):
                    bucket["marginBottom"] = _lines_to_em(int(spacing["afterLines"]) / 100)
                if not bucket.get("marginTop") and spacing.get("before"):
                    try:
                        bucket["marginTop"] = f"{round(int(spacing['before']) / 20 / font_pt, 3):g}em"
                    except ValueError:
                        pass
                if not bucket.get("marginBottom") and spacing.get("after"):
                    try:
                        bucket["marginBottom"] = f"{round(int(spacing['after']) / 20 / font_pt, 3):g}em"
                    except ValueError:
                        pass
            # 正文无缩进信息 = 原文顶格；显式清零避免编辑器默认 2em 缩进
            if tag == "p" and not bucket.get("textIndent"):
                bucket["textIndent"] = "0"
            rules[tag] = bucket
        # 列表项与表格单元格沿用正文规则（收集器跳过列表段/表格不在段落收集
        # 范围，无独立 bucket——不补则渲染回落 GB/T 16pt/28pt，页数翻倍）
        p_rule = rules.get("p") or {}
        li_rule = dict(rules.get("li") or {})
        for key in ("fontFamily", "fontSize", "lineHeight", "marginTop", "marginBottom"):
            if p_rule.get(key) and not li_rule.get(key):
                li_rule[key] = p_rule[key]
        # li 收集自 run 的 fontSize 是无单位数字（如 "12"）——不补单位会被
        # 当作 px 渲染（12px=9pt），列表字号比正文小一档
        li_fs = li_rule.get("fontSize")
        if li_fs and re.fullmatch(r"[\d.]+", str(li_fs)):
            li_rule["fontSize"] = f"{li_fs}pt"
        if li_rule:
            rules["li"] = li_rule
        return rules

    def _materialize_inline_styles(self, html: str, rules: dict) -> str:
        """把规则以 inline style 写进块级元素（已有属性优先，不覆盖显式值）。

        缩进（text-indent）是逐段属性：原文带 w:ind 的段落已在逐段直接样式里
        带内联缩进，标签级规则不得把某几段的缩进统一刷给全部段落（原文顶格的
        标题会被误加 2 字符缩进）。缺省段落循环后单独补 text-indent:0 顶格，
        同时抑制编辑器默认 2em 缩进。"""
        from bs4 import BeautifulSoup

        prop_map = {
            "fontFamily": "font-family",
            "fontSize": "font-size",
            "lineHeight": "line-height",
            "marginTop": "margin-top",
            "marginBottom": "margin-bottom",
            "textAlign": "text-align",
        }
        soup = BeautifulSoup(html, "html.parser")
        for tag_name, element_rule in rules.items():
            if tag_name not in ("p", "h1", "h2", "h3", "h4", "h5", "li"):
                continue
            # 缩进逐段处理，标签规则剔除 textIndent
            element_rule = {k: v for k, v in element_rule.items() if k != "textIndent"}
            for el in soup.find_all(tag_name):
                existing = el.get("style") or ""
                existing_props = {seg.split(":", 1)[0].strip().lower() for seg in existing.split(";") if ":" in seg}
                additions = [
                    f"{css_key}: {element_rule[rule_key]}"
                    for rule_key, css_key in prop_map.items()
                    if element_rule.get(rule_key) and css_key not in existing_props
                ]
                if additions:
                    merged = (existing.rstrip(";") + "; " if existing else "") + "; ".join(additions)
                    el["style"] = merged
        # 缩进兜底：无逐段缩进的段落显式顶格（原文没有缩进就不加，同时抑制
        # 编辑器默认 2em 缩进）
        for el in soup.find_all(["p", "h1", "h2", "h3", "h4", "h5", "li"]):
            existing = el.get("style") or ""
            existing_props = {seg.split(":", 1)[0].strip().lower() for seg in existing.split(";") if ":" in seg}
            if "text-indent" not in existing_props:
                merged = (existing.rstrip(";") + "; " if existing else "") + "text-indent: 0"
                el["style"] = merged
        # 表格字体规则下放单元格（与导出端 mergeFontStyle 同语义）；表格无
        # 独立规则时沿用正文规则——否则单元格回落 GB/T 16pt/28pt，表格页数翻倍
        table_rule = rules.get("table") or {}
        p_rule = rules.get("p") or {}
        font_props = []
        for k, css in (("fontFamily", "font-family"), ("fontSize", "font-size"), ("lineHeight", "line-height")):
            value = table_rule.get(k) or p_rule.get(k)
            if value:
                font_props.append(f"{css}: {value}")
        if font_props:
            for cell in soup.find_all(["td", "th"]):
                existing = cell.get("style") or ""
                existing_props = {seg.split(":", 1)[0].strip().lower() for seg in existing.split(";") if ":" in seg}
                additions = [p for p in font_props if p.split(":", 1)[0].strip() not in existing_props]
                if additions:
                    merged = (existing.rstrip(";") + "; " if existing else "") + "; ".join(additions)
                    cell["style"] = merged
        return str(soup)

    def _parse_page_margins(self, doc: Document) -> dict | None:
        """首节页边距（mm）——编辑器纸张与导出按原文档边距渲染。"""
        try:
            return self._parse_page_margins_of_section(doc.sections[0])
        except Exception:  # noqa: BLE001
            return None

    @staticmethod
    def _parse_page_margins_of_section(section) -> dict:
        """单节页边距（mm），供逐节几何（page_layout.sections[].geometry）复用。"""
        return {
            "top": round(section.top_margin.mm, 1),
            "right": round(section.right_margin.mm, 1),
            "bottom": round(section.bottom_margin.mm, 1),
            "left": round(section.left_margin.mm, 1),
        }

    # ---- 页眉页脚/分节解析（与 DocxExportService 对称，导入还原节级版式） ----

    _FMT_TO_FORMAT = {
        "decimal": "arabic",
        "decimalEnclosedCircle": "circle",
        "numberInDash": "dash",
        "chineseCounting": "chinese",
        "upperRoman": "upper-roman",
        "lowerRoman": "lower-roman",
    }

    @staticmethod
    def _hf(content: str = "", alignment: str = "center") -> dict:
        return {"content": content, "alignment": alignment}

    def _story_setting(self, story) -> dict:
        """读 header/footer story：拼接文字、取对齐、检测下边线、runs 富文本转白名单 html。"""
        if story is None:
            return self._hf()
        if self._story_has_page_field(story):
            self._strip_number_decoration_runs(story)
        texts: list[str] = []
        align = "left"
        has_rule = False
        rich_parts: list[str] = []
        has_rich = False
        for para in story.paragraphs:
            texts.append(para.text.strip())
            rich_parts.append(self._runs_to_chrome_html(para.runs))
            if align != "left":
                continue
            # 本系统导出用制表位布局（段左对齐 + 中/右制表位）：文字前的
            # tab 数即槽位——1 个 tab=居中、2 个=右；无 tab 或显式 jc 优先。
            jc = para.alignment
            if jc is not None and "CENTER" in str(jc):
                align = "center"
            elif jc is not None and "RIGHT" in str(jc):
                align = "right"
            else:
                lead_tabs = 0
                for run in para.runs:
                    text = run.text or ""
                    lead_tabs += len(text) - len(text.lstrip("\t"))
                    if text.strip():
                        break
                align = "center" if lead_tabs >= 1 else "right" if lead_tabs >= 2 else "left"
            p_pr = para._p.find(qn("w:pPr"))
            if p_pr is not None and p_pr.find(qn("w:pBdr") + "/" + qn("w:bottom")) is not None:
                has_rule = True
        rich = "".join(rich_parts)
        # 存在任何格式标记（非纯转义文本）才保留 html，避免无谓负载
        has_rich = bool(re.search(r"<[biu]|style=", rich))
        return self._hf("".join(t for t in texts if t), align) | {
            "_rule": has_rule,
            **({"html": rich} if has_rich else {}),
        }

    def _runs_to_chrome_html(self, runs) -> str:
        """页眉页脚 runs → 白名单 html（b/i/u + color/font-size/font-family）。"""
        parts: list[str] = []
        for run in runs:
            text = run.text or ""
            # 纯 tab/空白 run 是槽位布局机制，不属于富文本内容
            if not text.strip():
                continue
            escaped = html_mod.escape(text)
            styles: list[str] = []
            font = run.font
            try:
                color = font.color
                if color is not None and color.rgb is not None and str(color.rgb) not in ("000000", "auto"):
                    styles.append(f"color:#{color.rgb}")
            except Exception:
                pass
            # 14pt 是本系统页眉默认字号，不视为富文本
            if font.size is not None:
                try:
                    pt = round(float(font.size.pt))
                    if pt != 14:
                        styles.append(f"font-size:{pt}pt")
                except Exception:
                    pass
            name = None
            try:
                name = font.name
            except Exception:
                pass
            r_fonts = run._element.find(qn("w:rPr") + "/" + qn("w:rFonts")) if run._element is not None else None
            east = r_fonts.get(qn("w:eastAsia")) if r_fonts is not None else None
            family = east or name
            if family and family not in ("宋体", "SimSun"):
                styles.append(f"font-family:'{family}'")
            bold = bool(font.bold)
            italic = bool(font.italic)
            underline = bool(font.underline)
            if styles:
                escaped = f'<span style="{"; ".join(styles)}">{escaped}</span>'
            if bold:
                escaped = f"<b>{escaped}</b>"
            if italic:
                escaped = f"<i>{escaped}</i>"
            if underline:
                escaped = f"<u>{escaped}</u>"
            parts.append(escaped)
        return "".join(parts)

    def _strip_number_decoration_runs(self, story) -> None:
        """页码字段两侧的纯横线装饰 run 就地清空。

        本系统导出在 PAGE 字段前后写「— 」「 —」装饰横线（docx_export_service
        ._append_page_field）；导入若把它们并进页眉页脚 content，与编辑器页码
        自身的横线渲染叠加成双横线，且每代导入导出循环持续累积——回传的 DOCX
        再 intake 一次就多一层横线。只清字段紧邻的纯横线 run，字段本身保留
        （_story_has_page_field 仍据此判定页码区与位置）。
        """
        for para in story.paragraphs:
            runs = list(para.runs)
            field_idx = [
                i for i, r in enumerate(runs)
                if r._element.find(qn("w:fldChar")) is not None
                or r._element.find(qn("w:instrText")) is not None
            ]
            if not field_idx:
                continue
            for idx in (min(field_idx) - 1, max(field_idx) + 1):
                if 0 <= idx < len(runs):
                    text = runs[idx].text or ""
                    if text and not text.strip("—―─–-· \u3000\t"):
                        run_el = runs[idx]._element
                        for t in run_el.findall(qn("w:t")):
                            run_el.remove(t)

    def _story_has_page_field(self, story) -> bool:
        if story is None:
            return False
        xml = story._element.xml if hasattr(story, "_element") else ""
        return "PAGE" in xml and "fldChar" in xml

    def _parse_page_layout(self, doc: Document) -> dict | None:
        try:
            sections_out: list[dict] = []
            even_odd = doc.settings.element.find(qn("w:evenAndOddHeaders")) is not None
            for index, section in enumerate(doc.sections):
                header = self._story_setting(section.header)
                footer = self._story_setting(section.footer)
                first_header = self._story_setting(getattr(section, "first_page_header", None))
                first_footer = self._story_setting(getattr(section, "first_page_footer", None))
                even_header = self._story_setting(getattr(section, "even_page_header", None))
                even_footer = self._story_setting(getattr(section, "even_page_footer", None))
                rule = header.pop("_rule", False) or first_header.pop("_rule", False)
                for s in (footer, first_footer, even_header, even_footer):
                    s.pop("_rule", None)

                # 页码：域所在 story 决定 zone；对齐 center→*-center 否则近似 *-outside
                number_zone = "footer"
                if self._story_has_page_field(section.header):
                    number_zone = "header"
                number_enabled = self._story_has_page_field(section.footer) or number_zone == "header"
                position = f"{number_zone}-outside"

                # 分节编号：sectPr 的 pgNumType
                pg = section._sectPr.find(qn("w:pgNumType"))
                mode, start_at, fmt = "continue", 1, "arabic"
                if pg is not None:
                    fmt = self._FMT_TO_FORMAT.get(pg.get(qn("w:fmt")), "arabic")
                    start_raw = pg.get(qn("w:start"))
                    if start_raw:
                        mode = "restart"
                        try:
                            start_at = max(1, int(start_raw))
                        except ValueError:
                            start_at = 1

                try:
                    header_distance = round(float(section.header_distance.mm))
                except Exception:
                    header_distance = 15
                try:
                    footer_distance = round(float(section.footer_distance.mm))
                except Exception:
                    footer_distance = 15

                sections_out.append({
                    "id": f"section-{index + 1}",
                    "name": f"第 {index + 1} 节",
                    "linkedToPrevious": bool(section.header.is_linked_to_previous) and index > 0,
                    "differentFirstPage": bool(section.different_first_page_header_footer),
                    "differentOddEven": even_odd,
                    "header": header, "firstHeader": first_header, "evenHeader": even_header,
                    "footer": footer, "firstFooter": first_footer, "evenFooter": even_footer,
                    "showHeaderRule": rule,
                    "headerDistance": header_distance,
                    "footerDistance": footer_distance,
                    "pageNumber": {
                        "enabled": number_enabled, "position": position,
                        "mode": mode, "startAt": start_at,
                        "format": fmt, "showDash": True,
                    },
                    # 节几何：每节页宽高/方向/边距单独还原（编辑器按节渲染页面，
                    # 导出按节写 pgSz/pgMar）——此前只取首节，第二节起版面失真
                    "geometry": {
                        "size": "custom",
                        "widthMm": round(float(section.page_width.mm), 1) if section.page_width else 210.0,
                        "heightMm": round(float(section.page_height.mm), 1) if section.page_height else 297.0,
                        "orientation": "landscape" if (section.page_width or 0) > (section.page_height or 0) else "portrait",
                        "margins": self._parse_page_margins_of_section(section),
                        "columns": 1,
                        "textDirection": "horizontal",
                        "background": "",
                    },
                })
            if not sections_out:
                return None
            return {"version": 1, "sections": sections_out}
        except Exception as exc:  # 解析失败不阻断正文导入
            logger.warning("page layout parse skipped: %s", exc)
            return None

    # ---- Paragraph processing ----

    @staticmethod
    def _to_chinese_numeral(v: int) -> str:
        digits = "一二三四五六七八九"
        if v <= 0:
            return str(v)
        if v < 10:
            return digits[v - 1]
        if v < 20:
            return "十" + (digits[v - 11] if v > 10 else "")
        if v < 100:
            tens, ones = divmod(v, 10)
            return digits[tens - 1] + "十" + (digits[ones - 1] if ones else "")
        return str(v)

    def _resolve_style_numbering(self, p_elem: etree._Element, doc: Document) -> str:
        """还原标题的样式级自动编号为字面文本（如 "1."、"1.1."）。

        Word 模板把标题编号挂在样式 pPr/numPr 上（正文文本里没有编号），
        此前导入整条丢失——原文「1. 前提」「1.1. 替换…」导入后光秃。沿样式链
        找到 numPr，按 numbering.xml 的 lvlText 加位置计数器还原编号文本。
        编号以字面文本前缀进标题，format_rules 落 numbering:none（CSS 计数器
        不会再编一层），导出与再导入按字面文本稳定往返。
        """
        # 段落直接 numPr 优先（用户在 Word 里给标题套编号的常见写法），
        # 其次沿样式链找样式级 numPr
        num_pr = None
        p_pr = p_elem.find(qn("w:pPr"))
        direct = p_pr.find(qn("w:numPr")) if p_pr is not None else None
        if direct is not None:
            num_pr = direct
        else:
            style_name = self._get_paragraph_style(p_elem, doc)
            style = None
            if style_name:
                try:
                    style = doc.styles[style_name]
                except (KeyError, ValueError):
                    style = None
            node = style
            while node is not None:
                s_pPr = node.element.find(qn("w:pPr"))
                cand = s_pPr.find(qn("w:numPr")) if s_pPr is not None else None
                if cand is not None:
                    num_pr = cand
                    break
                node = node.base_style
        if num_pr is None:
            return ""
        num_id_el = num_pr.find(qn("w:numId"))
        if num_id_el is None:
            return ""
        num_id = num_id_el.get(qn("w:val"))
        if not num_id or num_id == "0":
            return ""
        ilvl_el = num_pr.find(qn("w:ilvl"))
        try:
            ilvl = int(ilvl_el.get(qn("w:val"))) if ilvl_el is not None else 0
        except ValueError:
            ilvl = 0
        try:
            numbering = doc.part.numbering_part.element
        except Exception:  # noqa: BLE001
            return ""
        num_el = numbering.find(f".//{qn('w:num')}[@{qn('w:numId')}='{num_id}']")
        abs_ref = num_el.find(qn("w:abstractNumId")) if num_el is not None else None
        abstract = (
            numbering.find(f".//{qn('w:abstractNum')}[@{qn('w:abstractNumId')}='{abs_ref.get(qn('w:val'))}']")
            if abs_ref is not None
            else None
        )
        if abstract is None:
            return ""
        levels: dict[int, dict] = {}
        for lvl in abstract.findall(qn("w:lvl")):
            try:
                lv_i = int(lvl.get(qn("w:ilvl")))
            except (TypeError, ValueError):
                continue
            fmt_el = lvl.find(qn("w:numFmt"))
            text_el = lvl.find(qn("w:lvlText"))
            start_el = lvl.find(qn("w:start"))
            start_val = start_el.get(qn("w:val")) if start_el is not None else None
            levels[lv_i] = {
                "fmt": fmt_el.get(qn("w:val")) if fmt_el is not None else "decimal",
                "text": text_el.get(qn("w:val")) if text_el is not None else f"%{lv_i + 1}.",
                "start": int(start_val) if start_val and start_val.isdigit() else 1,
            }
        if ilvl not in levels:
            return ""
        counters = self._heading_num_counters.setdefault(str(abs_ref.get(qn("w:val"))), {})
        counters[ilvl] = counters.get(ilvl, levels[ilvl]["start"] - 1) + 1
        # Word 语义：进入第 n 级标题时，更深层级计数器复位（1.1 之后的 1.1.1 从 start 重数）
        for deeper in [l for l in levels if l > ilvl]:
            counters[deeper] = levels[deeper]["start"] - 1

        def _render(value: int, fmt: str) -> str:
            if fmt in ("chineseCounting", "chineseLegalSimplified", "chineseCountingThousand"):
                return self._to_chinese_numeral(value)
            if fmt == "lowerLetter":
                import string as _string

                return _string.ascii_lowercase[(value - 1) % 26]
            if fmt == "upperLetter":
                import string as _string

                return _string.ascii_uppercase[(value - 1) % 26]
            return str(value)

        def _sub(match: re.Match) -> str:
            idx = int(match.group(1)) - 1
            lv = levels.get(idx)
            if lv is None:
                return match.group(0)
            value = counters.get(idx, lv["start"] - 1)
            value = max(value, lv["start"] if idx <= ilvl else 1)
            return _render(value, lv["fmt"])

        return re.sub(r"%(\d)", _sub, levels[ilvl]["text"])

    def _process_paragraph(self, p_elem: etree._Element, doc: Document) -> tuple[str | None, str | None]:
        """渲染单个段落。

        返回 (html, 列表键)。列表段落返回裸 <li>，由调用方把「连续且同
        numId」的项分组包进同一个 <ol>/<ul>——此前每项各包一个单元素列表，
        导入后所有有序项都显示"1."，编号序列丢失。
        """
        style_name = self._get_paragraph_style(p_elem, doc)
        tag = self._map_style(style_name)

        # Check if this is a list item
        # numPr with numId="0" means "no numbering" (inherited but disabled)
        list_key: str | None = None
        num_pr = p_elem.find(qn("w:pPr") + "/" + qn("w:numPr"))
        if num_pr is not None:
            num_id_el = num_pr.find(qn("w:numId"))
            if num_id_el is not None:
                num_id_val = num_id_el.get(qn("w:val"))
                # numId="0" explicitly disables numbering — treat as normal paragraph
                if num_id_val and num_id_val != "0" and tag not in ("h1", "h2", "h3", "h4", "h5"):
                    # 标题样式 + 直接 numPr 不降级为列表：Word 里「标题套编号」
                    # 仍是标题（保留大纲层级），编号文本由样式级编号还原补齐
                    tag = "li"
                    list_type = self._detect_list_type(num_id_el, doc)
                    ilvl_el = num_pr.find(qn("w:ilvl"))
                    try:
                        ilvl = int(ilvl_el.get(qn("w:val"))) if ilvl_el is not None else 0
                    except ValueError:
                        ilvl = 0
                    list_key = f"{list_type}:{num_id_val}:{ilvl}"

        # Heuristic: if style-based detection didn't find a heading,
        # try font+size based detection
        if tag == "p" and list_key is None:
            tag = self._detect_heading_by_format(p_elem, doc)

        if tag == "li" and list_key is None:
            # 样式法列表（List Number/List Bullet 等，编号继承自样式、段落无直接
            # numPr）：按样式名定类型与分组键，连续同样式合并为一个列表
            s = (style_name or "").lower()
            is_bullet = "bullet" in s or "符号" in s
            list_key = f"{'ul' if is_bullet else 'ol'}:style:{style_name or 'list'}"

        if list_key is not None and list_key not in self._list_padding_cache:
            # 列表缩进：原文 w:ind left（twips→px@96dpi = /15）落到列表
            # padding-left——Word 语义「编号贴段左缘 + 文字缩进 left」，而
            # 编辑器 CSS 默认 2em 会把整个列表（含符号）推进 2 字符
            p_pr = p_elem.find(qn("w:pPr"))
            ind_el = p_pr.find(qn("w:ind")) if p_pr is not None else None
            if ind_el is not None:
                left = ind_el.get(qn("w:left"))
                if left:
                    try:
                        self._list_padding_cache[list_key] = max(0, round(int(left) / 15))
                    except ValueError:
                        pass

        if list_key is not None and list_key.startswith("ul:"):
            # 项目符号字符（Wingdings 等私有区码位）→ 可见字符，落到 ul 的
            # list-style-type——原文的 ✓ 勾选列表导入后不再是圆点
            marker = self._bullet_marker_char(num_id_el, doc) if num_pr is not None else None
            if marker and list_key not in self._list_marker_cache:
                self._list_marker_cache[list_key] = marker

        # 样式链 run 格式默认（标题模板的加粗/主题色在样式 rPr 上，run 无直接格式）
        run_defaults = self._effective_run_style(doc, style_name)
        inner = self._render_runs(p_elem, doc, run_defaults)

        # run 级分页符落节点：段内无实义内容（Word Ctrl+Enter 的独占段落形态）
        # 整段输出为分页符节点；夹在文字中间时按符切段、符落为段间块级节点
        # （与编辑器序列化形态一致，导出可再还原）。列表项内无法表达块级分页，
        # 丢符保文。普通分页符不换节，节 id 取当前节。
        if DOCX_PAGE_BREAK_MARK in inner:
            break_html = (
                '<div data-gov-page-break="true" data-gov-break-kind="page" '
                f'data-gov-section-id="section-{self._import_section_index + 1}"></div>'
            )
            if list_key is None:
                segments = inner.split(DOCX_PAGE_BREAK_MARK)
                if all(not seg.strip() for seg in segments):
                    return break_html, None
                para_style = self._get_paragraph_inline_style(p_elem, doc)
                style_attr = f' style="{para_style}"' if para_style else ""
                return break_html.join(f"<p{style_attr}>{seg}</p>" for seg in segments), None
            inner = inner.replace(DOCX_PAGE_BREAK_MARK, "")

        if not inner.strip():
            # 空白段落 = 排版空行，保留为空 <p>（round-trip 段落数一致）；
            # 编号空段（numId≠0）在 Word 里只显示孤号，仍跳过
            if list_key is not None:
                return None, None
            return "<p></p>", None

        if tag == "li":
            # Preserve paragraph-level font size for list items
            li_style = self._get_paragraph_font_style(p_elem)
            style_attr = f' style="{li_style}"' if li_style else ""
            return f"<li{style_attr}>{inner}</li>", list_key

        # Strip existing auto-numbering from heading text
        if tag in ("h2", "h3", "h4", "h5"):
            inner = self._strip_heading_number(inner, tag)

        # 样式级自动编号（Word 标题模板）：还原编号文本并前缀进标题。
        # 编号后接全角空格对齐原文 tab 间隙（Word/WPS 编号后缀默认跳到制表位）
        if tag in ("h1", "h2", "h3", "h4", "h5"):
            num_text = self._resolve_style_numbering(p_elem, doc)
            if num_text:
                inner = f"{html_mod.escape(num_text)}\u3000{inner}"

        # Preserve paragraph-level inline styles from DOCX
        para_style = self._get_paragraph_inline_style(p_elem, doc)
        style_attr = f' style="{para_style}"' if para_style else ""

        return f"<{tag}{style_attr}>{inner}</{tag}>", None

    def _get_paragraph_style(self, p_elem: etree._Element, doc: Document) -> str | None:
        pPr = p_elem.find(qn("w:pPr"))
        if pPr is not None:
            pStyle = pPr.find(qn("w:pStyle"))
            if pStyle is not None:
                val = pStyle.get(qn("w:val"))
                if val:
                    # Resolve style name from ID
                    try:
                        style = doc.styles[val]
                        return style.name
                    except (KeyError, ValueError):
                        return val
        return None

    def _map_style(self, style_name: str | None) -> str:
        if not style_name:
            return "p"
        s = style_name.lower()
        if "heading 1" in s or "标题 1" in s or s == "title" or s == "标题":
            return "h1"
        if "heading 2" in s or "标题 2" in s:
            return "h2"
        if "heading 3" in s or "标题 3" in s:
            return "h3"
        if "heading 4" in s or "标题 4" in s:
            return "h4"
        if "heading 5" in s or "标题 5" in s:
            return "h5"
        if "list" in s and ("bullet" in s or "符号" in s):
            return "li"
        if "list" in s and ("number" in s or "编号" in s):
            return "li"
        return "p"

    def _detect_heading_by_format(self, p_elem: etree._Element, doc: Document) -> str:
        """Detect heading level based on paragraph formatting (font + size).

        Many government DOCX files use custom styles or direct formatting
        instead of built-in heading styles. This fallback examines:
        - Font name (from rPr/rFonts or pPr/rPr/rFonts)
        - Font size (from rPr/sz)
        - Text alignment (centered text is more likely a title)
        """
        pPr = p_elem.find(qn("w:pPr"))

        # Check paragraph-level properties first
        align = None
        p_font = None
        p_size = None

        if pPr is not None:
            # Alignment
            jc = pPr.find(qn("w:jc"))
            if jc is not None:
                align = jc.get(qn("w:val"))

            # Paragraph-level font/size
            p_rPr = pPr.find(qn("w:rPr"))
            if p_rPr is not None:
                p_font = self._get_font_from_rPr(p_rPr)
                p_size = self._get_size_from_rPr(p_rPr)

        # Also check first run's font/size
        first_run = p_elem.find(qn("w:r"))
        r_font = None
        r_size = None
        if first_run is not None:
            rPr = first_run.find(qn("w:rPr"))
            if rPr is not None:
                r_font = self._get_font_from_rPr(rPr)
                r_size = self._get_size_from_rPr(rPr)

        # Use run-level if paragraph-level not set
        font = p_font or r_font
        size = p_size or r_size

        # Get text length (short centered text = likely title)
        text = self._extract_text(p_elem).strip()
        if not text:
            return "p"

        # H1: title font (小标宋) or centered large text
        if font and font in self._TITLE_FONTS:
            return "h1"
        if align == "center" and size and size >= 36:  # >= 18pt (二号)
            return "h1"
        if align == "center" and font and "宋" in font and size and size >= 32:
            return "h1"

        # H2: 黑体 at standard size (三号 = 32 half-pt = 16pt)
        # 启发式门槛（与前端 isHeadingLine 同口径）：短行 + 无句号 + 字号达标——
        # 正文里的黑体强调段、楷体引语段（「根据……，现通知如下：」）整段
        # 同字体是常态，不设门槛会被整体升为标题污染层级
        if font and font in self._H2_FONTS and self._heading_line_gate(text, size):
            return "h2"

        # H3: 楷体
        if font and font in self._H3_FONTS and self._heading_line_gate(text, size):
            return "h3"

        # Fallback: large centered text → h1
        if align == "center" and len(text) <= 60 and size and size >= 28:
            return "h1"

        return "p"

    @staticmethod
    def _heading_line_gate(text: str, size: int | None) -> bool:
        """短行（≤40 字）+ 无句号 + 字号达标（半点值，28=14pt；缺省视为达标）。

        标题般独立的行才配当标题：枚举长句、带句号的段文即使整段黑体/楷体
        也不是标题。"""
        return len(text) <= 40 and "。" not in text and (size is None or size >= 28)

    def _get_font_from_rPr(self, rPr: etree._Element) -> str | None:
        """Extract font name from run properties.

        显式 eastAsia/ascii/hAnsi 优先；只有主题引用（中文模板的 run 常不写
        显式字体名）时经 word/theme 解析，拿不到返回 None 走样式链/文档默认。
        """
        rFonts = rPr.find(qn("w:rFonts"))
        if rFonts is not None:
            for attr in (qn("w:eastAsia"), qn("w:ascii"), qn("w:hAnsi")):
                font = rFonts.get(attr)
                if font:
                    return font
            return self._resolve_theme_font(
                self._current_doc, rFonts.get(qn("w:eastAsiaTheme")), rFonts.get(qn("w:asciiTheme"))
            )
        return None

    def _get_size_from_rPr(self, rPr: etree._Element) -> int | None:
        """Extract font size in half-points from run properties."""
        sz = rPr.find(qn("w:sz"))
        if sz is not None:
            val = sz.get(qn("w:val"))
            if val:
                try:
                    return int(val)
                except ValueError:
                    pass
        return None

    def _get_paragraph_font_style(self, p_elem: etree._Element) -> str | None:
        """Extract paragraph-level font size and family as inline CSS.

        Used for list items where the font size is set at the paragraph/style
        level rather than individual runs.
        """
        pPr = p_elem.find(qn("w:pPr"))
        if pPr is None:
            return None

        parts: list[str] = []

        # Check paragraph-level rPr
        p_rPr = pPr.find(qn("w:rPr"))
        if p_rPr is not None:
            size = self._get_size_from_rPr(p_rPr)
            if size:
                parts.append(f"font-size:{size / 2}pt")
            font = self._get_font_from_rPr(p_rPr)
            if font:
                parts.append(f"font-family:{font}")

        return ";".join(parts) if parts else None

    def _get_paragraph_inline_style(self, p_elem: etree._Element, doc: Document) -> str | None:
        """Extract paragraph-level formatting as inline CSS string.

        Preserves text-indent, line-height, margins, text-align, font-family,
        font-size from the DOCX paragraph properties. Each property is read
        individually — no fixed defaults are applied.
        """
        pPr = p_elem.find(qn("w:pPr"))
        if pPr is None:
            return None

        parts: list[str] = []

        # ── Indentation (prefer character units) ──
        ind = pPr.find(qn("w:ind"))
        if ind is not None:
            # Prefer character-based indent (em units) over twip-based (pt)
            first_line_chars = ind.get(qn("w:firstLineChars"))
            if first_line_chars:
                try:
                    em = int(first_line_chars) / 100
                    if em > 0:
                        parts.append(f"text-indent:{em}em")
                except ValueError:
                    pass
            else:
                first_line = ind.get(qn("w:firstLine"))
                if first_line:
                    try:
                        pt = int(first_line) / 20
                        if pt > 0:
                            parts.append(f"text-indent:{pt}pt")
                    except ValueError:
                        pass

        # ── Spacing (line-height & margins) ──
        spacing = pPr.find(qn("w:spacing"))
        if spacing is not None:
            # 直接行距是 Word 倍数（相对字体自然单倍行高），须乘字体因子
            font = None
            p_rPr = pPr.find(qn("w:rPr"))
            if p_rPr is not None:
                font = self._get_font_from_rPr(p_rPr)
            if not font:
                for run in p_elem.findall(qn("w:r")):
                    r_rPr = run.find(qn("w:rPr"))
                    if r_rPr is not None:
                        font = self._get_font_from_rPr(r_rPr)
                        if font:
                            break
            factor = self._font_natural_line_factor(font)
            line_val = spacing.get(qn("w:line"))
            line_rule = spacing.get(qn("w:lineRule"))
            if line_val:
                try:
                    lv = int(line_val)
                    if line_rule in ("exact", "atLeast"):
                        # Fixed line spacing (twips → pt)
                        parts.append(f"line-height:{lv / 20:g}pt")
                    else:
                        # Auto / default: value is in 240ths of a line
                        ratio = round(lv / 240 * factor, 3)
                        parts.append(f"line-height:{ratio:g}")
                except ValueError:
                    pass

            # 段前/段后行单位：按文档默认字号 12pt 折 pt（WPS 行单位实测口径）
            before_lines = spacing.get(qn("w:beforeLines"))
            if before_lines:
                try:
                    parts.append(f"margin-top:{round(int(before_lines) / 100 * 12, 2):g}pt")
                except ValueError:
                    pass
            after_lines = spacing.get(qn("w:afterLines"))
            if after_lines:
                try:
                    parts.append(f"margin-bottom:{round(int(after_lines) / 100 * 12, 2):g}pt")
                except ValueError:
                    pass

            # Space before / after (twips → pt)
            before = spacing.get(qn("w:before"))
            if before and not before_lines:
                try:
                    parts.append(f"margin-top:{int(before) / 20}pt")
                except ValueError:
                    pass
            after = spacing.get(qn("w:after"))
            if after and not after_lines:
                try:
                    parts.append(f"margin-bottom:{int(after) / 20}pt")
                except ValueError:
                    pass

        # ── Text alignment (resolve from style chain) ──
        align_val = self._resolve_alignment(p_elem, doc)
        if align_val:
            align_map = {
                "left": "left",
                "center": "center",
                "right": "right",
                "both": "justify",
                "distribute": "justify",
            }
            css_align = align_map.get(align_val, align_val)
            parts.append(f"text-align:{css_align}")
            # 分散对齐（distribute，公文成文日期署名常用）：仅 justify 末行左聚、
            # 原文形变。补 text-align-last:justify 让末行也撑满，导出侧据此
            # 反向识别回 w:jc="distribute"
            if align_val == "distribute":
                parts.append("text-align-last:justify")

        # NOTE: font-family and font-size are NOT included here.
        # They are captured at the run level in _render_single_run().
        # Paragraph-level rPr font values are style defaults for runs,
        # not actual visual formatting — outputting them on block elements
        # would override the CSS heading rules (e.g. h2 getting 仿宋
        # instead of 黑体 from the CSS).

        return ";".join(parts) if parts else None

    # ---- Format rules extraction ----

    def _extract_format_rules(
        self, body: etree._Element, doc: Document
    ) -> dict | None:
        """Extract per-element-type formatting rules from the DOCX.

        Walks all paragraphs, groups by detected tag (h1-h5, p), and
        aggregates run-level font-family/font-size and paragraph-level
        text-indent/line-height/text-align using a frequency count.
        Returns the most common value for each property per element type.
        """
        from collections import Counter

        buckets: dict[str, dict[str, list[str]]] = {}

        for child in body:
            tag_local = etree.QName(child).localname
            if tag_local == "p":
                self._collect_format_from_paragraph(child, doc, buckets)
            elif tag_local == "sdt":
                sdt_content = child.find(qn("w:sdtContent"))
                if sdt_content is not None:
                    for sdt_child in sdt_content:
                        if etree.QName(sdt_child).localname == "p":
                            self._collect_format_from_paragraph(
                                sdt_child, doc, buckets
                            )

        rules: dict[str, dict[str, str]] = {}
        for tag, props in buckets.items():
            element_rule: dict[str, str] = {}
            for prop_name, values in props.items():
                if values:
                    counter = Counter(values)
                    mode_val = counter.most_common(1)[0][0]
                    if mode_val:
                        element_rule[prop_name] = mode_val
            if tag in ("h2", "h3", "h4", "h5"):
                level = int(tag[1])
                # 编号逐级显式化：该级原文有被剥离的手打编号则按原格式重建，
                # 否则显式 none——绝不回落 GB/T 默认，否则未剥离编号的层级
                # 会被 CSS 再编一层（如「一、1.1. 标题」双重序号）
                element_rule.setdefault("numbering", self._stripped_numbering.get(level, "none"))
                rules[tag] = element_rule
            elif element_rule:
                rules[tag] = element_rule
        # 未出现的标题层级也补 none：编号推导（编辑器/导出/大纲）对缺省层级
        # 会回落 GB/T 默认，导入文档不应带任何默认编号
        for level in (2, 3, 4, 5):
            rules.setdefault(f"h{level}", {"numbering": "none"})

        return rules if rules else None

    def _collect_format_from_paragraph(
        self,
        p_elem: etree._Element,
        doc: Document,
        buckets: dict[str, dict[str, list[str]]],
    ) -> None:
        """Collect formatting data from a single paragraph into buckets."""
        style_name = self._get_paragraph_style(p_elem, doc)
        tag = self._map_style(style_name)

        # 列表段直接格式进 li 桶（此前直接跳过——列表项常带直接行距 line=240
        # 单倍，不读则 li 错套正文行距，节距比原文大 16%）。标题样式的编号段
        # 保持标题桶（编号标题的字体字号属于标题）
        num_pr = p_elem.find(qn("w:pPr") + "/" + qn("w:numPr"))
        if num_pr is not None and tag not in ("h1", "h2", "h3", "h4", "h5"):
            num_id_el = num_pr.find(qn("w:numId"))
            if num_id_el is not None:
                num_id_val = num_id_el.get(qn("w:val"))
                if num_id_val and num_id_val != "0":
                    tag = "li"

        # Heuristic heading detection
        if tag == "p":
            tag = self._detect_heading_by_format(p_elem, doc)

        text = self._extract_text(p_elem).strip()
        if not text:
            return

        if tag not in buckets:
            buckets[tag] = {
                "fontFamily": [],
                "fontSize": [],
                "textIndent": [],
                "lineHeight": [],
                "textAlign": [],
                "fontWeight": [],
            }
        props = buckets[tag]

        # Run-level: font-family and font-size (from first meaningful run)
        for run in p_elem.findall(qn("w:r")):
            rPr = run.find(qn("w:rPr"))
            if rPr is None:
                continue
            run_text = "".join(
                t.text for t in run.findall(qn("w:t")) if t.text
            )
            if not run_text.strip():
                continue
            font = self._get_font_from_rPr(rPr)
            if font:
                props["fontFamily"].append(font)
            size = self._get_size_from_rPr(rPr)
            if size:
                props["fontSize"].append(f"{size / 2:g}")
            # 字重与字体/字号同口径采样首个有文字的 run：段内后续 run 的零星
            # 加粗（强调词/粗体引导词）不代表整段字重——此前沿 run 链找到任意
            # w:b 即计 bold，正文 bucket 被误标加粗，一键排版把全文明粗
            b_el = rPr.find(qn("w:b"))
            props["fontWeight"].append(
                "bold" if b_el is not None and b_el.get(qn("w:val"), "true") not in ("false", "0") else "normal"
            )
            break  # first meaningful run only

        # Paragraph-level: indent, line-height, alignment
        pPr = p_elem.find(qn("w:pPr"))
        if pPr is None:
            return

        ind = pPr.find(qn("w:ind"))
        if ind is not None:
            # Prefer character-based indent (em units) over twip-based (pt)
            first_line_chars = ind.get(qn("w:firstLineChars"))
            if first_line_chars:
                try:
                    em = int(first_line_chars) / 100
                    if em > 0:
                        props["textIndent"].append(f"{em}em")
                except ValueError:
                    pass
            else:
                first_line = ind.get(qn("w:firstLine"))
                if first_line:
                    try:
                        pt = int(first_line) / 20
                        if pt > 0:
                            props["textIndent"].append(f"{pt}pt")
                    except ValueError:
                        pass

        spacing = pPr.find(qn("w:spacing"))
        if spacing is not None:
            line_val = spacing.get(qn("w:line"))
            line_rule = spacing.get(qn("w:lineRule"))
            if line_val:
                try:
                    lv = int(line_val)
                    if line_rule in ("exact", "atLeast"):
                        props["lineHeight"].append(f"{lv / 20}pt")
                    else:
                        props["lineHeight"].append(str(lv / 240))
                except ValueError:
                    pass

        # Alignment — resolve from style chain, not just paragraph-level
        align_val = self._resolve_alignment(p_elem, doc)
        if align_val:
            align_map = {
                "left": "left", "center": "center", "right": "right",
                "both": "justify", "distribute": "justify",
            }
            props["textAlign"].append(align_map.get(align_val, align_val))

    def _strip_heading_number(self, html_str: str, tag: str) -> str:
        """Strip existing auto-numbering from heading inner HTML.

        The CSS ::before pseudo-elements add numbering, so we need to
        remove any existing numbers from imported text to avoid double numbering.
        """
        # Extract text content, strip numbering, put back
        # We need to handle cases where there's inline HTML (bold, etc.)

        if tag == "h2":
            pattern = self._RE_H2_NUM
        elif tag == "h3":
            pattern = self._RE_H3_NUM
        elif tag == "h4":
            pattern = self._RE_H4_NUM
        elif tag == "h5":
            pattern = self._RE_H5_NUM
        else:
            return html_str

        # Try to strip from the raw HTML (number is usually plain text at start)
        # Handle leading HTML tags: <strong>一、</strong>text → text
        # Simple approach: strip from plain text extracted from start of string
        stripped = self._strip_prefix_number(html_str, pattern)
        if stripped != html_str:
            # 该级原文带手打编号：剥离后按原格式由编号体系重建（记录级→格式，
            # 供 format_rules 落对应 numbering；其余层级显式 none 不回落 GB/T）
            level = int(tag[1])
            self._stripped_numbering[level] = {
                "h2": "cjk-comma", "h3": "cjk-paren",
                "h4": "arabic-period", "h5": "arabic-paren",
            }[tag]
        return stripped

    def _strip_prefix_number(self, html_str: str, pattern: re.Pattern) -> str:
        """Strip a numbering prefix from HTML string, handling inline tags."""
        # If the HTML starts with plain text, easy case
        if not html_str.startswith("<"):
            return pattern.sub("", html_str, count=1)

        # Otherwise, extract leading text content and try to match
        # e.g. "<strong>一、</strong>前言" → "<strong>前言</strong>"
        # or "<strong>一、前言</strong>" → "<strong>前言</strong>"
        # We work on the full HTML as text
        text_only = re.sub(r'<[^>]+>', '', html_str)
        match = pattern.match(text_only)
        if not match:
            return html_str

        num_text = match.group(0)
        # Try to remove this text from the HTML
        # Replace first occurrence of the number text (possibly split across tags)
        # Simple approach: try removing from the raw string
        result = html_str
        # Remove the number characters one by one from start of visible content
        num_chars = num_text
        in_tag = False
        removed = 0
        out_parts: list[str] = []
        for ch in result:
            if ch == '<':
                in_tag = True
                out_parts.append(ch)
                continue
            if ch == '>':
                in_tag = False
                out_parts.append(ch)
                continue
            if in_tag:
                out_parts.append(ch)
                continue
            # We're in text content
            if removed < len(num_chars):
                # Skip this character (it's part of the number)
                removed += 1
                continue
            out_parts.append(ch)

        return "".join(out_parts)

    # Wingdings/符号字体私有区码位 → 可见字符（常见项目符号）
    _BULLET_CHAR_MAP = {
        "\uf0fc": "✓",  # Wingdings check（勾选列表）
        "\uf0a8": "■",
        "\uf06c": "●",
        "\uf075": "◆",
        "\uf0b7": "•",
    }

    def _bullet_marker_char(self, num_id_el: etree._Element, doc: Document) -> str | None:
        """读 ul 编号定义的项目符号字符（Wingdings 私有区码位映射为可见字符）。"""
        num_id = num_id_el.get(qn("w:val"))
        if not num_id:
            return None
        try:
            numbering = doc.part.numbering_part.element
            num_el = numbering.find(f".//{qn('w:num')}[@{qn('w:numId')}='{num_id}']")
            abs_ref = num_el.find(qn("w:abstractNumId")) if num_el is not None else None
            abstract = (
                numbering.find(f".//{qn('w:abstractNum')}[@{qn('w:abstractNumId')}='{abs_ref.get(qn('w:val'))}']")
                if abs_ref is not None
                else None
            )
            if abstract is None:
                return None
            lvl = abstract.find(f".//{qn('w:lvl')}[@{qn('w:ilvl')}='0']")
            if lvl is None:
                return None
            fmt = lvl.find(qn("w:numFmt"))
            if fmt is None or fmt.get(qn("w:val")) != "bullet":
                return None
            text_el = lvl.find(qn("w:lvlText"))
            char = (text_el.get(qn("w:val")) if text_el is not None else "") or ""
            if char in self._BULLET_CHAR_MAP:
                return self._BULLET_CHAR_MAP[char]
            if char and not (0xF000 <= ord(char[0]) <= 0xF0FF):
                return char
            return None
        except Exception:  # noqa: BLE001
            return None

    def _detect_list_type(self, num_id_el: etree._Element, doc: Document) -> str:
        """Detect whether a list is bulleted or numbered by inspecting numFmt."""
        num_id = num_id_el.get(qn("w:val"))
        if not num_id:
            return "ul"

        try:
            numbering_part = doc.part.numbering_part
            if numbering_part is None:
                return "ul"
            numbering_xml = numbering_part.element
            num_el = numbering_xml.find(
                f".//{qn('w:num')}[@{qn('w:numId')}='{num_id}']")
            if num_el is None:
                return "ul"
            abstract_num_id_el = num_el.find(qn("w:abstractNumId"))
            if abstract_num_id_el is None:
                return "ul"
            abstract_num_id = abstract_num_id_el.get(qn("w:val"))
            abstract_num = numbering_xml.find(
                f".//{qn('w:abstractNum')}[@{qn('w:abstractNumId')}='{abstract_num_id}']"
            )
            if abstract_num is None:
                return "ul"
            lvl = abstract_num.find(f".//{qn('w:lvl')}[@{qn('w:ilvl')}='0']")
            if lvl is None:
                return "ul"
            num_fmt = lvl.find(qn("w:numFmt"))
            if num_fmt is not None and num_fmt.get(qn("w:val")) == "bullet":
                return "ul"
            return "ol"
        except Exception:
            return "ul"

    def _is_gov_multilevel_list(self, num_id: str, doc: Document) -> bool:
        """Word 多级编号是否为公文式四层（一、（一）、1.、（1））——命中则导入
        为 gov-ml 多级列表，与编辑器内开启多级列表、导出侧 gov_ml 分支闭环。

        签名以导出 _ensure_gov_ml_abstract 的四层定义为锚，兼容手造文档的常见
        变体：L0 中文本族「%1、/％1．」与 L1 中文本族「（%2）」必须命中；
        L2/L3 存在时必须为 decimal「%3./（%4）」——层级形状不同的编号体系
        （如 1./1.1./1.1.1. 法式）不映射，保持普通嵌套 ol，避免视觉语义被改写。
        """
        cached = self._gov_ml_num_cache.get(num_id)
        if cached is not None:
            return cached
        result = False
        try:
            numbering = doc.part.numbering_part.element
            num_el = numbering.find(f".//{qn('w:num')}[@{qn('w:numId')}='{num_id}']")
            abs_ref = num_el.find(qn("w:abstractNumId")) if num_el is not None else None
            abstract = (
                numbering.find(f".//{qn('w:abstractNum')}[@{qn('w:abstractNumId')}='{abs_ref.get(qn('w:val'))}']")
                if abs_ref is not None
                else None
            )
            if abstract is not None:
                levels: dict[int, tuple[str, str]] = {}
                for lvl in abstract.findall(qn("w:lvl")):
                    try:
                        lv_i = int(lvl.get(qn("w:ilvl")))
                    except (TypeError, ValueError):
                        continue
                    fmt_el = lvl.find(qn("w:numFmt"))
                    text_el = lvl.find(qn("w:lvlText"))
                    levels[lv_i] = (
                        (fmt_el.get(qn("w:val")) if fmt_el is not None else "") or "",
                        (text_el.get(qn("w:val")) if text_el is not None else "") or "",
                    )
                zh = {"chineseCounting", "chineseLegalSimplified", "chineseCountingThousand"}
                l0 = levels.get(0)
                l1 = levels.get(1)
                result = bool(
                    l0 and l0[0] in zh and l0[1].strip() in ("%1、", "%1．")
                    and l1 and l1[0] in zh and l1[1].strip() in ("（%2）", "(%2)")
                )
                if result:
                    l2 = levels.get(2)
                    l3 = levels.get(3)
                    if l2 is not None and not (l2[0] == "decimal" and l2[1].strip() in ("%3.", "%3．")):
                        result = False
                    if l3 is not None and not (l3[0] == "decimal" and l3[1].strip() in ("（%4）", "(%4)")):
                        result = False
        except Exception:  # noqa: BLE001
            result = False
        self._gov_ml_num_cache[num_id] = result
        return result

    # ---- Run (inline) processing ----

    def _theme_fonts(self, doc: Document) -> dict:
        """word/theme/theme1.xml 的 majorFont/minorFont（latin + ea）。

        主题解析要读包内 part，逐 run/逐样式调用太贵——按 convert 缓存。
        """
        if self._theme_font_cache is not None:
            return self._theme_font_cache
        fonts: dict = {}
        try:
            from docx.opc.constants import RELATIONSHIP_TYPE as RT

            theme_part = doc.part.part_related_by(RT.THEME)
            root = etree.fromstring(theme_part.blob)
            ns = {"a": "http://schemas.openxmlformats.org/drawingml/2006/main"}
            for tag, prefix in (("majorFont", "major"), ("minorFont", "minor")):
                node = root.find(f".//a:fontScheme/a:{tag}", ns)
                if node is None:
                    continue
                latin = node.find("a:latin", ns)
                ea = node.find("a:ea", ns)
                if latin is not None and (latin.get("typeface") or "").strip():
                    fonts[f"{prefix}Latin"] = latin.get("typeface").strip()
                if ea is not None and (ea.get("typeface") or "").strip():
                    fonts[f"{prefix}EastAsia"] = ea.get("typeface").strip()
        except Exception:  # noqa: BLE001
            pass
        self._theme_font_cache = fonts
        return fonts

    def _resolve_theme_font(self, doc: Document, east_theme: str | None, ascii_theme: str | None) -> str | None:
        """rFonts 主题引用（asciiTheme/eastAsiaTheme）→ 实际字体名。

        主题 ea 槽位在不少模板里是空串（字体跟随 docDefaults），此时返回
        None 让调用方沿继承链/文档默认继续解析，而不是误用 latin 字体渲染
        中文。
        """
        fonts = self._theme_fonts(doc)
        if east_theme:
            return fonts.get(("major" if east_theme.startswith("major") else "minor") + "EastAsia")
        if ascii_theme:
            return fonts.get(("major" if ascii_theme.startswith("major") else "minor") + "Latin")
        return None

    def _style_chain_font(self, doc: Document, style_name: str | None) -> str | None:
        """沿段落样式 basedOn 链解析生效字体（原始 rFonts + 主题引用）。

        python-docx 的 style.font.name 只读 w:ascii 显式值——中文模板的
        标题样式常只写 w:eastAsia="宋体"，或挂 asciiTheme/eastAsiaTheme
        主题引用，两种都拿不到 → 一路回落 docDefaults（如微软雅黑），
        标题被整体换成默认字体。优先级：显式 eastAsia > 显式 ascii > 主题。
        """
        if not style_name:
            return None
        cached = self._style_font_cache.get(style_name)
        if cached is not None:
            return cached or None
        try:
            node = doc.styles[style_name]
        except (KeyError, ValueError):
            node = None
        result = None
        while node is not None and result is None:
            try:
                rPr = node.element.find(qn("w:rPr"))
                rFonts = rPr.find(qn("w:rFonts")) if rPr is not None else None
                if rFonts is not None:
                    result = (
                        rFonts.get(qn("w:eastAsia"))
                        or rFonts.get(qn("w:ascii"))
                        or self._resolve_theme_font(
                            doc, rFonts.get(qn("w:eastAsiaTheme")), rFonts.get(qn("w:asciiTheme"))
                        )
                    ) or None
            except Exception:  # noqa: BLE001
                pass
            node = node.base_style
        self._style_font_cache[style_name] = result or ""
        return result

    def _effective_run_style(self, doc: Document, style_name: str | None) -> dict:
        """沿段落样式 basedOn 链解析 run 级格式默认（颜色/加粗/斜体/下划线/删除线）。

        Word 模板的标题外观（加粗、主题色）通常定义在样式 rPr 上，正文 run
        自身没有任何直接格式——只读 run 会把整条格式丢光（导入后标题既不
        加粗也无颜色）。直接 rPr 仍然优先：run 带显式值时覆盖样式链默认。
        """
        if not style_name:
            return {}
        cached = self._run_style_cache.get(style_name)
        if cached is not None:
            return cached
        found: dict = {}
        try:
            node = doc.styles[style_name]
        except (KeyError, ValueError):
            node = None
        while node is not None:
            try:
                font = node.font
                if "bold" not in found and font.bold is not None:
                    found["bold"] = bool(font.bold)
                if "italic" not in found and font.italic is not None:
                    found["italic"] = bool(font.italic)
                if "underline" not in found and font.underline is not None:
                    # underline 可能返回 WD_UNDERLINE 枚举成员，转布尔统一
                    found["underline"] = bool(font.underline)
                if "strike" not in found and font.strike is not None:
                    found["strike"] = bool(font.strike)
                if "color" not in found:
                    # 直接读 XML：w:val 在挂了 themeColor 属性时也始终是
                    # 可用的 srgb 候补，而 ColorFormat.rgb 会因主题色返回 None
                    color_el = node.element.find(qn("w:rPr") + "/" + qn("w:color"))
                    val = color_el.get(qn("w:val")) if color_el is not None else None
                    if val and val.lower() not in ("auto", "none"):
                        found["color"] = val.lstrip("#").upper()
            except Exception:  # noqa: BLE001
                pass
            node = node.base_style
        self._run_style_cache[style_name] = found
        return found

    def _unwrap_insert_revisions(self, body: etree._Element) -> int:
        """把文档内所有 w:ins 原地解包（子元素顶替其位置），返回解包数量。"""
        count = 0
        for ins in list(body.iter(qn("w:ins"))):
            parent = ins.getparent()
            if parent is None:
                continue
            idx = parent.index(ins)
            for offset, child in enumerate(list(ins)):
                parent.insert(idx + offset, child)
            parent.remove(ins)
            count += 1
        return count

    def _render_runs(self, p_elem: etree._Element, doc: Document, style_defaults: dict | None = None) -> str:
        parts: list[str] = []

        for child in p_elem:
            tag = etree.QName(child).localname
            if tag == "r":
                parts.append(self._render_single_run(child, doc, style_defaults))
            elif tag == "hyperlink":
                parts.append(self._render_hyperlink(child, doc, style_defaults))
            elif tag == "drawing":
                img_html = self._process_drawing(child, doc)
                if img_html:
                    parts.append(img_html)

        if not parts:
            text = self._extract_text(p_elem)
            return html_mod.escape(text) if text else ""

        return "".join(parts)

    def _render_hyperlink(self, hl: etree._Element, doc: Document, style_defaults: dict | None) -> str:
        """w:hyperlink → <a href>：外部链接走 r:id 关系目标，文档内锚点走
        w:anchor。此前只渲染内层 runs，href/锚点全丢、链接变纯文本。"""
        inner = "".join(self._render_single_run(run, doc, style_defaults) for run in hl.findall(qn("w:r")))
        href = ""
        rid = hl.get(qn("r:id"))
        if rid:
            try:
                rel = doc.part.rels.get(rid)
                if rel is not None:
                    href = rel.target_ref or ""
            except Exception:  # noqa: BLE001
                href = ""
        anchor = hl.get(qn("w:anchor"))
        target = href or (f"#{anchor}" if anchor else "")
        if not target or not inner:
            return inner
        return f'<a href="{html_mod.escape(target, quote=True)}">{inner}</a>'

    def _render_single_run(self, run: etree._Element, doc: Document, style_defaults: dict | None = None) -> str:
        text_parts: list[str] = []
        for t in run.findall(qn("w:t")):
            if t.text:
                text_parts.append(t.text)
        text = "".join(text_parts)

        # run 内 w:br：type=page 是分页符（Ctrl+Enter），输出段内占位标记由
        # _process_paragraph 切段落节点；其余是软换行（Shift+Enter），输出 <br>
        br_html = ""
        for br in run.findall(qn("w:br")):
            if br.get(qn("w:type")) == "page":
                br_html += DOCX_PAGE_BREAK_MARK
            else:
                br_html += "<br>"

        # Always check for drawing, even when text is present
        drawing = run.find(qn("w:drawing"))
        img_html = self._process_drawing(drawing, doc) if drawing is not None else ""

        # 脚注/尾注引用（w:footnoteReference/w:endnoteReference）：正文落 [N]
        # 角标，convert() 末尾按出现顺序追加 [N] 内容段落（括注化）
        ref_html = ""
        for ref_tag, used_list, texts_map in (
            (qn("w:footnoteReference"), self._footnote_used, self._footnote_texts),
            (qn("w:endnoteReference"), self._endnote_used, self._endnote_texts),
        ):
            ref = run.find(ref_tag)
            if ref is None:
                continue
            note_id = ref.get(qn("w:id"))
            if note_id and note_id in texts_map:
                if note_id not in used_list:
                    used_list.append(note_id)
                ref_html += f"<sup>[{used_list.index(note_id) + 1}]</sup>"

        if not text:
            return ref_html + br_html + img_html

        escaped = html_mod.escape(text)

        rPr = run.find(qn("w:rPr"))
        if rPr is None:
            rPr = etree.Element(qn("w:rPr"))

        # 直接 rPr 优先于样式链默认（显式关闭如 w:b val=0 视为覆盖，不回退）
        defaults = style_defaults or {}

        def _explicit_on(tag_name: str) -> bool | None:
            """直接 rPr 开关三态：显式开 True / 显式关 False / 未设置 None。"""
            el = rPr.find(qn(tag_name))
            if el is None:
                return None
            return el.get(qn("w:val"), "true") not in ("false", "0", "none")

        def _resolved(flag: bool | None, key: str) -> bool:
            return bool(defaults.get(key)) if flag is None else flag

        if _resolved(_explicit_on("w:b"), "bold"):
            escaped = f"<strong>{escaped}</strong>"

        if _resolved(_explicit_on("w:i"), "italic"):
            escaped = f"<em>{escaped}</em>"

        u_el = rPr.find(qn("w:u"))
        u_on = (u_el.get(qn("w:val"), "single") != "none") if u_el is not None else None
        if _resolved(u_on, "underline"):
            escaped = f"<u>{escaped}</u>"

        if _resolved(_explicit_on("w:strike"), "strike"):
            escaped = f"<s>{escaped}</s>"

        # 上下标（w:vertAlign）：m²、化学式、注释角标等，缺映射就落成普通字符。
        # 编辑器 schema 的 govSuperscript/govSubscript 按 <sup>/<sub> 标签解析
        va_el = rPr.find(qn("w:vertAlign"))
        if va_el is not None:
            va = va_el.get(qn("w:val"))
            if va == "superscript":
                escaped = f"<sup>{escaped}</sup>"
            elif va == "subscript":
                escaped = f"<sub>{escaped}</sub>"

        # Collect all CSS properties into a single <span> to avoid nesting
        inline_css: list[str] = []

        # Color（显式 auto = 覆盖样式色，不回退）
        color_el = rPr.find(qn("w:color"))
        rgb = color_el.get(qn("w:val"), "auto") if color_el is not None else "auto"
        if rgb and rgb != "auto":
            inline_css.append(f"color:#{rgb}")
        elif color_el is None and defaults.get("color"):
            inline_css.append(f"color:#{defaults['color']}")

        # Font size (half-points to pt)
        sz_el = rPr.find(qn("w:sz"))
        if sz_el is not None:
            val = sz_el.get(qn("w:val"))
            if val:
                try:
                    half_pt = int(val)
                    pt = half_pt / 2
                    inline_css.append(f"font-size:{pt}pt")
                except ValueError:
                    pass

        # Font family
        font = self._get_font_from_rPr(rPr)
        if font:
            inline_css.append(f"font-family:'{font}'")

        if inline_css:
            escaped = f'<span style="{";".join(inline_css)}">{escaped}</span>'

        return ref_html + br_html + escaped + img_html

    # ---- Table processing ----

    @staticmethod
    def _section_content_width_px(doc: Document, tbl_elem: etree._Element) -> int | None:
        """首节版心宽度（px@96dpi）：页宽 − 左右页边距 − 表格左缩进。
        Word 允许表格总宽超过版心（伸进右页边距、纸面照常显示），
        编辑器/打印纸张没有这种表达，超出即横向滚动或被裁切。"""
        try:
            sec = doc.sections[0]
            page_w = sec.page_width
            if page_w is None:
                return None
            twips = int(page_w.twips) - int(sec.left_margin.twips) - int(sec.right_margin.twips)
            tblPr = tbl_elem.find(qn("w:tblPr"))
            if tblPr is not None:
                ind = tblPr.find(qn("w:tblInd"))
                if ind is not None and (ind.get(qn("w:type")) or "dxa") == "dxa":
                    try:
                        twips -= int(ind.get(qn("w:w")) or 0)
                    except ValueError:
                        pass
            return round(twips / 15) if twips > 0 else None
        except Exception:  # noqa: BLE001
            return None

    def _process_table(self, tbl_elem: etree._Element, doc: Document) -> str:
        tblPr = tbl_elem.find(qn("w:tblPr"))
        # 第一遍：解析每行的单元格（colspan / vMerge 状态 / 垂直对齐 / 内容）与行高。
        # 注意 DOCX 里 vMerge continue 的单元格是物理存在的 <w:tc>，
        # 列游标只需横向累计 colspan，无需纵向跳列。
        parsed_rows: list[list[tuple[int, str | None, bool, str, str]]] = []
        row_heights: list[int | None] = []
        row_cant_splits: list[bool] = []
        for tr in tbl_elem.findall(qn("w:tr")):
            header_row = tr.find(qn("w:trPr") + "/" + qn("w:tblHeader")) is not None
            # 不允许跨页断行（w:cantSplit）：随行属性往返 Word/WPS
            row_cant_splits.append(tr.find(qn("w:trPr") + "/" + qn("w:cantSplit")) is not None)
            # 行高（w:trHeight，单位 dxa=1/20pt；96dpi 下 px = dxa/15）
            row_height: int | None = None
            tr_height = tr.find(qn("w:trPr") + "/" + qn("w:trHeight"))
            if tr_height is not None:
                try:
                    dxa = int(tr_height.get(qn("w:val")) or 0)
                    if dxa > 0:
                        row_height = round(dxa / 15)
                except ValueError:
                    row_height = None
            row_heights.append(row_height)
            cells_info: list[tuple[int, str | None, bool, str]] = []
            for tc in tr.findall(qn("w:tc")):
                grid_span = tc.find(qn("w:tcPr") + "/" + qn("w:gridSpan"))
                colspan = 1
                if grid_span is not None:
                    val = grid_span.get(qn("w:val"))
                    if val and int(val) > 1:
                        colspan = int(val)

                vmerge: str | None = None
                v_merge = tc.find(qn("w:tcPr") + "/" + qn("w:vMerge"))
                if v_merge is not None:
                    vmerge = v_merge.get(qn("w:val")) or "continue"

                # 垂直对齐：w:vAlign（center → CSS middle）
                cell_style_parts: list[str] = []
                v_align = tc.find(qn("w:tcPr") + "/" + qn("w:vAlign"))
                if v_align is not None:
                    word_val = (v_align.get(qn("w:val")) or "").strip()
                    css_val = {"top": "top", "center": "middle", "bottom": "bottom"}.get(word_val)
                    if css_val and css_val != "top":
                        cell_style_parts.append(f"vertical-align: {css_val}")

                # 单元格底纹：w:shd fill → background-color
                shd = tc.find(qn("w:tcPr") + "/" + qn("w:shd"))
                if shd is not None:
                    fill = (shd.get(qn("w:fill")) or "").strip()
                    if fill and fill not in ("auto", "") and fill.lower() != "ffffff":
                        cell_style_parts.append(f"background-color: #{fill}")

                # 单元格框线：w:tcBorders → border-top/right/bottom/left（nil → 0）
                tc_borders = tc.find(qn("w:tcPr") + "/" + qn("w:tcBorders"))
                if tc_borders is not None:
                    for side in ("top", "right", "bottom", "left"):
                        el = tc_borders.find(qn(f"w:{side}"))
                        if el is None:
                            continue
                        val = (el.get(qn("w:val")) or "").strip()
                        if val in ("nil", "none"):
                            cell_style_parts.append(f"border-{side}: 0")
                            continue
                        if val not in ("single", "thick", "double"):
                            continue
                        try:
                            sz = float(el.get(qn("w:sz")) or "4") / 8.0
                        except ValueError:
                            sz = 0.5
                        color = (el.get(qn("w:color")) or "").strip() or "39424e"
                        if color == "auto":
                            color = "39424e"
                        line_style = "double" if val == "double" else "solid"
                        cell_style_parts.append(f"border-{side}: {sz:g}pt {line_style} #{color}")

                # 单元格边距：w:tcMar / 表级 w:tblCellMar（dxa→px@96dpi = /15）。
                # 编辑器 CSS 默认上下 6px，原文通常上下 0——不物化会让多行表格
                # 虚高数厘米，分页分布整体后移
                tc_mar = tc.find(qn("w:tcPr") + "/" + qn("w:tcMar"))
                if tc_mar is None:
                    tc_mar = tblPr.find(qn("w:tblCellMar")) if tblPr is not None else None
                if tc_mar is not None:
                    pad = {}
                    for side in ("top", "bottom", "left", "right"):
                        el = tc_mar.find(qn(f"w:{side}"))
                        if el is not None:
                            try:
                                dxa = int(el.get(qn("w:w")) or 0)
                                pad[side] = round(dxa / 15)
                            except ValueError:
                                pass
                    if pad:
                        top = pad.get("top", 0)
                        bottom = pad.get("bottom", 0)
                        left = pad.get("left", 0)
                        right = pad.get("right", 0)
                        cell_style_parts.append(f"padding: {top}px {right}px {bottom}px {left}px")

                valign_attr = f' style="{"; ".join(cell_style_parts)}"' if cell_style_parts else ""

                cell_parts: list[str] = []
                for p in tc.findall(qn("w:p")):
                    cell_style_name = self._get_paragraph_style(p, doc)
                    cell_run_defaults = self._effective_run_style(doc, cell_style_name)
                    inner = self._render_runs(p, doc, cell_run_defaults)
                    if not inner.strip():
                        continue
                    # 单元格段落常带直接行距（如 line=240 单倍），与正文行距不同，
                    # 逐段读取并物化——不读则套用正文行距，表格高度失真
                    p_extra = ""
                    pPr = p.find(qn("w:pPr"))
                    spacing = pPr.find(qn("w:spacing")) if pPr is not None else None
                    if spacing is not None:
                        line_val = spacing.get(qn("w:line"))
                        line_rule = spacing.get(qn("w:lineRule"))
                        if line_val:
                            try:
                                lv = int(line_val)
                                if line_rule in ("exact", "atLeast"):
                                    p_extra = f' style="line-height: {lv / 20:g}pt"'
                                else:
                                    # 单元格字体沿用正文规则（宋体系），系数一致
                                    factor = self._font_natural_line_factor("宋体")
                                    p_extra = f' style="line-height: {round(lv / 240 * factor, 3):g}"'
                            except ValueError:
                                pass
                    cell_parts.append(f"<p{p_extra}>{inner}</p>")
                cell_html = "".join(cell_parts) if cell_parts else "<p></p>"
                cells_info.append((colspan, vmerge, header_row, cell_html, valign_attr))
            parsed_rows.append(cells_info)

        # 第二遍之一：统计每个纵向合并起点（列区间）覆盖的总行数。
        # Word 保证同一合并链里各行的 colspan 一致，用 (列起点, colspan) 作键。
        merge_spans: dict[tuple[int, int], int] = {}
        for cells_info in parsed_rows:
            col = 0
            for colspan, vmerge, _header, _html, _valign in cells_info:
                key = (col, colspan)
                if vmerge == "restart":
                    merge_spans[key] = 1
                elif vmerge == "continue" and key in merge_spans:
                    merge_spans[key] += 1
                col += colspan

        # 第二遍之二：输出 HTML。continue 单元格不输出（其内容并入起点格语义），
        # restart 格写真实 rowspan；首行带 w:tblHeader 的行用 th 还原表头语义。
        # w:tblHeader 同时保存为表格级开关，供编辑器分页预览和后续 DOCX 导出复用。
        repeat_header = bool(parsed_rows and any(cell[2] for cell in parsed_rows[0]))
        rows_html: list[str] = []
        # tblGrid 列宽（twips→px@96dpi）：落到首行单元格 data-colwidth，
        # 编辑器 resizable 表与导出端按原文列宽渲染——丢失则均分列宽，
        # 长文本列被挤窄换行，表格高度成倍膨胀（页数失真的主因之一）
        grid = tbl_elem.find(qn("w:tblGrid"))
        col_widths: list[int] = []
        if grid is not None:
            for gc in grid.findall(qn("w:gridCol")):
                try:
                    w_twips = int(gc.get(qn("w:w")) or 0)
                    if w_twips > 0:
                        col_widths.append(round(w_twips / 15))
                except ValueError:
                    col_widths = []
                    break
        # 版心收敛：原文列宽合计超过版心（Word 里伸进右页边距）时按比例压回，
        # 列内文字换行补足行数——编辑器纸张是固定框，超出只会横向滚动。
        # 与 Word「根据窗口自动调整表格」行为一致，导出端按收敛后列宽回写。
        avail_px = self._section_content_width_px(doc, tbl_elem)
        if avail_px and col_widths and sum(col_widths) > avail_px:
            scale = avail_px / sum(col_widths)
            scaled = [max(1, round(w * scale)) for w in col_widths]
            # 末列吸收取整误差，合计恰等于版心宽
            scaled[-1] = max(1, scaled[-1] + avail_px - sum(scaled))
            col_widths = scaled
        for row_index, cells_info in enumerate(parsed_rows):
            cells: list[str] = []
            col = 0
            for colspan, vmerge, header_row, cell_html, valign_attr in cells_info:
                if vmerge == "continue" and (col, colspan) in merge_spans:
                    col += colspan
                    continue
                colspan_attr = f' colspan="{colspan}"' if colspan > 1 else ""
                rowspan_attr = ""
                if vmerge == "restart":
                    span = merge_spans.get((col, colspan), 1)
                    if span > 1:
                        rowspan_attr = f' rowspan="{span}"'
                colwidth_attr = ""
                if row_index == 0 and col_widths and col + colspan <= len(col_widths):
                    # 本项目 tiptap 版本的列宽属性名是 colwidth（跨列值逗号相连）
                    joined = ",".join(str(w) for w in col_widths[col : col + colspan])
                    colwidth_attr = f' colwidth="{joined}"'
                tag = "th" if header_row else "td"
                cells.append(f"<{tag}{colspan_attr}{rowspan_attr}{colwidth_attr}{valign_attr}>{cell_html}</{tag}>")
                col += colspan
            # 整行都是 continue（每列都被纵向合并跨过）时跳过该行，
            # 避免产生无单元格的非法 <tr>
            if cells:
                height_attr = row_heights[row_index]
                height_style = f' style="height: {height_attr}px"' if height_attr else ""
                cant_split_attr = ' data-cant-split="true"' if row_cant_splits[row_index] else ""
                rows_html.append(f"<tr{height_style}{cant_split_attr}>{''.join(cells)}</tr>")

        repeat_attr = ' data-repeat-header="true"' if repeat_header else ""
        # colgroup 显式落列宽：编辑器（tiptap）解析 col 元素回填各格 colwidth，
        # 二次导出时 _read_colgroup_widths 才能读到——只写首行 colwidth 属性
        # 会在「导入→再导出」链路里丢列宽。
        colgroup_html = ""
        if col_widths:
            cols_html = "".join(f'<col style="width: {w}px">' for w in col_widths)
            colgroup_html = f"<colgroup>{cols_html}</colgroup>"
        return f'<table{repeat_attr} style="width:100%">{colgroup_html}{"".join(rows_html)}</table>'

    # ---- Image processing ----

    def _process_drawing(self, drawing: etree._Element, doc: Document) -> str | None:
        """Extract image from a w:drawing element (both inline and anchor).

        Saves to disk when upload_dir is configured, otherwise falls back to
        base64 data URI for backward compatibility.
        """
        try:
            blip = drawing.find(f".//{qn('a:blip')}")
            if blip is None:
                return None
            r_embed = blip.get(qn("r:embed"))
            if not r_embed:
                return None

            part = doc.part
            rel = part.rels.get(r_embed)
            if rel is None:
                return None
            image_part = rel.target_part
            content_type = image_part.content_type
            image_bytes = image_part.blob

            ext = self._content_type_to_ext(content_type)
            original_size_kb = len(image_bytes) / 1024

            # EMF/WMF 矢量图：浏览器无法渲染、python-docx 无法回写。先尽力转
            # PNG（Windows GDI 栅格化）；失败落灰底占位图，避免「导入破图 +
            # 导出静默丢图」的数据丢失链路
            if ext in VECTOR_IMAGE_EXTS:
                converted = vector_to_png(image_bytes, ext)
                if converted is None:
                    converted = placeholder_png()
                image_bytes = converted
                ext = ".png"
                content_type = "image/png"

            # Auto-compress large images
            if len(image_bytes) > self.COMPRESS_THRESHOLD:
                compressed = self._compress_image(image_bytes, content_type)
                if compressed is None:
                    logger.warning(
                        "Image compression failed, using original (%d KB)",
                        int(original_size_kb),
                    )
                else:
                    image_bytes = compressed
                    ext = ".jpg"  # compression always outputs JPEG
                    self._compressed_images.append(
                        f"原图 {int(original_size_kb)}KB → "
                        f"压缩后 {int(len(image_bytes) / 1024)}KB"
                    )

            # Resolve dimensions
            extent = drawing.find(f".//{qn('wp:extent')}")
            width_attr = ""
            height_attr = ""
            if extent is not None:
                cx = extent.get("cx")
                cy = extent.get("cy")
                if cx and cy:
                    w_px = int(int(cx) * 96 / 914400)
                    h_px = int(int(cy) * 96 / 914400)
                    # 宽度钳制到 600px 版心时按纵横比同步缩高：只钳宽会把宽图拉扁
                    if w_px > 600:
                        h_px = max(1, int(h_px * 600 / w_px))
                        w_px = 600
                    width_attr = f' width="{w_px}"'
                    height_attr = f' height="{h_px}"'
                elif cx:
                    w_px = min(int(int(cx) * 96 / 914400), 600)
                    width_attr = f' width="{w_px}"'

            # Save to disk or fall back to base64
            if self._image_dir:
                filename = f"{uuid4().hex}{ext}"
                filepath = os.path.join(self._image_dir, filename)
                with open(filepath, "wb") as f:
                    f.write(image_bytes)
                src = f"{settings.ASSET_URL_PREFIX}/uploads/images/{filename}"
            else:
                import base64
                b64 = base64.b64encode(image_bytes).decode("ascii")
                src = f"data:{content_type};base64,{b64}"

            return f'<img src="{src}"{width_attr}{height_attr} />'
        except Exception:
            logger.warning("Failed to extract image from DOCX drawing", exc_info=True)
            return None

    @staticmethod
    def _content_type_to_ext(content_type: str) -> str:
        ext_map = {
            "image/png": ".png",
            "image/jpeg": ".jpg",
            "image/gif": ".gif",
            "image/bmp": ".bmp",
            "image/tiff": ".tiff",
            "image/webp": ".webp",
            "image/x-emf": ".emf",
            "image/x-wmf": ".wmf",
        }
        return ext_map.get(content_type, ".png")

    @staticmethod
    def _compress_image(image_bytes: bytes, content_type: str) -> bytes | None:
        """Compress image by resizing long edge to max 1600px and encoding as JPEG.

        Returns None if compression fails (caller should use original bytes).
        """
        try:
            from PIL import Image

            img = Image.open(BytesIO(image_bytes))

            # Skip vector formats that PIL can't re-encode meaningfully
            if img.format in ("WMF", "EMF"):
                return None

            # Convert to RGB for JPEG. RGBA/LA/P 带透明通道的图直接 convert("RGB")
            # 会把透明像素落成黑底（截图/印章类图导入即花）——先粘白底再转
            if img.mode in ("RGBA", "LA", "P"):
                if img.mode == "P":
                    img = img.convert("RGBA")
                background = Image.new("RGB", img.size, (255, 255, 255))
                background.paste(img, mask=img.split()[-1])
                img = background
            elif img.mode != "RGB":
                img = img.convert("RGB")

            # Resize if either dimension exceeds 1600px
            max_edge = 1600
            w, h = img.size
            if w > max_edge or h > max_edge:
                ratio = min(max_edge / w, max_edge / h)
                new_w = int(w * ratio)
                new_h = int(h * ratio)
                img = img.resize((new_w, new_h), Image.LANCZOS)

            buf = BytesIO()
            img.save(buf, format="JPEG", quality=80, optimize=True)
            return buf.getvalue()
        except Exception:
            logger.warning("Image compression failed", exc_info=True)
            return None

    # ---- Helpers ----

    def _resolve_alignment(
        self, p_elem: etree._Element, doc: Document
    ) -> str | None:
        """Resolve effective text alignment from paragraph properties and style chain.

        Many DOCX files define alignment in the paragraph style (e.g.「正文」
        style has jc=both), not directly on the paragraph. Walking up the
        style hierarchy ensures inherited alignment is captured.

        样式链尽头回退 docDefaults pPrDefault 的 jc，再回退 Word 默认
        左对齐——部分文档（如科慧通梳理）的 Heading 样式无 basedOn，不继承
        Normal 的两端对齐，Word 渲染为左对齐；此前返回 None 会让规则聚合
        拿大标题的 center 铺满整级标题。
        """
        pPr = p_elem.find(qn("w:pPr"))

        # 1. Direct paragraph formatting takes precedence
        if pPr is not None:
            jc = pPr.find(qn("w:jc"))
            if jc is not None:
                val = jc.get(qn("w:val"))
                if val:
                    return val

        # 2. Walk up the style chain（无 pStyle 时走文档默认段落样式——
        # Word 里无 pStyle 的段落用 Normal 渲染，jc 随 Normal）
        chain_head = None
        if pPr is not None:
            pStyle = pPr.find(qn("w:pStyle"))
            if pStyle is not None:
                style_id = pStyle.get(qn("w:val"))
                if style_id:
                    try:
                        chain_head = doc.styles[style_id]
                    except (KeyError, ValueError):
                        chain_head = None
        if chain_head is None:
            chain_head = self._default_paragraph_style(doc)
        style = chain_head
        while style:
            style_pPr = style.element.find(qn("w:pPr"))
            if style_pPr is not None:
                jc = style_pPr.find(qn("w:jc"))
                if jc is not None:
                    val = jc.get(qn("w:val"))
                    if val:
                        return val
            style = getattr(style, "base_style", None)

        # 3. docDefaults pPrDefault 的 jc
        try:
            doc_defaults = doc.styles.element.find(qn("w:docDefaults"))
            ppr_default = doc_defaults.find(qn("w:pPrDefault")) if doc_defaults is not None else None
            jc = ppr_default.find(qn("w:jc")) if ppr_default is not None else None
            if jc is not None and jc.get(qn("w:val")):
                return jc.get(qn("w:val"))
        except Exception:  # noqa: BLE001
            pass

        # 4. Word 默认：左对齐
        return "left"

    def _doc_default_font(self, doc: Document) -> tuple[str | None, float | None]:
        """docDefaults rPrDefault 的默认字体与字号（pt）。

        不少模板（含 python-docx 默认模板）的生效字体/字号只定义在
        docDefaults 里，样式链上读不到——不兜底则无直接格式的段落/列表
        回落 GB 16pt，与原文差一档。
        """
        try:
            defaults = doc.styles.element.find(qn("w:docDefaults"))
            rpr_default = defaults.find(qn("w:rPrDefault")) if defaults is not None else None
            rPr = rpr_default.find(qn("w:rPr")) if rpr_default is not None else None
            if rPr is None:
                return None, None
            fam = None
            fonts = rPr.find(qn("w:rFonts"))
            if fonts is not None:
                fam = fonts.get(qn("w:eastAsia")) or fonts.get(qn("w:ascii")) or fonts.get(qn("w:hAnsi"))
            sz_el = rPr.find(qn("w:sz"))
            sz_val = sz_el.get(qn("w:val")) if sz_el is not None else None
            sz = float(sz_val) / 2 if sz_val and sz_val.isdigit() else None
            return fam, sz
        except Exception:  # noqa: BLE001
            return None, None

    def _default_paragraph_style(self, doc: Document):
        """文档默认段落样式（styles.xml 里 w:type="paragraph" w:default="1"）。"""
        try:
            for style in doc.styles:
                el = style.element
                if el.get(qn("w:type")) == "paragraph" and el.get(qn("w:default")) == "1":
                    return style
        except Exception:  # noqa: BLE001
            pass
        return None

    def _extract_text(self, elem: etree._Element) -> str:
        """Extract all text content from an element."""
        parts: list[str] = []
        for t in elem.iter(qn("w:t")):
            if t.text:
                parts.append(t.text)
        return "".join(parts)
