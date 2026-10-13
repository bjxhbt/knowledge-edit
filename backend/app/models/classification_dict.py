from __future__ import annotations

from sqlalchemy import Boolean, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TimestampMixin


class ClassificationDict(TimestampMixin, Base):
    """知识库分类字典表，统一管理顶部分类、文章子类型、主题大类、主题小类"""

    __tablename__ = "classification_dict"
    __table_args__ = (
        UniqueConstraint("dict_type", "label", name="uq_classification_dict_type_label"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)

    # 字典类型: tab_category / article_type / topic_category / topic_tag
    dict_type: Mapped[str] = mapped_column(String(32), nullable=False, index=True)

    # 显示值
    label: Mapped[str] = mapped_column(String(128), nullable=False)

    # 描述说明（给 AI 做 prompt 和给用户做 tooltip）
    description: Mapped[str | None] = mapped_column(Text, nullable=True)

    # 父级 ID（仅 article_type 指向 tab_category，topic_tag 指向 topic_category）
    parent_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("classification_dict.id"), nullable=True, index=True
    )

    # 排序权重
    sort_order: Mapped[int] = mapped_column(Integer, default=0)

    # 启用/停用
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, index=True)

    # 逻辑删除
    is_deleted: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
