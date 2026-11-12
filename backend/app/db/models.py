from datetime import datetime

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.session import Base


class QuestionCatalog(Base):
    __tablename__ = "question_catalog"

    id: Mapped[int] = mapped_column(primary_key=True)
    next_admin_id: Mapped[int] = mapped_column(Integer)


class BankQuestion(Base):
    __tablename__ = "bank_questions"
    __table_args__ = {"mysql_charset": "utf8mb4"}

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=False)
    question_text: Mapped[str] = mapped_column(Text)
    dimension: Mapped[str] = mapped_column(String(30), index=True)
    source: Mapped[str] = mapped_column(Text)
    details: Mapped[dict] = mapped_column(JSON)
    deleted: Mapped[bool] = mapped_column(Boolean, default=False)
    sync_after: Mapped[datetime | None] = mapped_column(DateTime, index=True)


# 用户的映射表
class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    username: Mapped[str] = mapped_column(String(50), unique=True, index=True)
    email: Mapped[str | None] = mapped_column(String(120), unique=True, index=True, default=None)
    password_hash: Mapped[str] = mapped_column(String(255))
    role: Mapped[str] = mapped_column(String(20), default="candidate")
    is_active: Mapped[bool] = mapped_column(default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())

    feedbacks: Mapped[list["Feedback"]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )

# 面试记录映射表
class InterviewSession(Base):
    """一场面试。"""

    __tablename__ = "sessions"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    job_title: Mapped[str] = mapped_column(String(100))
    jd_text: Mapped[str | None] = mapped_column(Text, default=None)
    resume_text: Mapped[str | None] = mapped_column(Text, default=None)
    status: Mapped[str] = mapped_column(String(20), default="ongoing")
    round_count: Mapped[int] = mapped_column(default=0)
    target_coverage: Mapped[int] = mapped_column(default=70)
    # 阶段一准入解析结果（硬性/软性要求、候选人画像、达标判定），避免重复调模型
    analysis: Mapped[dict | None] = mapped_column(JSON, default=None)
    started_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    ended_at: Mapped[datetime | None] = mapped_column(DateTime, default=None)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())

    rounds: Mapped[list["InterviewRound"]] = relationship(
        back_populates="session", cascade="all, delete-orphan"
    )
    # 必须带 cascade：否则删除会话时 ORM 会把 reports.session_id 置 NULL，
    # 撞上 NOT NULL 约束，整场删除直接失败（数据库的 ondelete 只在 DB 层生效）。
    report: Mapped["InterviewReport | None"] = relationship(
        back_populates="session", uselist=False, cascade="all, delete-orphan"
    )
    feedback: Mapped["Feedback | None"] = relationship(
        back_populates="session", uselist=False, cascade="all, delete-orphan"
    )


# 面试轮次映射表

class InterviewRound(Base):
    """
        UniqueConstraint约束了session_id和seq的组合唯一,防止插入重复的轮次
    """

    __tablename__ = "rounds"
    __table_args__ = (
        UniqueConstraint("session_id", "seq", name="uq_rounds_session_seq"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    session_id: Mapped[int] = mapped_column(
        ForeignKey("sessions.id", ondelete="CASCADE"), index=True
    )
    seq: Mapped[int] = mapped_column()
    dimension: Mapped[str] = mapped_column(String(30))
    question_text: Mapped[str] = mapped_column(Text)
    answer_text: Mapped[str | None] = mapped_column(Text, default=None)
    need_followup: Mapped[bool] = mapped_column(Boolean, default=False)
    followup_depth: Mapped[int] = mapped_column(default=0)
    evaluation: Mapped[dict | None] = mapped_column(JSON, default=None)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())

    session: Mapped["InterviewSession"] = relationship(back_populates="rounds")
    scores: Mapped[list["RoundScore"]] = relationship(
        back_populates="round", cascade="all, delete-orphan"
    )

# 轮次得分映射表
class RoundScore(Base):
    """Index约束了dimension的索引,加快查询速度"""
    __tablename__ = "round_scores"
    __table_args__ = (
        UniqueConstraint("round_id", "dimension", name="uq_scores_round_dim"),
        Index("ix_scores_dimension", "dimension"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    round_id: Mapped[int] = mapped_column(
        ForeignKey("rounds.id", ondelete="CASCADE")
    )
    dimension: Mapped[str] = mapped_column(String(30))
    score: Mapped[int] = mapped_column(SmallInteger)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())

    round: Mapped["InterviewRound"] = relationship(back_populates="scores")

# 面试最终报告映射表
class InterviewReport(Base):


    __tablename__ = "reports"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    session_id: Mapped[int] = mapped_column(
        ForeignKey("sessions.id", ondelete="CASCADE"), unique=True
    )
    total_score: Mapped[int] = mapped_column(SmallInteger)
    summary: Mapped[dict | None] = mapped_column(JSON, default=None)
    suggestion: Mapped[str | None] = mapped_column(Text, default=None)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())

    session: Mapped["InterviewSession"] = relationship(back_populates="report")


# 面试反馈映射表
class Feedback(Base):
    """候选人面试结束后的主观反馈。

    一场面试最多一条（session_id 唯一），候选人可在管理员处理前修改；
    管理员在 admin_note 里记录处理结论，不改动候选人原文，保留可追溯性。
    """

    __tablename__ = "feedbacks"
    __table_args__ = (
        UniqueConstraint("session_id", name="uq_feedback_session"),
        Index("ix_feedback_status", "status"),
        Index("ix_feedback_created", "created_at"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    session_id: Mapped[int] = mapped_column(
        ForeignKey("sessions.id", ondelete="CASCADE"), unique=True, index=True
    )
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    rating: Mapped[int] = mapped_column(SmallInteger)       # 1~5 星
    category: Mapped[str] = mapped_column(String(30), default="其他")
    content: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(20), default="pending")  # pending/reviewed/resolved
    admin_note: Mapped[str | None] = mapped_column(Text, default=None)
    handled_by: Mapped[int | None] = mapped_column(Integer, default=None)
    handled_at: Mapped[datetime | None] = mapped_column(DateTime, default=None)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), onupdate=func.now()
    )

    user: Mapped["User"] = relationship(back_populates="feedbacks")
    session: Mapped["InterviewSession"] = relationship(back_populates="feedback")
