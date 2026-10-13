# backend/tests/test_block_permission_rules.py
"""段落权限判定规则测试（Fake 会话纯逻辑级，不连库）。

ai-gov 模型含 PG 专属 JSONB/UUID 类型，sqlite create_all 编译不过
（仓内测试约定不连库），SQLAlchemy 查询用 FakeSession 桩掉。
权限判定链是安全核心，与前端 canWriteBlock 镜像一致：
owner/super_admin 短路 → 无授权行默认拒绝 → can_write=True 放行。
"""
from __future__ import annotations

import asyncio
import os
import uuid
from types import SimpleNamespace

os.environ.setdefault("DEBUG", "false")

import pytest
from fastapi import HTTPException

import app.main  # noqa: F401


class _FakeResult:
    def __init__(self, rows):
        self._rows = rows

    def scalars(self):
        return self

    def all(self):
        return self._rows


class FakeSession:
    """最小 AsyncSession 桩：execute 返回预置行；get 返回 None。"""

    def __init__(self, permission_rows=None):
        self._permission_rows = permission_rows or []
        self._collaborator = None

    async def execute(self, stmt):
        # 无法从 stmt 区分查询目标，按服务实现顺序：collaborator 查询先于权限查询。
        # 服务实现里 collaborator 走 db.get，权限走 execute——见下方 get 桩。
        return _FakeResult(self._permission_rows)

    async def get(self, model, key):
        # DocumentCollaborator 复合主键 (document_id, user_id) 查询。
        # 通过 model 名字区分。
        if model.__name__ == "DocumentCollaborator":
            return self._collaborator
        return None


def _doc(owner_id: uuid.UUID, html: str = '<p data-block-id="b1">旧</p>'):
    return SimpleNamespace(id=uuid.uuid4(), user_id=owner_id, content_html=html)


def _user(user_id: uuid.UUID, role_code: str | None = None):
    role = SimpleNamespace(code=role_code) if role_code else None
    return SimpleNamespace(id=user_id, rbac_role=role)


def test_owner_passes_without_permission_rows():
    from app.services.block_permission_service import validate_changed_blocks_writable

    owner_id = uuid.uuid4()
    doc, user = _doc(owner_id), _user(owner_id)
    # owner 短路，不查任何权限表
    asyncio.run(
        validate_changed_blocks_writable(FakeSession(), doc, user, '<p data-block-id="b1">新</p>')
    )


def test_super_admin_passes():
    from app.services.block_permission_service import validate_changed_blocks_writable

    doc = _doc(uuid.uuid4())
    user = _user(uuid.uuid4(), role_code="super_admin")
    asyncio.run(
        validate_changed_blocks_writable(FakeSession(), doc, user, '<p data-block-id="b1">新</p>')
    )


def test_view_collaborator_blocked_with_403():
    from app.services.block_permission_service import validate_changed_blocks_writable

    owner_id, viewer_id = uuid.uuid4(), uuid.uuid4()
    doc, user = _doc(owner_id), _user(viewer_id)
    session = FakeSession()
    session._collaborator = SimpleNamespace(permission="view")

    with pytest.raises(HTTPException) as exc:
        asyncio.run(
            validate_changed_blocks_writable(session, doc, user, '<p data-block-id="b1">新</p>')
        )
    assert exc.value.status_code == 403
    assert exc.value.detail["blocked_blocks"] == ["b1"]


def test_granted_block_passes_and_other_block_403():
    from app.services.block_permission_service import validate_changed_blocks_writable

    owner_id, writer_id = uuid.uuid4(), uuid.uuid4()
    doc = _doc(owner_id, html='<p data-block-id="b1">1</p><p data-block-id="b2">2</p>')
    user = _user(writer_id)

    grant = SimpleNamespace(block_id="b1", can_write=True)  # execute 桩返回的授权行
    session = FakeSession(permission_rows=[grant])
    session._collaborator = SimpleNamespace(permission="edit")

    # b1 已授权 → 通过
    asyncio.run(
        validate_changed_blocks_writable(
            session, doc, user, '<p data-block-id="b1">改过的</p><p data-block-id="b2">2</p>'
        )
    )

    # 未授权的 b2 被拦
    with pytest.raises(HTTPException) as exc:
        asyncio.run(
            validate_changed_blocks_writable(
                session, doc, user, '<p data-block-id="b1">1</p><p data-block-id="b2">改b2</p>'
            )
        )
    assert exc.value.detail["blocked_blocks"] == ["b2"]


def test_missing_block_id_rejected_400():
    from app.services.block_permission_service import validate_changed_blocks_writable

    owner_id, writer_id = uuid.uuid4(), uuid.uuid4()
    doc, user = _doc(owner_id), _user(writer_id)
    session = FakeSession()
    session._collaborator = SimpleNamespace(permission="edit")

    # 内容里有段落缺 data-block-id → 400（防止越权内容绕过 diff）
    with pytest.raises(HTTPException) as exc:
        asyncio.run(
            validate_changed_blocks_writable(
                session, doc, user, '<p data-block-id="b1">x</p><p>无id</p>'
            )
        )
    assert exc.value.status_code == 400


# ---- 修复批：客户端不可绕过（判定收归服务端） ----


def test_skip_flag_cannot_bypass():
    """修复 1 回归：save_content 是否校验由 needs_block_validation 服务端判定。

    旧实现信任 body.skip_block_validation，任何 edit 协作者置 true 即可跳过
    全部段落校验；删字段后判定只看服务端文档状态，客户端无从置喙。
    documents.py 与本测试共用同一函数（app.api.v1.documents 内通过
    needs_block_validation gate），等价于直接测端点判定分支。
    """
    from app.services.block_permission_service import needs_block_validation

    # excel 协同副本（source_document_id 非空）→ 不校验（Univer 快照无段落可 diff）
    excel_doc = SimpleNamespace(source_document_id=uuid.uuid4(), doc_type="excel")
    assert needs_block_validation(excel_doc) is False

    # word 协同副本 → 一律校验；即便客户端"想跳过"（旧的 skip flag）也无入口
    word_doc = SimpleNamespace(source_document_id=uuid.uuid4(), doc_type="word")
    assert needs_block_validation(word_doc) is True
    # doc_type 缺省（历史数据 None）同样视为 word 语义 → 校验
    assert needs_block_validation(SimpleNamespace(source_document_id=uuid.uuid4(), doc_type=None)) is True

    # 个人文档（非协同副本）→ 不校验
    personal_doc = SimpleNamespace(source_document_id=None, doc_type="word")
    assert needs_block_validation(personal_doc) is False


def test_review_send_cannot_bypass():
    """修复 2 回归：reviews.send_review 落库前共享同一判定，无免检旁路。

    送审路径曾直接 doc.content_html = body.content_html 落库，edit 协作者
    可借送审绕过 save_content 的段落校验；现与 save_content 共用
    needs_block_validation + validate_changed_blocks_writable。
    """
    from app.services.block_permission_service import (
        needs_block_validation,
        validate_changed_blocks_writable,
    )

    # word 协同副本送审 → 判定需要校验（旁路已封）
    word_doc = SimpleNamespace(source_document_id=uuid.uuid4(), doc_type="word")
    assert needs_block_validation(word_doc) is True

    # excel 协同副本 / 个人文档送审 → 不触发段落校验（本来也没有段落语义）
    excel_doc = SimpleNamespace(source_document_id=uuid.uuid4(), doc_type="excel")
    personal_doc = SimpleNamespace(source_document_id=None, doc_type="word")
    assert needs_block_validation(excel_doc) is False
    assert needs_block_validation(personal_doc) is False

    # 送审路径真正执行校验时，越权改动同样被 403 拦下（与 save_content 同一函数）
    owner_id, requester_id = uuid.uuid4(), uuid.uuid4()
    doc = _doc(owner_id, html='<p data-block-id="b1">旧</p>')
    doc.source_document_id, doc.doc_type = uuid.uuid4(), "word"
    user = _user(requester_id)
    session = FakeSession()
    session._collaborator = SimpleNamespace(permission="edit")

    with pytest.raises(HTTPException) as exc:
        asyncio.run(
            validate_changed_blocks_writable(session, doc, user, '<p data-block-id="b1">新</p>')
        )
    assert exc.value.status_code == 403
    assert exc.value.detail["blocked_blocks"] == ["b1"]


def test_track_version_content_also_validated():
    """修复批 2 回归：reviews.submit_review 修订稿落 track 版本同样过校验。

    提交批阅路径曾直接把 body.content_html 写进 track_version（新建或原地
    覆盖），批阅人可借提交批阅绕过段落校验；现与 send_review 共用
    needs_block_validation + validate_changed_blocks_writable（判定分支
    在写 track 版本之前），本测试锚定该共享判定：word 协同副本必过校验。
    """
    from app.services.block_permission_service import (
        needs_block_validation,
        validate_changed_blocks_writable,
    )

    # word 协同副本提交批阅 → 判定需要校验（track 版本内容非免检）
    word_doc = SimpleNamespace(source_document_id=uuid.uuid4(), doc_type="word")
    assert needs_block_validation(word_doc) is True

    # excel 协同副本 / 个人文档提交批阅 → 不触发段落校验
    excel_doc = SimpleNamespace(source_document_id=uuid.uuid4(), doc_type="excel")
    personal_doc = SimpleNamespace(source_document_id=None, doc_type="word")
    assert needs_block_validation(excel_doc) is False
    assert needs_block_validation(personal_doc) is False

    # 批阅人（edit 协作者）越权改动基线段落 → 提交批阅路径同一函数拦下 403
    owner_id, reviewer_id = uuid.uuid4(), uuid.uuid4()
    doc = _doc(owner_id, html='<p data-block-id="b1">旧</p>')
    doc.source_document_id, doc.doc_type = uuid.uuid4(), "word"
    user = _user(reviewer_id)
    session = FakeSession()
    session._collaborator = SimpleNamespace(permission="edit")

    with pytest.raises(HTTPException) as exc:
        asyncio.run(
            validate_changed_blocks_writable(
                session, doc, user, '<p data-block-id="b1">批阅修改</p>'
            )
        )
    assert exc.value.status_code == 403
    assert exc.value.detail["blocked_blocks"] == ["b1"]
