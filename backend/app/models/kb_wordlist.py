from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import DateTime, Integer, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class KbWordlist(Base):
    """检索词典词表（停用词 / 同义词 / jieba 自定义词统一存储）。

    type 取值：
    - stopword：停用词（查询 + 索引入库两侧过滤）
    - synonym：同义词（仅查询侧扩展，group 内词互为同义）
    - userdict：jieba 自定义词（影响分词本身，freq/pos 为 jieba 词典格式）

    synonym 用 group 字段存同组词：同一 group_id 的多条记录互为同义词。
    version 字段是全表版本号（每次写操作自增），用于进程内缓存失效。
    """
    __tablename__ = "kb_wordlist"

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: uuid.uuid4().hex
    )
    type: Mapped[str] = mapped_column(String(16), nullable=False, index=True)
    term: Mapped[str] = mapped_column(String(128), nullable=False)
    # 同义词分组 id：同组互为同义词；停用词/自定义词恒为空串
    group_id: Mapped[str] = mapped_column(String(36), nullable=False, default="")
    # jieba 自定义词的词频（jieba.load_userdict 格式：word freq pos），
    # 词频越大切出整词概率越高；其他类型恒为 NULL
    freq: Mapped[int | None] = mapped_column(Integer)
    # jieba 自定义词的词性（如 n / nz），其他类型恒为 NULL
    pos: Mapped[str | None] = mapped_column(String(16))
    note: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
