from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, Field


class CommentCreate(BaseModel):
    content: str = Field(min_length=1, max_length=4000)
    quote: str | None = Field(default=None, max_length=1000)


class CommentReplyCreate(BaseModel):
    content: str = Field(min_length=1, max_length=4000)


class CommentStatusUpdate(BaseModel):
    status: str


class CommentOut(BaseModel):
    id: uuid.UUID
    document_id: uuid.UUID
    author_id: uuid.UUID
    author_name: str | None = None
    content: str
    quote: str | None
    status: str
    # 回复项为 dict：{id, author_id, author_name, content, created_at}，author_name 读时解析
    replies: list = []
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}
