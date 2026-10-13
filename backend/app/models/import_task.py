from __future__ import annotations

from datetime import datetime

from sqlalchemy import Boolean, DateTime, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TimestampMixin


class ImportTask(TimestampMixin, Base):
    """批量导入任务的持久化记录。

    用于解决多 worker 环境下内存字典无法跨进程共享的问题：
    任务状态写入数据库，进度查询/取消/启动均走数据库，不再依赖单 worker 内存。
    大数据（解析后的 rows）仍存临时文件，避免撑大数据库。
    """

    __tablename__ = "import_task"

    # 任务唯一 ID（UUID hex），由上传端点生成
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    # 任务状态：pending | parsing | importing | classifying | syncing | completed | failed | cancelled
    status: Mapped[str] = mapped_column(String(20), default="pending")
    # 当前阶段描述（前端展示用）
    phase: Mapped[str] = mapped_column(String(100), default="")
    # 总行数
    total: Mapped[int] = mapped_column(Integer, default=0)
    # 已处理行数
    processed: Mapped[int] = mapped_column(Integer, default=0)
    # 成功行数
    succeeded: Mapped[int] = mapped_column(Integer, default=0)
    # 失败行数
    failed: Mapped[int] = mapped_column(Integer, default=0)
    # 当前批次 / 总批次数（多 worker 环境下进度查询走数据库，需持久化）
    batch: Mapped[int] = mapped_column(Integer, default=0)
    total_batches: Mapped[int] = mapped_column(Integer, default=0)
    # 全局进度百分比（0~100，后端计算，前端直接展示）
    percent: Mapped[int] = mapped_column(Integer, default=0)
    # 当前正在处理的标题（截断到 200 字符）
    current_title: Mapped[str] = mapped_column(String(200), default="")
    # 错误明细列表，JSON 字符串（每条 {row, title, reason}）
    errors: Mapped[str] = mapped_column(Text, default="[]")
    # 是否为原始数据导入模式（CSV 数据库导出格式，跳过 AI 分类和元数据生成）
    is_raw: Mapped[bool] = mapped_column(Boolean, default=False)
    # 完成时间（含时区，北京时间）
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
