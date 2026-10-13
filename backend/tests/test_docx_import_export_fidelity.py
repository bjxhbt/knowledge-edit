# backend/tests/test_docx_import_export_fidelity.py
"""docx 导入/导出保真契约（20261008 清单 1.1/1.2 未勾项的回归网）。

覆盖：上下标双向映射、标题启发式过判门槛、分散对齐（distribute）双向、
中文编号通用化、h5 档位、倍数行距兜底字号探测、RGBA 白底压缩、
文本框线性化、脚注转文末括注。均为纯服务级（不连库、不起服务）。
"""
from __future__ import annotations

import io
import os
import re
import zipfile

os.environ.setdefault("DEBUG", "false")

import pytest
from docx import Document as DocxDocument
from lxml import etree

from app.services.docx_export_service import (
    _GBT_FONT_DEFAULTS,
    DocxExportService,
    _cjk_number,
    derive_font_defaults,
)
from app.services.docx_import_service import DocxImportService

WML = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"


def _ns(tag: str) -> str:
    return f"{{{WML}}}{tag}"


def _roundtrip(html: str) -> tuple[bytes, str]:
    """导出 → 导入往返，返回（docx 字节, 回读 html）。"""
    docx_bytes = DocxExportService().convert(html)
    return docx_bytes, DocxImportService().convert(docx_bytes).html


def _document_xml(docx_bytes: bytes) -> str:
    with zipfile.ZipFile(io.BytesIO(docx_bytes)) as z:
        return z.read("word/document.xml").decode("utf-8")


# ── 上下标双向映射 ──


def test_sup_sub_export_writes_vertalign():
    docx_bytes, _ = _roundtrip("<h1>测试</h1><p>面积10m<sup>2</sup>与H<sub>2</sub>O</p>")
    xml = _document_xml(docx_bytes)
    assert "superscript" in xml
    assert "subscript" in xml


def test_sup_sub_import_maps_back():
    svc = DocxImportService()
    doc = DocxDocument()
    p = doc.add_paragraph()
    p.add_run("m")
    r2 = p.add_run("2")
    r2.font.superscript = True
    p.add_run("与H")
    r4 = p.add_run("2")
    r4.font.subscript = True
    buf = io.BytesIO()
    doc.save(buf)
    html = svc.convert(buf.getvalue()).html
    assert "<sup>2</sup>" in html
    assert "<sub>2</sub>" in html


# ── 标题启发式过判门槛（短行 + 无句号 + 字号达标，与前端 isHeadingLine 同口径）──


def _para_with_eastasia_font(doc: DocxDocument, text: str, font: str):
    from docx.oxml.ns import qn

    p = doc.add_paragraph()
    r = p.add_run(text)
    r.font.name = font
    r._element.rPr.rFonts.set(qn("w:eastAsia"), font)
    return p


@pytest.mark.parametrize(
    ("text", "font", "expected"),
    [
        ("总体要求", "黑体", "h2"),  # 短行无句号 → 标题
        ("各单位要提高认识，抓紧落实相关工作，确保任务按期完成。", "黑体", "p"),  # 长句带句号
        ("现就有关事项通知如下", "楷体", "h3"),  # 楷体短行
        ("根据上级文件精神，结合我市实际，现就有关事项通知如下，请认真贯彻执行。", "楷体", "p"),
    ],
)
def test_heading_heuristic_gate(text: str, font: str, expected: str):
    svc = DocxImportService()
    doc = DocxDocument()
    _para_with_eastasia_font(doc, text, font)
    buf = io.BytesIO()
    doc.save(buf)
    read_back = DocxDocument(io.BytesIO(buf.getvalue()))
    p_elem = read_back.element.body.find(_ns("p"))
    assert svc._detect_heading_by_format(p_elem, read_back) == expected


# ── 分散对齐（distribute）双向 ──


def test_distribute_import_adds_text_align_last():
    svc = DocxImportService()
    doc = DocxDocument()
    from docx.enum.text import WD_PARAGRAPH_ALIGNMENT

    p = doc.add_paragraph("二〇二六年十月十三日")
    p.alignment = WD_PARAGRAPH_ALIGNMENT.JUSTIFY
    jc = p._p.get_or_add_pPr().find(_ns("jc"))
    jc.set(_ns("val"), "distribute")
    buf = io.BytesIO()
    doc.save(buf)
    html = svc.convert(buf.getvalue()).html
    assert "text-align:justify" in html
    assert "text-align-last:justify" in html


def test_distribute_export_recognizes_text_align_last():
    docx_bytes, _ = _roundtrip('<p style="text-align:justify;text-align-last:justify">二〇二六年十月十三日</p>')
    xml = _document_xml(docx_bytes)
    assert 'w:val="distribute"' in xml


# ── 中文编号通用化 ──


@pytest.mark.parametrize(
    ("n", "expected"),
    [(0, "〇"), (10, "十"), (16, "十六"), (20, "二十"), (30, "三十"), (31, "三十一"), (48, "四十八"), (99, "九十九")],
)
def test_cjk_number_beyond_thirty(n: int, expected: str):
    assert _cjk_number(n) == expected


def test_cjk_number_overflow_falls_back_arabic():
    assert _cjk_number(100) == "100"
    assert _cjk_number(-1) == "-1"


# ── h5 档位 ──


def test_h5_defaults_present():
    assert "h5_font" in _GBT_FONT_DEFAULTS
    assert "h5_size" in _GBT_FONT_DEFAULTS


def test_h5_follows_format_rules():
    fonts = derive_font_defaults({"h5": {"fontFamily": "'方正仿宋'", "fontSize": "14pt"}})
    assert fonts.get("h5_font") == "方正仿宋"
    assert fonts.get("h5_size") == 14.0


# ── 倍数行距兜底字号探测 ──


def test_line_spacing_multiple_refolds_by_probed_body_size():
    fonts = derive_font_defaults({"p": {"lineHeight": "1.5"}})
    assert fonts["line_spacing_multiple"] == 1.5
    svc = DocxExportService()
    html12 = ('<p style="font-size:12pt;line-height:1.5">' + "正文" * 50 + "</p>") * 5
    svc.convert(html12, font_defaults=dict(fonts))
    assert svc._fonts["body_size"] == 12.0
    assert svc._fonts["line_spacing"] == pytest.approx(18.0)


def test_line_spacing_keeps_default_without_inline_hint():
    fonts = derive_font_defaults({"p": {"lineHeight": "1.5"}})
    svc = DocxExportService()
    svc.convert("<p>无样式正文</p>" * 3, font_defaults=dict(fonts))
    assert svc._fonts["body_size"] == 16.0
    assert svc._fonts["line_spacing"] == pytest.approx(24.0)


# ── RGBA 压缩白底（透明 PNG 不落黑底）──


def _rgba_png_bytes() -> bytes:
    from PIL import Image

    img = Image.new("RGBA", (4, 4), (255, 0, 0, 0))  # 全透明红
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def test_compress_image_rgba_gets_white_background():
    from PIL import Image

    out = DocxImportService._compress_image(_rgba_png_bytes(), "image/png")
    assert out is not None
    img = Image.open(io.BytesIO(out)).convert("RGB")
    # 原图 alpha=0 的像素压缩后应为白底而非黑底
    assert img.getpixel((0, 0)) == (255, 255, 255)


# ── 文本框线性化（红头/版记文字不再静默丢失）──


def test_textbox_content_linearized_to_paragraph():
    svc = DocxImportService()
    doc = DocxDocument()
    doc.add_paragraph("正文一段")
    buf = io.BytesIO()
    doc.save(buf)

    # 向 document.xml 注入带文字的文本框（v:textbox/w:txbxContent）
    zin = zipfile.ZipFile(io.BytesIO(buf.getvalue()))
    doc_xml = zin.read("word/document.xml")
    root = etree.fromstring(doc_xml)
    body = root.find(_ns("body"))
    p = body.find(_ns("p"))
    r = etree.SubElement(p, _ns("r"))
    pict = etree.SubElement(r, _ns("pict"))
    shape = etree.SubElement(pict, "{urn:schemas-microsoft-com:vml}shape")
    textbox = etree.SubElement(shape, "{urn:schemas-microsoft-com:vml}textbox")
    txbx = etree.SubElement(textbox, _ns("txbxContent"))
    tp = etree.SubElement(txbx, _ns("p"))
    tr = etree.SubElement(tp, _ns("r"))
    tt = etree.SubElement(tr, _ns("t"))
    tt.text = "红头机关标志文字"
    out = io.BytesIO()
    etree.ElementTree(root).write(out, xml_declaration=True, encoding="UTF-8", standalone=True)
    merged = io.BytesIO()
    with zipfile.ZipFile(merged, "w", zipfile.ZIP_DEFLATED) as zout:
        for item in zin.namelist():
            data = out.getvalue() if item == "word/document.xml" else zin.read(item)
            zout.writestr(item, data)

    result = svc.convert(merged.getvalue())
    assert "红头机关标志文字" in result.html
    assert any("文本框" in line for line in result.conversion_report)


# ── 脚注转文末括注 ──


def _inject_footnote(docx_bytes: bytes, note_text: str) -> bytes:
    """给 python-docx 产物注入 footnotes.xml + 正文引用（最小可用 docx 脚注）。"""
    zin = zipfile.ZipFile(io.BytesIO(docx_bytes))
    names = zin.namelist()

    footnotes_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        f'<w:footnotes xmlns:w="{WML}">'
        '<w:footnote w:id="-1"><w:p/><w:p/></w:footnote>'
        '<w:footnote w:id="0"><w:p/><w:p/></w:footnote>'
        f'<w:footnote w:id="1"><w:p><w:r><w:t xml:space="preserve">{note_text}</w:t></w:r></w:p></w:footnote>'
        "</w:footnotes>"
    )
    content_types = zin.read("[Content_Types].xml").decode("utf-8")
    content_types = content_types.replace(
        "</Types>",
        '<Override PartName="/word/footnotes.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.footnotes+xml"/></Types>',
    )
    rels = zin.read("word/_rels/document.xml.rels").decode("utf-8")
    rels = rels.replace(
        "</Relationships>",
        '<Relationship Id="rIdFn1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/footnotes" Target="footnotes.xml"/></Relationships>',
    )
    doc_xml = zin.read("word/document.xml")
    root = etree.fromstring(doc_xml)
    body = root.find(_ns("body"))
    p = body.find(_ns("p"))
    r = etree.SubElement(p, _ns("r"))
    rPr = etree.SubElement(r, _ns("rPr"))
    rStyle = etree.SubElement(rPr, _ns("rStyle"))
    rStyle.set(_ns("val"), "FootnoteReference")
    ref = etree.SubElement(r, _ns("footnoteReference"))
    ref.set(_ns("id"), "1")
    out_doc = io.BytesIO()
    etree.ElementTree(root).write(out_doc, xml_declaration=True, encoding="UTF-8", standalone=True)

    merged = io.BytesIO()
    with zipfile.ZipFile(merged, "w", zipfile.ZIP_DEFLATED) as zout:
        for item in names:
            if item == "word/document.xml":
                data = out_doc.getvalue()
            elif item == "[Content_Types].xml":
                data = content_types.encode("utf-8")
            elif item == "word/_rels/document.xml.rels":
                data = rels.encode("utf-8")
            else:
                data = zin.read(item)
            zout.writestr(item, data)
        zout.writestr("word/footnotes.xml", footnotes_xml.encode("utf-8"))
    return merged.getvalue()


def test_footnote_reference_becomes_endnote_bracket_paragraph():
    svc = DocxImportService()
    doc = DocxDocument()
    doc.add_paragraph("正文含脚注")
    buf = io.BytesIO()
    doc.save(buf)
    merged = _inject_footnote(buf.getvalue(), "参见国务院有关文件")

    result = svc.convert(merged)
    assert "<sup>[1]</sup>" in result.html
    # 括注段落会带导入物化的 inline 样式，按结构而非原文匹配
    assert re.search(r"<p[^>]*>\[1\] 参见国务院有关文件</p>", result.html)
    assert any("脚注/尾注" in line for line in result.conversion_report)
