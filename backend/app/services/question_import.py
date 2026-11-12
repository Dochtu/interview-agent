"""题库文件导入：把 JSON / CSV / Markdown 解析成统一题目结构。

单独成模块的原因：解析规则是纯逻辑，不依赖 FastAPI、数据库或 Qdrant，
可以脱离 Web 层单独验证；admin.py 只负责编排（去重、分配 id、向量化、落盘）。

三种受支持格式的约定见下方模板常量，前端「下载模板」按钮用的就是它们。
"""

from __future__ import annotations

import csv
import io
import json
import re
from dataclasses import dataclass, field
from typing import Any, get_args

from pydantic import ValidationError

from app.schemas.admin import Dimension, QuestionCreateIn

MAX_FILE_BYTES = 5 * 1024 * 1024
MAX_ROWS = 500
ALLOWED_SUFFIXES = {".json", ".csv", ".md", ".markdown", ".txt"}
DIMENSIONS = tuple(get_args(Dimension))
DEFAULT_DIMENSION = "专业能力"

# 字段别名：让手工整理的表格不必严格按内部字段名写
FIELD_ALIASES: dict[str, tuple[str, ...]] = {
    "question_text": ("question_text", "question", "题干", "题目", "问题", "q"),
    "answer_text": ("answer_text", "answer", "参考答案", "答案", "参考回答", "a"),
    "dimension": ("dimension", "维度", "考察维度"),
    "difficulty": ("difficulty", "难度", "level"),
    "reference_points": ("reference_points", "评分要点", "要点", "points"),
    "job_family": ("job_family", "岗位族", "岗位"),
}

DIMENSION_ALIASES = {
    "专业能力": "专业能力", "专业": "专业能力", "技术能力": "专业能力",
    "技术": "专业能力", "基础知识": "专业能力", "skill": "专业能力",
    "technical": "专业能力", "knowledge": "专业能力",
    "表达逻辑": "表达逻辑", "表达": "表达逻辑", "逻辑": "表达逻辑",
    "沟通表达": "表达逻辑", "沟通能力": "表达逻辑", "communication": "表达逻辑",
    "项目经验": "项目经验", "项目": "项目经验", "经验": "项目经验",
    "实践": "项目经验", "experience": "项目经验",
}

DIFFICULTY_ALIASES = {
    "easy": "easy", "简单": "easy", "初级": "easy", "基础": "easy", "1": "easy",
    "medium": "medium", "中等": "medium", "中级": "medium", "一般": "medium", "2": "medium",
    "hard": "hard", "困难": "hard", "高级": "hard", "进阶": "hard", "3": "hard",
}

# Markdown 段内「键: 值」行的键名
MD_KEY_ALIASES = {
    "题干": "question_text", "题目": "question_text", "问题": "question_text", "q": "question_text",
    "参考答案": "answer_text", "答案": "answer_text", "参考回答": "answer_text", "a": "answer_text",
    "维度": "dimension", "考察维度": "dimension",
    "难度": "difficulty", "level": "difficulty",
    "要点": "reference_points", "评分要点": "reference_points", "points": "reference_points",
    "岗位族": "job_family", "岗位": "job_family",
}
MD_KEY_RE = re.compile(r"^\s*[>*-]?\s*\*{0,2}([^\s*:：]{1,8})\*{0,2}\s*[:：]\s*(.*)$")
MD_SPLIT_RE = re.compile(r"(?m)^\s*(?:#{2,3}\s+.+|---+\s*)$")
POINT_SPLIT_RE = re.compile(r"[|；;\n]+")

JSON_TEMPLATE = """[
  {
    "question_text": "请说明 RAG 中向量检索与关键词检索各自的适用场景。",
    "answer_text": "向量检索擅长语义相近但用词不同的查询，关键词检索擅长精确术语、编号与专有名词；生产环境通常用混合检索并用 rerank 融合两路结果，避免单一路召回漏项。",
    "dimension": "专业能力",
    "difficulty": "medium",
    "reference_points": ["能区分语义匹配与字面匹配", "提到混合检索或 rerank", "能举出反例"],
    "job_family": "AI Agent"
  }
]
"""

CSV_TEMPLATE = (
    "question_text,answer_text,dimension,difficulty,reference_points,job_family\n"
    "请说明 RAG 中向量检索与关键词检索各自的适用场景。,"
    "向量检索擅长语义相近但用词不同的查询，关键词检索擅长精确术语与编号；"
    "生产环境通常用混合检索并用 rerank 融合两路结果，避免单一路召回漏项。,"
    "专业能力,medium,能区分语义与字面匹配|提到混合检索或 rerank,AI Agent\n"
)


@dataclass
class ParseResult:
    """一次文件解析的结果。rejected 会让该条被跳过，warnings 只提示不跳过。"""

    rows: list[dict] = field(default_factory=list)
    rejected: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    total: int = 0

    def trim(self, limit: int = 20) -> None:
        self.rejected = self.rejected[:limit]
        self.warnings = self.warnings[:limit]


def decode(data: bytes) -> str:
    """优先 UTF-8（含 BOM），兜底 GBK，兼容 Excel 直接另存的 CSV。"""
    for enc in ("utf-8-sig", "utf-8", "gbk"):
        try:
            return data.decode(enc)
        except UnicodeDecodeError:
            continue
    raise ValueError("文件编码无法识别，请另存为 UTF-8")


def _pick(row: dict, field_name: str) -> Any:
    """按别名取字段；同时兼容大小写不一致的英文表头。"""
    keys = FIELD_ALIASES[field_name]
    lowered = {str(k).strip().lower(): v for k, v in row.items() if k is not None}
    for key in keys:
        if key in row and row[key] not in (None, ""):
            return row[key]
        if key.lower() in lowered and lowered[key.lower()] not in (None, ""):
            return lowered[key.lower()]
    return None


def _normalize_points(value: Any) -> list[str]:
    if value is None or value == "":
        return []
    if isinstance(value, (list, tuple)):
        parts = [str(v).strip() for v in value]
    else:
        parts = [p.strip() for p in POINT_SPLIT_RE.split(str(value))]
    return [p for p in parts if p][:6]


def _normalize(raw: dict, index: int) -> tuple[dict | None, str | None, list[str]]:
    """归一化一条记录；返回 (可用数据, 跳过原因, 警告列表)。"""
    warnings: list[str] = []
    source: dict[str, Any] = {
        "question_text": _pick(raw, "question_text"),
        "answer_text": _pick(raw, "answer_text"),
        "reference_points": _normalize_points(_pick(raw, "reference_points")),
        "job_family": _pick(raw, "job_family") or "通用",
    }

    dim_raw = _pick(raw, "dimension")
    if dim_raw is None:
        source["dimension"] = DEFAULT_DIMENSION
        warnings.append(f"第 {index} 条未写维度，按「{DEFAULT_DIMENSION}」处理")
    else:
        key = str(dim_raw).strip()
        mapped = DIMENSION_ALIASES.get(key) or DIMENSION_ALIASES.get(key.lower())
        if mapped is None:
            source["dimension"] = DEFAULT_DIMENSION
            warnings.append(
                f"第 {index} 条维度「{key}」无法识别，按「{DEFAULT_DIMENSION}」处理"
                f"（可选：{'/'.join(DIMENSIONS)}）"
            )
        else:
            source["dimension"] = mapped

    diff_raw = _pick(raw, "difficulty")
    if diff_raw is None:
        source["difficulty"] = "medium"
    else:
        key = str(diff_raw).strip().lower()
        source["difficulty"] = DIFFICULTY_ALIASES.get(key, "medium")
        if source["difficulty"] == "medium" and key not in ("medium", "中等", "中级", "一般", "2"):
            warnings.append(f"第 {index} 条难度「{key}」无法识别，按 medium 处理")

    for name in ("question_text", "answer_text", "job_family"):
        if isinstance(source[name], str):
            source[name] = source[name].strip()

    try:
        item = QuestionCreateIn.model_validate(source)
    except ValidationError as e:
        first = e.errors()[0]
        loc = ".".join(str(x) for x in first.get("loc", ()))
        return None, f"第 {index} 条字段 {loc} 校验失败：{first.get('msg')}", warnings

    return item.model_dump(), None, warnings


def _from_json(text: str) -> list[dict]:
    payload = json.loads(text)
    if isinstance(payload, dict):
        payload = payload.get("questions", payload.get("data", [payload]))
    if not isinstance(payload, list):
        raise ValueError("JSON 顶层必须是数组，或含 questions 数组的对象")
    return [r for r in payload if isinstance(r, dict)]


def _from_csv(text: str) -> list[dict]:
    reader = csv.DictReader(io.StringIO(text))
    if not reader.fieldnames:
        raise ValueError("CSV 缺少表头，至少需要 question_text 与 answer_text 两列")
    return [dict(r) for r in reader]


def _from_markdown(text: str) -> list[dict]:
    """按 ## 标题或 --- 分段，每段内解析「键: 值」行，值支持多行续写。"""
    chunks = [c.strip() for c in MD_SPLIT_RE.split(text) if c.strip()]
    rows: list[dict] = []
    for chunk in chunks:
        item: dict[str, Any] = {}
        current: str | None = None
        preamble: list[str] = []
        for line in chunk.splitlines():
            match = MD_KEY_RE.match(line)
            if match:
                alias = match.group(1).strip().lower()
                key = MD_KEY_ALIASES.get(alias) or MD_KEY_ALIASES.get(match.group(1).strip())
                if key:
                    current = key
                    item[key] = match.group(2).strip()
                    continue
            if current:
                item[current] = f"{item[current]}\n{line.strip()}".strip()
            elif line.strip():
                preamble.append(line.strip())

        # 没写「题干」键时，把段首文字当作题干，方便直接粘贴现成题目
        if not item.get("question_text") and preamble:
            item["question_text"] = preamble[0]
        if item:
            rows.append(item)
    return rows


def parse_questions(filename: str, data: bytes) -> ParseResult:
    """按扩展名解析文件，逐条校验，返回可入库的行与跳过原因。"""
    if len(data) > MAX_FILE_BYTES:
        raise ValueError(f"文件超过 {MAX_FILE_BYTES // 1024 // 1024}MB 上限")

    suffix = ("." + filename.rsplit(".", 1)[-1].lower()) if "." in filename else ""
    if suffix not in ALLOWED_SUFFIXES:
        raise ValueError(
            f"不支持的文件类型 {suffix or '(无扩展名)'}，"
            f"仅接受 {'/'.join(sorted(ALLOWED_SUFFIXES))}"
        )

    text = decode(data)
    try:
        if suffix == ".json":
            raw_rows = _from_json(text)
        elif suffix == ".csv":
            raw_rows = _from_csv(text)
        else:
            raw_rows = _from_markdown(text)
    except (ValueError, json.JSONDecodeError, csv.Error) as e:
        raise ValueError(f"文件解析失败：{e}") from e

    if not raw_rows:
        raise ValueError("文件里没有解析出任何题目，请检查格式（可下载模板对照）")
    if len(raw_rows) > MAX_ROWS:
        raise ValueError(
            f"一次最多导入 {MAX_ROWS} 条，当前 {len(raw_rows)} 条，请拆分文件后分批导入"
        )

    result = ParseResult(total=len(raw_rows))
    for i, raw in enumerate(raw_rows, start=1):
        try:
            normalized, reason, warnings = _normalize(raw, i)
        except Exception as e:  # 单条异常不能拖垮整批
            result.rejected.append(f"第 {i} 条解析异常：{type(e).__name__}: {e}")
            continue
        result.warnings.extend(warnings)
        if reason:
            result.rejected.append(reason)
        elif normalized:
            result.rows.append(normalized)

    result.trim()
    return result
