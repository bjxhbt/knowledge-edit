"""送审批阅流程 Schema"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


class PlatformReviewerIn(BaseModel):
    """主平台批阅人（SSO 部门树选人）。userNo=稳定标识(连接键)"""

    userNo: str
    username: str | None = None
    nickname: str | None = None


class ReviewRequestCreate(BaseModel):
    # 批阅人二选一：本地用户 id / 主平台用户（按 userNo 自动建档，与协同选协作人一致）
    reviewer_id: uuid.UUID | None = None
    platform_reviewer: PlatformReviewerIn | None = None
    message: str | None = Field(default=None, max_length=2000)
    # 送审时如有未保存内容，随请求带上，先落一版工作版本再定格基线
    content_html: str | None = None


class ReviewSubmit(BaseModel):
    # 批阅修订稿；缺省或与基线一致视为"已阅无修订"
    content_html: str | None = None


class TrackItemResolve(BaseModel):
    """提交一次逐条修订处理后的修订稿快照。"""
    content_html: str
    action: Literal["accept", "reject"]
    change_id: str | None = None


class ReviewRequestOut(BaseModel):
    id: uuid.UUID
    document_id: uuid.UUID
    requester_id: uuid.UUID
    requester_name: str | None = None
    reviewer_id: uuid.UUID
    reviewer_name: str | None = None
    status: str
    message: str | None
    baseline_version_id: uuid.UUID | None
    track_version_id: uuid.UUID | None
    resolved_at: datetime | None
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class PendingReviewOut(BaseModel):
    """待我批阅列表项（跨文档）"""

    id: uuid.UUID
    document_id: uuid.UUID
    document_title: str
    requester_id: uuid.UUID
    requester_name: str | None = None
    message: str | None
    created_at: datetime
