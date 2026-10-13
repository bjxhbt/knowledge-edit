from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select

from app.core.deps import require_permission
from app.core.permissions import PROMPT_MANAGE
from app.core.database import async_session
from app.models.prompt_template import PromptTemplate
from app.models.user import User
from app.schemas.prompt_template import CategoryOut, PromptTemplateOut, PromptTemplateUpdate
from app.services.prompt_service import BUILTIN_SEEDS, CATEGORIES

router = APIRouter()


@router.get("/categories", response_model=list[CategoryOut])
async def list_categories(_admin: User = Depends(require_permission(PROMPT_MANAGE))):
    return [CategoryOut(code=k, label=v) for k, v in CATEGORIES.items()]


@router.get("", response_model=list[PromptTemplateOut])
async def list_templates(
    category: str | None = None,
    _admin: User = Depends(require_permission(PROMPT_MANAGE)),
):
    async with async_session() as session:
        stmt = select(PromptTemplate).order_by(PromptTemplate.sort_order)
        if category:
            stmt = stmt.where(PromptTemplate.category == category)
        result = await session.execute(stmt)
        return [PromptTemplateOut.model_validate(t) for t in result.scalars().all()]


@router.get("/{code}", response_model=PromptTemplateOut)
async def get_template(
    code: str,
    _admin: User = Depends(require_permission(PROMPT_MANAGE)),
):
    async with async_session() as session:
        result = await session.execute(
            select(PromptTemplate).where(PromptTemplate.code == code)
        )
        tpl = result.scalar_one_or_none()
        if not tpl:
            raise HTTPException(404, f"模板不存在: {code}")
        return PromptTemplateOut.model_validate(tpl)


@router.put("/{code}", response_model=PromptTemplateOut)
async def update_template(
    code: str,
    body: PromptTemplateUpdate,
    _admin: User = Depends(require_permission(PROMPT_MANAGE)),
):
    async with async_session() as session:
        result = await session.execute(
            select(PromptTemplate).where(PromptTemplate.code == code)
        )
        tpl = result.scalar_one_or_none()
        if not tpl:
            raise HTTPException(404, f"模板不存在: {code}")
        if body.name is not None:
            tpl.name = body.name
        if body.description is not None:
            tpl.description = body.description
        if body.content is not None:
            tpl.content = body.content
        if body.is_active is not None:
            tpl.is_active = body.is_active
        await session.commit()
        await session.refresh(tpl)
        return PromptTemplateOut.model_validate(tpl)


@router.post("/{code}/reset", response_model=PromptTemplateOut)
async def reset_template(
    code: str,
    _admin: User = Depends(require_permission(PROMPT_MANAGE)),
):
    seed = next((s for s in BUILTIN_SEEDS if s["code"] == code), None)
    if not seed:
        raise HTTPException(400, f"非内置模板，无法重置: {code}")

    async with async_session() as session:
        result = await session.execute(
            select(PromptTemplate).where(PromptTemplate.code == code)
        )
        tpl = result.scalar_one_or_none()
        if not tpl:
            raise HTTPException(404, f"模板不存在: {code}")
        tpl.content = seed["content"]
        tpl.name = seed["name"]
        tpl.description = seed.get("description", "")
        await session.commit()
        await session.refresh(tpl)
        return PromptTemplateOut.model_validate(tpl)
