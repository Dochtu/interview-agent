"""面试反馈的输入输出契约。

候选人原文与管理员处理结论分字段存放：content 只能由候选人写，
admin_note / status 只能由管理员写，任何一侧都不覆盖另一侧的数据。
"""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

# 前后端共用同一组枚举值；前端在 config 里维护文案映射
CATEGORY_VALUES = ("题目质量", "评分公正", "系统体验", "流程建议", "其他")
STATUS_VALUES = ("pending", "reviewed", "resolved")

Category = Literal["题目质量", "评分公正", "系统体验", "流程建议", "其他"]
FeedbackStatus = Literal["pending", "reviewed", "resolved"]


class FeedbackIn(BaseModel):
    """候选人提交/修改本场反馈。"""

    rating: int = Field(ge=1, le=5)
    category: Category = "其他"
    content: str = Field(min_length=1, max_length=1000)


class FeedbackOut(BaseModel):
    """候选人查看自己的反馈。"""

    model_config = ConfigDict(from_attributes=True)

    id: int
    session_id: int
    rating: int
    category: str
    content: str
    status: FeedbackStatus
    admin_note: str | None = None
    created_at: datetime
    updated_at: datetime
    # 候选人据此判断能否再改：管理员一旦开始处理就锁定原文
    editable: bool = True


class FeedbackAdminItemOut(BaseModel):
    """管理端列表项：反馈本体 + 关联的用户与会话上下文。"""

    model_config = ConfigDict(from_attributes=True)

    id: int
    session_id: int
    user_id: int
    username: str | None = None
    job_title: str | None = None
    session_status: str | None = None
    total_score: int | None = None
    rating: int
    category: str
    content: str
    status: FeedbackStatus
    admin_note: str | None = None
    handled_by: int | None = None
    handler_name: str | None = None
    handled_at: datetime | None = None
    created_at: datetime
    updated_at: datetime


class FeedbackPatchIn(BaseModel):
    """管理员处理反馈：至少给一个字段，备注允许显式清空。"""

    status: FeedbackStatus | None = None
    admin_note: str | None = Field(default=None, max_length=1000)
