from __future__ import annotations

import uuid
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload

from app.api.v1.auth import _user_source
from app.core.deps import get_db, is_super_admin, require_permission
from app.core.permissions import DEPT_MANAGE, KNOWLEDGE_USE
from app.models.department import Department, UserDepartment
from app.models.user import User

router = APIRouter()


# ── Pydantic Schemas ───────────────────────────────────────────────


class DepartmentOut(BaseModel):
    """部门节点（管理树 + 只读树共用）"""

    id: uuid.UUID
    name: str
    code: str
    parent_id: uuid.UUID | None
    tenant_id: uuid.UUID
    sso_subject: str | None
    path: str
    is_active: bool
    sort_order: int
    member_count: int = 0
    created_at: datetime | None = None

    model_config = {"from_attributes": True}


class DepartmentTreeNode(DepartmentOut):
    """树节点：管理树带 children + member_count，只读树不返回 children"""

    children: list["DepartmentTreeNode"] = []


class DepartmentCreateIn(BaseModel):
    name: str = Field(..., min_length=1, max_length=100)
    # 已不在页面展示/填写；缺省自动生成（名称拼音/uuid 截断），保持租户内唯一约束
    code: str | None = Field(None, max_length=50)
    parent_id: uuid.UUID | None = None
    tenant_id: uuid.UUID | None = None  # 仅超管可指定；缺省=操作者租户
    sso_subject: str | None = Field(None, max_length=128)
    sort_order: int = 0
    is_active: bool = True


class DepartmentUpdateIn(BaseModel):
    name: str | None = Field(None, min_length=1, max_length=100)
    code: str | None = Field(None, min_length=1, max_length=50)
    sso_subject: str | None = Field(None, max_length=128)
    sort_order: int | None = None
    is_active: bool | None = None
    # 仅超管可变更；与当前归属不同时触发级联迁移（子树部门 + 成员用户整体迁到新租户顶层）
    tenant_id: uuid.UUID | None = None


class DepartmentMoveIn(BaseModel):
    """移动部门：挂到新父节点下（parent_id=None 表示移到顶层）"""

    parent_id: uuid.UUID | None = None


class DepartmentMemberIn(BaseModel):
    """添加/变更成员：一期一人一部门，已有部门则整体替换"""

    user_id: uuid.UUID


class DepartmentMemberOut(BaseModel):
    user_id: uuid.UUID
    username: str
    display_name: str | None
    is_active: bool
    department_id: uuid.UUID
    department_name: str
    # 与用户管理列表展示对齐：角色显示名 + 账号来源 + 创建时间
    role: str | None = None
    source: str = "local"
    created_at: datetime

    model_config = {"from_attributes": True}


# ── 辅助 ──────────────────────────────────────────────────────────


def _scope_tenant_id(user: User, tenant_id: uuid.UUID | None) -> uuid.UUID | None:
    """解析目标租户过滤值：
    - 超管：可指定租户；未指定返回 None（列表=全租户，单条操作由部门归属反查）
    - 非超管：恒为本租户，指定他租户即 403
    """
    if is_super_admin(user):
        return tenant_id
    if tenant_id is not None and tenant_id != user.tenant_id:
        raise HTTPException(status_code=403, detail="无权管理其他租户的部门")
    return user.tenant_id


async def _get_dept_or_404(
    db: AsyncSession, dept_id: uuid.UUID, tenant_id: uuid.UUID | None
) -> Department:
    """按 ID + 租户取部门。tenant_id=None（超管未指定）不过滤租户，由部门反查所属租户；不存在或跨租户均 404（不泄露存在性）"""
    stmt = select(Department).where(Department.id == dept_id)
    if tenant_id is not None:
        stmt = stmt.where(Department.tenant_id == tenant_id)
    dept = (await db.execute(stmt)).scalar_one_or_none()
    if not dept:
        raise HTTPException(status_code=404, detail="部门不存在")
    return dept


def _build_tree(
    nodes: list[Department], counts: dict[uuid.UUID, int]
) -> list[DepartmentTreeNode]:
    """扁平节点 + 成员数 → 树。孤儿节点（父被过滤）直接提为顶层，防丢数据"""
    node_map: dict[uuid.UUID, DepartmentTreeNode] = {}
    for d in nodes:
        n = DepartmentTreeNode.model_validate(d)
        n.member_count = counts.get(d.id, 0)
        n.children = []
        node_map[d.id] = n
    roots: list[DepartmentTreeNode] = []
    for d in nodes:
        node = node_map[d.id]
        # 父在集合内则挂到父，否则提为顶层（含 parent_id=None）
        if d.parent_id and d.parent_id in node_map:
            node_map[d.parent_id].children.append(node)
        else:
            roots.append(node)
    # 排序：sort_order 升序，同序按创建时间稳定
    def _sort_key(n: DepartmentTreeNode):
        return (n.sort_order, n.created_at or datetime.min.replace(tzinfo=None))

    def _sort_recursive(ns: list[DepartmentTreeNode]):
        ns.sort(key=_sort_key)
        for c in ns:
            _sort_recursive(c.children)

    _sort_recursive(roots)
    return roots


# ── 查询接口 ──────────────────────────────────────────────────────


@router.get("/tree", response_model=list[DepartmentTreeNode])
async def get_department_tree(
    tenant_id: uuid.UUID | None = None,
    include_inactive: bool = False,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_permission(DEPT_MANAGE)),
):
    """部门树（管理端）。超管可用 tenant_id 切换租户（不传=全租户）；include_inactive=false 时仅启用部门"""
    tid = _scope_tenant_id(current_user, tenant_id)
    stmt = select(Department)
    if tid is not None:
        stmt = stmt.where(Department.tenant_id == tid)
    if not include_inactive:
        stmt = stmt.where(Department.is_active == True)  # noqa: E712
    depts = (await db.execute(stmt.order_by(Department.sort_order))).scalars().all()

    # 成员数按部门分组统计（单条聚合查询，避免 N+1）
    counts_stmt = select(UserDepartment.department_id, func.count()).group_by(
        UserDepartment.department_id
    )
    if tid is not None:
        counts_stmt = counts_stmt.where(UserDepartment.tenant_id == tid)
    counts_rows = await db.execute(counts_stmt)
    counts = {r[0]: r[1] for r in counts_rows}
    return _build_tree(list(depts), counts)


@router.get("/list", response_model=list[DepartmentOut])
async def get_department_list(
    tenant_id: uuid.UUID | None = None,
    include_inactive: bool = False,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_permission(DEPT_MANAGE)),
):
    """平铺部门列表（管理端下拉/校验用）"""
    tid = _scope_tenant_id(current_user, tenant_id)
    stmt = select(Department)
    if tid is not None:
        stmt = stmt.where(Department.tenant_id == tid)
    if not include_inactive:
        stmt = stmt.where(Department.is_active == True)  # noqa: E712
    depts = (
        await db.execute(stmt.order_by(Department.sort_order, Department.created_at))
    ).scalars().all()
    counts_stmt = select(UserDepartment.department_id, func.count()).group_by(
        UserDepartment.department_id
    )
    if tid is not None:
        counts_stmt = counts_stmt.where(UserDepartment.tenant_id == tid)
    counts_rows = await db.execute(counts_stmt)
    counts = {r[0]: r[1] for r in counts_rows}
    return [
        DepartmentOut.model_validate({**d.__dict__, "member_count": counts.get(d.id, 0)})
        for d in depts
    ]


# ── 增删改 ────────────────────────────────────────────────────────


@router.post("/", response_model=DepartmentOut, status_code=201)
async def create_department(
    body: DepartmentCreateIn,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_permission(DEPT_MANAGE)),
):
    """新增部门。path 生成规则：父 path + 自身 id + 尾斜杠"""
    tid = _scope_tenant_id(current_user, body.tenant_id)
    # 超管未指定租户时兜底用自身归属租户（users.tenant_id NOT NULL，必有值）
    if tid is None:
        tid = current_user.tenant_id

    # code 缺省自动生成（uuid 截断），页面已不再填写
    code = body.code
    if not code:
        code = uuid.uuid4().hex[:12]

    # 同租户 code 查重（自动生成极端碰撞时重试一次）
    dup = await db.execute(
        select(Department).where(
            Department.tenant_id == tid, Department.code == code
        )
    )
    if dup.scalar_one_or_none():
        if not body.code:
            code = uuid.uuid4().hex[:12]
        else:
            raise HTTPException(status_code=400, detail=f"租户内已存在编码「{body.code}」")

    # 解析父节点（若指定）：须同租户
    parent_path = "/"
    if body.parent_id is not None:
        parent = await _get_dept_or_404(db, body.parent_id, tid)
        parent_path = parent.path

    dept = Department(
        name=body.name,
        code=code,
        parent_id=body.parent_id,
        tenant_id=tid,
        sso_subject=body.sso_subject,
        is_active=body.is_active,
        sort_order=body.sort_order,
        path=parent_path,  # 占位，flush 后用真实 id 拼完整 path
    )
    db.add(dept)
    await db.flush()
    dept.path = f"{parent_path}{dept.id}/"
    await db.commit()
    await db.refresh(dept)
    return DepartmentOut.model_validate(
        {**dept.__dict__, "member_count": 0}
    )


@router.put("/{dept_id}", response_model=DepartmentOut)
async def update_department(
    dept_id: uuid.UUID,
    body: DepartmentUpdateIn,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_permission(DEPT_MANAGE)),
):
    """编辑部门基础信息（名称/编码/sso_subject/排序/状态）。移动用 /move 接口。
    超管可变更所属租户：子树部门、成员关联、成员用户一并迁到新租户（部门挂到新租户顶层）"""
    tid = _scope_tenant_id(current_user, None)
    dept = await _get_dept_or_404(db, dept_id, tid)
    # 以部门实际归属租户为操作范围（超管未指定租户时由此反查）
    tid = dept.tenant_id

    # ── 租户变更（仅超管；子树部门 + 成员用户整体迁到新租户顶层）────
    if body.tenant_id is not None and body.tenant_id != dept.tenant_id:
        if not is_super_admin(current_user):
            raise HTTPException(status_code=403, detail="仅系统管理员可变更部门所属租户")
        # 新租户须存在且启用
        from app.models.tenant import Tenant

        new_tenant = await db.get(Tenant, body.tenant_id)
        if not new_tenant or not new_tenant.is_active:
            raise HTTPException(status_code=400, detail="目标租户不存在或已停用")

        # 子树（含自身）整体迁移
        descendants = (
            await db.execute(
                select(Department).where(
                    Department.tenant_id == tid,
                    Department.path.like(f"{dept.path}%"),
                    Department.id != dept.id,
                )
            )
        ).scalars().all()
        subtree = [dept] + descendants

        # 自身编辑后的值参与查重（body 覆盖当前值）
        dept_code_after = body.code if body.code is not None else dept.code
        dept_subject_after = (
            body.sso_subject if body.sso_subject is not None else dept.sso_subject
        )

        # 一次拉取目标租户全部 code / sso_subject 做内存比对（避免逐部门 N+1 查询）
        tenant_dept_rows = (
            await db.execute(
                select(Department.code, Department.sso_subject).where(
                    Department.tenant_id == body.tenant_id
                )
            )
        ).all()
        exist_codes = {r[0] for r in tenant_dept_rows}
        exist_subjects = {r[1] for r in tenant_dept_rows if r[1]}

        for d in subtree:
            code = dept_code_after if d.id == dept.id else d.code
            subject = dept_subject_after if d.id == dept.id else d.sso_subject
            # 租户内唯一约束（uq: tenant_id+code / tenant_id+sso_subject）预检
            if code in exist_codes:
                raise HTTPException(
                    status_code=400,
                    detail=f"目标租户已存在部门编码「{code}」（部门「{d.name}」），请先调整后再迁移",
                )
            if subject and subject in exist_subjects:
                raise HTTPException(
                    status_code=400,
                    detail=f"目标租户已存在外部标识「{subject}」（部门「{d.name}」），请先调整后再迁移",
                )

        # 成员守卫：超管用户不可随部门迁移（避免系统管理员被挂到普通租户）
        subtree_ids = [d.id for d in subtree]
        member_links = (
            await db.execute(
                select(UserDepartment).where(
                    UserDepartment.department_id.in_(subtree_ids)
                )
            )
        ).scalars().all()
        member_user_ids = [m.user_id for m in member_links]
        if member_user_ids:
            from app.core.permissions import SUPER_ADMIN_CODE
            from app.models.role import Role

            super_member = (
                await db.execute(
                    select(User)
                    .join(Role, User.role_id == Role.id)
                    .where(User.id.in_(member_user_ids), Role.code == SUPER_ADMIN_CODE)
                    .limit(1)
                )
            ).scalar_one_or_none()
            if super_member:
                raise HTTPException(
                    status_code=400,
                    detail=f"成员中包含系统管理员「{super_member.username}」，不可随部门迁移租户，请先将其移出部门",
                )

        # 执行迁移：部门挂到新租户顶层，子树 path 前缀替换（path 基于节点 id，不含租户信息）
        old_path = dept.path
        dept.parent_id = None
        dept.tenant_id = body.tenant_id
        dept.path = f"/{dept.id}/"
        for d in descendants:
            d.tenant_id = body.tenant_id
            d.path = dept.path + d.path[len(old_path):]
        # 成员关联冗余租户字段 + 成员用户归属同步迁移
        for m in member_links:
            m.tenant_id = body.tenant_id
        if member_user_ids:
            member_users = (
                await db.execute(select(User).where(User.id.in_(member_user_ids)))
            ).scalars().all()
            for u in member_users:
                u.tenant_id = body.tenant_id
        # 后续 code/sso_subject 查重以新租户为基准
        tid = body.tenant_id

    # code 查重（变更时）
    if body.code is not None and body.code != dept.code:
        dup = await db.execute(
            select(Department).where(
                Department.tenant_id == tid,
                Department.code == body.code,
                Department.id != dept.id,
            )
        )
        if dup.scalar_one_or_none():
            raise HTTPException(
                status_code=400, detail=f"租户内已存在编码「{body.code}」"
            )

    # sso_subject 查重（变更时）
    if body.sso_subject is not None and body.sso_subject != dept.sso_subject:
        dup = await db.execute(
            select(Department).where(
                Department.tenant_id == tid,
                Department.sso_subject == body.sso_subject,
                Department.id != dept.id,
            )
        )
        if dup.scalar_one_or_none():
            raise HTTPException(
                status_code=400, detail=f"租户内已存在外部标识「{body.sso_subject}」"
            )

    # 按需更新
    if body.name is not None:
        dept.name = body.name
    if body.code is not None:
        dept.code = body.code
    if body.sso_subject is not None:
        dept.sso_subject = body.sso_subject
    if body.sort_order is not None:
        dept.sort_order = body.sort_order
    if body.is_active is not None:
        dept.is_active = body.is_active

    await db.commit()
    await db.refresh(dept)
    return DepartmentOut.model_validate(dept)


@router.put("/{dept_id}/move", response_model=DepartmentOut)
async def move_department(
    dept_id: uuid.UUID,
    body: DepartmentMoveIn,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_permission(DEPT_MANAGE)),
):
    """移动部门（拖拽）：防环校验 + 自身与子树 path 批量重算"""
    tid = _scope_tenant_id(current_user, None)
    dept = await _get_dept_or_404(db, dept_id, tid)
    # 以部门实际归属租户为操作范围（超管未指定租户时由此反查）
    tid = dept.tenant_id

    new_parent_id = body.parent_id
    if new_parent_id == dept.id:
        raise HTTPException(status_code=400, detail="不可将部门移动到自身之下")

    # 解析新父节点；None=移到顶层
    new_parent: Department | None = None
    if new_parent_id is not None:
        new_parent = await _get_dept_or_404(db, new_parent_id, tid)
        # 防环：新父的 path 不得包含自身（即新父不在自身子树内）
        if new_parent.path.startswith(dept.path):
            raise HTTPException(
                status_code=400, detail="不可将部门移动到其子部门之下"
            )

    old_path = dept.path
    new_path = f"{new_parent.path}{dept.id}/" if new_parent else f"/{dept.id}/"
    if old_path == new_path:
        # 位置未变，幂等返回
        return DepartmentOut.model_validate(dept)

    # 自身 + 全部子孙（path 前缀匹配）批量前缀替换
    descendants = (
        await db.execute(
            select(Department).where(
                Department.tenant_id == tid,
                Department.path.like(f"{old_path}%"),
                Department.id != dept.id,
            )
        )
    ).scalars().all()
    dept.parent_id = new_parent_id
    dept.path = new_path
    for d in descendants:
        d.path = new_path + d.path[len(old_path):]

    await db.commit()
    await db.refresh(dept)
    return DepartmentOut.model_validate(dept)


@router.delete("/{dept_id}")
async def delete_department(
    dept_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_permission(DEPT_MANAGE)),
):
    """删除部门。守卫：有子部门 / 有成员 / 被文章可见范围引用（阶段2）时禁止"""
    tid = _scope_tenant_id(current_user, None)
    dept = await _get_dept_or_404(db, dept_id, tid)
    # 以部门实际归属租户为操作范围（超管未指定租户时由此反查）
    tid = dept.tenant_id

    # 守卫 1：有子部门
    child = await db.execute(
        select(Department.id)
        .where(Department.parent_id == dept_id, Department.tenant_id == tid)
        .limit(1)
    )
    if child.scalar_one_or_none():
        raise HTTPException(
            status_code=400, detail=f"「{dept.name}」下存在子部门，请先删除子部门"
        )

    # 守卫 2：有关联成员
    member = await db.execute(
        select(UserDepartment.id).where(UserDepartment.department_id == dept_id).limit(1)
    )
    if member.scalar_one_or_none():
        raise HTTPException(
            status_code=400, detail=f"「{dept.name}」下存在成员，请先移除成员"
        )

    # 守卫 3：被文章可见范围引用（visibility=department 的文章挂在本部门）。
    # 不过滤软删文章：软删行物理存在且 FK(RESTRICT) 仍生效，且回收站可恢复——
    # 恢复时引用须完好，故此处必须继续拦截，由用户先永久删除或调整可见范围
    from app.models.gov_article import GovArticle

    ref = await db.execute(
        select(GovArticle.id)
        .where(GovArticle.visibility_dept_id == dept_id)
        .limit(1)
    )
    if ref.scalar_one_or_none():
        raise HTTPException(
            status_code=400,
            detail=f"「{dept.name}」存在部门可见范围的文章引用（含回收站），请先永久删除或调整文章可见范围",
        )

    await db.delete(dept)
    await db.commit()
    return {"ok": True, "message": f"已删除「{dept.name}」"}


# ── 成员管理 ──────────────────────────────────────────────────────


@router.get("/{dept_id}/members", response_model=list[DepartmentMemberOut])
async def list_department_members(
    dept_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_permission(DEPT_MANAGE)),
):
    """部门成员列表"""
    tid = _scope_tenant_id(current_user, None)
    await _get_dept_or_404(db, dept_id, tid)
    rows = (
        await db.execute(
            select(User, Department.name)
            .join(UserDepartment, UserDepartment.user_id == User.id)
            .join(Department, Department.id == UserDepartment.department_id)
            .options(joinedload(User.rbac_role))
            .where(UserDepartment.department_id == dept_id)
            .order_by(User.username)
        )
    ).all()
    return [
        DepartmentMemberOut(
            user_id=u.id,
            username=u.username,
            display_name=u.display_name,
            is_active=u.is_active,
            department_id=dept_id,
            department_name=dept_name,
            role=u.rbac_role.name if u.rbac_role else None,
            source=_user_source(u.sso_subject),
            created_at=u.created_at,
        )
        for u, dept_name in rows
    ]


@router.put("/{dept_id}/members", response_model=DepartmentMemberOut)
async def add_department_member(
    dept_id: uuid.UUID,
    body: DepartmentMemberIn,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_permission(DEPT_MANAGE)),
):
    """添加/变更成员：一期一人一部门，用户已有部门则替换（同事务删旧插新）"""
    tid = _scope_tenant_id(current_user, None)
    dept = await _get_dept_or_404(db, dept_id, tid)
    # 以部门实际归属租户为操作范围（超管未指定租户时由此反查）
    tid = dept.tenant_id
    # 停用部门不允许加人（先启用再操作）
    if not dept.is_active:
        raise HTTPException(status_code=400, detail="部门已停用，请先启用再添加成员")

    # 用户须存在且属于目标租户（防跨租户拉人）
    user = (
        await db.execute(
            select(User)
            .options(joinedload(User.rbac_role))
            .where(User.id == body.user_id, User.tenant_id == tid)
        )
    ).scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=404, detail="用户不存在或不属于该租户")

    # 一人一部门：先删旧关联（若有）
    await db.execute(
        delete(UserDepartment).where(UserDepartment.user_id == body.user_id)
    )
    db.add(
        UserDepartment(
            user_id=body.user_id, department_id=dept_id, tenant_id=tid
        )
    )
    await db.commit()
    return DepartmentMemberOut(
        user_id=user.id,
        username=user.username,
        display_name=user.display_name,
        is_active=user.is_active,
        department_id=dept.id,
        department_name=dept.name,
        role=user.rbac_role.name if user.rbac_role else None,
        source=_user_source(user.sso_subject),
        created_at=user.created_at,
    )


@router.delete("/{dept_id}/members/{user_id}")
async def remove_department_member(
    dept_id: uuid.UUID,
    user_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_permission(DEPT_MANAGE)),
):
    """移除成员（仅解除关联，不删用户）"""
    tid = _scope_tenant_id(current_user, None)
    await _get_dept_or_404(db, dept_id, tid)
    await db.execute(
        delete(UserDepartment).where(
            UserDepartment.user_id == user_id,
            UserDepartment.department_id == dept_id,
        )
    )
    await db.commit()
    return {"ok": True}


# ── 只读接口（文章表单选部门用，knowledge:use 即可访问）──────────────


@router.get("/readonly/tree", response_model=list[DepartmentOut])
async def get_department_tree_readonly(
    include_inactive: bool = False,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_permission(KNOWLEDGE_USE)),
):
    """本租户启用部门平铺列表（只读，无成员数）。

    供文章表单「部门可见范围」下拉选择； KNOWLEDGE_USE 权限即可访问。
    非超管恒为本租户；超管也只看自身租户（发布场景语义）。
    """
    tid = current_user.tenant_id
    stmt = select(Department).where(Department.tenant_id == tid)
    if not include_inactive:
        stmt = stmt.where(Department.is_active == True)  # noqa: E712
    depts = (
        await db.execute(stmt.order_by(Department.sort_order, Department.created_at))
    ).scalars().all()
    return [DepartmentOut.model_validate(d) for d in depts]
