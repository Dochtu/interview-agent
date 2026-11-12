"""短期与长期记忆的读取。

短期记忆 = 本场面试已有的问答（rounds 表）
长期记忆 = 往期面试的报告要点（reports 表）
两者都只读，写入分别由 persist 节点和 finish 接口负责。
"""

from sqlalchemy import select

from app.db.models import InterviewReport, InterviewRound, InterviewSession
from app.db.session import SessionLocal


def recent_rounds(session_id: int, k: int = 3) -> str:
    """本场最近 k 轮已作答的问答，用于维持对话连贯。"""
    db = SessionLocal()
    try:
        rows = db.execute(
            select(
                InterviewRound.seq,
                InterviewRound.dimension,
                InterviewRound.question_text,
                InterviewRound.answer_text,
            )
            .where(
                InterviewRound.session_id == session_id,
                InterviewRound.answer_text.isnot(None),
            )
            .order_by(InterviewRound.seq.desc())
            .limit(k)
        ).all()
    finally:
        db.close()

    if not rows:
        return ""

    lines = [
        f"第{seq}轮（{dim}）：问「{q[:40]}」，答「{(a or '')[:80]}」"
        for seq, dim, q, a in reversed(rows)
    ]
    return "本场已有问答：\n" + "\n".join(lines)


def user_memory(user_id: int, k: int = 3) -> str:
    """最近 k 场面试的报告要点，用于识别反复出现的问题。"""
    db = SessionLocal()
    try:
        rows = db.execute(
            select(
                InterviewReport.total_score,
                InterviewReport.summary,
                InterviewReport.suggestion,
            )
            .join(
                InterviewSession,
                InterviewReport.session_id == InterviewSession.id,
            )
            .where(InterviewSession.user_id == user_id)
            .order_by(InterviewReport.created_at.desc())
            .limit(k)
        ).all()
    finally:
        db.close()

    if not rows:
        return ""

    lines = []
    for total, summary, suggestion in reversed(rows):
        s = summary or {}
        dims = "，".join(
            f"{d['dimension']}{d['avg']}" for d in s.get("dimension_scores", [])
        )
        weak = "；".join(s.get("weaknesses", [])) or "无"
        lines.append(f"- 总分{total}（{dims}）；短板：{weak}；建议：{(suggestion or '')[:40]}")
    return "历史面试要点（旧→新）：\n" + "\n".join(lines)
