"""无头 Chromium 渲染打印 HTML → PDF（「导出 PDF」「导出 OFD」共用渲染层）。

前端把与打印窗口完全一致的全量 HTML（含 @page/字体/分页 CSS）POST 上来，
服务端以同内核 Chromium `page.pdf` 渲染，保证「所见即所得」的多端同源口径。
依赖：playwright（pip）+ chromium（`playwright install chromium`）。

平台注意：Windows 下 uvicorn 强制使用 SelectorEventLoop（不支持子进程），
playwright 的 async API 启动浏览器会抛 NotImplementedError——因此这里用
asyncio.to_thread 把**同步版 playwright** 放进工作线程运行（线程内自管
事件循环，不受主循环限制），Linux/Docker 下同样可用。
"""
from __future__ import annotations

import asyncio


def _render_pdf_sync(html: str) -> bytes:
    from playwright.sync_api import sync_playwright

    with sync_playwright() as p:
        browser = p.chromium.launch()
        try:
            page = browser.new_page()
            page.set_content(html, wait_until="load")
            # 等待字体就绪，避免导出回落默认字体（打印 CSS 通过 @font-face 内嵌中文字体）
            try:
                page.evaluate("() => (document.fonts ? document.fonts.ready : Promise.resolve())")
            except Exception:
                pass
            # prefer_css_page_size：页面尺寸以打印 CSS 的 @page 为准（A4/横向均由此驱动）
            return page.pdf(print_background=True, prefer_css_page_size=True)
        finally:
            browser.close()


async def html_to_pdf(html: str, base_url: str = "") -> bytes:
    if not html or not html.strip():
        raise ValueError("打印 HTML 为空")
    try:
        import playwright  # noqa: F401
    except ImportError as e:  # 友好提示而非裸堆栈
        raise RuntimeError(
            "服务端未安装 playwright：pip install playwright && playwright install chromium"
        ) from e

    # 无头渲染没有宿主页上下文：为相对地址（图片等）注入 <base>，否则图片全裂
    if base_url:
        marker = "<head>"
        injected = f"{marker}<base href=\"{base_url.rstrip('/')}/\">"
        if marker in html:
            html = html.replace(marker, injected, 1)
        else:
            html = injected + html
    return await asyncio.to_thread(_render_pdf_sync, html)
