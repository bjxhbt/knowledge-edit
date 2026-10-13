"""动态水印：客户端 IP 提取 + 水印文字生成（预览与导出共用，确保一致）。"""

from datetime import datetime

from fastapi import Request


def get_client_ip(request: Request) -> str:
    """提取客户端真实 IP：X-Forwarded-For 首段 → X-Real-IP → request.client.host 兜底。

    nginx 反代已设 X-Forwarded-For + X-Real-IP（docker/nginx.conf），后端此前从未读取。
    """
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        return forwarded.split(",")[0].strip()
    real_ip = request.headers.get("x-real-ip")
    if real_ip:
        return real_ip.strip()
    return request.client.host if request.client else "unknown"


def build_watermark_text(user, request: Request) -> str:
    """生成水印文字：姓名 日期（导出用单行，不含 IP/时间）。"""
    name = user.display_name or user.username
    date = datetime.now().strftime("%Y-%m-%d")
    return f"{name} {date}"
