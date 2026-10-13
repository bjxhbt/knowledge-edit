from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel


class FormatTemplateOut(BaseModel):
    id: str
    name: str
    code: str | None
    description: str
    style_rules: dict
    is_system: bool
    is_active: bool
    sort_order: int
    category: str
    created_by: str | None
    created_at: datetime | None
    updated_at: datetime | None

    model_config = {"from_attributes": True, "populate_by_name": True}

    @classmethod
    def model_validate(cls, obj, **kwargs):
        if hasattr(obj, 'id') and not isinstance(obj.id, str):
            obj.id = str(obj.id)
        if hasattr(obj, 'created_by') and obj.created_by is not None and not isinstance(obj.created_by, str):
            obj.created_by = str(obj.created_by)
        return super().model_validate(obj, **kwargs)


class FormatTemplateCreate(BaseModel):
    name: str
    code: str | None = None
    description: str = ""
    style_rules: dict
    sort_order: int = 0
    is_active: bool = True
    category: str = "user"


class FormatTemplateUpdate(BaseModel):
    name: str | None = None
    description: str | None = None
    style_rules: dict | None = None
    is_active: bool | None = None
    sort_order: int | None = None
