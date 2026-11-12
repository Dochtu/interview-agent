"""Run from backend with unittest discover -s tests.

Set INTERVIEW_TEST_MYSQL_URL to enable race tests on a disposable MySQL server.
The suite creates and drops its own uniquely named schema.
"""

import json
import os
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from threading import Event
from types import SimpleNamespace
from unittest import TestCase, skipUnless
from unittest.mock import Mock, patch
from uuid import uuid4

from fastapi import FastAPI
from fastapi.testclient import TestClient
from langchain_core.messages import AIMessage, ToolMessage
from langchain_core.tools import tool
from pydantic import ValidationError
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.agent import graph
from app.agent.clarification import QuestionClarification
from app.agent.planning import PLAN_SYSTEM, InterviewPlan, choose_action
from app.agent.schemas import DIMENSIONS, EvaluationResult
from app.api import sessions
from app.api.deps import get_db
from app.core.security import create_access_token
from app.db.models import InterviewRound, InterviewSession, User
from app.db.session import Base
from app.services.llm import MockProvider


MYSQL_URL = os.getenv("INTERVIEW_TEST_MYSQL_URL")
QUESTION = {
    "dimension": DIMENSIONS[0],
    "question_text": "请解释事务隔离。",
    "reference_points": ["评分标准"],
}
ANSWER = "用行锁避免同时修改记录。"
TARGETS = [
    {"dimension": dimension, "topic": topic}
    for dimension, topic in zip(DIMENSIONS, ("锁与故障恢复", "解释方案取舍", "项目排障经历"), strict=True)
]


class TestInterviewAPI(TestCase):
    @classmethod
    def setUpClass(cls):
        if MYSQL_URL:
            url = make_url(MYSQL_URL)
            schema = f"interview_test_{uuid4().hex}"
            server = create_engine(url.set(database=None), isolation_level="AUTOCOMMIT")
            cls.addClassCleanup(server.dispose)

            def schema_command(command):
                with server.connect() as connection:
                    connection.execute(text(f"{command} DATABASE `{schema}`"))

            schema_command("CREATE")
            cls.addClassCleanup(schema_command, "DROP")
            engine = create_engine(url.set(database=schema))
        else:
            engine = create_engine(
                "sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False}
            )
        cls.addClassCleanup(engine.dispose)
        Base.metadata.create_all(engine)
        cls.db_session = sessionmaker(bind=engine, autoflush=False)

    def setUp(self):
        app = FastAPI()
        app.include_router(sessions.router)

        def database():
            with self.db_session() as db:
                yield db

        app.dependency_overrides[get_db] = database
        with self.db_session() as db:
            owner = User(username=f"user_{uuid4().hex}", password_hash="test")
            db.add(owner)
            db.flush()
            token = create_access_token(str(owner.id), "candidate")
            db.commit()
        self.client = self.enterContext(TestClient(app))
        self.client.headers["Authorization"] = f"Bearer {token}"
        self.start_session()

        class ScoringProvider(MockProvider):
            def _mock_score(self, user):
                return json.dumps({
                    "scores": [
                        {"dimension": DIMENSIONS[0], "score": 75, "evidence": " 用行锁 "},
                        {"dimension": DIMENSIONS[1], "score": 72, "evidence": "原文不存在的证据"},
                        {"dimension": DIMENSIONS[2], "score": 73, "evidence": ""},
                    ],
                })

        self.model = self.enterContext(patch.object(sessions, "get_llm", return_value=ScoringProvider()))
        self.enterContext(patch.object(sessions, "user_memory", return_value=""))
        self.generate = self.enterContext(patch.object(sessions, "build_graph"))
        self.generate.return_value.invoke.return_value = {"question": QUESTION}

    def start_session(self):
        created = self.client.post("/sessions", json={"job_title": "后端"})
        self.assertEqual(created.status_code, 201)
        session_id = created.json()["id"]
        self.path = f"/sessions/{session_id}"
        # 统一应用时钟与数据库时钟，避免 SQLite 的 UTC 默认值影响超时判断。
        with self.db_session() as db:
            db.get(InterviewSession, session_id).started_at = datetime.now()
            db.commit()

    def next_question(self):
        return self.client.post(f"{self.path}/next-question")

    def answer(self, round_id, answer=ANSWER):
        return self.client.post(f"{self.path}/rounds/{round_id}/answer", json={"answer_text": answer})

    def rounds(self):
        return self.client.get(f"{self.path}/rounds").json()

    def test_question_stream_replays_the_same_public_question(self):
        url = f"{self.path}/next-question/stream"
        response = self.client.post(url)
        self.assertEqual(response.status_code, 200)
        self.assertIn("application/x-ndjson", response.headers["content-type"])
        events = [json.loads(line) for line in response.text.splitlines()]
        self.assertEqual(events[0]["type"], "start")
        self.assertEqual(events[-1], {"type": "done"})
        self.assertGreater(len(events[1:-1]), 1)
        question = "".join(event["text"] for event in events[1:-1])
        self.assertEqual(question, QUESTION["question_text"])
        self.assertNotIn("reference_points", response.text)
        self.assertEqual(events[0]["data"]["round_id"], self.next_question().json()["round_id"])
        self.assertEqual(self.client.post(url).text, response.text)
        self.generate.assert_called_once()

    def test_clarification_keeps_question_pending_and_deduplicates_retries(self):
        question = self.next_question().json()
        round_id = question["round_id"]
        url = f"{self.path}/rounds/{round_id}/clarify"
        request = {"request_text": "能再详细讲解一下问题吗？", "after_turn": 0}
        result = QuestionClarification(
            explanation="这道题想了解你怎么理解事务之间的可见性。",
            parts=["先说说你理解的隔离。", "再说它解决的并发问题。"],
        )
        with patch.object(sessions, "clarify_question", return_value=result) as clarify:
            first = self.client.post(url, json=request)
            self.assertEqual(first.status_code, 200)
            self.assertEqual(self.client.post(url, json=request).json(), first.json())
            clarify.assert_called_once()
            self.assertEqual(clarify.call_args.args[1:], (QUESTION["question_text"], request["request_text"], []))
            self.assertEqual(self.client.post(url, json={**request, "request_text": "换个说法"}).status_code, 409)
            second = self.client.post(url, json={**request, "after_turn": 1})
            self.assertEqual(second.status_code, 200)
            self.assertEqual(clarify.call_args.args[3], [first.json()])
        rounds = self.rounds()
        self.assertEqual(len(rounds), 1)
        self.assertEqual(rounds[0]["round_id"], round_id)
        self.assertIsNone(rounds[0]["answer_text"])
        self.assertEqual(rounds[0]["scores"], [])
        self.assertEqual(rounds[0]["clarifications"], [first.json(), second.json()])
        self.assertEqual(self.answer(round_id).status_code, 200)
        self.assertEqual(self.client.post(url, json={**request, "after_turn": 2}).status_code, 409)
        self.assertEqual(self.rounds()[0]["clarifications"], rounds[0]["clarifications"])

    def test_retry_and_visibility_until_finish(self):
        question = self.next_question()
        self.assertEqual(question.status_code, 200)
        self.assertNotIn("reference_points", question.json())
        self.assertEqual(self.next_question().json(), question.json())
        self.generate.assert_called_once()
        self.assertNotIn("reference_points", self.rounds()[0])

        round_id = question.json()["round_id"]
        score = self.answer(round_id)
        self.assertEqual(score.status_code, 200)
        self.assertEqual(score.json()["evidence"], {DIMENSIONS[0]: "用行锁"})
        self.assertEqual(self.answer(round_id).json(), score.json())
        self.model.assert_called_once()
        self.assertEqual(self.answer(round_id, "另一份答案").status_code, 409)
        self.assertNotIn("reference_points", self.rounds()[0])

        # 验证旧记录里已经保存的虚构引文也不会出现在候选人报告。
        with self.db_session() as db:
            row = db.get(InterviewRound, round_id)
            row.evaluation = {**row.evaluation, "evidence": {DIMENSIONS[1]: "旧记录的虚构引文"}}
            db.commit()
        pending = self.next_question().json()
        report = self.client.post(f"{self.path}/finish")
        self.assertEqual(report.status_code, 200)
        self.assertEqual(self.client.post(f"{self.path}/finish").json(), report.json())
        self.assertEqual(self.rounds()[0]["reference_points"], QUESTION["reference_points"])
        self.assertEqual(self.rounds()[0]["evidence"], {})
        self.assertNotIn("reference_points", self.rounds()[1])
        self.assertEqual(self.answer(pending["round_id"]).status_code, 409)

    def test_same_initial_question_branches_on_answer_and_persists_trace(self):
        class ScriptedPlanner:
            def __init__(self):
                self.plan_calls = 0

            def complete(self, system, user):
                if system == PLAN_SYSTEM:
                    self.plan_calls += 1
                    return json.dumps({"targets": TARGETS})
                state = json.loads(user)
                latest = state["latest"]
                if latest is None:
                    choice = {"action": "retrieve", "dimension": DIMENSIONS[0], "focus": "先用题库核验锁策略"}
                elif latest["answer_text"] == "先加锁":
                    choice = {
                        "action": "followup", "dimension": DIMENSIONS[0],
                        "focus": "需确认持锁线程失败后如何恢复", "evidence": "先加锁",
                    }
                elif "finish" in state["allowed_actions"]:
                    choice = {"action": "finish", "focus": "三个考察点均已有回答"}
                else:
                    dimension = DIMENSIONS[len(state["observations"])]
                    choice = {
                        "action": "switch", "dimension": dimension,
                        "focus": "切换到下一个考察点", "evidence": latest["answer_text"],
                    }
                return json.dumps(choice)

        @tool
        def search_question_bank(query: str, dimension: str) -> str:
            """返回本地题库候选。"""
            return QUESTION["question_text"]

        planner = ScriptedPlanner()
        model = Mock()
        def generate(messages):
            prompt = messages[1].content
            if "追问模式" in prompt:
                question = "持锁线程在更新前崩溃时，怎样安全恢复？"
            elif f"本轮考察维度：{DIMENSIONS[1]}" in prompt:
                question = "怎么向产品同事说明事务隔离的取舍？"
            elif f"本轮考察维度：{DIMENSIONS[2]}" in prompt:
                question = "你在项目里怎样定位一次锁竞争问题？"
            else:
                question = QUESTION["question_text"]
            return AIMessage(content=json.dumps({**QUESTION, "question_text": question}))

        model.invoke.side_effect = generate
        model.bind_tools.return_value = model
        self.generate.side_effect = graph.build_graph
        self.enterContext(patch.object(graph, "SessionLocal", self.db_session))
        self.enterContext(patch.object(graph, "recent_rounds", return_value=""))
        self.enterContext(patch.object(graph, "user_memory", return_value=""))
        self.enterContext(patch.object(graph, "get_llm", return_value=planner))
        self.enterContext(patch.object(graph, "get_chat_model", return_value=model))
        _, answer_tool = graph.make_question_tools()
        self.enterContext(patch.object(graph, "make_question_tools", return_value=(search_question_bank, answer_tool)))

        first = self.next_question().json()
        self.assertEqual(self.answer(first["round_id"], "先加锁").status_code, 200)
        followup = self.next_question().json()
        self.assertTrue(followup["is_followup"])
        self.assertIn("怎样安全恢复", followup["question_text"])
        self.assertEqual(self.answer(followup["round_id"], ANSWER).status_code, 200)
        self.assertNotIn("agent_decision", self.rounds()[0])
        weak_report = self.client.post(f"{self.path}/finish").json()
        weak_trace = [row["agent_decision"] for row in self.rounds()]
        self.assertEqual(weak_report["agent_plan"], {"targets": TARGETS})
        self.assertEqual([step["action"] for step in weak_trace], ["retrieve", "followup"])
        self.assertEqual(weak_trace[0]["tools"], [{"name": "search_question_bank", "status": "success"}])
        self.assertEqual(weak_trace[1]["evidence"], "先加锁")
        self.assertEqual(weak_trace[1]["tools"], [])

        self.start_session()
        same_question = self.next_question().json()
        self.assertEqual(same_question["question_text"], first["question_text"])
        self.assertEqual(self.answer(same_question["round_id"], "加锁并设置超时，失败后降级。").status_code, 200)
        for dimension in DIMENSIONS[1:]:
            question = self.next_question().json()
            self.assertFalse(question["is_followup"])
            self.assertEqual(question["dimension"], dimension)
            self.assertEqual(self.answer(question["round_id"], ANSWER).status_code, 200)
        stop = self.next_question()
        self.assertEqual(stop.status_code, 409)
        self.assertEqual(self.next_question().json(), stop.json())
        report = self.client.post(f"{self.path}/finish").json()
        self.assertEqual(report["agent_finish"]["action"], "finish")
        self.assertEqual([row["agent_decision"]["action"] for row in self.rounds()], ["retrieve", "switch", "switch"])
        self.assertEqual(planner.plan_calls, 2)

    def test_hard_round_limit_applies_to_agent_session(self):
        self.generate.return_value.invoke.return_value = {
            "question": QUESTION, "plan": {"targets": TARGETS},
            "decision": {"action": "switch"},
        }
        settings = SimpleNamespace(agent=SimpleNamespace(max_rounds=1, max_duration_minutes=45))
        with patch("app.agent.finish.get_settings", return_value=settings):
            first = self.next_question().json()
            self.assertTrue(self.answer(first["round_id"]).json()["should_finish"])
            blocked = self.next_question()
            self.assertEqual(blocked.status_code, 409)
            self.assertEqual(blocked.json()["detail"]["message"], "已达最大轮次")
        self.generate.assert_called_once()

    @skipUnless(MYSQL_URL, "requires MySQL row locks")
    def test_concurrent_question_requests_create_one_round(self):
        self.run_concurrently(self.next_question, self.generate.return_value.invoke)
        self.assertEqual(len(self.rounds()), 1)

    def run_concurrently(self, method, model):
        started, release = Event(), Event()
        original = model.side_effect or (lambda *args: model.return_value)

        def wait_then_call(*args):
            started.set()
            if not release.wait(10):
                raise TimeoutError("concurrent request was not started")
            return original(*args)

        model.side_effect = wait_then_call
        with ThreadPoolExecutor(max_workers=2) as executor:
            first = executor.submit(method)
            try:
                self.assertTrue(started.wait(10))
                second = executor.submit(method)
            finally:
                release.set()
            responses = [first.result(), second.result()]
        self.assertEqual([response.status_code for response in responses], [200, 200])
        self.assertEqual(responses[0].json(), responses[1].json())
        model.assert_called_once()

    @skipUnless(MYSQL_URL, "requires MySQL row locks")
    def test_question_generation_cannot_write_after_finish(self):
        round_id = self.next_question().json()["round_id"]
        self.assertEqual(self.answer(round_id).status_code, 200)
        started, release = Event(), Event()

        def generate(_):
            started.set()
            if not release.wait(10):
                raise TimeoutError("finish did not complete")
            return {"question": QUESTION}

        self.generate.return_value.invoke.side_effect = generate
        with ThreadPoolExecutor(max_workers=1) as executor:
            response = executor.submit(self.next_question)
            try:
                self.assertTrue(started.wait(10))
                self.assertEqual(self.client.post(f"{self.path}/finish").status_code, 200)
            finally:
                release.set()
            self.assertEqual(response.result().status_code, 409)
        self.assertEqual(len(self.rounds()), 1)

    @skipUnless(MYSQL_URL, "requires MySQL row locks")
    def test_concurrent_answers_and_finishes_reuse_committed_results(self):
        round_id = self.next_question().json()["round_id"]

        with patch.object(sessions, "evaluate_answer", side_effect=sessions.evaluate_answer) as score:
            self.run_concurrently(lambda: self.answer(round_id), score)
        self.assertEqual(len(self.rounds()[0]["scores"]), len(DIMENSIONS))
        with patch.object(sessions, "dimension_summary", side_effect=sessions.dimension_summary) as report:
            self.run_concurrently(lambda: self.client.post(f"{self.path}/finish"), report)


class TestAgentGuardrails(TestCase):
    def test_followup_uses_unbound_model_and_routes_away_from_tools(self):
        call = {"name": "search_question_bank", "args": {}, "id": "search"}
        plain_model = Mock()
        tool_model = Mock()
        plain_model.bind_tools.return_value = tool_model
        plain_model.invoke.side_effect = [
            AIMessage(content="", tool_calls=[call]),
            AIMessage(content=json.dumps(QUESTION)),
        ]
        followup = {
            "dimension": DIMENSIONS[0],
            "depth": 1,
            "question_text": QUESTION["question_text"],
            "answer_text": ANSWER,
            "reason": "补充细节",
        }
        decision = {
            "action": "followup", "topic": TARGETS[0]["topic"], "dimension": DIMENSIONS[0],
        }
        with patch.object(graph, "get_chat_model", return_value=plain_model):
            with patch.object(graph, "load_context", return_value={}):
                with patch.object(graph, "ToolNode") as tool_node:
                    tool_node.return_value = Mock(side_effect=AssertionError("追问进入了工具节点"))
                    with patch.object(graph, "decide_next", return_value={
                        "decision": decision, "followup": followup, "dimension": DIMENSIONS[0],
                    }):
                        result = graph.build_graph(user_id=1).invoke({"job_title": "后端"})
        self.assertEqual(result["question"]["question_text"], QUESTION["question_text"])
        self.assertEqual(plain_model.invoke.call_count, 2)
        tool_model.invoke.assert_not_called()
        tool_node.return_value.assert_not_called()

    def test_parallel_tools_respect_remaining_budget(self):
        used = ToolMessage(content="used", tool_call_id="used")
        calls = [
            {"name": "search_question_bank", "args": {}, "id": str(index)}
            for index in range(2)
        ]
        settings = SimpleNamespace(agent=SimpleNamespace(max_tool_rounds=2))
        with patch.object(graph, "get_settings", return_value=settings):
            for batch, expected in ((calls[:1], "tools"), (calls, "finalize")):
                reply = AIMessage(content="", tool_calls=batch)
                state = {"messages": [used, reply], "decision": {"action": "retrieve"}}
                self.assertEqual(graph.route_after_agent(state), expected)

    def test_invalid_finish_falls_back_and_fabricated_quote_is_removed(self):
        provider = Mock()
        plan = InterviewPlan.model_validate({"targets": TARGETS})
        allowed = {"switch": DIMENSIONS[1:]}
        latest = {"seq": 1, "dimension": DIMENSIONS[0], "answer_text": ANSWER}
        provider.complete.return_value = '{"action":"finish","focus":"已经足够"}'
        result = choose_action(provider, plan, [latest], latest, {}, allowed)
        self.assertEqual((result["action"], result["mode"]), ("switch", "fallback"))
        provider.complete.return_value = json.dumps({
            "action": "switch", "dimension": DIMENSIONS[1], "focus": "转到下一个考点",
            "evidence": "不存在于答案中的原句",
        })
        result = choose_action(provider, plan, [latest], latest, {}, allowed)
        self.assertEqual((result["mode"], result["evidence"]), ("model", ""))

    def test_decision_preserves_remaining_coverage_and_followup_depth(self):
        provider = Mock()
        provider.complete.return_value = json.dumps({
            "action": "followup", "dimension": DIMENSIONS[0], "focus": "继续核对细节",
        })
        last = {
            "seq": 1, "round_id": 1, "dimension": DIMENSIONS[0],
            "answer_text": ANSWER, "need_followup": True, "followup_depth": 0,
        }
        state = {
            "job_title": "后端", "plan": {"targets": TARGETS}, "latest": last,
            "observations": [{"dimension": DIMENSIONS[0]}],
        }
        with patch.object(graph, "get_llm", return_value=provider):
            for rounds, depth in ((3, 2), (8, 0)):
                settings = SimpleNamespace(agent=SimpleNamespace(
                    max_rounds=rounds, max_followup_depth=depth, max_tool_rounds=0,
                ))
                with patch.object(graph, "get_settings", return_value=settings):
                    result = graph.decide_next(state)
                self.assertIsNone(result["followup"])
                self.assertEqual(result["decision"]["action"], "switch")
                self.assertEqual(result["decision"]["dimension"], DIMENSIONS[1])

    def test_incomplete_and_duplicate_scores_are_rejected(self):
        scores = [{"dimension": dimension, "score": 75} for dimension in DIMENSIONS]
        for invalid in (scores[:1], [scores[0], scores[0], scores[2]]):
            with self.assertRaises(ValidationError):
                EvaluationResult.model_validate({"scores": invalid})
