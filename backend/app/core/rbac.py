from __future__ import annotations

import uuid

from fastapi import HTTPException, status
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.permissions import SUPER_ADMIN_CODE, SYSTEM_MANAGE, USER_MANAGE, USER_ROLE_CODE
from app.models.role import Role
from app.models.user import User


def legacy_role_to_code(legacy: str | None) -> str:
    """旧 role 字符串（admin/user）→ 角色 code（super_admin/user）。"""
    return SUPER_ADMIN_CODE if legacy == "admin" else USER_ROLE_CODE


async def resolve_role_id(db: AsyncSession, code: str) -> uuid.UUID | None:
    """按 Role.code 查 id（角色不存在返回 None）。"""
    result = await db.execute(select(Role.id).where(Role.code == code))
    return result.scalar_one_or_none()


async def assert_user_manage_invariant(db: AsyncSession) -> None:
    """防锁死不变式：commit 前、同一事务内校验——

    存在 ≥1 个 is_active=True 且其角色 permissions 含 user:manage 或 system:manage 的用户，
    否则 400。保证系统始终至少有一个能管理用户的人，避免删/禁用/降级唯一超管后无人可救。
    按权限点判定（不按 role.code），覆盖自定义角色持有 user:manage 的情况。
    须在所有改变"谁能管用户"的写入路径、commit 之前、所有行变更 stage 完之后调用一次。
    """
    result = await db.execute(
        select(func.count(func.distinct(User.id)))
        .join(Role, User.role_id == Role.id)
        .where(User.is_active.is_(True))
        .where(
            or_(
                Role.permissions.contains([USER_MANAGE]),
                Role.permissions.contains([SYSTEM_MANAGE]),
            )
        )
    )
    count = result.scalar() or 0
    if count < 1:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="操作失败：系统必须至少保留一个活跃的用户管理权限持有者",
        )
