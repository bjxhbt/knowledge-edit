from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select

from app.core.deps import get_current_user, require_permission
from app.core.permissions import FORMAT_TEMPLATE_MANAGE
from app.core.database import async_session
from app.models.format_template import FormatTemplate
from app.models.user import User
from app.schemas.format_template import (
    FormatTemplateCreate,
    FormatTemplateOut,
    FormatTemplateUpdate,
)

router = APIRouter()

# ── 系统内置排版模板种子 ─────────────────────────────────────────────
# 现代商务（business-modern）与前端 govStyles.GENERAL_DEFAULT_RULES 同源，
# 两处修改需保持一致（通用写作文体组的兜底排版）。

SYSTEM_SEEDS: list[dict] = [
    {
        "code": "gb-t-9704-2012",
        "name": "GB/T 9704-2012 标准公文",
        "description": "《党政机关公文格式》国家标准（GB/T 9704-2012）规定的排版样式",
        "is_system": True,
        "sort_order": 0,
        "style_rules": {
        # 结构分型：一键排版/格式校验按 profile 启用对应成分识别
        # （gov=公文全成分；general=通用；academic=论文）
        "structure": {"profile": "gov"},
        "h1": {
            "fontFamily": "'长城小标宋体A','宋体','SimSun',serif",
            "fontSize": "22",
            "textAlign": "center",
            "textIndent": "0",
            "lineHeight": "28pt",
            "fontWeight": "normal",
            "margin": "0",
            "padding": "0",
        },
        "h2": {
            "fontFamily": "'黑体','SimHei',sans-serif",
            "fontSize": "16",
            "textAlign": "left",
            "textIndent": "0",
            "lineHeight": "28pt",
            "fontWeight": "normal",
            "numbering": "cjk-comma",
            "margin": "0",
            "padding": "0",
        },
        "h3": {
            "fontFamily": "'楷体_GB2312','KaiTi_GB2312','楷体',serif",
            "fontSize": "16",
            "textAlign": "left",
            "textIndent": "0",
            "lineHeight": "28pt",
            "fontWeight": "normal",
            "numbering": "cjk-paren",
            "margin": "0",
            "padding": "0",
        },
        "h4": {
            "fontFamily": "'仿宋_GB2312','FangSong_GB2312','仿宋',serif",
            "fontSize": "16",
            "textAlign": "left",
            "textIndent": "0",
            "lineHeight": "28pt",
            "fontWeight": "normal",
            "numbering": "arabic-period",
            "margin": "0",
            "padding": "0",
        },
        "h5": {
            "fontFamily": "'仿宋_GB2312','FangSong_GB2312','仿宋',serif",
            "fontSize": "16",
            "textAlign": "left",
            "textIndent": "0",
            "lineHeight": "28pt",
            "fontWeight": "normal",
            "numbering": "arabic-paren",
            "margin": "0",
            "padding": "0",
        },
        "p": {
            "fontFamily": "'仿宋_GB2312','FangSong_GB2312','仿宋',serif",
            "fontSize": "16",
            "lineHeight": "28pt",
            "textAlign": "justify",
            "textIndent": "2em",
            "fontWeight": "normal",
            "margin": "0",
            "padding": "0",
        },
        "li": {
            "fontFamily": "'仿宋_GB2312','FangSong_GB2312','仿宋',serif",
            "fontSize": "16",
            "lineHeight": "28pt",
        },
        "list": {
            "lineHeight": "28pt",
            "margin": "0",
            "paddingLeft": "2em",
        },
        "table": {
            "width": "100%",
        },
    },
    },
    {
        "code": "business-modern",
        "name": "现代商务",
        "description": "黑体加粗标题 + 宋体小四正文，1.5 倍行距，适合方案、总结、汇报等商务文稿",
        "is_system": True,
        "sort_order": 1,
        "style_rules": {
            "structure": {"profile": "general"},
            "h1": {
                "fontFamily": "'黑体','Microsoft YaHei','微软雅黑',sans-serif",
                "fontSize": "22",
                "textAlign": "center",
                "textIndent": "0",
                "lineHeight": "1.5",
                "fontWeight": "bold",
                "margin": "0",
                "padding": "0",
            },
            "h2": {
                "fontFamily": "'黑体','Microsoft YaHei','微软雅黑',sans-serif",
                "fontSize": "16",
                "textAlign": "left",
                "textIndent": "0",
                "lineHeight": "1.5",
                "fontWeight": "bold",
                "numbering": "cjk-comma",
                "margin": "0",
                "padding": "0",
            },
            "h3": {
                "fontFamily": "'黑体','Microsoft YaHei','微软雅黑',sans-serif",
                "fontSize": "15",
                "textAlign": "left",
                "textIndent": "0",
                "lineHeight": "1.5",
                "fontWeight": "bold",
                "numbering": "cjk-paren",
                "margin": "0",
                "padding": "0",
            },
            "h4": {
                "fontFamily": "'黑体','Microsoft YaHei','微软雅黑',sans-serif",
                "fontSize": "14",
                "textAlign": "left",
                "textIndent": "0",
                "lineHeight": "1.5",
                "fontWeight": "bold",
                "numbering": "arabic-period",
                "margin": "0",
                "padding": "0",
            },
            "h5": {
                "fontFamily": "'黑体','Microsoft YaHei','微软雅黑',sans-serif",
                "fontSize": "12",
                "textAlign": "left",
                "textIndent": "0",
                "lineHeight": "1.5",
                "fontWeight": "bold",
                "numbering": "arabic-paren",
                "margin": "0",
                "padding": "0",
            },
            "p": {
                "fontFamily": "'宋体','SimSun',serif",
                "fontSize": "12",
                "lineHeight": "1.5",
                "textAlign": "justify",
                "textIndent": "2em",
                "fontWeight": "normal",
                "margin": "0",
                "padding": "0",
            },
            "li": {
                "fontFamily": "'宋体','SimSun',serif",
                "fontSize": "12",
                "lineHeight": "1.5",
            },
            "list": {
                "lineHeight": "1.5",
                "margin": "0",
                "paddingLeft": "2em",
            },
            "table": {
                "width": "100%",
            },
        },
    },
    {
        "code": "minimal-clean",
        "name": "简约通用",
        "description": "微软雅黑标题与正文、不缩进、带段前距、标题无编号，适合公众号、产品、营销类轻量文稿",
        "is_system": True,
        "sort_order": 2,
        "style_rules": {
            "structure": {"profile": "general"},
            "h1": {
                "fontFamily": "'微软雅黑','Microsoft YaHei',sans-serif",
                "fontSize": "20",
                "textAlign": "center",
                "textIndent": "0",
                "lineHeight": "1.5",
                "fontWeight": "bold",
                "margin": "0",
                "marginBottom": "13pt",
                "padding": "0",
            },
            "h2": {
                "fontFamily": "'微软雅黑','Microsoft YaHei',sans-serif",
                "fontSize": "15",
                "textAlign": "left",
                "textIndent": "0",
                "lineHeight": "1.5",
                "fontWeight": "bold",
                "numbering": "none",
                "margin": "0",
                "marginTop": "13pt",
                "padding": "0",
            },
            "h3": {
                "fontFamily": "'微软雅黑','Microsoft YaHei',sans-serif",
                "fontSize": "13",
                "textAlign": "left",
                "textIndent": "0",
                "lineHeight": "1.5",
                "fontWeight": "bold",
                "numbering": "none",
                "margin": "0",
                "marginTop": "6pt",
                "padding": "0",
            },
            "h4": {
                "fontFamily": "'微软雅黑','Microsoft YaHei',sans-serif",
                "fontSize": "12",
                "textAlign": "left",
                "textIndent": "0",
                "lineHeight": "1.5",
                "fontWeight": "bold",
                "numbering": "none",
                "margin": "0",
                "marginTop": "6pt",
                "padding": "0",
            },
            "h5": {
                "fontFamily": "'微软雅黑','Microsoft YaHei',sans-serif",
                "fontSize": "12",
                "textAlign": "left",
                "textIndent": "0",
                "lineHeight": "1.5",
                "fontWeight": "bold",
                "numbering": "none",
                "margin": "0",
                "marginTop": "6pt",
                "padding": "0",
            },
            "p": {
                "fontFamily": "'微软雅黑','Microsoft YaHei',sans-serif",
                "fontSize": "11",
                "lineHeight": "1.5",
                "textAlign": "left",
                "textIndent": "0",
                "fontWeight": "normal",
                "margin": "0",
                "padding": "0",
            },
            "li": {
                "fontFamily": "'微软雅黑','Microsoft YaHei',sans-serif",
                "fontSize": "11",
                "lineHeight": "1.5",
            },
            "list": {
                "lineHeight": "1.5",
                "margin": "0",
                "paddingLeft": "2em",
            },
            "table": {
                "width": "100%",
            },
        },
    },
    {
        "code": "academic-paper",
        "name": "学术论文",
        "description": "黑体标题 + 宋体小四正文 + 阿拉伯数字层级编号（1. / (1)），适合论文、研究报告",
        "is_system": True,
        "sort_order": 3,
        "style_rules": {
            "structure": {"profile": "academic"},
            "h1": {
                "fontFamily": "'黑体','SimHei',sans-serif",
                "fontSize": "16",
                "textAlign": "center",
                "textIndent": "0",
                "lineHeight": "1.5",
                "fontWeight": "bold",
                "margin": "0",
                "marginBottom": "13pt",
                "padding": "0",
            },
            "h2": {
                "fontFamily": "'黑体','SimHei',sans-serif",
                "fontSize": "14",
                "textAlign": "left",
                "textIndent": "0",
                "lineHeight": "1.5",
                "fontWeight": "bold",
                "numbering": "arabic-period",
                "margin": "0",
                "marginTop": "6pt",
                "padding": "0",
            },
            "h3": {
                "fontFamily": "'黑体','SimHei',sans-serif",
                "fontSize": "12",
                "textAlign": "left",
                "textIndent": "0",
                "lineHeight": "1.5",
                "fontWeight": "bold",
                "numbering": "arabic-paren",
                "margin": "0",
                "marginTop": "6pt",
                "padding": "0",
            },
            "h4": {
                "fontFamily": "'黑体','SimHei',sans-serif",
                "fontSize": "12",
                "textAlign": "left",
                "textIndent": "0",
                "lineHeight": "1.5",
                "fontWeight": "bold",
                "numbering": "none",
                "margin": "0",
                "marginTop": "6pt",
                "padding": "0",
            },
            "h5": {
                "fontFamily": "'黑体','SimHei',sans-serif",
                "fontSize": "12",
                "textAlign": "left",
                "textIndent": "0",
                "lineHeight": "1.5",
                "fontWeight": "bold",
                "numbering": "none",
                "margin": "0",
                "marginTop": "6pt",
                "padding": "0",
            },
            "p": {
                "fontFamily": "'宋体','SimSun',serif",
                "fontSize": "12",
                "lineHeight": "1.5",
                "textAlign": "justify",
                "textIndent": "2em",
                "fontWeight": "normal",
                "margin": "0",
                "padding": "0",
            },
            "li": {
                "fontFamily": "'宋体','SimSun',serif",
                "fontSize": "12",
                "lineHeight": "1.5",
            },
            "list": {
                "lineHeight": "1.5",
                "margin": "0",
                "paddingLeft": "2em",
            },
            "table": {
                "width": "100%",
            },
        },
    },
]


# ── 管理端 CRUD ──────────────────────────────────────────────────────


@router.get("", response_model=list[FormatTemplateOut])
async def list_templates(_admin: User = Depends(require_permission(FORMAT_TEMPLATE_MANAGE))):
    async with async_session() as session:
        result = await session.execute(
            select(FormatTemplate).order_by(FormatTemplate.sort_order)
        )
        return [FormatTemplateOut.model_validate(t) for t in result.scalars().all()]


@router.get("/active", response_model=list[FormatTemplateOut])
async def list_active_templates(user: User = Depends(get_current_user)):
    """所有登录用户可调用，供编辑器模板选择器使用。返回系统模板 + 当前用户的模板。"""
    async with async_session() as session:
        result = await session.execute(
            select(FormatTemplate)
            .where(
                FormatTemplate.is_active == True,
                (FormatTemplate.category == "system") | (FormatTemplate.created_by == user.id),
            )
            .order_by(FormatTemplate.sort_order)
        )
        return [FormatTemplateOut.model_validate(t) for t in result.scalars().all()]


# ── 用户自定义模板端点 ─────────────────────────────────────────────────


@router.post("/user", response_model=FormatTemplateOut, status_code=201)
async def create_user_template(
    body: FormatTemplateCreate,
    user: User = Depends(get_current_user),
):
    """用户创建自定义模板。"""
    async with async_session() as session:
        tpl = FormatTemplate(
            name=body.name,
            code=body.code,
            description=body.description,
            style_rules=body.style_rules,
            sort_order=body.sort_order,
            is_active=body.is_active,
            is_system=False,
            category="user",
            created_by=user.id,
        )
        session.add(tpl)
        await session.commit()
        await session.refresh(tpl)
        return FormatTemplateOut.model_validate(tpl)


@router.get("/my", response_model=list[FormatTemplateOut])
async def list_my_templates(user: User = Depends(get_current_user)):
    """获取当前用户创建的模板列表。"""
    async with async_session() as session:
        result = await session.execute(
            select(FormatTemplate)
            .where(FormatTemplate.created_by == user.id)
            .order_by(FormatTemplate.sort_order)
        )
        return [FormatTemplateOut.model_validate(t) for t in result.scalars().all()]


@router.put("/user/{template_id}", response_model=FormatTemplateOut)
async def update_user_template(
    template_id: str,
    body: FormatTemplateUpdate,
    user: User = Depends(get_current_user),
):
    """更新自己的自定义模板。"""
    async with async_session() as session:
        result = await session.execute(
            select(FormatTemplate).where(FormatTemplate.id == template_id)
        )
        tpl = result.scalar_one_or_none()
        if not tpl:
            raise HTTPException(404, "模板不存在")
        if str(tpl.created_by) != str(user.id):
            raise HTTPException(403, "无权修改此模板")
        if body.name is not None:
            tpl.name = body.name
        if body.description is not None:
            tpl.description = body.description
        if body.style_rules is not None:
            tpl.style_rules = body.style_rules
        if body.is_active is not None:
            tpl.is_active = body.is_active
        if body.sort_order is not None:
            tpl.sort_order = body.sort_order
        await session.commit()
        await session.refresh(tpl)
        return FormatTemplateOut.model_validate(tpl)


@router.delete("/user/{template_id}")
async def delete_user_template(
    template_id: str,
    user: User = Depends(get_current_user),
):
    """删除自己的自定义模板。"""
    async with async_session() as session:
        result = await session.execute(
            select(FormatTemplate).where(FormatTemplate.id == template_id)
        )
        tpl = result.scalar_one_or_none()
        if not tpl:
            raise HTTPException(404, "模板不存在")
        if str(tpl.created_by) != str(user.id):
            raise HTTPException(403, "无权删除此模板")
        await session.delete(tpl)
        await session.commit()
        return {"ok": True}


@router.get("/{template_id}", response_model=FormatTemplateOut)
async def get_template(
    template_id: str,
    _admin: User = Depends(require_permission(FORMAT_TEMPLATE_MANAGE)),
):
    async with async_session() as session:
        result = await session.execute(
            select(FormatTemplate).where(FormatTemplate.id == template_id)
        )
        tpl = result.scalar_one_or_none()
        if not tpl:
            raise HTTPException(404, "模板不存在")
        return FormatTemplateOut.model_validate(tpl)


@router.post("", response_model=FormatTemplateOut, status_code=201)
async def create_template(
    body: FormatTemplateCreate,
    _admin: User = Depends(require_permission(FORMAT_TEMPLATE_MANAGE)),
):
    async with async_session() as session:
        # 检查 code 唯一性
        existing = await session.execute(
            select(FormatTemplate).where(FormatTemplate.code == body.code)
        )
        if existing.scalar_one_or_none():
            raise HTTPException(400, "模板编码已存在")
        tpl = FormatTemplate(
            name=body.name,
            code=body.code,
            description=body.description,
            style_rules=body.style_rules,
            sort_order=body.sort_order,
            is_active=body.is_active,
            is_system=False,
            category=body.category,
        )
        session.add(tpl)
        await session.commit()
        await session.refresh(tpl)
        return FormatTemplateOut.model_validate(tpl)


@router.put("/{template_id}", response_model=FormatTemplateOut)
async def update_template(
    template_id: str,
    body: FormatTemplateUpdate,
    _admin: User = Depends(require_permission(FORMAT_TEMPLATE_MANAGE)),
):
    async with async_session() as session:
        result = await session.execute(
            select(FormatTemplate).where(FormatTemplate.id == template_id)
        )
        tpl = result.scalar_one_or_none()
        if not tpl:
            raise HTTPException(404, "模板不存在")
        if body.name is not None:
            tpl.name = body.name
        if body.description is not None:
            tpl.description = body.description
        if body.style_rules is not None:
            tpl.style_rules = body.style_rules
        if body.is_active is not None:
            tpl.is_active = body.is_active
        if body.sort_order is not None:
            tpl.sort_order = body.sort_order
        await session.commit()
        await session.refresh(tpl)
        return FormatTemplateOut.model_validate(tpl)


@router.delete("/{template_id}")
async def delete_template(
    template_id: str,
    _admin: User = Depends(require_permission(FORMAT_TEMPLATE_MANAGE)),
):
    async with async_session() as session:
        result = await session.execute(
            select(FormatTemplate).where(FormatTemplate.id == template_id)
        )
        tpl = result.scalar_one_or_none()
        if not tpl:
            raise HTTPException(404, "模板不存在")
        if tpl.is_system:
            raise HTTPException(400, "系统内置模板不可删除")
        await session.delete(tpl)
        await session.commit()
        return {"ok": True}


@router.post("/{template_id}/reset", response_model=FormatTemplateOut)
async def reset_template(
    template_id: str,
    _admin: User = Depends(require_permission(FORMAT_TEMPLATE_MANAGE)),
):
    """重置系统模板为种子数据。"""
    async with async_session() as session:
        result = await session.execute(
            select(FormatTemplate).where(FormatTemplate.id == template_id)
        )
        tpl = result.scalar_one_or_none()
        if not tpl:
            raise HTTPException(404, "模板不存在")
        if not tpl.is_system:
            raise HTTPException(400, "仅系统内置模板可重置")
        seed = next((s for s in SYSTEM_SEEDS if s["code"] == tpl.code), None)
        if not seed:
            raise HTTPException(400, "未找到该系统模板的种子数据")
        tpl.name = seed["name"]
        tpl.description = seed["description"]
        tpl.style_rules = seed["style_rules"]
        await session.commit()
        await session.refresh(tpl)
        return FormatTemplateOut.model_validate(tpl)


# ── 种子函数（供 main.py 调用）────────────────────────────────────────


async def seed_format_templates() -> None:
    """按 code 补插系统种子模板（存在即跳过，保留管理员对已有模板的修改）。

    早期版本仅在表为空时插入 GB/T 一套；改为逐 code upsert 后，
    新增的系统模板（现代商务/简约通用/学术论文）在已有部署上也能补齐。
    """
    async with async_session() as session:
        # 存量系统模板补 category="system"（历史数据迁移）
        await session.execute(
            FormatTemplate.__table__.update()
            .where(FormatTemplate.is_system == True)
            .values(category="system")
        )
        for seed in SYSTEM_SEEDS:
            existing = await session.execute(
                select(FormatTemplate).where(FormatTemplate.code == seed["code"])
            )
            row = existing.scalar_one_or_none()
            if row:
                # 非破坏性回填：早期种子无 structure 结构分型，补齐它（其余字段
                # 保留管理员/用户改动，不动）——一键排版与格式校验按此分型启停
                rules = row.style_rules if isinstance(row.style_rules, dict) else {}
                if "structure" not in rules:
                    row.style_rules = {**rules, "structure": seed["style_rules"].get("structure")}
                continue
            session.add(
                FormatTemplate(
                    code=seed["code"],
                    name=seed["name"],
                    description=seed["description"],
                    style_rules=seed["style_rules"],
                    is_system=True,
                    is_active=True,
                    sort_order=seed["sort_order"],
                    category="system",
                )
            )
        await session.commit()
