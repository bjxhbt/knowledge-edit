from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone

import bcrypt
import jwt

from app.core.config import settings


def hash_password(plain: str) -> str:
    return bcrypt.hashpw(plain.encode(), bcrypt.gensalt()).decode()


def verify_password(plain: str, hashed: str) -> bool:
    return bcrypt.checkpw(plain.encode(), hashed.encode())


def create_access_token(user_id: str, jti: str | None = None) -> str:
    expire = datetime.now(timezone.utc) + timedelta(hours=24)
    # 不签 role claim：鉴权以 DB 中 role_id→permissions 为准（get_current_user 每请求查库，实时生效）
    payload: dict = {"sub": user_id, "exp": expire}
    # SSO 登录签发的 token 带 jti，用于服务端注销校验；普通账密登录不传、行为不变
    if jti:
        payload["jti"] = jti
    return jwt.encode(payload, settings.JWT_SECRET, algorithm="HS256")


def create_collaboration_token(
    user_id: str,
    document_id: str,
    permission: str = "edit",
    expires_in_seconds: int = 600,
) -> str:
    """签发短期协同房间票据。

    协同 WebSocket 无法像普通 HTTP 请求一样携带 Authorization 头，
    因此由已通过文档权限校验的 API 端点签发绑定到具体文档的短期票据。
    WebSocket 服务只接受 scope=collab 且 doc 与房间名一致的票据。
    """
    now = datetime.now(timezone.utc)
    expire = now + timedelta(seconds=expires_in_seconds)
    payload = {
        "sub": user_id,
        "doc": document_id,
        "scope": "collab",
        "permission": permission,
        # 权限撤销校验需要知道票据签发时刻；使用整数秒保证 Node/Python
        # 两侧比较口径一致。
        "iat": int(now.timestamp()),
        "iat_ms": int(now.timestamp() * 1000),
        "exp": expire,
    }
    return jwt.encode(payload, settings.JWT_SECRET, algorithm="HS256")


def create_embed_token(
    owner_user_id: str,
    document_id: str,
    caller_app_id: str,
    expires_in_hours: int | None = None,
) -> str:
    """签发开放 API 嵌入页访问令牌（免登录编辑）。

    对接方系统的终端用户没有本平台账号，edit_url 里的 ?token= 即凭据。
    scope=openembed 与登录 token（无 scope）/协同票据（scope=collab）区分；
    sub 绑定调用方的对接账号，使协同票据链路（owner 恒 edit）可以复用。
    """
    now = datetime.now(timezone.utc)
    expire = now + timedelta(hours=expires_in_hours or settings.OPEN_API_EMBED_TOKEN_TTL_HOURS)
    payload = {
        "sub": owner_user_id,
        "doc": document_id,
        "caller": caller_app_id,
        "scope": "openembed",
        "iat": int(now.timestamp()),
        "exp": expire,
    }
    return jwt.encode(payload, settings.JWT_SECRET, algorithm="HS256")


def create_station_login_ticket(user_id: str, copy_id: str, expires_in_seconds: int = 60) -> str:
    """签发嵌入协同的一次性站内登录票据（collab-session → /auth/embed-exchange）。

    与协同票据分离：本票据只用于换取标准登录 JWT（scope=station-login），短时效
    降低泄露窗口；sub 为影子用户，doc 为协同副本（落地页校验上下文用）。
    """
    now = datetime.now(timezone.utc)
    payload = {
        "sub": user_id,
        "doc": copy_id,
        "scope": "station-login",
        "jti": uuid.uuid4().hex,
        "iat": int(now.timestamp()),
        "exp": now + timedelta(seconds=expires_in_seconds),
    }
    return jwt.encode(payload, settings.JWT_SECRET, algorithm="HS256")


def decode_token(token: str) -> dict:
    return jwt.decode(token, settings.JWT_SECRET, algorithms=["HS256"])
