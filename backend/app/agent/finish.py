"""终止条件：纯判断 + 查库组装，两处共用同一口径。"""

from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.agent.schemas import DIMENSIONS
from app.config import get_settings
from app.db.models import InterviewRound, RoundScore


def check_finish(
    round_count: int,
    covered: set[str],
    avg_scores: dict[str, int],
    max_rounds: int = 8,
    target_coverage: int = 70,
    elapsed_minutes: float = 0.0,
    max_duration_minutes: int = 45,
    hard_only: bool = False,
) -> tuple[bool, str]:
    """三条终止条件：时长、轮次、覆盖度达标后的分数判断。

    target_coverage 是百分比（默认 70）。三维度下 2/3≈67% 不达标、
    3/3=100% 达标；把它调低可以让两维度覆盖也能提前收尾。
    """
    if elapsed_minutes >= max_duration_minutes:
        return True, "已达最长面试时长"

    if round_count >= max_rounds:
        return True, "已达最大轮次"

    if hard_only:
        return False, ""

    ratio = len(set(covered) & set(DIMENSIONS)) / len(DIMENSIONS) * 100
    if ratio < target_coverage:
        return False, ""

    weakest = min(avg_scores.get(d, 0) for d in DIMENSIONS)
    if weakest >= 70:
        return True, "覆盖度达标且整体达标"

    if round_count >= 6:
        return True, "覆盖度达标且追问轮次充分"

    return False, ""


def evaluate_finish(db: Session, session) -> tuple[bool, str]:
    """统一执行硬上限，并读取已保存的 Agent 收尾决定。"""
    cfg = get_settings().agent
    # 只看已作答轮次：刚出但还没答的题不能算进覆盖度或轮次，
    # 否则终止判断会在用户还没回答时就提前触发。
    answered = db.scalar(
        select(func.count())
        .select_from(InterviewRound)
        .where(
            InterviewRound.session_id == session.id,
            InterviewRound.answer_text.isnot(None),
        )
    ) or 0
    started = session.started_at
    elapsed = (datetime.now() - started).total_seconds() / 60 if started else 0.0
    limits = {
        "max_rounds": cfg.max_rounds,
        "target_coverage": session.target_coverage,
        "elapsed_minutes": elapsed,
        "max_duration_minutes": cfg.max_duration_minutes,
    }
    hard_stop = check_finish(answered, set(), {}, hard_only=True, **limits)
    if hard_stop[0]:
        return hard_stop

    latest = db.scalar(
        select(InterviewRound.evaluation)
        .where(InterviewRound.session_id == session.id, InterviewRound.answer_text.isnot(None))
        .order_by(InterviewRound.seq.desc())
        .limit(1)
    ) or {}
    if latest.get("agent_finish"):
        return True, "Agent 建议结束本场面试"
    if latest.get("agent_plan"):
        # 覆盖和评分交由决策节点判断，时长和轮次上限由服务端执行。
        return False, ""

    covered = set(
        db.scalars(
            select(InterviewRound.dimension).where(
                InterviewRound.session_id == session.id,
                InterviewRound.answer_text.isnot(None),
            )
        ).all()
    )
    rows = db.execute(
        select(RoundScore.dimension, func.avg(RoundScore.score))
        .join(InterviewRound, RoundScore.round_id == InterviewRound.id)
        .where(InterviewRound.session_id == session.id)
        .group_by(RoundScore.dimension)
    ).all()
    avg_scores = {d: int(v) for d, v in rows}

    return check_finish(answered, covered, avg_scores, **limits)
