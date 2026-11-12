"""管理端 · 用户管理。

原 /admin/users 只有一个只读列表，这里补成完整的账号维护：
列表带状态与反馈数、单条详情、新建（含管理员）、编辑资料/角色/启用状态/密码。

三条安全约束（避免把系统锁死或产生幽灵账号）：
1. 不能给当前登录账号降级或停用；
2. 系统至少保留一名「启用中的管理员」；
3. 用户名/邮箱唯一性交给数据库唯一索引兜底，冲突转 409。
"""

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.deps import get_current_admin, get_db
from app.core.security import hash_password
from app.db.models import Feedback, InterviewReport, InterviewSession, User
from app.schemas.admin import (
    UserCreateIn,
    UserDetailOut,
    UserListItemOut,
    UserUpdateIn,
)

router = APIRouter(prefix="/users", tags=["管理端·用户"])


# 会话与反馈各自先聚合再 join，避免多对多连表把 count / avg 放大
def _session_agg():
    return (
        select(
            InterviewSession.user_id.label("user_id"),
            func.count(InterviewSession.id).label("sessions"),
            func.count(InterviewReport.id).label("reported_sessions"),
            func.round(func.avg(InterviewReport.total_score), 1).label("avg_total"),
            func.max(InterviewSession.created_at).label("last_session_at"),
        )
        .outerjoin(
            InterviewReport, InterviewReport.session_id == InterviewSession.id
        )
        .group_by(InterviewSession.user_id)
        .subquery()
    )


def _feedback_agg():
    return (
        select(
            Feedback.user_id.label("user_id"),
            func.count(Feedback.id).label("feedback_count"),
        )
        .group_by(Feedback.user_id)
        .subquery()
    )


def _row_to_dict(
    user: User,
    sessions,
    reported_sessions,
    avg_total,
    feedback_count,
    last_session_at=None,
) -> dict:
    """统一组装用户输出，字段与 UserListItemOut 对齐。"""
    data = {
        "id": user.id,
        "username": user.username,
        "email": user.email,
        "role": user.role,
        "is_active": user.is_active,
        "created_at": user.created_at,
        "sessions": int(sessions or 0),
        "reported_sessions": int(reported_sessions or 0),
        "avg_total": float(avg_total) if avg_total is not None else None,
        "feedback_count": int(feedback_count or 0),
    }
    if last_session_at is not None:
        data["last_session_at"] = last_session_at
    return data


def _detail_payload(db: Session, user: User) -> dict:
    """单条详情复用列表口径，额外带最后一场面试时间。"""
    sess = _session_agg()
    fb = _feedback_agg()
    row = db.execute(
        select(sess.c.sessions, sess.c.reported_sessions, sess.c.avg_total,
               sess.c.last_session_at, fb.c.feedback_count)
        .select_from(sess)
        .outerjoin(fb, fb.c.user_id == sess.c.user_id)
        .where(sess.c.user_id == user.id)
    ).one_or_none()
    if row is None:
        return _row_to_dict(user, 0, 0, None, 0)
    return _row_to_dict(user, row[0], row[1], row[2], row[4], row[3])


def _get_user_or_404(db: Session, user_id: int) -> User:
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=404, detail="用户不存在")
    return user


def _assert_safe_privilege_change(
    db: Session, target: User, new_role: str | None, new_active: bool | None, current: User
) -> None:
    if target.id == current.id and (new_role == "candidate" or new_active is False):
        raise HTTPException(
            status_code=400, detail="不能降低或停用当前登录的管理员账号"
        )

    # 只有「原本启用中的管理员」被降级/停用，才会减少可用管理员数量
    losing = (
        target.role == "admin"
        and target.is_active
        and ((new_role is not None and new_role != "admin") or new_active is False)
    )
    if not losing:
        return
    remaining = db.scalar(
        select(func.count())
        .select_from(User)
        .where(User.role == "admin", User.is_active.is_(True), User.id != target.id)
    ) or 0
    if remaining == 0:
        raise HTTPException(
            status_code=409, detail="系统必须保留至少一名启用的管理员"
        )


@router.get("", response_model=list[UserListItemOut])
def list_users(
    role: str | None = Query(None, pattern="^(candidate|admin)$"),
    is_active: bool | None = Query(None),
    keyword: str | None = Query(None, max_length=50),
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_admin),
):
    """用户列表。sessions 是「开了几场」，reported_sessions 是「几场走完了」，
    avg_total 的分母是后者。"""
    sess = _session_agg()
    fb = _feedback_agg()
    stmt = (
        select(User, sess.c.sessions, sess.c.reported_sessions,
               sess.c.avg_total, fb.c.feedback_count)
        .outerjoin(sess, sess.c.user_id == User.id)
        .outerjoin(fb, fb.c.user_id == User.id)
        .order_by(User.id)
        .limit(limit)
        .offset(offset)
    )
    if role:
        stmt = stmt.where(User.role == role)
    if is_active is not None:
        stmt = stmt.where(User.is_active.is_(is_active))
    if keyword and keyword.strip():
        kw = f"%{keyword.strip()}%"
        stmt = stmt.where(User.username.like(kw) | User.email.like(kw))

    return [
        _row_to_dict(row[0], row[1], row[2], row[3], row[4])
        for row in db.execute(stmt).all()
    ]


@router.get("/{user_id}", response_model=UserDetailOut)
def get_user(
    user_id: int,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_admin),
):
    return _detail_payload(db, _get_user_or_404(db, user_id))


@router.post("", response_model=UserDetailOut, status_code=status.HTTP_201_CREATED)
def create_user(
    payload: UserCreateIn,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_admin),
):
    """新建账号。role=admin 即创建管理员，无需再手工改库。"""
    user = User(
        username=payload.username,
        email=payload.email,
        password_hash=hash_password(payload.password),
        role=payload.role,
        is_active=payload.is_active,
    )
    db.add(user)
    try:
        db.commit()
    except IntegrityError as e:
        db.rollback()
        raise HTTPException(status_code=409, detail="用户名或邮箱已被占用") from e
    db.refresh(user)
    return _detail_payload(db, user)


@router.patch("/{user_id}", response_model=UserDetailOut)
def update_user(
    user_id: int,
    payload: UserUpdateIn,
    db: Session = Depends(get_db),
    current: User = Depends(get_current_admin),
):
    """编辑用户。只更新显式传入的字段；email 传空串表示清空。"""
    target = _get_user_or_404(db, user_id)
    data = payload.model_dump(exclude_unset=True)

    _assert_safe_privilege_change(
        db, target, data.get("role"), data.get("is_active"), current
    )

    if "password" in data and data["password"]:
        target.password_hash = hash_password(data.pop("password"))
    else:
        data.pop("password", None)

    for key, value in data.items():
        setattr(target, key, value)

    try:
        db.commit()
    except IntegrityError as e:
        db.rollback()
        raise HTTPException(status_code=409, detail="用户名或邮箱已被占用") from e
    db.refresh(target)
    return _detail_payload(db, target)
