from __future__ import annotations

from pydantic import BaseModel


class YjsUpdatePayload(BaseModel):
    room_name: str
    document_id: str  # 与路径参数比对（str 而非 UUID，便于不匹配报 400 而非 422）
    updates: list[str]  # base64


class YjsUpdateListOut(BaseModel):
    updates: list[str]  # base64
