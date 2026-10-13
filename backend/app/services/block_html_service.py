# 移植自 collab-service（docs/设计文档/2026-08-31-collab-service-merge-design.md）
# 契约：块级标签以 data-block-id 属性标识；与前端 blockPermissionExtension 的
# parseHTML/renderHTML 属性约定必须保持一致。
from __future__ import annotations

from html.parser import HTMLParser

BLOCK_TAGS = {'p', 'h1', 'h2', 'h3', 'h4', 'h5', 'li'}
VOID_TAGS = {
    'area',
    'base',
    'br',
    'col',
    'embed',
    'hr',
    'img',
    'input',
    'link',
    'meta',
    'param',
    'source',
    'track',
    'wbr',
}


def _attrs_to_dict(attrs: list[tuple[str, str | None]]) -> dict[str, str]:
    return {key: value or '' for key, value in attrs}


def _serialize_attrs(attrs: list[tuple[str, str | None]]) -> str:
    return ''.join(f' {key}="{value or ""}"' for key, value in attrs)


def _serialize_start_tag(tag: str, attrs: list[tuple[str, str | None]]) -> str:
    return f'<{tag}{_serialize_attrs(attrs)}>'


def _serialize_startend_tag(tag: str, attrs: list[tuple[str, str | None]]) -> str:
    return f'<{tag}{_serialize_attrs(attrs)} />'


class BlockHtmlParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=False)
        self.blocks: dict[str, str] = {}
        self.missing: list[str] = []
        self._capture_tag: str | None = None
        self._capture_block_id: str | None = None
        self._capture_depth = 0
        self._capture_parts: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        lower_tag = tag.lower()
        rendered = _serialize_start_tag(tag, attrs)
        if self._capture_tag is not None:
            self._capture_parts.append(rendered)
            if lower_tag not in VOID_TAGS:
                self._capture_depth += 1
            return
        if lower_tag not in BLOCK_TAGS:
            return
        attr_map = _attrs_to_dict(attrs)
        block_id = attr_map.get('data-block-id')
        if not block_id:
            self.missing.append(lower_tag)
            return
        self._capture_tag = lower_tag
        self._capture_block_id = block_id
        self._capture_depth = 0
        self._capture_parts = [rendered]

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        rendered = _serialize_startend_tag(tag, attrs)
        if self._capture_tag is not None:
            self._capture_parts.append(rendered)
            return
        lower_tag = tag.lower()
        if lower_tag not in BLOCK_TAGS:
            return
        attr_map = _attrs_to_dict(attrs)
        block_id = attr_map.get('data-block-id')
        if not block_id:
            self.missing.append(lower_tag)
            return
        self.blocks[block_id] = rendered

    def handle_endtag(self, tag: str) -> None:
        if self._capture_tag is None:
            return
        self._capture_parts.append(f'</{tag}>')
        if self._capture_depth > 0:
            self._capture_depth -= 1
            return
        if tag.lower() == self._capture_tag and self._capture_block_id:
            self.blocks[self._capture_block_id] = ''.join(self._capture_parts)
            self._capture_tag = None
            self._capture_block_id = None
            self._capture_parts = []

    def handle_data(self, data: str) -> None:
        if self._capture_tag is not None:
            self._capture_parts.append(data)

    def handle_entityref(self, name: str) -> None:
        if self._capture_tag is not None:
            self._capture_parts.append(f'&{name};')

    def handle_charref(self, name: str) -> None:
        if self._capture_tag is not None:
            self._capture_parts.append(f'&#{name};')


def extract_block_html_map(content_html: str) -> dict[str, str]:
    parser = BlockHtmlParser()
    parser.feed(content_html or '')
    return parser.blocks


def missing_block_ids(content_html: str) -> list[str]:
    parser = BlockHtmlParser()
    parser.feed(content_html or '')
    return parser.missing


def changed_block_ids(before_html: str, after_html: str) -> set[str]:
    before = extract_block_html_map(before_html)
    after = extract_block_html_map(after_html)
    changed: set[str] = set()
    for block_id, old_html in before.items():
        if block_id not in after or after[block_id] != old_html:
            changed.add(block_id)
    return changed
