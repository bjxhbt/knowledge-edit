from __future__ import annotations

import re
import time
import uuid

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import get_db, require_permission, tenant_scope
from app.core.permissions import COMPARE_USE
from app.models.operation_record import OperationRecord
from app.models.user import User
from app.services.diff_service import DiffService

router = APIRouter()


class CompareRequest(BaseModel):
    text_a: str
    text_b: str


class DocumentSource(BaseModel):
    doc_id: uuid.UUID
    version_number: int | None = None


class CompareDocumentsRequest(BaseModel):
    source_a: DocumentSource
    source_b: DocumentSource


def _strip_html(html: str) -> str:
    """Remove HTML tags and return plain text."""
    return re.sub(r"<[^>]+>", "", html).strip()


@router.post("/")
async def compare_documents(
    body: CompareRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_permission(COMPARE_USE)),
):
    """Compare two texts and return block-level HTML diff results."""
    start = time.time()
    diff_service = DiffService()
    result_data = diff_service.diff_html(body.text_a, body.text_b)
    duration = time.time() - start

    record = OperationRecord(
        user_id=current_user.id,
        tenant_id=current_user.tenant_id,
        op_type="compare",
        input_summary=_strip_html(body.text_a)[:200],
        metadata_={
            "text_a": body.text_a,
            "text_b": body.text_b,
            "result": result_data,
            "duration_seconds": round(duration, 2),
        },
    )
    db.add(record)
    await db.commit()

    return result_data


@router.post("/documents")
async def compare_stored_documents(
    body: CompareDocumentsRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_permission(COMPARE_USE)),
):
    """Compare two stored documents (optionally specific versions)."""
    from app.models.document import Document
    from app.services.version_service import VersionService

    version_service = VersionService(db)

    # 按文档 id 取文档并施加租户过滤（super_admin 不过滤）；跨租户自然查不到→沿用 404
    async def _fetch_doc(doc_id: uuid.UUID) -> Document | None:
        stmt = select(Document).where(Document.id == doc_id)
        cond = tenant_scope(Document, current_user)
        if cond is not None:
            stmt = stmt.where(cond)
        doc = (await db.execute(stmt)).scalar_one_or_none()
        if doc is None:
            return None
        # 同租户横向保护：仅所有者或协同者可读（防凭 doc_id 读取他人文档/历史版本）
        if doc.user_id == current_user.id:
            return doc
        from app.models.document_collaborator import DocumentCollaborator

        got = (
            await db.execute(
                select(DocumentCollaborator.id).where(
                    DocumentCollaborator.document_id == doc.id,
                    DocumentCollaborator.user_id == current_user.id,
                )
            )
        ).scalar_one_or_none()
        return doc if got else None

    # Get content for source A
    if body.source_a.version_number is not None:
        # 先校验文档租户归属（super_admin 不过滤；跨租户自然 404），再取版本内容，杜绝跨租户读历史版本
        if not await _fetch_doc(body.source_a.doc_id):
            raise HTTPException(404, "文档 A 不存在")
        ver = await version_service.get_version(body.source_a.doc_id, body.source_a.version_number)
        if not ver:
            raise HTTPException(404, f"文档 A 的版本 {body.source_a.version_number} 不存在")
        html_a = ver.content_html
    else:
        doc = await _fetch_doc(body.source_a.doc_id)
        if not doc:
            raise HTTPException(404, "文档 A 不存在")
        html_a = doc.content_html or ""

    # Get content for source B
    if body.source_b.version_number is not None:
        if not await _fetch_doc(body.source_b.doc_id):
            raise HTTPException(404, "文档 B 不存在")
        ver = await version_service.get_version(body.source_b.doc_id, body.source_b.version_number)
        if not ver:
            raise HTTPException(404, f"文档 B 的版本 {body.source_b.version_number} 不存在")
        html_b = ver.content_html
    else:
        doc = await _fetch_doc(body.source_b.doc_id)
        if not doc:
            raise HTTPException(404, "文档 B 不存在")
        html_b = doc.content_html or ""

    start = time.time()
    diff_service = DiffService()
    result_data = diff_service.diff_html(html_a, html_b)
    duration = time.time() - start

    record = OperationRecord(
        user_id=current_user.id,
        tenant_id=current_user.tenant_id,
        op_type="compare",
        input_summary=_strip_html(html_a)[:200],
        metadata_={
            "text_a": html_a[:5000],
            "text_b": html_b[:5000],
            "source_a": {"doc_id": str(body.source_a.doc_id), "version_number": body.source_a.version_number},
            "source_b": {"doc_id": str(body.source_b.doc_id), "version_number": body.source_b.version_number},
            "result": result_data,
            "duration_seconds": round(duration, 2),
        },
    )
    db.add(record)
    await db.commit()

    return result_data
