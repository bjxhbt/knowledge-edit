from __future__ import annotations

from sqlalchemy import ForeignKey, Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TimestampMixin


class KbChunk(TimestampMixin, Base):
    """知识库分块文本表（混合检索关键词路索引）。

    与 ChromaDB knowledge_base 集合中的 chunk 一一对应（id 同为
    "{article_id}_{i}" / "{article_id}_title"），每行存块原文与
    jieba 预分词结果（空格拼接）。检索时按 tokens 词条命中捞候选、
    应用层 BM25 风格打分；vis_key 下推过滤防越权旁路。

    分词在应用层完成，tokens 列用 PG simple 配置建 GIN 索引
    （to_tsvector('simple', tokens)），无需 zhparser 等中文扩展。
    """

    __tablename__ = "kb_chunk"

    # chunk id："{article_id}_{i}"（正文块）或 "{article_id}_title"（标题块），
    # 与 Chroma chunk id 同格式，融合去重与相邻块扩展按 id 对齐
    id: Mapped[str] = mapped_column(String(128), primary_key=True)
    article_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("gov_article.id", ondelete="CASCADE"), index=True
    )
    # title=标题块 / body=正文块（对应 Chroma metadata 的 chunk_type）
    chunk_type: Mapped[str] = mapped_column(String(8), default="body", server_default="body")
    # 正文块序号（同 Chroma id 后缀）；标题块为 NULL
    chunk_seq: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # 块原文（与写入 Chroma 的 documents 同一份文本）
    content: Mapped[str] = mapped_column(Text)
    # jieba 分词结果，空格拼接（公文文号整串作为不可切分词条）；
    # GIN 索引由 main.py 迁移段显式创建
    tokens: Mapped[str] = mapped_column(Text)
    # 可见范围键：与 Chroma metadata 的 vis_key 同源（compute_vis_key），
    # 关键词路查询按此列过滤，防止关键词路成为越权旁路
    # 索引由下方 __table_args__ 显式声明（勿再加 index=True，会产生同名索引冲突）
    vis_key: Mapped[str] = mapped_column(String(64))

    __table_args__ = (
        # 关键词候选捞取主路径：vis_key 过滤 + 倒排命中，复合索引加速第一跳
        Index("ix_kb_chunk_vis_key", "vis_key"),
    )
