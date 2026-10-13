# 移植自 collab-service（docs/设计文档/2026-08-31-collab-service-merge-design.md）
"""段落级写权限判定（移植自 collab-service，身份对接 ai-gov 用户体系）。

owner = doc.user_id；admin = super_admin；blockOwner 存 user UUID 字符串。
判定链与前端 blockPermissionUtils.canWriteBlock 镜像一致：
owner/super_admin 短路全放行 → 非成员/view 成员返回空 map（默认拒绝）→
edit 成员仅有 can_write=True 授权行的段落可写。
"""
from __future__ import annotations

import uuid

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.document import Document
from app.models.document_block_permission import DocumentBlockPermission
from app.models.document_collaborator import DocumentCollaborator
from app.models.user import User
from app.schemas.block_permission import BlockPermissionItem
from app.services.block_html_service import changed_block_ids, missing_block_ids


def _is_super_admin(user: User) -> bool:
    # role 预加载核实结论（deps.py get_current_user）：joinedload(User.rbac_role) 已 eager-load，
    # 关系名是 rbac_role（User.role 是迁移期旧 String 列，非关系），故直接取属性、无需显式
    # db.get(Role, user.role_id)。lazy="raise" 保证漏加载时显式报错而非静默放行。
    role = getattr(user, "rbac_role", None)
    return bool(role and getattr(role, "code", None) == "super_admin")


def needs_block_validation(doc: Document) -> bool:
    """保存路径是否需要段落权限校验——服务端自行判定，不信任客户端 flag。

    仅"协同副本"（source_document_id 非空，即从公文编辑器导入的协同文档）且
    非 excel（excel 存 Univer 快照，无段落 HTML 可 diff）才校验；
    个人文档（source_document_id 为空）不校验。
    """
    if doc.source_document_id is None:
        return False
    return (doc.doc_type or "") != "excel"


async def get_my_block_write_permissions(db: AsyncSession, doc: Document, user: User) -> dict[str, bool]:
    if doc.user_id == user.id:
        return {"*": True}
    if _is_super_admin(user):
        return {"*": True}
    collab = await db.get(DocumentCollaborator, (doc.id, user.id))
    if not collab or collab.permission == "view":
        return {}
    result = await db.execute(
        select(DocumentBlockPermission).where(
            DocumentBlockPermission.document_id == doc.id,
            DocumentBlockPermission.user_id == user.id,
            DocumentBlockPermission.can_write.is_(True),
        )
    )
    return {item.block_id: item.can_write for item in result.scalars().all()}


async def upsert_block_permissions(
    db: AsyncSession,
    doc: Document,
    items: list[BlockPermissionItem],
    current_user_id: uuid.UUID | None,
) -> list[DocumentBlockPermission]:
    saved: list[DocumentBlockPermission] = []
    for item in items:
        result = await db.execute(
            select(DocumentBlockPermission).where(
                DocumentBlockPermission.document_id == doc.id,
                DocumentBlockPermission.block_id == item.block_id,
                DocumentBlockPermission.user_id == item.user_id,
            )
        )
        permission = result.scalar_one_or_none()
        if permission:
            permission.can_write = item.can_write
        else:
            permission = DocumentBlockPermission(
                document_id=doc.id,
                block_id=item.block_id,
                user_id=item.user_id,
                can_write=item.can_write,
                created_by=current_user_id,
            )
            db.add(permission)
        saved.append(permission)
    await db.flush()
    return saved


async def validate_changed_blocks_writable(
    db: AsyncSession, doc: Document, user: User, next_content_html: str
) -> None:
    if doc.user_id == user.id:
        return
    if _is_super_admin(user):
        return
    missing = missing_block_ids(next_content_html or "")
    if missing:
        raise HTTPException(
            status_code=400,
            detail={"message": "存在缺少段落 ID 的内容，请刷新后重试", "missing_block_tags": missing},
        )
    changed = changed_block_ids(doc.content_html or "", next_content_html or "")
    if not changed:
        return
    permissions = await get_my_block_write_permissions(db, doc, user)
    if permissions.get("*"):
        return
    blocked = sorted(block_id for block_id in changed if permissions.get(block_id) is not True)
    if blocked:
        raise HTTPException(
            status_code=403,
            detail={"message": "存在无权限修改的段落", "blocked_blocks": blocked},
        )
