from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel


class VersionOut(BaseModel):
    id: uuid.UUID
    document_id: uuid.UUID
    version_number: int
    title: str
    change_type: str
    version_type: str = "work"
    parent_version_id: uuid.UUID | None = None
    change_summary: dict | None = None
    # 里程碑版本对应的中台版本号（仅中台导入/定稿版本有值），版本历史展示小数标签用
    external_version: int | None = None
    created_at: datetime

    model_config = {"from_attributes": True}


class VersionDetailOut(VersionOut):
    content_html: str


class VersionCompareRequest(BaseModel):
    version_a: int
    version_b: int
