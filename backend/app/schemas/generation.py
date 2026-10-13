from __future__ import annotations


from pydantic import BaseModel


class GenerationRequest(BaseModel):
    template_code: str
    attributes: dict
    length: str = "medium"  # short | medium | long
    formality: str = "formal"  # formal | standard
    detail_level: str = "balanced"  # concise | balanced | detailed
    lock_titles: bool = True
    custom_requirements: str = ""


class TemplateOut(BaseModel):
    code: str
    name: str
    category: str
    description: str | None
    attribute_schema: list[dict] | None

    model_config = {"from_attributes": True}
