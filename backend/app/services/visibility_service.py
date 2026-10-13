from __future__ import annotations

"""文章可见范围统一服务（部门权限体系阶段2/3）。

集中封装四级可见（cross_tenant/tenant/department/self）的：
- SQL 过滤条件 visibility_condition（articles.py 各端点统一接入）
- 用户部门祖先链查询 get_visible_dept_ids
- 保存时不变量校验 resolve_visibility
- Chroma 向量侧 vis_key 计算 / allowed 集合 / where 子句
"""

import uuid

from sqlalchemy import and_, func, literal, or_, select, true
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import is_super_admin
from app.core.permissions import TENANT_ADMIN_CODE
from app.models.department import Department, UserDepartment
from app.models.gov_article import GovArticle
from app.models.user import User

# 合法可见级别（固定顺序：从最公开到最私密，供前端选项排序）
VISIBILITY_LEVELS = ("cross_tenant", "tenant", "department", "self")

# 可见范围筛选合法值（列表/语义检索的 doc_scope 参数；None/'all' 表示全部不过滤）
DOC_SCOPES = ("cross_tenant", "tenant", "department", "self")

# Chroma 超采参数：ANN 检索 + metadata 过滤会吃掉 top-k，超采后截断
CHROMA_OVERSAMPLE = 5  # 超采倍数
CHROMA_HARD_CAP = 100  # 单次查询上限


def is_tenant_admin(user: User) -> bool:
    """是否租户管理员（固定系统角色 tenant_admin；超管单独判定）。"""
    return bool(user.rbac_role and user.rbac_role.code == TENANT_ADMIN_CODE)


async def get_user_department(db: AsyncSession, user: User) -> Department | None:
    """取用户当前绑定的部门（一期一人一部门；未绑定返回 None）。"""
    result = await db.execute(
        select(Department)
        .join(UserDepartment, UserDepartment.department_id == Department.id)
        .where(UserDepartment.user_id == user.id)
    )
    return result.scalar_one_or_none()


async def get_visible_dept_ids(db: AsyncSession, user: User) -> list[uuid.UUID]:
    """用户可见的部门 ID 集合 = 所在部门的祖先链（含自身）。

    部门可见语义：文章挂在部门树某节点 → 该节点及以下全部用户可见。
    反向即：用户能看到「自己部门及其所有上级部门」的文章，
    用物化路径前缀匹配（用户 path LIKE dept.path || '%'）求祖先链。
    未绑定部门返回空列表（self/公共/本租户仍可见，仅无部门级文章）。
    """
    dept = await get_user_department(db, user)
    if dept is None:
        return []
    result = await db.execute(
        select(Department.id).where(
            Department.tenant_id == user.tenant_id,
            literal(dept.path).like(func.concat(Department.path, "%")),
        )
    )
    return [r[0] for r in result.all()]


def visibility_condition(user: User, dept_ids: list[uuid.UUID]):
    """gov_article 的统一可见范围 SQL 过滤条件。

    - 超管：全量（true）
    - 租户管理员：跨租户公共 + 本租户全部（管理需要，含本租户 self 文章）
    - 普通用户：公共 + 本租户级 + 祖先链部门级 + 本人 self 级

    注意：与旧 tenant_scope 语义不同——本条件为「替换」而非叠加，
    cross_tenant（tenant_id=NULL）文章对所有角色可见。
    dept_ids 由调用方先查 get_visible_dept_ids 传入（一次查询多处复用）。
    """
    if is_super_admin(user):
        return true()
    if is_tenant_admin(user):
        # 本租户全部：tenant/department/self 级创建时 tenant_id 均填创建人租户
        return or_(
            GovArticle.visibility == "cross_tenant",
            GovArticle.tenant_id == user.tenant_id,
        )
    conds = [
        # 跨租户公共知识：所有人可见
        GovArticle.visibility == "cross_tenant",
        # 本租户级：同租户用户可见
        and_(
            GovArticle.visibility == "tenant",
            GovArticle.tenant_id == user.tenant_id,
        ),
        # 部门级：目标部门在用户祖先链内（上级发布、下级可见）
        # 无部门用户 dept_ids 为空，跳过该分支（in_ 空列表恒 false，等价）
        and_(
            GovArticle.visibility == "department",
            GovArticle.visibility_dept_id.in_(dept_ids or [uuid.UUID(int=0)]),
        ),
        # 仅本人
        and_(
            GovArticle.visibility == "self",
            GovArticle.user_id == user.id,
        ),
    ]
    return or_(*conds)


def doc_scope_condition(user: User, dept_ids: list[uuid.UUID], doc_scope: str | None):
    """可见范围筛选条件（在 visibility_condition 之上进一步收窄）。

    按可见级别对齐（与文章表单的可见范围选项一一对应）：
    - 'cross_tenant' 全部租户：仅 visibility='cross_tenant' 的跨租户公共文章
    - 'tenant' 本租户：仅 visibility='tenant' 且归属本租户的文章
    - 'department' 本单位：visibility='department' 且目标部门在用户祖先链内
    - 'self' 个人：仅 visibility='self' 且创建人为本人
    - None/'all' 全部：不过滤（返回 None）

    必须与 visibility_condition 叠加使用（先保证可见，再按范围收窄），
    且仅收窄不越权：条件都是用户自身可见集合的子集。
    """
    if not doc_scope or doc_scope == "all":
        return None
    if doc_scope == "cross_tenant":
        # 跨租户公共文章：仅超管可创建，对所有角色可见
        return GovArticle.visibility == "cross_tenant"
    if doc_scope == "tenant":
        # 本租户级文章：排除 cross_tenant 公共、部门级与个人级文章
        return and_(
            GovArticle.visibility == "tenant",
            GovArticle.tenant_id == user.tenant_id,
        )
    if doc_scope == "department":
        # 本单位：部门级文章且目标部门在用户祖先链内（未绑定部门时恒为空）
        return and_(
            GovArticle.visibility == "department",
            GovArticle.visibility_dept_id.in_(dept_ids or [uuid.UUID(int=0)]),
        )
    if doc_scope == "self":
        # 个人：仅「仅自己可见」级别的本人文章（排除本人发布的公共/租户/部门级）
        return and_(
            GovArticle.visibility == "self",
            GovArticle.user_id == user.id,
        )
    return None


async def resolve_visibility(
    db: AsyncSession,
    user: User,
    visibility: str | None,
    visibility_dept_id: uuid.UUID | None,
    article: GovArticle | None = None,
) -> tuple[str, uuid.UUID | None, uuid.UUID | None]:
    """保存（创建/更新）时校验可见范围不变量，返回归一化 (visibility, tenant_id, visibility_dept_id)。

    身份限制（方案 3.2）：
    - cross_tenant：仅超管可设
    - tenant：租户管理员或超管可设
    - department：目标部门须存在、启用且与操作者同租户；非管理员还须已绑定部门
    - self：任何人可设

    tenant_id 归属：tenant/department/self 级必填（创建人/目标部门所属租户），
    cross_tenant 恒 NULL。user_id 字段由调用方统一设为 current_user.id（创建者），
    本函数不处理。article 非空为更新场景，超管设 tenant 级时保留文章原租户。

    校验失败抛 HTTPException（400/403），由 FastAPI 直接转为错误响应。
    """
    from fastapi import HTTPException

    _super = is_super_admin(user)
    _tadmin = (not _super) and is_tenant_admin(user)

    # 默认级别：管理员默认高可见、普通用户默认 self（方案 3.2 衍生规则）
    if visibility is None:
        visibility = "cross_tenant" if _super else ("tenant" if _tadmin else "self")

    if visibility not in VISIBILITY_LEVELS:
        raise HTTPException(400, f"无效的可见范围：{visibility}")

    if visibility == "cross_tenant":
        # 跨租户公共知识只能由系统管理员发布
        if not _super:
            raise HTTPException(403, "仅系统管理员可设置跨租户可见")
        return "cross_tenant", None, None

    if visibility == "tenant":
        if not (_super or _tadmin):
            raise HTTPException(403, "仅管理员可设置本租户可见")
        # 超管更新时保留文章原租户，避免误改归属；租管恒为本租户
        if _tadmin:
            tid = user.tenant_id
        else:
            tid = article.tenant_id if (article and article.tenant_id) else user.tenant_id
        return "tenant", tid, None

    if visibility == "department":
        if visibility_dept_id is None:
            raise HTTPException(400, "部门级可见必须指定目标部门")
        dept = await db.get(Department, visibility_dept_id)
        if not dept or not dept.is_active:
            raise HTTPException(400, "目标部门不存在或已停用")
        # 防跨租户注入：目标部门必须属于操作者租户（超管不限）
        if not _super and dept.tenant_id != user.tenant_id:
            raise HTTPException(400, "目标部门不属于本租户")
        # 普通用户（非管理员）创建部门级文章须自身已绑定部门
        if not _super and not _tadmin:
            own = await get_user_department(db, user)
            if own is None:
                raise HTTPException(400, "您未绑定部门，不能发布部门级文章，请联系管理员")
        return "department", dept.tenant_id, dept.id

    # visibility == "self"
    # 归属租户：创建人租户；超管更新跨租户文章时保留原租户
    tid = user.tenant_id
    if _super and article and article.tenant_id:
        tid = article.tenant_id
    return "self", tid, None


def compute_vis_key(article: GovArticle) -> str:
    """计算文章在 Chroma chunk metadata 的 vis_key（单字段扁平 $in 设计）。

    cross_tenant→"*"；tenant→租户ID；department→部门ID；self→创建人ID。
    """
    if article.visibility == "cross_tenant":
        return "*"
    if article.visibility == "tenant":
        return str(article.tenant_id) if article.tenant_id else "*"
    if article.visibility == "department":
        return str(article.visibility_dept_id) if article.visibility_dept_id else "*"
    # self
    return str(article.user_id) if article.user_id else "*"


def visibility_allowed_keys(user: User, dept_ids: list[uuid.UUID]) -> list[str]:
    """构造用户在 Chroma 侧允许的 vis_key 集合（恒非空，规避空 $in 报错）。

    恒含三项："*"（公共）/ 本租户 ID / 本人 ID，外加祖先链部门 ID。
    超管同样走此函数（自然含全部租户？不——超管不过滤，由调用方直接不传 where）。
    """
    allowed = {"*", str(user.tenant_id), str(user.id)}
    allowed.update(str(d) for d in dept_ids)
    return sorted(allowed)


def visibility_where(allowed_keys: list[str], base: dict | None = None) -> dict:
    """Chroma where 子句：vis_key 扁平 $in（0.5.x 最稳定形式，不用 $or 嵌套）。

    base 为其它精确匹配条件（如 chunk_type/tab_category）时用 $and 合并。
    """
    cond = {"vis_key": {"$in": allowed_keys}}
    if not base:
        return cond
    return {"$and": [base, cond]}


def oversample_n(k: int) -> int:
    """超采条数：k * 5 倍，上限 100（防御性后过滤 + 截断到 k 在调用方做）。"""
    return min(k * CHROMA_OVERSAMPLE, CHROMA_HARD_CAP)
