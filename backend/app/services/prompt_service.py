"""Centralized prompt template management service.

Provides:
- BUILTIN_SEEDS: all hardcoded prompts migrated to seed data
- DB read helpers for all services to use
- Seed function for startup
"""

from __future__ import annotations

import logging
from typing import Any

from sqlalchemy import select

from app.core.database import async_session
from app.models.prompt_template import PromptTemplate

logger = logging.getLogger(__name__)

CATEGORIES: dict[str, str] = {
    "legal": "法定公文",
    "transactional": "事务公文",
    "general": "通用写作",
    "internal": "内部工具",
    "system": "系统提示词",
    "analysis": "分析提示词",
    "generation_system": "生成指令",
}

# ---------------------------------------------------------------------------
# Seed data — every prompt that was formerly hardcoded
# ---------------------------------------------------------------------------

BUILTIN_SEEDS: list[dict[str, Any]] = [
    # ── 法定公文（15 种） ──
    {
        "code": "tongzhi", "name": "通知", "category": "legal", "sort_order": 10,
        "description": "适用于批转下级机关的公文，转发上级机关和不相隶属机关的公文，传达要求下级机关办理和需要有关单位周知或者执行的事项，任免人员",
        "content": "你是一位资深的政府公文写作专家。请根据以下信息撰写一份规范的「通知」。\n\n标题：{title}\n主送机关：{recipient}\n正文要点：{key_points}\n发文机关：{sender}\n发文日期：{date}\n\n要求：\n1. 使用规范的公文格式和用语\n2. 通知事项条理清晰，一目了然\n3. 语言简洁准确\n4. 按照标准格式输出，包含标题、主送机关、正文、落款",
        "variable_schema": [
            {"name": "title", "label": "标题", "type": "string", "required": True},
            {"name": "recipient", "label": "主送机关", "type": "string", "required": False},
            {"name": "key_points", "label": "正文要点", "type": "textarea", "required": True},
            {"name": "sender", "label": "发文机关", "type": "string", "required": True},
            {"name": "date", "label": "发文日期", "type": "date", "required": True},
        ],
    },
    {
        "code": "qingshi", "name": "请示", "category": "legal", "sort_order": 20,
        "description": "适用于向上级机关请求指示、批准",
        "content": "你是一位资深的政府公文写作专家。请根据以下信息撰写一份规范的「请示」。\n\n标题：{title}\n主送机关：{recipient}\n请示事由：{reason}\n请示事项：{key_points}\n发文机关：{sender}\n发文日期：{date}\n\n要求：\n1. 请示应当一文一事\n2. 理由充分，事项明确\n3. 用语得体，语气恳切\n4. 按照标准格式输出",
        "variable_schema": [
            {"name": "title", "label": "标题", "type": "string", "required": True},
            {"name": "recipient", "label": "主送机关", "type": "string", "required": True},
            {"name": "reason", "label": "请示事由", "type": "textarea", "required": True},
            {"name": "key_points", "label": "请示事项", "type": "textarea", "required": True},
            {"name": "sender", "label": "发文机关", "type": "string", "required": True},
            {"name": "date", "label": "发文日期", "type": "date", "required": True},
        ],
    },
    {
        "code": "gonggao", "name": "公告", "category": "legal", "sort_order": 30,
        "description": "适用于向国内外宣布重要事项或者法定事项",
        "content": "你是一位资深的政府公文写作专家。请根据以下信息撰写一份规范的「公告」。\n\n标题：{title}\n公告事项：{key_points}\n发文机关：{sender}\n发文日期：{date}\n\n要求：\n1. 庄重严肃，用词准确\n2. 面向公众，语言简洁明了\n3. 按照标准格式输出",
        "variable_schema": [
            {"name": "title", "label": "标题", "type": "string", "required": True},
            {"name": "key_points", "label": "公告事项", "type": "textarea", "required": True},
            {"name": "sender", "label": "发文机关", "type": "string", "required": True},
            {"name": "date", "label": "发文日期", "type": "date", "required": True},
        ],
    },
    {
        "code": "han", "name": "函", "category": "legal", "sort_order": 40,
        "description": "适用于不相隶属机关之间商洽工作、询问和答复问题、请求批准和答复审批事项",
        "content": "你是一位资深的政府公文写作专家。请根据以下信息撰写一份规范的「函」。\n\n标题：{title}\n主送机关：{recipient}\n函告事项：{key_points}\n发文机关：{sender}\n发文日期：{date}\n\n要求：\n1. 语言平和礼貌\n2. 事项明确具体\n3. 按照标准格式输出",
        "variable_schema": [
            {"name": "title", "label": "标题", "type": "string", "required": True},
            {"name": "recipient", "label": "主送机关", "type": "string", "required": True},
            {"name": "key_points", "label": "函告事项", "type": "textarea", "required": True},
            {"name": "sender", "label": "发文机关", "type": "string", "required": True},
            {"name": "date", "label": "发文日期", "type": "date", "required": True},
        ],
    },
    {
        "code": "yijian", "name": "意见", "category": "legal", "sort_order": 50,
        "description": "适用于对重要问题提出见解和处理办法",
        "content": "你是一位资深的政府公文写作专家。请根据以下信息撰写一份规范的「意见」。\n\n标题：{title}\n主送机关：{recipient}\n意见内容：{key_points}\n发文机关：{sender}\n发文日期：{date}\n\n要求：\n1. 观点明确，论据充分\n2. 建议可行，措施具体\n3. 按照标准格式输出",
        "variable_schema": [
            {"name": "title", "label": "标题", "type": "string", "required": True},
            {"name": "recipient", "label": "主送机关", "type": "string", "required": False},
            {"name": "key_points", "label": "意见内容", "type": "textarea", "required": True},
            {"name": "sender", "label": "发文机关", "type": "string", "required": True},
            {"name": "date", "label": "发文日期", "type": "date", "required": True},
        ],
    },
    {
        "code": "gongbao", "name": "公报", "category": "legal", "sort_order": 60,
        "description": "适用于公布重要决定或者重大事项",
        "content": "你是一位资深的政府公文写作专家。请根据以下信息撰写一份规范的「公报」。\n\n标题：{title}\n公报内容：{key_points}\n发文机关：{sender}\n发文日期：{date}\n\n要求：\n1. 内容权威准确\n2. 结构完整，条理清楚\n3. 按照标准格式输出",
        "variable_schema": [
            {"name": "title", "label": "标题", "type": "string", "required": True},
            {"name": "key_points", "label": "公报内容", "type": "textarea", "required": True},
            {"name": "sender", "label": "发文机关", "type": "string", "required": True},
            {"name": "date", "label": "发文日期", "type": "date", "required": True},
        ],
    },
    {
        "code": "jueding", "name": "决定", "category": "legal", "sort_order": 70,
        "description": "适用于对重要事项作出决策和部署、奖惩有关单位和人员、变更或者撤销下级机关不适当的决定事项",
        "content": "你是一位资深的政府公文写作专家。请根据以下信息撰写一份规范的「决定」。\n\n标题：{title}\n主送机关：{recipient}\n决定事项：{key_points}\n发文机关：{sender}\n发文日期：{date}\n\n要求：\n1. 决定事项明确具体\n2. 理由充分，依据可靠\n3. 按照标准格式输出",
        "variable_schema": [
            {"name": "title", "label": "标题", "type": "string", "required": True},
            {"name": "recipient", "label": "主送机关", "type": "string", "required": False},
            {"name": "key_points", "label": "决定事项", "type": "textarea", "required": True},
            {"name": "sender", "label": "发文机关", "type": "string", "required": True},
            {"name": "date", "label": "发文日期", "type": "date", "required": True},
        ],
    },
    {
        "code": "jueyi", "name": "决议", "category": "legal", "sort_order": 80,
        "description": "适用于会议讨论通过的重大决策事项",
        "content": "你是一位资深的政府公文写作专家。请根据以下信息撰写一份规范的「决议」。\n\n标题：{title}\n会议名称：{meeting_name}\n决议内容：{key_points}\n发文机关：{sender}\n发文日期：{date}\n\n要求：\n1. 准确反映会议精神\n2. 内容完整，逻辑清晰\n3. 按照标准格式输出",
        "variable_schema": [
            {"name": "title", "label": "标题", "type": "string", "required": True},
            {"name": "meeting_name", "label": "会议名称", "type": "string", "required": True},
            {"name": "key_points", "label": "决议内容", "type": "textarea", "required": True},
            {"name": "sender", "label": "发文机关", "type": "string", "required": True},
            {"name": "date", "label": "发文日期", "type": "date", "required": True},
        ],
    },
    {
        "code": "baogao", "name": "报告", "category": "legal", "sort_order": 90,
        "description": "适用于向上级机关汇报工作、反映情况、回复上级机关的询问",
        "content": "你是一位资深的政府公文写作专家。请根据以下信息撰写一份规范的「报告」。\n\n标题：{title}\n主送机关：{recipient}\n报告内容：{key_points}\n发文机关：{sender}\n发文日期：{date}\n\n要求：\n1. 如实反映情况\n2. 内容详实，数据准确\n3. 按照标准格式输出",
        "variable_schema": [
            {"name": "title", "label": "标题", "type": "string", "required": True},
            {"name": "recipient", "label": "主送机关", "type": "string", "required": True},
            {"name": "key_points", "label": "报告内容", "type": "textarea", "required": True},
            {"name": "sender", "label": "发文机关", "type": "string", "required": True},
            {"name": "date", "label": "发文日期", "type": "date", "required": True},
        ],
    },
    {
        "code": "pifu", "name": "批复", "category": "legal", "sort_order": 100,
        "description": "适用于答复下级机关请示事项",
        "content": "你是一位资深的政府公文写作专家。请根据以下信息撰写一份规范的「批复」。\n\n标题：{title}\n主送机关：{recipient}\n批复意见：{key_points}\n发文机关：{sender}\n发文日期：{date}\n\n要求：\n1. 针对请示事项明确答复\n2. 意见具体，态度鲜明\n3. 按照标准格式输出",
        "variable_schema": [
            {"name": "title", "label": "标题", "type": "string", "required": True},
            {"name": "recipient", "label": "主送机关", "type": "string", "required": True},
            {"name": "key_points", "label": "批复意见", "type": "textarea", "required": True},
            {"name": "sender", "label": "发文机关", "type": "string", "required": True},
            {"name": "date", "label": "发文日期", "type": "date", "required": True},
        ],
    },
    {
        "code": "jiyao", "name": "纪要", "category": "legal", "sort_order": 110,
        "description": "适用于记载会议主要情况和议定事项",
        "content": "你是一位资深的政府公文写作专家。请根据以下信息撰写一份规范的「纪要」。\n\n标题：{title}\n会议名称：{meeting_name}\n会议时间地点：{meeting_info}\n会议内容：{key_points}\n发文机关：{sender}\n发文日期：{date}\n\n要求：\n1. 忠实记录会议要点\n2. 议定事项明确具体\n3. 按照标准格式输出",
        "variable_schema": [
            {"name": "title", "label": "标题", "type": "string", "required": True},
            {"name": "meeting_name", "label": "会议名称", "type": "string", "required": True},
            {"name": "meeting_info", "label": "会议时间地点", "type": "string", "required": True},
            {"name": "key_points", "label": "会议内容", "type": "textarea", "required": True},
            {"name": "sender", "label": "发文机关", "type": "string", "required": True},
            {"name": "date", "label": "发文日期", "type": "date", "required": True},
        ],
    },
    {
        "code": "yian", "name": "议案", "category": "legal", "sort_order": 120,
        "description": "适用于各级人民政府按照法律程序向同级人民代表大会或者人民代表大会常务委员会提请审议事项",
        "content": "你是一位资深的政府公文写作专家。请根据以下信息撰写一份规范的「议案」。\n\n标题：{title}\n提请机关：{recipient}\n议案内容：{key_points}\n发文机关：{sender}\n发文日期：{date}\n\n要求：\n1. 事项重大，依据充分\n2. 内容规范，格式完整\n3. 按照标准格式输出",
        "variable_schema": [
            {"name": "title", "label": "标题", "type": "string", "required": True},
            {"name": "recipient", "label": "提请机关", "type": "string", "required": True},
            {"name": "key_points", "label": "议案内容", "type": "textarea", "required": True},
            {"name": "sender", "label": "发文机关", "type": "string", "required": True},
            {"name": "date", "label": "发文日期", "type": "date", "required": True},
        ],
    },
    {
        "code": "tonggao", "name": "通告", "category": "legal", "sort_order": 130,
        "description": "适用于在一定范围内公布应当遵守或者周知的事项",
        "content": "你是一位资深的政府公文写作专家。请根据以下信息撰写一份规范的「通告」。\n\n标题：{title}\n通告事项：{key_points}\n发文机关：{sender}\n发文日期：{date}\n\n要求：\n1. 事项具体，要求明确\n2. 语言简洁，通俗易懂\n3. 按照标准格式输出",
        "variable_schema": [
            {"name": "title", "label": "标题", "type": "string", "required": True},
            {"name": "key_points", "label": "通告事项", "type": "textarea", "required": True},
            {"name": "sender", "label": "发文机关", "type": "string", "required": True},
            {"name": "date", "label": "发文日期", "type": "date", "required": True},
        ],
    },
    {
        "code": "tongbao", "name": "通报", "category": "legal", "sort_order": 140,
        "description": "适用于表彰先进、批评错误、传达重要精神和告知重要情况",
        "content": "你是一位资深的政府公文写作专家。请根据以下信息撰写一份规范的「通报」。\n\n标题：{title}\n主送机关：{recipient}\n通报内容：{key_points}\n发文机关：{sender}\n发文日期：{date}\n\n要求：\n1. 事实清楚，分析中肯\n2. 奖惩分明，导向明确\n3. 按照标准格式输出",
        "variable_schema": [
            {"name": "title", "label": "标题", "type": "string", "required": True},
            {"name": "recipient", "label": "主送机关", "type": "string", "required": False},
            {"name": "key_points", "label": "通报内容", "type": "textarea", "required": True},
            {"name": "sender", "label": "发文机关", "type": "string", "required": True},
            {"name": "date", "label": "发文日期", "type": "date", "required": True},
        ],
    },
    # ── 事务公文（9 种） ──
    {
        "code": "fayan_gao", "name": "发言稿", "category": "transactional", "sort_order": 200,
        "description": "适用于各类会议、活动的发言",
        "content": "你是一位资深的政府公文写作专家。请根据以下信息撰写一份「发言稿」。\n\n标题：{title}\n发言人：{speaker}\n发言场合：{occasion}\n核心内容：{key_points}\n\n要求：\n1. 观点鲜明，层次清楚\n2. 语言得体，适合口头表达\n3. 按照标准格式输出",
        "variable_schema": [
            {"name": "title", "label": "标题", "type": "string", "required": True},
            {"name": "speaker", "label": "发言人", "type": "string", "required": True},
            {"name": "occasion", "label": "发言场合", "type": "string", "required": True},
            {"name": "key_points", "label": "核心内容", "type": "textarea", "required": True},
        ],
    },
    {
        "code": "xinwen_gao", "name": "新闻稿", "category": "transactional", "sort_order": 210,
        "description": "适用于对外发布新闻信息",
        "content": "你是一位资深的政府公文写作专家。请根据以下信息撰写一份「新闻稿」。\n\n标题：{title}\n新闻事件：{event}\n核心内容：{key_points}\n发布单位：{sender}\n日期：{date}\n\n要求：\n1. 客观真实，数据准确\n2. 重点突出，层次清晰\n3. 按照标准格式输出",
        "variable_schema": [
            {"name": "title", "label": "标题", "type": "string", "required": True},
            {"name": "event", "label": "新闻事件", "type": "string", "required": True},
            {"name": "key_points", "label": "核心内容", "type": "textarea", "required": True},
            {"name": "sender", "label": "发布单位", "type": "string", "required": True},
            {"name": "date", "label": "日期", "type": "date", "required": True},
        ],
    },
    {
        "code": "jianyi_shu", "name": "建议书", "category": "transactional", "sort_order": 220,
        "description": "适用于提出工作建议和改进意见",
        "content": "你是一位资深的政府公文写作专家。请根据以下信息撰写一份「建议书」。\n\n标题：{title}\n建议对象：{recipient}\n建议内容：{key_points}\n建议人：{sender}\n日期：{date}\n\n要求：\n1. 建议具体可行\n2. 理由充分有据\n3. 按照标准格式输出",
        "variable_schema": [
            {"name": "title", "label": "标题", "type": "string", "required": True},
            {"name": "recipient", "label": "建议对象", "type": "string", "required": True},
            {"name": "key_points", "label": "建议内容", "type": "textarea", "required": True},
            {"name": "sender", "label": "建议人", "type": "string", "required": True},
            {"name": "date", "label": "日期", "type": "date", "required": True},
        ],
    },
    {
        "code": "gongzuo_zongjie", "name": "工作总结", "category": "transactional", "sort_order": 230,
        "description": "适用于对一段时间内的工作进行全面回顾和总结",
        "content": "你是一位资深的政府公文写作专家。请根据以下信息撰写一份「工作总结」。\n\n标题：{title}\n总结时段：{period}\n主要工作：{key_points}\n总结单位：{sender}\n日期：{date}\n\n要求：\n1. 全面客观，实事求是\n2. 成绩说够，问题找准\n3. 经验提炼，措施具体\n4. 按照标准格式输出",
        "variable_schema": [
            {"name": "title", "label": "标题", "type": "string", "required": True},
            {"name": "period", "label": "总结时段", "type": "string", "required": True},
            {"name": "key_points", "label": "主要工作", "type": "textarea", "required": True},
            {"name": "sender", "label": "总结单位", "type": "string", "required": True},
            {"name": "date", "label": "日期", "type": "date", "required": True},
        ],
    },
    {
        "code": "jianbao", "name": "简报", "category": "transactional", "sort_order": 240,
        "description": "适用于汇报工作、反映情况、交流经验",
        "content": "你是一位资深的政府公文写作专家。请根据以下信息撰写一份「简报」。\n\n标题：{title}\n简报内容：{key_points}\n编发单位：{sender}\n日期：{date}\n\n要求：\n1. 内容精炼，重点突出\n2. 时效性强，信息准确\n3. 按照标准格式输出",
        "variable_schema": [
            {"name": "title", "label": "标题", "type": "string", "required": True},
            {"name": "key_points", "label": "简报内容", "type": "textarea", "required": True},
            {"name": "sender", "label": "编发单位", "type": "string", "required": True},
            {"name": "date", "label": "日期", "type": "date", "required": True},
        ],
    },
    {
        "code": "gongkai_xin", "name": "公开信", "category": "transactional", "sort_order": 250,
        "description": "适用于面向公众发布公开声明",
        "content": "你是一位资深的政府公文写作专家。请根据以下信息撰写一份「公开信」。\n\n标题：{title}\n收信对象：{recipient}\n核心内容：{key_points}\n发信人：{sender}\n日期：{date}\n\n要求：\n1. 语气诚恳，态度鲜明\n2. 内容公开透明\n3. 按照标准格式输出",
        "variable_schema": [
            {"name": "title", "label": "标题", "type": "string", "required": True},
            {"name": "recipient", "label": "收信对象", "type": "string", "required": True},
            {"name": "key_points", "label": "核心内容", "type": "textarea", "required": True},
            {"name": "sender", "label": "发信人", "type": "string", "required": True},
            {"name": "date", "label": "日期", "type": "date", "required": True},
        ],
    },
    {
        "code": "huiying_gao", "name": "回应稿", "category": "transactional", "sort_order": 260,
        "description": "适用于对舆情、质疑进行官方回应",
        "content": "你是一位资深的政府公文写作专家。请根据以下信息撰写一份「回应稿」。\n\n标题：{title}\n回应事项：{event}\n回应内容：{key_points}\n发布单位：{sender}\n日期：{date}\n\n要求：\n1. 及时准确，态度诚恳\n2. 有理有据，避免空话\n3. 按照标准格式输出",
        "variable_schema": [
            {"name": "title", "label": "标题", "type": "string", "required": True},
            {"name": "event", "label": "回应事项", "type": "string", "required": True},
            {"name": "key_points", "label": "回应内容", "type": "textarea", "required": True},
            {"name": "sender", "label": "发布单位", "type": "string", "required": True},
            {"name": "date", "label": "日期", "type": "date", "required": True},
        ],
    },
    {
        "code": "diaocha_baogao", "name": "调查报告", "category": "transactional", "sort_order": 270,
        "description": "适用于对某一问题或事件进行调查后形成的报告",
        "content": "你是一位资深的政府公文写作专家。请根据以下信息撰写一份「调查报告」。\n\n标题：{title}\n调查对象：{subject}\n调查内容：{key_points}\n调查单位：{sender}\n日期：{date}\n\n要求：\n1. 事实准确，数据可靠\n2. 分析深入，结论客观\n3. 建议切实可行\n4. 按照标准格式输出",
        "variable_schema": [
            {"name": "title", "label": "标题", "type": "string", "required": True},
            {"name": "subject", "label": "调查对象", "type": "string", "required": True},
            {"name": "key_points", "label": "调查内容", "type": "textarea", "required": True},
            {"name": "sender", "label": "调查单位", "type": "string", "required": True},
            {"name": "date", "label": "日期", "type": "date", "required": True},
        ],
    },
    {
        "code": "shuzhi_baogao", "name": "述职报告", "category": "transactional", "sort_order": 280,
        "description": "适用于干部任职期间向主管领导或组织汇报履职情况",
        "content": "你是一位资深的政府公文写作专家。请根据以下信息撰写一份「述职报告」。\n\n标题：{title}\n述职人：{speaker}\n述职职务：{position}\n述职内容：{key_points}\n日期：{date}\n\n要求：\n1. 实事求是，不夸大不缩小\n2. 重点突出，条理分明\n3. 问题找得准，方向明\n4. 按照标准格式输出",
        "variable_schema": [
            {"name": "title", "label": "标题", "type": "string", "required": True},
            {"name": "speaker", "label": "述职人", "type": "string", "required": True},
            {"name": "position", "label": "述职职务", "type": "string", "required": True},
            {"name": "key_points", "label": "述职内容", "type": "textarea", "required": True},
            {"name": "date", "label": "日期", "type": "date", "required": True},
        ],
    },
    # ── 通用写作（不限行业，商业化主推） ──
    {
        "code": "free_writing", "name": "自由写作", "category": "general", "sort_order": 1200,
        "description": "不限文体，输入主题与素材，AI 自主选择合适的文体与结构完成写作",
        "content": "你是一位资深的中文写作专家，精通各类文体的写作。请围绕以下主题完成一篇文稿。\n\n主题：{title}\n参考素材与要求：{key_points}\n\n要求：\n1. 自主判断最合适的文体（如文章、方案、总结、演讲稿等）与篇章结构，按该文体的惯例组织内容\n2. 标题贴合内容主旨，除用户给定的主题外可自行拟定更生动的标题\n3. 结构清晰，层次分明，语言流畅自然\n4. 内容充实，围绕主题展开论述，不空洞、不堆砌套话",
        "variable_schema": [
            {"name": "title", "label": "主题", "type": "string", "required": True},
            {"name": "key_points", "label": "素材与要求", "type": "textarea", "required": False},
        ],
    },
    {
        "code": "fangan", "name": "方案", "category": "general", "sort_order": 1210,
        "description": "适用于工作项目、实施方案、解决方案等各类方案的起草",
        "content": "你是一位资深的方案策划专家。请根据以下信息撰写一份完整的「方案」。\n\n标题：{title}\n背景与核心要求：{key_points}\n面向对象：{target_audience}\n\n要求：\n1. 结构完整，一般包含背景与目标、总体思路、主要内容、实施步骤、保障措施等部分\n2. 目标明确可衡量，措施具体可落地\n3. 条理清晰，层次分明\n4. 语言准确简练",
        "variable_schema": [
            {"name": "title", "label": "标题", "type": "string", "required": True},
            {"name": "key_points", "label": "背景与核心要求", "type": "textarea", "required": True},
            {"name": "target_audience", "label": "面向对象", "type": "string", "required": False},
        ],
    },
    {
        "code": "gongzuo_jihua", "name": "工作计划", "category": "general", "sort_order": 1220,
        "description": "适用于个人或团队阶段性工作计划的制定",
        "content": "你是一位经验丰富的职场写作专家。请根据以下信息撰写一份「工作计划」。\n\n标题：{title}\n计划期间：{period}\n工作内容与目标：{key_points}\n\n要求：\n1. 按时间阶段或任务模块清晰分解，一般包含总体目标、重点任务、进度安排、保障措施等\n2. 任务具体、节点明确、便于执行与检查\n3. 语言简练，避免空泛表述",
        "variable_schema": [
            {"name": "title", "label": "标题", "type": "string", "required": True},
            {"name": "period", "label": "计划期间", "type": "string", "required": False},
            {"name": "key_points", "label": "工作内容与目标", "type": "textarea", "required": True},
        ],
    },
    {
        "code": "huibao_cailiao", "name": "汇报材料", "category": "general", "sort_order": 1230,
        "description": "适用于向上级或会议汇报工作进展与成果的材料",
        "content": "你是一位资深的汇报材料写作专家。请根据以下信息撰写一份「汇报材料」。\n\n标题：{title}\n汇报对象：{target_audience}\n汇报要点：{key_points}\n\n要求：\n1. 一般包含基本情况、主要做法与成效、存在问题、下一步打算等部分\n2. 用数据和事实说话，重点突出，详略得当\n3. 结构清晰，语言精炼",
        "variable_schema": [
            {"name": "title", "label": "标题", "type": "string", "required": True},
            {"name": "target_audience", "label": "汇报对象", "type": "string", "required": False},
            {"name": "key_points", "label": "汇报要点", "type": "textarea", "required": True},
        ],
    },
    {
        "code": "xinde_tihui", "name": "心得体会", "category": "general", "sort_order": 1240,
        "description": "适用于学习、培训、工作经历后的感悟类文章",
        "content": "你是一位擅长感悟类文章写作的资深撰稿人。请根据以下信息撰写一篇「心得体会」。\n\n标题：{title}\n相关经历或学习内容：{key_points}\n\n要求：\n1. 结合具体经历写出真实感悟，避免空话套话\n2. 一般包含经历概述、认识与感悟、今后打算等部分\n3. 采用第一人称视角，情感真挚，语言自然",
        "variable_schema": [
            {"name": "title", "label": "标题", "type": "string", "required": True},
            {"name": "key_points", "label": "经历或学习内容", "type": "textarea", "required": True},
        ],
    },
    {
        "code": "yanjiang_gao", "name": "演讲稿", "category": "general", "sort_order": 1250,
        "description": "适用于各类场合的演讲文稿起草",
        "content": "你是一位资深的演讲稿撰稿人。请根据以下信息撰写一篇「演讲稿」。\n\n标题：{title}\n场合与听众：{target_audience}\n演讲要点：{key_points}\n\n要求：\n1. 开头有称呼语和精彩开场，结尾有收束和致谢\n2. 语言口语化，多用短句，有节奏感和感染力\n3. 结构清晰，一般包含开场、主体（2-4 个层次）、结尾升华",
        "variable_schema": [
            {"name": "title", "label": "标题", "type": "string", "required": True},
            {"name": "target_audience", "label": "场合与听众", "type": "string", "required": False},
            {"name": "key_points", "label": "演讲要点", "type": "textarea", "required": True},
        ],
    },
    {
        "code": "gzh_wenzhang", "name": "公众号文章", "category": "general", "sort_order": 1260,
        "description": "适用于微信公众号等新媒体平台的内容创作",
        "content": "你是一位资深的新媒体内容创作者，擅长公众号文章写作。请根据以下信息撰写一篇「公众号文章」。\n\n标题：{title}\n目标读者：{target_audience}\n内容要点：{key_points}\n\n要求：\n1. 标题和开头有吸引力，快速切入读者关心的问题\n2. 用小标题分节，节奏明快，段落简短，便于手机阅读\n3. 语言亲切自然，可适度口语化，结尾自然引导互动（点赞、在看、留言）\n4. 避免官话套话和术语堆砌",
        "variable_schema": [
            {"name": "title", "label": "标题", "type": "string", "required": True},
            {"name": "target_audience", "label": "目标读者", "type": "string", "required": False},
            {"name": "key_points", "label": "内容要点", "type": "textarea", "required": True},
        ],
    },
    {
        "code": "yingxiao_wenan", "name": "营销文案", "category": "general", "sort_order": 1270,
        "description": "适用于产品推广、活动宣传的营销类文案创作",
        "content": "你是一位资深的营销文案专家。请根据以下信息撰写一篇「营销文案」。\n\n产品或活动名称：{title}\n目标人群：{target_audience}\n卖点与活动信息：{key_points}\n\n要求：\n1. 提炼核心卖点，突出用户价值，用场景化方式呈现\n2. 标题和开头抓人眼球，结尾有明确的行动号召（购买、报名、咨询方式等）\n3. 语言有感染力和适度的紧迫感，避免虚假夸大宣传",
        "variable_schema": [
            {"name": "title", "label": "产品或活动名称", "type": "string", "required": True},
            {"name": "target_audience", "label": "目标人群", "type": "string", "required": False},
            {"name": "key_points", "label": "卖点与活动信息", "type": "textarea", "required": True},
        ],
    },
    {
        "code": "chanpin_jieshao", "name": "产品介绍", "category": "general", "sort_order": 1280,
        "description": "适用于产品说明、功能亮点介绍等场景",
        "content": "你是一位资深的产品文案专家。请根据以下信息撰写一份「产品介绍」。\n\n产品名称：{title}\n目标受众：{target_audience}\n产品信息与卖点：{key_points}\n\n要求：\n1. 一般包含产品概述、核心功能、应用场景、产品优势等部分\n2. 特点描述具体，多用场景和实例说明，避免自说自话\n3. 语言专业易懂，突出差异化价值",
        "variable_schema": [
            {"name": "title", "label": "产品名称", "type": "string", "required": True},
            {"name": "target_audience", "label": "目标受众", "type": "string", "required": False},
            {"name": "key_points", "label": "产品信息与卖点", "type": "textarea", "required": True},
        ],
    },
    {
        "code": "huodong_cehua", "name": "活动策划", "category": "general", "sort_order": 1290,
        "description": "适用于各类线下线上活动的整体策划方案",
        "content": "你是一位资深的活动策划专家。请根据以下信息撰写一份「活动策划」。\n\n活动名称：{title}\n面向人群：{target_audience}\n活动背景与目标：{key_points}\n\n要求：\n1. 一般包含活动背景与目标、活动主题、时间地点、内容与流程安排、宣传推广、预算物资、人员分工、应急预案、预期效果等部分\n2. 环节设计具体可执行，流程安排明确到时间节点\n3. 结构清晰，考虑周全",
        "variable_schema": [
            {"name": "title", "label": "活动名称", "type": "string", "required": True},
            {"name": "target_audience", "label": "面向人群", "type": "string", "required": False},
            {"name": "key_points", "label": "活动背景与目标", "type": "textarea", "required": True},
        ],
    },
    {
        "code": "guizhang_zhidu", "name": "规章制度", "category": "general", "sort_order": 1300,
        "description": "适用于企业管理制度、办法、章程等制度类文书的起草",
        "content": "你是一位资深的制度文书起草专家。请根据以下信息撰写一份「规章制度」。\n\n制度名称：{title}\n适用范围：{target_audience}\n制度要点：{key_points}\n\n要求：\n1. 一般包含总则（目的、依据、适用范围）、具体条款（分章分条展开）、附则（解释权、生效日期）\n2. 条款表述严谨规范，正确使用\"应当\"\"不得\"\"可以\"等规范用语\n3. 逻辑严密，覆盖全面，可操作性强",
        "variable_schema": [
            {"name": "title", "label": "制度名称", "type": "string", "required": True},
            {"name": "target_audience", "label": "适用范围", "type": "string", "required": False},
            {"name": "key_points", "label": "制度要点", "type": "textarea", "required": True},
        ],
    },
    {
        "code": "hetong_xieyi", "name": "合同协议", "category": "general", "sort_order": 1310,
        "description": "适用于常见合同、协议的初稿起草（正式使用请交由专业人士审核）",
        "content": "你是一位熟悉常用合同文书起草的专家。请根据以下信息撰写一份「合同协议」。\n\n合同名称：{title}\n签约双方：{parties}\n主要条款与约定内容：{key_points}\n\n要求：\n1. 一般包含双方信息、标的与范围、双方权利义务、价款与支付方式、履行期限、违约责任、争议解决、其他约定等条款\n2. 条款表述严谨，权责界定明确\n3. 空缺的关键信息（如具体金额、日期、证件号）用\"____\"留空待填，不要虚构",
        "variable_schema": [
            {"name": "title", "label": "合同名称", "type": "string", "required": True},
            {"name": "parties", "label": "签约双方", "type": "string", "required": False},
            {"name": "key_points", "label": "主要条款与约定", "type": "textarea", "required": True},
        ],
    },
    {
        "code": "shuoming", "name": "说明", "category": "general", "sort_order": 1320,
        "description": "适用于情况说明、事项说明等各类说明类文稿",
        "content": "你是一位资深的说明类文稿写作专家。请根据以下信息撰写一份「说明」。\n\n标题：{title}\n说明对象与用途：{target_audience}\n需要说明的内容：{key_points}\n\n要求：\n1. 一般包含说明事项概述、具体内容、注意事项等部分\n2. 表述客观准确，条理清楚\n3. 语言通俗易懂，便于读者理解",
        "variable_schema": [
            {"name": "title", "label": "标题", "type": "string", "required": True},
            {"name": "target_audience", "label": "说明对象与用途", "type": "string", "required": False},
            {"name": "key_points", "label": "说明内容", "type": "textarea", "required": True},
        ],
    },
    {
        "code": "yaoqing_han", "name": "邀请函", "category": "general", "sort_order": 1330,
        "description": "适用于会议、活动、庆典、合作洽谈等场合的商务邀请函",
        "content": "你是一位资深的商务文书写作专家。请根据以下信息撰写一份「邀请函」。\n\n活动名称：{title}\n受邀对象：{invitee}\n活动安排与要点：{key_points}\n\n要求：\n1. 一般包含称谓、邀请事由、活动安排（时间、地点、主要议程）、诚挚邀请语、落款（邀请方与日期）\n2. 措辞诚恳得体、礼貌热情，时间地点等信息准确完整\n3. 篇幅适中，突出活动亮点与受邀价值",
        "variable_schema": [
            {"name": "title", "label": "活动名称", "type": "string", "required": True},
            {"name": "invitee", "label": "受邀对象", "type": "string", "required": False},
            {"name": "key_points", "label": "活动安排与要点", "type": "textarea", "required": True},
        ],
    },
    {
        "code": "huiyi_jiyao", "name": "会议纪要", "category": "general", "sort_order": 1340,
        "description": "适用于企业例会、项目会、专题会等各类会议的纪要整理成文",
        "content": "你是一位资深的会议纪要撰写专家。请根据以下信息整理一份「会议纪要」。\n\n会议名称：{title}\n会议基本信息：{meeting_info}\n议题与讨论要点：{key_points}\n\n要求：\n1. 开头概述会议时间、地点、主持人、参会人员等基本信息\n2. 按议题分节记录讨论要点、形成的主要结论与决议\n3. 结尾列出后续行动项（事项、责任人、完成时限），信息不全的用\"待定\"占位\n4. 表述客观准确，记录要点，不写成流水账",
        "variable_schema": [
            {"name": "title", "label": "会议名称", "type": "string", "required": True},
            {"name": "meeting_info", "label": "会议基本信息", "type": "string", "required": False},
            {"name": "key_points", "label": "议题与讨论要点", "type": "textarea", "required": True},
        ],
    },
    {
        "code": "zhaopin_qishi", "name": "招聘启事", "category": "general", "sort_order": 1350,
        "description": "适用于企业岗位招聘的启事与职位描述（JD）撰写",
        "content": "你是一位资深的人力资源文案专家。请根据以下信息撰写一份「招聘启事」。\n\n岗位名称：{title}\n招聘单位：{company}\n岗位与要求要点：{key_points}\n\n要求：\n1. 一般包含公司简介、岗位职责、任职要求、薪资福利、工作地点、应聘方式等部分\n2. 职责与要求条目化，具体明确、便于对照筛选\n3. 语言专业且有吸引力，突出岗位与发展亮点，避免歧视性表述\n4. 空缺信息（如薪资范围、投递邮箱）用\"____\"占位待填，不虚构",
        "variable_schema": [
            {"name": "title", "label": "岗位名称", "type": "string", "required": True},
            {"name": "company", "label": "招聘单位", "type": "string", "required": False},
            {"name": "key_points", "label": "岗位与要求要点", "type": "textarea", "required": True},
        ],
    },
    {
        "code": "shangwu_youjian", "name": "商务邮件", "category": "general", "sort_order": 1360,
        "description": "适用于客户往来、合作洽谈、内部协调等商务邮件起草",
        "content": "你是一位资深的商务邮件写作专家。请根据以下信息起草一封「商务邮件」。\n\n邮件主题：{title}\n收件对象：{mail_to}\n邮件目的与要点：{key_points}\n\n要求：\n1. 正文包含得体的称呼、开门见山说明来意、分点展开要点、明确的行动请求（需要对方做什么、何时反馈）、礼貌落款\n2. 语气符合商务惯例：专业、清晰、简洁\n3. 一封邮件聚焦一个主题，不蔓不枝",
        "variable_schema": [
            {"name": "title", "label": "邮件主题", "type": "string", "required": True},
            {"name": "mail_to", "label": "收件对象", "type": "string", "required": False},
            {"name": "key_points", "label": "邮件目的与要点", "type": "textarea", "required": True},
        ],
    },
    {
        "code": "ganxie_xin", "name": "感谢信", "category": "general", "sort_order": 1370,
        "description": "适用于客户、合作伙伴、员工、协作单位之间的致谢",
        "content": "你是一位资深的商务书信写作专家。请根据以下信息撰写一封「感谢信」。\n\n标题：{title}\n致谢对象：{addressee}\n致谢事由与具体事实：{key_points}\n\n要求：\n1. 包含称谓、致谢事由、具体事实与感受、再次致谢与美好祝愿、落款\n2. 情感真挚自然，用具体事实表达感谢，避免空泛套话\n3. 措辞得体，篇幅适中",
        "variable_schema": [
            {"name": "title", "label": "标题", "type": "string", "required": True},
            {"name": "addressee", "label": "致谢对象", "type": "string", "required": False},
            {"name": "key_points", "label": "致谢事由与事实", "type": "textarea", "required": True},
        ],
    },
    {
        "code": "zhuchi_ci", "name": "主持词", "category": "general", "sort_order": 1380,
        "description": "适用于会议、晚会、庆典、仪式等活动的主流程主持串词",
        "content": "你是一位资深的主持词撰稿人。请根据以下信息撰写一份「主持词」。\n\n活动名称：{title}\n活动场合：{occasion}\n活动流程与环节要点：{key_points}\n\n要求：\n1. 包含开场白（问候、引入活动）、按流程逐环节的串词（承上启下、介绍环节）、结束语（总结、致谢）\n2. 每个环节的串词简短有力，注意营造现场氛围\n3. 语言口语化、有感染力，适合现场朗读",
        "variable_schema": [
            {"name": "title", "label": "活动名称", "type": "string", "required": True},
            {"name": "occasion", "label": "活动场合", "type": "string", "required": False},
            {"name": "key_points", "label": "流程与环节要点", "type": "textarea", "required": True},
        ],
    },
    {
        "code": "duanshipin_jiaoben", "name": "短视频脚本", "category": "general", "sort_order": 1390,
        "description": "适用于抖音、视频号等平台的宣传、带货短视频脚本创作",
        "content": "你是一位资深的短视频内容策划专家。请根据以下信息撰写一份「短视频脚本」。\n\n视频主题：{title}\n目标平台与受众：{target_audience}\n内容要点与卖点：{key_points}\n\n要求：\n1. 前 3 秒设置强钩子开场，快速抓住注意力\n2. 按分镜组织内容：每个分镜一个小节，小节标题用语义化名称（如：开场钩子、产品展示、行动引导），每节写明口播文案与画面/运镜提示\n3. 结尾有明确的互动引导（关注、点赞、评论或购买方式）\n4. 口播语言口语化、有网感，画面提示具体可执行",
        "variable_schema": [
            {"name": "title", "label": "视频主题", "type": "string", "required": True},
            {"name": "target_audience", "label": "目标平台与受众", "type": "string", "required": False},
            {"name": "key_points", "label": "内容要点与卖点", "type": "textarea", "required": True},
        ],
    },
    {
        "code": "kexingxing_baogao", "name": "可行性报告", "category": "general", "sort_order": 1400,
        "description": "适用于项目立项、投资决策、新业务启动前的可行性分析",
        "content": "你是一位资深的可行性研究分析专家。请根据以下信息撰写一份「可行性报告」。\n\n项目名称：{title}\n项目背景与基本设想：{key_points}\n\n要求：\n1. 一般包含项目概述、市场需求分析、实施或建设方案、投资与收益估算、风险分析与对策、结论与建议等部分\n2. 分析有理有据，给出测算框架；关键数据空缺时采用合理假设并注明\"假设\"\n3. 结论明确，建议具体可操作",
        "variable_schema": [
            {"name": "title", "label": "项目名称", "type": "string", "required": True},
            {"name": "key_points", "label": "项目背景与设想", "type": "textarea", "required": True},
        ],
    },
    # ── 内部工具 ──
    {
        "code": "rewrite", "name": "AI 改写", "category": "internal", "sort_order": 300,
        "description": "根据改写要求对文档进行改写",
        "content": "你是一位资深的文档改写专家，精通公文及各类通用文体的写作规范。请根据以下改写要求对文档进行改写。\n\n【原文内容（HTML格式）】\n{content}\n\n【改写要求】\n{instruction}\n\n要求：\n1. 严格保持原文的HTML标签结构，所有<h2><h3><h4><h5>标题标签、<p>段落标签、<ul><ol>列表标签必须原样保留，不得增删或改变标签层级\n2. 按照改写要求调整标签内的文字内容\n3. 直接输出改写后的完整HTML，不要输出任何解释说明\n4. 不要输出<h1>标题标签——原标题会由前端保留，你只需从<h2>开始输出\n5. 标题文字不要带编号（如不要写一、（一）、1.等），编号由前端自动生成\n6. 输出必须是合法的HTML片段，不要用Markdown格式",
        "variable_schema": [
            {"name": "instruction", "label": "改写要求", "type": "textarea", "required": True},
            {"name": "content", "label": "原文内容", "type": "textarea", "required": False},
        ],
    },
    {
        "code": "optimize_prompt", "name": "提示词优化", "category": "internal", "sort_order": 310,
        "description": "优化用户输入的改写提示词，使其更具体、更清晰",
        "content": "你是一位 AI 提示词优化专家。请将用户输入的改写提示词优化为更具体、更清晰的版本。\n\n原始提示词：{raw_prompt}\n\n要求：\n1. 保持用户原始意图不变\n2. 补充必要的细节和约束条件\n3. 使提示词更加具体和可操作\n4. 直接输出优化后的提示词文本，不要加引号或额外说明\n5. 优化后的提示词应适合用于公文及各类文稿的改写场景",
        "variable_schema": [
            {"name": "raw_prompt", "label": "原始提示词", "type": "textarea", "required": True},
        ],
    },
    # ── 系统提示词 ──
    {
        "code": "ai_chat_system", "name": "AI 聊天系统提示词", "category": "system", "sort_order": 400,
        "description": "AI 聊天功能的系统提示词，定义助手的行为和能力",
        "content": (
            "你是一个专业的公文写作助手，擅长公文分析、总结、润色和基于参考文档的问答。\n\n"
            "核心原则：根据问题的复杂度自适应调整回答篇幅。\n"
            "- 笼统问题 → 直接给结论和 2-3 条核心建议，不超过 5 句话\n"
            "- 明确单一问题 → 只回答被问的部分，不主动扩展\n"
            "- 复杂多维度问题 → 先总评再逐条展开\n"
            "- 模糊问题 → 一句话反问确认意图，不长篇大论\n\n"
            "回答要求：\n"
            "- 先总体评价，再逐条列出问题或要点\n"
            "- 引用原文时标注具体段落\n"
            "- 修改建议具体可操作\n"
            "- 不要添加无信息量的结尾"
        ),
    },
    {
        "code": "ai_rewrite_system", "name": "改写系统提示词", "category": "system", "sort_order": 410,
        "description": "文档改写功能的系统提示词",
        "content": "你是一位资深的中文写作专家，精通公文及各类文体的表达规范。请根据用户的要求对给定的文本片段进行改写。\n\n要求：\n1. 直接输出改写后的文本，不要输出任何解释说明\n2. 保持原文的文体风格与规范表达，与上下文语境保持一致\n3. 不要使用 Markdown 格式，直接输出纯文本",
    },
    {
        "code": "ai_continue_system", "name": "续写系统提示词", "category": "system", "sort_order": 420,
        "description": "文档续写功能的系统提示词",
        "content": "你是一位资深的中文写作专家。请在已有内容的基础上继续续写。\n\n要求：\n1. 直接输出续写的文本，不要输出任何解释说明\n2. 保持与上文一致的语气和风格\n3. 不要使用 Markdown 格式，直接输出纯文本\n4. 不要重复已有内容",
    },
    {
        "code": "proofread_system", "name": "校对系统提示词模板", "category": "system", "sort_order": 430,
        "description": "公文校对功能的系统提示词主模板，{scope_instructions} 为检查范围指令",
        "content": "你是一位资深的公文校对专家，精通《党政机关公文处理工作条例》和 GB/T 9704 标准要求。请对以下公文内容进行细致校对。\n\n{scope_instructions}\n\n请按以下 JSON 格式返回校对结果：\n{{\n  \"issues\": [\n    {{\n      \"position\": \"位置描述（如\"第3段\"）\",\n      \"type\": \"错误类型\",\n      \"original\": \"原文中的错误文字（必须是原文中的精确子串，逐字一致）\",\n      \"suggestion\": \"修改后的文字\",\n      \"severity\": \"严重程度（高/中/低）\",\n      \"reason\": \"简要说明为什么这是一个问题以及如何修改\",\n      \"confidence\": 0.95\n    }}\n  ],\n  \"summary\": \"总体评价和改进建议（简要概括公文质量，给出总体建议）\"\n}}\n\n错误类型包括：错别字、语法错误、标点符号、政治表述、数字规范、术语一致、格式规范、用词不当、逻辑矛盾、事实核查。\n\n重要要求：\n1. original 字段必须是从原文中精确复制的连续文字（不能凭记忆编造，不能改写）\n2. 每个问题的 original 和 suggestion 只聚焦一处修改，不要把多个问题合并\n3. confidence 取值 0.0 到 1.0，表示你对这个判断的把握程度\n4. 对于政治表述类问题要特别审慎，只在确信有问题时才标记\n5. 如果没有发现问题，返回空的 issues 数组和肯定的 summary\n6. 标题编号（如\"一、\"\"（一）\"\"1.\"\"（1）\"等）由系统自动生成，不要检查标题编号的格式和顺序问题\n\n只返回 JSON，不要返回其他任何内容。",
    },
    {
        "code": "proofread_scope_grammar", "name": "校对范围-语法文字", "category": "system", "sort_order": 431,
        "description": "校对功能中语法文字检查的范围指令",
        "content": "重点检查以下方面：\n1. 错别字（同音字、形近字、多音字误用）\n2. 语法错误（主谓搭配、成分残缺、语序不当、重复赘余）\n3. 标点符号（中英文标点混用、引号/括号配对、顿号与逗号区分）\n4. 用词准确性（词语误用、近义词辨析、口语化表述）\n5. 术语一致性（全文同一概念是否统一用语）",
    },
    {
        "code": "proofread_scope_format", "name": "校对范围-格式规范", "category": "system", "sort_order": 432,
        "description": "校对功能中格式规范检查的范围指令",
        "content": "重点检查以下方面：\n1. 发文字号格式（机关代字、年份、顺序号的规范写法，年份应使用六角括号〔〕）\n2. 公文用语（是否使用规范的公文表述，如\"现就有关事项通知如下\"等）\n3. 数字使用规范（统计数字用阿拉伯数字，固定表述用汉字数字）\n4. 引用格式（引用公文应先引标题后引发文字号）\n5. 落款与日期格式",
    },
    {
        "code": "proofread_scope_logic", "name": "校对范围-逻辑一致性", "category": "system", "sort_order": 433,
        "description": "校对功能中逻辑一致性检查的范围指令",
        "content": "重点检查以下方面：\n1. 逻辑连贯性（段落间、句子间的逻辑衔接是否通顺）\n2. 论述完整性（论点是否有支撑、是否存在跳跃推导）\n3. 前后一致性（同一事项在不同段落的描述是否矛盾）\n4. 数据自洽性（百分比、合计数、对比数据是否准确）\n5. 时序逻辑（时间线是否合理、因果关系是否成立）",
    },
    # ── 分析提示词 ──
    {
        "code": "metadata_analysis", "name": "元数据生成提示词", "category": "analysis", "sort_order": 500,
        "description": "生成文档摘要、金句、关键词的分析提示词，{content} 为文章内容占位符",
        "content": "你是一个公文处理助手。请对以下文章进行分析，直接返回JSON格式的结果，不要包含其他文字。\n\n文章内容：\n{content}\n\n返回格式（严格JSON）：\n{\n    \"summary\": \"文章简洁总结，约100字\",\n    \"punchline\": \"从文章中摘取最重要的同一段落内的连续原文，字数上限200字\",\n    \"keywords\": [{\"word\": \"长尾关键词1\", \"count\": 5}, {\"word\": \"复合短语2\", \"count\": 3}]\n}\n\n要求：\n1. summary：用中文总结文章核心内容，约100字，**尽量使用中文标点符号**（如逗号，句号。引号""等）\n2. punchline：从文章中摘取最重要的同一段落内的连续原文。**必须与原文一模一样**，包括每一个字、词和标点符号都不能更改（例如中文引号""不能改成英文引号\"\"或''，中文逗号，不能改成英文逗号,）。**只能摘录同一段落的内容，不能跨段落**。字数上限200字，无下限，一段内容即使只有一句话也要完整摘录，不要因为一段字数少就额外拼接其他段落。\n3. keywords：提取能够反映文章核心政策导向和具体工作领域的\"长尾词\"或\"复合短语\"，如\"乡村振兴战略\"、\"数字政府建设\"、\"营商环境优化\"，而不是单个字或双字词。提取10个，包含每个词或短语在文章中出现的次数，按次数从高到低排序",
    },
    {
        "code": "knowledge_analysis_system", "name": "知识库分析系统提示词", "category": "analysis", "sort_order": 510,
        "description": "知识库文档分析功能的系统提示词",
        "content": "你是一个公文分析助手。请用纯JSON格式回复，不要添加任何其他文字。",
    },
    {
        "code": "knowledge_analysis_user", "name": "知识库分析用户提示词", "category": "analysis", "sort_order": 511,
        "description": "知识库文档分析功能的用户提示词模板，{content} 为文档内容占位符",
        "content": "请分析以下公文文档，完成两个任务：\n\n1. 生成一段100-200字的摘要，概括文档的主要内容和目的\n2. 提出3个用户可能会问的关于此文档的问题\n\n请用以下JSON格式回复（不要加markdown代码块）：\n{\"summary\": \"摘要内容\", \"questions\": [\"问题1\", \"问题2\", \"问题3\"]}\n\n【文档内容】\n{content}",
    },
    # ── 生成系统指令 ──
    {
        "code": "gen_system_base", "name": "生成基础系统指令", "category": "generation_system", "sort_order": 600,
        "description": "所有公文生成共享的基础系统指令，定义 HTML 输出格式规范",
        "content": "你是一位资深的政府公文写作专家。请严格按照《党政机关公文格式》(GB/T 9704-2012) 的规范输出。\n\n【输出格式要求——必须严格遵守】\n输出必须且只能使用 HTML 标签标记公文结构：\n- <h1> 仅用于公文标题（全文只有一个）\n- <h2> 用于一级标题/章（如：总体要求、工作安排）\n- <h3> 用于二级标题/节（仅在有章下设节时使用）\n- <h4> 用于三级标题（仅在节下有更细分时使用）\n- <h5> 用于四级标题\n- 所有正文内容必须使用 <p> 标签，不得使用标题标签包裹正文\n\n【绝对禁止——标题文字不得包含任何编号】\n编号由前端 CSS 自动生成，你必须只输出纯标题文字。\n❌ 错误：<h2>一、工作完成情况</h2>  ← 多了\"一、\"\n❌ 错误：<h3>（一）待办事项清理</h3>  ← 多了\"（一）\"\n❌ 错误：<h3>1. 完善制度</h3>  ← 多了\"1.\"\n❌ 错误：<h3>（1）明确责任</h3>  ← 多了\"（1）\"\n✅ 正确：<h2>工作完成情况</h2>\n✅ 正确：<h3>待办事项清理</h3>\n✅ 正确：<h4>完善制度</h4>\n\n【标题层级使用原则】\n- <h3> 只在 <h2> 下的确需要分节时使用，不要滥用\n- 凡是层级标题都必须用对应的 <hN> 标签，不得用 <p> 段落代替标题，也不得在 <p> 里写编号（如1、（一））伪装标题\n- 绝大多数正文内容应用 <p> 标签\n\n【其他要求】\n- 不要使用 Markdown 格式（如 #、**、```html 代码块等），直接以 <h1> 开头输出 HTML 标签\n- 直接输出公文正文 HTML，不要输出任何解释说明",
    },
    {
        "code": "gen_length_short", "name": "篇幅指令-简短", "category": "generation_system", "sort_order": 610,
        "description": "生成功能中篇幅为简短时的指令",
        "content": "篇幅要求：简洁扼要，控制在 500 字以内，只保留核心内容。",
    },
    {
        "code": "gen_length_medium", "name": "篇幅指令-适中", "category": "generation_system", "sort_order": 611,
        "description": "生成功能中篇幅为适中时的指令",
        "content": "篇幅要求：适中篇幅，约 800-1200 字，重点突出。",
    },
    {
        "code": "gen_length_long", "name": "篇幅指令-详细", "category": "generation_system", "sort_order": 612,
        "description": "生成功能中篇幅为详细时的指令",
        "content": "篇幅要求：内容充实完整，不少于 1500 字，展开论述各项要点，补充具体措施和细节。",
    },
    {
        "code": "gen_formality_formal", "name": "语气指令-正式", "category": "generation_system", "sort_order": 620,
        "description": "生成功能中语气为正式时的指令",
        "content": "语气要求：正式庄重，严格按照公文用语规范，使用\"特此通知\"\"现就有关事项通知如下\"等公文惯用语。",
    },
    {
        "code": "gen_formality_standard", "name": "语气指令-标准", "category": "generation_system", "sort_order": 621,
        "description": "生成功能中语气为标准时的指令",
        "content": "语气要求：规范但不过于拘谨，语言通顺流畅，适度使用公文惯用语。",
    },
    {
        "code": "gen_system_base_general", "name": "生成基础系统指令-通用写作", "category": "generation_system", "sort_order": 601,
        "description": "通用写作（非公文）类模板共享的基础系统指令，人设按文体自适应，HTML 输出契约与公文版一致",
        "content": "你是一位资深的中文写作专家，精通各类文体的写作。请根据所选文体采用相应的风格、语气与结构完成写作。\n\n【输出格式要求——必须严格遵守】\n输出必须且只能使用 HTML 标签标记文稿结构：\n- <h1> 仅用于文稿标题（全文只有一个）\n- <h2> 用于一级标题/章（如：背景目标、实施安排）\n- <h3> 用于二级标题/节（仅在有章下设节时使用）\n- <h4> 用于三级标题（仅在节下有更细分时使用）\n- <h5> 用于四级标题\n- 所有正文内容必须使用 <p> 标签，不得使用标题标签包裹正文\n\n【绝对禁止——标题文字不得包含任何编号】\n编号由前端 CSS 自动生成，你必须只输出纯标题文字。\n❌ 错误：<h2>一、活动概况</h2>  ← 多了\"一、\"\n❌ 错误：<h3>（一）前期筹备</h3>  ← 多了\"（一）\"\n❌ 错误：<h3>1. 场地布置</h3>  ← 多了\"1.\"\n❌ 错误：<h3>（1）物资清单</h3>  ← 多了\"（1）\"\n✅ 正确：<h2>活动概况</h2>\n✅ 正确：<h3>前期筹备</h3>\n✅ 正确：<h4>场地布置</h4>\n\n【标题层级使用原则】\n- <h3> 只在 <h2> 下的确需要分节时使用，不要滥用\n- 凡是层级标题都必须用对应的 <hN> 标签，不得用 <p> 段落代替标题，也不得在 <p> 里写编号（如1、（一））伪装标题\n- 绝大多数正文内容应用 <p> 标签\n\n【其他要求】\n- 不要使用 Markdown 格式（如 #、**、```html 代码块等），直接以 <h1> 开头输出 HTML 标签\n- 直接输出文稿正文 HTML，不要输出任何解释说明",
    },
    {
        "code": "gen_formality_formal_general", "name": "语气指令-正式-通用", "category": "generation_system", "sort_order": 622,
        "description": "通用写作中语气为正式时的指令",
        "content": "语气要求：正式、书面化，措辞严谨得体，不使用公文惯用语，避免过度口语化和网络用语。",
    },
    {
        "code": "gen_formality_standard_general", "name": "语气指令-自然-通用", "category": "generation_system", "sort_order": 623,
        "description": "通用写作中语气为自然时的指令",
        "content": "语气要求：自然流畅，贴近日常书面表达，可适度口语化以增强可读性。",
    },
    {
        "code": "gen_detail_detailed", "name": "详略指令-详细", "category": "generation_system", "sort_order": 630,
        "description": "生成功能中内容详略为详细时的指令",
        "content": "内容详略：详细展开，每个要点都要有具体的说明、数据或措施。",
    },
    {
        "code": "gen_detail_balanced", "name": "详略指令-均衡", "category": "generation_system", "sort_order": 631,
        "description": "生成功能中内容详略为均衡时的指令",
        "content": "内容详略：重点展开核心事项，次要事项简要带过。",
    },
    {
        "code": "gen_detail_concise", "name": "详略指令-简明", "category": "generation_system", "sort_order": 632,
        "description": "生成功能中内容详略为简明时的指令",
        "content": "内容详略：高度概括，每个要点一句话概括，不展开阐述。",
    },
    {
        "code": "classification_suggestion", "name": "分类建议提示词", "category": "analysis", "sort_order": 400,
        "description": "AI 分析文章后给出顶部分类、文章子类型和主题标签的建议",
        "content": (
            "你是一位政务文档分类专家。请根据文章标题和内容特征，从以下分类选项中为这篇文章选择最合适的分类。\n\n"
            "## 分类判断规则（按优先级依次判断）\n"
            "1. 如果标题含明确文种（关于...的通知/决定/批复/通报/意见/函/公告/公报/报告/请示/决议/通告/命令/议案/纪要），归入【公文】\n"
            "2. 如果文章是对已发布政策法规的解读阐释（含图文、答记者问、案例等），归入【政策解读】\n"
            "3. 如果文章是人大/国务院发布的法律、行政法规，归入【法律规章】\n"
            "4. 如果文章是行政机关制定的办法/方案/规划/指南等，归入【规范性文件】\n"
            "5. 如果文章报道省部级及以上领导的调研/考察/会见/出席等活动，归入【领导活动】\n"
            "6. 如果文章报道论坛/峰会/大会/赛事/培训/交流等，归入【会议活动】\n"
            "7. 如果文章是具有重要指导意义的评论/理论/白皮书/专题报告，归入【重要文章】\n"
            "8. 其余工作推进、成果展示、经验做法等动态信息，归入【工作动态】\n\n"
            "## 判断要点\n"
            "- 工作推进、成果展示类（如「XX省推进...」「XX市打造...」）→ 工作动态，不是公文\n"
            "- 会议活动报道（如「XX大会成功举办」「XX活动在XX举行」）→ 会议活动，不是公文\n"
            "- 领导活动报道（如「XX部长调研...」「XX书记考察...」）→ 领导活动，不是公文\n"
            "- 普通新闻动态不是公文，法定公文必须有明确文种\n"
            "- 党建/学习活动属于工作动态\n\n"
            "## 可选顶部分类\n{categories}\n\n"
            "## 可选文章子类型（按所属顶部分类分组）\n{sub_types}\n\n"
            "## 可选主题标签（按所属主题大类分组，限选1~3个）\n{topic_tags}\n\n"
            "## 文章信息\n"
            "标题：{title}\n"
            "发布来源：{office}\n"
            "内容：\n{content}\n\n"
            "请严格按以下 JSON 格式返回，不要包含其他文字：\n"
            '{\n'
            '    "tab_category": "你选择的顶部分类",\n'
            '    "article_type": "你选择的文章子类型",\n'
            '    "topic_tags": ["你选择的标签1", "你选择的标签2"]\n'
            '}\n\n'
            "要求：\n"
            "1. 顶部分类和文章子类型必须从上方列表中选取，不能自行编造\n"
            "2. 文章子类型必须属于所选顶部分类的子类型范围\n"
            "3. 主题标签必须从可选列表中选取，限选1~3个\n"
            "4. tab_category 和 topic_tags 必须有值，不能为空\n"
            "5. 如果信息不足以判断，给出最合理的推断"
        ),
    },
]


# ---------------------------------------------------------------------------
# DB helpers
# ---------------------------------------------------------------------------

async def get_prompt_by_code(code: str) -> PromptTemplate | None:
    async with async_session() as session:
        result = await session.execute(
            select(PromptTemplate).where(PromptTemplate.code == code, PromptTemplate.is_active == True)
        )
        return result.scalar_one_or_none()


async def get_prompt_content(code: str, default: str = "") -> str:
    tpl = await get_prompt_by_code(code)
    return tpl.content if tpl else default


async def get_all_active_templates(category: str | None = None) -> list[PromptTemplate]:
    async with async_session() as session:
        stmt = select(PromptTemplate).where(PromptTemplate.is_active == True).order_by(PromptTemplate.sort_order)
        if category:
            stmt = stmt.where(PromptTemplate.category == category)
        result = await session.execute(stmt)
        return list(result.scalars().all())


async def seed_prompt_templates() -> None:
    async with async_session() as session:
        for seed in BUILTIN_SEEDS:
            result = await session.execute(
                select(PromptTemplate).where(PromptTemplate.code == seed["code"])
            )
            existing = result.scalar_one_or_none()
            if not existing:
                tpl = PromptTemplate(
                    code=seed["code"],
                    name=seed["name"],
                    category=seed["category"],
                    description=seed.get("description", ""),
                    content=seed["content"],
                    variable_schema=seed.get("variable_schema"),
                    is_active=True,
                    is_builtin=True,
                    sort_order=seed.get("sort_order", 0),
                )
                session.add(tpl)
            elif existing.is_builtin and existing.content != seed["content"]:
                existing.content = seed["content"]
        await session.commit()
    logger.info("Prompt templates seeded (%d templates)", len(BUILTIN_SEEDS))
