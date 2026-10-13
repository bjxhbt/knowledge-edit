from __future__ import annotations

import asyncio
import io
import json
import logging
import os
import re
import tempfile
import time
from datetime import date, datetime

import httpx
import openpyxl

logger = logging.getLogger(__name__)

# 模板表头 → 内部字段名映射（不带星号，匹配时自动去除表头末尾的 *）
_TEMPLATE_FIELD_MAP = {
    "标题": "title",
    "顶部分类": "tab_category",
    "文章子类型": "article_type",
    "主题分类": "topic_tags",
    "发布来源": "office",
    "信息来源": "office",
    "发文字号": "issue_number",
    "来源": "source_from",
    "发布日期": "issue_date",
    "时间": "issue_date",
    "原文链接": "source_url",
    "链接": "source_url",
    "正文内容": "full_content",
    "富文本内容": "full_content",
}

# 字段长度限制（与数据库模型 gov_article.py 中的 String(N) 保持一致）
_FIELD_LENGTH_LIMITS = {
    "title": ("标题", 512),
    "office": ("发布来源", 255),
    "source_from": ("来源", 32),
    "issue_number": ("发文字号", 128),
    "source_url": ("原文链接", 1024),
    "tab_category": ("顶部分类", 64),
    "article_type": ("文章子类型", 64),
    "topic_tags": ("主题分类", 1024),
}

# ---------------------------------------------------------------------------
# 原始数据导入（CSV 数据库导出格式）
# ---------------------------------------------------------------------------

# 数据库列名 → 内部字段名映射（CSV 原始导入用，直接按 gov_article 字段名对齐）
_RAW_FIELD_MAP = {
    "id": "id",
    "title": "title",
    "tab_category": "tab_category",
    "article_type": "article_type",
    "doc_type": "doc_type",
    "office": "office",
    "topic_tags": "topic_tags",
    "source_from": "source_from",
    "issue_date": "issue_date",
    "issue_number": "issue_number",
    "full_content": "full_content",
    "source_url": "source_url",
    "content_summary": "content_summary",
    "keywords": "keywords",
    "punchline": "punchline",
    "toc": "toc",
    "meta_status": "meta_status",
    "meta_error": "meta_error",
    "is_synced": "is_synced",
    "is_deleted": "is_deleted",
    "create_time": "create_time",
    "update_time": "update_time",
}

# 用于识别 CSV 是否为「原始数据导出」的标志列（普通模板不含这些列）
_RAW_MARKER_COLUMNS = {"meta_status", "content_summary"}

# ---------------------------------------------------------------------------
# In-memory task tracking
# ---------------------------------------------------------------------------

_import_tasks: dict[str, "ImportTask"] = {}


class ImportTask:
    def __init__(self, task_id: str):
        self.task_id = task_id
        self.status = "pending"  # pending | parsing | importing | classifying | syncing | completed | failed | cancelled
        self.phase = ""
        self.total = 0
        self.processed = 0
        self.succeeded = 0
        self.failed = 0
        self.batch = 0
        self.total_batches = 0
        self.current_title = ""
        self.errors: list[dict] = []
        self._rows: list[dict] = []  # parsed Excel rows
        self._article_ids: list[str] = []  # created article IDs
        self._article_row_indices: list[int] = []  # 对应文章在 _rows 中的索引（从 0 开始），用于映射回 Excel 行号
        self._cancelled = False
        self.created_at = datetime.now()
        self.completed_at: datetime | None = None
        # 全局进度百分比（后端计算，前端直接使用，避免前后端对齐问题）
        self._percent: int = 0
        # 是否为原始数据导入模式（CSV 数据库导出格式，跳过 AI 分类和元数据生成）
        self._is_raw: bool = False

    def to_dict(self) -> dict:
        return {
            "task_id": self.task_id,
            "status": self.status,
            "phase": self.phase,
            "total": self.total,
            "processed": self.processed,
            "percent": self._percent,
            "succeeded": self.succeeded,
            "failed": self.failed,
            "batch": self.batch,
            "total_batches": self.total_batches,
            "current_title": self.current_title,
            "errors": self.errors[-100:],
        }


# ---------------------------------------------------------------------------
# 数据库 + 临时文件持久化辅助函数
# 多 worker 环境下任务状态存数据库、大数据（rows）存临时文件，避免内存隔离导致 404
# ---------------------------------------------------------------------------

# 写库节流间隔（秒）：run_import_task 执行期间每 5 秒同步一次状态到数据库
_DB_SYNC_INTERVAL = 5.0


def _rows_file_path(task_id: str) -> str:
    """返回指定任务的临时 rows 文件绝对路径。

    统一存放到系统临时目录，文件名形如 import_{task_id}.json。
    跨 worker 可共享同一文件系统（容器内 /tmp）。
    """
    return os.path.join(tempfile.gettempdir(), f"import_{task_id}.json")


def write_rows_to_file(task_id: str, rows: list) -> None:
    """将解析后的 Excel/CSV 行数据序列化为 JSON 写入临时文件。

    rows 中可能含 date/datetime 等非 JSON 原生类型，统一用 default=str 转字符串，
    读取时由调用方按字段语义重新解析（日期字段在 run_import_task 内本就做了字符串解析）。
    """
    file_path = _rows_file_path(task_id)
    with open(file_path, "w", encoding="utf-8") as f:
        json.dump(rows, f, ensure_ascii=False, default=str)


def read_rows_from_file(task_id: str) -> list | None:
    """从临时文件读取 rows，文件不存在或解析失败返回 None。"""
    file_path = _rows_file_path(task_id)
    if not os.path.exists(file_path):
        return None
    try:
        with open(file_path, "r", encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, list) else None
    except (json.JSONDecodeError, OSError) as e:
        logger.warning("[import] 读取临时文件 %s 失败: %s", file_path, e)
        return None


def delete_rows_file(task_id: str) -> None:
    """删除临时 rows 文件，忽略不存在错误。"""
    file_path = _rows_file_path(task_id)
    try:
        if os.path.exists(file_path):
            os.remove(file_path)
    except OSError as e:
        logger.warning("[import] 删除临时文件 %s 失败: %s", file_path, e)


async def save_task_to_db(task: "ImportTask") -> None:
    """将内存中的 ImportTask 对象状态 upsert 到数据库。

    采用先查后写策略：存在则更新，不存在则插入（避免依赖数据库原生 upsert 语法差异）。
    errors 字段截取最近 100 条写库，避免无限增长。
    """
    from app.core.database import async_session
    from app.models.import_task import ImportTask as ImportTaskModel

    async with async_session() as session:
        existing = await session.get(ImportTaskModel, task.task_id)
        # errors 只持久化最近 100 条，防止超大字段
        errors_json = json.dumps(task.errors[-100:], ensure_ascii=False)
        if existing:
            # 更新已有记录的所有可变字段
            existing.status = task.status
            existing.phase = task.phase[:200] if task.phase else ""
            existing.total = task.total
            existing.processed = task.processed
            existing.succeeded = task.succeeded
            existing.failed = task.failed
            existing.batch = task.batch
            existing.total_batches = task.total_batches
            existing.percent = task._percent
            existing.current_title = (task.current_title or "")[:200]
            existing.errors = errors_json
            existing.is_raw = task._is_raw
            existing.completed_at = task.completed_at
        else:
            # 首次创建记录
            row = ImportTaskModel(
                id=task.task_id,
                status=task.status,
                phase=task.phase[:200] if task.phase else "",
                total=task.total,
                processed=task.processed,
                succeeded=task.succeeded,
                failed=task.failed,
                batch=task.batch,
                total_batches=task.total_batches,
                percent=task._percent,
                current_title=(task.current_title or "")[:200],
                errors=errors_json,
                is_raw=task._is_raw,
                completed_at=task.completed_at,
            )
            session.add(row)
        await session.commit()


async def load_task_from_db(task_id: str) -> dict | None:
    """从数据库读取任务，返回字典；不存在返回 None。

    返回的 dict 字段名与 ImportTask.to_dict() 对齐，方便复用现有 schema。
    errors 字段从 JSON 字符串反序列化为 list。
    """
    from app.core.database import async_session
    from app.models.import_task import ImportTask as ImportTaskModel

    async with async_session() as session:
        row = await session.get(ImportTaskModel, task_id)
        if not row:
            return None
        # 反序列化 errors，异常时降级为空列表
        try:
            errors = json.loads(row.errors) if row.errors else []
        except json.JSONDecodeError:
            errors = []
        return {
            "task_id": row.id,
            "status": row.status,
            "phase": row.phase or "",
            "total": row.total,
            "processed": row.processed,
            "percent": row.percent,
            "succeeded": row.succeeded,
            "failed": row.failed,
            "batch": row.batch,
            "total_batches": row.total_batches,
            "current_title": row.current_title or "",
            "errors": errors[-100:] if isinstance(errors, list) else [],
            "is_raw": row.is_raw,
        }


async def update_task_status_in_db(task_id: str, **fields) -> None:
    """部分更新数据库中任务的指定字段。

    用于取消等场景：只改 status，不需要加载整行。
    若任务不存在则静默跳过（可能是已清理或尚未写入）。
    """
    from app.core.database import async_session
    from app.models.import_task import ImportTask as ImportTaskModel

    async with async_session() as session:
        row = await session.get(ImportTaskModel, task_id)
        if not row:
            return
        for key, value in fields.items():
            # 只更新模型上确实存在的字段，防御性过滤非法字段名
            if hasattr(row, key):
                setattr(row, key, value)
        await session.commit()


def _excel_text_to_html(text: str) -> str:
    """将 Excel 单元格纯文本转为 HTML，保留换行格式。
    
    规则：
    1. 两个以上连续换行 → 段落分隔（<p> 标签）
    2. 单个换行 → <br> 行内换行
    3. 空 / 纯空白 → 返回空字符串
    """
    if not text or not text.strip():
        return ""

    # 转义 HTML 特殊字符
    text = text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")

    # 统一换行符
    text = text.replace("\r\n", "\n").replace("\r", "\n")

    # 按双换行分段
    paragraphs = re.split(r"\n{2,}", text)

    html_parts = []
    for para in paragraphs:
        para = para.strip()
        if not para:
            continue
        # 段内单换行转 <br>
        para = para.replace("\n", "<br>")
        html_parts.append(f"<p>{para}</p>")

    if not html_parts:
        return ""

    return "\n".join(html_parts)


def _parse_csv(source: bytes, filename: str = "") -> tuple[list[dict], int, list[dict], bool]:
    """解析 CSV 文件（数据库导出格式），返回 (valid_rows, invalid_count, errors, is_raw)。

    与 _parse_excel 不同，CSV 原始导入模式不做内容校验和 HTML 转换，
    按数据库列名原样读取，保留所有字段值。
    """
    import csv
    import io as _io

    # 尝试 UTF-8，失败则尝试 GBK（Windows 导出常见编码）
    text = None
    for encoding in ("utf-8-sig", "utf-8", "gbk", "gb18030"):
        try:
            text = source.decode(encoding)
            break
        except (UnicodeDecodeError, LookupError):
            continue
    if text is None:
        raise ValueError("CSV 文件编码无法识别（尝试了 UTF-8 / GBK / GB18030）")

    reader = csv.DictReader(_io.StringIO(text))
    if not reader.fieldnames:
        raise ValueError("CSV 文件无表头行")

    # 检测是否为原始数据导出格式（含 meta_status 或 content_summary 列）
    header_set = {h.strip() for h in reader.fieldnames if h}
    is_raw = bool(header_set & _RAW_MARKER_COLUMNS)

    valid_rows: list[dict] = []
    errors: list[dict] = []

    for row_idx, row in enumerate(reader, 2):
        # 整行均为空时跳过
        if not any((v or "").strip() for v in row.values()):
            continue

        row_data = {}
        for col_name, col_val in row.items():
            if not col_name:
                continue
            col_name = col_name.strip()
            internal_name = _RAW_FIELD_MAP.get(col_name)
            if not internal_name:
                continue
            val = col_val.strip() if isinstance(col_val, str) else col_val
            row_data[internal_name] = val if val else ""

        # 原始模式仅校验标题非空（其余字段原样保留，包括空元数据）
        title = row_data.get("title", "")
        if not title:
            errors.append({"row": row_idx, "title": "", "reason": "标题为空"})
            continue

        valid_rows.append(row_data)

    return valid_rows, len(errors), errors, is_raw


def _parse_file(source: io.BytesIO, filename: str = "") -> tuple[list[dict], int, list[dict], bool]:
    """统一文件解析入口，返回 (valid_rows, invalid_count, errors, is_raw)。

    - .xlsx/.xls：走 _parse_excel，is_raw 固定为 False
    - .csv：走 _parse_csv，根据表头自动判断 is_raw
    """
    name = (filename or "").lower()
    if name.endswith(".csv"):
        raw_bytes = source.getvalue() if hasattr(source, "getvalue") else source
        return _parse_csv(raw_bytes, filename)
    else:
        valid_rows, invalid_count, errors = _parse_excel(source, filename)
        return valid_rows, invalid_count, errors, False


def _parse_excel(source: str | io.BytesIO, filename: str = "") -> tuple[list[dict], int, list[dict]]:
    """解析 Excel 文件，返回 (valid_rows, invalid_count, errors)。
    支持 .xlsx（openpyxl）和 .xls（xlrd）两种格式。
    source 可以是文件路径（str）或 BytesIO 对象。
    """
    import io

    is_bytesio = isinstance(source, io.BytesIO)
    name = filename or (source if isinstance(source, str) else "")
    is_xls = name.lower().endswith(".xls") and not name.lower().endswith(".xlsx")

    if is_xls:
        import xlrd
        if is_bytesio:
            wb = xlrd.open_workbook(file_contents=source.getvalue())
        else:
            wb = xlrd.open_workbook(source)
        ws = wb.sheet_by_index(0)
        headers = [ws.cell_value(0, col) for col in range(ws.ncols)]
        raw_rows = []
        for i in range(1, ws.nrows):
            raw_rows.append([ws.cell_value(i, col) for col in range(ws.ncols)])
    else:
        if is_bytesio:
            wb = openpyxl.load_workbook(source, data_only=True)
        else:
            wb = openpyxl.load_workbook(source, data_only=True)
        ws = wb.active
        headers = [cell.value for cell in ws[1]]
        raw_rows = list(ws.iter_rows(min_row=2, values_only=True))

    # 按表头名称建立列映射
    col_map = {}
    for idx, h in enumerate(headers):
        if h:
            col_map[str(h).strip()] = idx

    # 构建去除星号后的表头映射（"标题*" → "标题"）
    clean_col_map = {}
    for col_name, col_idx in col_map.items():
        clean_name = col_name.rstrip("*")
        clean_col_map[clean_name] = col_idx

    valid_rows: list[dict] = []
    errors: list[dict] = []

    for row_idx, row in enumerate(raw_rows, 2):
        # 整行均为空时提前终止，避免 Excel 末尾大量空行膨胀 errors 列表
        if all(v is None for v in row):
            break

        row_data = {}
        for col_name, col_idx in clean_col_map.items():
            internal_name = _TEMPLATE_FIELD_MAP.get(col_name)
            if not internal_name:
                continue
            val = row[col_idx] if col_idx < len(row) else None
            if isinstance(val, str):
                val = val.strip()
            elif isinstance(val, datetime):
                val = val.date()
            elif isinstance(val, date):
                val = val
            row_data[internal_name] = val if val else ""

        # 校验必填字段
        title = row_data.get("title", "")
        source = row_data.get("source_from", "")
        content = row_data.get("full_content", "")
        row_errors: list[str] = []

        if not title:
            row_errors.append("标题为空")
        if not source:
            row_errors.append("来源为空")
        if not content:
            row_errors.append("正文内容为空")

        # 校验日期格式
        issue_date_val = row_data.get("issue_date")
        if issue_date_val and isinstance(issue_date_val, str):
            try:
                datetime.strptime(issue_date_val, "%Y-%m-%d")
            except ValueError:
                row_errors.append(f"日期格式不正确「{issue_date_val}」（期望 YYYY-MM-DD）")

        # 校验字段长度
        for field_name, (label, max_len) in _FIELD_LENGTH_LIMITS.items():
            val = row_data.get(field_name, "")
            if val and len(str(val)) > max_len:
                row_errors.append(f"{label}超过{max_len}个字符（当前{len(str(val))}个）")

        if row_errors:
            errors.append({"row": row_idx, "title": str(title)[:60], "reason": "；".join(row_errors)})
        else:
            # 正文内容保留 Excel 换行格式：纯文本 → HTML
            raw_content = row_data.get("full_content", "")
            if raw_content and "<" not in raw_content:
                row_data["full_content"] = _excel_text_to_html(raw_content)
            elif raw_content:
                # 已是 HTML，清洗 <style>/<script>/注释块
                row_data["full_content"] = _sanitize_html(raw_content)
            valid_rows.append(row_data)

    return valid_rows, len(errors), errors


def _build_single_prompt(
    row: dict,
    categories_text: str,
    sub_types_text: str,
    topic_tags_text: str,
    prompt_template: str | None,
) -> str:
    """构建单条分类的 prompt。"""
    title = row.get("title", "")
    office = row.get("office", "")
    content_raw = (row.get("full_content", "") or "")[:4000]
    content_plain = _RE_HTML_TAG.sub("", content_raw) if "<" in content_raw else content_raw

    articles_text = f"\n标题：{title}\n发布来源：{office}\n内容：\n{content_plain}\n"

    default_prompt = (
        '你是一位政务文档分类专家。请为以下文章选择最合适的分类。\n\n'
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
        '## 可选顶部分类\n{categories}\n\n'
        '## 可选文章子类型（按所属顶部分类分组）\n{sub_types}\n\n'
        '## 可选主题标签（按所属主题大类分组，限选1~3个）\n{topic_tags}\n\n'
        '## 待分类文章\n{articles}\n\n'
        '请严格按以下 JSON 格式返回，不要包含其他文字：\n'
        '{\n'
        '    "tab_category": "你选择的顶部分类",\n'
        '    "article_type": "你选择的文章子类型",\n'
        '    "topic_tags": ["你选择的标签1", "你选择的标签2"]\n'
        '}\n\n'
        '要求：\n'
        '1. 顶部分类和文章子类型必须从上方列表选取\n'
        '2. 文章子类型必须属于所选顶部分类的子类型范围\n'
        '3. 主题标签从可选列表选取，限选1~3个\n'
        '4. tab_category 和 topic_tags 必须有值，不能为空'
    )

    tpl = prompt_template or default_prompt
    prompt = (
        tpl.replace("{categories}", categories_text)
        .replace("{sub_types}", sub_types_text)
        .replace("{topic_tags}", topic_tags_text)
        .replace("{articles}", articles_text)
        .replace("{title}", title)
        .replace("{office}", office or "")
        .replace("{content}", content_plain)
    )
    return prompt


_RE_HTML_TAG = re.compile(r'<[^>]+>')
_RE_STYLE_BLOCK = re.compile(r'<style[^>]*>[\s\S]*?</style>', re.IGNORECASE)
_RE_SCRIPT_BLOCK = re.compile(r'<script[^>]*>[\s\S]*?</script>', re.IGNORECASE)
_RE_HTML_COMMENT = re.compile(r'<!--[\s\S]*?-->')


class AIServerError(Exception):
    """AI 服务端可恢复错误（5xx / 超时 / 连接失败），适合重试。"""


def _sanitize_html(html: str) -> str:
    """清洗 HTML 正文，移除 <style>/<script>/注释等对展示无意义的块。"""
    t = _RE_STYLE_BLOCK.sub('', html)
    t = _RE_SCRIPT_BLOCK.sub('', t)
    t = _RE_HTML_COMMENT.sub('', t)
    return t


def _call_ai(prompt: str, timeout: float, api_base: str, model: str, api_key: str) -> str:
    """调用 AI 对话模型，返回原始文本响应。

    异常分类：
    - AIServerError: 服务端错误（5xx）或网络超时/连接失败，属于可重试错误
    - httpx.HTTPStatusError (4xx): 客户端错误，重试无意义
    """
    headers = {"Content-Type": "application/json"}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"

    try:
        with httpx.Client(base_url=api_base, timeout=timeout, headers=headers) as client:
            payload = {
                "model": model,
                "messages": [{"role": "user", "content": prompt}],
                "stream": False,
                "temperature": 0.3,
            }
            resp = client.post("/chat/completions", json=payload)
            resp.raise_for_status()
            data = resp.json()
            return data.get("choices", [{}])[0].get("message", {}).get("content", "")
    except (httpx.TimeoutException, httpx.ConnectError, httpx.PoolTimeout) as e:
        # 网络超时或连接失败，属于服务端可恢复错误
        raise AIServerError(f"AI 服务连接超时: {e}") from e
    except httpx.HTTPStatusError as e:
        if e.response.status_code >= 500:
            # 5xx 服务端错误，可重试
            raise AIServerError(f"AI 服务端错误 {e.response.status_code}: {e}") from e
        # 4xx 客户端错误，重试无意义，直接抛出原始异常
        raise


def _parse_ai_json(raw: str) -> list[dict] | dict:
    """解析 AI 返回的 JSON，处理 markdown 代码块包裹和双花括号。"""
    raw = raw.strip()
    if not raw:
        raise ValueError("AI 返回内容为空")

    # 清理 markdown 代码块标记
    if raw.startswith("```"):
        raw = raw.split("\n", 1)[-1]
        raw = raw.rsplit("```", 1)[0]
        raw = raw.strip()

    # AI 偶尔返回 {{ }} 双花括号（从 prompt 模板学习了转义格式），修复为单花括号
    if raw.startswith("{{"):
        raw = "{" + raw[2:]
        if raw.endswith("}}"):
            raw = raw[:-2] + "}"

    try:
        return json.loads(raw)
    except json.JSONDecodeError as e:
        raise ValueError(f"AI 返回不是合法 JSON: {e}")


def _classify_single_sync(
    row: dict,
    prompt_template: str | None,
    options: dict,
    timeout: float,
    api_base: str,
    model: str,
    api_key: str,
    max_retries: int = 5,
    base_delay: float = 4.0,
) -> dict:
    """调用 AI 对单篇文章分类，返回分类结果 dict。

    重试策略：
    - 503/超时/连接失败(AIServerError): 最多重试 max_retries 次，指数退避
    - 4xx 客户端错误: 仅重试 1 次（可能是临时性参数问题）
    - 分类校验失败(ValueError): 最多重试 2 次（AI 输出格式问题，多次重试有望纠正）
    """
    from app.services.classification_service import (
        _build_categories_text,
        _build_sub_types_text,
        _build_topic_tags_text,
        _validate_classification,
    )

    categories_text = _build_categories_text(options)
    sub_types_text = _build_sub_types_text(options)
    topic_tags_text = _build_topic_tags_text(options)
    prompt = _build_single_prompt(row, categories_text, sub_types_text, topic_tags_text, prompt_template)

    last_err = None
    # 根据错误类型动态调整剩余重试次数
    remaining_retries = max_retries
    attempt = 0

    while remaining_retries >= 0:
        try:
            raw = _call_ai(prompt, timeout, api_base, model, api_key)
            logger.debug("[_classify_single_sync] AI response length=%d, first 300 chars: %s",
                         len(raw), raw[:300])

            parsed = _parse_ai_json(raw)
            if isinstance(parsed, list):
                parsed = parsed[0] if parsed else {}

            tc, at, tts = _validate_classification(parsed, options)

            # 如果 tab_category 被校验过滤为 None，视为分类失败，纳入重试
            if not tc:
                raise ValueError(
                    f"AI 返回的 tab_category「{parsed.get('tab_category')}」不在合法分类列表中"
                )

            return {"tab_category": tc, "article_type": at or "", "topic_tags": tts or []}
        except AIServerError as e:
            # 503/超时/连接失败：指数退避重试，最多 max_retries 次
            last_err = e
            logger.warning("[_classify_single_sync] 服务端错误 attempt %d, remaining %d: %s",
                           attempt + 1, remaining_retries, e)
            if remaining_retries > 0:
                delay = base_delay * (2 ** attempt)
                logger.info("[_classify_single_sync] 等待 %.1f 秒后重试...", delay)
                time.sleep(delay)
                remaining_retries -= 1
                attempt += 1
            else:
                break
        except httpx.HTTPStatusError as e:
            # 4xx 客户端错误（认证失败/参数错误/模型不存在等），重试无意义
            logger.error("[_classify_single_sync] 客户端错误(4xx)，不重试: %s", e)
            raise
        except (ValueError, Exception) as e:
            # 分类校验失败 / JSON 解析失败等：最多重试 2 次
            last_err = e
            logger.warning("[_classify_single_sync] 分类/解析错误 attempt %d: %s", attempt + 1, e)
            retries_used = max_retries - remaining_retries
            if retries_used < 2:
                time.sleep(base_delay)
                remaining_retries -= 1
                attempt += 1
            else:
                break

    raise last_err


def _parse_jsonb_field(val: str, field_name: str = ""):
    """将 CSV 中的 JSONB 字段字符串反序列化为 Python 对象。

    keywords 格式: [{"word": "xxx", "count": 4}, ...]
    toc 格式: [{"level": 1, "text": "xxx"}, ...] 或 []
    空字符串或 "null" 返回 None。
    """
    if not val or not isinstance(val, str) or not val.strip():
        return None
    s = val.strip()
    if s.lower() in ("null", "none"):
        return None
    try:
        return json.loads(s)
    except json.JSONDecodeError:
        logger.debug("[import] JSONB 字段%s反序列化失败，值前 100 字符: %s", field_name, s[:100])
        return None


def _parse_datetime_field(val: str, field_name: str = ""):
    """解析 CSV 中的时间字段，支持带时区和不带时区的 ISO 格式。

    特别处理 CSV 导出格式 "2025-01-15 10:30:00.123 +0800"：
    1. 无冒号时区 "+0800" → "+08:00"（fromisoformat 不支持无冒号）
    2. 时区前的空格去掉（fromisoformat 不支持 "...+08:00" 中间有空格）
    """
    if not val or not isinstance(val, str) or not val.strip():
        return None
    s = val.strip()
    # 处理无冒号时区格式：末尾的 +0800 / -0500 → +08:00 / -05:00
    s = re.sub(r'\s*([+-])(\d{2})(\d{2})$', r'\1\2:\3', s)
    try:
        # fromisoformat 支持 "2025-01-15 10:30:00+08:00" 和 "2025-01-15T10:30:00+08:00"
        return datetime.fromisoformat(s)
    except ValueError:
        logger.debug("[import] 时间字段%s解析失败: %s", field_name, s)
        return None


def _parse_bool(val) -> bool:
    """将 CSV 中的布尔字段解析为 Python bool。"""
    if isinstance(val, bool):
        return val
    if not val:
        return False
    s = str(val).strip().lower()
    return s in ("true", "1", "t", "yes", "y")


async def run_import_task(task_id: str) -> None:
    """执行后台导入任务。
    
    四个阶段：
    1. 解析 Excel 数据（上传时已完成）
    2. 创建文章入库（分类为空的留空，等 AI 填充）
    3. AI 逐条分类（对分类任一字段为空的文章）
    4. 触发 AI 元数据生成 + ChromaDB 同步
    """
    from app.api.v1.config import get_ai_config
    from app.core.database import async_session
    from app.models.gov_article import GovArticle
    from app.services.classification_service import _query_classification_options
    from app.services.prompt_service import get_prompt_content
    from app.api.v1.articles import _fill_metadata

    # 内存对象：由 start 端点在启动前创建并存入 _import_tasks，用于执行期间实时追踪
    task = _import_tasks.get(task_id)
    if not task:
        return

    # 上次同步数据库的时间戳，用于节流（每 _DB_SYNC_INTERVAL 秒写一次）
    last_sync_time = time.time()
    # M6: 取消检查的数据库查询计数器，每 _CANCEL_CHECK_INTERVAL 条查一次库
    _cancel_check_counter = 0
    _CANCEL_CHECK_INTERVAL = 50

    async def _sync_to_db_if_needed(force: bool = False) -> None:
        """按节流间隔同步内存任务状态到数据库。

        force=True 时无视间隔立即写库，用于阶段切换、完成、失败等关键时刻。
        """
        nonlocal last_sync_time
        now = time.time()
        if force or (now - last_sync_time) >= _DB_SYNC_INTERVAL:
            try:
                await save_task_to_db(task)
                last_sync_time = now
            except Exception as sync_err:
                # 写库失败不阻断主流程，仅记录日志（下次重试）
                logger.warning("[import] 任务 %s 状态同步数据库失败: %s", task_id, sync_err)

    async def _is_cancelled(force: bool = False) -> bool:
        """检查任务是否被取消。

        内存标志每条都检查（同 worker 取消立即生效）；
        数据库查询降频到每 _CANCEL_CHECK_INTERVAL 条一次（跨 worker 取消）。
        force=True 时无视计数器立即查库，用于阶段切换等关键时刻。
        """
        nonlocal _cancel_check_counter
        if task._cancelled:
            return True
        if not force:
            _cancel_check_counter += 1
            if _cancel_check_counter < _CANCEL_CHECK_INTERVAL:
                return False
            _cancel_check_counter = 0
        try:
            data = await load_task_from_db(task_id)
            return bool(data and data.get("status") == "cancelled")
        except Exception:
            return False

    try:
        # Phase 1: 使用上传时已解析的数据
        # 从临时文件读取 rows（大数据不进数据库），从数据库读取 errors 等状态
        task.status = "parsing"
        task.phase = "正在解析 Excel..."
        rows = read_rows_from_file(task_id)
        if rows is None:
            # 临时文件丢失（可能被清理或跨 worker 文件系统不共享），无法继续
            task.status = "failed"
            task.completed_at = datetime.now()
            task.phase = "导入数据文件丢失，请重新上传"
            await save_task_to_db(task)
            delete_rows_file(task_id)
            return
        # rows 从 JSON 反序列化回来后元素都是 dict，业务逻辑可直接使用
        invalid_count = len(task.errors)
        logger.info("[import] parsed %d valid rows, %d invalid", len(rows), invalid_count)

        if not rows:
            task.status = "completed"
            task.completed_at = datetime.now()
            task.phase = "无有效数据"
            await save_task_to_db(task)
            delete_rows_file(task_id)
            return

        # Phase 2: 创建文章入库
        # 原始模式：写全部字段（含 AI 生成的 summary/keywords/punchline/toc/meta_status），跳过 AI
        # 普通模式：只写原始字段，空分类留 None 等 AI 填充
        task.status = "importing"
        task.phase = "正在入库..."
        task.total = len(rows)
        task.total_batches = 0
        is_raw = task._is_raw
        # 阶段切换强制写库
        await _sync_to_db_if_needed(force=True)

        async with async_session() as session:
            for i, row in enumerate(rows):
                # 取消检查：优先看内存标志，再看数据库（跨 worker 取消）
                if await _is_cancelled():
                    task.status = "cancelled"
                    task.completed_at = datetime.now()
                    await save_task_to_db(task)
                    delete_rows_file(task_id)
                    return

                title = row.get("title", "")
                task.current_title = str(title)[:60]

                if is_raw:
                    # ===== 原始模式：直接按数据库字段原样写入 =====
                    # 解析日期（CSV 中是字符串，可能含或不含时区）
                    raw_date = row.get("issue_date", "")
                    if isinstance(raw_date, date) and not isinstance(raw_date, datetime):
                        issue_date_val = raw_date
                    elif isinstance(raw_date, str) and raw_date:
                        try:
                            issue_date_val = datetime.strptime(raw_date[:10], "%Y-%m-%d").date()
                        except ValueError:
                            issue_date_val = date.today()
                    else:
                        issue_date_val = date.today()

                    article = GovArticle(
                        id=row.get("id") or None,
                        title=title,
                        tab_category=row.get("tab_category") or None,
                        article_type=row.get("article_type") or None,
                        doc_type=row.get("doc_type") or None,
                        office=row.get("office", "") or "",
                        topic_tags=row.get("topic_tags") or None,
                        source_from=row.get("source_from", "") or "外部",
                        issue_date=issue_date_val,
                        issue_number=row.get("issue_number", "") or None,
                        full_content=row.get("full_content", "") or "",
                        source_url=row.get("source_url", "") or None,
                        # AI 生成字段原样写回
                        content_summary=row.get("content_summary", "") or None,
                        keywords=_parse_jsonb_field(row.get("keywords", ""), "keywords"),
                        punchline=row.get("punchline", "") or None,
                        toc=_parse_jsonb_field(row.get("toc", ""), "toc"),
                        # 状态字段：is_synced 强制 False（待同步），其余原样
                        is_synced=False,
                        is_deleted=_parse_bool(row.get("is_deleted", "")),
                        meta_status=int(row.get("meta_status") or 0),
                        meta_error=row.get("meta_error", "") or None,
                        # 原始 CSV 导入不含策略列，明确写入 auto（按内容特征自动探测）
                        chunk_strategy="auto",
                        create_time=_parse_datetime_field(row.get("create_time", ""), "create_time"),
                        update_time=_parse_datetime_field(row.get("update_time", ""), "update_time"),
                    )
                else:
                    # ===== 普通模式：现有逻辑 =====
                    source_from = row.get("source_from", "") or "外部"

                    # 处理日期（经 _parse_excel 校验后，字符串日期应为合法 YYYY-MM-DD）
                    issue_date_val = row.get("issue_date")
                    if isinstance(issue_date_val, date):
                        pass  # 已经是 date 对象（Excel 自动解析或 xlrd 返回）
                    elif isinstance(issue_date_val, str):
                        try:
                            issue_date_val = datetime.strptime(issue_date_val, "%Y-%m-%d").date()
                        except ValueError:
                            # 防御性兜底：理论上不应走到这里，_parse_excel 已拦截
                            logger.debug("[import] unexpected date format '%s' for '%s', using today",
                                           issue_date_val, task.current_title)
                            issue_date_val = date.today()
                    else:
                        # 空值或未填写，用当天日期
                        issue_date_val = date.today()

                    # 分类字段：为空则传 None（DB 已改为可空）
                    tab_category = row.get("tab_category") or None
                    article_type = row.get("article_type") or None
                    topic_tags = row.get("topic_tags") or None

                    full_content = row.get("full_content", "") or ""

                    article = GovArticle(
                        title=title,
                        tab_category=tab_category,
                        article_type=article_type,
                        doc_type=None,
                        office=row.get("office", "") or "",
                        topic_tags=topic_tags,
                        source_from=source_from,
                        issue_date=issue_date_val,
                        issue_number=row.get("issue_number", "") or None,
                        full_content=full_content,
                        source_url=row.get("source_url", "") or None,
                        toc=[],
                        is_synced=False,
                        is_deleted=False,
                        meta_status=0,
                        meta_error=None,
                        # 普通模板导入不含策略列，明确写入 auto（按内容特征自动探测）
                        chunk_strategy="auto",
                    )

                session.add(article)
                await session.flush()
                task._article_ids.append(str(article.id))
                task._article_row_indices.append(i)
                task.processed = i + 1
                # Phase 2 进度：0%~10%
                task._percent = int((i + 1) / len(rows) * 10)
                # 节流同步数据库，让前端能近实时看到入库进度
                await _sync_to_db_if_needed()

            await session.commit()

        logger.info("[import] created %d articles (raw=%s)", len(task._article_ids), is_raw)

        # 构建 aid → row_data / row_index 的查找映射（避免 O(n) 的 index 查找）
        aid_to_row = {aid: rows[i] for i, aid in enumerate(task._article_ids) if i < len(rows)}
        aid_to_row_idx = {aid: idx for idx, aid in zip(task._article_row_indices, task._article_ids)}

        need_classify_count = 0

        # Phase 3: AI 逐条分类
        # 原始模式：完全跳过（CSV 已含分类结果）
        # 普通模式：只对分类任一字段为空的文章调 AI
        if is_raw:
            # 原始模式跳过 AI 分类，全部视为成功
            task.succeeded = len(rows)
            task.processed = len(rows)
            task._percent = 90
            logger.info("[import] raw mode: skipped AI classification for %d articles", len(rows))
        else:
            task.status = "classifying"
            task.phase = "AI 正在分类..."
            need_classify_ids = [
                aid for i, aid in enumerate(task._article_ids)
                if i < len(rows) and (
                    not rows[i].get("tab_category")
                    or not rows[i].get("article_type")
                    or not rows[i].get("topic_tags")
                )
            ]
            if need_classify_ids:
                cfg = await get_ai_config()
                prompt_template = await get_prompt_content("classification_suggestion")
                async with async_session() as session:
                    options = await _query_classification_options(session)

                # 全局进度：total 始终为总导入行数
                task.total = len(rows)
                task.processed = 0
                task.total_batches = 1
                task.batch = 1
                need_classify_count = len(need_classify_ids)
                # Phase 2 完成，进度归位到 10%
                task._percent = 10

                # 从数据库读取并发配置
                from app.api.v1.articles import _get_classify_semaphore

                # 复用 articles.py 的模块级信号量单例（保证全局并发不超限）
                _classify_semaphore = await _get_classify_semaphore()

                async def _classify_one(seq: int, aid: str):
                    """受信号量控制的单篇文章分类任务。"""
                    # 取消检查：内存标志 + 数据库跨 worker 取消信号
                    if await _is_cancelled():
                        return

                    async with _classify_semaphore:
                        row = aid_to_row[aid]
                        row_idx = aid_to_row_idx.get(aid, 0)
                        task.current_title = str(row.get("title", ""))[:60]

                        try:
                            # 加超时保护，防止线程池排队导致无限等待
                            cl = await asyncio.wait_for(
                                asyncio.get_event_loop().run_in_executor(
                                    None,
                                    _classify_single_sync,
                                    row,
                                    prompt_template,
                                    options,
                                    cfg.timeout_metadata,
                                    cfg.api_base,
                                    cfg.model,
                                    cfg.api_key,
                                ),
                                timeout=cfg.timeout_metadata + 60,
                            )

                            async with async_session() as session:
                                article = await session.get(GovArticle, aid)
                                has_update = False
                                if article:
                                    if not article.tab_category and cl["tab_category"]:
                                        article.tab_category = cl["tab_category"]
                                        has_update = True
                                    if not article.article_type and cl["article_type"]:
                                        article.article_type = cl["article_type"]
                                        has_update = True
                                    if not article.topic_tags and cl["topic_tags"]:
                                        article.topic_tags = "、".join(cl["topic_tags"])
                                        has_update = True
                                await session.commit()

                            if has_update:
                                task.succeeded += 1
                            else:
                                task.failed += 1
                                task.errors.append({
                                    "row": row_idx + 2,
                                    "title": task.current_title,
                                    "reason": "AI 分类结果校验不通过，所有字段均为空",
                                })

                        except asyncio.TimeoutError:
                            logger.warning("[import] classify timeout for '%s'", task.current_title)
                            task.failed += 1
                            task.errors.append({
                                "row": row_idx + 2,
                                "title": task.current_title,
                                "reason": "AI 分类超时",
                            })
                        except Exception as e:
                            logger.warning("[import] classify failed for '%s': %s", task.current_title, e)
                            task.failed += 1
                            task.errors.append({
                                "row": row_idx + 2,
                                "title": task.current_title,
                                "reason": f"AI 分类失败: {str(e)[:100]}",
                            })

                        # 更新进度
                        task.processed += 1
                        task.phase = f"AI 正在分类...（{task.processed}/{need_classify_count}）"
                        task._percent = 10 + int(task.processed / need_classify_count * 80)
                        # 节流同步数据库，让前端看到分类进度和成功/失败计数
                        await _sync_to_db_if_needed()

                # 并发执行所有分类任务，Semaphore 控制最大并发数
                task.processed = 0
                await asyncio.gather(*[_classify_one(seq, aid) for seq, aid in enumerate(need_classify_ids)])

                # 检查取消状态（gather 结束后强制查库）
                if await _is_cancelled(force=True):
                    task.status = "cancelled"
                    task.completed_at = datetime.now()
                    await save_task_to_db(task)
                    delete_rows_file(task_id)
                    return

                logger.info("[import] classification done: %d succeeded, %d failed", task.succeeded, task.failed)
            else:
                task.succeeded = len(rows)
                task.processed = len(rows)

        # Phase 4: ChromaDB 同步（等待完成）+ 元数据生成（后台慢慢跑，不阻塞）
        # 原始模式：只做 ChromaDB 同步，完全跳过元数据生成（CSV 已含 meta_status）
        # 普通模式：metadata 和 sync 使用独立信号量，避免互相阻塞导致 gather 无限等待
        task.status = "syncing"
        task.phase = "正在同步到向量库..."
        task.current_title = ""
        # 阶段切换强制写库
        await _sync_to_db_if_needed(force=True)
        from app.api.v1.articles import _get_sync_semaphore, _get_metadata_semaphore, _sync_to_chroma_inner
        from app.api.v1.config import get_ai_config
        # 预加载 AI 配置（embedding 服务商），避免每篇文章都查 embedding_providers 表
        ai_cfg = await get_ai_config()
        # 复用 articles.py 的模块级信号量单例（保证全局并发不超限）
        _sync_semaphore = await _get_sync_semaphore()
        # 原始模式不需要元数据信号量
        _metadata_semaphore = None if is_raw else await _get_metadata_semaphore()

        async def _limited_fill_metadata(aid: str, content: str):
            """受独立信号量控制的元数据生成任务，不阻塞 sync 流程。

            原始模式下 _metadata_semaphore 为 None，此函数不会被调用。
            """
            if _metadata_semaphore is None:
                return
            if task._cancelled:
                return
            async with _metadata_semaphore:
                if task._cancelled:
                    return
                await _fill_metadata(aid, content)

        async def _limited_sync_to_chroma(aid: str) -> bool:
            """受独立信号量控制的 ChromaDB 同步任务。

            进入信号量前检查取消标志，避免已取消的任务仍在信号量释放后继续执行。
            调用 _sync_to_chroma_inner（不含信号量），避免与外层信号量形成双重锁死锁。
            传入预加载的 ai_cfg，避免每篇文章重复查 embedding_providers 表。
            返回同步结果布尔值（Task 5：供批量失败统计），取消短路返回 None。
            """
            if task._cancelled:
                return None  # type: ignore[return-value]
            async with _sync_semaphore:
                # 拿到信号量后再次检查，防止等待期间被取消
                if task._cancelled:
                    return None  # type: ignore[return-value]
                return await _sync_to_chroma_inner(aid, cfg=ai_cfg)

        # ChromaDB 同步需要等待完成，元数据生成投到后台不阻塞
        sync_futures: list[asyncio.Task] = []
        # 与 sync_futures 一一对应的文章 ID，用于 gather 后统计同步失败明细
        sync_ids: list[str] = []

        # 分批读取文章内容，避免大量文章逐篇创建独立 session 消耗连接池
        _BATCH_READ_SIZE = 500
        from sqlalchemy import select

        for batch_start in range(0, len(task._article_ids), _BATCH_READ_SIZE):
            # 取消检查：用户可能在 Phase 4 投递过程中点取消
            if await _is_cancelled():
                task.status = "cancelled"
                task.completed_at = datetime.now()
                await save_task_to_db(task)
                delete_rows_file(task_id)
                return

            batch_ids = task._article_ids[batch_start: batch_start + _BATCH_READ_SIZE]
            async with async_session() as session:
                result = await session.execute(
                    select(
                        GovArticle.id,
                        GovArticle.full_content,
                        GovArticle.markdown_content,
                        GovArticle.file_url,
                    ).where(GovArticle.id.in_(batch_ids))
                )
                rows_map = {str(row.id): row for row in result.all()}

            for offset_in_batch, aid in enumerate(batch_ids):
                idx = batch_start + offset_in_batch
                art = rows_map.get(aid)
                # Task 5：按"任一正文来源存在"判断投递（文件文章 full_content 可能为空，
                # 靠 markdown_content / file_url 仍可同步），不复制正文到任务对象
                if art is not None and (
                    (art.full_content or "").strip()
                    or (art.markdown_content or "").strip()
                    or art.file_url
                ):
                    # 元数据生成：仅普通模式投递；原始模式完全跳过
                    if not is_raw:
                        asyncio.ensure_future(_limited_fill_metadata(aid, art.full_content or ""))
                    # ChromaDB 同步：收集 future，后续统一等待并统计结果
                    sync_futures.append(asyncio.ensure_future(_limited_sync_to_chroma(aid)))
                    sync_ids.append(aid)
                # Phase 4 进度：90%~99%
                task._percent = 90 + int((idx + 1) / len(task._article_ids) * 9)
                # 节流同步数据库，让前端看到同步进度
                await _sync_to_db_if_needed()

        # Phase 4 进度：processed 继续单调递增（从 Phase 3 结束位置继续）
        task.processed = need_classify_count + len(task._article_ids)

        # 等待 ChromaDB 同步全部完成（容忍单条失败），加整体超时防止永久卡住
        # 取消检查（gather 等待前强制查库，sync futures 可能耗时很长）
        if await _is_cancelled(force=True):
            # 取消所有未完成的 sync future
            for f in sync_futures:
                if not f.done():
                    f.cancel()
            task.status = "cancelled"
            task.completed_at = datetime.now()
            await save_task_to_db(task)
            delete_rows_file(task_id)
            return

        # 同步失败计数（Task 5：批量同步失败计入失败统计，不再无条件报全成功）
        sync_failed_count = 0
        if sync_futures:
            try:
                sync_results = await asyncio.wait_for(
                    asyncio.gather(*sync_futures, return_exceptions=True),
                    timeout=7200,  # 2 小时总超时（大数据量同步需要更长时间）
                )
            except asyncio.TimeoutError:
                # 超时后取消未完成的 future，标记部分同步失败
                pending_count = sum(1 for f in sync_futures if not f.done())
                logger.warning(
                    "[import] task %s sync gather timed out, %d futures still pending",
                    task_id, pending_count,
                )
                for f in sync_futures:
                    if not f.done():
                        f.cancel()
                task.phase = "导入完成（部分向量同步超时，将由后台补同步）"
            else:
                # 逐项统计失败：异常对象 / False / 取消短路均视为失败
                for aid, result in zip(sync_ids, sync_results):
                    if result is True:
                        continue
                    sync_failed_count += 1
                    task.failed += 1
                    task.errors.append({
                        "row": aid_to_row_idx.get(aid, 0) + 2,
                        "title": str(aid_to_row.get(aid, {}).get("title", ""))[:60],
                        "reason": "向量同步失败",
                    })
                if sync_failed_count:
                    logger.warning(
                        "[import] task %s sync finished with %d failures",
                        task_id, sync_failed_count,
                    )

        task.status = "completed"
        task.completed_at = datetime.now()
        if task.phase.endswith("超时，将由后台补同步）"):
            pass  # 保留超时提示（仍属完成态，未完成的由后台补同步）
        elif sync_failed_count:
            # 主流程完成但存在同步失败：明确告知部分失败，不无条件报全成功
            task.phase = "导入完成（部分向量同步失败）"
        else:
            task.phase = "导入完成"
        # 完成时强制写库 + 清理临时文件
        await save_task_to_db(task)
        delete_rows_file(task_id)
        logger.info("[import] task %s completed: %d succeeded, %d failed", task_id, task.succeeded, task.failed)

    except Exception as e:
        logger.error("[import] task %s failed: %s", task_id, e, exc_info=True)
        task.status = "failed"
        task.completed_at = datetime.now()
        task.phase = f"导入失败: {str(e)[:200]}"
        # 失败时强制写库 + 清理临时文件
        try:
            await save_task_to_db(task)
            delete_rows_file(task_id)
        except Exception:
            pass
    finally:
        # S3: 无论成功、失败还是取消，都从内存字典中移除任务对象，避免内存泄漏
        _import_tasks.pop(task_id, None)
