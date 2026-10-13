from __future__ import annotations

import json
import re
from typing import AsyncIterator

import httpx

# Pattern to detect usage JSON that some models output as text content
_USAGE_JSON_RE = re.compile(r'\{\s*"type"\s*:\s*"usage"')


def strip_think(text: str) -> str:
    """Remove ``<think>...</think>`` reasoning blocks from a complete
    (non-streamed) model response.

    DeepSeek-R1 writes its chain-of-thought inline as ``content``; without this
    every non-streaming caller — especially JSON parsers (classification,
    metadata, knowledge analysis) — breaks on the leading reasoning text.
    """
    text = re.sub(r'<think[^>]*>.*?</think\s*>', '', text, flags=re.DOTALL)
    text = re.sub(r'<think[^>]*>.*', '', text, flags=re.DOTALL)
    text = re.sub(r'</think\s*>', '', text)
    return text.strip()


class _ThinkFilter:
    """Stream-strip ``<think>...</think>`` reasoning blocks emitted by DeepSeek-R1.

    R1-Distill writes its chain-of-thought inline as ``content`` (no separate
    ``reasoning_content`` field on most self-hosted runtimes). This filter drops
    everything between the tags so the reasoning never reaches the document body.
    Tags may be split across stream chunks, so incomplete tag fragments at the tail
    are held back until the next chunk resolves them.
    """

    _OPEN = re.compile(r'<think[^>]*>')
    _CLOSE = re.compile(r'</think\s*>')
    _MAX_TAG = 32  # upper bound on the tag length we hold back across chunks

    def __init__(self) -> None:
        self.in_think = False
        self.pending = ''

    def feed(self, chunk: str) -> str:
        buf = self.pending + chunk
        self.pending = ''
        out: list[str] = []
        i = 0
        n = len(buf)
        while i < n:
            if self.in_think:
                m = self._CLOSE.search(buf, i)
                if m:
                    self.in_think = False
                    i = m.end()
                else:
                    # Closing </think> may arrive in the next chunk — hold the tail.
                    self.pending = buf[max(i, n - self._MAX_TAG):]
                    break
            else:
                m = self._OPEN.search(buf, i)
                if m:
                    out.append(buf[i:m.start()])
                    self.in_think = True
                    i = m.end()
                else:
                    lt = buf.rfind('<', i)
                    tail = buf[lt:] if lt != -1 else ''
                    # Only hold back if the tail could be the start of <think / </think.
                    if (lt != -1 and (n - lt) < self._MAX_TAG
                            and (tail.startswith('<t') or tail.startswith('</t'))):
                        out.append(buf[i:lt])
                        self.pending = tail
                    else:
                        out.append(buf[i:])
                    break
        return ''.join(out)

    def flush(self) -> str:
        """Called when the stream ends. Drop anything still inside an open <think>."""
        if self.in_think:
            return ''
        out, self.pending = self.pending, ''
        return out


class OllamaService:
    def __init__(
        self,
        api_base: str,
        api_key: str = "",
        default_model: str = "",
        timeout_chat: float = 120.0,
        timeout_stream: float = 180.0,
        timeout_models: float = 30.0,
    ):
        self.api_base = api_base.rstrip("/")
        self.api_key = api_key
        self.default_model = default_model
        self.timeout_chat = timeout_chat
        self.timeout_stream = timeout_stream
        self.timeout_models = timeout_models

    def _headers(self) -> dict:
        token = self.api_key or "ollama"
        return {"Content-Type": "application/json", "Authorization": f"Bearer {token}"}

    async def chat_completion(
        self, messages: list[dict], model: str | None = None, **kwargs
    ) -> dict:
        url = f"{self.api_base}/chat/completions"
        payload = {
            "model": model or self.default_model,
            "messages": messages,
            "stream": False,
            **kwargs,
        }
        async with httpx.AsyncClient(timeout=self.timeout_chat) as client:
            resp = await client.post(url, headers=self._headers(), json=payload)
            resp.raise_for_status()
            data = resp.json()
        # Strip <think> reasoning so non-streaming callers (JSON parsers, title
        # generators) don't choke on DeepSeek-R1's chain-of-thought.
        try:
            msg = data["choices"][0]["message"]
            if msg.get("content"):
                msg["content"] = strip_think(msg["content"])
        except (KeyError, IndexError, TypeError):
            pass
        return data

    def stream_completion(
        self, messages: list[dict], model: str | None = None,
        usage_container: dict | None = None, **kwargs
    ) -> AsyncIterator[str]:
        return self._stream(messages, model, usage_container=usage_container, **kwargs)

    async def _stream(
        self, messages: list[dict], model: str | None = None,
        usage_container: dict | None = None, **kwargs
    ) -> AsyncIterator[str]:
        import logging

        logger = logging.getLogger(__name__)
        url = f"{self.api_base}/chat/completions"
        payload = {
            "model": model or self.default_model,
            "messages": messages,
            "stream": True,
            **kwargs,
        }
        if usage_container is not None:
            payload["stream_options"] = {"include_usage": True}

        flt = _ThinkFilter()
        async with httpx.AsyncClient(timeout=self.timeout_stream) as client:
            async with client.stream("POST", url, headers=self._headers(), json=payload) as resp:
                if resp.status_code != 200:
                    error = await resp.aread()
                    logger.error(f"Ollama stream error: {resp.status_code} {error.decode()}")
                    resp.raise_for_status()

                async for line in resp.aiter_lines():
                    if not line or not line.startswith("data: "):
                        continue
                    data_str = line[6:]
                    if data_str == "[DONE]":
                        break
                    try:
                        data = json.loads(data_str)
                        # Skip non-content chunks (usage, stats, etc.)
                        if not data.get("choices"):
                            continue
                        content = data["choices"][0].get("delta", {}).get("content", "")
                        if content:
                            # Some models (e.g. deepseek) output usage JSON as text — skip it
                            if _USAGE_JSON_RE.search(content):
                                continue
                            # DeepSeek-R1 emits <think>...</think> reasoning inline as
                            # content — strip it so it never reaches the document body.
                            cleaned = flt.feed(content)
                            if cleaned:
                                yield cleaned
                        # Capture usage from any chunk that has it
                        if usage_container is not None and "usage" in data:
                            usage_container["usage"] = data["usage"]
                            usage_container["model"] = data.get("model", model or self.default_model)
                    except (json.JSONDecodeError, KeyError, IndexError):
                        continue

            # Flush any real content held back while watching for a split </think>
            tail = flt.flush()
            if tail:
                yield tail

    async def get_available_models(self) -> list[dict]:
        url = f"{self.api_base}/models"
        async with httpx.AsyncClient(timeout=self.timeout_models) as client:
            resp = await client.get(url, headers=self._headers())
            resp.raise_for_status()
            return resp.json().get("data", [])
