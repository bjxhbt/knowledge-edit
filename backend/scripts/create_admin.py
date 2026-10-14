#!/usr/bin/env python3
"""创建首个管理员账号（社区版 / 本地部署开箱初始化）。

前置：应用已完整启动过至少一次（lifespan 自动建表并 seed super_admin 角色与默认租户）。

用法（backend 目录下）：
    uv run python scripts/create_admin.py
    uv run python scripts/create_admin.py --username admin --display-name 管理员

行为：幂等——同名用户已存在则跳过（不修改密码、不降级权限）；挂 super_admin 角色、
归属默认租户；must_change_password=True，首登强制改密。
"""

from __future__ import annotations

import argparse
import asyncio
import getpass
import sys
from pathlib import Path

# 脚本以文件方式运行时 backend 目录不在 sys.path，引导使其可 import app
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import select  # noqa: E402

from app.core.database import async_session  # noqa: E402
from app.core.deps import get_default_tenant_id  # noqa: E402
from app.core.permissions import SUPER_ADMIN_CODE  # noqa: E402
from app.core.security import hash_password  # noqa: E402
from app.models.role import Role  # noqa: E402
from app.models.user import User  # noqa: E402


def _register_all_models() -> None:
    """导入全部模型模块：User 的 relationship 用字符串反查目标类
    （Tenant/UserDepartment/Role…），注册表缺任何一个都会在首次查询时炸。
    逐模块遍历对后续新增模型免疫；被裁除模块的模型文件不存在，自然跳过。"""
    import importlib
    import pkgutil

    import app.models as models_pkg

    for mod in pkgutil.iter_modules(models_pkg.__path__):
        importlib.import_module(f"app.models.{mod.name}")


_register_all_models()


async def create_admin(username: str, password: str, display_name: str | None) -> int:
    async with async_session() as db:
        exists = await db.execute(select(User.id).where(User.username == username))
        if exists.scalar_one_or_none() is not None:
            print(f"用户 {username} 已存在，跳过（不修改密码）。")
            return 0

        role = (
            await db.execute(select(Role).where(Role.code == SUPER_ADMIN_CODE))
        ).scalar_one_or_none()
        if role is None:
            print("未找到 super_admin 角色：请先完整启动一次应用（自动建表与角色 seed）再执行本脚本。")
            return 1

        tenant_id = await get_default_tenant_id(db)
        user = User(
            username=username,
            password_hash=hash_password(password),
            display_name=display_name or username,
            role=SUPER_ADMIN_CODE,  # 旧角色列：迁移期与 roles.code 双写
            role_id=role.id,
            tenant_id=tenant_id,
            is_active=True,
            must_change_password=True,
        )
        db.add(user)
        await db.commit()
        print(f"管理员 {username} 创建成功（默认租户，super_admin，首登将要求修改密码）。")
        return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="创建首个管理员账号")
    parser.add_argument("--username", default="admin", help="管理员用户名（默认 admin）")
    parser.add_argument("--display-name", default=None, help="显示名称（默认同用户名）")
    args = parser.parse_args()

    password = getpass.getpass("设置管理员密码（至少 8 位，首登会要求修改）：")
    if len(password) < 8:
        print("密码长度不足 8 位。")
        return 1
    confirm = getpass.getpass("再输入一次确认：")
    if password != confirm:
        print("两次输入不一致。")
        return 1

    return asyncio.run(create_admin(args.username, password, args.display_name))


if __name__ == "__main__":
    raise SystemExit(main())
