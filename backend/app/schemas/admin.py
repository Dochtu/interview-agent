"""管理端输入输出模型：题库维护、用户管理、会话回放。"""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

Dimension = Literal["专业能力", "表达逻辑", "项目经验"]
UserRole = Literal["candidate", "admin"]
USERNAME_PATTERN = r"^[a-zA-Z0-9_]+$"
EMAIL_PATTERN = r"^[^@\s]+@[^@\s]+\.[^@\s]+$"


class QuestionCreateIn(BaseModel):
    question_text: str = Field(min_length=5, max_length=200)
    answer_text: str = Field(min_length=10, max_length=3000)
    dimension: Dimension
    difficulty: Literal["easy", "medium", "hard"] = "medium"
    reference_points: list[str] = Field(default_factory=list, max_length=6)
    job_family: str = Field(default="通用", max_length=50)


class QuestionOut(BaseModel):
    model_config = ConfigDict(extra="ignore")

    id: int
    question_text: str
    dimension: str
    difficulty: str | None = None
    answer_text: str | None = None
    source: str | None = None
    topic: str | None = None
    index_status: Literal["pending", "indexed"] | None = None


class QuestionDeleteOut(BaseModel):
    id: int
    deleted: bool
    referenced_by: int


class QuestionImportOut(BaseModel):
    """一次文件导入的结果，前端逐项展示，避免「点了没反应」。"""

    filename: str
    parsed: int              # 文件里解析出的条目总数
    imported: int            # 已保存并登记待同步索引的条数
    skipped_duplicate: int   # 与库内已有题目或文件内重复
    skipped_invalid: int     # 字段校验没过
    rejected: list[str]      # 前 20 条跳过原因明细
    warnings: list[str]      # 归一化提示（维度/难度按默认值处理等）
    elapsed_ms: int


# ---- 用户管理 ----

def _check_password(value: str) -> str:
    """bcrypt 只吃前 72 字节；超长密码会被静默截断，必须在入口拒绝。"""
    if len(value.encode("utf-8")) > 72:
        raise ValueError("密码 UTF-8 编码后不能超过 72 字节")
    return value


def _normalize_email(value: str | None) -> str | None:
    """空串视作清空邮箱，避免库里留下 '' 导致唯一索引互相冲突。"""
    if value is None:
        return None
    value = value.strip()
    return value or None


class UserListItemOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    username: str
    email: str | None = None
    role: UserRole
    is_active: bool
    created_at: datetime
    sessions: int = 0
    reported_sessions: int = 0
    avg_total: float | None = None
    feedback_count: int = 0


class UserDetailOut(UserListItemOut):
    last_session_at: datetime | None = None


class UserCreateIn(BaseModel):
    username: str = Field(min_length=3, max_length=50, pattern=USERNAME_PATTERN)
    password: str = Field(min_length=6)
    email: str | None = None
    role: UserRole = "candidate"
    is_active: bool = True

    @field_validator("password")
    @classmethod
    def password_limit(cls, v: str) -> str:
        return _check_password(v)

    @field_validator("email")
    @classmethod
    def email_format(cls, v: str | None) -> str | None:
        import re

        v = _normalize_email(v)
        if v is not None and not re.match(EMAIL_PATTERN, v):
            raise ValueError("邮箱格式不正确")
        return v


class UserUpdateIn(BaseModel):
    """管理员编辑用户。所有字段可选，只提交变化的字段。"""

    username: str | None = Field(default=None, min_length=3, max_length=50, pattern=USERNAME_PATTERN)
    email: str | None = None
    role: UserRole | None = None
    is_active: bool | None = None
    password: str | None = Field(default=None, min_length=6)

    @field_validator("password")
    @classmethod
    def password_limit(cls, v: str | None) -> str | None:
        return _check_password(v) if v is not None else v

    @field_validator("email")
    @classmethod
    def email_format(cls, v: str | None) -> str | None:
        import re

        v = _normalize_email(v)
        if v is not None and not re.match(EMAIL_PATTERN, v):
            raise ValueError("邮箱格式不正确")
        return v

    @model_validator(mode="after")
    def not_empty(self) -> "UserUpdateIn":
        if not self.model_fields_set:
            raise ValueError("没有需要更新的内容")
        return self


# ---- 会话全过程回放 ----

class SessionRoundDetailOut(BaseModel):
    round_id: int
    seq: int
    dimension: str
    question_text: str
    answer_text: str | None = None
    is_followup: bool = False
    followup_depth: int = 0
    need_followup: bool = False
    followup_reason: str = ""
    reference_points: list[str] = Field(default_factory=list)
    comment: str = ""
    evidence: dict[str, str] = Field(default_factory=dict)
    scores: list[dict] = Field(default_factory=list)
    created_at: datetime | None = None


class SessionReportDetailOut(BaseModel):
    report_id: int
    total_score: int
    dimension_scores: list[dict] = Field(default_factory=list)
    strengths: list[str] = Field(default_factory=list)
    weaknesses: list[str] = Field(default_factory=list)
    suggestion: str | None = None
    created_at: datetime | None = None


class SessionUserOut(BaseModel):
    id: int
    username: str
    email: str | None = None
    role: str


class RoundScorePatch(BaseModel):
    dimension: Dimension
    score: int = Field(ge=0, le=100)


class RoundEditIn(BaseModel):
    """管理员修正单轮评分与评语。

    scores 为「全量替换」语义：传了就以它为准覆盖该轮评分，省略则不动评分。
    用全量而不是增量，避免前端漏传维度时留下新旧混合的脏数据。
    """

    scores: list[RoundScorePatch] | None = None
    comment: str | None = Field(default=None, max_length=2000)

    @model_validator(mode="after")
    def not_empty(self) -> "RoundEditIn":
        if self.scores is None and self.comment is None:
            raise ValueError("没有需要更新的内容")
        if self.scores is not None:
            dims = [s.dimension for s in self.scores]
            if len(dims) != len(set(dims)):
                raise ValueError("同一维度不能重复出现")
        return self


class RoundEditOut(BaseModel):
    round_id: int
    seq: int
    scores: list[dict] = Field(default_factory=list)
    comment: str = ""
    report: dict | None = None
    # 报告里的优势/短板/建议是模型基于原评分生成的，改分后不会自动重写
    narrative_stale: bool = False


class SessionDeleteOut(BaseModel):
    id: int
    deleted: bool
    rounds: int
    scores: int
    reports: int
    feedbacks: int


class SessionDetailOut(BaseModel):
    """会话回放：准入 → 逐轮问答 → 终止判定 → 报告 → 反馈，一条完整链路。"""

    id: int
    job_title: str
    status: str
    round_count: int
    answered_count: int
    target_coverage: int
    started_at: datetime | None = None
    ended_at: datetime | None = None
    created_at: datetime | None = None
    user: SessionUserOut
    jd_text: str | None = None
    resume_text: str | None = None
    analysis: dict | None = None
    finish_should: bool = False
    finish_reason: str = ""
    rounds: list[SessionRoundDetailOut] = Field(default_factory=list)
    report: SessionReportDetailOut | None = None
    feedback: dict | None = None
