from __future__ import annotations

import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.reviews import get_active_review_request
from app.api.v1.versions import _check_doc_access
from app.core.deps import get_db, require_permission
from app.core.permissions import DOC_EDIT
from app.models.document_comment import DocumentComment
from app.models.document import Document
from app.models.document_collaborator import DocumentCollaborator
from app.models.operation_record import OperationRecord
from app.models.user import User
from app.schemas.comment import CommentCreate, CommentOut, CommentReplyCreate, CommentStatusUpdate

router = APIRouter()


async def _get_comment(comment_id: uuid.UUID, document_id: uuid.UUID, db: AsyncSession) -> DocumentComment:
    comment = await db.get(DocumentComment, comment_id)
    if not comment or comment.document_id != document_id:
        raise HTTPException(404, "批注不存在")
    return comment


async def _check_comment_mutation_access(
    doc_id: uuid.UUID, current_user: User, db: AsyncSession
) -> None:
    """Comment writes are limited to the participants of an active review."""
    await _check_doc_access(doc_id, current_user, db)
    doc = await db.get(Document, doc_id)
    if doc and doc.user_id != current_user.id:
        permission = await db.scalar(
            select(DocumentCollaborator.permission).where(
                DocumentCollaborator.document_id == doc_id,
                DocumentCollaborator.user_id == current_user.id,
            )
        )
        if permission != "edit":
            raise HTTPException(403, "当前协作者为只读权限，不能修改批注")
    active = await get_active_review_request(doc_id, db)
    if active and current_user.id not in (active.requester_id, active.reviewer_id) and (not doc or doc.user_id != current_user.id):
        raise HTTPException(403, "当前文档正在审阅中，仅文档所有者、送审人和审阅人可以修改批注")


async def _serialize_comments(comments: list[DocumentComment], db: AsyncSession) -> list[dict]:
    """读时解析批注及回复的作者姓名（一次批量查询，不落库冗余）"""
    author_ids: set[uuid.UUID] = set()
    for comment in comments:
        author_ids.add(comment.author_id)
        for reply in comment.replies or []:
            try:
                author_ids.add(uuid.UUID(reply.get("author_id", "")))
            except (ValueError, AttributeError):
                continue
    names: dict[str, str] = {}
    if author_ids:
        result = await db.execute(select(User.id, User.display_name, User.username).where(User.id.in_(author_ids)))
        for user_id, display_name, username in result.all():
            names[str(user_id)] = display_name or username
    serialized = []
    for comment in comments:
        replies = [{**reply, "author_name": names.get(
            reply.get("author_id", ""))} for reply in (comment.replies or [])]
        serialized.append(
            {
                "id": comment.id,
                "document_id": comment.document_id,
                "author_id": comment.author_id,
                "author_name": names.get(str(comment.author_id)),
                "content": comment.content,
                "quote": comment.quote,
                "status": comment.status,
                "replies": replies,
                "created_at": comment.created_at,
                "updated_at": comment.updated_at,
            }
        )
    return serialized


@router.get("/{doc_id}/comments", response_model=list[CommentOut])
async def list_comments(
    doc_id: uuid.UUID,
    review_request_id: uuid.UUID | None = None,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_permission(DOC_EDIT)),
):
    """默认返回文档全部批注（平时批注随文档带入送审，双方互见）；可指定送审轮次过滤"""
    await _check_doc_access(doc_id, current_user, db)
    stmt = select(DocumentComment).where(DocumentComment.document_id == doc_id)
    if review_request_id is not None:
        stmt = stmt.where(DocumentComment.review_request_id == review_request_id)
    result = await db.execute(stmt.order_by(DocumentComment.created_at.asc()))
    return await _serialize_comments(list(result.scalars().all()), db)


@router.post("/{doc_id}/comments", response_model=CommentOut)
async def create_comment(doc_id: uuid.UUID, body: CommentCreate, db: AsyncSession = Depends(get_db), current_user: User = Depends(require_permission(DOC_EDIT))):
    await _check_comment_mutation_access(doc_id, current_user, db)
    # 批注不依赖送审流程：平时即可批注；送审中新建的自动挂当前轮次备查
    active = await get_active_review_request(doc_id, db)
    comment_id = uuid.uuid4()
    comment = DocumentComment(
        id=comment_id,
        document_id=doc_id,
        tenant_id=current_user.tenant_id,
        author_id=current_user.id,
        content=body.content,
        quote=body.quote,
        replies=[],
        review_request_id=active.id if active else None,
    )
    db.add(comment)
    db.add(
        OperationRecord(
            user_id=current_user.id,
            tenant_id=current_user.tenant_id,
            op_type="comment_create",
            input_summary=body.content[:200],
            result_summary="创建批注",
            metadata_={"document_id": str(doc_id), "comment_id": str(comment_id)},
        )
    )
    await db.commit()
    await db.refresh(comment)
    return (await _serialize_comments([comment], db))[0]


@router.post("/{doc_id}/comments/{comment_id}/replies", response_model=CommentOut)
async def reply_comment(doc_id: uuid.UUID, comment_id: uuid.UUID, body: CommentReplyCreate, db: AsyncSession = Depends(get_db), current_user: User = Depends(require_permission(DOC_EDIT))):
    await _check_comment_mutation_access(doc_id, current_user, db)
    comment = await _get_comment(comment_id, doc_id, db)
    replies = list(comment.replies or [])
    replies.append({"id": str(uuid.uuid4()), "author_id": str(current_user.id),
                   "content": body.content, "created_at": datetime.now(timezone.utc).isoformat()})
    comment.replies = replies
    db.add(
        OperationRecord(
            user_id=current_user.id,
            tenant_id=current_user.tenant_id,
            op_type="comment_reply",
            input_summary=body.content[:200],
            result_summary="回复批注",
            metadata_={"document_id": str(doc_id), "comment_id": str(comment_id)},
        )
    )
    await db.commit()
    await db.refresh(comment)
    return (await _serialize_comments([comment], db))[0]


@router.patch("/{doc_id}/comments/{comment_id}", response_model=CommentOut)
async def update_comment_status(doc_id: uuid.UUID, comment_id: uuid.UUID, body: CommentStatusUpdate, db: AsyncSession = Depends(get_db), current_user: User = Depends(require_permission(DOC_EDIT))):
    await _check_comment_mutation_access(doc_id, current_user, db)
    if body.status not in {"open", "resolved"}:
        raise HTTPException(422, "不支持的批注状态")
    comment = await _get_comment(comment_id, doc_id, db)
    comment.status = body.status
    db.add(
        OperationRecord(
            user_id=current_user.id,
            tenant_id=current_user.tenant_id,
            op_type="comment_status",
            input_summary=body.status,
            result_summary="更新批注状态",
            metadata_={"document_id": str(doc_id), "comment_id": str(comment_id)},
        )
    )
    await db.commit()
    await db.refresh(comment)
    return (await _serialize_comments([comment], db))[0]


@router.delete("/{doc_id}/comments/{comment_id}")
async def delete_comment(doc_id: uuid.UUID, comment_id: uuid.UUID, db: AsyncSession = Depends(get_db), current_user: User = Depends(require_permission(DOC_EDIT))):
    await _check_comment_mutation_access(doc_id, current_user, db)
    comment = await _get_comment(comment_id, doc_id, db)
    if comment.author_id != current_user.id:
        raise HTTPException(403, "只能删除自己创建的批注")
    await db.delete(comment)
    db.add(
        OperationRecord(
            user_id=current_user.id,
            tenant_id=current_user.tenant_id,
            op_type="comment_delete",
            result_summary="删除批注",
            metadata_={"document_id": str(doc_id), "comment_id": str(comment_id)},
        )
    )
    await db.commit()
    return {"ok": True}
