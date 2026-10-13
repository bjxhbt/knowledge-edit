from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException

from app.core.deps import require_permission
from app.core.permissions import DOC_EDIT, GENERATION_USE
from app.services.generation_service import get_all_templates, get_template_by_code
from app.schemas.generation import TemplateOut

router = APIRouter(dependencies=[Depends(require_permission(DOC_EDIT, GENERATION_USE))])


@router.get("/", response_model=list[TemplateOut])
async def list_templates(category: str | None = None):
    return await get_all_templates(category)


@router.get("/{code}", response_model=TemplateOut)
async def get_template(code: str):
    tpl = await get_template_by_code(code)
    if not tpl:
        raise HTTPException(404, "模板不存在")
    return tpl
