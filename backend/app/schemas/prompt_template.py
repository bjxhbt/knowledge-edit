from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel


class PromptTemplateOut(BaseModel):
    id: str
    code: str
    name: str
    category: str
    description: str
    content: str
    variable_schema: list[dict] | None
    is_active: bool
    is_builtin: bool
    sort_order: int
    created_at: datetime | None
    updated_at: datetime | None

    model_config = {"from_attributes": True, "populate_by_name": True}

    @classmethod
    def model_validate(cls, obj, **kwargs):
        if hasattr(obj, 'id') and not isinstance(obj.id, str):
            obj.id = str(obj.id)
        return super().model_validate(obj, **kwargs)


class PromptTemplateUpdate(BaseModel):
    name: str | None = None
    description: str | None = None
    content: str | None = None
    is_active: bool | None = None


class CategoryOut(BaseModel):
    code: str
    label: str
