"""送审批阅流程端点

路由不带前缀注册（路径写全），涵盖两组路径：
- /documents/{doc_id}/review-requests...  文档维度的送审生命周期
- /reviews/my-pending                     跨文档"待我批阅"列表

同一文档同时最多一个活跃单（pending/submitted），由 get_active_review_request 强校验；
该函数同时被 documents/comments/collab 引用实现"送审即锁定"。
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.versions import _check_doc_access
from app.core.deps import get_db, require_permission, tenant_scope
from app.core.permissions import DOC_EDIT
from app.models.document import Document
from app.models.document_collaborator import DocumentCollaborator
from app.models.document_version import DocumentVersion
from app.models.operation_record import OperationRecord
from app.models.review_request import ReviewRequest
from app.models.user import User
from app.schemas.review import PendingReviewOut, ReviewRequestCreate, ReviewRequestOut, ReviewSubmit
from app.services.version_service import VersionService

router = APIRouter()

# 活跃状态：批阅中 / 待作者处理
ACTIVE_STATUSES = ("pending", "submitted")


async def get_active_review_request(doc_id: uuid.UUID, db: AsyncSession) -> ReviewRequest | None:
    """取文档当前活跃送审单（锁定判断的唯一事实源）"""
    result = await db.execute(
        select(ReviewRequest)
        .where(ReviewRequest.document_id == doc_id, ReviewRequest.status.in_(ACTIVE_STATUSES))
        .order_by(ReviewRequest.created_at.desc())
        .limit(1)
    )
    return result.scalar_one_or_none()


async def get_round_track_version(review: ReviewRequest, db: AsyncSession) -> DocumentVersion | None:
    """取本轮（parent=送审基线）修订稿版本：同轮修订稿只保留一份，重复保存原地覆盖"""
    if not review.baseline_version_id:
        return None
    result = await db.execute(
        select(DocumentVersion)
        .where(
            DocumentVersion.document_id == review.document_id,
            DocumentVersion.version_type == "track",
            DocumentVersion.parent_version_id == review.baseline_version_id,
        )
        .order_by(DocumentVersion.version_number.desc())
        .limit(1)
    )
    return result.scalar_one_or_none()


async def _get_reviewable_doc(doc_id: uuid.UUID, user: User, db: AsyncSession) -> Document:
    """获取可发起送审的文档：所有者或具备 edit 权限的协作者。"""
    stmt = select(Document).where(Document.id == doc_id)
    cond = tenant_scope(Document, user)
    if cond is not None:
        stmt = stmt.where(cond)
    result = await db.execute(stmt)
    doc = result.scalar_one_or_none()
    if not doc:
        raise HTTPException(404, "文档不存在")
    if doc.user_id == user.id:
        return doc
    collab = await db.get(DocumentCollaborator, (doc_id, user.id))
    if not collab or collab.permission != "edit":
        raise HTTPException(403, "仅文档所有者或可编辑协作者可以发起送审")
    return doc
    return doc


async def _serialize_review(req: ReviewRequest, db: AsyncSession) -> dict:
    """读时解析送审人/批阅人姓名"""
    result = await db.execute(
        select(User.id, User.display_name, User.username).where(User.id.in_([req.requester_id, req.reviewer_id]))
    )
    names = {str(user_id): display_name or username for user_id, display_name, username in result.all()}
    return {
        "id": req.id,
        "document_id": req.document_id,
        "requester_id": req.requester_id,
        "requester_name": names.get(str(req.requester_id)),
        "reviewer_id": req.reviewer_id,
        "reviewer_name": names.get(str(req.reviewer_id)),
        "status": req.status,
        "message": req.message,
        "baseline_version_id": req.baseline_version_id,
        "track_version_id": req.track_version_id,
        "resolved_at": req.resolved_at,
        "created_at": req.created_at,
        "updated_at": req.updated_at,
    }


async def _get_review(req_id: uuid.UUID, doc_id: uuid.UUID, db: AsyncSession) -> ReviewRequest:
    req = await db.get(ReviewRequest, req_id)
    if not req or req.document_id != doc_id:
        raise HTTPException(404, "送审单不存在")
    return req


@router.post("/documents/{doc_id}/review-requests", response_model=ReviewRequestOut)
async def send_review(
    doc_id: uuid.UUID,
    body: ReviewRequestCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_permission(DOC_EDIT)),
):
    """送审：定格基线快照 + 指定批阅人，进入锁定状态"""
    doc = await _get_reviewable_doc(doc_id, current_user, db)
    if await get_active_review_request(doc_id, db):
        raise HTTPException(409, "已有进行中的送审，请先处理或撤回")

    # 解析批阅人：本地用户直接取；主平台用户按 userNo 建档（与协同选协作人同一套逻辑）
    if body.reviewer_id is not None:
        reviewer = await db.get(User, body.reviewer_id)
        if not reviewer or (current_user.tenant_id and reviewer.tenant_id != current_user.tenant_id):
            raise HTTPException(404, "批阅人不存在")
    elif body.platform_reviewer is not None:
        # 延迟导入避免与 collab.py 的送审锁定引用成环
        from app.api.v1.collab import PlatformUser, _require_sso, upsert_platform_user

        _require_sso(current_user)
        reviewer = await upsert_platform_user(
            db, PlatformUser(**body.platform_reviewer.model_dump()), current_user, doc.tenant_id
        )
    else:
        raise HTTPException(422, "缺少批阅人")
    if reviewer.id == current_user.id:
        raise HTTPException(409, "不能送审给自己")

    # 自动把批阅人加为协作者（已是则跳过），使其具备文档访问权
    existing_collab = await db.get(DocumentCollaborator, (doc_id, reviewer.id))
    if not existing_collab:
        db.add(
            DocumentCollaborator(
                document_id=doc_id, user_id=reviewer.id, permission="edit", added_by=current_user.id
            )
        )
    elif existing_collab.permission != "edit":
        # 只读协作者被指定为批阅人时必须临时具备留痕保存权限；
        # 审阅结束后由所有者决定是否再切回只读。
        existing_collab.permission = "edit"

    # 送审前落定最新内容（前端会带上未保存内容）。
    # 与 save_content 同一套段落权限校验：协同副本（非 excel）必须在落库前过
    # changed 块授权校验，堵住"借送审写库绕过 save_content 校验"的旁路。
    if body.content_html is not None:
        from app.services.block_permission_service import (
            needs_block_validation,
            validate_changed_blocks_writable,
        )

        if needs_block_validation(doc):
            await validate_changed_blocks_writable(db, doc, current_user, body.content_html)
        doc.content_html = body.content_html
    await db.commit()

    # 定格基线：最新 work 版本；不存在或与工作稿不一致时补落一版
    service = VersionService(db)
    result = await db.execute(
        select(DocumentVersion)
        .where(DocumentVersion.document_id == doc_id, DocumentVersion.version_type == "work")
        .order_by(DocumentVersion.version_number.desc())
        .limit(1)
    )
    baseline = result.scalar_one_or_none()
    if not baseline or baseline.content_html != (doc.content_html or ""):
        baseline = await service.create_version(
            document_id=doc_id,
            content_html=doc.content_html or "",
            title=doc.title,
            change_type="save",
            version_type="work",
        )

    req = ReviewRequest(
        document_id=doc_id,
        tenant_id=doc.tenant_id,
        requester_id=current_user.id,
        reviewer_id=reviewer.id,
        message=body.message,
        baseline_version_id=baseline.id,
    )
    db.add(req)
    db.add(
        OperationRecord(
            user_id=current_user.id,
            tenant_id=current_user.tenant_id,
            op_type="review_send",
            input_summary=doc.title[:200] if doc.title else None,
            result_summary=f"送审给 {reviewer.display_name or reviewer.username}，基线版本 v{baseline.version_number}",
            metadata_={
                "document_id": str(doc_id),
                "reviewer_id": str(reviewer.id),
                "baseline_version_number": baseline.version_number,
            },
        )
    )
    await db.commit()
    await db.refresh(req)
    return await _serialize_review(req, db)


@router.get("/documents/{doc_id}/review-requests/active", response_model=ReviewRequestOut | None)
async def get_active_review(
    doc_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_permission(DOC_EDIT)),
):
    """当前活跃送审单（无则 null），所有者与协作者可见"""
    await _check_doc_access(doc_id, current_user, db)
    req = await get_active_review_request(doc_id, db)
    if not req:
        return None
    return await _serialize_review(req, db)


@router.post("/documents/{doc_id}/review-requests/{req_id}/cancel")
async def cancel_review(
    doc_id: uuid.UUID,
    req_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_permission(DOC_EDIT)),
):
    """撤回送审：仅 pending 可撤，本轮批阅作废（批阅人已存修订稿留版本历史备查）"""
    await _check_doc_access(doc_id, current_user, db)
    req = await _get_review(req_id, doc_id, db)
    if req.requester_id != current_user.id:
        raise HTTPException(403, "仅送审人可撤回")
    if req.status != "pending":
        raise HTTPException(409, "当前状态不可撤回")
    doc = await db.get(Document, doc_id)
    req.status = "cancelled"
    req.resolved_at = datetime.now(timezone.utc)
    db.add(
        OperationRecord(
            user_id=current_user.id,
            tenant_id=current_user.tenant_id,
            op_type="review_cancel",
            input_summary=doc.title[:200] if doc.title else None,
            result_summary="撤回送审，本轮批阅作废",
            metadata_={"document_id": str(doc_id), "review_request_id": str(req_id)},
        )
    )
    await db.commit()
    return {"ok": True}


@router.post("/documents/{doc_id}/review-requests/{req_id}/submit", response_model=ReviewRequestOut)
async def submit_review(
    doc_id: uuid.UUID,
    req_id: uuid.UUID,
    body: ReviewSubmit,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_permission(DOC_EDIT)),
):
    """提交批阅：有实质修订则落 track 版本（parent=基线），与基线一致视为已阅无修订"""
    await _check_doc_access(doc_id, current_user, db)
    req = await _get_review(req_id, doc_id, db)
    if req.reviewer_id != current_user.id:
        raise HTTPException(403, "仅批阅人可提交")
    if req.status != "pending":
        raise HTTPException(409, "送审已撤回或状态已变更")

    doc = await db.get(Document, doc_id)
    track_version = None
    if body.content_html is not None:
        # 修订稿落 track 版本前，与 send_review/save_content 同一套段落权限校验：
        # 协同副本（非 excel）必须先过 changed 块授权校验，堵住"借提交批阅写
        # track_version 绕过 save_content 校验"的同构旁路。
        from app.services.block_permission_service import (
            needs_block_validation,
            validate_changed_blocks_writable,
        )

        if needs_block_validation(doc):
            await validate_changed_blocks_writable(db, doc, current_user, body.content_html)
        baseline = await db.get(DocumentVersion, req.baseline_version_id) if req.baseline_version_id else None
        if not baseline or baseline.content_html != body.content_html:
            # 提交内容覆盖本轮修订稿：同轮始终只有一个 track 版本
            track_version = await get_round_track_version(req, db)
            if track_version:
                track_version.content_html = body.content_html
                track_version.title = doc.title
            else:
                service = VersionService(db)
                track_version = await service.create_version(
                    document_id=doc_id,
                    content_html=body.content_html,
                    title=doc.title,
                    change_type="track_save",
                    version_type="track",
                    parent_version_id=req.baseline_version_id,
                )
            req.track_version_id = track_version.id

    req.status = "submitted"
    db.add(
        OperationRecord(
            user_id=current_user.id,
            tenant_id=current_user.tenant_id,
            op_type="review_submit",
            input_summary=doc.title[:200] if doc.title else None,
            result_summary=(
                f"提交批阅，修订稿 v{track_version.version_number}" if track_version else "提交批阅（已阅无修订）"
            ),
            metadata_={
                "document_id": str(doc_id),
                "review_request_id": str(req_id),
                "track_version_number": track_version.version_number if track_version else None,
            },
        )
    )
    await db.commit()
    await db.refresh(req)
    return await _serialize_review(req, db)


@router.get("/reviews/my-pending", response_model=list[PendingReviewOut])
async def my_pending_reviews(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_permission(DOC_EDIT)),
):
    """待我批阅列表（跨文档，pending 且 reviewer=me）"""
    result = await db.execute(
        select(ReviewRequest, Document.title)
        .join(Document, ReviewRequest.document_id == Document.id)
        .where(ReviewRequest.reviewer_id == current_user.id, ReviewRequest.status == "pending")
        .order_by(ReviewRequest.created_at.desc())
    )
    rows = result.all()
    requester_ids = {req.requester_id for req, _ in rows}
    names: dict[str, str] = {}
    if requester_ids:
        name_result = await db.execute(
            select(User.id, User.display_name, User.username).where(User.id.in_(requester_ids))
        )
        names = {str(user_id): display_name or username for user_id, display_name, username in name_result.all()}
    return [
        {
            "id": req.id,
            "document_id": req.document_id,
            "document_title": title,
            "requester_id": req.requester_id,
            "requester_name": names.get(str(req.requester_id)),
            "message": req.message,
            "created_at": req.created_at,
        }
        for req, title in rows
    ]
