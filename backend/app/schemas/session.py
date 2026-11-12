from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

# 创建会话时的输入,Field约束格式
class SessionCreateIn(BaseModel):
    job_title: str = Field(min_length=1, max_length=100)
    jd_text: str | None = Field(default=None, max_length=8000)
    resume_text: str | None = Field(default=None, max_length=8000)

# 会话详情输出
class SessionOut(BaseModel):
    #核心配置：允许从对象的属性读取数据
    model_config = ConfigDict(from_attributes=True)

    id: int
    job_title: str
    status: str
    round_count: int
    target_coverage: int
    started_at: datetime
    ended_at: datetime | None
    # 准备页补填表单要回显原文，避免用户二次编辑时把已有内容覆盖掉
    jd_text: str | None = None
    resume_text: str | None = None

# 会话列表项输出
class SessionListItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    total_score: int | None = None

    id: int
    job_title: str
    status: str
    round_count: int
    created_at: datetime

# 提交答案时的输入
class AnswerIn(BaseModel):
    answer_text: str = Field(min_length=1, max_length=4000)


class ClarifyQuestionIn(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    request_text: str = Field(min_length=1, max_length=500)
    after_turn: int = Field(ge=0)


# 简历上传后的返回
class ResumeUploadOut(BaseModel):
    session_id: int
    chars: int
    preview: str


# ---- 阶段一：准入分析与信息补填 ----

class SessionInputsIn(BaseModel):
    """补填 JD / 简历。exclude_unset 让只传一个字段时不会把另一个清空。"""

    jd_text: str | None = Field(default=None, max_length=8000)
    resume_text: str | None = Field(default=None, max_length=8000)


class CandidateProfileOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    skills: list[str] = Field(default_factory=list)
    domains: list[str] = Field(default_factory=list)
    years: str = "未提及"
    highlights: list[str] = Field(default_factory=list)
    weak_dimensions: list[str] = Field(default_factory=list)


class AnalysisOut(BaseModel):
    session_id: int
    job_title: str
    hard_requirements: list[str]
    soft_requirements: list[str]
    profile: CandidateProfileOut
    passed: bool
    unmatched: list[str]
    suggested_roles: list[str]
    note: str
    missing: list[str]       # 环节 4 的缺失项
    cached: bool             # 是否命中缓存（没重复调模型）
    degraded: bool           # 模型失败、走了规则降级
