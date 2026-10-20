import uuid
from typing import AsyncGenerator

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload

from app.core.database import async_session
from app.core.permissions import SUPER_ADMIN_CODE, SYSTEM_MANAGE
from app.core.security import decode_token
from app.models.sso_session import SsoSession
from app.models.user import User

bearer_scheme = HTTPBearer()


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    async with async_session() as session:
        yield session


async def get_current_user(
    request: Request,
    creds: HTTPAuthorizationCredentials = Depends(bearer_scheme),
    db: AsyncSession = Depends(get_db),
) -> User:
    try:
        payload = decode_token(creds.credentials)
        user_id = payload.get("sub")
    except Exception:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="无效的认证令牌")

    # SSO 登录签发的 token 带 jti：校验会话未被注销（单点登出生效点）
    jti = payload.get("jti")
    if jti:
        result = await db.execute(select(SsoSession).where(SsoSession.jti == jti))
        session = result.scalar_one_or_none()
        if not session or session.revoked:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED, detail="登录已失效，请重新登录"
            )

    # eager-load rbac_role + tenant：async 下禁止懒加载，否则访问 role.permissions / tenant 触发 MissingGreenlet
    result = await db.execute(
        select(User).options(joinedload(User.rbac_role), joinedload(User.tenant)).where(User.id == user_id)
    )
    user = result.scalar_one_or_none()
    if not user or not user.is_active:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="用户不存在或已禁用")
    # 首登强制改密服务端关卡：must_change_password=True 时，除改密(/auth/password)与刷新(/auth/me)外全部 403
    # （防 curl 拿 token 绕过前端守卫；/me 放行让 fetchUser 读到标记→守卫跳改密页）
    _path = request.url.path
    if getattr(user, "must_change_password", False) and not (
        _path.endswith("/auth/password") or _path.endswith("/auth/me")
    ):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="请先修改默认密码")
    return user


def require_permission(*codes: str):
    """权限点依赖工厂：当前用户角色 permissions 含任一 code 即放行（any-of 语义）。

    codes 为空时不校验（等价 get_current_user）。super_admin 因 permissions 含全部点而自然通过，
    无需独立"直通"分支（避免 is_system 被误用为特权标记导致全员越权）。
    """
    async def _dep(current_user: User = Depends(get_current_user)) -> User:
        if codes and not any(c in current_user.permissions for c in codes):
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="权限不足")
        return current_user

    return _dep


def enforce_trial_quota(kind: str):
    """体验版配额依赖工厂：trial 角色按类别限次（ai/doc/sheet），超限 403 引导企业版。

    非体验角色零开销直通。计数先原子自增再判上限——超限的尝试也计一次，
    体验场景下可接受；trial_usage 每账号一行，条件更新保证并发安全。
    limits 读 settings（TRIAL_QUOTA_AI/DOC/SHEET），演示部署可调。
    """
    from sqlalchemy import text

    from app.core.config import settings
    from app.core.permissions import TRIAL_ROLE_CODE

    col = {"ai": "ai_used", "doc": "doc_used", "sheet": "sheet_used"}[kind]
    limit = {"ai": settings.TRIAL_QUOTA_AI, "doc": settings.TRIAL_QUOTA_DOC, "sheet": settings.TRIAL_QUOTA_SHEET}[kind]
    # 按类别各自文案：AI/文档/表格独立计数，AI 用完时不该提文档表格（避免误导正常试用人）
    quota_messages = {
        "ai": "AI 问答/写作的体验额度已用完（每账号 10 次）。你仍可继续浏览会话记录、编辑文档与表格；额度明日不变，如需更多可联系我们了解企业版",
        "doc": "文档创建数已达体验上限（每账号 5 份）。你仍可继续使用 AI 问答与已有文档；如需更多可联系我们了解企业版",
        "sheet": "表格创建数已达体验上限（每账号 5 份）。你仍可继续使用 AI 问答与已有表格；如需更多可联系我们了解企业版",
    }
    quota_exceeded = quota_messages[kind]

    async def _dep(current_user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)) -> User:
        if current_user.role != TRIAL_ROLE_CODE:
            return current_user
        result = await db.execute(
            text(
                "INSERT INTO trial_usage (id, user_id, " + col + ", created_at, updated_at) "
                "VALUES (gen_random_uuid(), :uid, 1, now(), now()) "
                "ON CONFLICT (user_id) DO UPDATE SET " + col + " = trial_usage." + col + " + 1, updated_at = now() "
                "RETURNING " + col
            ),
            {"uid": current_user.id},
        )
        used = result.scalar_one()
        await db.commit()
        if used > limit:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=quota_exceeded)
        return current_user

    return _dep


# 迁移期别名：等价 require_permission('system:manage')。
# 约 40 处 require_admin 将逐步替换为精确权限点后移除——勿长期依赖其"全权"语义。
require_admin = require_permission(SYSTEM_MANAGE)


# ── 多租户隔离辅助 ────────────────────────────────────────────────
def is_super_admin(user: User) -> bool:
    """是否平台超管（跨租户全可见、可改任意租户）。按 role.code 判定，避免 is_system 被误用为特权标记。"""
    return bool(user.rbac_role and user.rbac_role.code == SUPER_ADMIN_CODE)


def get_current_tenant_id(user: User) -> uuid.UUID:
    """当前用户的租户 id（扁平归属，每用户必属一租户）。"""
    return user.tenant_id


def tenant_scope(model, user: User):
    """租户过滤条件：super_admin 返回 None（不过滤=跨租户全可见），否则 model.tenant_id == user.tenant_id。

    用法：cond = tenant_scope(Document, current_user)
          stmt = stmt.where(cond) if cond is not None else stmt
    业务模型须含 tenant_id 列（TenantMixin）。Tier2 子表（collaborators/chat_messages）经父表 join 过滤。
    写入路径：创建业务对象时 obj.tenant_id = current_user.tenant_id（super_admin 创建显式收 tenant_id 参数）。
    """
    if is_super_admin(user):
        return None
    return model.tenant_id == user.tenant_id


async def get_default_tenant_id(db: AsyncSession) -> uuid.UUID:
    """本部署默认租户 id（迁移每启动按 ENVIRONMENT 校正，恰 1 条）。新 SSO/COS 用户归属地。"""
    from app.models.tenant import Tenant

    result = await db.execute(select(Tenant.id).where(Tenant.is_default.is_(True)))
    tid = result.scalar_one_or_none()
    if tid is None:
        raise RuntimeError("无默认租户：租户迁移未 seed 默认租户（检查 main.py 租户迁移）")
    return tid
