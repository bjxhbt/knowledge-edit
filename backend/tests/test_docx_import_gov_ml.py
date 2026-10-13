# backend/tests/test_docx_import_gov_ml.py
"""Word 多级编号导入映射（gov-ml）：导出→导入往返与反例。

编辑器 gov-ml 列表导出的 docx 是真 Word 多级编号对象（abstractNum 四层
一、（一）、1.、（1））；导入侧按 abstractNum 签名识别并还原顶层 ol 的
gov-ml 类——层级形状不同的编号体系（法式 1./1.1. 等）不得误判。
"""
from __future__ import annotations

import os

os.environ.setdefault("DEBUG", "false")

from bs4 import BeautifulSoup

from app.services.docx_export_service import DocxExportService
from app.services.docx_import_service import DocxImportService

GOV_ML_HTML = (
    "<h1>测试公文</h1>"
    '<ol class="gov-ml">'
    "<li>第一项</li>"
    "<li>第二项<ol><li>子项一</li><li>子项二</li></ol></li>"
    "<li>第三项<ol><li>三层子项</li></ol></li>"
    "</ol>"
    "<p>正文段落。</p>"
)

PLAIN_HTML = (
    "<ol><li>普通一项</li><li>普通两项<ol><li>普通子项</li></ol></li></ol>"
)


def _import(html: str) -> str:
    docx_bytes = DocxExportService().convert(html)
    return DocxImportService().convert(docx_bytes).html


def _mutate_gov_abstract(docx_bytes: bytes, mutate) -> bytes:
    """打开导出的 docx，对 lvlText 含「%1、」的 abstractNum 做变更后回写。"""
    import io

    from docx import Document as DocxDocument

    doc = DocxDocument(io.BytesIO(docx_bytes))
    numbering = doc.part.numbering_part.element
    for abstract in numbering.findall(
        "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}abstractNum"
    ):
        texts = [
            el.get("{http://schemas.openxmlformats.org/wordprocessingml/2006/main}val")
            for el in abstract.findall(
                ".//{http://schemas.openxmlformats.org/wordprocessingml/2006/main}lvlText"
            )
        ]
        if "%1、" in texts:
            mutate(abstract)
            break
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


def test_gov_ml_roundtrip_keeps_class():
    html = _import(GOV_ML_HTML)
    soup = BeautifulSoup(html, "html.parser")
    gov_ols = soup.find_all("ol", class_="gov-ml")
    assert len(gov_ols) == 1, "只有顶层 ol 挂 gov-ml"
    top = gov_ols[0]
    assert top.find_all("li") and top.find("li").get_text().strip() == "第一项"
    # 嵌套层级还原：顶层第二项 li 内嵌 ol
    li2 = top.find_all("li", recursive=False)[1]
    assert li2.get_text().strip().startswith("第二项")
    nested = li2.find("ol")
    assert nested is not None, "嵌套 ol 在顶层 li 内"
    assert nested.get("class") is None or "gov-ml" not in (nested.get("class") or [])


def test_legal_numbering_not_mapped():
    def to_legal(abstract):
        ns = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
        lvls = abstract.findall(f"{ns}lvl")
        # 改成 1. / 1.1. 法式：L0 改 decimal %1.，L1 改 decimal %1%2.
        for ilvl, (fmt, text) in ((0, ("decimal", "%1.")), (1, ("decimal", "%1.%2.")), (2, ("decimal", "%1.%2.%3."))):
            lvl = lvls[ilvl]
            lvl.find(f"{ns}numFmt").set(f"{ns}val", fmt)
            lvl.find(f"{ns}lvlText").set(f"{ns}val", text)

    docx_bytes = _mutate_gov_abstract(DocxExportService().convert(GOV_ML_HTML), to_legal)
    html = DocxImportService().convert(docx_bytes).html
    soup = BeautifulSoup(html, "html.parser")
    assert soup.find("ol", class_="gov-ml") is None, "法式编号不得映射 gov-ml"
    assert soup.find_all("ol"), "仍应导入为普通嵌套 ol"


def test_two_level_variant_still_mapped():
    """手造文档常见：只定义两级（一、（一）），L2/L3 缺省仍按公文式映射。"""

    def drop_deep_levels(abstract):
        ns = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
        for lvl in abstract.findall(f"{ns}lvl"):
            if int(lvl.get(f"{ns}ilvl")) >= 2:
                abstract.remove(lvl)

    docx_bytes = _mutate_gov_abstract(DocxExportService().convert(GOV_ML_HTML), drop_deep_levels)
    html = DocxImportService().convert(docx_bytes).html
    soup = BeautifulSoup(html, "html.parser")
    assert soup.find("ol", class_="gov-ml") is not None, "两级中文编号仍是公文式"


def test_plain_ordered_list_not_mapped():
    html = _import(PLAIN_HTML)
    soup = BeautifulSoup(html, "html.parser")
    assert soup.find("ol", class_="gov-ml") is None
    assert soup.find_all("ol")
