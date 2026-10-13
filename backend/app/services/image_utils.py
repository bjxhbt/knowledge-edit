"""图片格式工具：矢量图（EMF/WMF）转 PNG 与占位图生成。

EMF/WMF 是政务 docx 常见的矢量图格式（扫描章、组织架构图），但浏览器无法
渲染、python-docx 无法回写：导入侧存原样字节会导致编辑区破图，导出侧
add_picture 抛 UnrecognizedImageError 后图片被静默丢弃。统一在此转换为
PNG 位图；转换失败（Linux 无 GDI）时落灰底占位图兜底。
"""

from __future__ import annotations

import logging
import tempfile
from io import BytesIO
from pathlib import Path

logger = logging.getLogger(__name__)

VECTOR_IMAGE_EXTS = (".emf", ".wmf")


def vector_to_png(image_bytes: bytes, ext: str) -> bytes | None:
    """EMF/WMF 转 PNG 位图，失败返回 None（调用方落占位图）。

    Windows 下 Pillow 经 GDI 栅格化可完成转换；Linux 无 GDI 常态失败。
    WMF 插件依赖真实文件路径识别，故先落临时文件再打开。
    """
    tmp_path = ""
    try:
        from PIL import Image

        with tempfile.NamedTemporaryFile(suffix=ext, delete=False) as tmp:
            tmp.write(image_bytes)
            tmp_path = tmp.name
        with Image.open(tmp_path) as im:
            im.load()
            buf = BytesIO()
            im.convert("RGBA").save(buf, format="PNG")
            return buf.getvalue()
    except Exception:
        logger.warning("EMF/WMF 转 PNG 失败，将使用占位图兜底（ext=%s）", ext, exc_info=True)
        return None
    finally:
        if tmp_path:
            Path(tmp_path).unlink(missing_ok=True)


def placeholder_png() -> bytes:
    """矢量图转换失败时的灰底占位图：浏览器可显示、导出 DOCX 不丢图。"""
    from PIL import Image

    buf = BytesIO()
    Image.new("RGB", (600, 400), (238, 240, 245)).save(buf, format="PNG")
    return buf.getvalue()
