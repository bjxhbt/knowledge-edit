from __future__ import annotations

import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import exists, select
from sqlalchemy.orm import aliased
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import get_db, require_permission, tenant_scope
from app.core.permissions import DOC_EDIT
from app.models.document import Document
from app.models.document_version import DocumentVersion
from app.models.document_collaborator import DocumentCollaborator
from app.models.operation_record import OperationRecord
from app.models.user import User
from app.schemas.review import TrackItemResolve
from app.schemas.version import VersionCompareRequest, VersionDetailOut, VersionOut
from app.services.version_service import VersionService

router = APIRouter()


def _accept_tracked_html(html: str) -> str:
    """Resolve custom Tiptap track marks into clean working HTML."""
    from bs4 import BeautifulSoup

    soup = BeautifulSoup(html, "html.parser")
    for node in soup.select('[data-track-change="deleted"], del'):
        node.decompose()
    for node in soup.select('[data-track-change="inserted"], ins'):
        node.unwrap()
    # 格式修订（restyled）接受时仅脱壳：新格式保留在行内样式里
    for node in soup.select('[data-track-change="restyled"]'):
        node.unwrap()
    # 批注锚点随轮次闭环从工作稿剥离
    return str(soup)


def _strip_comment_anchors(html: str) -> str:
    """仅剥离批注锚点（拒绝修订时工作稿内容不变，但锚点同样随轮次清理）"""
    from bs4 import BeautifulSoup

    soup = BeautifulSoup(html, "html.parser")
    anchors = soup.select("span[data-comment-id]")
    if not anchors:
        return html
    for node in anchors:
        node.unwrap()
    return str(soup)


def _has_track_changes(html: str) -> bool:
    """判断修订稿中是否仍存在未处理的留痕。"""
    from bs4 import BeautifulSoup

    return bool(BeautifulSoup(html or "", "html.parser").select("[data-track-change]"))


async def _resolve_review_track(doc_id: uuid.UUID, db: AsyncSession):
    """定位待处理的修订稿：优先取活跃 submitted 送审单的 track_version_id；
    无活跃单时回退最新 track 版本（兼容历史数据）。

    返回 (active_review, track_version)；track_version 可为 None（已阅无修订）。
    """
    from app.api.v1.reviews import get_active_review_request

    active_review = await get_active_review_request(doc_id, db)
    if active_review:
        if active_review.status != "submitted":
            raise HTTPException(409, "批阅尚未提交，暂不能处理")
        track_version = None
        if active_review.track_version_id:
            track_version = await db.get(DocumentVersion, active_review.track_version_id)
        return active_review, track_version

    child = aliased(DocumentVersion)
    processed = exists(
        select(1).where(
            child.parent_version_id == DocumentVersion.id,
            child.document_id == DocumentVersion.document_id,
        )
    )
    result = await db.execute(
        select(DocumentVersion)
        .where(
            DocumentVersion.document_id == doc_id,
            DocumentVersion.version_type == "track",
            ~processed,
        )
        .order_by(DocumentVersion.version_number.desc())
        .limit(1)
    )
    track_version = result.scalar_one_or_none()
    if not track_version:
        raise HTTPException(404, "No tracked revision")
    return None, track_version


async def _check_doc_owner(doc_id: uuid.UUID, user: User, db: AsyncSession):
    stmt = select(Document).where(Document.id == doc_id)
    cond = tenant_scope(Document, user)
    if cond is not None:
        stmt = stmt.where(cond)
    result = await db.execute(stmt)
    doc = result.scalar_one_or_none()
    if not doc or doc.user_id != user.id:
        raise HTTPException(404, "文档不存在")


async def _check_doc_access(doc_id: uuid.UUID, user: User, db: AsyncSession):
    """检查当前用户是否可访问文档版本（所有者或协同者）"""
    cond = tenant_scope(Document, user)
    doc_stmt = select(Document).where(Document.id == doc_id)
    if cond is not None:
        doc_stmt = doc_stmt.where(cond)
    result = await db.execute(doc_stmt)
    doc = result.scalar_one_or_none()
    if not doc:
        raise HTTPException(404, "文档不存在")
    if doc.user_id == user.id:
        return

    # 协同者可以查看、预览和对比版本历史，但不能恢复版本。
    # Tier2：经父表 Document join 做租户过滤
    collab_stmt = (
        select(DocumentCollaborator)
        .join(Document, DocumentCollaborator.document_id == Document.id)
        .where(
            DocumentCollaborator.document_id == doc_id,
            DocumentCollaborator.user_id == user.id,
        )
    )
    if cond is not None:
        collab_stmt = collab_stmt.where(cond)
    result = await db.execute(collab_stmt)
    if not result.scalar_one_or_none():
        raise HTTPException(404, "文档不存在")


@router.get("/{doc_id}/versions", response_model=list[VersionOut])
async def list_versions(
    doc_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_permission(DOC_EDIT)),
):
    await _check_doc_access(doc_id, current_user, db)
    service = VersionService(db)
    return await service.list_versions(doc_id)


@router.get("/{doc_id}/versions/{version_number}", response_model=VersionDetailOut)
async def get_version(
    doc_id: uuid.UUID,
    version_number: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_permission(DOC_EDIT)),
):
    await _check_doc_access(doc_id, current_user, db)
    service = VersionService(db)
    version = await service.get_version(doc_id, version_number)
    if not version:
        raise HTTPException(404, "版本不存在")
    return version


@router.post("/{doc_id}/versions/restore/{version_number}")
async def restore_version(
    doc_id: uuid.UUID,
    version_number: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_permission(DOC_EDIT)),
):
    await _check_doc_owner(doc_id, current_user, db)
    service = VersionService(db)
    try:
        doc = await service.restore_version(doc_id, version_number)
    except ValueError as e:
        raise HTTPException(404, str(e))
    return {"ok": True, "title": doc.title}


@router.get("/{doc_id}/track/latest", response_model=VersionDetailOut)
async def get_latest_track_version(
    doc_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_permission(DOC_EDIT)),
):
    await _check_doc_access(doc_id, current_user, db)
    child = aliased(DocumentVersion)
    processed = exists(
        select(1).where(
            child.parent_version_id == DocumentVersion.id,
            child.document_id == DocumentVersion.document_id,
        )
    )
    result = await db.execute(
        select(DocumentVersion)
        .where(
            DocumentVersion.document_id == doc_id,
            DocumentVersion.version_type == "track",
            ~processed,
        )
        .order_by(DocumentVersion.version_number.desc())
        .limit(1)
    )
    version = result.scalar_one_or_none()
    if not version:
        raise HTTPException(404, "No tracked revision")
    return version


@router.post("/{doc_id}/track/accept")
async def accept_latest_track_version(
    doc_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_permission(DOC_EDIT)),
):
    await _check_doc_owner(doc_id, current_user, db)
    active_review, track_version = await _resolve_review_track(doc_id, db)

    doc = await db.get(Document, doc_id)
    if track_version:
        clean_html = _accept_tracked_html(track_version.content_html)
        doc.content_html = clean_html
        await db.commit()

        service = VersionService(db)
        version = await service.create_version(
            document_id=doc_id,
            content_html=clean_html,
            title=doc.title,
            change_type="accept_changes",
            version_type="work",
            parent_version_id=track_version.id,
        )
        result_summary = f"接受修订稿 v{track_version.version_number}，生成工作版本 v{version.version_number}"
        version_number = version.version_number
    else:
        # 已阅无修订：不生成版本，直接闭环本轮
        clean_html = doc.content_html or ""
        result_summary = "批阅已阅无修订，直接完成本轮"
        version_number = None

    if active_review:
        active_review.status = "done"
        active_review.resolved_at = datetime.now(timezone.utc)
    db.add(
        OperationRecord(
            user_id=current_user.id,
            tenant_id=current_user.tenant_id,
            op_type="review_accept",
            input_summary=doc.title[:200] if doc.title else None,
            result_summary=result_summary,
            metadata_={
                "document_id": str(doc_id),
                "track_version_number": track_version.version_number if track_version else None,
                "result_version_number": version_number,
                "review_request_id": str(active_review.id) if active_review else None,
            },
        )
    )
    await db.commit()
    return {"ok": True, "content_html": clean_html, "version_number": version_number}


@router.post("/{doc_id}/track/reject")
async def reject_latest_track_version(
    doc_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_permission(DOC_EDIT)),
):
    """拒绝修订稿：工作稿内容不变（仅剥离批注锚点），生成 reject_changes 处理记录与审计。"""
    await _check_doc_owner(doc_id, current_user, db)
    active_review, track_version = await _resolve_review_track(doc_id, db)

    doc = await db.get(Document, doc_id)
    # 拒绝不采纳修订，但批注锚点同样随轮次闭环清理
    clean_html = doc.content_html or ""

    if track_version:
        # 处理记录保存拒绝时的工作稿原文，parent 指向被拒的 track 版本。
        service = VersionService(db)
        version = await service.create_version(
            document_id=doc_id,
            content_html=clean_html,
            title=doc.title,
            change_type="reject_changes",
            version_type="work",
            parent_version_id=track_version.id,
        )
        result_summary = f"拒绝修订稿 v{track_version.version_number}，工作版本 v{version.version_number} 保持不变"
        version_number = version.version_number
    else:
        # 已阅无修订：无可拒绝内容，直接闭环本轮
        result_summary = "批阅已阅无修订，直接完成本轮"
        version_number = None

    if active_review:
        active_review.status = "done"
        active_review.resolved_at = datetime.now(timezone.utc)
    db.add(
        OperationRecord(
            user_id=current_user.id,
            tenant_id=current_user.tenant_id,
            op_type="review_reject",
            input_summary=doc.title[:200] if doc.title else None,
            result_summary=result_summary,
            metadata_={
                "document_id": str(doc_id),
                "track_version_number": track_version.version_number if track_version else None,
                "result_version_number": version_number,
                "review_request_id": str(active_review.id) if active_review else None,
            },
        )
    )
    await db.commit()
    return {"ok": True, "content_html": clean_html, "version_number": version_number}


@router.post("/{doc_id}/track/resolve-item")
async def resolve_track_item(
    doc_id: uuid.UUID,
    body: TrackItemResolve,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_permission(DOC_EDIT)),
):
    """持久化一次逐条接受/拒绝，并在最后一条处理完时完成本轮审阅。"""
    await _check_doc_owner(doc_id, current_user, db)
    from app.api.v1.reviews import get_active_review_request

    active_review = await get_active_review_request(doc_id, db)
    if not active_review or active_review.status != "submitted":
        raise HTTPException(409, "当前没有可逐条处理的已提交批阅")
    if not active_review.track_version_id:
        raise HTTPException(409, "本轮批阅没有修订稿")
    track_version = await db.get(DocumentVersion, active_review.track_version_id)
    if not track_version:
        raise HTTPException(404, "修订稿不存在")
    if not body.content_html.strip():
        raise HTTPException(422, "修订稿内容不能为空")

    # 每次处理都覆盖同一轮 track 快照，避免逐条操作制造无法追溯的平行版本。
    track_version.content_html = body.content_html
    remaining = _has_track_changes(body.content_html)
    doc = await db.get(Document, doc_id)
    item_op = OperationRecord(
        user_id=current_user.id,
        tenant_id=current_user.tenant_id,
        op_type=f"review_{body.action}_item",
        input_summary=doc.title[:200] if doc and doc.title else None,
        result_summary=("逐条接受修订" if body.action == "accept" else "逐条拒绝修订"),
        metadata_={
            "document_id": str(doc_id),
            "review_request_id": str(active_review.id),
            "track_version_id": str(track_version.id),
            "change_id": body.change_id,
            "remaining_changes": remaining,
        },
    )
    db.add(item_op)
    if remaining:
        await db.commit()
        return {
            "ok": True,
            "completed": False,
            "content_html": body.content_html,
            "version_number": track_version.version_number,
        }

    # 最后一处处理完成：将混合处理后的干净稿落为新的 work 版本并闭环。
    clean_html = _accept_tracked_html(body.content_html)
    doc.content_html = clean_html
    version_service = VersionService(db)
    version = await version_service.create_version(
        document_id=doc_id,
        content_html=clean_html,
        title=doc.title,
        change_type="accept_changes",
        version_type="work",
        parent_version_id=track_version.id,
    )
    active_review.status = "done"
    active_review.resolved_at = datetime.now(timezone.utc)
    db.add(
        OperationRecord(
            user_id=current_user.id,
            tenant_id=current_user.tenant_id,
            op_type="review_accept",
            input_summary=doc.title[:200] if doc.title else None,
            result_summary=f"逐条处理完成，生成工作版本 v{version.version_number}",
            metadata_={
                "document_id": str(doc_id),
                "track_version_number": track_version.version_number,
                "result_version_number": version.version_number,
                "review_request_id": str(active_review.id),
                "resolved_via": "item",
            },
        )
    )
    await db.commit()
    return {
        "ok": True,
        "completed": True,
        "content_html": clean_html,
        "version_number": version.version_number,
    }


@router.post("/{doc_id}/versions/compare")
async def compare_versions(
    doc_id: uuid.UUID,
    body: VersionCompareRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_permission(DOC_EDIT)),
):
    await _check_doc_access(doc_id, current_user, db)
    service = VersionService(db)
    ver_a = await service.get_version(doc_id, body.version_a)
    ver_b = await service.get_version(doc_id, body.version_b)
    if not ver_a or not ver_b:
        raise HTTPException(404, "版本不存在")

    from app.services.diff_service import DiffService

    diff_service = DiffService()
    result = diff_service.diff_html(ver_a.content_html, ver_b.content_html)
    return {
        "version_a": body.version_a,
        "version_b": body.version_b,
        "diffs": result["diffs"],
        "stats": result["stats"],
    }
