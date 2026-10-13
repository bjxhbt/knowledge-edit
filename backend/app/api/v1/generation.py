from __future__ import annotations

import time
from typing import AsyncIterator

from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import async_session
from app.core.deps import get_db, require_permission
from app.core.permissions import GENERATION_USE
from app.models.operation_record import OperationRecord
from app.models.user import User
from app.schemas.generation import GenerationRequest
from app.services.generation_service import GenerationService, get_template_by_code
from app.api.v1.config import get_ai_config, resolve_scene_params

router = APIRouter()


async def _wrapped_stream(
    stream: AsyncIterator[str],
    record_id: str,
    usage_container: dict,
) -> AsyncIterator[str]:
    """Wrap generation stream to track duration and update record after completion."""
    start = time.time()
    async for chunk in stream:
        yield chunk
    duration = time.time() - start

    # Update record with duration + token usage
    async with async_session() as db:
        record = await db.get(OperationRecord, record_id)
        if record:
            meta = record.metadata_ or {}
            meta["duration_seconds"] = round(duration, 2)
            if usage_container.get("usage"):
                meta["token_usage"] = usage_container["usage"]
            if usage_container.get("model"):
                meta["model_name"] = usage_container["model"]
            record.metadata_ = meta
            await db.commit()


@router.post("/stream")
async def generate_stream(
    body: GenerationRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_permission(GENERATION_USE)),
):
    cfg = await get_ai_config(current_user.tenant_id)
    gp = resolve_scene_params(cfg, "generation")
    service = GenerationService(
        model=cfg.model, api_base=cfg.api_base, api_key=cfg.api_key,
        timeout_chat=cfg.timeout_chat, timeout_stream=cfg.timeout_stream,
        temperature=gp["temperature"], top_p=gp["top_p"],
        num_ctx=gp["num_ctx"], num_predict=gp["num_predict"],
    )

    # Build meaningful summary: template name + key attribute values
    tpl = await get_template_by_code(body.template_code)
    tpl_name = tpl.name if tpl else body.template_code
    key_values = []
    if body.attributes:
        for key in ("title", "key_points", "reason", "event"):
            val = body.attributes.get(key, "").strip()
            if val:
                key_values.append(val[:80])
    summary = f"{tpl_name} - {' '.join(key_values)}" if key_values else tpl_name

    # Determine granular op_type for generation operations
    if body.template_code == "rewrite":
        op_type = "full_rewrite"
    elif tpl and tpl.category in ("legal", "transactional"):
        op_type = "generation"
    else:
        op_type = "generation"

    record = OperationRecord(
        user_id=current_user.id,
        tenant_id=current_user.tenant_id,
        op_type=op_type,
        input_summary=summary[:200],
    )
    db.add(record)
    await db.commit()
    await db.refresh(record)

    usage_container: dict = {}
    stream = service.generate_stream(
        body.template_code, body.attributes,
        length=body.length, formality=body.formality,
        detail_level=body.detail_level, lock_titles=body.lock_titles,
        custom_requirements=body.custom_requirements,
        usage_container=usage_container,
    )
    wrapped = _wrapped_stream(stream, str(record.id), usage_container)
    return StreamingResponse(
        wrapped,
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
            "Connection": "keep-alive",
        },
    )
