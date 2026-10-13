from __future__ import annotations

import json
import logging

import httpx
from sqlalchemy import select

from app.models.classification_dict import ClassificationDict
from app.services.ollama_service import strip_think

logger = logging.getLogger(__name__)

# ── 默认分类建议提示词 ──────────────────────────────────────────

_DEFAULT_CLASSIFICATION_PROMPT = (
    '你是一位政务文档分类专家。请根据文章标题和内容特征，从以下分类选项中为这篇文章'
    '选择最合适的分类。\n\n'
    '## 分类判断规则（按优先级依次判断）\n'
    '1. 如果标题含明确文种（关于...的通知/决定/批复/通报/意见/函/公告/公报/报告/请示/决议/通告/命令/议案/纪要），归入【公文】\n'
    '2. 如果文章是对已发布政策法规的解读阐释（含图文、答记者问、案例等），归入【政策解读】\n'
    '3. 如果文章是人大/国务院发布的法律、行政法规，归入【法律规章】\n'
    '4. 如果文章是行政机关制定的办法/方案/规划/指南等，归入【规范性文件】\n'
    '5. 如果文章报道省部级及以上领导的调研/考察/会见/出席等活动，归入【领导活动】\n'
    '6. 如果文章报道论坛/峰会/大会/赛事/培训/交流等，归入【会议活动】\n'
    '7. 如果文章是具有重要指导意义的评论/理论/白皮书/专题报告，归入【重要文章】\n'
    '8. 其余工作推进、成果展示、经验做法等动态信息，归入【工作动态】\n\n'
    '## 判断要点\n'
    '- 工作推进、成果展示类（如"XX省推进...""XX市打造..."）→ 工作动态，不是公文\n'
    '- 会议活动报道（如"XX大会成功举办""XX活动在XX举行"）→ 会议活动，不是公文\n'
    '- 领导活动报道（如"XX部长调研...""XX书记考察..."）→ 领导活动，不是公文\n'
    '- 普通新闻动态不是公文，法定公文必须有明确文种\n'
    '- 党建/学习活动属于工作动态\n\n'
    '## 可选顶部分类\n'
    '{categories}\n\n'
    '## 可选文章子类型（按所属顶部分类分组）\n'
    '{sub_types}\n\n'
    '## 可选主题标签（按所属主题大类分组，限选1~3个）\n'
    '{topic_tags}\n\n'
    '## 文章信息\n'
    '标题：{title}\n'
    '发布来源：{office}\n'
    '内容：\n{content}\n\n'
    '请严格按以下 JSON 格式返回，不要包含其他文字：\n'
    '{\n'
    '    "tab_category": "你选择的顶部分类",\n'
    '    "article_type": "你选择的文章子类型",\n'
    '    "topic_tags": ["你选择的标签1", "你选择的标签2"]\n'
    '}\n\n'
    '要求：\n'
    '1. 顶部分类和文章子类型必须从上方列表中选取，不能自行编造\n'
    '2. 文章子类型必须属于所选顶部分类的子类型范围\n'
    '3. 主题标签必须从可选列表中选取，限选1~3个\n'
    '4. tab_category 和 topic_tags 必须有值，不能为空\n'
    '5. 如果信息不足以判断，给出最合理的推断'
)


async def _query_classification_options(session) -> dict:
    """从数据库中查询所有分类选项，返回结构化的字典。"""
    result = await session.execute(
        select(ClassificationDict).where(
            ClassificationDict.is_deleted == False,
            ClassificationDict.is_active == True,
        ).order_by(ClassificationDict.sort_order)
    )
    all_items = result.scalars().all()

    tab_categories: list[dict] = []
    article_types: list[dict] = []
    topic_categories: list[dict] = []
    topic_tags: list[dict] = []

    for item in all_items:
        entry = {
            "id": item.id,
            "label": item.label,
            "description": item.description or "",
            "parent_id": item.parent_id,
        }
        if item.dict_type == "tab_category":
            tab_categories.append(entry)
        elif item.dict_type == "article_type":
            article_types.append(entry)
        elif item.dict_type == "topic_category":
            topic_categories.append(entry)
        elif item.dict_type == "topic_tag":
            topic_tags.append(entry)

    return {
        "tab_categories": tab_categories,
        "article_types": article_types,
        "topic_categories": topic_categories,
        "topic_tags": topic_tags,
    }


def _build_categories_text(options: dict) -> str:
    """构建顶部分类选项的文本描述。"""
    lines = []
    for cat in options["tab_categories"]:
        desc = f"（{cat['description']}）" if cat["description"] else ""
        lines.append(f"{cat['label']}{desc}")
    return "\n".join(lines)


def _build_sub_types_text(options: dict) -> str:
    """构建按顶部分类分组的文章子类型文本。"""
    lines = []
    parent_map: dict[int, str] = {c["id"]: c["label"] for c in options["tab_categories"]}
    # 按父类分组
    groups: dict[str, list[str]] = {}
    for at in options["article_types"]:
        parent_label = parent_map.get(at["parent_id"], "其他")
        if parent_label not in groups:
            groups[parent_label] = []
        groups[parent_label].append(at["label"])
    for parent_label, children in groups.items():
        lines.append(f"{parent_label}的子类型：{'、'.join(children)}")
    return "\n".join(lines)


def _build_topic_tags_text(options: dict) -> str:
    """构建按主题大类分组的主题标签文本。"""
    lines = []
    parent_map: dict[int, str] = {c["id"]: c["label"] for c in options["topic_categories"]}
    groups: dict[str, list[str]] = {}
    for tt in options["topic_tags"]:
        parent_label = parent_map.get(tt["parent_id"], "其他")
        if parent_label not in groups:
            groups[parent_label] = []
        groups[parent_label].append(tt["label"])
    for parent_label, children in groups.items():
        lines.append(f"{parent_label}：{'、'.join(children)}")
    return "\n".join(lines)


def _validate_classification(
    result: dict,
    options: dict,
) -> tuple[str | None, str | None, list[str] | None]:
    """校验 AI 返回的分类结果是否在可选范围内，逐字段校验，不合格的字段留空而非丢弃整条结果。

    返回 (tab_category, article_type, topic_tags)，各字段独立校验。
    """
    tc = (result.get("tab_category") or "").strip()
    at = (result.get("article_type") or "").strip()
    tts = result.get("topic_tags", [])
    if not isinstance(tts, list):
        tts = []

    # 校验顶部分类
    valid_tc = {c["label"] for c in options["tab_categories"]}
    if tc not in valid_tc:
        tc = None

    # 校验文章子类型是否属于所选顶部分类
    if tc and at:
        parent_map: dict[int, str] = {c["id"]: c["label"] for c in options["tab_categories"]}
        valid_at_for_tc: set[str] = set()
        for at_item in options["article_types"]:
            parent_label = parent_map.get(at_item["parent_id"])
            if parent_label == tc:
                valid_at_for_tc.add(at_item["label"])
        if at not in valid_at_for_tc:
            at = None
    elif not tc:
        at = None

    # 校验主题标签
    valid_tt = {t["label"] for t in options["topic_tags"]}
    filtered_tts = [t for t in tts if t in valid_tt]
    if not filtered_tts:
        filtered_tts = None

    return tc, at, filtered_tts


def classify_article(
    title: str,
    office: str | None,
    issue_number: str | None,
    plain_content: str,
    prompt_template: str,
    options: dict,
    timeout: float = 300.0,
    api_base: str = "",
    model: str = "",
    api_key: str = "",
) -> dict:
    """调用 AI 对单篇文章进行分类建议。

    返回建议的 tab_category、article_type、topic_tags。
    如果 AI 调用或校验失败，抛出异常。
    """
    # 构建分类选项文本
    categories_text = _build_categories_text(options)
    sub_types_text = _build_sub_types_text(options)
    topic_tags_text = _build_topic_tags_text(options)

    content = plain_content[:4000]

    tpl = prompt_template or _DEFAULT_CLASSIFICATION_PROMPT
    prompt = (
        tpl.replace("{categories}", categories_text)
        .replace("{sub_types}", sub_types_text)
        .replace("{topic_tags}", topic_tags_text)
        .replace("{title}", title)
        .replace("{office}", office or "")
        .replace("{issue_number}", issue_number or "")
        .replace("{content}", content)
    )

    logger.info(
        "[classify_article] start, title=%s, api_base=%s, model=%s",
        title[:60], api_base, model,
    )

    headers = {"Content-Type": "application/json"}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"

    with httpx.Client(
        base_url=api_base,
        timeout=timeout,
        headers=headers,
    ) as client:
        payload = {
            "model": model,
            "messages": [{"role": "user", "content": prompt}],
            "stream": False,
            "temperature": 0.3,
        }
        resp = client.post("/chat/completions", json=payload)
        resp.raise_for_status()
        data = resp.json()
        raw_content = (
            data.get("choices", [{}])[0].get("message", {}).get("content", "")
        )
        # Strip <think> reasoning (DeepSeek-R1) before JSON parsing
        raw_content = strip_think(raw_content)
        logger.info(
            "[classify_article] response status=%d, raw_content_len=%d",
            resp.status_code, len(raw_content),
        )
        logger.debug(
            "[classify_article] raw response: %s", raw_content[:500],
        )

    # 清理可能的 markdown 代码块标记
    raw_content = raw_content.strip()
    if raw_content.startswith("```"):
        raw_content = raw_content.split("\n", 1)[-1]
        raw_content = raw_content.rsplit("```", 1)[0]
        raw_content = raw_content.strip()

    result = json.loads(raw_content)
    logger.info("[classify_article] JSON parsed OK")

    # 校验结果合法性
    tc, at, tts = _validate_classification(result, options)
    if tc is None:
        raise ValueError(
            f"AI 返回的分类值不在可选范围内: "
            f"tab_category={result.get('tab_category')}, "
            f"article_type={result.get('article_type')}"
        )

    return {
        "tab_category": tc,
        "article_type": at,
        "topic_tags": tts or [],
    }
