from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, Field


class BlockPermissionItem(BaseModel):
    block_id: str = Field(min_length=1, max_length=100)
    user_id: uuid.UUID
    can_write: bool = True


class BlockPermissionUpsertRequest(BaseModel):
    items: list[BlockPermissionItem]


class BlockPermissionOut(BaseModel):
    id: uuid.UUID
    document_id: uuid.UUID
    block_id: str
    user_id: uuid.UUID
    can_write: bool
    created_at: datetime | None = None
    updated_at: datetime | None = None

    model_config = {"from_attributes": True}


class BlockPermissionMapOut(BaseModel):
    permissions: dict[str, bool]
