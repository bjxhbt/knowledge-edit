from __future__ import annotations

import json
import re
import unicodedata
from typing import AsyncIterator

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import get_db, require_permission
from app.core.permissions import PROOFREAD_USE
from app.models.correction_provider import CorrectionProvider
from app.models.operation_record import OperationRecord
from app.models.user import User
from app.services.ollama_service import OllamaService
from app.api.v1.config import get_ai_config, resolve_scene_params
from app.core.database import async_session

router = APIRouter()

_SCOPE_CODE_MAP = {
    "grammar": "proofread_scope_grammar",
    "format": "proofread_scope_format",
    "logic": "proofread_scope_logic",
}

_DEFAULT_SCOPE_PROMPTS: dict[str, str] = {
    "grammar": "重点检查以下方面：\n1. 错别字（同音字、形近字、多音字误用）\n2. 语法错误（主谓搭配、成分残缺、语序不当、重复赘余）\n3. 标点符号（中英文标点混用、引号/括号配对、顿号与逗号区分）\n4. 用词准确性（词语误用、近义词辨析、口语化表述）\n5. 术语一致性（全文同一概念是否统一用语）",
    "format": "重点检查以下方面：\n1. 发文字号格式（机关代字、年份、顺序号的规范写法，年份应使用六角括号〔〕）\n2. 公文用语（是否使用规范的公文表述，如\"现就有关事项通知如下\"等）\n3. 数字使用规范（统计数字用阿拉伯数字，固定表述用汉字数字）\n4. 引用格式（引用公文应先引标题后引发文字号）\n5. 落款与日期格式",
    "logic": "重点检查以下方面：\n1. 逻辑连贯性（段落间、句子间的逻辑衔接是否通顺）\n2. 论述完整性（论点是否有支撑、是否存在跳跃推导）\n3. 前后一致性（同一事项在不同段落的描述是否矛盾）\n4. 数据自洽性（百分比、合计数、对比数据是否准确）\n5. 时序逻辑（时间线是否合理、因果关系是否成立）",
}

_DEFAULT_PROOFREAD_SYSTEM = (
    "你是一位资深的公文校对专家，精通《党政机关公文处理工作条例》和 GB/T 9704 标准要求。"
    "请对以下公文内容进行细致校对。\n\n"
    "{scope_instructions}\n\n"
    "重要：不要将纯日期（如「2025年5月19日」）和纯数字列为问题，日期格式本身不是错别字，无需指正。\n\n"
    "请按以下 JSON 格式返回校对结果。"
)


class ProofreadRequest(BaseModel):
    content: str
    model: str | None = None
    scope: str = "all"  # grammar | format | logic | all
    doc_id: str | None = None


def _extract_json_object(raw: str) -> dict | None:
    """Extract the first JSON object from LLM output (may be wrapped in a ```json``` fence)."""
    if not raw:
        return None
    try:
        m = re.search(r"```(?:json)?\s*([\s\S]*?)```", raw)
        if m:
            return json.loads(m.group(1).strip())
        m = re.search(r"\{[\s\S]*\}", raw)
        if m:
            return json.loads(m.group(0))
    except Exception:
        return None
    return None


@router.post("/check")
async def proofread_check(
    body: ProofreadRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_permission(PROOFREAD_USE)),
):
    """AI proofread - returns structured result via SSE.

    Operation record is written by the backend after the stream completes, so the
    history is authoritative and cannot be bypassed or skipped by the frontend.
    """
    from app.services.prompt_service import get_prompt_content

    if body.scope == "all":
        parts = []
        for scope_key, scope_code in _SCOPE_CODE_MAP.items():
            part = await get_prompt_content(scope_code, _DEFAULT_SCOPE_PROMPTS.get(scope_key, ""))
            if part:
                parts.append(part)
        scope_instructions = "\n".join(parts)
    else:
        scope_code = _SCOPE_CODE_MAP.get(body.scope)
        if scope_code:
            scope_instructions = await get_prompt_content(scope_code, _DEFAULT_SCOPE_PROMPTS.get(body.scope, ""))
        else:
            scope_instructions = "\n".join(_DEFAULT_SCOPE_PROMPTS.values())

    system_prompt = await get_prompt_content("proofread_system", _DEFAULT_PROOFREAD_SYSTEM)
    system_prompt = system_prompt.format(scope_instructions=scope_instructions)

    cfg = await get_ai_config(current_user.tenant_id)
    service = OllamaService(
        api_base=cfg.api_base, api_key=cfg.api_key, default_model=cfg.model,
        timeout_chat=cfg.timeout_chat, timeout_stream=cfg.timeout_stream,
    )
    messages = [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": body.content},
    ]

    usage_container: dict = {}

    import time as _time
    _start = _time.time()
    _plain_summary = re.sub(r"<[^>]+>", "", body.content).strip()

    _p = resolve_scene_params(cfg, "proofread")
    stream = service.stream_completion(
        messages, model=body.model, usage_container=usage_container,
        temperature=_p["temperature"], top_p=_p["top_p"],
        options={"num_ctx": _p["num_ctx"], "num_predict": _p["num_predict"]},
    )

    async def _proofread_sse(raw_stream: AsyncIterator[str]) -> AsyncIterator[str]:
        full_text: list[str] = []
        async for chunk in raw_stream:
            full_text.append(chunk)
            data = json.dumps({"choices": [{"delta": {"content": chunk}}]}, ensure_ascii=False)
            yield f"data: {data}\n\n"
        # Emit usage event before DONE
        if usage_container and usage_container.get("usage"):
            usage_event = json.dumps({
                "type": "usage",
                "usage": usage_container["usage"],
                "model": usage_container.get("model", ""),
            }, ensure_ascii=False)
            yield f"data: {usage_event}\n\n"

        # 流结束后由后端写入完整操作记录（content/scope/result/耗时/token），保证记录唯一、不可被前端绕过
        record_id: str | None = None
        try:
            metadata: dict = {"content": body.content, "scope": body.scope}
            if body.doc_id:
                metadata["doc_id"] = body.doc_id
            parsed = _extract_json_object("".join(full_text))
            if parsed:
                metadata["result"] = parsed
            metadata["duration_seconds"] = round(_time.time() - _start, 2)
            if usage_container.get("usage"):
                metadata["token_usage"] = usage_container["usage"]
            if usage_container.get("model"):
                metadata["model_name"] = usage_container["model"]
            record = OperationRecord(
                user_id=current_user.id,
                tenant_id=current_user.tenant_id,
                op_type="proofread",
                input_summary=_plain_summary[:200],
                metadata_=metadata,
            )
            db.add(record)
            await db.commit()
            await db.refresh(record)
            record_id = str(record.id)
        except Exception:
            pass
        if record_id:
            rid_event = json.dumps({"type": "record_id", "record_id": record_id}, ensure_ascii=False)
            yield f"data: {rid_event}\n\n"

        yield "data: [DONE]\n\n"

    return StreamingResponse(
        _proofread_sse(stream),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
            "Connection": "keep-alive",
        },
    )


class CorrectionCheckRequest(BaseModel):
    content: str
    doc_id: str | None = None


_DATE_NUM_RE = re.compile(r'\d{2,4}年|\d{1,2}月|\d{1,2}日|\d{1,2}[./\-]')


def _map_correction_errors(errors: list, source: str) -> dict:
    """Map macbert4mdcspell_v3 error tuples to ProofreadIssue format."""
    issues = []
    for err in errors:
        original, suggestion, position, confidence = err[0], err[1], err[2], err[3]

        if original == suggestion:
            continue

        # Single-char corrections require very high confidence
        if len(original) <= 1 and confidence < 0.95:
            continue

        # Pure digit corrections (e.g. "6" -> "5") are almost always false positives
        if original.strip().isdigit() and suggestion.strip().isdigit():
            continue

        # Punctuation-only corrections (e.g. "→", ""→"") are not typos
        if (all(unicodedata.category(c).startswith('P') or c in ' 　' for c in original)
                and all(unicodedata.category(c).startswith('P') or c in ' 　' for c in suggestion)):
            continue

        # Skip corrections inside date/number patterns
        ctx_start = max(0, position - 8)
        ctx_end = min(len(source), position + len(original) + 8)
        context_plain = source[ctx_start:ctx_end]
        if _DATE_NUM_RE.search(context_plain):
            continue

        if confidence >= 0.9:
            severity = "high"
        elif confidence >= 0.7:
            severity = "medium"
        else:
            severity = "low"
        # Build context around the error position
        ctx_start = max(0, position - 6)
        ctx_end = min(len(source), position + len(original) + 6)
        context = source[ctx_start:ctx_end]
        if ctx_start > 0:
            context = "..." + context
        if ctx_end < len(source):
            context = context + "..."
        issues.append({
            "position": context,
            "type": "错别字",
            "original": original,
            "suggestion": suggestion,
            "severity": severity,
            "reason": f"疑似错别字（置信度 {confidence:.0%}）",
            "confidence": confidence,
        })
    summary = f"发现 {len(issues)} 处错别字"
    high_count = sum(1 for i in issues if i["severity"] == "high")
    if high_count > 0:
        summary += f"，其中 {high_count} 处置信度较高"
    return {"issues": issues, "summary": summary}


async def _get_active_correction_provider() -> CorrectionProvider | None:
    async with async_session() as session:
        result = await session.execute(
            select(CorrectionProvider).where(CorrectionProvider.is_active == True)
        )
        return result.scalar_one_or_none()


@router.post("/correct")
async def proofread_correct(
    body: CorrectionCheckRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_permission(PROOFREAD_USE)),
):
    """Professional model proofread using macbert4mdcspell_v3."""
    import httpx

    provider = await _get_active_correction_provider()
    if not provider:
        raise HTTPException(503, "未配置纠错服务，请在 AI 配置中添加并启用纠错服务商")

    try:
        async with httpx.AsyncClient(timeout=provider.timeout) as client:
            resp = await client.post(
                f"{provider.api_base.rstrip('/')}/correct",
                json={"text": body.content},
            )
            resp.raise_for_status()
            data = resp.json()
    except httpx.TimeoutException:
        raise HTTPException(504, "纠错服务响应超时")
    except httpx.HTTPStatusError as e:
        raise HTTPException(502, f"纠错服务返回错误: {e.response.status_code}")
    except Exception as e:
        raise HTTPException(502, f"纠错服务调用失败: {e}")

    correction_data = data.get("data", {})
    errors = correction_data.get("errors", [])
    result = _map_correction_errors(errors, body.content)

    # 由后端写入完整操作记录（content/result/model_name），保证记录唯一、不可被前端绕过
    record_id: str | None = None
    try:
        plain_summary = re.sub(r"<[^>]+>", "", body.content).strip()
        metadata: dict = {"content": body.content, "result": result, "model_name": provider.api_base}
        if body.doc_id:
            metadata["doc_id"] = body.doc_id
        record = OperationRecord(
            user_id=current_user.id,
            tenant_id=current_user.tenant_id,
            op_type="proofread_correct",
            input_summary=plain_summary[:200],
            metadata_=metadata,
        )
        db.add(record)
        await db.commit()
        await db.refresh(record)
        record_id = str(record.id)
    except Exception:
        pass

    return {**result, "record_id": record_id}


@router.get("/correction-status")
async def correction_status(
    current_user: User = Depends(require_permission(PROOFREAD_USE)),
):
    """Check if the correction service is available."""
    provider = await _get_active_correction_provider()
    return {"available": provider is not None}
