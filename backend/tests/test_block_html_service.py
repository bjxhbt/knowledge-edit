# backend/tests/test_block_html_service.py
"""段落 HTML 解析契约：data-block-id 提取与前后 diff。"""
from __future__ import annotations

import os

os.environ.setdefault("DEBUG", "false")

from app.services.block_html_service import (
    changed_block_ids,
    extract_block_html_map,
    missing_block_ids,
)


def test_extract_returns_block_html_by_id():
    html = (
        '<p data-block-id="b1" data-block-owner="u1">第一段</p>'
        '<h1 data-block-id="b2">标题</h1>'
        '<p>无 id 段落</p>'
    )
    blocks = extract_block_html_map(html)
    assert set(blocks.keys()) == {"b1", "b2"}
    assert '<p data-block-id="b1"' in blocks["b1"]
    assert "第一段" in blocks["b1"]


def test_missing_reports_tags_without_block_id():
    assert missing_block_ids('<p data-block-id="b1">x</p><p>无id</p><h2>也无</h2>') == ["p", "h2"]


def test_changed_is_unidirectional():
    before = '<p data-block-id="b1">旧文</p><p data-block-id="b2">不变</p>'
    after_same = '<p data-block-id="b1">旧文</p><p data-block-id="b2">不变</p>'
    assert changed_block_ids(before, after_same) == set()

    after_edit = '<p data-block-id="b1">新文</p><p data-block-id="b2">不变</p>'
    assert changed_block_ids(before, after_edit) == {"b1"}

    # 删除旧块 → 拦截；新增块（after 有 before 无）→ 不拦（任何人可新增段落）
    after_delete = '<p data-block-id="b2">不变</p>'
    assert changed_block_ids(before, after_delete) == {"b1"}
    after_add = before + '<p data-block-id="b3">新段</p>'
    assert changed_block_ids(before, after_add) == set()

    # 嵌套结构（li 内含 b/i）整块比对
    before_li = '<ul><li data-block-id="l1">项<b>目</b></li></ul>'
    after_li = '<ul><li data-block-id="l1">项<i>标</i></li></ul>'
    assert changed_block_ids(before_li, after_li) == {"l1"}
