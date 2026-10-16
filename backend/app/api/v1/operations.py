from __future__ import annotations

import datetime
import uuid

from fastapi import APIRouter, Depends, Header, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import select, func, cast, Integer, Float
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.deps import get_current_user, get_db, require_permission, tenant_scope
from app.core.permissions import LOG_VIEW
from app.models.document import Document
from app.models.operation_record import OperationRecord
from app.models.user import User

router = APIRouter()


@router.get("/statistics")
async def get_statistics(
    start_date: str | None = None,
    end_date: str | None = None,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Aggregate operation statistics from JSONB metadata."""
    base_where = [
        OperationRecord.user_id == current_user.id,
    ]
    if start_date:
        base_where.append(OperationRecord.created_at >= datetime.date.fromisoformat(start_date))
    if end_date:
        base_where.append(OperationRecord.created_at < datetime.date.fromisoformat(end_date) + datetime.timedelta(days=1))

    # Summary by type（不过滤 token_usage，统计所有操作类型）
    type_q = (
        select(
            OperationRecord.op_type,
            func.count().label("count"),
            func.coalesce(
                func.sum(
                    cast(OperationRecord.metadata_["token_usage"]["total_tokens"].as_string(), Integer)
                ), 0
            ).label("total_tokens"),
            func.coalesce(
                func.avg(
                    cast(OperationRecord.metadata_["duration_seconds"].as_string(), Float)
                ), 0
            ).label("avg_duration"),
        )
        .where(*base_where)
        .group_by(OperationRecord.op_type)
    )
    type_result = await db.execute(type_q)
    by_type = {}
    total_ops = 0
    total_tokens = 0
    for row in type_result:
        by_type[row.op_type] = {
            "count": row.count,
            "total_tokens": row.total_tokens,
            "avg_duration": round(float(row.avg_duration), 1) if row.avg_duration else 0,
        }
        total_ops += row.count
        total_tokens += row.total_tokens

    # Daily trend (last 30 days)
    trend_q = (
        select(
            func.date_trunc("day", OperationRecord.created_at).label("day"),
            func.count().label("count"),
            func.coalesce(
                func.sum(
                    cast(OperationRecord.metadata_["token_usage"]["total_tokens"].as_string(), Integer)
                ), 0
            ).label("tokens"),
        )
        .where(*base_where)
        .group_by("day")
        .order_by("day")
    )
    trend_result = await db.execute(trend_q)
    daily_trend = [
        {
            "date": row.day.strftime("%Y-%m-%d") if row.day else "",
            "count": row.count,
            "tokens": row.tokens,
        }
        for row in trend_result
    ]

    # Today's count
    today = datetime.date.today()
    today_q = (
        select(func.count())
        .where(
            OperationRecord.user_id == current_user.id,
            func.date(OperationRecord.created_at) == today,
        )
    )
    today_result = await db.execute(today_q)
    today_count = today_result.scalar() or 0

    return {
        "summary": {
            "total_operations": total_ops,
            "total_tokens": total_tokens,
            "today_operations": today_count,
        },
        "by_type": by_type,
        "daily_trend": daily_trend,
    }


@router.get("/dashboard")
async def get_dashboard(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """系统首页全局统计数据（所有登录用户可用）"""
    today = datetime.date.today()

    # 文档总数
    doc_count_q = select(func.count()).select_from(Document)
    _doc_cond = tenant_scope(Document, current_user)
    if _doc_cond is not None:
        doc_count_q = doc_count_q.where(_doc_cond)
    doc_count = (await db.execute(doc_count_q)).scalar() or 0

    # 知识库文章数（is_deleted=False）
    from app.models.gov_article import GovArticle
    article_count_q = select(func.count()).select_from(GovArticle).where(GovArticle.is_deleted == False)  # noqa: E712
    article_count = (await db.execute(article_count_q)).scalar() or 0

    # 活跃用户数（近 30 天有操作记录的去重用户，即月活 MAU；
    # 不再用 User.is_active —— 那是账号启用状态，不反映真实活跃度）
    _op_cond = tenant_scope(OperationRecord, current_user)
    active_since = today - datetime.timedelta(days=30)
    active_user_q = select(func.count(func.distinct(OperationRecord.user_id))).where(
        func.date(OperationRecord.created_at) >= active_since,
    )
    if _op_cond is not None:
        active_user_q = active_user_q.where(_op_cond)
    active_user_count = (await db.execute(active_user_q)).scalar() or 0

    # 全部 AI 操作数
    op_count_q = select(func.count()).select_from(OperationRecord)
    if _op_cond is not None:
        op_count_q = op_count_q.where(_op_cond)
    op_count = (await db.execute(op_count_q)).scalar() or 0

    # 全部 Token 消耗
    token_q = select(
        func.coalesce(
            func.sum(
                cast(OperationRecord.metadata_["token_usage"]["total_tokens"].as_string(), Integer)
            ), 0
        )
    )
    if _op_cond is not None:
        token_q = token_q.where(_op_cond)
    total_tokens = (await db.execute(token_q)).scalar() or 0

    # 今日操作数
    today_q = select(func.count()).select_from(OperationRecord).where(
        func.date(OperationRecord.created_at) == today,
    )
    if _op_cond is not None:
        today_q = today_q.where(_op_cond)
    today_count = (await db.execute(today_q)).scalar() or 0

    return {
        "total_documents": doc_count,
        "total_articles": article_count,
        "total_users": active_user_count,
        "total_operations": op_count,
        "total_tokens": total_tokens,
        "today_operations": today_count,
    }


# 操作类型 → 中文标签（未知类型回退原值）
_OP_TYPE_LABELS = {
    "full_rewrite": "全文改写",
    "local_rewrite": "局部改写",
    "local_continue": "局部续写",
    "proofread": "通用校对",
    "proofread_correct": "专业校对",
    "compare": "比对",
    "plagiarism": "查重",
    "chat": "聊天",
    "search": "搜索",
    "collab_save": "协同保存",
}


def _label_op_type(op_type: str) -> str:
    return _OP_TYPE_LABELS.get(op_type, op_type)


@router.get("/public-stats")
async def get_public_stats(
    db: AsyncSession = Depends(get_db),
    x_stats_key: str | None = Header(None, alias="X-Stats-Key"),
    key: str | None = Query(None),
):
    """对外公开统计接口（供新2协同办公调用）：共享密钥校验，无用户登录态要求。

    密钥优先读请求头 X-Stats-Key（避免进访问日志/Referer），兼容旧 query ?key=。
    返回带中文标签的全量统计：核心指标(metrics) + 按操作类型分布(by_type) + 近7天趋势(daily_trend，每天含提问数/操作数/token消耗，无数据天补零)。
    """
    eff_key = x_stats_key or key
    if not settings.STATS_SHARED_KEY or eff_key != settings.STATS_SHARED_KEY:
        raise HTTPException(403, "无权访问统计接口")
    today = datetime.date.today()

    # 文档总数
    doc_count = (await db.execute(select(func.count()).select_from(Document))).scalar() or 0

    # 知识库文章数（未删除）
    from app.models.gov_article import GovArticle

    article_count = (
        await db.execute(
            select(func.count())
            .select_from(GovArticle)
            .where(GovArticle.is_deleted == False)  # noqa: E712
        )
    ).scalar() or 0

    # 注册用户数（启用账号）
    total_users = (
        await db.execute(
            select(func.count()).select_from(User).where(User.is_active == True)  # noqa: E712
        )
    ).scalar() or 0

    # 近30天活跃用户（MAU）
    active_since = today - datetime.timedelta(days=30)
    active_users_30d = (
        await db.execute(
            select(func.count(func.distinct(OperationRecord.user_id))).where(
                func.date(OperationRecord.created_at) >= active_since,
            )
        )
    ).scalar() or 0

    # 全部 AI 操作数
    total_operations = (
        await db.execute(select(func.count()).select_from(OperationRecord))
    ).scalar() or 0

    # 今日操作数
    today_operations = (
        await db.execute(
            select(func.count())
            .select_from(OperationRecord)
            .where(func.date(OperationRecord.created_at) == today)
        )
    ).scalar() or 0

    # Token 总消耗
    total_tokens = (
        await db.execute(
            select(
                func.coalesce(
                    func.sum(
                        cast(
                            OperationRecord.metadata_["token_usage"]["total_tokens"].as_string(),
                            Integer,
                        )
                    ),
                    0,
                )
            )
        )
    ).scalar() or 0

    metrics = [
        {"key": "total_documents", "label": "公文总数", "value": doc_count, "unit": "篇"},
        {"key": "total_articles", "label": "知识库文章", "value": article_count, "unit": "篇"},
        {"key": "total_users", "label": "注册用户数", "value": total_users, "unit": "人"},
        {"key": "active_users_30d", "label": "近30天活跃用户", "value": active_users_30d, "unit": "人"},
        {"key": "total_operations", "label": "AI操作总数", "value": total_operations, "unit": "次"},
        {"key": "today_operations", "label": "今日操作数", "value": today_operations, "unit": "次"},
        {"key": "total_tokens", "label": "Token总消耗", "value": total_tokens, "unit": ""},
    ]

    # 按操作类型分布
    type_q = (
        select(
            OperationRecord.op_type,
            func.count().label("count"),
            func.coalesce(
                func.sum(
                    cast(
                        OperationRecord.metadata_["token_usage"]["total_tokens"].as_string(),
                        Integer,
                    )
                ),
                0,
            ).label("tokens"),
        )
        .group_by(OperationRecord.op_type)
    )
    type_result = await db.execute(type_q)
    by_type = [
        {
            "op_type": row.op_type,
            "label": _label_op_type(row.op_type),
            "count": row.count,
            "tokens": row.tokens,
        }
        for row in type_result
    ]

    # 近7天趋势（含今天共7天，无数据天补零）
    seven_days_ago = today - datetime.timedelta(days=6)
    trend_q = (
        select(
            func.date_trunc("day", OperationRecord.created_at).label("day"),
            func.count().label("operations"),
            func.count()
            .filter(OperationRecord.op_type.in_(["chat", "search"]))
            .label("questions"),
            func.coalesce(
                func.sum(
                    cast(
                        OperationRecord.metadata_["token_usage"]["total_tokens"].as_string(),
                        Integer,
                    )
                ),
                0,
            ).label("tokens"),
        )
        .where(func.date(OperationRecord.created_at) >= seven_days_ago)
        .group_by("day")
        .order_by("day")
    )
    trend_result = await db.execute(trend_q)
    daily_map = {}
    for row in trend_result:
        date_str = row.day.strftime("%Y-%m-%d") if row.day else ""
        daily_map[date_str] = row
    daily_trend = []
    for i in range(6, -1, -1):
        date_str = (today - datetime.timedelta(days=i)).strftime("%Y-%m-%d")
        row = daily_map.get(date_str)
        daily_trend.append(
            {
                "date": date_str,
                "questions": row.questions if row else 0,
                "operations": row.operations if row else 0,
                "tokens": row.tokens if row else 0,
            }
        )

    return {"metrics": metrics, "by_type": by_type, "daily_trend": daily_trend}


@router.get("/")
async def list_operations(
    op_type: str | None = None,
    limit: int = 20,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """List operation records for the current user."""
    query = (
        select(OperationRecord)
        .where(OperationRecord.user_id == current_user.id)
        .order_by(OperationRecord.created_at.desc())
        .limit(limit)
    )
    _tcond = tenant_scope(OperationRecord, current_user)
    if _tcond is not None:
        query = query.where(_tcond)
    if op_type:
        types = [t.strip() for t in op_type.split(",") if t.strip()]
        if len(types) == 1:
            query = query.where(OperationRecord.op_type == types[0])
        elif types:
            query = query.where(OperationRecord.op_type.in_(types))

    result = await db.execute(query)
    records = result.scalars().all()
    return {
        "data": [
            {
                "id": str(r.id),
                "op_type": r.op_type,
                "input_summary": r.input_summary,
                "result_summary": r.result_summary,
                "metadata_": r.metadata_,
                "created_at": r.created_at.isoformat() if r.created_at else None,
            }
            for r in records
        ]
    }


# ---------------------------------------------------------------------------
# Admin endpoints — must be registered before /{record_id} to avoid path clash
# ---------------------------------------------------------------------------


@router.get("/admin/statistics")
async def get_admin_statistics(
    start_date: str | None = None,
    end_date: str | None = None,
    db: AsyncSession = Depends(get_db),
    _admin: User = Depends(require_permission(LOG_VIEW)),
):
    """Aggregate operation statistics across ALL users (admin only)."""
    base_where: list = [
        OperationRecord.metadata_["token_usage"]["total_tokens"].as_string() != None,  # noqa: E711
    ]
    _tcond = tenant_scope(OperationRecord, _admin)
    if _tcond is not None:
        base_where.append(_tcond)
    if start_date:
        base_where.append(OperationRecord.created_at >= datetime.date.fromisoformat(start_date))
    if end_date:
        base_where.append(
            OperationRecord.created_at
            < datetime.date.fromisoformat(end_date) + datetime.timedelta(days=1)
        )

    type_q = (
        select(
            OperationRecord.op_type,
            func.count().label("count"),
            func.coalesce(
                func.sum(
                    cast(OperationRecord.metadata_["token_usage"]["total_tokens"].as_string(), Integer)
                ),
                0,
            ).label("total_tokens"),
            func.coalesce(
                func.avg(cast(OperationRecord.metadata_["duration_seconds"].as_string(), Float)),
                0,
            ).label("avg_duration"),
        )
        .where(*base_where)
        .group_by(OperationRecord.op_type)
    )
    type_result = await db.execute(type_q)
    by_type = {}
    total_ops = 0
    total_tokens = 0
    for row in type_result:
        by_type[row.op_type] = {
            "count": row.count,
            "total_tokens": row.total_tokens,
            "avg_duration": round(float(row.avg_duration), 1) if row.avg_duration else 0,
        }
        total_ops += row.count
        total_tokens += row.total_tokens

    trend_q = (
        select(
            func.date_trunc("day", OperationRecord.created_at).label("day"),
            func.count().label("count"),
            func.coalesce(
                func.sum(
                    cast(OperationRecord.metadata_["token_usage"]["total_tokens"].as_string(), Integer)
                ),
                0,
            ).label("tokens"),
        )
        .where(*base_where)
        .group_by("day")
        .order_by("day")
    )
    trend_result = await db.execute(trend_q)
    daily_trend = [
        {
            "date": row.day.strftime("%Y-%m-%d") if row.day else "",
            "count": row.count,
            "tokens": row.tokens,
        }
        for row in trend_result
    ]

    today = datetime.date.today()
    today_q = select(func.count()).where(func.date(OperationRecord.created_at) == today)
    if _tcond is not None:
        today_q = today_q.where(_tcond)
    today_result = await db.execute(today_q)
    today_count = today_result.scalar() or 0

    return {
        "summary": {
            "total_operations": total_ops,
            "total_tokens": total_tokens,
            "today_operations": today_count,
        },
        "by_type": by_type,
        "daily_trend": daily_trend,
    }


@router.get("/admin/logs")
async def get_admin_logs(
    page: int = 1,
    page_size: int = 20,
    user_id: str | None = None,
    op_type: str | None = None,
    start_date: str | None = None,
    end_date: str | None = None,
    db: AsyncSession = Depends(get_db),
    _admin: User = Depends(require_permission(LOG_VIEW)),
):
    """List ALL users' operation records with pagination (admin only)."""
    from uuid import UUID as UUIDType

    base_where: list = [
        OperationRecord.metadata_["duration_seconds"].as_string() != None,  # noqa: E711
    ]
    _tcond = tenant_scope(OperationRecord, _admin)
    if _tcond is not None:
        base_where.append(_tcond)
    if user_id:
        base_where.append(OperationRecord.user_id == UUIDType(user_id))
    if op_type:
        base_where.append(OperationRecord.op_type == op_type)
    if start_date:
        base_where.append(OperationRecord.created_at >= datetime.date.fromisoformat(start_date))
    if end_date:
        base_where.append(
            OperationRecord.created_at
            < datetime.date.fromisoformat(end_date) + datetime.timedelta(days=1)
        )

    count_q = select(func.count()).select_from(OperationRecord).where(*base_where)
    total = (await db.execute(count_q)).scalar() or 0

    offset = (page - 1) * page_size
    data_q = (
        select(
            OperationRecord,
            User.username,
            User.display_name,
        )
        .join(User, User.id == OperationRecord.user_id)
        .where(*base_where)
        .order_by(OperationRecord.created_at.desc())
        .offset(offset)
        .limit(page_size)
    )
    result = await db.execute(data_q)

    data = []
    for row in result:
        r = row[0]
        data.append(
            {
                "id": str(r.id),
                "user_id": str(r.user_id),
                "username": row.username,
                "display_name": row.display_name,
                "op_type": r.op_type,
                "input_summary": r.input_summary,
                "metadata_": r.metadata_,
                "created_at": r.created_at.isoformat() if r.created_at else None,
            }
        )

    return {"data": data, "total": total, "page": page, "page_size": page_size}


def _parse_record_id(record_id: str) -> uuid.UUID:
    """路径段转记录 id：非 UUID 一律 404（否则 asyncpg 绑定报 500）。"""
    try:
        return uuid.UUID(record_id)
    except ValueError:
        raise HTTPException(404, "记录不存在")


@router.get("/{record_id}")
async def get_operation(
    record_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Get a single operation record with full metadata."""
    record = await db.get(OperationRecord, _parse_record_id(record_id))
    if not record:
        raise HTTPException(404, "记录不存在")
    if record.user_id != current_user.id:
        raise HTTPException(403, "无权访问此记录")
    return {
        "data": {
            "id": str(record.id),
            "op_type": record.op_type,
            "input_summary": record.input_summary,
            "result_summary": record.result_summary,
            "metadata_": record.metadata_,
            "created_at": record.created_at.isoformat() if record.created_at else None,
        }
    }


@router.delete("/{record_id}")
async def delete_operation(
    record_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Delete a single operation record."""
    record = await db.get(OperationRecord, _parse_record_id(record_id))
    if not record:
        raise HTTPException(404, "记录不存在")
    if record.user_id != current_user.id:
        raise HTTPException(403, "无权删除此记录")
    await db.delete(record)
    await db.commit()
    return {"ok": True}


class UpdateMetadataRequest(BaseModel):
    metadata_: dict


@router.patch("/{record_id}")
async def update_operation_metadata(
    record_id: str,
    body: UpdateMetadataRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Merge new fields into an existing operation record's metadata."""
    record = await db.get(OperationRecord, _parse_record_id(record_id))
    if not record:
        raise HTTPException(404, "记录不存在")
    if record.user_id != current_user.id:
        raise HTTPException(403, "无权修改此记录")
    if record.metadata_:
        record.metadata_.update(body.metadata_)
    else:
        record.metadata_ = body.metadata_
    await db.commit()
    return {"ok": True}
