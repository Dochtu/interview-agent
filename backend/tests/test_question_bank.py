from contextlib import nullcontext
from datetime import timedelta
from unittest import TestCase
from unittest.mock import patch

from qdrant_client import QdrantClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from app.db.models import BankQuestion, QuestionCatalog
from app.db.session import Base
from app.services import question_bank as bank, vector_store
from app.services.embedding import HashEmbedding
from scripts import import_questions


class TestQuestionBank(TestCase):
    def setUp(self):
        engine = create_engine("sqlite://")
        self.addCleanup(engine.dispose)
        self.sessions = sessionmaker(bind=engine)
        Base.metadata.create_all(engine)
        with self.sessions.begin() as db:
            db.add(QuestionCatalog(id=1, next_admin_id=20000))
        self.enterContext(patch.object(bank, "SessionLocal", self.sessions))
        client = QdrantClient(":memory:")
        self.addCleanup(client.close)
        self.enterContext(patch.object(vector_store, "open_client", side_effect=lambda: nullcontext(client)))
        self.enterContext(patch.object(vector_store, "get_embedder", side_effect=lambda: HashEmbedding(
            vector_store.get_settings().embedding.dim,
        )))

    def test_retry_and_hide_deleted_questions_even_with_stale_index(self):
        question = {"question_text": "如何避免重复提交？", "dimension": "专业能力"}
        with self.sessions() as db:
            added = bank.add_admin_questions(db, [question, question], "导入", deduplicate=True)
            self.assertEqual(len(added), 1)
            question_id = added[0]["id"]
            self.assertEqual(bank.add_admin_questions(db, [question], "导入", deduplicate=True), [])

            with patch.object(vector_store, "upsert_questions", side_effect=TimeoutError):
                self.assertEqual(bank.sync_batch(db), 1)
            self.assertEqual(bank.sync_batch(db), 0)
            self.assertEqual(bank.fetch_question(question_id)["index_status"], "pending")
            self.assertEqual(bank.list_questions_page(db, source="admin")[0]["id"], question_id)

            db.get(BankQuestion, question_id).sync_after = bank.utc_now() - timedelta(seconds=1)
            db.commit()
            self.assertEqual(bank.sync_batch(db), 1)
            self.assertEqual(bank.search_questions(question["question_text"])[0]["id"], question_id)

            row = db.get(BankQuestion, question_id)
            row.deleted = True
            row.sync_after = bank.utc_now()
            db.commit()
            self.assertTrue(vector_store.search_questions(question["question_text"]))
            self.assertEqual(bank.search_questions(question["question_text"]), [])
            self.assertIsNone(bank.fetch_question(question_id))
            self.assertEqual(bank.sync_batch(db), 1)
            self.assertEqual(vector_store.search_questions(question["question_text"]), [])

    def test_migration_preserves_existing_ids_and_is_repeatable(self):
        with self.sessions.begin() as db:
            db.delete(db.get(QuestionCatalog, 1))
        legacy = [
            {"id": 8, "question_text": "外部种子题", "dimension": "专业能力"},
            {"id": 20008, "question_text": "旧管理端题", "dimension": "项目经验", "source": "admin"},
        ]
        with (
            patch.object(import_questions, "engine", self.sessions.kw["bind"]),
            patch.object(import_questions, "SessionLocal", self.sessions),
            patch.object(import_questions, "load_all", return_value=legacy) as load,
        ):
            import_questions.migrate()
            import_questions.migrate()
        load.assert_called_once_with(include_admin=True)
        with self.sessions() as db:
            self.assertEqual(list(db.scalars(select(BankQuestion.id).order_by(BankQuestion.id))), [8, 20008])
            added = bank.add_admin_questions(db, [legacy[1]], "新增")
            self.assertEqual(added[0]["id"], 20009)
