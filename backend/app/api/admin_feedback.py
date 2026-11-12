"""管理端 · 反馈汇总与处理。

候选人的 content 只读；管理员只写 status / admin_note / 处理人，
两侧数据互不覆盖，处理轨迹可追溯。
"""

from datetime import datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session, aliased

from app.api.deps import get_current_admin, get_db
from app.db.models import Feedback, InterviewReport, InterviewSession, User
from app.schemas.feedback import (
    CATEGORY_VALUES,
    FeedbackAdminItemOut,
    FeedbackPatchIn,
)

router = APIRouter(prefix="/feedback", tags=["管理端·反馈"])

Handler = aliased(User)


def _base_stmt():
    return (
        select(
            Feedback,
            User.username,
            InterviewSession.job_title,
            InterviewSession.status,
            InterviewReport.total_score,
            Handler.username,
        )
        .join(User, Feedback.user_id == User.id)
        .join(InterviewSession, Feedback.session_id == InterviewSession.id)
        .outerjoin(
            InterviewReport, InterviewReport.session_id == InterviewSession.id
        )
        .outerjoin(Handler, Feedback.handled_by == Handler.id)
    )


def _row_to_dict(row) -> dict:
    fb = row[0]
    return {
        "id": fb.id,
        "session_id": fb.session_id,
        "user_id": fb.user_id,
        "username": row[1],
        "job_title": row[2],
        "session_status": row[3],
        "total_score": row[4],
        "rating": fb.rating,
        "category": fb.category,
        "content": fb.content,
        "status": fb.status,
        "admin_note": fb.admin_note,
        "handled_by": fb.handled_by,
        "handler_name": row[5],
        "handled_at": fb.handled_at,
        "created_at": fb.created_at,
        "updated_at": fb.updated_at,
    }


@router.get("/stats")
def feedback_stats(
    db: Session = Depends(get_db),
    _: User = Depends(get_current_admin),
):
    """汇总口径：平均分带样本量，评分/分类/状态分布一次给全，前端不再二次计算。"""
    total, avg_rating = db.execute(
        select(func.count(Feedback.id), func.round(func.avg(Feedback.rating), 2))
    ).one()
    total = int(total or 0)

    status_rows = db.execute(
        select(Feedback.status, func.count(Feedback.id)).group_by(Feedback.status)
    ).all()
    status_counts = {s: int(n) for s, n in status_rows}
    pending = status_counts.get("pending", 0)

    rating_rows = db.execute(
        select(Feedback.rating, func.count(Feedback.id)).group_by(Feedback.rating)
    ).all()
    rating_map = {int(r): int(n) for r, n in rating_rows}

    category_rows = db.execute(
        select(Feedback.category, func.count(Feedback.id)).group_by(Feedback.category)
    ).all()
    category_map = {c: int(n) for c, n in category_rows}

    since = datetime.now() - timedelta(days=7)
    recent = db.scalar(
        select(func.count()).select_from(Feedback).where(Feedback.created_at >= since)
    ) or 0

    resolved = status_counts.get("resolved", 0)
    return {
        "total": total,
        "pending": int(pending),
        "reviewed": status_counts.get("reviewed", 0),
        "resolved": resolved,
        "avg_rating": float(avg_rating) if avg_rating is not None else None,
        "avg_rating_samples": total,
        "resolve_rate": round(resolved / total * 100, 1) if total else 0.0,
        "recent_7d": int(recent),
        "rating_distribution": [
            {"rating": r, "count": rating_map.get(r, 0)} for r in range(1, 6)
        ],
        "category_distribution": [
            {"category": c, "count": category_map.get(c, 0)} for c in CATEGORY_VALUES
        ],
    }


@router.get("", response_model=list[FeedbackAdminItemOut])
def list_feedback(
    status_filter: str | None = Query(None, alias="status", pattern="^(pending|reviewed|resolved)$"),
    rating: int | None = Query(None, ge=1, le=5),
    category: str | None = Query(None),
    keyword: str | None = Query(None, max_length=50),
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_admin),
):
    stmt = _base_stmt().order_by(Feedback.created_at.desc(), Feedback.id.desc())
    if status_filter:
        stmt = stmt.where(Feedback.status == status_filter)
    if rating:
        stmt = stmt.where(Feedback.rating == rating)
    if category:
        stmt = stmt.where(Feedback.category == category)
    if keyword and keyword.strip():
        kw = f"%{keyword.strip()}%"
        stmt = stmt.where(
            Feedback.content.like(kw)
            | User.username.like(kw)
            | InterviewSession.job_title.like(kw)
        )
    stmt = stmt.limit(limit).offset(offset)
    return [_row_to_dict(row) for row in db.execute(stmt).all()]


@router.get("/{feedback_id}", response_model=FeedbackAdminItemOut)
def get_feedback(
    feedback_id: int,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_admin),
):
    row = db.execute(_base_stmt().where(Feedback.id == feedback_id)).one_or_none()
    if row is None:
        raise HTTPException(status_code=404, detail="反馈不存在")
    return _row_to_dict(row)


@router.patch("/{feedback_id}", response_model=FeedbackAdminItemOut)
def patch_feedback(
    feedback_id: int,
    payload: FeedbackPatchIn,
    db: Session = Depends(get_db),
    current: User = Depends(get_current_admin),
):
    """处理反馈。status 改回 pending 会清掉处理人，避免留下「已处理但没人」的脏数据。"""
    fb = db.get(Feedback, feedback_id)
    if fb is None:
        raise HTTPException(status_code=404, detail="反馈不存在")

    data = payload.model_dump(exclude_unset=True)
    if not data:
        raise HTTPException(status_code=400, detail="没有需要更新的内容")

    if "status" in data and data["status"] is not None:
        fb.status = data["status"]
    if "admin_note" in data:
        note = (data["admin_note"] or "").strip()
        fb.admin_note = note or None

    if fb.status == "pending" and "status" in data:
        fb.handled_by = None
        fb.handled_at = None
    else:
        fb.handled_by = current.id
        fb.handled_at = datetime.now()

    db.commit()
    db.refresh(fb)
    row = db.execute(_base_stmt().where(Feedback.id == feedback_id)).one()
    return _row_to_dict(row)


@router.delete("/{feedback_id}")
def delete_feedback(
    feedback_id: int,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_admin),
):
    fb = db.get(Feedback, feedback_id)
    if fb is None:
        raise HTTPException(status_code=404, detail="反馈不存在")
    db.delete(fb)
    db.commit()
    return {"id": feedback_id, "deleted": True}
