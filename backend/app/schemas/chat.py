from __future__ import annotations

from pydantic import BaseModel, Field


from uuid import UUID

# 单条提问长度上限（字符），与前端 QUESTION_MAX_LENGTH 对齐；
# 历史回放含助手长回答且存在旧存量超长消息，放宽到 20000 仅兜底防滥用
CHAT_MESSAGE_MAX_LENGTH = 4000
CHAT_HISTORY_MAX_LENGTH = 20000


class HistoryMessage(BaseModel):
    role: str = Field(max_length=20)
    content: str = Field(max_length=CHAT_HISTORY_MAX_LENGTH)


class ChatRequest(BaseModel):
    message: str = Field(max_length=CHAT_MESSAGE_MAX_LENGTH)
    session_id: str | None = None
    model: str | None = None
    document_id: UUID | None = None
    editor_doc_id: UUID | None = None
    history: list[HistoryMessage] | None = None
