from __future__ import annotations

import uuid
from datetime import datetime
from typing import Literal

from pydantic import AliasChoices, BaseModel, Field


class DocumentCreate(BaseModel):
    title: str
    doc_type: str | None = None
    template_id: uuid.UUID | None = None


class DocumentUpdate(BaseModel):
    title: str | None = None
    doc_type: str | None = None
    status: str | None = None
    content_html: str | None = None
    metadata_: dict | None = Field(None, alias="metadata")


class DocumentOut(BaseModel):
    id: uuid.UUID
    title: str
    doc_type: str | None
    status: str
    content_html: str | None
    user_id: uuid.UUID | None = None  # 文档所有者 ID
    template_id: uuid.UUID | None
    source_document_id: uuid.UUID | None = None
    # 来源标记：docassist=文档中台导入 / local=本地导入 / manual=新建；中台导入附路径展示
    source: str = "manual"
    external_id: str | None = None
    external_path: str | None = None
    metadata_: dict | None = Field(
        None,
        validation_alias=AliasChoices("metadata_", "metadata"),
        serialization_alias="metadata",
    )
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True, "populate_by_name": True}


# ---- 协同编辑 Schemas ----


class CollaboratorAddRequest(BaseModel):
    """添加协同者请求 — 用户 ID 列表及统一权限"""
    user_ids: list[str]  # UUID 字符串列表
    permission: Literal["view", "edit"] = "edit"


class CollaboratorPermissionUpdate(BaseModel):
    """更新单个协同者权限。"""
    permission: Literal["view", "edit"]


class CollaboratorOut(BaseModel):
    """协同者信息"""
    user_id: uuid.UUID
    username: str
    display_name: str | None
    permission: str
    added_at: datetime


class ActiveReviewSummary(BaseModel):
    """文档列表用活跃送审单摘要：状态 + 我在本单中的角色"""
    id: uuid.UUID
    status: str  # pending/submitted
    role: str  # requester/reviewer/none


class DocumentListOut(DocumentOut):
    """文档列表项 — 额外包含协同者数量、是否共享等信息"""
    collaborators: list[CollaboratorOut] = []
    is_owner: bool = True  # 当前用户是否为文档所有者
    owner_name: str | None = None  # 文档所属人显示名称
    active_review: ActiveReviewSummary | None = None  # 活跃送审单摘要（无则 None）
    can_finalize: bool = False  # 文档中台协同副本且当前用户为创建人：可定稿回传


class ContentUpdate(BaseModel):
    content_html: str
    change_type: str | None = None
    version_type: str | None = None
    parent_version_id: uuid.UUID | None = None
    content_json: dict | None = None  # Excel 协同：Univer 快照（word 不传）


class DocumentImportOut(DocumentOut):
    detected_title: str | None = None
    compressed_images: list[str] | None = None
    # 知情降级提示：导入时未保留的物件清单（文本框/脚注/目录域…），空/None = 无损失
    conversion_report: list[str] | None = None


# ---- 协同办公 Schemas ----


class CollabImportRequest(BaseModel):
    """从公文编辑器导入文档到协同办公"""
    source_document_id: uuid.UUID


class CollabSaveBackRequest(BaseModel):
    """将协同结果保存回原文档"""
    content_html: str


class CollabSaveAsMyDocumentRequest(BaseModel):
    """将协同文档保存为当前用户自己的协同副本"""
    title: str | None = None
    content_html: str


class CollabDocumentCreateRequest(BaseModel):
    """协同域直接新建文档（excel 无个人编辑器，只能从协同域建）"""
    title: str
    doc_type: Literal["word", "excel"] = "word"
