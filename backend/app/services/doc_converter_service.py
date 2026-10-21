"""文档转 Markdown 服务。

封装公共服务提供的转 Markdown 接口：
- 上传 doc/docx/ppt/pptx/xls/xlsx/pdf 及视频/图片等文件，同步转换为 Markdown 返回。
- API-Key 从配置读取，不暴露给前端。
- 外部接口必须设置超时，并对失败做分类（连接失败 / 认证失败 / 转换失败），
  保留可诊断的失败信息。
"""
from __future__ import annotations

import logging

import httpx

from app.core.config import settings

logger = logging.getLogger(__name__)

# 可上传并调用转 MD 服务的完整扩展名白名单：文档 + 视频 + 图片
# .csv/.eml 由后端专属分块策略处理（table/email，读原始二进制），不走公共服务转 MD；
# 加入白名单是为了放行上传落盘（拿 file_url），转换环节会因公共服务不支持而提示手动录入
CONVERTABLE_EXTENSIONS = {
    ".doc", ".docx", ".ppt", ".pptx", ".xls", ".xlsx", ".pdf",
    ".mp4", ".avi", ".mov", ".wmv", ".mkv", ".flv",
    ".jpg", ".jpeg", ".png", ".gif", ".bmp", ".webp",
    ".csv", ".eml",
    ".et", ".wps", ".dps",
    ".txt", ".md",
}


class DocConvertError(Exception):
    """转换失败统一异常，message 可直接作为用户提示。"""


async def convert_file_to_markdown(filename: str, content: bytes) -> str:
    # 未配置转换服务的部署（如体验版/社区版）快速失败并给出准确原因，
    # 避免拿空/内网默认地址空耗超时
    if not settings.CONVERTER_BASE_URL.strip():
        raise DocConvertError("该部署未配置文档转换服务，请手动录入正文或联系管理员配置")
    """调用公共服务转 MD 接口，把文件内容转换为 Markdown 文本。

    文档/视频/图片等所有白名单类型均调用该接口，由公共服务决定如何解析
    （视频/图片具体能识别出什么内容以接口实际返回为准）。

    Args:
        filename: 原始文件名（用于扩展名校验和表单字段）
        content: 文件二进制内容

    Returns:
        转换出的 Markdown 文本

    Raises:
        DocConvertError: 扩展名不支持 / 转换服务不可用 / 认证失败 / 转换失败
    """
    # 扩展名白名单校验（系统边界处校验输入）
    ext = ""
    if filename and "." in filename:
        ext = "." + filename.rsplit(".", 1)[-1].lower()
    if ext not in CONVERTABLE_EXTENSIONS:
        raise DocConvertError(f"不支持的文件类型: {ext or '未知'}，仅支持文档/视频/图片等常见格式")

    url = f"{settings.CONVERTER_BASE_URL}/api/converter/to-md"
    headers = {"X-API-Key": settings.CONVERTER_API_KEY}

    try:
        async with httpx.AsyncClient(timeout=settings.CONVERTER_TIMEOUT) as client:
            resp = await client.post(
                url,
                params={"provider": "local", "raw": "false"},
                headers=headers,
                files={"file": (filename, content)},
            )
    except httpx.TimeoutException:
        logger.error("[convert_file_to_markdown] 转换服务超时: %s (timeout=%ss)", url, settings.CONVERTER_TIMEOUT)
        raise DocConvertError("文档转换超时，请稍后重试或改用手动录入正文")
    except httpx.HTTPError as e:
        # 连接失败等网络层错误：服务不可达
        logger.error("[convert_file_to_markdown] 转换服务连接失败: %s, %s", url, e)
        raise DocConvertError("文档转换服务不可用，请稍后重试或改用手动录入正文")

    # 认证失败：key 无效或未配置
    if resp.status_code == 401:
        logger.error("[convert_file_to_markdown] 转换服务认证失败(401)")
        raise DocConvertError("文档转换服务认证失败，请联系管理员检查配置")

    # 其他非 200 状态：服务端转换失败（文件损坏、sidecar 未启动等）
    if resp.status_code != 200:
        logger.error(
            "[convert_file_to_markdown] 转换失败: status=%s, body=%s",
            resp.status_code, resp.text[:500],
        )
        # 尝试提取服务端错误信息，保留可诊断细节
        detail = ""
        try:
            data = resp.json()
            detail = str(data.get("detail") or data.get("message") or "")
        except Exception:
            pass
        raise DocConvertError(f"文档转换失败: {detail or resp.status_code}")

    # 解析返回 JSON：{"code": 0, "message": "ok", "data": {"markdown": "...", ...}}
    # 注意：公共服务用 code=0 表示成功（非 200），兼容两种
    try:
        data = resp.json()
    except Exception:
        logger.error("[convert_file_to_markdown] 返回非 JSON: %s", resp.text[:500])
        raise DocConvertError("文档转换服务返回格式异常")

    if data.get("code") not in (0, 200) or not (data.get("data") or {}).get("markdown"):
        logger.error("[convert_file_to_markdown] 返回业务错误: %s", str(data)[:500])
        raise DocConvertError("文档转换失败，请检查文件是否损坏后重试")

    markdown = data["data"]["markdown"]
    logger.info("[convert_file_to_markdown] 转换成功: %s, md 长度=%d", filename, len(markdown))
    return markdown
