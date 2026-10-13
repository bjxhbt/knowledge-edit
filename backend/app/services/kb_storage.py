"""知识库上传文件存储辅助：日期目录归档 + 换文件时安全删旧。

目录结构：FILE_BASE_DIR/knowledge-upload/YYYY-MM-DD/{uuid}_{原文件名}
- 日期用固定 UTC+8 偏移计算（环境无 tzdata，ZoneInfo('Asia/Shanghai') 会抛
  ZoneInfoNotFoundError，不能依赖时区库）；
- 删旧必须校验路径落在 knowledge-upload 内，防 URL 构造 ../ 路径穿越任意删除；
- 兼容三种历史形态：日期子目录（新）、knowledge-upload 根平铺（过渡期）、
  uploads 根平铺（旧接口历史数据）。
"""
from __future__ import annotations

import logging
import os
import re
import uuid
from datetime import datetime, timedelta, timezone

from app.core.config import settings

logger = logging.getLogger("app")

# 固定北京时间（UTC+8），不依赖 tzdata
_CN_TZ = timezone(timedelta(hours=8))

# 日期文件夹名格式：2026-08-28
_DATE_DIR_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def kb_upload_dir() -> str:
    """知识库上传根目录（kht-files/knowledge-upload）绝对/配置路径。"""
    return os.path.join(settings.FILE_BASE_DIR, settings.KB_UPLOAD_SUBDIR)


def today_dir_name() -> str:
    """当前北京时间日期字符串（YYYY-MM-DD），用作上传子目录名。"""
    return datetime.now(_CN_TZ).strftime("%Y-%m-%d")


def build_upload_path(filename: str) -> tuple[str, str, str]:
    """生成上传落盘路径。

    返回 (file_path, file_url, rel_dir)：
    - file_path：磁盘绝对路径，FILE_BASE_DIR/knowledge-upload/YYYY-MM-DD/{uuid}_{filename}
    - file_url：对外访问地址 /kht-files/knowledge-upload/YYYY-MM-DD/{uuid}_{filename}
    - rel_dir：日期子目录（供调用方创建目录），如 2026-08-28

    自动创建日期目录；不校验文件类型（调用方职责）。
    """
    rel_dir = today_dir_name()
    stored_name = f"{uuid.uuid4().hex}_{filename}"
    base = kb_upload_dir()
    dir_path = os.path.join(base, rel_dir)
    os.makedirs(dir_path, exist_ok=True)
    file_path = os.path.join(dir_path, stored_name)
    file_url = f"/kht-files/{settings.KB_UPLOAD_SUBDIR}/{rel_dir}/{stored_name}"
    return file_path, file_url, rel_dir


def _resolve_url_to_path(file_url: str) -> str | None:
    """把 /kht-files/... 或 /uploads/... 形式的 file_url 解析为磁盘路径。

    仅接受 knowledge-upload（含日期子目录）与 uploads 两种前缀，返回 None 表示
    URL 不属于本服务管理的存储（不删）。段级校验防路径穿越。
    """
    if not file_url or not file_url.startswith("/"):
        return None
    parts = [p for p in file_url.strip("/").split("/") if p]
    if len(parts) < 2:
        return None
    root = parts[0]
    if root == "kht-files" and len(parts) >= 3 and parts[1] == settings.KB_UPLOAD_SUBDIR:
        # /kht-files/knowledge-upload/[date/]name
        rest = parts[2:]
        base = kb_upload_dir()
    elif root == "uploads":
        # /uploads/name（旧接口历史数据）
        rest = parts[1:]
        base = settings.UPLOAD_DIR
    else:
        return None
    # 段级防穿越：不允许 .、..、盘符、反斜杠等非法段
    for seg in rest:
        if not seg or seg in (".", "..") or "/" in seg or "\\" in seg or ":" in seg:
            return None
    # 日期段（若存在）必须是合法日期格式，文件名段不得再含日期目录
    if len(rest) >= 2:
        if not _DATE_DIR_RE.match(rest[0]):
            return None
    return os.path.join(base, *rest)


def remove_kb_file(file_url: str, *, source: str = "unknown") -> None:
    """按 file_url 安全删除磁盘文件（best-effort，失败仅记日志）。

    - 兼容日期目录 / 根平铺 / 旧 uploads 三种路径形态；
    - 解析失败（前缀不符、路径穿越嫌疑）直接跳过不删；
    - FileNotFoundError 视为已清理，不报错。
    """
    file_path = _resolve_url_to_path(file_url)
    if not file_path:
        logger.warning("[kb_storage] 跳过删除（URL 不属于受管存储）: %s, source=%s", file_url, source)
        return
    try:
        os.remove(file_path)
    except FileNotFoundError:
        pass
    except OSError as e:
        logger.warning("[kb_storage] 删除文件失败: %s, %s, source=%s", file_path, e, source)
