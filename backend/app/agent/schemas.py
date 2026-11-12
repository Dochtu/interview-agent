from typing import Literal

from pydantic import BaseModel, Field, ConfigDict, field_validator

DIMENSIONS = ["专业能力", "表达逻辑", "项目经验"]

# 定义生成的题目
class GeneratedQuestion(BaseModel):

    question_text: str = Field(min_length=5)
    dimension: str
    difficulty: Literal["easy", "medium", "hard"] = "medium"
    reference_points: list[str] = Field(default_factory=list)
    source: Literal["bank", "llm", "agent"] = "llm"


# 定义评分项
class ScoreItem(BaseModel):
    dimension: str
    score: int = Field(ge=0, le=100)
    evidence: str = ""

# 定义评估结果
class EvaluationResult(BaseModel):

    scores: list[ScoreItem]
    need_followup: bool = False
    followup_reason: str = ""
    comment: str = ""

    @field_validator("scores")
    @classmethod
    def require_all_dimensions(cls, scores: list[ScoreItem]) -> list[ScoreItem]:
        if len(scores) != len(DIMENSIONS) or {item.dimension for item in scores} != set(DIMENSIONS):
            raise ValueError("三个评分维度必须各出现一次")
        return scores

class ReportSummary(BaseModel):
    model_config = ConfigDict(extra="forbid")
    strengths: list[str] = Field(default_factory=list)
    weaknesses: list[str] = Field(default_factory=list)
    suggestion: str = ""
