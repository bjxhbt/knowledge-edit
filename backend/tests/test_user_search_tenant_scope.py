# backend/tests/test_user_search_tenant_scope.py
"""users/search 选人接口租户过滤测试（Fake 会话纯逻辑级，不连库）。

选人候选（协作人选择列表）始终限定本租户——super_admin 也不例外：
tenant_scope 对超管返回 None（跨租户全可见，供管理端用），选人场景
不允许跨租户候选（协作是租户内行为）。本测试验证编译后的 whereclause
在超管/普通用户两种身份下均含 tenant_id 等值条件。
"""

from __future__ import annotations

import asyncio
import os
import uuid
from types import SimpleNamespace

os.environ.setdefault("DEBUG", "false")

import app.main  # noqa: F401
from app.api.v1.documents import search_users


class _FakeResult:
    def scalars(self):
        return self

    def all(self):
        return []


class FakeSession:
    """捕获 execute 的 stmt，供断言编译后的 whereclause。"""

    def __init__(self):
        self.captured = []

    async def execute(self, stmt):
        self.captured.append(stmt)
        return _FakeResult()


def _user(role_code: str | None = None):
    role = SimpleNamespace(code=role_code) if role_code else None
    return SimpleNamespace(
        id=uuid.uuid4(),
        sso_subject=None,
        tenant_id=uuid.uuid4(),
        rbac_role=role,
    )


def _whereclause_text(user) -> str:
    session = FakeSession()
    asyncio.run(search_users("张", session, user))
    assert session.captured, "应执行一次查询"
    wc = str(session.captured[0].whereclause.compile(compile_kwargs={"literal_binds": True}))
    # literal_binds 把 UUID 编译为无连字符十六进制（PG 侧等价），断言同样归一
    return wc.replace("-", "")


def test_super_admin_search_restricted_to_own_tenant():
    """超管身份下选人也强制本租户（tenant_scope 豁免不适用于选人场景）。"""
    admin = _user(role_code="super_admin")
    wc = _whereclause_text(admin)
    assert f"users.tenant_id = '{admin.tenant_id.hex}'" in wc, "超管的选人候选必须限定本租户"


def test_normal_user_search_restricted_to_own_tenant():
    """普通用户选人限定本租户（原有 tenant_scope 行为不回归）。"""
    user = _user()
    wc = _whereclause_text(user)
    assert f"users.tenant_id = '{user.tenant_id.hex}'" in wc


def test_sso_user_gets_empty_list_without_query():
    """SSO/协同办公用户一律返回空（本地目录隔离），不发查询。"""
    sso_user = SimpleNamespace(
        id=uuid.uuid4(), sso_subject="cos:1", tenant_id=uuid.uuid4(), rbac_role=None
    )
    session = FakeSession()
    result = asyncio.run(search_users("", session, sso_user))
    assert result == []
    assert session.captured == [], "SSO 用户应短路返回，不查库"
