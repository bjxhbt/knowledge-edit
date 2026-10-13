from __future__ import annotations

import uuid
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import get_db, is_super_admin, require_permission
from app.core.permissions import (
    ALL_PERMISSIONS,
    ROLE_MANAGE,
    USER_MANAGE,
    enabled_permission_codes,
    enabled_permission_meta,
)
from app.core.rbac import assert_user_manage_invariant
from app.models.role import Role
from app.models.user import User

router = APIRouter()


class RoleCreate(BaseModel):
    name: str
    code: str
    description: str | None = None
    permissions: list[str] = []


class RoleUpdate(BaseModel):
    name: str | None = None
    description: str | None = None
    permissions: list[str] | None = None


class RoleOut(BaseModel):
    id: uuid.UUID
    name: str
    code: str
    description: str | None
    permissions: list[str]
    is_system: bool
    user_count: int = 0
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


async def _user_count(db: AsyncSession, role_id) -> int:
    return (
        await db.execute(select(func.count()).select_from(User).where(User.role_id == role_id))
    ).scalar() or 0


def _validate_permissions(perms: list[str]) -> None:
    invalid = [p for p in perms if p not in ALL_PERMISSIONS]
    if invalid:
        raise HTTPException(status_code=400, detail=f"未知权限点: {invalid}")


def _sanitize_permissions(perms: list[str]) -> list[str]:
    """按当前启用模块裁剪权限点：已停用模块的权限点随保存剔除（存量角色携带的旧权限自动收敛）。"""
    enabled = set(enabled_permission_codes())
    return [p for p in perms if p in enabled]


@router.get("/permissions")
async def list_permissions(_admin: User = Depends(require_permission(ROLE_MANAGE))):
    """权限点定义（供前端角色配置 UI 分组渲染）。仅返回当前部署启用模块的权限点。"""
    return enabled_permission_meta()


@router.get("", response_model=list[RoleOut])
async def list_roles(
    db: AsyncSession = Depends(get_db),
    _admin: User = Depends(require_permission(ROLE_MANAGE, USER_MANAGE)),
):
    # 放开给 user:manage：用户管理的角色分配/筛选下拉依赖角色列表。分配仍由 register/update_user
    # 守卫（非超管仅可授予普通用户）+ 前端 assignableRoles 过滤双重限制，看到不代表能授予。
    roles = (await db.execute(select(Role).order_by(Role.created_at))).scalars().all()
    counts_rows = (
        await db.execute(select(User.role_id, func.count(User.id)).group_by(User.role_id))
    ).all()
    counts = {rid: cnt for rid, cnt in counts_rows if rid is not None}
    out = []
    for r in roles:
        ro = RoleOut.model_validate(r)
        ro.user_count = counts.get(r.id, 0)
        out.append(ro)
    return out


@router.post("", response_model=RoleOut)
async def create_role(
    body: RoleCreate,
    db: AsyncSession = Depends(get_db),
    _admin: User = Depends(require_permission(ROLE_MANAGE)),
):
    existing = (
        await db.execute(select(Role).where(Role.code == body.code))
    ).scalar_one_or_none()
    if existing:
        raise HTTPException(status_code=400, detail="角色编码已存在")
    body.permissions = _sanitize_permissions(body.permissions)
    _validate_permissions(body.permissions)
    role = Role(
        name=body.name,
        code=body.code,
        description=body.description,
        permissions=body.permissions,
        is_system=False,
    )
    db.add(role)
    await db.commit()
    await db.refresh(role)
    ro = RoleOut.model_validate(role)
    ro.user_count = 0
    return ro


@router.patch("/{role_id}", response_model=RoleOut)
async def update_role(
    role_id: uuid.UUID,
    body: RoleUpdate,
    db: AsyncSession = Depends(get_db),
    _admin: User = Depends(require_permission(ROLE_MANAGE)),
):
    role = await db.get(Role, role_id)
    if not role:
        raise HTTPException(status_code=404, detail="角色不存在")
    # 系统角色保护：permissions 由启动 seed 固定，不可经 API 修改（防给内置 user 加 system:manage 群体提权）
    if body.permissions is not None:
        body.permissions = _sanitize_permissions(body.permissions)
        _validate_permissions(body.permissions)
        if role.is_system:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="系统内置角色权限不可修改")
        # 自定义角色权限不得超出调用者自身持有（防 role:manage 持有者自我扩权到超管级）
        if not is_super_admin(_admin):
            granted = set(body.permissions) - set(_admin.permissions or [])
            if granted:
                raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="不可授予自身未持有的权限")
        role.permissions = body.permissions
    if body.name is not None:
        role.name = body.name
    if body.description is not None:
        role.description = body.description
    # 防锁死：改 permissions 可能移除最后的用户管理权限持有者
    await assert_user_manage_invariant(db)
    await db.commit()
    await db.refresh(role)
    ro = RoleOut.model_validate(role)
    ro.user_count = await _user_count(db, role.id)
    return ro


@router.delete("/{role_id}")
async def delete_role(
    role_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    _admin: User = Depends(require_permission(ROLE_MANAGE)),
):
    role = await db.get(Role, role_id)
    if not role:
        raise HTTPException(status_code=404, detail="角色不存在")
    if role.is_system:
        raise HTTPException(status_code=400, detail="系统内置角色不可删除")
    ref_cnt = await _user_count(db, role_id)
    if ref_cnt:
        raise HTTPException(status_code=400, detail=f"角色已被 {ref_cnt} 个用户引用，不可删除")
    await db.delete(role)
    await assert_user_manage_invariant(db)
    await db.commit()
    return {"ok": True}
