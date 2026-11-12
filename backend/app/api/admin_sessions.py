"""管理端 · 会话列表、全过程回放与记录修正。

回放把一条面试链路上分散在各张表的数据按时间顺序串起来：
准入分析 → 逐轮出题/作答/评分/追问 → 终止判定 → 最终报告 → 候选人反馈。

除回放本身只读外，另提供两种维护能力：
- 修正单轮评分与评语（报告总分同步重算）；
- 硬删除整场面试（级联清理轮次、评分、报告、反馈）。
"""

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.agent.finish import evaluate_finish
from app.agent.schemas import DIMENSIONS
from app.agent.scoring import grounded_evidence
from app.api.deps import get_current_admin, get_db
from app.db.models import (
    Feedback,
    InterviewReport,
    InterviewRound,
    InterviewSession,
    RoundScore,
    User,
)
from app.schemas.admin import (
    RoundEditIn,
    RoundEditOut,
    SessionDeleteOut,
    SessionDetailOut,
)

router = APIRouter(prefix="/sessions", tags=["管理端·会话"])


@router.get("")
def list_all_sessions(
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
    status_filter: str | None = Query(None, alias="status"),
    keyword: str | None = Query(None, max_length=50),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_admin),
):
    """全部会话列表，带候选人、轮次、总分与是否已反馈。"""
    answered = (
        select(
            InterviewRound.session_id.label("session_id"),
            func.count(InterviewRound.id).label("answered_count"),
        )
        .where(InterviewRound.answer_text.isnot(None))
        .group_by(InterviewRound.session_id)
        .subquery()
    )
    stmt = (
        select(
            InterviewSession.id,
            InterviewSession.job_title,
            InterviewSession.status,
            InterviewSession.round_count,
            InterviewSession.created_at,
            InterviewSession.user_id,
            User.username,
            InterviewReport.total_score,
            answered.c.answered_count,
            Feedback.id,
        )
        .join(User, InterviewSession.user_id == User.id)
        .outerjoin(InterviewReport, InterviewReport.session_id == InterviewSession.id)
        .outerjoin(answered, answered.c.session_id == InterviewSession.id)
        .outerjoin(Feedback, Feedback.session_id == InterviewSession.id)
        .order_by(InterviewSession.id.desc())
        .limit(limit)
        .offset(offset)
    )
    if status_filter:
        stmt = stmt.where(InterviewSession.status == status_filter)
    if keyword and keyword.strip():
        kw = f"%{keyword.strip()}%"
        stmt = stmt.where(
            User.username.like(kw) | InterviewSession.job_title.like(kw)
        )

    rows = db.execute(stmt).all()
    return [
        {
            "id": sid,
            "job_title": job,
            "status": status_,
            "round_count": int(rc),
            "created_at": created,
            "user_id": uid,
            "username": name,
            "total_score": score,
            "answered_count": int(ans or 0),
            "has_feedback": fid is not None,
        }
        for sid, job, status_, rc, created, uid, name, score, ans, fid in rows
    ]


def _recalc_report(db: Session, session_id: int) -> dict | None:
    """按当前评分重算报告总分与维度均分。

    只重算数字：优势/短板/建议是模型基于原评分生成的文本，改分后不会自动重写，
    调用方需把 narrative_stale 透给前端，避免让人误以为整份报告已重新生成。
    """
    report = db.scalar(
        select(InterviewReport).where(InterviewReport.session_id == session_id)
    )
    if report is None:
        return None

    rows = db.execute(
        select(RoundScore.dimension, func.avg(RoundScore.score))
        .join(InterviewRound, RoundScore.round_id == InterviewRound.id)
        .where(InterviewRound.session_id == session_id)
        .group_by(RoundScore.dimension)
    ).all()
    avg_scores = {d: int(v) for d, v in rows}
    total = round(sum(avg_scores.get(d, 0) for d in DIMENSIONS) / len(DIMENSIONS))

    summary = dict(report.summary or {})
    summary["dimension_scores"] = [
        {"dimension": d, "avg": avg_scores.get(d, 0)} for d in DIMENSIONS
    ]
    report.summary = summary
    report.total_score = total
    db.flush()
    return {"total_score": total, "dimension_scores": summary["dimension_scores"]}


@router.patch("/{session_id}/rounds/{round_id}", response_model=RoundEditOut)
def edit_round(
    session_id: int,
    round_id: int,
    payload: RoundEditIn,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_admin),
):
    """修正单轮的维度评分与评语。只改评估结果，不动题干与候选人答案。"""
    item = db.get(InterviewSession, session_id)
    if item is None:
        raise HTTPException(status_code=404, detail="会话不存在")

    round_ = db.scalar(
        select(InterviewRound).where(
            InterviewRound.id == round_id,
            InterviewRound.session_id == session_id,
        )
    )
    if round_ is None:
        raise HTTPException(status_code=404, detail="轮次不存在")

    if payload.scores is not None:
        if not payload.scores:
            raise HTTPException(status_code=400, detail="评分不能为空，如需清空请删除该轮")
        # 全量替换：先落删除再插入，避免撞 (round_id, dimension) 唯一约束
        for old in db.scalars(
            select(RoundScore).where(RoundScore.round_id == round_.id)
        ).all():
            db.delete(old)
        db.flush()
        db.add_all(
            [
                RoundScore(round_id=round_.id, dimension=s.dimension, score=s.score)
                for s in payload.scores
            ]
        )

    if payload.comment is not None:
        round_.evaluation = {
            **(round_.evaluation or {}),
            "comment": payload.comment.strip(),
        }

    db.commit()
    db.refresh(round_)

    # 只有改分才需要重算；只改评语时报告数字不受影响
    report_info = None
    if payload.scores is not None:
        report_info = _recalc_report(db, session_id)
        if report_info is not None:
            db.commit()

    scores = db.execute(
        select(RoundScore.dimension, RoundScore.score).where(
            RoundScore.round_id == round_.id
        )
    ).all()

    return {
        "round_id": round_.id,
        "seq": round_.seq,
        "scores": [{"dimension": d, "score": s} for d, s in scores],
        "comment": str((round_.evaluation or {}).get("comment", "") or ""),
        "report": report_info,
        "narrative_stale": report_info is not None,
    }


@router.delete("/{session_id}", response_model=SessionDeleteOut)
def delete_session(
    session_id: int,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_admin),
):
    """硬删除整场面试。轮次、评分、报告、反馈都由 ORM 级联清理。

    先数一遍关联数据再删，返回给前端做删除回执——管理端的破坏性操作要有据可查。
    """
    item = db.get(InterviewSession, session_id)
    if item is None:
        raise HTTPException(status_code=404, detail="会话不存在")

    rounds = db.scalar(
        select(func.count())
        .select_from(InterviewRound)
        .where(InterviewRound.session_id == session_id)
    ) or 0
    scores = db.scalar(
        select(func.count(RoundScore.id))
        .join(InterviewRound, RoundScore.round_id == InterviewRound.id)
        .where(InterviewRound.session_id == session_id)
    ) or 0
    reports = db.scalar(
        select(func.count())
        .select_from(InterviewReport)
        .where(InterviewReport.session_id == session_id)
    ) or 0
    feedbacks = db.scalar(
        select(func.count())
        .select_from(Feedback)
        .where(Feedback.session_id == session_id)
    ) or 0

    db.delete(item)
    db.commit()

    return {
        "id": session_id,
        "deleted": True,
        "rounds": int(rounds),
        "scores": int(scores),
        "reports": int(reports),
        "feedbacks": int(feedbacks),
    }


@router.get("/{session_id}/detail", response_model=SessionDetailOut)
def session_detail(
    session_id: int,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_admin),
):
    """单场面试的完整过程。会话不存在返回 404，不做候选人维度的隔离。"""
    item = db.get(InterviewSession, session_id)
    if item is None:
        raise HTTPException(status_code=404, detail="会话不存在")

    owner = db.get(User, item.user_id)
    if owner is None:
        # 用户被删但会话因外键残留时，仍要能回放，只是用户信息降级展示
        owner_info = {"id": item.user_id, "username": "（已注销）", "email": None, "role": "unknown"}
    else:
        owner_info = {
            "id": owner.id,
            "username": owner.username,
            "email": owner.email,
            "role": owner.role,
        }

    rounds = db.scalars(
        select(InterviewRound)
        .where(InterviewRound.session_id == session_id)
        .order_by(InterviewRound.seq)
    ).all()

    score_rows = db.execute(
        select(RoundScore.round_id, RoundScore.dimension, RoundScore.score)
        .join(InterviewRound, RoundScore.round_id == InterviewRound.id)
        .where(InterviewRound.session_id == session_id)
    ).all()
    by_round: dict[int, list[dict]] = {}
    for rid, dim, score in score_rows:
        by_round.setdefault(rid, []).append({"dimension": dim, "score": score})

    round_items = []
    for r in rounds:
        ev = r.evaluation or {}
        round_items.append(
            {
                "round_id": r.id,
                "seq": r.seq,
                "dimension": r.dimension,
                "question_text": r.question_text,
                "answer_text": r.answer_text,
                "is_followup": bool(ev.get("is_followup", False)),
                "followup_depth": int(r.followup_depth or 0),
                "need_followup": bool(r.need_followup),
                "followup_reason": str(ev.get("followup_reason", "") or ""),
                "reference_points": [str(p) for p in ev.get("reference_points", [])],
                "comment": str(ev.get("comment", "") or ""),
                "evidence": grounded_evidence(ev.get("evidence"), r.answer_text),
                "scores": by_round.get(r.id, []),
                "created_at": r.created_at,
            }
        )

    report = db.scalar(
        select(InterviewReport).where(InterviewReport.session_id == session_id)
    )
    report_item = None
    if report is not None:
        summary = report.summary or {}
        report_item = {
            "report_id": report.id,
            "total_score": report.total_score,
            "dimension_scores": summary.get("dimension_scores", []),
            "strengths": summary.get("strengths", []),
            "weaknesses": summary.get("weaknesses", []),
            "suggestion": report.suggestion,
            "created_at": report.created_at,
        }

    feedback = db.scalar(
        select(Feedback).where(Feedback.session_id == session_id)
    )
    feedback_item = None
    if feedback is not None:
        feedback_item = {
            "id": feedback.id,
            "rating": feedback.rating,
            "category": feedback.category,
            "content": feedback.content,
            "status": feedback.status,
            "admin_note": feedback.admin_note,
            "created_at": feedback.created_at.isoformat() if feedback.created_at else None,
        }

    should_finish, reason = evaluate_finish(db, item)

    return {
        "id": item.id,
        "job_title": item.job_title,
        "status": item.status,
        "round_count": item.round_count,
        "answered_count": sum(1 for r in rounds if r.answer_text),
        "target_coverage": item.target_coverage,
        "started_at": item.started_at,
        "ended_at": item.ended_at,
        "created_at": item.created_at,
        "user": owner_info,
        "jd_text": item.jd_text,
        "resume_text": item.resume_text,
        "analysis": item.analysis,
        "finish_should": should_finish,
        "finish_reason": reason,
        "rounds": round_items,
        "report": report_item,
        "feedback": feedback_item,
    }
