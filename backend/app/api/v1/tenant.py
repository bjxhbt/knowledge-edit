"""租户管理（阶段E）：超管在此给租户指定品牌/主题/AI 配置。

策略：主题由超管指定绑定到租户，租户自身不可改（前端切换器仅超管可见，后端 TENANT_MANAGE 仅超管持有）。
"""
from __future__ import annotations

import uuid
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import get_db, is_super_admin, require_permission
from app.core.permissions import TENANT_MANAGE
from app.models.tenant import Tenant
from app.models.user import User

router = APIRouter()

# 主题合法取值（与前端 themes.ts THEME_PRESETS 对齐）
_VALID_THEMES = ('default', 'red', 'dark')


async def _require_super_admin(_admin: User = Depends(require_permission(TENANT_MANAGE))) -> User:
    """租户管理仅平台超管。TENANT_MANAGE 可被自定义角色持有，故叠加 is_super_admin 兜底防越权。"""
    if not is_super_admin(_admin):
        raise HTTPException(403, "仅平台超管可管理租户")
    return _admin


class TenantOut(BaseModel):
    id: uuid.UUID
    name: str
    code: str
    is_default: bool
    brand: dict | None = None
    theme_id: str | None = None
    ai_config: dict | None = None
    is_active: bool
    member_count: int = 0
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class TenantCreate(BaseModel):
    name: str
    code: str
    brand: dict | None = None
    theme_id: str | None = None
    is_active: bool = True


class TenantUpdate(BaseModel):
    name: str | None = None
    brand: dict | None = None
    theme_id: str | None = None
    ai_config: dict | None = None
    is_active: bool | None = None


def _to_out(t: Tenant, member_count: int = 0) -> TenantOut:
    return TenantOut(
        id=t.id,
        name=t.name,
        code=t.code,
        is_default=t.is_default,
        brand=t.brand,
        theme_id=t.theme_id,
        ai_config=t.ai_config,
        is_active=t.is_active,
        member_count=member_count,
        created_at=t.created_at,
        updated_at=t.updated_at,
    )


@router.get("", response_model=list[TenantOut])
async def list_tenants(
    db: AsyncSession = Depends(get_db),
    _admin: User = Depends(_require_super_admin),
):
    """列出全部租户（含成员数）。仅超管（TENANT_MANAGE）。"""
    rows = (
        await db.execute(
            select(Tenant, func.count(User.id).label("member_count"))
            .outerjoin(User, User.tenant_id == Tenant.id)
            .group_by(Tenant.id)
            .order_by(Tenant.is_default.desc(), Tenant.code)
        )
    ).all()
    return [_to_out(t, cnt or 0) for t, cnt in rows]


@router.post("", response_model=TenantOut, status_code=201)
async def create_tenant(
    body: TenantCreate,
    db: AsyncSession = Depends(get_db),
    _admin: User = Depends(_require_super_admin),
):
    exists = await db.execute(select(Tenant).where(Tenant.code == body.code))
    if exists.scalar_one_or_none():
        raise HTTPException(400, "租户编码已存在")
    if body.theme_id and body.theme_id not in _VALID_THEMES:
        raise HTTPException(400, "主题取值非法")
    t = Tenant(
        name=body.name,
        code=body.code,
        brand=body.brand,
        theme_id=body.theme_id or None,
        is_active=body.is_active,
    )
    db.add(t)
    await db.commit()
    await db.refresh(t)
    return _to_out(t, 0)


@router.patch("/{tenant_id}", response_model=TenantOut)
async def update_tenant(
    tenant_id: uuid.UUID,
    body: TenantUpdate,
    db: AsyncSession = Depends(get_db),
    _admin: User = Depends(_require_super_admin),
):
    """更新租户配置（品牌/主题/AI/启用）。主题绑定仅超管经此指定；code/is_default 不可改。"""
    t = await db.get(Tenant, tenant_id)
    if not t:
        raise HTTPException(404, "租户不存在")
    if body.name is not None:
        t.name = body.name
    if body.brand is not None:
        t.brand = body.brand
    if body.theme_id is not None:
        # 空串清除（回退默认蓝），非空设为指定主题；校验合法值
        if body.theme_id and body.theme_id not in _VALID_THEMES:
            raise HTTPException(400, "主题取值非法")
        t.theme_id = body.theme_id or None
    if body.ai_config is not None:
        t.ai_config = body.ai_config
    if body.is_active is not None:
        if body.is_active is False and t.is_default:
            raise HTTPException(400, "默认租户不可停用")
        t.is_active = body.is_active
    await db.commit()
    await db.refresh(t)
    cnt = (
        await db.execute(select(func.count()).select_from(User).where(User.tenant_id == t.id))
    ).scalar() or 0
    return _to_out(t, cnt)


@router.delete("/{tenant_id}")
async def delete_tenant(
    tenant_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    _admin: User = Depends(_require_super_admin),
):
    t = await db.get(Tenant, tenant_id)
    if not t:
        raise HTTPException(404, "租户不存在")
    if t.is_default:
        raise HTTPException(400, "默认租户不可删除")
    cnt = (
        await db.execute(select(func.count()).select_from(User).where(User.tenant_id == t.id))
    ).scalar() or 0
    if cnt > 0:
        raise HTTPException(400, f"租户下仍有 {cnt} 个用户，不可删除")
    await db.delete(t)
    await db.commit()
    return {"ok": True}


@router.get("/{tenant_id}/members")
async def list_tenant_members(
    tenant_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    _admin: User = Depends(_require_super_admin),
):
    users = (await db.execute(select(User).where(User.tenant_id == tenant_id))).scalars().all()
    return [
        {"id": u.id, "username": u.username, "display_name": u.display_name, "is_active": u.is_active}
        for u in users
    ]
