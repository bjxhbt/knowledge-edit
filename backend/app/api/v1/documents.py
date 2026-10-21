"""
文档 CRUD + 协同编辑 API

所有写操作仅文档所有者可执行。协同者可以查看和编辑文档内容。
"""

from __future__ import annotations

import logging
import os
import re
import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, Request, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy import exists, func, select, delete as sa_delete
from sqlalchemy.orm import aliased
from sqlalchemy.orm.attributes import flag_modified
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.reviews import ACTIVE_STATUSES, get_active_review_request, get_round_track_version
from app.core.config import settings
from app.core.deps import enforce_trial_quota, get_db, require_permission, tenant_scope
from app.core.permissions import DOC_EDIT
from app.models.document import Document
from app.models.document_collaborator import DocumentCollaborator
from app.models.document_comment import DocumentComment
from app.models.document_version import DocumentVersion
from app.models.operation_record import OperationRecord
from app.models.user import User
from app.schemas.document import (
    ActiveReviewSummary,
    CollaboratorAddRequest,
    CollaboratorPermissionUpdate,
    CollaboratorOut,
    ContentUpdate,
    DocumentCreate,
    DocumentImportOut,
    DocumentListOut,
    DocumentOut,
    DocumentUpdate,
)

router = APIRouter()

logger = logging.getLogger(__name__)


@router.post("/upload-image")
async def upload_image(file: UploadFile, _user: User = Depends(require_permission(DOC_EDIT))):
    """公文编辑器插图：上传图片，返回可在正文中访问的 URL。"""
    if not file.filename:
        raise HTTPException(400, "文件名不能为空")
    allowed = {"image/png", "image/jpeg",
               "image/gif", "image/webp", "image/bmp"}
    if (file.content_type or "").lower() not in allowed:
        raise HTTPException(400, "仅支持 png/jpg/gif/webp/bmp 图片")
    data = await file.read()
    if not data:
        raise HTTPException(400, "文件内容为空")
    # nginx 侧有 50m 上限，这里收紧到图片合理尺寸：直连后端端口时此处是唯一闸门
    if len(data) > 10 * 1024 * 1024:
        raise HTTPException(413, "图片不能超过 10MB")
    ext = (file.filename.rsplit(".", 1)
           [-1] if "." in file.filename else "png").lower()
    if ext not in ("png", "jpg", "jpeg", "gif", "webp", "bmp"):
        ext = "png"
    images_dir = os.path.join(settings.UPLOAD_DIR, "images")
    os.makedirs(images_dir, exist_ok=True)
    filename = f"{uuid.uuid4().hex}.{ext}"
    with open(os.path.join(images_dir, filename), "wb") as f:
        f.write(data)
    prefix = settings.ASSET_URL_PREFIX or ""
    url = f"{prefix}/uploads/images/{filename}"
    return {"url": url}


# ---- 辅助函数 ----

async def _get_doc_or_404(
    doc_id: uuid.UUID, db: AsyncSession, current_user: User
) -> Document:
    """获取文档或抛出 404（含租户隔离：跨租户文档对非超管不可见，自然落到 404）"""
    stmt = select(Document).where(Document.id == doc_id)
    cond = tenant_scope(Document, current_user)
    if cond is not None:
        stmt = stmt.where(cond)
    result = await db.execute(stmt)
    doc = result.scalar_one_or_none()
    if not doc:
        raise HTTPException(404, "文档不存在")
    return doc


async def _check_owner(
    doc: Document, current_user: User
) -> None:
    """检查当前用户是否为文档所有者，否则抛出 403"""
    if doc.user_id != current_user.id:
        raise HTTPException(403, "仅文档所有者可执行此操作")


async def _check_access(
    doc: Document, current_user: User, db: AsyncSession, *, require_edit: bool = False
) -> None:
    """检查当前用户是否有权限访问文档（所有者 或 协同者）"""
    if doc.user_id == current_user.id:
        return
    # 检查是否为协同者（Tier2：经父表 Document join 做租户过滤）
    stmt = (
        select(DocumentCollaborator)
        .join(Document, DocumentCollaborator.document_id == Document.id)
        .where(
            DocumentCollaborator.document_id == doc.id,
            DocumentCollaborator.user_id == current_user.id,
        )
    )
    cond = tenant_scope(Document, current_user)
    if cond is not None:
        stmt = stmt.where(cond)
    result = await db.execute(stmt)
    collaborator = result.scalar_one_or_none()
    if not collaborator:
        raise HTTPException(404, "文档不存在")
    if require_edit and collaborator.permission != "edit":
        raise HTTPException(403, "当前协作权限为只读")


async def _list_collaborators(
    doc_id: uuid.UUID, db: AsyncSession, current_user: User
) -> list[CollaboratorOut]:
    """查询文档的所有协同者（含用户信息）。Tier2：经父表 Document join 做租户过滤。"""
    stmt = (
        select(DocumentCollaborator, User)
        .join(User, DocumentCollaborator.user_id == User.id)
        .join(Document, DocumentCollaborator.document_id == Document.id)
        .where(DocumentCollaborator.document_id == doc_id)
        .order_by(DocumentCollaborator.added_at)
    )
    cond = tenant_scope(Document, current_user)
    if cond is not None:
        stmt = stmt.where(cond)
    result = await db.execute(stmt)
    rows = result.all()
    return [
        CollaboratorOut(
            user_id=dc.user_id,
            username=user.username,
            display_name=user.display_name,
            permission=dc.permission,
            added_at=dc.added_at,
        )
        for dc, user in rows
    ]


# ---- 文档 CRUD ----

@router.post("/", response_model=DocumentOut)
async def create_document(
    body: DocumentCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_permission(DOC_EDIT)),
    # 体验版文档创建配额（trial 角色计数限次，其他角色直通）。曾漏接致 12 并发全部建成功。
    _quota: None = Depends(enforce_trial_quota("doc")),
):
    doc = Document(
        user_id=current_user.id,
        tenant_id=current_user.tenant_id,
        title=body.title,
        doc_type=body.doc_type,
        template_id=body.template_id,
    )
    db.add(doc)
    await db.commit()
    await db.refresh(doc)
    return doc


@router.get("/", response_model=list[DocumentListOut])
async def list_documents(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_permission(DOC_EDIT)),
):
    """列出当前用户的所有文档（自己创建的 + 被共享的）"""

    # 自己的文档（排除协同副本）。excel 表格文档保留在列表内：前端按 doc_type
    # 路由到单人表格页（/sheet/:id），不再有「word 编辑器打开 excel 污染内容」问题。
    # doc_type 可能为 NULL，裸 != 会把 NULL 行过滤掉，保留无类型旧文档
    own_stmt = (
        select(Document)
        .where(
            Document.user_id == current_user.id,
            Document.source_document_id.is_(None),
            # 协同域直建文档归协同列表（metadata.collab_native=true）
            func.coalesce(Document.metadata_["collab_native"].astext, "false") != "true",
        )
        .order_by(Document.updated_at.desc())
    )
    own_cond = tenant_scope(Document, current_user)
    if own_cond is not None:
        own_stmt = own_stmt.where(own_cond)
    own_result = await db.execute(own_stmt)
    own_docs = own_result.scalars().all()

    # 被共享的文档（排除协同副本，同 own 查询）
    shared_stmt = (
        select(Document)
        .join(DocumentCollaborator, DocumentCollaborator.document_id == Document.id)
        .where(
            DocumentCollaborator.user_id == current_user.id,
            Document.source_document_id.is_(None),
            func.coalesce(Document.metadata_["collab_native"].astext, "false") != "true",
        )
        .order_by(Document.updated_at.desc())
    )
    shared_cond = tenant_scope(Document, current_user)
    if shared_cond is not None:
        shared_stmt = shared_stmt.where(shared_cond)
    shared_result = await db.execute(shared_stmt)
    shared_docs = shared_result.scalars().all()

    # 合并去重（避免自己创建的文档重复出现）
    own_ids = {doc.id for doc in own_docs}
    merged = list(own_docs)
    for doc in shared_docs:
        if doc.id not in own_ids:
            merged.append(doc)

    # 按更新时间倒序排列
    merged.sort(key=lambda d: d.updated_at or d.created_at, reverse=True)

    # 一次性查全部活跃送审单，生成摘要（状态 + 我的角色）
    from app.models.review_request import ReviewRequest

    review_map: dict[uuid.UUID, ActiveReviewSummary] = {}
    if merged:
        rr_result = await db.execute(
            select(ReviewRequest).where(
                ReviewRequest.document_id.in_([d.id for d in merged]),
                ReviewRequest.status.in_(ACTIVE_STATUSES),
            )
        )
        for req in rr_result.scalars():
            role = "none"
            if req.reviewer_id == current_user.id:
                role = "reviewer"
            elif req.requester_id == current_user.id:
                role = "requester"
            review_map[req.document_id] = ActiveReviewSummary(id=req.id, status=req.status, role=role)

    # 查询每个文档的协同者信息
    result = []
    for doc in merged:
        collabs = await _list_collaborators(doc.id, db, current_user)
        result.append(
            DocumentListOut(
                id=doc.id,
                title=doc.title,
                doc_type=doc.doc_type,
                status=doc.status,
                content_html=doc.content_html,
                user_id=doc.user_id,
                template_id=doc.template_id,
                metadata_=doc.metadata_,
                source=doc.source,
                external_id=doc.external_id,
                external_path=doc.external_path,
                created_at=doc.created_at,
                updated_at=doc.updated_at,
                collaborators=collabs,
                is_owner=doc.user_id == current_user.id,
                active_review=review_map.get(doc.id),
            )
        )

    return result


# ---- 用户搜索（协同者选择器用） ----

class UserSearchResult(BaseModel):
    id: uuid.UUID
    username: str
    display_name: str | None


@router.get("/users/search", response_model=list[UserSearchResult])
async def search_users(
    q: str = "",
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_permission(DOC_EDIT)),
):
    """搜索用户（用于协同者选择器），支持按用户名或显示名模糊搜索。

    本地用户目录仅供本地账号（sso_subject 为空）检索协作人；SSO / 协同办公用户
    （sso_subject 非空）走外部平台选人，禁止列出本地内部用户（隔离，防止越权枚举）。
    选人候选始终限定本租户（super_admin 也不例外——协作是租户内行为，跨租户用户
    不是合法候选；超管的跨租户管理走管理端接口，不走选人）。
    """
    # 隔离：SSO/协同办公用户一律不返回本地内部用户（即便直接调本接口）
    if current_user.sso_subject is not None:
        return []
    # 体验版防枚举：选人不允许空/过短查询全列租户用户，通配符不参与匹配——
    # 陌生人必须精确输入目标用户名/昵称片段才可能被搜到。内部部署保持原体验。
    if settings.TRIAL_MODE:
        q = q.replace("%", "").replace("_", "").strip()
        if len(q) < 2:
            return []
    # 公共过滤：活跃、排除自己、仅本地账号、强制本租户（不用 tenant_scope——其对超管
    # 返回 None 即跨租户全可见，会把他租户用户列进选人候选）
    _common = [
        User.is_active == True,
        User.id != current_user.id,
        User.sso_subject.is_(None),  # 本地搜索排除 SSO 占位账号（隔离）
        User.tenant_id == current_user.tenant_id,  # 强制本租户（扁平归属，每用户必属一租户）
        User.discoverable == True,  # 隐私开关：关闭者不出现在协作者选人结果
    ]
    if not q or len(q) < 1:
        # 返回所有活跃用户（排除自己）
        result = await db.execute(
            select(User).where(*_common).order_by(User.username).limit(50)
        )
    else:
        # 模糊搜索
        result = await db.execute(
            select(User)
            .where(*_common, (User.username.ilike(f"%{q}%")) | (User.display_name.ilike(f"%{q}%")))
            .order_by(User.username)
            .limit(50)
        )
    users = result.scalars().all()
    return [
        UserSearchResult(id=u.id, username=u.username,
                         display_name=u.display_name)
        for u in users
    ]


@router.get("/{doc_id}", response_model=DocumentListOut)
async def get_document(
    doc_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_permission(DOC_EDIT)),
):
    doc = await _get_doc_or_404(doc_id, db, current_user)
    await _check_access(doc, current_user, db)

    collabs = await _list_collaborators(doc_id, db, current_user)
    return DocumentListOut(
        id=doc.id,
        title=doc.title,
        doc_type=doc.doc_type,
        status=doc.status,
        content_html=doc.content_html,
        user_id=doc.user_id,
        template_id=doc.template_id,
        metadata_=doc.metadata_,
        source=doc.source,
        external_id=doc.external_id,
        external_path=doc.external_path,
        created_at=doc.created_at,
        updated_at=doc.updated_at,
        collaborators=collabs,
        is_owner=doc.user_id == current_user.id,
    )


@router.patch("/{doc_id}", response_model=DocumentOut)
async def update_document(
    doc_id: uuid.UUID,
    body: DocumentUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_permission(DOC_EDIT)),
):
    doc = await _get_doc_or_404(doc_id, db, current_user)
    # 仅所有者可修改文档元信息
    await _check_owner(doc, current_user)
    # 批阅中禁止修改标题/元信息
    if await get_active_review_request(doc_id, db):
        raise HTTPException(409, "文档批阅中，暂不能修改文档信息，请先完成或撤回送审")

    if body.title is not None:
        doc.title = body.title
    if body.doc_type is not None:
        doc.doc_type = body.doc_type
    if body.status is not None:
        doc.status = body.status
    if body.metadata_ is not None:
        doc.metadata_ = body.metadata_
    await db.commit()
    await db.refresh(doc)
    return doc


@router.put("/{doc_id}/content")
async def save_content(
    doc_id: uuid.UUID,
    body: ContentUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_permission(DOC_EDIT)),
):
    doc = await _get_doc_or_404(doc_id, db, current_user)
    # 所有者和协同者均可保存内容
    await _check_access(doc, current_user, db, require_edit=True)

    # 段落权限服务端校验（word 协同文档）：非 owner/非 super_admin 的提交，
    # changed 块未显式授权则 403。是否校验由服务端按文档类型自行判定
    # （excel 判定放服务端，不信任客户端 flag——曾允许 body 传
    # skip_block_validation=true 跳过，属客户端可控绕过，已移除该字段）。
    from app.services.block_permission_service import (
        needs_block_validation,
        validate_changed_blocks_writable,
    )

    if needs_block_validation(doc):
        await validate_changed_blocks_writable(db, doc, current_user, body.content_html)

    change_type = body.change_type or "manual_save"
    version_type = body.version_type or "work"
    if version_type not in {"work", "track"}:
        raise HTTPException(422, "Unsupported version type")

    # 送审批阅中：pending 阶段送审双方（送审人/批阅人）均可存修订稿（track），其余一律拒绝
    active_review = await get_active_review_request(doc_id, db)
    if active_review:
        if current_user.id not in (active_review.reviewer_id, active_review.requester_id):
            raise HTTPException(409, "文档批阅中，暂不能修改，请等待本轮批阅完成")
        if version_type != "track" or active_review.status != "pending":
            raise HTTPException(409, "批阅中修改请以修订稿留痕保存，工作稿在本轮批阅完成后更新")

    # Keep tracked revisions separate from the clean working document.
    if version_type == "work":
        doc.content_html = body.content_html
        # Excel 协同：Univer 快照随工作稿一并落库（word 不传 content_json）
        if body.content_json is not None:
            doc.content_json = body.content_json
        await db.commit()

    # 非自动保存需要相对“最近版本”判断是否创建快照。
    # 这样即使自动保存已经更新了 documents.content_html，用户手动保存时仍能留下版本节点。
    if body.content_html and change_type != "auto_save":
        from app.services.version_service import VersionService

        version_service = VersionService(db)
        if version_type == "track":
            # 批阅轮内修订稿只保留一份：已有本轮版本则原地覆盖，避免反复保存堆出多个版本
            round_track = await get_round_track_version(active_review, db) if active_review else None
            if round_track:
                round_track.content_html = body.content_html
                round_track.title = doc.title
                await db.commit()
            else:
                await version_service.create_version(
                    document_id=doc_id,
                    content_html=body.content_html,
                    title=doc.title,
                    change_type=change_type,
                    version_type="track",
                    parent_version_id=body.parent_version_id,
                )
        elif change_type in {"auto_checkpoint", "auto_checkpoint_exit"}:
            checkpoint_minutes = 1 if change_type == "auto_checkpoint_exit" else 10
            await version_service.create_version_if_meaningful(
                document_id=doc_id,
                content_html=body.content_html,
                title=doc.title,
                change_type="auto_checkpoint",
                min_interval_minutes=checkpoint_minutes,
                change_summary={"label": "系统自动版本"},
            )
        else:
            await version_service.create_version_if_meaningful(
                document_id=doc_id,
                content_html=body.content_html,
                title=doc.title,
                change_type=change_type,
            )

    return {"ok": True}


# ── 表格文档（doc_type=excel，单人编辑）────────────────────────────
# 内容为 Univer 快照 JSON + xlsx 原件 base64，均存 metadata（与开放 API 表格
# intake 同一存储约定）；无 yjs、无版本链——快照非 HTML，版本服务面向 content_html。

class ExcelDocCreateIn(BaseModel):
    title: str = Field("未命名表格", max_length=200)
    xlsx_base64: str | None = Field(None, max_length=20_000_000, description="导入的 xlsx 原件（base64），空为空白表格")


class ExcelDocSaveIn(BaseModel):
    title: str | None = Field(None, max_length=200)
    content_json: str = Field(..., min_length=2, description="Univer 快照 JSON")
    export_xlsx_base64: str | None = Field(None, max_length=20_000_000, description="前端导出的 xlsx（base64），作为下次打开的原件")


class ExcelDocOut(BaseModel):
    id: uuid.UUID
    title: str
    content_json: str | None = None
    xlsx_base64: str | None = None
    updated_at: datetime | None = None


def _excel_meta(doc: Document) -> dict:
    meta = doc.metadata_ if isinstance(doc.metadata_, dict) else {}
    return meta if isinstance(meta, dict) else {}


def _excel_doc_out(doc: Document) -> ExcelDocOut:
    m = _excel_meta(doc)
    return ExcelDocOut(id=doc.id, title=doc.title, content_json=m.get("content_json"), xlsx_base64=m.get("xlsx_base64"), updated_at=doc.updated_at)


@router.post("/excel", response_model=ExcelDocOut)
async def create_excel_doc(
    body: ExcelDocCreateIn,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_permission(DOC_EDIT)),
    # 体验版表格创建配额：与文档分开计数
    _quota: None = Depends(enforce_trial_quota("sheet")),
):
    """新建表格文档（doc_type=excel）；传 xlsx_base64 即导入原件（前端解析建稿）。"""
    metadata: dict = {}
    if body.xlsx_base64:
        metadata["xlsx_base64"] = body.xlsx_base64
    doc = Document(
        user_id=current_user.id,
        tenant_id=current_user.tenant_id,
        title=body.title,
        doc_type="excel",
        status="draft",
        content_html="",
        metadata_=metadata,
    )
    db.add(doc)
    await db.commit()
    await db.refresh(doc)
    return _excel_doc_out(doc)


@router.get("/{doc_id}/excel", response_model=ExcelDocOut)
async def get_excel_doc(
    doc_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_permission(DOC_EDIT)),
):
    doc = await _get_doc_or_404(doc_id, db, current_user)
    await _check_access(doc, current_user, db)
    return _excel_doc_out(doc)


@router.put("/{doc_id}/excel", response_model=ExcelDocOut)
async def save_excel_doc(
    doc_id: uuid.UUID,
    body: ExcelDocSaveIn,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_permission(DOC_EDIT)),
):
    doc = await _get_doc_or_404(doc_id, db, current_user)
    # 所有者和协同者均可保存（与正文保存同口径）
    await _check_access(doc, current_user, db, require_edit=True)
    if doc.doc_type != "excel":
        raise HTTPException(400, "该文档不是表格类型")
    m = _excel_meta(doc)
    if body.title is not None:
        doc.title = body.title
    m["content_json"] = body.content_json
    if body.export_xlsx_base64 is not None:
        m["xlsx_base64"] = body.export_xlsx_base64
    doc.metadata_ = m
    flag_modified(doc, "metadata_")
    await db.commit()
    await db.refresh(doc)
    return _excel_doc_out(doc)


@router.delete("/{doc_id}")
async def delete_document(
    doc_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_permission(DOC_EDIT)),
):
    doc = await _get_doc_or_404(doc_id, db, current_user)
    # 仅所有者可删除文档
    await _check_owner(doc, current_user)
    # 送审锁定：批阅中禁止删除
    if await get_active_review_request(doc_id, db):
        raise HTTPException(409, "文档批阅中，请先撤回送审再删除")
    await db.delete(doc)
    await db.commit()
    return {"ok": True}


@router.post("/import", response_model=DocumentImportOut)
async def import_docx(
    file: UploadFile,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_permission(DOC_EDIT)),
):
    from app.services.docx_import_service import DocxImportService

    # 读前限流：read(cap+1) 超限即拒绝——此前无上限 await file.read() 全量进内存，
    # 超大文件直接假死。不信任 Content-Length 头（可伪造），按实际读取量判定。
    max_import_bytes = 20 * 1024 * 1024
    content = await file.read(max_import_bytes + 1)
    if len(content) > max_import_bytes:
        raise HTTPException(400, "导入失败：文件超过 20MB 上限，请拆分或压缩文档后重试")
    service = DocxImportService()
    try:
        result = service.convert(content, upload_dir=settings.UPLOAD_DIR)
    except Exception:
        # .doc 老格式/加密包/损坏包根本到不了 python-docx：兜成 400 给前端可提示的
        # detail，而不是 500 裸堆栈。原因进日志，用户只见中文话术。
        logger.exception("docx 导入解析失败: %s", file.filename)
        raise HTTPException(
            400,
            "导入失败：文件无法解析。请确认是有效的 .docx 文档"
            "（暂不支持 .doc 老格式与加密文档，可先用 Word/WPS 另存为 .docx）",
        )

    filename_title = (file.filename or "未命名文档").rsplit(".", 1)[0]

    metadata: dict = {}
    if result.detected_title:
        metadata["doc_title"] = result.detected_title
    if result.format_rules:
        metadata["format_rules"] = result.format_rules
    # 节级页眉页脚/页码版式：前端加载文档时读取 metadata.page_layout 还原
    if result.page_layout:
        metadata["page_layout"] = result.page_layout
    # 原文档页边距：编辑器纸张与导出按原文渲染（视觉保真）
    if result.page_margins:
        metadata["page_margins"] = result.page_margins

    doc = Document(
        user_id=current_user.id,
        tenant_id=current_user.tenant_id,
        title=filename_title,
        content_html=result.html,
        metadata_=metadata if metadata else None,
        source="local",
    )
    db.add(doc)
    await db.commit()
    await db.refresh(doc)

    # 导入基线版本：原始导入稿必须可回溯（v1 = 导入），此后修改/保存才叠加
    # 版本。此前导入不建版本，首次版本是用户改过之后的手动保存，原始内容
    # 一旦被覆盖即永久丢失——版本管理里也永远看不到「刚导入时的样子」。
    from app.services.version_service import VersionService

    await VersionService(db).create_version(
        document_id=doc.id,
        content_html=doc.content_html or "",
        title=doc.title,
        change_type="import",
        change_summary={"label": "导入"},
    )

    return DocumentImportOut(
        id=doc.id,
        title=doc.title,
        doc_type=doc.doc_type,
        status=doc.status,
        content_html=doc.content_html,
        user_id=doc.user_id,
        template_id=doc.template_id,
        metadata_=doc.metadata_,
        source=doc.source,
        created_at=doc.created_at,
        updated_at=doc.updated_at,
        detected_title=result.detected_title,
        compressed_images=result.compressed_images or None,
        conversion_report=result.conversion_report or None,
    )


@router.post("/{doc_id}/export")
async def export_docx(
    doc_id: uuid.UUID,
    request: Request,
    track_changes: bool = Query(False),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_permission(DOC_EDIT)),
):
    from io import BytesIO
    from urllib.parse import quote

    from app.core.watermark import build_watermark_text
    from fastapi.responses import StreamingResponse

    from app.services.docx_export_service import DocxExportService, derive_font_defaults, derive_numbering_formats

    doc = await _get_doc_or_404(doc_id, db, current_user)
    await _check_access(doc, current_user, db)

    content_html = doc.content_html
    if track_changes:
        # 手动修订模式把留痕保存在当前 work 稿；送审模式则把留痕保存在
        # 独立 track 稿。优先使用当前 work 稿，避免导出上一轮历史 track 快照。
        from app.api.v1.versions import _has_track_changes

        if not _has_track_changes(doc.content_html or ""):
            child = aliased(DocumentVersion)
            processed = exists(
                select(1).where(
                    child.parent_version_id == DocumentVersion.id,
                    child.document_id == DocumentVersion.document_id,
                )
            )
            tracked = await db.execute(
                select(DocumentVersion.content_html)
                .where(
                    DocumentVersion.document_id == doc_id,
                    DocumentVersion.version_type == "track",
                    ~processed,
                )
                .order_by(DocumentVersion.version_number.desc())
                .limit(1)
            )
            tracked_html = tracked.scalar_one_or_none()
            if tracked_html:
                content_html = tracked_html

    if not content_html:
        raise HTTPException(404, "文档内容为空")

    # 批注（含作者姓名）随导出一并写入，仅当正文存在对应锚点时才会显示
    from app.api.v1.comments import _serialize_comments

    comments_result = await db.execute(
        select(DocumentComment).where(DocumentComment.document_id ==
                                      doc_id).order_by(DocumentComment.created_at.asc())
    )
    export_comments = await _serialize_comments(list(comments_result.scalars().all()), db)

    _wm = build_watermark_text(current_user, request)
    service = DocxExportService()
    metadata = doc.metadata_ if isinstance(doc.metadata_, dict) else {}
    docx_bytes = service.convert(
        content_html,
        watermark=_wm,
        include_track_changes=track_changes,
        comments=export_comments,
        page_layout=metadata.get("page_layout"),
        page_margins=metadata.get("page_margins"),
        numbering_mode=metadata.get("numbering_mode", "restart"),
        # 编号格式与模板 format_rules 同口径（无编号等选择在 docx 导出生效）
        numbering_formats=derive_numbering_formats(metadata.get("format_rules")),
        # 字体/行距默认同口径：通用写作文档导出跟随其排版模板而非 GB/T 仿宋
        font_defaults=derive_font_defaults(metadata.get("format_rules")),
    )
    buf = BytesIO(docx_bytes)
    filename = f"{doc.title or '文稿'}.docx"
    encoded_filename = quote(filename)

    return StreamingResponse(
        buf,
        media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        headers={
            "Content-Disposition": f"attachment; filename*=UTF-8''{encoded_filename}",
            "Access-Control-Expose-Headers": "Content-Disposition",
        },
    )


class ExportHtmlRequest(BaseModel):
    html: str
    title: str = "公文"
    """来源文档号：提供时按该文档的 page_layout/page_margins/标题编号/format_rules
    导出——比对/校对/查重报告与同一文档主导出口径一致，不再恒出 GB/T 默认版式"""
    doc_id: uuid.UUID | None = None


@router.post("/export-html")
async def export_html_as_docx(
    body: ExportHtmlRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_permission(DOC_EDIT)),
):
    from io import BytesIO
    from urllib.parse import quote

    from app.core.watermark import build_watermark_text
    from fastapi.responses import StreamingResponse

    from app.services.docx_export_service import DocxExportService, derive_font_defaults, derive_numbering_formats

    if not body.html.strip():
        raise HTTPException(400, "HTML 内容不能为空")

    # 比照主 export 端点透传文档级版式 metadata（同一文档两条导出口径一致）
    metadata: dict = {}
    if body.doc_id:
        doc = await _get_doc_or_404(body.doc_id, db, current_user)
        await _check_access(doc, current_user, db)
        metadata = doc.metadata_ if isinstance(doc.metadata_, dict) else {}

    _wm = build_watermark_text(current_user, request)
    service = DocxExportService()
    docx_bytes = service.convert(
        body.html,
        watermark=_wm,
        page_layout=metadata.get("page_layout"),
        page_margins=metadata.get("page_margins"),
        numbering_mode=metadata.get("numbering_mode", "restart"),
        numbering_formats=derive_numbering_formats(metadata.get("format_rules")),
        font_defaults=derive_font_defaults(metadata.get("format_rules")),
    )
    buf = BytesIO(docx_bytes)
    filename = f"{body.title}.docx"
    encoded_filename = quote(filename)

    return StreamingResponse(
        buf,
        media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        headers={
            "Content-Disposition": f"attachment; filename*=UTF-8''{encoded_filename}",
            "Access-Control-Expose-Headers": "Content-Disposition",
        },
    )


class ExportPrintRequest(BaseModel):
    """打印导出（PDF/OFD）请求体：前端把与打印窗口完全一致的全量 HTML
    （打印 CSS + 内容）POST 上来，服务端以同内核 Chromium 渲染 PDF，
    OFD 再由 PDF 文本模式转换——多端「所见即所得」同源口径。"""

    html: str
    title: str = "文稿"
    # 前端页面源（location.origin）：无头渲染注入 <base> 让内容内相对图片地址可解析
    base_url: str = ""


@router.post("/{doc_id}/export.pdf")
async def export_document_pdf(
    doc_id: uuid.UUID,
    body: ExportPrintRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_permission(DOC_EDIT)),
):
    from urllib.parse import quote

    from fastapi.responses import Response

    from app.services.print_pdf_service import html_to_pdf

    doc = await _get_doc_or_404(doc_id, db, current_user)
    await _check_access(doc, current_user, db)
    if not body.html.strip():
        raise HTTPException(400, "打印 HTML 为空")

    pdf = await html_to_pdf(body.html, base_url=body.base_url)
    filename = quote(f"{body.title}.pdf")
    return Response(
        content=pdf,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f"attachment; filename*=UTF-8''{filename}",
            "Access-Control-Expose-Headers": "Content-Disposition",
        },
    )


@router.post("/{doc_id}/export.ofd")
async def export_document_ofd(
    doc_id: uuid.UUID,
    body: ExportPrintRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_permission(DOC_EDIT)),
):
    from urllib.parse import quote

    from fastapi.responses import Response

    from app.services.print_pdf_service import html_to_pdf

    try:
        from app.services.ofd_export_service import count_ofd_images, pdf_to_ofd
    except ImportError:
        # 社区版源码包不含 OFD 模块（PyMuPDF/AGPL 裁除，见 scripts/export_community.py）
        raise HTTPException(501, "OFD 导出在当前版本不可用")

    doc = await _get_doc_or_404(doc_id, db, current_user)
    await _check_access(doc, current_user, db)
    if not body.html.strip():
        raise HTTPException(400, "打印 HTML 为空")

    pdf = await html_to_pdf(body.html, base_url=body.base_url)
    ofd = pdf_to_ofd(pdf, title=body.title)
    filename = quote(f"{body.title}.ofd")
    # 图片已随 PDF 进 OFD（ImageObject）；仅内联图/抽取失败等仍会缺，
    # 按「HTML 图数 − OFD 实落数」差额进响应头，前端据此知情提示。
    html_images = len(re.findall(r"<img\b", body.html, flags=re.IGNORECASE))
    dropped_images = max(0, html_images - count_ofd_images(ofd))
    return Response(
        content=ofd,
        media_type="application/ofd",
        headers={
            "Content-Disposition": f"attachment; filename*=UTF-8''{filename}",
            "X-Ofd-Dropped-Images": str(dropped_images),
            "Access-Control-Expose-Headers": "Content-Disposition, X-Ofd-Dropped-Images",
        },
    )


# ---- 协同编辑 API ----


@router.get("/{doc_id}/collaborators", response_model=list[CollaboratorOut])
async def get_collaborators(
    doc_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_permission(DOC_EDIT)),
):
    """获取文档的所有协同者列表"""
    doc = await _get_doc_or_404(doc_id, db, current_user)
    # 所有者和协同者均可查看协同者列表
    await _check_access(doc, current_user, db)
    return await _list_collaborators(doc_id, db, current_user)


@router.post("/{doc_id}/collaborators")
async def add_collaborators(
    doc_id: uuid.UUID,
    body: CollaboratorAddRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_permission(DOC_EDIT)),
):
    """添加协同者（仅文档所有者可操作）"""
    doc = await _get_doc_or_404(doc_id, db, current_user)
    await _check_owner(doc, current_user)

    added = 0
    added_user_ids: list[str] = []
    for uid_str in body.user_ids:
        try:
            uid = uuid.UUID(uid_str)
        except ValueError:
            continue
        # 不允许添加自己
        if uid == current_user.id:
            continue
        # 检查用户是否存在
        user = await db.get(User, uid)
        if not user:
            continue
        # 仅可邀请同租户用户（防跨租户写入协同者死行——被邀者经父表隔离无法访问）
        if user.tenant_id != doc.tenant_id:
            continue
        # 检查是否已是协同者（Tier2：经父表 Document join 做租户过滤）
        existing_stmt = (
            select(DocumentCollaborator)
            .join(Document, DocumentCollaborator.document_id == Document.id)
            .where(
                DocumentCollaborator.document_id == doc_id,
                DocumentCollaborator.user_id == uid,
            )
        )
        existing_cond = tenant_scope(Document, current_user)
        if existing_cond is not None:
            existing_stmt = existing_stmt.where(existing_cond)
        existing = await db.execute(existing_stmt)
        if existing.scalar_one_or_none():
            continue
        # 添加协同者
        collab = DocumentCollaborator(
            document_id=doc_id,
            user_id=uid,
            permission=body.permission,
            added_by=current_user.id,
        )
        db.add(collab)
        added += 1
        added_user_ids.append(str(uid))

    if added > 0:
        db.add(
            OperationRecord(
                user_id=current_user.id,
                tenant_id=current_user.tenant_id,
                op_type="collab_share_add",
                input_summary=f"添加 {added} 名协同者",
                result_summary="协同分享权限已生效",
                metadata_={
                    "document_id": str(doc_id),
                    "user_ids": added_user_ids,
                    "permission": body.permission,
                },
            )
        )
        await db.commit()

    return {"ok": True, "added": added}


@router.patch("/{doc_id}/collaborators/{user_id}")
async def update_collaborator_permission(
    doc_id: uuid.UUID,
    user_id: uuid.UUID,
    body: CollaboratorPermissionUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_permission(DOC_EDIT)),
):
    """更新协同者权限（仅文档所有者可操作）。"""
    doc = await _get_doc_or_404(doc_id, db, current_user)
    await _check_owner(doc, current_user)
    result = await db.execute(
        select(DocumentCollaborator).where(
            DocumentCollaborator.document_id == doc_id,
            DocumentCollaborator.user_id == user_id,
        )
    )
    collaborator = result.scalar_one_or_none()
    if not collaborator:
        raise HTTPException(404, "协同者不存在")
    active_review = await get_active_review_request(doc_id, db)
    if active_review and active_review.status == "pending" and user_id == active_review.reviewer_id and body.permission == "view":
        raise HTTPException(409, "批阅人正在批阅，暂不能切换为只读")
    collaborator.permission = body.permission
    collaborator.access_updated_at = datetime.now(timezone.utc)
    db.add(
        OperationRecord(
            user_id=current_user.id,
            tenant_id=current_user.tenant_id,
            op_type="collab_share_update",
            input_summary=f"协同者权限改为 {body.permission}",
            result_summary="协同分享权限已更新，已有连接将被重新校验",
            metadata_={
                "document_id": str(doc_id),
                "user_id": str(user_id),
                "permission": body.permission,
            },
        )
    )
    await db.commit()
    return {"ok": True, "permission": body.permission}


@router.delete("/{doc_id}/collaborators/{user_id}")
async def remove_collaborator(
    doc_id: uuid.UUID,
    user_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_permission(DOC_EDIT)),
):
    """移除协同者（仅文档所有者可操作）"""
    doc = await _get_doc_or_404(doc_id, db, current_user)
    await _check_owner(doc, current_user)

    # 待批阅人被移除后将无法提交本轮送审，且 pending 单也无法由所有者直接处理；
    # 先阻止这一操作，要求撤回/提交本轮审阅后再调整分享关系。
    active_review = await get_active_review_request(doc_id, db)
    if active_review and active_review.status == "pending" and user_id == active_review.reviewer_id:
        raise HTTPException(409, "批阅人正在批阅，暂不能移除协作者")

    await db.execute(
        sa_delete(DocumentCollaborator).where(
            DocumentCollaborator.document_id == doc_id,
            DocumentCollaborator.user_id == user_id,
        )
    )
    db.add(
        OperationRecord(
            user_id=current_user.id,
            tenant_id=current_user.tenant_id,
            op_type="collab_share_remove",
            input_summary="移除协同者",
            result_summary="协同分享权限已撤销，已有连接将在轮询后断开",
            metadata_={"document_id": str(doc_id), "user_id": str(user_id)},
        )
    )
    await db.commit()
    return {"ok": True}
