from __future__ import annotations

from pydantic import BaseModel


from uuid import UUID


class HistoryMessage(BaseModel):
    role: str
    content: str


class ChatRequest(BaseModel):
    message: str
    session_id: str | None = None
    model: str | None = None
    document_id: UUID | None = None
    editor_doc_id: UUID | None = None
    history: list[HistoryMessage] | None = None
