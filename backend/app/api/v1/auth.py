from __future__ import annotations

import hashlib
import json
import re
import uuid
from datetime import datetime, timedelta, timezone

import httpx
from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, Field, model_validator
from sqlalchemy import delete, func, or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload, selectinload

from app.core.config import settings
from app.core.deps import get_current_user, get_default_tenant_id, is_super_admin, require_permission, tenant_scope
from app.core.deps import get_db
from app.core.permissions import USER_MANAGE, USER_ROLE_CODE
from app.core.rbac import (
    assert_user_manage_invariant,
    legacy_role_to_code,
    resolve_role_id,
)
from app.core.security import create_access_token, decode_token, hash_password, verify_password
from app.models.chat import ChatMessage, ChatSession
from app.models.department import Department, UserDepartment
from app.models.document import Document
from app.models.document_collaborator import DocumentCollaborator
from app.models.format_template import FormatTemplate
from app.models.operation_record import OperationRecord
from app.models.sso_session import SsoSession
from app.models.user import User
from app.models.role import Role
from app.models.user_favorite import UserFavorite

router = APIRouter()


# ---- Schemas ----

class CaptchaRequest(BaseModel):
    captcha_id: str = Field(min_length=16, max_length=256)
    captcha_code: str = Field(min_length=4, max_length=4)


class LoginRequest(BaseModel):
    username: str
    password: str
    captcha_id: str | None = Field(None, min_length=16, max_length=256)
    captcha_code: str | None = Field(None, min_length=4, max_length=4)


class LoginResponse(BaseModel):
    access_token: str
    user: "UserOut"


class SsoLoginRequest(BaseModel):
    code: str
    redirect_uri: str


class CosLoginRequest(BaseModel):
    """新2（协同办公）伪单点：新2菜单访问时在 URL 带的 token + source，透传给 confirm。"""

    token: str
    source: str


class SsoDeptCache(BaseModel):
    """部门信息缓存（仅前端使用，不入库）。"""

    deptNo: str | None = None
    deptName: str | None = None
    deptParentNo: int | str | None = None
    deptParentName: str | None = None


class SsoLoginResponse(LoginResponse):
    """SSO 登录返回：在标准登录结构上加部门缓存，供前端缓存。"""

    dept: SsoDeptCache | None = None
    # 主平台门户根（SSO_AUTH_BASE）：前端退出时跳此根而非 /sso 授权页，避免静默重登
    home: str = ""


class SsoAuthUrlResponse(BaseModel):
    """主平台授权 URL（client_id 等配置只在后端，前端不存）。"""

    url: str



class RegisterRequest(BaseModel):
    username: str
    password: str
    display_name: str | None = None
    role: str = "user"  # 旧：admin/user（兼容）；role_id 优先
    role_id: uuid.UUID | None = None
    tenant_id: uuid.UUID | None = None  # 仅平台超管可指定新建用户所属租户；非超管传入会被忽略
    department_id: uuid.UUID | None = None  # 可选：新建后直接挂到该部门（须与用户同租户且启用）


class ChangePasswordRequest(BaseModel):
    old_password: str
    new_password: str


class UpdateUserRequest(BaseModel):
    display_name: str | None = None
    role: str | None = None
    is_active: bool | None = None
    role_id: uuid.UUID | None = None
    tenant_id: uuid.UUID | None = None  # 仅平台超管可改用户租户
    department_id: uuid.UUID | None = None  # 变更部门：传 id 换绑；传 null 清除（未传不处理）
    discoverable: bool | None = None  # 协作可发现性开关


def _user_source(sso_subject: str | None) -> str:
    """账号来源：local（本地）/ sso（主平台单点）/ cos（协同办公）。服务端派生，前端只展示。"""
    if sso_subject is None:
        return "local"
    if sso_subject.startswith("cos:"):
        return "cos"
    return "sso"


class UserOut(BaseModel):
    id: uuid.UUID
    username: str
    display_name: str | None
    role: str  # 旧列，前端过渡期兼容；鉴权以 role_id/permissions 为准
    role_id: uuid.UUID | None = None
    role_code: str | None = None
    role_name: str | None = None
    is_active: bool
    discoverable: bool = True  # 协作可发现性：关=不出现在协作者选人搜索
    sso_subject: str | None = None  # 登录来源标识（SSO/COS 用户无本地密码，禁用 reset-password）
    source: str = "local"
    permissions: list[str] = []  # 当前角色权限点（实时取自 role.permissions）
    created_at: datetime
    updated_at: datetime
    # 租户归属与外观绑定：品牌/主题由超管指定到租户，租户自身不可改
    tenant_id: uuid.UUID | None = None
    tenant_code: str | None = None
    tenant_brand: dict | None = None
    tenant_theme: str | None = None
    must_change_password: bool = False  # 本地账号首登/重置后强制改密；SSO/COS 恒 False
    # 当前部门（一人一部门，取 UserDepartment 首条关联；无关联则为 None）
    department_id: uuid.UUID | None = None
    # 部门全路径名（如「XX局-XX处-XX科」，列表展示用；由端点批量解析填充）
    department_path: str | None = None

    model_config = {"from_attributes": True}

    @model_validator(mode="before")
    @classmethod
    def _from_orm_user(cls, data):
        # 从 User ORM 提取 role 关系信息（要求 rbac_role 已 eager-load，否则触发 lazy raise）
        if hasattr(data, "rbac_role"):
            role = data.rbac_role
            # 已加载的部门关联（查询方 selectinload 后存在于 __dict__；未加载取 None，不触发懒加载）
            uds = data.__dict__.get("user_departments")
            return {
                "id": data.id,
                "username": data.username,
                "display_name": data.display_name,
                "role": data.role,
                "role_id": data.role_id,
                "role_code": role.code if role else None,
                "role_name": role.name if role else None,
                "is_active": data.is_active,
                # 列属性已随查询加载，取真实值（缺键会让 UserOut 默认 True 谎报开关状态）
                "discoverable": data.__dict__.get("discoverable", True),
                "sso_subject": data.sso_subject,
                "source": _user_source(data.sso_subject),
                "permissions": list((role.permissions or []) if role else []),
                "created_at": data.created_at,
                "updated_at": data.updated_at,
                "tenant_id": data.tenant_id,
                "tenant_code": data.tenant.code if data.tenant else None,
                "tenant_brand": data.tenant.brand if data.tenant else None,
                "tenant_theme": data.tenant.theme_id if data.tenant else None,
                "must_change_password": getattr(data, "must_change_password", False),
                # 一期一人一部门：取首条关联的部门 id（查询方需 selectinload user_departments）
                "department_id": uds[0].department_id if uds else None,
            }
        return data


@router.post("/login", response_model=LoginResponse)
async def login(body: LoginRequest, db: AsyncSession = Depends(get_db)):
    result = await db.execute(
        select(User).options(joinedload(User.rbac_role), joinedload(User.tenant), selectinload(User.user_departments)).where(User.username == body.username)
    )
    await _require_captcha(db, body.captcha_id, body.captcha_code)
    user = result.scalar_one_or_none()
    if not user or not verify_password(body.password, user.password_hash):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="用户名或密码错误")
    if not user.is_active:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="账号已被禁用")

    token = create_access_token(str(user.id))
    return LoginResponse(
        access_token=token,
        user=UserOut.model_validate(user),
    )


class TrialRegisterRequest(BaseModel):
    username: str = Field(min_length=3, max_length=30, pattern=r"^[A-Za-z0-9_.@\-]+$")
    password: str = Field(min_length=8, max_length=64)
    display_name: str | None = Field(None, max_length=50)
    captcha_id: str = Field(min_length=16, max_length=256)
    captcha_code: str = Field(min_length=4, max_length=4)


_CAPTCHA_CHARS = "23456789ABCDEFGHJKLMNPQRSTUVWXYZ"  # 去除易混字符 0O1I
_CAPTCHA_TTL_SECONDS = 300


def _captcha_sign(payload: str) -> str:
    """无状态验证码票据：payload HMAC 签名（密钥复用 JWT_SECRET），免建共享存储。"""
    import hashlib
    import hmac as _hmac

    return _hmac.new(settings.JWT_SECRET.encode(), payload.encode(), hashlib.sha256).hexdigest()


async def _verify_captcha(db: AsyncSession, captcha_id: str, captcha_code: str) -> None:
    """校验图形验证码并标记一次性消费；失败/过期/重放统一 400（不区分原因，避免探测）。"""
    import base64
    import hashlib
    import hmac as _hmac
    import json as _json

    from app.models.trial_usage import CaptchaUsed

    try:
        # 先按字符串切出 payload 与签名再分别 b64 解码——整票先解码会把 "." 当
        # 非 base64 字符丢弃，rsplit 永远切不开，真票据也必然校验失败
        payload_b64, _, sig = captcha_id.rpartition(".")
        if not payload_b64 or not sig:
            raise ValueError("malformed ticket")
        if not _hmac.compare_digest(_captcha_sign(payload_b64), sig):
            raise ValueError("bad signature")
        payload = _json.loads(base64.urlsafe_b64decode(payload_b64.encode()))
        if float(payload["exp"]) < datetime.now(timezone.utc).timestamp():
            raise ValueError("expired")
        if not _hmac.compare_digest(payload["hash"], hashlib.sha256(captcha_code.upper().encode()).hexdigest()):
            raise ValueError("wrong code")
    except Exception:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="验证码错误或已过期")

    db.add(CaptchaUsed(captcha_id=captcha_id))
    try:
        await db.flush()
        # 必须立即提交：登录接口成功路径不 commit（get_db 只在异常时 rollback），
        # 只 flush 的话事务随会话关闭被丢弃，同一票据可无限重放（一次性消费失效）
        await db.commit()
    except Exception:
        await db.rollback()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="验证码已被使用，请刷新后重试")


def _captcha_answer_hash(code: str) -> str:
    """答案哈希（sha256 即可：答案空间小，但票据 5 分钟过期 + 一次性语义足够）。"""
    import hashlib

    return hashlib.sha256(code.upper().encode()).hexdigest()


@router.get("/captcha")
async def get_captcha():
    """生成图形验证码（体验模式注册/登录用）：返回图片 base64 与一次性票据。"""
    import base64
    import io
    import random

    from PIL import Image, ImageDraw, ImageFont

    code = "".join(random.SystemRandom().choice(_CAPTCHA_CHARS) for _ in range(4))
    exp = datetime.now(timezone.utc).timestamp() + _CAPTCHA_TTL_SECONDS
    payload = base64.urlsafe_b64encode(
        json.dumps({"hash": _captcha_answer_hash(code), "exp": exp}).encode()
    ).decode()
    captcha_id = f"{payload}.{_captcha_sign(payload)}"

    img = Image.new("RGB", (132, 44), (245, 247, 250))
    draw = ImageDraw.Draw(img)
    for _ in range(4):
        x1, y1 = random.randint(0, 40), random.randint(0, 44)
        x2, y2 = random.randint(80, 132), random.randint(0, 44)
        draw.line((x1, y1, x2, y2), fill=(190, 200, 214), width=1)
    for _ in range(60):
        x, y = random.randint(0, 131), random.randint(0, 43)
        draw.point((x, y), fill=(150, 160, 175))
    try:
        font = ImageFont.load_default(28)
    except TypeError:
        font = ImageFont.load_default()
    for i, ch in enumerate(code):
        draw.text((16 + i * 26, 8), ch, fill=(30, 64, 120), font=font)

    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return {
        "captcha_id": captcha_id,
        "image_base64": "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode(),
        "ttl_seconds": _CAPTCHA_TTL_SECONDS,
    }


async def _require_captcha(db: AsyncSession, captcha_id: str | None, captcha_code: str | None) -> None:
    """TRIAL_MODE 下的验证码强制校验入口；非体验部署零影响。

    除字段非空外必须走 _verify_captcha 完整校验（签名/时效/答案/一次性消费）——
    曾漏接该校验导致验证码形同虚设（任意非空值即可过），登录爆破与批量注册失去人机门槛。
    """
    if not settings.TRIAL_MODE:
        return
    if not captcha_id or not captcha_code:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="请输入图形验证码")
    await _verify_captcha(db, captcha_id, captcha_code)


@router.get("/trial/stats")
async def trial_stats(
    _admin: User = Depends(require_permission(USER_MANAGE)),
    db: AsyncSession = Depends(get_db),
):
    """体验版运营统计（管理员）：注册量/新增/AI 与建稿用量/触顶数/最近注册流水。

    全部由既有表聚合（users / trial_usage / trial_registration_log），无新增存储。
    """
    from app.core.permissions import TRIAL_ROLE_CODE
    from app.models.trial_usage import RegistrationLog, TrialUsage

    today = datetime.now(timezone.utc).date()
    total_users = (await db.execute(
        select(func.count()).select_from(User).where(User.role == TRIAL_ROLE_CODE)
    )).scalar_one()
    new_today = (await db.execute(
        select(func.count()).select_from(User).where(
            User.role == TRIAL_ROLE_CODE,
            func.date(User.created_at) == today,
        )
    )).scalar_one()
    usage = (await db.execute(
        select(
            func.coalesce(func.sum(TrialUsage.ai_used), 0),
            func.coalesce(func.sum(TrialUsage.doc_used), 0),
            func.coalesce(func.sum(TrialUsage.sheet_used), 0),
            func.count().filter(TrialUsage.ai_used >= settings.TRIAL_QUOTA_AI),
        )
    )).one()
    recent = (await db.execute(
        select(RegistrationLog.ip, RegistrationLog.username, RegistrationLog.created_at)
        .order_by(RegistrationLog.created_at.desc())
        .limit(10)
    )).all()
    return {
        "total_users": total_users,
        "new_today": new_today,
        "ai_calls_total": int(usage[0]),
        "doc_created_total": int(usage[1]),
        "sheet_created_total": int(usage[2]),
        "ai_quota_exhausted_users": int(usage[3]),
        "recent_registrations": [
            {"ip": r[0], "username": r[1], "created_at": r[2].isoformat() if r[2] else None}
            for r in recent
        ],
    }


@router.get("/register/status")
async def register_status():
    """体验版注册开放状态（登录页据此显隐注册入口）。

    双闸：TRIAL_MODE（体验能力总开关）+ TRIAL_REGISTER_ENABLED（注册通道独立
    开关——切认证中心登录的部署关注册但保留配额/验证码/置灰锁）。
    """
    return {"enabled": bool(settings.TRIAL_MODE and settings.TRIAL_REGISTER_ENABLED)}


@router.get("/check-username")
async def check_username(username: str, db: AsyncSession = Depends(get_db)):
    """注册页用户名占用即时检测（公开接口，规则与注册一致；注册时服务端仍会最终校验）。"""
    name = username.strip()
    if not re.fullmatch(r"[A-Za-z0-9_.@-]{3,30}", name):
        return {"available": False, "reason": "3-30 位字母、数字或 _ . @ -"}
    exists = await db.execute(select(User.id).where(User.username == name))
    taken = exists.scalar_one_or_none() is not None
    return {"available": not taken, "reason": "该用户名已被占用" if taken else None}


@router.post("/trial-register", response_model=LoginResponse)
async def trial_register(body: TrialRegisterRequest, request: Request, db: AsyncSession = Depends(get_db)):
    """体验版账号自助注册（仅 TRIAL_MODE 演示部署开放）。

    注册即归默认租户 + 体验角色（仅使用类权限），并受配额限制（见 deps.enforce_trial_quota）；
    不涉及任何管理权限。总量受 TRIAL_MAX_USERS 兜底。
    """
    from app.core.permissions import TRIAL_ROLE_CODE
    from app.models.role import Role

    if not settings.TRIAL_MODE or not settings.TRIAL_REGISTER_ENABLED:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="未开放注册")
    if len(body.password) < 8:
        raise HTTPException(status_code=status.HTTP_422_UNAUTHORIZED, detail="密码长度至少 8 位")

    await _require_captcha(db, body.captcha_id, body.captcha_code)

    exists = await db.execute(select(User.id).where(User.username == body.username))
    if exists.scalar_one_or_none() is not None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="用户名已被占用，换一个试试")

    # 同 IP 每日注册限次（反爬/防批量注册；nginx 后取 X-Real-IP）。
    # 截断到 64：XFF 可被伪造塞超长串，插入日志表（String(64)）会炸
    client_ip = (
        request.headers.get("X-Real-IP")
        or (request.headers.get("X-Forwarded-For", "").split(",")[0].strip())
        or (request.client.host if request.client else "unknown")
    ).strip()[:64]
    from app.models.trial_usage import RegistrationLog

    # 同 IP 注册事务串行化：count 检查与日志落库之间有窗口，并行请求可集体通过
    # 限次检查（实测 6 并发过 5）。事务级 advisory lock 按锁住同 IP 的注册事务，
    # 后到者等前一个提交后计数即含新行；hashtext 碰撞只是无谓串行，无正确性影响。
    from sqlalchemy import text

    await db.execute(text("SELECT pg_advisory_xact_lock(hashtext(:ip))"), {"ip": client_ip})

    ip_count = await db.execute(
        select(func.count()).select_from(RegistrationLog).where(
            RegistrationLog.ip == client_ip,
            RegistrationLog.created_at >= datetime.now(timezone.utc) - timedelta(hours=24),
        )
    )
    if (ip_count.scalar_one() or 0) >= settings.TRIAL_REGISTER_PER_IP_DAILY:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="该网络今日注册次数已达上限，请明日再试或联系我们",
        )

    used = await db.execute(
        select(func.count()).select_from(User).where(User.role == TRIAL_ROLE_CODE)
    )
    if (used.scalar_one() or 0) >= settings.TRIAL_MAX_USERS:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="体验名额已满，欢迎联系我们了解企业版")

    role = (await db.execute(select(Role).where(Role.code == TRIAL_ROLE_CODE))).scalar_one_or_none()
    if role is None:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="体验环境初始化中，请稍后再试")

    tenant_id = await get_default_tenant_id(db)
    user = User(
        username=body.username,
        password_hash=hash_password(body.password),
        display_name=body.display_name or body.username,
        role=TRIAL_ROLE_CODE,  # 旧角色列：迁移期与 roles.code 双写
        role_id=role.id,
        tenant_id=tenant_id,
        is_active=True,
        discoverable=False,  # 体验账号默认不可被陌生人搜到（自服务开关可开）
    )
    db.add(user)
    # 用户与注册日志同一事务：flush 只为取 id，任一插入失败整体回滚，
    # 不留「账号已建却报失败」的僵尸号（曾因日志插入失败触发过）。
    # 并发同名注册由 users.username 唯一约束兜底，冲突转 409 而非 500。
    await db.flush()
    db.add(RegistrationLog(ip=client_ip, username=user.username))
    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="用户名已被占用，换一个试试")
    # 重建后的实例不带任何已加载关系：rbac_role 等在 UserOut 序列化时首次访问
    # 会触发 commit 后懒加载，async 会话直接 MissingGreenlet 500（曾致「注册
    # 成功却报失败」的僵尸号）——与 login 同口径显式 eager-load。
    user = (
        await db.execute(
            select(User)
            .options(joinedload(User.rbac_role), joinedload(User.tenant), selectinload(User.user_departments))
            .where(User.id == user.id)
        )
    ).scalar_one()

    token = create_access_token(str(user.id))
    return LoginResponse(access_token=token, user=UserOut.model_validate(user))


class EmbedExchangeRequest(BaseModel):
    login_ticket: str


@router.post("/embed-exchange", response_model=LoginResponse)
async def embed_exchange(body: EmbedExchangeRequest, db: AsyncSession = Depends(get_db)):
    """嵌入协同免登录：station-login 票据（collab-session 签发，60 秒）换标准登录 JWT。

    仅限影子用户（sso_subject 非空）。票据不做跨进程单次消费（依赖 60 秒短时效兜底，
    设计 §7 权衡），签名与时效由 decode_token 统一校验。
    """
    try:
        payload = decode_token(body.login_ticket)
    except Exception:  # noqa: BLE001  过期/签名不符统一口径
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="登录票据无效或已过期")
    if payload.get("scope") != "station-login":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="票据类型不正确")
    user = (
        await db.execute(
            select(User)
            .options(joinedload(User.rbac_role), joinedload(User.tenant), selectinload(User.user_departments))
            .where(User.id == uuid.UUID(str(payload.get("sub"))))
        )
    ).scalar_one_or_none()
    if user is None or not user.is_active:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="账号不可用")
    if user.sso_subject is None:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="票据类型不正确")
    return LoginResponse(
        access_token=create_access_token(str(user.id), jti=uuid.uuid4().hex),
        user=UserOut.model_validate(user),
    )


@router.post("/register", response_model=UserOut)
async def register(
    body: RegisterRequest,
    db: AsyncSession = Depends(get_db),
    _admin: User = Depends(require_permission(USER_MANAGE)),
):
    existing = await db.execute(select(User).where(User.username == body.username))
    if existing.scalar_one_or_none():
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="用户名已存在")

    # 角色授予范围：超管可建任意角色；非超管（租户管理员等）仅可创建普通用户角色，防越权提权
    if body.role_id is not None:
        role_obj = await db.get(Role, body.role_id)
        if not role_obj:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="角色不存在")
        if not is_super_admin(_admin) and role_obj.code != USER_ROLE_CODE:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="仅可创建普通用户角色")
        role_id = body.role_id
        # 旧 role 列同步写角色 code，保持与 role_id 一致（鉴权不受影响，全链路按 role_id/role_code 判定）
        legacy_role = role_obj.code
    elif not is_super_admin(_admin):
        # 非超管未指定角色：强制普通用户
        role_id = await resolve_role_id(db, USER_ROLE_CODE)
        legacy_role = "user"
    else:
        role_id = await resolve_role_id(db, legacy_role_to_code(body.role))
        legacy_role = body.role
    # 租户归属：超管可指定（未指定落默认租户）；非超管强制本租户，忽略前端传入
    if not is_super_admin(_admin):
        tenant_id = _admin.tenant_id or await get_default_tenant_id(db)
    elif body.tenant_id is not None:
        tenant_id = body.tenant_id
    else:
        tenant_id = await get_default_tenant_id(db)
    # 可选：先校验部门（须与用户同租户且启用），再创建用户与关联
    dept = None
    if body.department_id is not None:
        dept = (
            await db.execute(
                select(Department).where(
                    Department.id == body.department_id,
                    Department.tenant_id == tenant_id,
                    Department.is_active == True,  # noqa: E712
                )
            )
        ).scalar_one_or_none()
        if not dept:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="部门不存在、已停用或不属于所选租户",
            )
    user = User(
        username=body.username,
        password_hash=hash_password(body.password),
        display_name=body.display_name,
        role=legacy_role,
        role_id=role_id,
        tenant_id=tenant_id,
        must_change_password=True,  # 管理员建号，用户首登强制改密
    )
    db.add(user)
    # 先 flush 让 user.id 生成（UUID 在 flush 时落值），否则关联表 user_id 为 NULL 违反非空约束
    await db.flush()
    if dept is not None:
        db.add(UserDepartment(user_id=user.id, department_id=dept.id, tenant_id=tenant_id))
    await db.commit()
    await db.refresh(user, ["rbac_role", "tenant", "user_departments"])
    return user


class DiscoverabilityRequest(BaseModel):
    enabled: bool


@router.patch("/me/discoverability")
async def set_my_discoverability(
    body: DiscoverabilityRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """自服务协作可发现性开关：关=不出现在协作者选人搜索（默认开，体验账号默认关）。"""
    current_user.discoverable = body.enabled
    await db.commit()
    return {"ok": True, "discoverable": body.enabled}


@router.get("/me", response_model=UserOut)
async def get_me(current_user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    # 补载部门关联（get_current_user 未加载；UserOut 序列化需要，async 下禁止懒加载）
    await db.refresh(current_user, ["user_departments"])
    return current_user


@router.get("/watermark")
async def get_watermark(
    request: Request,
    current_user: User = Depends(get_current_user),
):
    """水印文字（预览用）：后端统一生成 姓名+时间+IP，前端只渲染。"""
    from app.core.watermark import build_watermark_text, get_client_ip

    return {
        "text": build_watermark_text(current_user, request),
        "name": current_user.display_name or current_user.username,
        "time": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "ip": get_client_ip(request),
    }


@router.put("/password")
async def change_password(
    body: ChangePasswordRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    # SSO 用户无本地密码，禁止修改
    if current_user.sso_subject is not None:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="SSO 用户不支持修改密码")
    if len(body.new_password) < 6:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="新密码至少6个字符")
    if not verify_password(body.old_password, current_user.password_hash):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="原密码错误")
    current_user.password_hash = hash_password(body.new_password)
    current_user.must_change_password = False  # 改密成功，清除首登强制标记
    await db.commit()
    return {"ok": True}


class UserListResponse(BaseModel):
    items: list[UserOut]
    total: int
    page: int
    page_size: int


@router.get("/users", response_model=UserListResponse)
async def list_users(
    search: str | None = None,
    role_id: uuid.UUID | None = None,
    is_active: bool | None = None,
    source: str | None = None,
    tenant_id: uuid.UUID | None = None,
    department_id: uuid.UUID | None = None,  # 按部门筛选：含该部门及其子部门下的用户
    page: int = 1,
    page_size: int = 20,
    db: AsyncSession = Depends(get_db),
    _admin: User = Depends(require_permission(USER_MANAGE)),
):
    stmt = select(User).options(selectinload(User.rbac_role), selectinload(User.tenant), selectinload(User.user_departments))
    count_stmt = select(func.count()).select_from(User)
    # 租户隔离：super_admin 看全部，租户管理员仅本租户（tenant_scope 返回 None 则不过滤）
    _tcond = tenant_scope(User, _admin)
    if _tcond is not None:
        stmt = stmt.where(_tcond)
        count_stmt = count_stmt.where(_tcond)
    # super_admin 按租户筛选（非超管被 _tcond 锁本租户/默认租户，此参数对其无效）
    if tenant_id is not None and is_super_admin(_admin):
        stmt = stmt.where(User.tenant_id == tenant_id)
        count_stmt = count_stmt.where(User.tenant_id == tenant_id)
    # 按部门筛选（含子部门）：先解析目标部门 path，再匹配关联部门的前缀
    if department_id is not None:
        anchor = (
            await db.execute(select(Department).where(Department.id == department_id))
        ).scalar_one_or_none()
        if anchor is None:
            return UserListResponse(items=[], total=0, page=page, page_size=page_size)
        like = anchor.path + "%"
        _dcond = (
            select(UserDepartment.user_id)
            .where(UserDepartment.department_id.in_(
                select(Department.id).where(Department.path.like(like))
            ))
        )
        stmt = stmt.where(User.id.in_(_dcond))
        count_stmt = count_stmt.where(User.id.in_(_dcond))
    if search:
        like = f"%{search}%"
        cond = or_(User.username.ilike(like), User.display_name.ilike(like))
        stmt = stmt.where(cond)
        count_stmt = count_stmt.where(cond)
    if role_id is not None:
        stmt = stmt.where(User.role_id == role_id)
        count_stmt = count_stmt.where(User.role_id == role_id)
    if is_active is not None:
        stmt = stmt.where(User.is_active == is_active)
        count_stmt = count_stmt.where(User.is_active == is_active)
    if source == "local":
        stmt = stmt.where(User.sso_subject.is_(None))
        count_stmt = count_stmt.where(User.sso_subject.is_(None))
    elif source == "sso":
        stmt = stmt.where(User.sso_subject.is_not(None), ~User.sso_subject.like("cos:%"))
        count_stmt = count_stmt.where(User.sso_subject.is_not(None), ~User.sso_subject.like("cos:%"))
    elif source == "cos":
        stmt = stmt.where(User.sso_subject.like("cos:%"))
        count_stmt = count_stmt.where(User.sso_subject.like("cos:%"))
    total = (await db.execute(count_stmt)).scalar() or 0
    page = max(1, page)
    page_size = max(1, min(100, page_size))
    stmt = stmt.order_by(User.created_at).offset((page - 1) * page_size).limit(page_size)
    users = (await db.execute(stmt)).scalars().all()
    # 批量解析部门全路径名（xx-xx-xx）：path 段即祖先 id，拆段后一次反查名称，避免逐用户/逐层查询
    dept_ids = {
        u.__dict__["user_departments"][0].department_id
        for u in users
        if u.__dict__.get("user_departments")
    }
    dept_path_map: dict[uuid.UUID, str] = {}
    if dept_ids:
        anchor_depts = (
            await db.execute(select(Department).where(Department.id.in_(dept_ids)))
        ).scalars().all()
        # 收集所有 path 段 id（含祖先），一次取齐名称映射
        seg_ids: set[uuid.UUID] = set()
        for d in anchor_depts:
            seg_ids.update(uuid.UUID(s) for s in d.path.strip("/").split("/") if s)
        id_to_name = dict(
            (await db.execute(select(Department.id, Department.name).where(Department.id.in_(seg_ids)))).all()
        )
        for d in anchor_depts:
            segs = [s for s in d.path.strip("/").split("/") if s]
            names = [id_to_name.get(uuid.UUID(s), "") for s in segs]
            dept_path_map[d.id] = "-".join(n for n in names if n)
    items = [UserOut.model_validate(u) for u in users]
    # 把解析好的路径回填到响应对象（无部门的用户不填）
    for item, u in zip(items, users):
        uds = u.__dict__.get("user_departments")
        if uds:
            item.department_path = dept_path_map.get(uds[0].department_id)
    return UserListResponse(
        items=items,
        total=total,
        page=page,
        page_size=page_size,
    )


async def _get_manageable_user_or_404(db: AsyncSession, user_id: uuid.UUID, _admin: User) -> User:
    """取用户或 404，含租户隔离 + 垂直保护：非超管仅可操作本租户用户、且不可操作平台超管账号。"""
    stmt = select(User).options(joinedload(User.rbac_role), selectinload(User.user_departments)).where(User.id == user_id)
    cond = tenant_scope(User, _admin)
    if cond is not None:
        stmt = stmt.where(cond)
    user = (await db.execute(stmt)).scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="用户不存在")
    # 垂直保护：平台超管账号仅平台超管可操作（防 tenant_admin 重置/降级/删除同租户超管→接管）
    if is_super_admin(user) and not is_super_admin(_admin):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="不可操作平台超管账号")
    return user


@router.patch("/users/{user_id}", response_model=UserOut)
async def update_user(
    user_id: uuid.UUID,
    body: UpdateUserRequest,
    db: AsyncSession = Depends(get_db),
    _admin: User = Depends(require_permission(USER_MANAGE)),
):
    user = await _get_manageable_user_or_404(db, user_id, _admin)
    # self 保护：不可改自己的角色/启用状态，防自降级、自禁用导致锁出
    if user_id == _admin.id:
        if body.role_id is not None or body.role is not None:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="不可修改自己的角色")
        if body.is_active is not None:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="不可修改自己的启用状态")
    if body.display_name is not None:
        user.display_name = body.display_name
    if body.discoverable is not None:
        user.discoverable = body.discoverable
    # 角色授予范围：超管可授予任何角色；非超管（租户管理员）仅可授予普通用户，防提权
    if body.role_id is not None:
        role_obj = await db.get(Role, body.role_id)
        if not role_obj:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="角色不存在")
        if not is_super_admin(_admin) and role_obj.code != USER_ROLE_CODE:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="仅可授予普通用户角色")
        user.role_id = body.role_id
        # 旧 role 列同步为角色 code，保持两列数据一致（兼容值 admin/user 之外
        # 的 code 如 tenant_admin 也原样写入，鉴权不受影响——全链路按 role_id/role_code 判定）
        user.role = role_obj.code
    elif body.role is not None:
        if not is_super_admin(_admin):
            user.role = "user"
            user.role_id = await resolve_role_id(db, USER_ROLE_CODE)
        else:
            user.role = body.role
            user.role_id = await resolve_role_id(db, legacy_role_to_code(body.role))
    # 改租户：仅平台超管可改用户租户归属（历史文档留原租户，不回写）
    if body.tenant_id is not None:
        if not is_super_admin(_admin):
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="仅平台超管可修改用户租户")
        # 跨租户改租户且未同时指定新部门：旧部门挂原租户，关联随之失效，须清除
        # （同请求传了 department_id 时由下方换绑逻辑接管，此处跳过避免二次删除）
        if body.tenant_id != user.tenant_id and "department_id" not in body.model_fields_set:
            await db.execute(
                delete(UserDepartment).where(UserDepartment.user_id == user.id)
            )
        user.tenant_id = body.tenant_id
    # 变更部门（一人一部门）：以 model_fields_set 区分「未传」与「传 null 清除」
    if "department_id" in body.model_fields_set:
        if body.department_id is None:
            # 清除部门关联
            await db.execute(
                delete(UserDepartment).where(UserDepartment.user_id == user.id)
            )
        else:
            # 校验目标部门：存在、启用、与用户归属租户一致（租户同请求变更时以新租户为准）
            target_tenant = body.tenant_id if body.tenant_id is not None else user.tenant_id
            dept = (
                await db.execute(
                    select(Department).where(
                        Department.id == body.department_id,
                        Department.tenant_id == target_tenant,
                        Department.is_active == True,  # noqa: E712
                    )
                )
            ).scalar_one_or_none()
            if not dept:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="部门不存在、已停用或不属于该用户租户",
                )
            # 换绑：删旧关联（若有）再插新（同租户/跨租户换部门均适用）
            await db.execute(
                delete(UserDepartment).where(UserDepartment.user_id == user.id)
            )
            db.add(
                UserDepartment(
                    user_id=user.id, department_id=dept.id, tenant_id=target_tenant
                )
            )
    if body.is_active is not None:
        user.is_active = body.is_active
    # 防锁死：禁用/降级可能移除最后的用户管理权限持有者，commit 前校验不变式
    await assert_user_manage_invariant(db)
    await db.commit()
    # 补 updated_at：onupdate 由数据库生成，commit 后该列被标记为待回查，
    # 不显式刷新的话响应序列化读它会触发隐式同步加载，异步引擎下抛 MissingGreenlet
    await db.refresh(user, ["rbac_role", "tenant", "user_departments", "updated_at"])
    return user


async def _cascade_delete_user(db: AsyncSession, user_id: uuid.UUID) -> None:
    """级联清理用户关联数据（users.id 被多表 FK 引用，多数未声明 ondelete，默认 RESTRICT）。

    create_all 不会回填既有表约束，故应用层按依赖顺序删除关联数据后再删用户。
    delete_user 与批量删除共用。
    """
    await db.execute(
        delete(ChatMessage).where(
            ChatMessage.session_id.in_(
                select(ChatSession.id).where(ChatSession.user_id == user_id)
            )
        )
    )
    await db.execute(delete(ChatSession).where(ChatSession.user_id == user_id))
    await db.execute(delete(Document).where(Document.user_id == user_id))
    await db.execute(
        delete(DocumentCollaborator).where(DocumentCollaborator.added_by == user_id)
    )
    await db.execute(delete(UserFavorite).where(UserFavorite.user_id == user_id))
    await db.execute(delete(OperationRecord).where(OperationRecord.user_id == user_id))
    await db.execute(delete(FormatTemplate).where(FormatTemplate.created_by == user_id))
    await db.execute(delete(SsoSession).where(SsoSession.user_id == user_id))
    # 部门关联随用户删除（一人一部门，单条关联）
    await db.execute(delete(UserDepartment).where(UserDepartment.user_id == user_id))


@router.delete("/users/{user_id}")
async def delete_user(
    user_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    _admin: User = Depends(require_permission(USER_MANAGE)),
):
    user = await _get_manageable_user_or_404(db, user_id, _admin)
    if user_id == _admin.id:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="不可删除自己")
    await _cascade_delete_user(db, user_id)
    await db.delete(user)
    # 防锁死：删除后仍须有活跃的用户管理权限持有者（按 role_id→permissions 判定，非旧 role 列）
    await assert_user_manage_invariant(db)
    await db.commit()
    return {"ok": True}


class ResetPasswordRequest(BaseModel):
    new_password: str


@router.post("/users/{user_id}/reset-password")
async def reset_password(
    user_id: uuid.UUID,
    body: ResetPasswordRequest,
    db: AsyncSession = Depends(get_db),
    _admin: User = Depends(require_permission(USER_MANAGE)),
):
    user = await _get_manageable_user_or_404(db, user_id, _admin)
    if user_id == _admin.id:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="修改自己的密码请使用修改密码功能")
    # SSO/COS 用户无本地密码：重置会开平台无法吊销的本地登录后门，禁止
    if user.sso_subject is not None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="SSO/协同办公用户不支持重置本地密码",
        )
    if len(body.new_password) < 6:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="密码至少6个字符")
    user.password_hash = hash_password(body.new_password)
    user.must_change_password = True  # 管理员重置后，用户下次登录强制改密
    await db.commit()
    return {"ok": True}


class BatchUsersRequest(BaseModel):
    ids: list[uuid.UUID]
    action: str  # enable | disable | delete


@router.post("/users/batch")
async def batch_users(
    body: BatchUsersRequest,
    db: AsyncSession = Depends(get_db),
    _admin: User = Depends(require_permission(USER_MANAGE)),
):
    if body.action not in ("enable", "disable", "delete"):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="未知批量操作")
    # self 保护：批量禁用/删除不可包含自己
    if body.action in ("disable", "delete") and _admin.id in body.ids:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="批量操作不可包含自己")
    _stmt = select(User).options(selectinload(User.rbac_role), selectinload(User.tenant)).where(User.id.in_(body.ids))
    _bcond = tenant_scope(User, _admin)
    if _bcond is not None:
        _stmt = _stmt.where(_bcond)
    users = (await db.execute(_stmt)).scalars().all()
    # 垂直保护：批量操作不可含平台超管账号（除非操作者本身是超管）
    if not is_super_admin(_admin) and any(is_super_admin(u) for u in users):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="不可批量操作平台超管账号")
    affected = 0
    for u in users:
        if body.action == "enable":
            u.is_active = True
        elif body.action == "disable":
            u.is_active = False
        else:  # delete
            await _cascade_delete_user(db, u.id)
            await db.delete(u)
        affected += 1
    # 防锁死：批后统一校验（先全部 stage 再校验最终态，逐条挡不住一次批量放倒最后 N 个超管）
    await assert_user_manage_invariant(db)
    await db.commit()
    return {"ok": True, "affected": affected}


# ─── 单点登录（SSO）─────────────────────────────────────────────────


async def _request_json(client: httpx.AsyncClient, method: str, url: str, **kwargs) -> tuple[int, dict]:
    """统一发请求并解析 JSON：网络异常 / 非 JSON 响应都转成清晰错误，避免 500。

    返回 (HTTP 状态码, 解析后的 JSON)，供调用方打印诊断。
    每次调用打印完整 URL（[ext] 前缀），让外部系统调用有迹可循。
    """
    print(f"[ext] → {method} {url}")
    try:
        resp = await client.request(method, url, **kwargs)
    except httpx.HTTPError as e:
        print(f"[ext] ✗ {method} {url} 网络异常: {e}")
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY, detail=f"SSO 接口请求失败: {e}"
        )
    print(f"[ext] ← {resp.status_code} {method} {url}")
    try:
        payload = resp.json()
    except Exception:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"SSO 接口返回非 JSON（{resp.status_code}）: {resp.text[:200]}",
        )
    return resp.status_code, payload


async def _exchange_code_for_token(code: str, redirect_uri: str) -> str:
    """用授权码换主平台 access token。参数名按平台实际要求：client_id（有下划线）。"""
    async with httpx.AsyncClient(timeout=30) as client:
        status_code, payload = await _request_json(
            client,
            "POST",
            f"{settings.SSO_API_BASE}/workPortal/system/oauth2/token",
            data={
                "grant_type": "authorization_code",
                "client_id": settings.SSO_CLIENT_ID,
                "client_secret": settings.SSO_CLIENT_SECRET,
                "code": code,
                "redirect_uri": redirect_uri,
                "state": "AIGA",
            },
        )
    access_token = payload.get("access_token") or (payload.get("data") or {}).get("access_token")
    if not access_token:
        # 失败时打印平台完整返回（错误响应无 token，可安全打印），便于联调定位
        print("[sso] token 拒绝 =>", status_code, json.dumps(payload, ensure_ascii=False))
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=f"SSO 换 token 失败（{status_code}）: {payload}",
        )
    return access_token


async def _fetch_sso_userinfo(access_token: str) -> dict:
    """用 access token 拉主平台用户信息。"""
    async with httpx.AsyncClient(timeout=30) as client:
        status_code, payload = await _request_json(
            client,
            "GET",
            f"{settings.SSO_API_BASE}/workPortal/system/oauth2/user/info",
            params={
                "client_id": settings.SSO_CLIENT_ID,
                "client_secret": settings.SSO_CLIENT_SECRET,
                "token": access_token,
            },
        )
    # 平台业务失败时（token 失效/无权限等）通常 code 非 0/200，msg 给原因，data 可能是
    # 一句报错描述而非用户信息。此时不能再去取 userNo，否则误判成「userNo 缺失」。
    code = payload.get("code")
    if code is not None and code not in (0, 200):
        msg = payload.get("msg") or payload.get("message") or payload.get("data")
        print("[sso] user/info 平台报错 =>", status_code, json.dumps(payload, ensure_ascii=False))
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=f"SSO 拉用户信息失败：{msg}",
        )
    # 成功：RuoYi 通常包在 data 里；若顶层就是用户信息则直接用
    info = payload.get("data") if isinstance(payload.get("data"), dict) else payload
    if not isinstance(info, dict):
        print("[sso] user/info 拒绝 =>", status_code, json.dumps(payload, ensure_ascii=False))
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=f"SSO 拉用户信息失败（{status_code}）: {payload}",
        )
    return info


def _sso_subject(info: dict) -> str:
    """SSO 稳定用户标识（连接键）：userNo。"""
    v = info.get("userNo")
    if not v:
        # 走到这里说明返回结构异常：先看是否其实是平台报错（带了 msg/message），
        # 避免把「平台在 data 里返回的报错信息」误判成「缺少 userNo 字段」。
        print("[sso] userNo 缺失，实际返回 =>", json.dumps(info, ensure_ascii=False), flush=True)
        err = info.get("msg") or info.get("message")
        if err:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail=f"SSO 平台返回错误：{err}",
            )
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"SSO 用户信息缺少 userNo（实际字段：{list(info.keys())}）",
        )
    return str(v)


def _sso_login_name(info: dict) -> str | None:
    """登录用户名（本地 User.username）：login 字段。"""
    v = info.get("login")
    return str(v) if v else None


def _sso_display_name(info: dict) -> str | None:
    """显示名（本地 User.display_name）：平台的 username 字段。"""
    v = info.get("username")
    return str(v) if v else None


def _sso_role(info: dict) -> str:
    """从 roles 推导角色：AIGA-ADMIN→admin、AIGA-USER→user，两者都没有则拒绝登录。"""
    role_nos = {r.get("roleNo") for r in info.get("roles") or [] if isinstance(r, dict)}
    if "AIGA-ADMIN" in role_nos:
        return "admin"
    if "AIGA-USER" in role_nos:
        return "user"
    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail="未分配系统角色（AIGA-ADMIN/AIGA-USER），无权访问",
    )


def _sso_dept_cache(info: dict) -> dict:
    """提取部门缓存（仅前端使用，不入库）。"""
    dept = info.get("dept") or {}
    return {
        "deptNo": dept.get("deptNo"),
        "deptName": dept.get("name"),
        "deptParentNo": info.get("deptParentNo"),
        "deptParentName": info.get("deptParentName"),
    }


@router.get("/sso/auth-url", response_model=SsoAuthUrlResponse)
async def sso_auth_url(redirect_uri: str):
    """返回主平台授权 URL。SSO 端点/client_id 配置只在后端（环境隔离），前端不存。

    redirect_uri 由前端按当前 origin 传入；参数顺序固定：redirect_uri, client_id, response_type, state。
    实际跳转白名单由 SSO 平台侧校验，后端仅校验 scheme 防 javascript:/data: 等注入。
    """
    from urllib.parse import quote, urlparse

    if urlparse(redirect_uri).scheme.lower() not in ("http", "https"):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="redirect_uri 必须为 http/https")
    query = (
        "redirect_uri=" + quote(redirect_uri, safe="")
        + "&client_id=" + quote(settings.SSO_CLIENT_ID, safe="")
        + "&response_type=code&state=AIGA"
    )
    return SsoAuthUrlResponse(url=f"{settings.SSO_AUTH_BASE}/sso?{query}")


@router.post("/sso", response_model=SsoLoginResponse)
async def sso_login(body: SsoLoginRequest, db: AsyncSession = Depends(get_db)):
    """SSO 登录：授权码 → 换 token → 拉用户信息 → 本地 upsert + 签发带 jti 的 JWT。"""
    # 1. 换 token
    sso_access_token = await _exchange_code_for_token(body.code, body.redirect_uri)
    # 2. 拉用户信息
    info = await _fetch_sso_userinfo(sso_access_token)
    # 3. 打印原始结构，便于联调（从控制台复制真实结构做组织机构规范化建模）
    print("[sso] user.info =>", json.dumps(info, ensure_ascii=False))
    # 4. 本地 upsert 用户（按 sso_subject=userNo 连接，绝不命中本地账号）+ 每次登录刷新
    subject = _sso_subject(info)  # userNo，稳定标识
    login_name = _sso_login_name(info)  # 平台 login → 本地 username
    display_name = _sso_display_name(info)  # 平台 username → 本地 display_name
    role = _sso_role(info)  # AIGA-ADMIN→admin、AIGA-USER→user，两者都无则拒绝登录
    dept_cache = _sso_dept_cache(info)  # 部门缓存（仅前端，不入库）
    result = await db.execute(select(User).where(User.sso_subject == subject))
    user = result.scalar_one_or_none()
    if user is None:
        # 新建：username 优先用 login，缺失或冲突则 sso_{userNo} 兜底
        username = login_name or f"sso_{subject}"
        existing = await db.execute(select(User).where(User.username == username))
        if existing.scalar_one_or_none():
            username = f"sso_{subject}"
        user = User(
            username=username,
            password_hash=hash_password(uuid.uuid4().hex),  # SSO 用户无密码，随机占位
            display_name=display_name,
            role=role,
            role_id=await resolve_role_id(db, legacy_role_to_code(role)),
            sso_subject=subject,
            sso_profile=info,
            tenant_id=await get_default_tenant_id(db),  # SSO 无稳定租户信号，落默认租户
        )
        db.add(user)
        await db.flush()
    else:
        # 每次登录刷新：login 用户名（变更且不冲突时）、显示名、角色、全量档案
        if login_name and user.username != login_name:
            clash = await db.execute(
                select(User).where(User.username == login_name, User.id != user.id)
            )
            if not clash.scalar_one_or_none():
                user.username = login_name
        user.display_name = display_name
        user.role = role
        user.sso_profile = info
        # RBAC：平台角色变更同步 role_id（admin→super_admin，user→user），避免升降权漂移
        new_role_id = await resolve_role_id(db, legacy_role_to_code(role))
        if new_role_id is not None:
            user.role_id = new_role_id
    # 5. 签发带 jti 的本系统 JWT
    jti = uuid.uuid4().hex
    token = create_access_token(str(user.id), jti=jti)
    # 6. 写会话（jti ↔ sso access token 哈希）
    token_hash = hashlib.sha256(sso_access_token.encode()).hexdigest()
    db.add(
        SsoSession(
            jti=jti,
            sso_access_token_hash=token_hash,
            user_id=user.id,
            revoked=False,
            expires_at=datetime.now(timezone.utc) + timedelta(hours=24),
            tenant_id=user.tenant_id,
        )
    )
    await db.commit()
    # 补 updated_at：本流程更新过用户资料（display_name 等），同上避免序列化时隐式加载
    await db.refresh(user, ["rbac_role", "tenant", "updated_at"])
    # 7. 返回：标准登录结构 + 部门缓存（供前端缓存，不入库）+ 门户根（退出跳转用）
    return SsoLoginResponse(
        access_token=token,
        user=UserOut.model_validate(user),
        dept=SsoDeptCache(**dept_cache),
        home=settings.SSO_AUTH_BASE,
    )


@router.post("/sso/logout")
async def sso_logout(request: Request, db: AsyncSession = Depends(get_db)):
    """主平台登出回调：按 accessToken 注销对应会话。公开接口，无本系统鉴权。

    兼容 Java `synLogout(String accessToken)` 的 query/form 两种传参方式。
    """
    access_token = request.query_params.get("accessToken")
    if not access_token:
        form = await request.form()
        access_token = form.get("accessToken")
    if access_token:
        token_hash = hashlib.sha256(access_token.encode()).hexdigest()
        await db.execute(
            update(SsoSession)
            .where(SsoSession.sso_access_token_hash == token_hash)
            .values(revoked=True)
        )
        await db.commit()
    return {"code": 0, "data": True, "msg": "ok"}


# ─── 新2（协同办公 / COS）伪单点 ─────────────────────────────────────


async def _cos_verify(token: str, source: str) -> dict:
    """调新2 integrate-verify/confirm：用新2随 URL 下发的 token+source 换用户信息。

    返回 confirm 的 data（含 userId / userName(账号) / userNickName(姓名) / userNO / deptId / deptName / unitNO；
    其中 userNO/unitNO 可能为 null，故用 userId 做连接键）。
    """
    if not settings.COS_API_BASE:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="未配置 COS_API_BASE，协同办公集成不可用",
        )
    async with httpx.AsyncClient(timeout=30) as client:
        status_code, payload = await _request_json(
            client,
            "POST",
            f"{settings.COS_API_BASE}/system/integrate-verify/confirm",
            json={"token": token, "source": source},
        )
    if payload.get("code") != 0:
        print("[cos] confirm 拒绝 =>", status_code, json.dumps(payload, ensure_ascii=False))
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=f"协同办公认证失败（{status_code}）: {payload.get('msg') or payload}",
        )
    data = payload.get("data")
    if not isinstance(data, dict) or not data.get("userId"):
        print("[cos] confirm 异常 =>", status_code, json.dumps(payload, ensure_ascii=False))
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="协同办公认证返回缺少用户信息",
        )
    print("[cos] confirm =>", json.dumps(data, ensure_ascii=False))
    return data


@router.post("/cos", response_model=LoginResponse)
async def cos_login(body: CosLoginRequest, db: AsyncSession = Depends(get_db)):
    """新2（协同办公）伪单点登录：token+source → confirm 验证 → 本地 upsert + 签发 JWT。

    新2 用户恒为普通 user 角色（管理员由本地账号管理）；复用 sso_subject 列存
    ``cos:{userId}`` 连接键 → isSso 自动生效（不可改密码、隐藏修改密码入口）。
    不签 jti、不写 SsoSession（confirm token 一次性、新2未提供登出协议）。
    """
    info = await _cos_verify(body.token, body.source)
    user_id_str = str(info["userId"])
    subject = "cos:" + user_id_str  # 命名空间，避免与新1 userNo 撞
    login_name = info.get("userName")  # 账号（协同办公已由 userAccount 改名 userName）→ 本地 username
    display_name = info.get("userNickName")  # 姓名（协同办公已由 userName 改名 userNickName）→ 本地 display_name
    # 暂存协同办公 token+source 到档案，供本次会话后续调 getOrgUser（协作人选人/部门树）复用。
    # 随每次登录刷新；属只读、有限授权的临时凭据（详见 collab 的 /org/tree、/org/users）。
    profile = {**info, "_cos_auth": {"token": body.token, "source": body.source}}

    result = await db.execute(select(User).where(User.sso_subject == subject))
    user = result.scalar_one_or_none()
    if user is None:
        # 新建：username 优先用账号（协同办公 userName），缺失或冲突则 cos_{userId} 兜底
        username = login_name or f"cos_{user_id_str}"
        existing = await db.execute(select(User).where(User.username == username))
        if existing.scalar_one_or_none():
            username = f"cos_{user_id_str}"
        user = User(
            username=username,
            password_hash=hash_password(uuid.uuid4().hex),  # 新2用户无密码，随机占位
            display_name=display_name,
            role="user",  # 新2用户恒普通用户；管理员由本地账号管理
            role_id=await resolve_role_id(db, USER_ROLE_CODE),
            sso_subject=subject,
            sso_profile=profile,
            tenant_id=await get_default_tenant_id(db),  # COS 无稳定租户信号，落默认租户
        )
        db.add(user)
        await db.flush()
    else:
        # 每次登录刷新：账号（变更且不冲突时）、姓名、全量档案（含本次 token+source）
        if login_name and user.username != login_name:
            clash = await db.execute(
                select(User).where(User.username == login_name, User.id != user.id)
            )
            if not clash.scalar_one_or_none():
                user.username = login_name
        user.display_name = display_name
        user.sso_profile = profile

    # 新2无登出协议，签不带 jti 的 JWT（与本地登录一致）
    token = create_access_token(str(user.id))
    await db.commit()
    # 补 updated_at：本流程更新过用户资料（username/display_name/sso_profile），同上
    await db.refresh(user, ["rbac_role", "tenant", "user_departments", "updated_at"])
    return LoginResponse(
        access_token=token,
        user=UserOut.model_validate(user),
    )
