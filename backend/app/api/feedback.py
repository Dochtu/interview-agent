"""候选人端 · 面试反馈。

一场面试一条反馈：POST 是 upsert，未提交时创建、待处理时允许修改，
管理员开始处理后锁定原文，避免「一边看一边被改掉」。
"""

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, get_db
from app.db.models import Feedback, InterviewSession, User
from app.schemas.feedback import FeedbackIn, FeedbackOut

router = APIRouter(tags=["面试反馈"])


def _own_session(db: Session, session_id: int, user_id: int) -> InterviewSession:
    """越权访问一律 404，不暴露他人会话是否存在。"""
    item = db.get(InterviewSession, session_id)
    if item is None or item.user_id != user_id:
        raise HTTPException(status_code=404, detail="会话不存在")
    return item


def _feedback_out(fb: Feedback) -> dict:
    return {
        "id": fb.id,
        "session_id": fb.session_id,
        "rating": fb.rating,
        "category": fb.category,
        "content": fb.content,
        "status": fb.status,
        "admin_note": fb.admin_note,
        "created_at": fb.created_at,
        "updated_at": fb.updated_at,
        "editable": fb.status == "pending",
    }


@router.get("/sessions/{session_id}/feedback", response_model=FeedbackOut | None)
def get_my_feedback(
    session_id: int,
    db: Session = Depends(get_db),
    current: User = Depends(get_current_user),
):
    """未提交时返回 null，前端据此显示「填写反馈」而不是报错。"""
    _own_session(db, session_id, current.id)
    fb = db.scalar(select(Feedback).where(Feedback.session_id == session_id))
    return _feedback_out(fb) if fb else None


@router.post(
    "/sessions/{session_id}/feedback",
    response_model=FeedbackOut,
    status_code=status.HTTP_201_CREATED,
)
def upsert_my_feedback(
    session_id: int,
    payload: FeedbackIn,
    db: Session = Depends(get_db),
    current: User = Depends(get_current_user),
):
    session = _own_session(db, session_id, current.id)
    if session.status != "finished":
        raise HTTPException(status_code=409, detail="面试结束后才能提交反馈")

    fb = db.scalar(select(Feedback).where(Feedback.session_id == session_id))
    if fb is not None and fb.status != "pending":
        raise HTTPException(status_code=409, detail="反馈已进入处理流程，不能修改")

    if fb is None:
        fb = Feedback(
            session_id=session_id,
            user_id=current.id,
            rating=payload.rating,
            category=payload.category,
            content=payload.content.strip(),
        )
        db.add(fb)
    else:
        fb.rating = payload.rating
        fb.category = payload.category
        fb.content = payload.content.strip()

    try:
        db.commit()
    except IntegrityError as e:
        db.rollback()
        # 并发下同一场面试被提交两次，唯一索引会拦住后一个
        raise HTTPException(status_code=409, detail="该场面试已有反馈，请刷新后重试") from e
    db.refresh(fb)
    return _feedback_out(fb)


@router.get("/feedback/mine", response_model=list[FeedbackOut])
def list_my_feedback(
    limit: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
    current: User = Depends(get_current_user),
):
    """我的反馈列表，历史记录页可据此标注每场是否已反馈。"""
    rows = db.scalars(
        select(Feedback)
        .where(Feedback.user_id == current.id)
        .order_by(Feedback.created_at.desc())
        .limit(limit)
    ).all()
    return [_feedback_out(fb) for fb in rows]
