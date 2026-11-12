"""Canonical question storage and the durable Qdrant sync queue."""

import logging
from datetime import datetime, timedelta, timezone
from threading import Event

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import BankQuestion, QuestionCatalog
from app.db.session import SessionLocal
from app.services import vector_store

logger = logging.getLogger("uvicorn.error.interview.index")
ADMIN_ID_BASE = 20000


def utc_now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def catalog_for_update(db: Session) -> QuestionCatalog:
    # Start a new transaction so authentication's read snapshot cannot hide a
    # concurrent import that committed before we acquired the catalog lock.
    db.rollback()
    catalog = db.get(QuestionCatalog, 1, with_for_update=True)
    if catalog is None:
        raise RuntimeError("Run python -m scripts.import_questions --migrate first")
    return catalog


def store_question(db: Session, data: dict) -> BankQuestion:
    details = dict(data)
    row = BankQuestion(
        id=details.pop("id"),
        question_text=details.pop("question_text"),
        dimension=details.pop("dimension"),
        source=details.pop("source", None) or "external",
        details=details,
        sync_after=utc_now(),
    )
    db.add(row)
    return row


def question_payload(row: BankQuestion) -> dict:
    return {
        **row.details,
        "id": row.id,
        "question_text": row.question_text,
        "dimension": row.dimension,
        "source": row.source,
        "index_status": "pending" if row.sync_after is not None else "indexed",
    }


def add_admin_questions(db: Session, rows: list[dict], topic: str, *, deduplicate=False) -> list[dict]:
    catalog = catalog_for_update(db)
    existing = set()
    if deduplicate:
        existing = {
            text.strip()
            for text in db.scalars(select(BankQuestion.question_text).where(~BankQuestion.deleted))
        }
    added = []
    for data in rows:
        key = data["question_text"].strip()
        if deduplicate and key in existing:
            continue
        existing.add(key)
        row = store_question(
            db, {**data, "id": catalog.next_admin_id, "topic": topic, "source": "admin"},
        )
        catalog.next_admin_id += 1
        added.append(question_payload(row))
    db.commit()
    return added


def active_questions(dimension: str | None = None, source: str | None = None):
    query = select(BankQuestion).where(~BankQuestion.deleted)
    if dimension:
        query = query.where(BankQuestion.dimension == dimension)
    if source == "admin":
        query = query.where(BankQuestion.source == "admin")
    elif source == "external":
        query = query.where(BankQuestion.source != "admin")
    return query


def list_questions_page(db: Session, dimension=None, source=None, limit=30, offset=0, keyword=None):
    query = active_questions(dimension, source)
    if keyword:
        query = query.where(BankQuestion.question_text.contains(keyword, autoescape=True))
    return [
        question_payload(row)
        for row in db.scalars(query.order_by(BankQuestion.id).limit(limit).offset(offset))
    ]


def search_questions(query, dimension=None, top_k=3, threshold=0.5, source=None):
    try:
        hits = vector_store.search_questions(query, dimension, top_k, threshold, source)
    except Exception as exc:
        logger.warning("question_search_failed error_type=%s", type(exc).__name__)
        return []
    if not hits:
        return []
    with SessionLocal() as db:
        rows = {
            row.id: question_payload(row)
            for row in db.scalars(
                active_questions(dimension, source).where(
                    BankQuestion.id.in_([hit["id"] for hit in hits]),
                    BankQuestion.sync_after.is_(None),
                )
            )
        }
    # Reject deleted or unknown points, including stale points from the legacy index.
    return [
        {**rows[hit["id"]], "score": hit["score"]}
        for hit in hits if hit["id"] in rows
    ]


def list_by_dimension(dimension: str, limit: int = 100) -> list[dict]:
    with SessionLocal() as db:
        return list_questions_page(db, dimension=dimension, limit=limit)


def fetch_question(question_id: int) -> dict | None:
    with SessionLocal() as db:
        row = db.get(BankQuestion, question_id)
        return question_payload(row) if row is not None and not row.deleted else None


def sync_batch(db: Session) -> int:
    """Claim due rows, apply idempotent index changes, and acknowledge them."""
    rows = db.scalars(
        select(BankQuestion)
        .where(BankQuestion.sync_after <= utc_now())
        .order_by(BankQuestion.sync_after, BankQuestion.id)
        .limit(32)
        .with_for_update()
    ).all()
    if not rows:
        return 0
    try:
        removed = [row.id for row in rows if row.deleted]
        pending = [question_payload(row) for row in rows if not row.deleted]
        if removed:
            vector_store.delete_questions(removed)
        if pending:
            vector_store.upsert_questions(pending)
    except Exception as exc:
        logger.warning("question_index_retry count=%d error_type=%s", len(rows), type(exc).__name__)
        retry_at = utc_now() + timedelta(minutes=1)
        for row in rows:
            row.sync_after = retry_at
    else:
        for row in rows:
            row.sync_after = None
    db.commit()
    return len(rows)


def sync_due_questions() -> int:
    with SessionLocal() as db:
        if db.get_bind().dialect.name == "mysql":
            db.connection(execution_options={"isolation_level": "READ COMMITTED"})
        return sync_batch(db)


def run_index_worker(stop: Event) -> None:
    while not stop.is_set():
        try:
            if sync_due_questions():
                continue
        except Exception:
            logger.exception("question_index_worker_failed")
        stop.wait(2)
