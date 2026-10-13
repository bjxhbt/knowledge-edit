from __future__ import annotations

import difflib
import re
from dataclasses import dataclass, field

from bs4 import BeautifulSoup, NavigableString, Tag


@dataclass
class Block:
    tag: str
    text: str
    html: str
    index: int


@dataclass
class InlineDiff:
    type: str  # equal, insert, delete, replace
    text: str


@dataclass
class BlockDiff:
    type: str  # equal, insert, delete, replace
    old_block: Block | None = None
    new_block: Block | None = None
    inline_diffs: list[InlineDiff] = field(default_factory=list)


@dataclass
class DiffStats:
    total: int = 0
    equal: int = 0
    inserted: int = 0
    deleted: int = 0
    replaced: int = 0
    format_changed: int = 0
    similarity: float = 0.0


class DiffService:
    """Block-level HTML diff engine for comparing document versions."""

    def diff_html(self, html_a: str, html_b: str) -> dict:
        blocks_a = self._parse_blocks(html_a)
        blocks_b = self._parse_blocks(html_b)

        diffs = self._diff_blocks(blocks_a, blocks_b)
        stats = self._compute_stats(diffs)

        return {
            "diffs": [
                {
                    "type": d.type,
                    "text_a": d.old_block.text if d.old_block else None,
                    "text_b": d.new_block.text if d.new_block else None,
                    "html_a": d.old_block.html if d.old_block else None,
                    "html_b": d.new_block.html if d.new_block else None,
                    "inline_diffs": [
                        {"type": id.type, "text": id.text} for id in d.inline_diffs
                    ],
                }
                for d in diffs
            ],
            "stats": {
                "total": stats.total,
                "equal": stats.equal,
                "inserted": stats.inserted,
                "deleted": stats.deleted,
                "replaced": stats.replaced,
                "format_changed": stats.format_changed,
                "similarity": round(stats.similarity, 1),
            },
        }

    # Block-level tags that represent separate paragraphs/sections
    _BLOCK_TAGS = {"p", "h1", "h2", "h3", "h4", "h5", "h6", "li", "blockquote", "div", "section", "article"}

    def _parse_blocks(self, html: str) -> list[Block]:
        # If input contains no HTML tags, split by newlines into <p> blocks
        if not re.search(r"<[a-zA-Z]", html):
            lines = [line.strip() for line in html.splitlines() if line.strip()]
            return [Block(tag="p", text=line, html=f"<p>{line}</p>", index=i) for i, line in enumerate(lines)]

        soup = BeautifulSoup(html, "html.parser")

        # Unwrap wrapper containers: if root has a single wrapper child (div/section/article),
        # descend into it so we see the actual content elements (h1, p, etc.)
        root = soup
        while True:
            tag_children = [c for c in root.children if isinstance(c, Tag)]
            if len(tag_children) == 1 and tag_children[0].name.lower() in ("div", "section", "article", "body"):
                root = tag_children[0]
            else:
                break

        blocks: list[Block] = []
        idx = 0
        for child in list(root.children):
            if isinstance(child, NavigableString):
                text = str(child).strip()
                if text:
                    for line in text.splitlines():
                        line = line.strip()
                        if line:
                            blocks.append(Block(tag="p", text=line, html=f"<p>{line}</p>", index=idx))
                            idx += 1
            elif isinstance(child, Tag):
                tag = child.name.lower()
                if tag in self._BLOCK_TAGS:
                    # Recursively collect leaf-level blocks from nested divs/sections
                    self._collect_blocks(child, blocks, idx)
                    idx += 1
                else:
                    text = child.get_text().strip()
                    if text:
                        blocks.append(Block(tag=tag, text=text, html=str(child), index=idx))
                        idx += 1
        return blocks

    def _collect_blocks(self, element: Tag, blocks: list[Block], base_idx: int) -> None:
        """Recursively collect block-level elements, flattening wrapper divs."""
        tag = element.name.lower()
        # If this is a wrapper div/section with block children, descend into them
        if tag in ("div", "section", "article"):
            has_block_children = any(
                isinstance(c, Tag) and c.name.lower() in self._BLOCK_TAGS
                for c in element.children
            )
            if has_block_children:
                for child in list(element.children):
                    if isinstance(child, Tag) and child.name.lower() in self._BLOCK_TAGS:
                        self._collect_blocks(child, blocks, base_idx)
                    elif isinstance(child, NavigableString):
                        text = str(child).strip()
                        if text:
                            blocks.append(Block(tag="p", text=text, html=f"<p>{text}</p>", index=base_idx))
                return

        # Leaf block: treat as a single diff unit
        text = element.get_text().strip()
        if text:
            blocks.append(Block(tag=tag, text=text, html=str(element), index=base_idx))

    def _diff_blocks(self, blocks_a: list[Block], blocks_b: list[Block]) -> list[BlockDiff]:
        # Include tag name in matching key so headings only match headings,
        # paragraphs only match paragraphs, etc.
        keys_a = [f"{b.tag}\x00{b.text}" for b in blocks_a]
        keys_b = [f"{b.tag}\x00{b.text}" for b in blocks_b]

        matcher = difflib.SequenceMatcher(None, keys_a, keys_b, autojunk=False)
        diffs: list[BlockDiff] = []

        for op, i1, i2, j1, j2 in matcher.get_opcodes():
            if op == "equal":
                for k in range(i2 - i1):
                    ob = blocks_a[i1 + k]
                    nb = blocks_b[j1 + k]
                    if ob.html != nb.html:
                        diffs.append(BlockDiff(type="format", old_block=ob, new_block=nb))
                    else:
                        diffs.append(BlockDiff(type="equal", old_block=ob, new_block=nb))

            elif op == "insert":
                for k in range(j2 - j1):
                    diffs.append(BlockDiff(type="insert", new_block=blocks_b[j1 + k]))

            elif op == "delete":
                for k in range(i2 - i1):
                    diffs.append(BlockDiff(type="delete", old_block=blocks_a[i1 + k]))

            elif op == "replace":
                # Pair up replaced blocks and compute inline diffs
                old_blocks = blocks_a[i1:i2]
                new_blocks = blocks_b[j1:j2]
                max_len = max(len(old_blocks), len(new_blocks))

                for k in range(max_len):
                    old_b = old_blocks[k] if k < len(old_blocks) else None
                    new_b = new_blocks[k] if k < len(new_blocks) else None

                    if old_b and new_b:
                        inline_diffs = self._diff_inline(old_b.text, new_b.text)
                        diffs.append(BlockDiff(
                            type="replace",
                            old_block=old_b,
                            new_block=new_b,
                            inline_diffs=inline_diffs,
                        ))
                    elif old_b:
                        diffs.append(BlockDiff(type="delete", old_block=old_b))
                    elif new_b:
                        diffs.append(BlockDiff(type="insert", new_block=new_b))

        return diffs

    def _diff_inline(self, text_a: str, text_b: str) -> list[InlineDiff]:
        matcher = difflib.SequenceMatcher(None, text_a, text_b)
        diffs: list[InlineDiff] = []

        for op, i1, i2, j1, j2 in matcher.get_opcodes():
            if op == "equal":
                diffs.append(InlineDiff(type="equal", text=text_a[i1:i2]))
            elif op == "insert":
                diffs.append(InlineDiff(type="insert", text=text_b[j1:j2]))
            elif op == "delete":
                diffs.append(InlineDiff(type="delete", text=text_a[i1:i2]))
            elif op == "replace":
                diffs.append(InlineDiff(type="delete", text=text_a[i1:i2]))
                diffs.append(InlineDiff(type="insert", text=text_b[j1:j2]))

        return diffs

    def _compute_stats(self, diffs: list[BlockDiff]) -> DiffStats:
        stats = DiffStats()
        stats.total = len(diffs)
        for d in diffs:
            if d.type == "equal":
                stats.equal += 1
            elif d.type == "insert":
                stats.inserted += 1
            elif d.type == "delete":
                stats.deleted += 1
            elif d.type == "replace":
                stats.replaced += 1
            elif d.type == "format":
                stats.format_changed += 1
        if stats.total > 0:
            stats.similarity = (stats.equal / stats.total) * 100
        return stats
