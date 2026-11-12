"""Load seed data into MySQL. Run with --migrate before starting the upgraded API."""

import argparse
import json
from pathlib import Path

from sqlalchemy import update

from app.db.models import BankQuestion, QuestionCatalog
from app.db.session import Base, SessionLocal, engine
from app.services.question_bank import ADMIN_ID_BASE, catalog_for_update, store_question, utc_now

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
LEGACY_ADMIN_FILE = DATA_DIR / "admin_questions.json"


def load_all(data_file: Path | None = None, *, include_admin: bool = False) -> list[dict]:
    files = [data_file] if data_file else sorted(DATA_DIR.glob("*.json"))
    rows = []
    for file in files:
        if file != LEGACY_ADMIN_FILE or include_admin:
            rows.extend(json.loads(file.read_text(encoding="utf-8")))
    ids = [row["id"] for row in rows]
    if len(ids) != len(set(ids)):
        raise ValueError("题库文件中存在重复 ID")
    return rows


def migrate() -> None:
    Base.metadata.create_all(bind=engine, tables=[QuestionCatalog.__table__, BankQuestion.__table__])
    with SessionLocal.begin() as db:
        if db.get(QuestionCatalog, 1) is not None:
            print("题库已迁移，跳过旧文件")
            return
        rows = load_all(include_admin=True)
        for row in rows:
            store_question(db, row)
        next_id = max((row["id"] for row in rows), default=0) + 1
        db.add(QuestionCatalog(id=1, next_admin_id=max(next_id, ADMIN_ID_BASE)))
    print(f"已迁移 {len(rows)} 道题，原题号已保留，索引待同步")


def main() -> None:
    parser = argparse.ArgumentParser()
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--migrate", action="store_true", help="迁移种子题和旧管理端题目")
    mode.add_argument("--reindex", action="store_true", help="重新排队同步全部题目")
    parser.add_argument("--file", type=Path)
    parser.add_argument("--offset", type=int, default=0)
    parser.add_argument("--limit", type=int)
    args = parser.parse_args()

    if args.migrate:
        migrate()
        return

    with SessionLocal() as db:
        catalog_for_update(db)
        if args.reindex:
            db.execute(update(BankQuestion).values(sync_after=utc_now()))
            db.commit()
            print("已将全部题目重新排队")
            return

        end = None if args.limit is None else args.offset + args.limit
        rows = load_all(args.file)[args.offset:end]
        for data in rows:
            if not 0 < data["id"] < ADMIN_ID_BASE or data.get("source") == "admin":
                raise ValueError("种子题只可使用 1–19999 的 ID")
            existing = db.get(BankQuestion, data["id"], with_for_update=True)
            if existing is None:
                store_question(db, data)
            else:
                existing.question_text = data["question_text"]
                existing.dimension = data["dimension"]
                existing.source = data.get("source") or "external"
                existing.details = {
                    key: value for key, value in data.items()
                    if key not in {"id", "question_text", "dimension", "source"}
                }
                existing.sync_after = utc_now()
        db.commit()
    print(f"已保存 {len(rows)} 道种子题，索引待同步")


if __name__ == "__main__":
    main()
