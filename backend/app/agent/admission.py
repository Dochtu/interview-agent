"""阶段一 · 准备与准入：解析 JD/简历，判定硬性条件是否达标。

设计取舍（课程作业的最小可用口径）：
- 环节 2（解析）与环节 3（达标判定）共用一次结构化调用，避免两次模型往返；
  两者在代码里仍是独立函数，消费结果时分别处理。
- 达标判定只在「JD 明确写了硬性门槛」且「简历明确写了不满足」时才判不通过。
  信息缺失、简历未上传、无法判断一律放行，避免把用户误挡在门外。
- 环节 4（画像完整性）是确定性代码判断，不交给模型，结果可复现。
"""

from __future__ import annotations

import re

from pydantic import BaseModel, ConfigDict, Field

from app.services.llm import LLMProvider, call_structured

MIN_JD_CHARS = 40

ADMISSION_SYSTEM = """你是招聘准入分析助手，根据岗位、JD 与候选人简历输出结构化 JSON。

要求：
1. hard_requirements：JD 中明确写了「必须 / 要求 / 至少 / 需具备 / 年以上 / 本科及以上」的客观门槛，最多 8 条，每条不超过 30 字；JD 没写就给空数组
2. soft_requirements：「优先 / 加分 / 了解 / 熟悉」类要求，最多 8 条，每条不超过 30 字
3. profile：从简历抽取 skills（技能栈）、domains（项目领域）、years（工作年限，未提及填「未提及」）、highlights（亮点）、weak_dimensions（只能从 专业能力 / 表达逻辑 / 项目经验 里选，最多 3 个）
4. passed：只依据 hard_requirements 与 profile 里明确写出的事实判断是否达标。信息不足、简历缺失、无法比较时一律填 true，不要因为信息少就判不通过
5. unmatched：仅当 passed=false 时列出不满足的硬性项，否则给空数组
6. suggested_roles：仅当 passed=false 时给 1-3 个更匹配的岗位名，否则给空数组
7. note：一句话说明判断依据，不超过 40 字
8. 只输出 JSON，不要任何解释文字
"""


class CandidateProfile(BaseModel):
    model_config = ConfigDict(extra="forbid")

    skills: list[str] = Field(default_factory=list, max_length=12)
    domains: list[str] = Field(default_factory=list, max_length=8)
    years: str = "未提及"
    highlights: list[str] = Field(default_factory=list, max_length=5)
    weak_dimensions: list[str] = Field(default_factory=list, max_length=3)


class AdmissionResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    hard_requirements: list[str] = Field(default_factory=list, max_length=8)
    soft_requirements: list[str] = Field(default_factory=list, max_length=8)
    profile: CandidateProfile = Field(default_factory=CandidateProfile)
    passed: bool = True
    unmatched: list[str] = Field(default_factory=list, max_length=5)
    suggested_roles: list[str] = Field(default_factory=list, max_length=3)
    note: str = ""


# 规则降级用：只认客观门槛关键词，不做主观推断
_HARD_RE = re.compile(
    r"(必须|要求|至少|需具备|不低于|\d+\s*年以上|本科及以上|硕士及以上|统招)"
)
_SOFT_RE = re.compile(r"(优先|加分|了解|熟悉|有.*者佳|preferred)", re.I)


def parse_admission(
    llm: LLMProvider,
    job_title: str,
    jd_text: str | None,
    resume_text: str | None,
) -> AdmissionResult:
    """环节 2：结构化解析，并顺带产出环节 3 的达标判定。"""
    user = (
        f"岗位：{job_title}\n"
        f"JD 描述：{(jd_text or '未提供').strip()[:2000] or '未提供'}\n"
        f"候选人简历：{(resume_text or '未提供').strip()[:2000] or '未提供'}"
    )
    return call_structured(llm, ADMISSION_SYSTEM, user, AdmissionResult)


def degrade_admission(jd_text: str | None) -> AdmissionResult:
    """模型不可用时的规则兜底：抽门槛行，一律放行，不阻断流程。"""
    hard, soft = [], []
    for raw in (jd_text or "").splitlines():
        line = raw.strip(" \t-•*·")
        if not line or len(line) > 60:
            continue
        if _HARD_RE.search(line) and len(hard) < 8:
            hard.append(line[:30])
        elif _SOFT_RE.search(line) and len(soft) < 8:
            soft.append(line[:30])
    return AdmissionResult(
        hard_requirements=hard,
        soft_requirements=soft,
        passed=True,
        note="模型解析不可用，已按关键词规则降级，未做达标拦截",
    )


def missing_fields(
    jd_text: str | None,
    resume_text: str | None,
    result: AdmissionResult,
) -> list[str]:
    """环节 4：画像要素是否完整。返回缺失项，前端据此弹出补填表单。"""
    missing: list[str] = []
    if len((jd_text or "").strip()) < MIN_JD_CHARS:
        missing.append("JD 描述过短，缺少具体技术栈与职责细节")
    if not (resume_text or "").strip() and not result.profile.skills:
        missing.append("缺少候选人项目细节（技能栈 / 项目经历）")
    return missing
