from __future__ import annotations

import json
import re
from typing import AsyncIterator

from app.schemas.generation import TemplateOut
from app.services.prompt_service import get_all_active_templates, get_prompt_content
from app.services.ollama_service import OllamaService


class _StreamSanitizer:
    """Incremental HTML sanitizer applied to the generation stream so the editor
    renders clean content as it arrives — no ``>\\n`` blank lines, no
    model-written heading numbers — instead of streaming raw output and then
    patching it with a ``replace_all`` jump at the end (which looks bad because
    the editor updates progressively on every chunk).

    Two structures need lookahead across chunk boundaries and are therefore held
    back until more bytes arrive:
      1. A heading open tag ``<h2-5>`` is buffered until its ``</h2-5>`` close,
         so the leading number can be stripped from the complete heading text.
      2. A tag opened with ``<`` but not yet closed with ``>`` is held, so we
         never emit a half tag.
    Any whitespace run that contains a newline is dropped from text runs — that
    is exactly the ``>\\n`` / ``</p>\\n\\n<p>`` whitespace the model pretty-prints
    between block tags, which the editor turns into blank lines. Inline spaces
    (no newline) are preserved so ``<em>x</em> word`` keeps its space.
    """

    _H_OPEN = re.compile(r'<h[2-5]\b[^>]*>')
    _H_CLOSE = re.compile(r'</h[2-5]\s*>')
    _P_OPEN = re.compile(r'<p\b[^>]*>')
    _P_CLOSE = re.compile(r'</p\s*>')
    # An empty paragraph: <p>...</p> whose body is only whitespace / <br> —
    # these are what the editor renders as blank lines.
    _EMPTY_P = re.compile(r'^<p\b[^>]*>(?:\s|<br\s*/?>)*</p\s*>$', re.IGNORECASE)
    _HEADING_NUM = re.compile(
        r'(<h[2-5]\b[^>]*>)\s*'
        r'(?:'
        r'[一二三四五六七八九十百千零]+[、.．]'            # 一、 一. 一．
        r'|\d+[、.．]'                                    # 1、 1. 1．
        r'|（[一二三四五六七八九十百千零\d]+）'              # （一） （1）
        r'|\([一二三四五六七八九十百千零\d]+\)'              # (一) (1) half-width
        r'|第[一二三四五六七八九十百千零\d]+(?:部分|[章节条编])'  # 第一章/节/条/编/第一部分
        r')\s*'
    )
    # Drop markdown code fences (```html) and whitespace runs containing a
    # newline (the >\n blank-line source) in one pass.
    _CLEAN = re.compile(r'```[a-zA-Z]*|\s*\n\s*')

    def __init__(self) -> None:
        self._buf = ''
        self._block = ''  # buffered block (heading or paragraph), awaiting close
        self._block_close = None  # closing-tag pattern for the buffered block

    def feed(self, chunk: str) -> str:
        self._buf += chunk
        return self._drain()

    def flush(self) -> str:
        """Stream ended: best-effort cleanup of whatever never fully resolved."""
        rest = self._block + self._buf
        self._block = ''
        self._block_close = None
        self._buf = ''
        if self._H_OPEN.match(rest):
            rest = self._HEADING_NUM.sub(r'\1', rest)
        elif self._EMPTY_P.match(rest):
            return ''
        rest = self._CLEAN.sub('', rest)
        return rest

    def _drain(self) -> str:
        out: list[str] = []
        while True:
            if self._block:
                close = self._block_close.search(self._buf)
                if not close:
                    # Closing tag hasn't arrived yet; keep accumulating.
                    self._block += self._buf
                    self._buf = ''
                    break
                self._block += self._buf[:close.end()]
                self._buf = self._buf[close.end():]
                segment = self._block
                self._block = ''
                self._block_close = None
                if self._H_OPEN.match(segment):
                    segment = self._HEADING_NUM.sub(r'\1', segment)
                elif self._EMPTY_P.match(segment):
                    continue  # drop empty paragraph (blank-line source)
                segment = self._CLEAN.sub('', segment)
                out.append(segment)
                continue
            if not self._buf:
                break
            lt = self._buf.find('<')
            if lt == -1:
                # Pure text run to the end of the buffer; emit (newline ws dropped).
                out.append(self._CLEAN.sub('', self._buf))
                self._buf = ''
                break
            if lt > 0:
                out.append(self._CLEAN.sub('', self._buf[:lt]))
                self._buf = self._buf[lt:]
            # Buffer now starts with '<'. Need its closing '>'.
            gt = self._buf.find('>')
            if gt == -1:
                break  # incomplete tag — hold for the next chunk
            tag = self._buf[:gt + 1]
            self._buf = self._buf[gt + 1:]
            if self._H_OPEN.fullmatch(tag):
                self._block = tag
                self._block_close = self._H_CLOSE
                continue
            if self._P_OPEN.fullmatch(tag):
                self._block = tag
                self._block_close = self._P_CLOSE
                continue
            out.append(tag)
        return ''.join(out)


class _DefaultDict(dict):
    def __missing__(self, key):
        return ''


async def get_all_templates(category: str | None = None) -> list[TemplateOut]:
    templates = await get_all_active_templates(category)
    return [
        TemplateOut(
            code=t.code,
            name=t.name,
            category=t.category,
            description=t.description,
            attribute_schema=t.variable_schema,
        )
        for t in templates
        if t.category in ("legal", "transactional", "general", "internal")
    ]


async def get_template_by_code(code: str) -> TemplateOut | None:
    from app.services.prompt_service import get_prompt_by_code
    t = await get_prompt_by_code(code)
    if not t:
        return None
    return TemplateOut(
        code=t.code,
        name=t.name,
        category=t.category,
        description=t.description,
        attribute_schema=t.variable_schema,
    )


class GenerationService:
    def __init__(self, model: str | None = None, api_base: str | None = None, api_key: str | None = None,
                 timeout_chat: float = 120.0, timeout_stream: float = 180.0,
                 temperature: float | None = None, top_p: float | None = None,
                 num_ctx: int | None = None, num_predict: int | None = None):
        self.ollama = OllamaService(
            api_base=api_base, api_key=api_key, default_model=model,
            timeout_chat=timeout_chat, timeout_stream=timeout_stream,
        )
        self.temperature = temperature
        self.top_p = top_p
        self.num_ctx = num_ctx
        self.num_predict = num_predict

    async def generate_stream(
        self, template_code: str, attributes: dict,
        length: str = "medium", formality: str = "formal",
        detail_level: str = "balanced", lock_titles: bool = True,
        custom_requirements: str = "",
        usage_container: dict | None = None,
    ) -> AsyncIterator[str]:
        from app.services.prompt_service import get_prompt_by_code

        tpl = await get_prompt_by_code(template_code)
        if not tpl or not tpl.is_active:
            raise ValueError(f"模板不存在: {template_code}")

        prompt = tpl.content.format_map(_DefaultDict(attributes))

        # Build system prompt from DB-managed generation_system prompts.
        # general（通用写作）模板换用通用版基础指令与语气指令，
        # 脱离公文（GB/T 9704）人设；legal/transactional 维持公文版不变。
        is_general = tpl.category == "general"
        base_key = "gen_system_base_general" if is_general else "gen_system_base"
        system_base = await get_prompt_content(base_key)
        if not system_base:
            system_base = await get_prompt_content("gen_system_base")
        system_parts = [system_base]

        length_key = {"short": "gen_length_short", "medium": "gen_length_medium", "long": "gen_length_long"}.get(length)
        if length_key:
            part = await get_prompt_content(length_key)
            if part:
                system_parts.append(part)

        formality_key = {"formal": "gen_formality_formal", "standard": "gen_formality_standard"}.get(formality)
        if formality_key and is_general:
            formality_key += "_general"
        if formality_key:
            part = await get_prompt_content(formality_key)
            if part:
                system_parts.append(part)

        detail_key = {"detailed": "gen_detail_detailed", "balanced": "gen_detail_balanced", "concise": "gen_detail_concise"}.get(detail_level)
        if detail_key:
            part = await get_prompt_content(detail_key)
            if part:
                system_parts.append(part)

        if lock_titles:
            lock_lines = [
                '【重要约束】',
                '1. 全文使用规范简体中文，不出现繁体字、异体字、韩文、日文等非简体中文汉字。',
                '2. 以下信息由用户提供，逐字原样写入文稿相应位置（照抄即可，不要翻译、繁简转换或增删字）：',
            ]
            for _f in tpl.variable_schema or []:
                if _f.get('type') in ('string', 'date') and _f.get('name') != 'title':
                    _val = (attributes.get(_f.get('name', '')) or '').strip()
                    if _val:
                        lock_lines.append(f'   - {_f.get("label", _f.get("name", ""))}「{_val}」')
            _title_val = (attributes.get('title') or '').strip()
            if _title_val:
                lock_lines.append(f'3. 标题「{_title_val}」原样置于<h1>标签中，不修改、润色或替换。')
            system_parts.append('\n'.join(lock_lines))

        if custom_requirements and custom_requirements.strip():
            system_parts.append(f"用户的额外要求：{custom_requirements.strip()}。请在生成时充分考虑这些额外要求。")

        system_parts.append("直接输出正文 HTML，不要输出任何解释说明。")

        messages = [
            {"role": "system", "content": "\n".join(system_parts)},
            {"role": "user", "content": prompt},
        ]
        # Stream sanitized chunks directly so the editor renders clean HTML as
        # it arrives (no '>\n' blank lines, no heading numbers) — no
        # end-of-stream replace_all jump. <think> reasoning is already stripped
        # upstream by OllamaService._stream.
        sanitizer = _StreamSanitizer()
        # Sampling/runtime params come from AI config (defaults target r1's
        # stable regime). temperature/top_p ride the payload top level;
        # num_ctx/num_predict are ollama-style options.
        gen_kwargs: dict = {}
        if self.temperature is not None:
            gen_kwargs["temperature"] = self.temperature
        if self.top_p is not None:
            gen_kwargs["top_p"] = self.top_p
        options: dict = {}
        if self.num_ctx:
            options["num_ctx"] = self.num_ctx
        if self.num_predict:
            options["num_predict"] = self.num_predict
        if options:
            gen_kwargs["options"] = options
        async for chunk in self.ollama.stream_completion(
            messages, usage_container=usage_container, **gen_kwargs
        ):
            cleaned = sanitizer.feed(chunk)
            if cleaned:
                data = json.dumps({"choices": [{"delta": {"content": cleaned}}]}, ensure_ascii=False)
                yield f"data: {data}\n\n"

        tail = sanitizer.flush()
        if tail:
            data = json.dumps({"choices": [{"delta": {"content": tail}}]}, ensure_ascii=False)
            yield f"data: {data}\n\n"

        # Emit usage event before DONE
        if usage_container and usage_container.get("usage"):
            usage_event = json.dumps({
                "type": "usage",
                "usage": usage_container["usage"],
                "model": usage_container.get("model", ""),
            }, ensure_ascii=False)
            yield f"data: {usage_event}\n\n"
        yield "data: [DONE]\n\n"
