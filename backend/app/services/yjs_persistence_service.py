from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.collab_yjs_update import CollabYjsUpdate


async def record_yjs_updates(
    db: AsyncSession, document_id: uuid.UUID, room_name: str, update_binaries: list[bytes]
) -> None:
    """按列表顺序赋递增 created_at，保证回放时 applyUpdate 的顺序正确。"""
    base = datetime.now(timezone.utc)
    for i, binary in enumerate(update_binaries):
        db.add(
            CollabYjsUpdate(
                document_id=document_id,
                room_name=room_name,
                update_binary=binary,
                created_at=base + timedelta(microseconds=i),
            )
        )
    await db.flush()


async def get_yjs_updates(db: AsyncSession, document_id: uuid.UUID) -> list[bytes]:
    result = await db.execute(
        select(CollabYjsUpdate)
        .where(CollabYjsUpdate.document_id == document_id)
        .order_by(CollabYjsUpdate.created_at.asc(), CollabYjsUpdate.id.asc())
    )
    return [row.update_binary for row in result.scalars().all()]
