from __future__ import annotations

from datetime import datetime, timedelta
import uuid

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.document import Document
from app.models.document_version import DocumentVersion


class VersionService:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def create_version(
        self,
        document_id: uuid.UUID,
        content_html: str,
        title: str,
        change_type: str = "save",
        change_summary: dict | None = None,
        version_type: str = "work",
        parent_version_id: uuid.UUID | None = None,
        external_version: int | None = None,
    ) -> DocumentVersion:
        # Get next version number
        result = await self.db.execute(
            select(func.coalesce(func.max(DocumentVersion.version_number), 0)).where(
                DocumentVersion.document_id == document_id
            )
        )
        next_version = result.scalar() + 1

        # DocumentVersion 按文档归属租户（tenant_id NOT NULL）：取文档的 tenant_id
        doc = await self.db.get(Document, document_id)
        if not doc:
            raise ValueError("文档不存在")
        version = DocumentVersion(
            document_id=document_id,
            tenant_id=doc.tenant_id,
            version_number=next_version,
            content_html=content_html,
            title=title,
            change_type=change_type,
            change_summary=change_summary,
            version_type=version_type,
            parent_version_id=parent_version_id,
            # 里程碑版本的中台版本号（中台导入/定稿版本记录，供小数版本号展示）
            external_version=external_version,
        )
        self.db.add(version)
        await self.db.commit()
        await self.db.refresh(version)
        return version

    async def get_latest_version(self, document_id: uuid.UUID) -> DocumentVersion | None:
        """获取文档最近一次版本快照"""
        result = await self.db.execute(
            select(DocumentVersion)
            .where(DocumentVersion.document_id == document_id)
            .order_by(DocumentVersion.version_number.desc())
            .limit(1)
        )
        return result.scalar_one_or_none()

    async def create_version_if_meaningful(
        self,
        document_id: uuid.UUID,
        content_html: str,
        title: str,
        change_type: str,
        min_interval_minutes: int | None = None,
        change_summary: dict | None = None,
        version_type: str = "work",
        parent_version_id: uuid.UUID | None = None,
    ) -> DocumentVersion | None:
        """
        仅在内容相对最近版本确实变化时创建版本。

        min_interval_minutes 用于自动里程碑版本限流：
        - None：不限制时间，适合手动保存、AI 生成、导入等明确版本节点。
        - 数字：距离最近版本不足该分钟数时不创建，避免自动版本刷屏。
        """
        latest = await self.get_latest_version(document_id)

        # 特殊处理：最近版本内容一致时无需重复创建版本。
        if latest and latest.content_html == content_html:
            return None

        # 特殊处理：自动里程碑版本需要按时间窗口限流。
        if latest and min_interval_minutes is not None:
            latest_created_at = latest.created_at
            if latest_created_at and datetime.now() - latest_created_at < timedelta(minutes=min_interval_minutes):
                return None

        return await self.create_version(
            document_id=document_id,
            content_html=content_html,
            title=title,
            change_type=change_type,
            change_summary=change_summary,
            version_type=version_type,
            parent_version_id=parent_version_id,
        )

    async def list_versions(self, document_id: uuid.UUID) -> list[DocumentVersion]:
        result = await self.db.execute(
            select(DocumentVersion)
            .where(DocumentVersion.document_id == document_id)
            .order_by(DocumentVersion.version_number.desc())
        )
        return list(result.scalars().all())

    async def get_version(
        self, document_id: uuid.UUID, version_number: int
    ) -> DocumentVersion | None:
        result = await self.db.execute(
            select(DocumentVersion).where(
                DocumentVersion.document_id == document_id,
                DocumentVersion.version_number == version_number,
            )
        )
        return result.scalar_one_or_none()

    async def restore_version(
        self, document_id: uuid.UUID, version_number: int
    ) -> Document:
        # Get the target version
        version = await self.get_version(document_id, version_number)
        if not version:
            raise ValueError(f"版本 {version_number} 不存在")

        # Get the current document
        doc = await self.db.get(Document, document_id)
        if not doc:
            raise ValueError("文档不存在")

        # Snapshot current state before restoring
        await self.create_version(
            document_id=document_id,
            content_html=doc.content_html or "",
            title=doc.title,
            change_type="restore",
            change_summary={"restored_from": version_number},
        )

        # Restore content
        doc.content_html = version.content_html
        doc.title = version.title
        await self.db.commit()
        await self.db.refresh(doc)
        return doc
