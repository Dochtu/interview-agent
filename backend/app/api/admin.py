import time
from pathlib import Path

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from fastapi.responses import Response
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import get_current_admin, get_db
from app.db.models import (
    BankQuestion,
    InterviewReport,
    InterviewRound,
    InterviewSession,
    RoundScore,
    User,
)
from app.schemas.admin import (
    QuestionCreateIn,
    QuestionDeleteOut,
    QuestionImportOut,
    QuestionOut,
)
from app.services.question_import import (
    CSV_TEMPLATE,
    JSON_TEMPLATE,
    MAX_FILE_BYTES,
    parse_questions,
)
from app.services.question_bank import (
    add_admin_questions,
    catalog_for_update,
    list_questions_page,
    search_questions,
    utc_now,
)

router = APIRouter(tags=["管理端"])


@router.get("/stats/overview")
def stats_overview(
    db: Session = Depends(get_db),
    _: User = Depends(get_current_admin),
):
    """总览。候选人给两个口径，平均分带样本量。"""
    registered = db.scalar(
        select(func.count()).select_from(User).where(User.role == "candidate")
    ) or 0
    active = db.scalar(
        select(func.count(func.distinct(InterviewSession.user_id)))
    ) or 0
    sessions = db.scalar(select(func.count()).select_from(InterviewSession)) or 0
    finished = db.scalar(
        select(func.count())
        .select_from(InterviewSession)
        .where(InterviewSession.status == "finished")
    ) or 0
    reported = db.scalar(select(func.count()).select_from(InterviewReport)) or 0
    avg_total = db.scalar(
        select(func.round(func.avg(InterviewReport.total_score), 1))
    )

    return {
        "registered_candidates": int(registered),
        "active_candidates": int(active),
        "sessions": int(sessions),
        "finished": int(finished),
        "finish_rate": round(finished / sessions * 100, 1) if sessions else 0.0,
        "reported_sessions": int(reported),
        "avg_total_score": float(avg_total) if avg_total is not None else None,
        "avg_total_samples": int(reported),
    }


@router.get("/stats/dimensions")
def stats_dimensions(
    db: Session = Depends(get_db),
    _: User = Depends(get_current_admin),
):
    """各维度平均分分布，按分数升序（第一个就是最弱项）。"""
    rows = db.execute(
        select(
            RoundScore.dimension,
            func.round(func.avg(RoundScore.score), 1),
            func.count(RoundScore.id),
        ).group_by(RoundScore.dimension)
    ).all()

    data = [
        {"dimension": d, "avg_score": float(a), "samples": int(n)}
        for d, a, n in rows
    ]
    data.sort(key=lambda x: x["avg_score"])
    return {
        "dimensions": data,
        "weakest": data[0]["dimension"] if data else None,
    }


@router.get("/stats/weak-questions")
def stats_weak_questions(
    limit: int = Query(5, ge=1, le=20),
    min_samples: int = Query(1, ge=1, le=50),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_admin),
):
    """最容易失分的题目排行。

    min_samples 用来过滤只出现过一次的题——单次得分偶然性太大，
    样本量 1 的题排在榜首没有参考价值。
    """
    rows = db.execute(
        select(
            InterviewRound.question_text,
            InterviewRound.dimension,
            func.round(func.avg(RoundScore.score), 1),
            func.count(RoundScore.id),
        )
        .join(
            RoundScore,
            (RoundScore.round_id == InterviewRound.id)
            & (RoundScore.dimension == InterviewRound.dimension),
        )
        .group_by(InterviewRound.question_text, InterviewRound.dimension)
        .having(func.count(RoundScore.id) >= min_samples)
        .order_by(func.avg(RoundScore.score).asc())
        .limit(limit)
    ).all()

    return [
        {
            "question_text": q[:60],
            "dimension": d,
            "avg_score": float(a),
            "samples": int(n),
        }
        for q, d, a, n in rows
    ]


# 用户管理见 app/api/admin_users.py，会话回放见 app/api/admin_sessions.py。
# 拆出去的原因：这两个模块各自有写入与时间线组装逻辑，混在题库路由里会难维护。

@router.get("/questions", response_model=list[QuestionOut])
def list_questions(
    dimension: str | None = None,
    keyword: str | None = None,
    source: str | None = Query(None, pattern="^(admin|external)$"),
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_admin),
):
    if keyword:
        db.rollback()
        hits = search_questions(
            keyword, dimension=dimension, top_k=offset + limit, threshold=0.0, source=source,
        )
        if hits:
            return hits[offset : offset + limit]
    return list_questions_page(db, dimension, source, limit, offset, keyword)


@router.get("/questions/template")
def question_template(
    fmt: str = Query("json", pattern="^(json|csv)$"),
    _: User = Depends(get_current_admin),
):
    """下载导入模板，让前后端共用同一份格式说明，避免两边各写一份。"""
    if fmt == "csv":
        # BOM 让 Excel 双击打开不乱码
        return Response(
            content="\ufeff" + CSV_TEMPLATE,
            media_type="text/csv; charset=utf-8",
            headers={"Content-Disposition": 'attachment; filename="questions-template.csv"'},
        )
    return Response(
        content=JSON_TEMPLATE,
        media_type="application/json; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="questions-template.json"'},
    )


@router.post("/questions/import", response_model=QuestionImportOut, status_code=201)
def import_questions_api(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_admin),
):
    """导入题目并在同一事务中登记待建索引的记录。"""
    t0 = time.time()
    filename = Path(file.filename or "upload").name
    raw = file.file.read(MAX_FILE_BYTES + 1)

    try:
        parsed = parse_questions(filename, raw)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e

    invalid = parsed.total - len(parsed.rows)
    if not parsed.rows:
        raise HTTPException(
            status_code=400,
            detail="没有可导入的题目：" + "；".join(parsed.rejected[:3]),
        )

    added = add_admin_questions(db, parsed.rows, f"导入:{filename}", deduplicate=True)
    return QuestionImportOut(
        filename=filename,
        parsed=parsed.total,
        imported=len(added),
        skipped_duplicate=len(parsed.rows) - len(added),
        skipped_invalid=invalid,
        rejected=parsed.rejected,
        warnings=parsed.warnings,
        elapsed_ms=int((time.time() - t0) * 1000),
    )


@router.post("/questions", response_model=QuestionOut, status_code=201)
def create_question(
    payload: QuestionCreateIn,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_admin),
):
    return add_admin_questions(db, [payload.model_dump()], "管理员新增")[0]


@router.delete("/questions/{question_id}", response_model=QuestionDeleteOut)
def delete_question_api(
    question_id: int,
    force: bool = Query(False),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_admin),
):
    """删除题目。被历史会话引用时，需显式 force=true。"""
    catalog_for_update(db)
    target = db.get(BankQuestion, question_id, with_for_update=True)
    if target is None or target.deleted or target.source != "admin":
        raise HTTPException(status_code=404, detail="题目不存在或不在可管理范围")

    referenced = db.scalar(
        select(func.count())
        .select_from(InterviewRound)
        .where(InterviewRound.question_text == target.question_text)
    ) or 0

    if referenced and not force:
        raise HTTPException(
            status_code=409,
            detail=f"该题已被 {referenced} 轮面试引用，确认删除请加 force=true",
        )

    target.deleted = True
    target.sync_after = utc_now()
    db.commit()
    return QuestionDeleteOut(id=question_id, deleted=True, referenced_by=int(referenced))
