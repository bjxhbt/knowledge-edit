from __future__ import annotations

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel


class UploadedDocOut(BaseModel):
    id: UUID
    title: str
    file_key: str | None
    summary: str | None
    suggested_questions: list[str] | None
    is_chunked: bool
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}
