"""给模型调用的工具集。

docstring 就是工具的说明书——模型完全靠它判断"什么时候该调用"，
所以描述要写清"做什么"和"什么时候用"，而不是实现细节。
"""

from typing import Literal

from langchain_core.tools import BaseTool, tool
from sqlalchemy import func, select

from app.agent.questions import fallback_candidates
from app.config import get_settings
from app.db.models import InterviewRound, InterviewSession, RoundScore
from app.db.session import SessionLocal
from app.services.question_bank import fetch_question, search_questions

Dimension = Literal["专业能力", "表达逻辑", "项目经验"]


def make_question_tools() -> tuple[BaseTool, BaseTool]:
    """成对生成"检索题目"与"取答案"两个工具，共享一份允许 id 集合。

    get_question_answer 只接受本次检索返回过的 id，防止模型编造 id。
    每次请求都要重新调用本函数——allowed 是闭包状态，不能跨请求共享。
    """
    allowed: set[int] = set()

    @tool
    def search_question_bank(query: str, dimension: Dimension) -> str:
        """从面试题库中检索题目。当需要考察某个具体技术点、且希望使用标准题目时调用。

        Args:
            query: 检索用的技术关键词，描述想考察的内容，例如"工具调用失败重试"
            dimension: 考察维度，只能取 专业能力 / 表达逻辑 / 项目经验
        """
        cfg = get_settings().qdrant
        hits = search_questions(
            query=query,
            dimension=dimension,
            top_k=3,
            threshold=cfg.threshold,
        )
        prefix = "题库候选：\n"
        if not hits:
            # 语义没命中不等于该维度没题。走全量属性兜底，
            # 管理端导入的题（id 20000+）才不会被前 100 条种子题挡在门外。
            hits = fallback_candidates(dimension, k=3)
            prefix = "语义检索未命中，以下为该维度兜底候选：\n"
        if not hits:
            return "题库无匹配结果，请自行出题。"

        allowed.update(h["id"] for h in hits)
        return prefix + "\n".join(
            f"[id={h['id']}] {h['question_text']}" for h in hits
        )

    @tool
    def get_question_answer(question_id: int) -> str:
        """获取指定题目的参考答案与评分要点。检索到题目后、评分前调用它拿参考标准。

        Args:
            question_id: 题目 id，只能取自 search_question_bank 返回的 id 字段
        """
        if question_id not in allowed:
            return (
                f"id={question_id} 不在本次检索结果中。"
                f"可用的 id 只有：{sorted(allowed)}，请从中选择一个。"
            )

        row = fetch_question(question_id)
        if row is None:
            return f"题目不存在：id={question_id}"

        points = row.get("reference_points") or []
        lines = [f"题目：{row['question_text']}"]
        if points:
            lines.append("评分要点：")
            lines.extend(f"- {p}" for p in points)
        lines.append(f"参考答案：{row.get('answer_text', '')[:600]}")
        return "\n".join(lines)

    return search_question_bank, get_question_answer


def make_weak_dimension_tool(user_id: int) -> BaseTool:
    """生成"查历史薄弱维度"工具。

    用户 id 通过闭包绑定，不做成工具参数——否则模型能传别人的 id 越权查数据。
    """

    @tool
    def get_user_weak_dimensions() -> str:
        """查询该候选人历史面试中各维度的平均分，找出薄弱项。出题前调用可优先补弱项。"""
        db = SessionLocal()
        try:
            rows = db.execute(
                select(
                    RoundScore.dimension,
                    func.avg(RoundScore.score),
                    func.count(RoundScore.id),
                )
                .join(InterviewRound, RoundScore.round_id == InterviewRound.id)
                .join(
                    InterviewSession,
                    InterviewRound.session_id == InterviewSession.id,
                )
                .where(InterviewSession.user_id == user_id)
                .group_by(RoundScore.dimension)
            ).all()
        finally:
            db.close()

        if not rows:
            return "该候选人没有历史面试记录。"

        stats = {d: (float(avg), int(cnt)) for d, avg, cnt in rows}
        ordered = sorted(stats, key=lambda d: stats[d][0])
        parts = [f"{d}：{stats[d][0]:.0f} 分（{stats[d][1]} 次）" for d in ordered]
        return (
            "历史各维度平均分（按分数升序）：" + "；".join(parts)
            + f"\n最需补强：{ordered[0]}"
        )

    return get_user_weak_dimensions
