from __future__ import annotations

import re


def _strip_tags(html: str) -> str:
    """Remove HTML tags and normalize whitespace."""
    text = re.sub(r"<[^>]+>", "", html)
    text = text.replace("&nbsp;", " ").replace("&amp;", "&")
    text = text.replace("&lt;", "<").replace("&gt;", ">")
    text = re.sub(r"\s+", " ", text).strip()
    return text


def _split_at_level(html: str, level: int) -> list[str]:
    """Split HTML string at heading boundaries of the given level."""
    pattern = rf"(?=<h{level}[\s>])"
    parts = re.split(pattern, html, flags=re.IGNORECASE)
    return [p for p in parts if p.strip()]


def _has_heading(html: str, level: int) -> bool:
    return bool(re.search(rf"<h{level}[\s>]", html, re.IGNORECASE))


def _split_sentences(text: str) -> list[str]:
    parts = re.split(r"([。！？；\n])", text)
    sentences = []
    for i in range(0, len(parts), 2):
        s = parts[i]
        if i + 1 < len(parts):
            s += parts[i + 1]
        if s.strip():
            sentences.append(s)
    return sentences


def _chunk_by_sentences(text: str, chunk_size: int) -> list[str]:
    sentences = _split_sentences(text)
    chunks: list[str] = []
    current = ""
    for sentence in sentences:
        if current and len(current) + len(sentence) > chunk_size:
            chunks.append(current.strip())
            current = sentence
        else:
            current += sentence
    if current.strip():
        chunks.append(current.strip())
    return chunks


def _detect_sublevel(html: str, after_level: int = 1) -> int | None:
    """Find the next heading level deeper than after_level."""
    for level in range(after_level + 1, 6):
        if _has_heading(html, level):
            return level
    return None


def _merge_tiny_leading(sections: list[str], threshold: int = 50) -> list[str]:
    """If the first section is just a bare heading, merge it into the second."""
    if len(sections) < 2:
        return sections
    if len(_strip_tags(sections[0])) < threshold:
        return [sections[0] + sections[1]] + list(sections[2:])
    return sections


def chunk_html(html: str, chunk_size: int = 768) -> list[str]:
    """Split HTML content into structure-aware chunks.

    Strategy:
    1. Split at <h2> boundaries (main sections).
    2. If a section is oversized, split at <h3> boundaries.
    3. Then <h4>, <h5>, etc.
    4. Last resort: split by sentences.
    5. Strip HTML to get plain text per chunk.
    """
    if not html or not html.strip():
        return []

    html = html.strip()

    # Find the highest heading level present (h1-h5)
    top_level = 6
    for level in range(1, 6):
        if _has_heading(html, level):
            top_level = level
            break

    # If no headings at all, fall back to plain text chunking
    if top_level > 5:
        return _chunk_plain_fallback(_strip_tags(html), chunk_size)

    # Split at the top structure level
    sections = _split_at_level(html, top_level)
    chunks: list[str] = []

    for section_html in sections:
        text = _strip_tags(section_html)
        if not text:
            continue

        if len(text) <= chunk_size:
            chunks.append(text)
            continue

        # Section too large — try splitting at the next heading level
        sublevel = _detect_sublevel(section_html, top_level)
        if sublevel:
            subsections = _split_at_level(section_html, sublevel)
            subsections = _merge_tiny_leading(subsections)
            for sub_html in subsections:
                sub_text = _strip_tags(sub_html)
                if not sub_text:
                    continue
                if len(sub_text) <= chunk_size:
                    chunks.append(sub_text)
                else:
                    # Try even deeper levels
                    deeper = _detect_sublevel(sub_html, sublevel)
                    if deeper and deeper > sublevel:
                        deepers = _split_at_level(sub_html, deeper)
                        deepers = _merge_tiny_leading(deepers)
                        for d_html in deepers:
                            d_text = _strip_tags(d_html)
                            if not d_text:
                                continue
                            if len(d_text) <= chunk_size:
                                chunks.append(d_text)
                            else:
                                chunks.extend(_chunk_by_sentences(d_text, chunk_size))
                    else:
                        chunks.extend(_chunk_by_sentences(sub_text, chunk_size))
        else:
            # No sub-headings, split by sentences
            chunks.extend(_chunk_by_sentences(text, chunk_size))

    # Merge tiny trailing chunk into previous
    if len(chunks) >= 2 and len(chunks[-1]) < 100:
        chunks[-2] = chunks[-2] + " " + chunks[-1]
        chunks.pop()

    return [c for c in chunks if c.strip()]


def _chunk_plain_fallback(text: str, chunk_size: int) -> list[str]:
    """Fallback for content without any heading tags."""
    paragraphs = [p.strip() for p in text.split("\n\n") if p.strip()]
    chunks: list[str] = []
    current = ""
    for para in paragraphs:
        if current and len(current) + len(para) + 2 > chunk_size:
            chunks.append(current.strip())
            current = para
        else:
            current = current + "\n\n" + para if current else para
    if current.strip():
        chunks.append(current.strip())

    # Handle oversized chunks
    final: list[str] = []
    for chunk in chunks:
        if len(chunk) <= chunk_size:
            final.append(chunk)
        else:
            final.extend(_chunk_by_sentences(chunk, chunk_size))
    return final


# ---------- Legacy plain-text chunking (used by knowledge base upload) ----------

def chunk_text(
    text: str,
    chunk_size: int = 768,
    overlap_ratio: float = 0.1,
) -> list[str]:
    """Split plain text into chunks with overlap (legacy, used by knowledge upload)."""
    if not text or not text.strip():
        return []

    text = re.sub(r"\n{3,}", "\n\n", text.strip())
    paragraphs = [p.strip() for p in text.split("\n\n") if p.strip()]

    chunks: list[str] = []
    current = ""

    for para in paragraphs:
        if current and len(current) + len(para) + 2 > chunk_size:
            chunks.append(current.strip())
            overlap_size = int(chunk_size * overlap_ratio)
            if len(current) > overlap_size:
                current = current[-overlap_size:] + "\n\n" + para
            else:
                current = para
        else:
            current = current + "\n\n" + para if current else para

    if current.strip():
        chunks.append(current.strip())

    # Split oversized chunks by sentences
    final: list[str] = []
    for chunk in chunks:
        if len(chunk) <= chunk_size:
            final.append(chunk)
        else:
            sentences = re.split(r"([。！？；\n])", chunk)
            sub = ""
            for i in range(0, len(sentences), 2):
                sentence = sentences[i]
                if i + 1 < len(sentences):
                    sentence += sentences[i + 1]
                if sub and len(sub) + len(sentence) > chunk_size:
                    final.append(sub.strip())
                    overlap_size = int(chunk_size * overlap_ratio)
                    sub = sub[-overlap_size:] + sentence if len(sub) > overlap_size else sentence
                else:
                    sub += sentence
            if sub.strip():
                final.append(sub.strip())

    return final
