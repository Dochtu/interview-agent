# HTTPException是用于主动抛出异常的类

import asyncio
import json
import uuid
from pathlib import Path as FilePath

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile, status
from fastapi.responses import StreamingResponse
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.agent.admission import (
    AdmissionResult,
    degrade_admission,
    missing_fields,
    parse_admission,
)
from app.agent.finish import evaluate_finish
from app.agent.clarification import clarify_question
from app.agent.report import dimension_summary
from app.agent.schemas import DIMENSIONS
from app.agent.memory import user_memory
from app.agent.scoring import evaluate_answer, grounded_evidence
from app.api.deps import get_current_user, get_db
from app.schemas.session import (
    AnalysisOut,
    AnswerIn,
    ClarifyQuestionIn,
    ResumeUploadOut,
    SessionCreateIn,
    SessionInputsIn,
    SessionListItem,
    SessionOut,
)
from app.db.models import InterviewReport, InterviewRound, InterviewSession, RoundScore, User
from app.agent.graph import build_graph
from app.services.document import get_extractor
from app.services.llm import get_llm
from app.services.operation_metrics import measure, observe
from app.services.session_execution import serialize_session_operation

from datetime import datetime

# 创建一个API路由器，标签设为面试会话
router = APIRouter(prefix="/sessions", tags=["面试会话"])


# 创建面试会话
@router.post("", response_model=SessionOut, status_code=status.HTTP_201_CREATED)
def create_session(
    payload: SessionCreateIn,       #进行数据校验
    db: Session = Depends(get_db),  #依赖注入，获取数据库会话
    current: User = Depends(get_current_user),  #依赖注入，获取当前用户
):
    # ORM实体实例化
    item = InterviewSession(
        user_id=current.id,
        job_title=payload.job_title,
        jd_text=payload.jd_text,
        resume_text=payload.resume_text,
        status="ongoing",
    )
    #数据库事务持久化
    db.add(item)
    db.commit()
    db.refresh(item)
    return item


# ---------- 阶段一：准备与准入 ----------

@router.post("/{session_id}/analyze", response_model=AnalysisOut)
@measure("session.analyze")
@serialize_session_operation
def analyze_session(
    session_id: int,
    force: bool = Query(False),
    db: Session = Depends(get_db),
    current: User = Depends(get_current_user),
):
    """环节 2+3：解析硬性/软性要求与画像，并给出达标判定。

    结果缓存在 sessions.analysis，刷新准备页不会重复调模型；
    force=true 或补填输入后会重新解析（对应图里「追问补充 → 回到 2」的回边）。
    """
    user_id = current.id
    item = _owned_session(db, session_id, user_id)
    if item.status == "finished":
        raise HTTPException(status_code=409, detail="该场面试已结束")

    cached = False
    degraded = False
    if item.analysis and not force:
        raw = dict(item.analysis)
        degraded = bool(raw.pop("_degraded", False))
        result = AdmissionResult.model_validate(raw)
        cached = True
    else:
        inputs = (item.job_title, item.jd_text, item.resume_text)
        db.rollback()
        try:
            result = parse_admission(get_llm(), *inputs)
        except Exception as e:
            result = degrade_admission(inputs[1])
            degraded = True
            print(f"[admission] 解析降级：{type(e).__name__}: {e}")

        # 判定不通过却说不出具体不满足项时按放行处理，避免模型误杀
        if not result.passed and not result.unmatched:
            result = result.model_copy(
                update={"passed": True, "note": "判定依据不足，按放行处理"}
            )

        item = _owned_session(db, session_id, user_id, lock=True)
        if item.status == "finished" or inputs != (item.job_title, item.jd_text, item.resume_text):
            raise HTTPException(status_code=409, detail="面试状态或资料已更新，请重新分析")
        item.analysis = {**result.model_dump(), "_degraded": degraded}
        db.commit()

    missing = missing_fields(item.jd_text, item.resume_text, result)
    return AnalysisOut(
        session_id=item.id,
        job_title=item.job_title,
        hard_requirements=result.hard_requirements,
        soft_requirements=result.soft_requirements,
        profile=result.profile,
        passed=result.passed,
        unmatched=result.unmatched,
        suggested_roles=result.suggested_roles,
        note=result.note,
        missing=missing,
        cached=cached,
        degraded=degraded,
    )


@router.patch("/{session_id}/inputs", response_model=SessionOut)
def update_session_inputs(
    session_id: int,
    payload: SessionInputsIn,
    db: Session = Depends(get_db),
    current: User = Depends(get_current_user),
):
    """环节 4：补填 JD / 项目细节，清空解析缓存以触发重新分析。"""
    item = _owned_session(db, session_id, current.id, lock=True)
    if item.status == "finished":
        raise HTTPException(status_code=409, detail="该场面试已结束")
    if item.round_count > 0:
        raise HTTPException(status_code=409, detail="已开始出题，不能再修改输入")

    data = payload.model_dump(exclude_unset=True)
    if not data:
        raise HTTPException(status_code=400, detail="没有需要更新的内容")
    for key, value in data.items():
        setattr(item, key, value)

    item.analysis = None
    db.commit()
    db.refresh(item)
    return item


# 列出面试会话
@router.get("", response_model=list[SessionListItem])
def list_sessions(
    db: Session = Depends(get_db),
    current: User = Depends(get_current_user),
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
):
    rows = db.execute(
        select(InterviewSession, InterviewReport.total_score)
        .outerjoin(InterviewReport, InterviewReport.session_id == InterviewSession.id)
        .where(InterviewSession.user_id == current.id)
        .order_by(InterviewSession.created_at.desc())
        .limit(limit)
        .offset(offset)
    ).all()

    return [
        {
            "id": s.id,
            "job_title": s.job_title,
            "status": s.status,
            "round_count": s.round_count,
            "created_at": s.created_at,
            "ended_at": s.ended_at,
            "target_coverage": s.target_coverage,
            "started_at": s.started_at,
            "total_score": score,
        }
        for s, score in rows
    ]

# 获取面试会话
@router.get("/{session_id}", response_model=SessionOut)
def get_session(
    session_id: int,
    db: Session = Depends(get_db),
    current: User = Depends(get_current_user),
):
    item = db.scalar(
        select(InterviewSession).where(
            InterviewSession.id == session_id,
            InterviewSession.user_id == current.id,
        )
    )
    if item is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="会话不存在"
        )
    return item

def _owned_session(db: Session, session_id: int, user_id: int, *, lock: bool = False):
    query = select(InterviewSession).where(
        InterviewSession.id == session_id,
        InterviewSession.user_id == user_id,
    )
    if lock:
        # MySQL 的一致性读必须从获得行锁后的新事务开始，避免沿用鉴权或生成前的快照。
        db.rollback()
        query = query.with_for_update()
    item = db.scalar(query)
    if item is None:
        raise HTTPException(status_code=404, detail="会话不存在")
    return item


def _pending_round(db: Session, session_id: int):
    return db.scalar(
        select(InterviewRound)
        .where(InterviewRound.session_id == session_id, InterviewRound.answer_text.is_(None))
        .order_by(InterviewRound.seq)
        .limit(1)
    )


def _question_payload(round_: InterviewRound) -> dict:
    evaluation = round_.evaluation or {}
    return {
        "round_id": round_.id,
        "seq": round_.seq,
        "dimension": round_.dimension,
        "question_text": round_.question_text,
        "is_followup": bool(evaluation.get("is_followup", False)),
        "followup_depth": round_.followup_depth,
        "clarifications": evaluation.get("clarifications", []),
        "should_finish": False,
        "finish_reason": "",
    }


def _latest_answered_round(db: Session, session_id: int) -> InterviewRound | None:
    return db.scalar(
        select(InterviewRound)
        .where(InterviewRound.session_id == session_id, InterviewRound.answer_text.isnot(None))
        .order_by(InterviewRound.seq.desc())
        .limit(1)
    )


def _stop_question_issuance(reason: str) -> None:
    raise HTTPException(
        status_code=409,
        detail={"code": "INTERVIEW_LIMIT_REACHED", "message": reason},
    )


def _require_question_slot(db: Session, session: InterviewSession):
    should, reason = evaluate_finish(db, session)
    if should:
        _stop_question_issuance(reason)


# 获取下一个面试问题
@router.post("/{session_id}/next-question")
@measure("session.next_question")
@serialize_session_operation
def next_question(
    session_id: int,
    db: Session = Depends(get_db),
    current: User = Depends(get_current_user),
):
    user_id = current.id
    item = _owned_session(db, session_id, user_id)
    if item.status == "finished":
        raise HTTPException(status_code=409, detail="该场面试已结束，无法继续出题")
    pending = _pending_round(db, session_id)
    if pending is not None:
        return _question_payload(pending)
    _require_question_slot(db, item)

    expected_round_count = item.round_count
    context = {
        "session_id": session_id,
        "user_id": user_id,
        "job_title": item.job_title,
        "jd_text": item.jd_text,
        "resume_text": item.resume_text,
        "analysis": item.analysis,
        "target_coverage": item.target_coverage,
    }
    db.rollback()
    result = build_graph(user_id).invoke(context)

    item = _owned_session(db, session_id, user_id, lock=True)
    if item.status == "finished":
        raise HTTPException(status_code=409, detail="该场面试已结束，无法继续出题")
    pending = _pending_round(db, session_id)
    if pending is not None:
        return _question_payload(pending)
    if item.round_count != expected_round_count or any(
        getattr(item, field) != context[field] for field in ("job_title", "jd_text", "resume_text", "analysis")
    ):
        raise HTTPException(status_code=409, detail="面试进度或资料已更新，请重试出题")
    _require_question_slot(db, item)

    decision = result.get("decision")
    if decision and decision["action"] == "finish":
        latest = _latest_answered_round(db, session_id)
        if latest is None or latest.id != result["latest"]["round_id"]:
            raise HTTPException(status_code=409, detail="面试进度已更新，请重试")
        latest.evaluation = {
            **(latest.evaluation or {}), "agent_plan": result["plan"], "agent_finish": decision,
        }
        db.commit()
        _stop_question_issuance("Agent 建议结束本场面试")

    question = result["question"]
    followup = result.get("followup")
    depth = followup["depth"] if followup else 0
    evaluation = {"reference_points": question["reference_points"]}
    if decision:
        evaluation.update(agent_plan=result["plan"], agent_decision=decision)
    if followup:
        evaluation.update(is_followup=True, followup_depth=depth)
        prev = db.get(InterviewRound, followup["round_id"])
        if prev is not None:
            prev.followup_depth = depth
    round_ = InterviewRound(
        session_id=session_id,
        seq=item.round_count + 1,
        dimension=question["dimension"],
        question_text=question["question_text"],
        followup_depth=depth,
        evaluation=evaluation,
    )
    db.add(round_)
    item.round_count += 1
    db.flush()
    response = _question_payload(round_)
    db.commit()
    return response


@router.post("/{session_id}/next-question/stream")
def stream_next_question(
    session_id: int,
    db: Session = Depends(get_db),
    current: User = Depends(get_current_user),
):
    # 只播发已校验、已提交的公开题干，避免把工具结果或评分参考发给候选人。
    question = next_question(session_id, db, current)
    text = question.pop("question_text")
    db.rollback()

    def line(event: dict) -> str:
        return json.dumps(event, ensure_ascii=False) + "\n"

    async def events():
        yield line({"type": "start", "data": question})
        for start in range(0, len(text), 3):
            yield line({"type": "delta", "text": text[start:start + 3]})
            if start + 3 < len(text):
                await asyncio.sleep(0.035)
        yield line({"type": "done"})

    return StreamingResponse(
        events(),
        media_type="application/x-ndjson",
        headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"},
    )


def _session_round(db: Session, session_id: int, round_id: int) -> InterviewRound:
    round_ = db.scalar(
        select(InterviewRound).where(
            InterviewRound.id == round_id,
            InterviewRound.session_id == session_id,
        )
    )
    if round_ is None:
        raise HTTPException(status_code=404, detail="轮次不存在")
    return round_


def _clarification_state(
    session: InterviewSession, round_: InterviewRound, payload: ClarifyQuestionIn,
) -> tuple[list[dict], dict | None]:
    if session.status == "finished" or round_.answer_text is not None:
        raise HTTPException(status_code=409, detail="该题已结束，无法再澄清")
    history = (round_.evaluation or {}).get("clarifications", [])
    position = payload.after_turn
    if position == len(history):
        return history, None
    if position < len(history) and history[position]["request_text"] == payload.request_text:
        return history, history[position]
    raise HTTPException(status_code=409, detail="澄清记录已更新，请刷新页面后再试")


@router.post("/{session_id}/rounds/{round_id}/clarify")
@measure("session.clarify")
@serialize_session_operation
def clarify_round(
    session_id: int,
    round_id: int,
    payload: ClarifyQuestionIn,
    db: Session = Depends(get_db),
    current: User = Depends(get_current_user),
):
    user_id = current.id
    item = _owned_session(db, session_id, user_id)
    round_ = _session_round(db, session_id, round_id)
    history, existing = _clarification_state(item, round_, payload)
    if existing is not None:
        return existing
    question = round_.question_text
    db.rollback()
    clarification = clarify_question(get_llm(), question, payload.request_text, history)

    item = _owned_session(db, session_id, user_id, lock=True)
    round_ = _session_round(db, session_id, round_id)
    history, existing = _clarification_state(item, round_, payload)
    if existing is not None:
        return existing
    entry = {"request_text": payload.request_text, **clarification.model_dump()}
    round_.evaluation = {**(round_.evaluation or {}), "clarifications": [*history, entry]}
    db.commit()
    return entry


def _answer_payload(db: Session, session: InterviewSession, round_: InterviewRound) -> dict:
    scores = db.execute(
        select(RoundScore.dimension, RoundScore.score)
        .where(RoundScore.round_id == round_.id)
        .order_by(RoundScore.id)
    ).all()
    evaluation = round_.evaluation or {}
    should_finish, finish_reason = evaluate_finish(db, session)
    if session.status == "finished":
        should_finish, finish_reason = True, "该场面试已结束"
    return {
        "round_id": round_.id,
        "seq": round_.seq,
        "scores": [{"dimension": dimension, "score": score} for dimension, score in scores],
        "need_followup": round_.need_followup,
        "comment": evaluation.get("comment", ""),
        "evidence": grounded_evidence(evaluation.get("evidence"), round_.answer_text),
        "should_finish": should_finish,
        "finish_reason": finish_reason,
    }


def _check_answer_submission(db, session, round_, answer_text):
    if round_.answer_text is not None:
        if round_.answer_text != answer_text:
            raise HTTPException(status_code=409, detail="该轮已作答")
        return _answer_payload(db, session, round_)
    if session.status == "finished":
        raise HTTPException(status_code=409, detail="该场面试已结束，无法继续作答")
    return None


# 提交面试答案
@router.post("/{session_id}/rounds/{round_id}/answer")
@measure("session.answer")
@serialize_session_operation
def submit_answer(
    session_id: int,
    round_id: int,
    payload: AnswerIn,
    db: Session = Depends(get_db),
    current: User = Depends(get_current_user),
):
    user_id = current.id
    session = _owned_session(db, session_id, user_id)
    round_ = _session_round(db, session_id, round_id)
    existing = _check_answer_submission(db, session, round_, payload.answer_text)
    if existing is not None:
        return existing

    ref = (round_.evaluation or {}).get("reference_points", [])
    question_text = round_.question_text
    resume = (session.resume_text or "")[:600]
    db.rollback()
    try:
        result = evaluate_answer(
            get_llm(),
            question_text,
            ref,
            payload.answer_text,
            user_memory(user_id, k=3),
            resume,
        )
    except ValueError:
        raise HTTPException(
            status_code=502,
            detail="模型未返回有效评分，请稍后重试",
        )

    session = _owned_session(db, session_id, user_id, lock=True)
    round_ = _session_round(db, session_id, round_id)
    existing = _check_answer_submission(db, session, round_, payload.answer_text)
    if existing is not None:
        return existing
    evidence = grounded_evidence({s.dimension: s.evidence for s in result.scores}, payload.answer_text)
    round_.answer_text = payload.answer_text
    round_.need_followup = result.need_followup
    round_.evaluation = {
        **(round_.evaluation or {}),
        "comment": result.comment,
        "followup_reason": result.followup_reason,
        "evidence": evidence,
    }
    db.add_all(
        [
            RoundScore(round_id=round_.id, dimension=s.dimension, score=s.score)
            for s in result.scores
        ]
    )

    try:
        db.flush()
        response = _answer_payload(db, session, round_)
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="该轮重复评分")
    return response


def _average_scores(db: Session, session_id: int) -> dict[str, int]:
    rows = db.execute(
        select(RoundScore.dimension, func.avg(RoundScore.score))
        .join(InterviewRound, RoundScore.round_id == InterviewRound.id)
        .where(InterviewRound.session_id == session_id)
        .group_by(RoundScore.dimension)
    ).all()
    return {dimension: int(average) for dimension, average in rows}


def _report_payload(item: InterviewSession, report: InterviewReport) -> dict:
    summary = report.summary or {}
    return {
        "report_id": report.id,
        "session_id": item.id,
        "job_title": item.job_title,
        "total_score": report.total_score,
        "dimension_scores": summary.get("dimension_scores", []),
        "strengths": summary.get("strengths", []),
        "weaknesses": summary.get("weaknesses", []),
        "suggestion": report.suggestion,
        "agent_plan": summary.get("agent_plan"),
        "agent_finish": summary.get("agent_finish"),
        "created_at": report.created_at,
    }


def _finished_report(item: InterviewSession) -> dict | None:
    if item.status != "finished":
        return None
    report = item.report
    if report is None:
        raise HTTPException(status_code=409, detail="该场面试已结束")
    return _report_payload(item, report)


# 结束面试会话
@router.post("/{session_id}/finish")
@measure("session.finish")
@serialize_session_operation
def finish_session(
    session_id: int,
    db: Session = Depends(get_db),
    current: User = Depends(get_current_user),
):
    user_id = current.id
    session = _owned_session(db, session_id, user_id)
    existing = _finished_report(session)
    if existing is not None:
        return existing

    avg_scores = _average_scores(db, session_id)
    if not avg_scores:
        raise HTTPException(status_code=400, detail="还没有任何作答，无法生成报告")

    total = round(sum(avg_scores.get(d, 0) for d in DIMENSIONS) / len(DIMENSIONS))
    job_title = session.job_title
    db.rollback()

    try:
        summary = dimension_summary(get_llm(), job_title, avg_scores)
    except ValueError:
        raise HTTPException(
            status_code=502,
            detail="模型未返回有效报告，请稍后重试",
        )

    session = _owned_session(db, session_id, user_id, lock=True)
    existing = _finished_report(session)
    if existing is not None:
        return existing
    if _average_scores(db, session_id) != avg_scores:
        raise HTTPException(status_code=409, detail="作答评分已更新，请重试生成报告")

    latest = _latest_answered_round(db, session_id)
    agent_state = (latest.evaluation or {}) if latest is not None else {}
    report = InterviewReport(
        session_id=session_id,
        total_score=total,
        summary={
            "dimension_scores": [
                {"dimension": d, "avg": avg_scores.get(d, 0)} for d in DIMENSIONS
            ],
            "strengths": summary.strengths,
            "weaknesses": summary.weaknesses,
            "agent_plan": agent_state.get("agent_plan"),
            "agent_finish": agent_state.get("agent_finish"),
        },
        suggestion=summary.suggestion,
    )
    session.status = "finished"
    session.ended_at = datetime.now()

    db.add(report)
    db.flush()
    response = _report_payload(session, report)
    db.commit()
    return response


# ---------- 删除历史记录 ----------

@router.delete("/{session_id}")
def delete_own_session(
    session_id: int,
    db: Session = Depends(get_db),
    current: User = Depends(get_current_user),
):
    """候选人删除自己的面试记录。

    硬删除：轮次、评分、报告、反馈由 ORM 级联清理。
    越权访问同样返回 404 而不是 403，避免暴露他人记录是否存在。
    """
    item = db.scalar(
        select(InterviewSession).where(
            InterviewSession.id == session_id,
            InterviewSession.user_id == current.id,
        )
    )
    if item is None:
        raise HTTPException(status_code=404, detail="会话不存在")

    rounds = db.scalar(
        select(func.count())
        .select_from(InterviewRound)
        .where(InterviewRound.session_id == session_id)
    ) or 0

    db.delete(item)
    db.commit()

    return {"id": session_id, "deleted": True, "rounds": int(rounds)}


# ---------- 简历上传 ----------

UPLOAD_DIR = FilePath("uploads")
ALLOWED_SUFFIX = {".pdf", ".doc", ".docx", ".txt"}
MAX_UPLOAD_BYTES = 10 * 1024 * 1024


@router.post("/{session_id}/resume", response_model=ResumeUploadOut)
@measure("session.upload_resume")
def upload_resume(
    session_id: int,
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    current: User = Depends(get_current_user),
):
    user_id = current.id
    item = _owned_session(db, session_id, user_id)
    if item.status == "finished":
        raise HTTPException(status_code=409, detail="该场面试已结束，无法上传简历")
    previous_text = item.resume_text
    db.rollback()

    # 文件名不可信，只取扩展名做白名单，落盘用 uuid 重命名
    suffix = FilePath(file.filename or "").suffix.lower()
    if suffix not in ALLOWED_SUFFIX:
        raise HTTPException(
            status_code=415,
            detail=f"不支持的文件类型，仅接受 {'/'.join(sorted(ALLOWED_SUFFIX))}",
        )

    data = file.file.read(MAX_UPLOAD_BYTES + 1)
    if len(data) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail="文件超过 10MB 上限")

    UPLOAD_DIR.mkdir(exist_ok=True)
    target = UPLOAD_DIR / f"{uuid.uuid4().hex}{suffix}"
    target.write_bytes(data)

    try:
        with observe("document.extract"):
            text = get_extractor().extract(target)
    except Exception as e:
        raise HTTPException(
            status_code=502,
            detail=f"简历解析失败，请稍后重试（{type(e).__name__}）",
        )
    finally:
        # 简历含个人隐私，解析完立即删除，不保留副本
        target.unlink(missing_ok=True)

    if not text.strip():
        raise HTTPException(status_code=422, detail="未能从文件中提取到文本")

    item = _owned_session(db, session_id, user_id, lock=True)
    if item.status == "finished" or item.resume_text != previous_text:
        raise HTTPException(status_code=409, detail="面试状态或简历已更新，请重试")
    item.resume_text = text
    item.analysis = None
    db.commit()

    return ResumeUploadOut(
        session_id=session_id,
        chars=len(text),
        preview=text[:200],
    )


# ---------- 面试页与报告页所需 ----------


@router.get("/{session_id}/rounds")
def list_rounds(
    session_id: int,
    db: Session = Depends(get_db),
    current: User = Depends(get_current_user),
):
    """列出本场所有轮次，用于刷新页面后恢复进度。"""
    item = db.scalar(
        select(InterviewSession).where(
            InterviewSession.id == session_id,
            InterviewSession.user_id == current.id,
        )
    )
    if item is None:
        raise HTTPException(status_code=404, detail="会话不存在")

    rounds = db.scalars(
        select(InterviewRound)
        .where(InterviewRound.session_id == session_id)
        .order_by(InterviewRound.seq)
    ).all()

    scores = db.execute(
        select(RoundScore.round_id, RoundScore.dimension, RoundScore.score)
        .join(InterviewRound, RoundScore.round_id == InterviewRound.id)
        .where(InterviewRound.session_id == session_id)
    ).all()
    by_round: dict[int, list[dict]] = {}
    for rid, dim, score in scores:
        by_round.setdefault(rid, []).append({"dimension": dim, "score": score})

    return [
        {
            "round_id": r.id,
            "seq": r.seq,
            "dimension": r.dimension,
            "question_text": r.question_text,
            "answer_text": r.answer_text,
            "clarifications": (r.evaluation or {}).get("clarifications", []),
            **(
                {
                    "reference_points": (r.evaluation or {}).get("reference_points", []),
                    "agent_decision": (r.evaluation or {}).get("agent_decision"),
                }
                if item.status == "finished" and r.answer_text is not None
                else {}
            ),
            "comment": (r.evaluation or {}).get("comment", ""),
            "evidence": grounded_evidence((r.evaluation or {}).get("evidence"), r.answer_text),
            "need_followup": r.need_followup,
            "is_followup": bool((r.evaluation or {}).get("is_followup", False)),
            "followup_depth": (r.evaluation or {}).get("followup_depth", 0),
            "scores": by_round.get(r.id, []),
        }
        for r in rounds
    ]


@router.get("/{session_id}/report")
def get_report(
    session_id: int,
    db: Session = Depends(get_db),
    current: User = Depends(get_current_user),
):
    """读取已生成的报告，供报告页刷新后重新加载。"""
    item = db.scalar(
        select(InterviewSession).where(
            InterviewSession.id == session_id,
            InterviewSession.user_id == current.id,
        )
    )
    if item is None:
        raise HTTPException(status_code=404, detail="会话不存在")

    report = db.scalar(
        select(InterviewReport).where(InterviewReport.session_id == session_id)
    )
    if report is None:
        raise HTTPException(status_code=404, detail="该场面试尚未生成报告")

    return _report_payload(item, report)
