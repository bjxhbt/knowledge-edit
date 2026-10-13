from __future__ import annotations

import json
import logging
import time
from typing import AsyncIterator

from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from app.core.deps import require_permission
from app.core.permissions import KNOWLEDGE_USE
from app.models.operation_record import OperationRecord
from app.models.user import User
from app.services.ollama_service import OllamaService
from app.api.v1.config import get_ai_config, resolve_scene_params

router = APIRouter()
logger = logging.getLogger(__name__)

_DEFAULT_REWRITE_SYSTEM = "你是一位资深的写作专家，熟悉公文与各类文稿规范。请根据用户的要求对给定的文本片段进行改写。\n\n要求：\n1. 直接输出改写后的文本，不要输出任何解释说明\n2. 保持公文写作的规范性和正式性\n3. 不要使用 Markdown 格式，直接输出纯文本\n4. 不要输出HTML标签"

_DEFAULT_CONTINUE_SYSTEM = "你是一位资深的写作专家，熟悉公文与各类文稿规范。请在已有内容的基础上继续续写。\n\n要求：\n1. 直接输出续写的文本，不要输出任何解释说明\n2. 保持与上文一致的语气和风格\n3. 不要使用 Markdown 格式，直接输出纯文本\n4. 不要重复已有内容"


class LocalRewriteRequest(BaseModel):
    selected_text: str
    instruction: str
    mode: str = "rewrite"  # rewrite | continue


@router.post("/rewrite-local/stream")
async def local_rewrite_stream(
    body: LocalRewriteRequest,
    current_user: User = Depends(require_permission(KNOWLEDGE_USE)),
):
    cfg = await get_ai_config(current_user.tenant_id)
    service = OllamaService(
        api_base=cfg.api_base,
        api_key=cfg.api_key,
        default_model=cfg.model,
        timeout_chat=cfg.timeout_chat,
        timeout_stream=cfg.timeout_stream,
    )

    # Create operation record
    op_type = "local_continue" if body.mode == "continue" else "local_rewrite"
    summary = f"{body.instruction[:150]} — {body.selected_text[:50]}"
    record = OperationRecord(
        user_id=current_user.id,
        tenant_id=current_user.tenant_id,
        op_type=op_type,
        input_summary=summary[:200],
        metadata_={"model_name": cfg.model},
    )

    # Need a db session independent of request lifecycle for streaming
    from app.core.database import async_session as _session_factory

    async with _session_factory() as db:
        db.add(record)
        await db.commit()
        await db.refresh(record)
        record_id = str(record.id)

    if body.mode == "continue":
        from app.services.prompt_service import get_prompt_content
        system_prompt = await get_prompt_content("ai_continue_system", _DEFAULT_CONTINUE_SYSTEM)
        messages = [
            {"role": "system", "content": system_prompt},
            {
                "role": "user",
                "content": f"【已有内容】\n{body.selected_text}\n\n【续写要求】\n{body.instruction}",
            },
        ]
    else:
        from app.services.prompt_service import get_prompt_content
        system_prompt = await get_prompt_content("ai_rewrite_system", _DEFAULT_REWRITE_SYSTEM)
        messages = [
            {"role": "system", "content": system_prompt},
            {
                "role": "user",
                "content": f"【原文】\n{body.selected_text}\n\n【改写要求】\n{body.instruction}",
            },
        ]

    start = time.time()

    async def _sse_generator(stream: AsyncIterator[str]) -> AsyncIterator[str]:
        async for chunk in stream:
            data = json.dumps(
                {"choices": [{"delta": {"content": chunk}}]},
                ensure_ascii=False,
            )
            yield f"data: {data}\n\n"
        # Update record with duration
        duration = time.time() - start
        async with _session_factory() as db:
            rec = await db.get(OperationRecord, record_id)
            if rec:
                meta = rec.metadata_ or {}
                meta["duration_seconds"] = round(duration, 2)
                meta["model_name"] = cfg.model
                rec.metadata_ = meta
                await db.commit()
        yield "data: [DONE]\n\n"

    _p = resolve_scene_params(cfg, "rewrite")
    stream = service.stream_completion(
        messages,
        temperature=_p["temperature"], top_p=_p["top_p"],
        options={"num_ctx": _p["num_ctx"], "num_predict": _p["num_predict"]},
    )
    return StreamingResponse(
        _sse_generator(stream),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
            "Connection": "keep-alive",
        },
    )
