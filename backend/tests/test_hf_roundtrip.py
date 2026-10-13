# -*- coding: utf-8 -*-
"""页眉页脚导出/导入一致性闭环验证（不依赖浏览器）。

1) 构造双节 HTML（第一节页眉A+页码连续，第二节页眉B+重新编号+首页不同）
   + page_layout，走 DocxExportService 产出 docx；
2) 用 python-docx 读回：节数、每节 header/footer 文本、different_first_page、
   pgNumType（重编/起始值）、页码域是否存在；
3) 用 DocxImportService 把该 docx 转回 HTML，断言页眉页脚是否保留。
"""
import io
import json
import sys

sys.path.insert(0, ".")

from app.services.docx_export_service import DocxExportService
from docx import Document


def hf(content="", align="center"):
    return {"content": content, "alignment": align}


def sec(id, name, header, first=False, restart=False, start=1, linked=False, first_page=False):
    return {
        "id": id, "name": name, "linkedToPrevious": linked,
        "differentFirstPage": first_page, "differentOddEven": False,
        "header": hf(header), "firstHeader": hf(), "evenHeader": hf(),
        "footer": hf(), "firstFooter": hf(), "evenFooter": hf(),
        "showHeaderRule": True, "headerDistance": 15, "footerDistance": 15,
        "pageNumber": {
            "enabled": True, "position": "footer-outside",
            "mode": "restart" if restart else "continue", "startAt": start,
            "format": "arabic", "showDash": True,
        },
    }


layout = {"version": 1, "sections": [
    sec("section-1", "第 1 节", "局办公室文件"),
    sec("section-2", "第 2 节", "专项工作简报", restart=True, start=1, linked=False, first_page=True),
]}

html = (
    '<h2>测试文档标题</h2>'
    '<p>第一节正文内容，用于验证导出分节与页眉页脚写入。</p>'
    '<div data-gov-section-break="true" data-gov-section-id="section-2"></div>'
    '<h2>第二节标题</h2>'
    '<p>第二节正文内容，第二节使用独立页眉并重新编号。</p>'
)

svc = DocxExportService()
data = svc.convert(html, page_layout=layout)
with open("_hf_test.docx", "wb") as f:
    f.write(data)
print("== 导出 docx 字节数:", len(data))

# ---------- 读回断言 ----------
doc = Document(io.BytesIO(data))
print("== 节数:", len(doc.sections))
for i, s in enumerate(doc.sections):
    hdr = "\n".join(p.text for p in s.header.paragraphs).strip()
    ftr = "\n".join(p.text for p in s.footer.paragraphs).strip()
    fhdr = "\n".join(p.text for p in s.first_page_header.paragraphs).strip() if hasattr(s, "first_page_header") else "(n/a)"
    sectPr = s._sectPr
    pgnum = sectPr.find("{http://schemas.openxmlformats.org/wordprocessingml/2006/main}pgNumType")
    pgnum_info = dict(pgnum.attrib) if pgnum is not None else None
    print(f"-- 节{i + 1}: header={hdr!r} footer={ftr!r} first_header={fhdr!r}")
    print(f"   different_first_page={s.different_first_page_header_footer} pgNumType={pgnum_info}")
    # 页码域检测
    xml = s.footer._element.xml if s.footer is not None else ""
    has_page_field = "PAGE" in xml and "fldChar" in xml
    print(f"   footer 含 PAGE 域: {has_page_field}")

# ---------- 导入闭环 ----------
from app.services.docx_import_service import DocxImportService

imp = DocxImportService()
result = imp.convert(data)
out_html = result.html if hasattr(result, "html") else str(result)
print("== 导入输出类型:", type(result).__name__, "长度:", len(out_html or ""))
found_header = any(k in (out_html or "") for k in ("局办公室文件", "专项工作简报"))
print("== 导入 HTML 保留页眉内容:", found_header)
print("== 导入分节符:", "data-gov-section-break" in (out_html or ""))
pl = getattr(result, "page_layout", None)
print("== page_layout:")
if pl:
    for s in pl.get("sections", []):
        print("  ", json.dumps({k: s[k] for k in ("id", "linkedToPrevious", "differentFirstPage", "header", "showHeaderRule")}, ensure_ascii=False))
        print("   pageNumber:", json.dumps(s.get("pageNumber"), ensure_ascii=False))
print("== 导入 HTML 片段:", (out_html or "")[:300].replace("\n", " "))

# ---- 富文本页眉往返：红字加粗 18pt ----
rich_layout = {"version": 1, "sections": [{**layout["sections"][0], "id": "section-1",
    "header": {"content": "红头加粗文件", "alignment": "center",
               "html": '<span style="color:#c8252a;font-size:18pt"><b>红头加粗文件</b></span>'}}]}
rich_docx = DocxExportService().convert("<p>富文本验证。</p>", page_layout=rich_layout)
rp = Document(io.BytesIO(rich_docx)).sections[0].header.paragraphs[0]
rich_runs = [(r.text.strip(), r.bold, str(r.font.color.rgb) if r.font.color and r.font.color.rgb else None, r.font.size.pt if r.font.size else None) for r in rp.runs if r.text.strip()]
print("== 富文本导出 runs:", rich_runs)
rich_back = DocxImportService().convert(rich_docx).page_layout["sections"][0]["header"]
print("== 富文本导入还原:", json.dumps(rich_back, ensure_ascii=False))
assert rich_runs and rich_runs[0][1] is True and rich_runs[0][2] == "C8252A" and rich_runs[0][3] == 18.0, "rich export failed"
assert rich_back.get("html") and "color" in rich_back["html"] and "<b>" in rich_back["html"], "rich import failed"
print("== 富文本往返断言通过")
