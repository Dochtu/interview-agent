import random

from app.agent.schemas import DIMENSIONS, GeneratedQuestion
from app.config import get_settings
from app.services.llm import LLMProvider, call_structured
from app.services.question_bank import list_by_dimension, search_questions

QUESTION_SYSTEM = """你是资深技术面试官，正在为候选人出下一道面试题。

三个维度的考察角度不同，出题时不要混淆：
- 专业能力：技术原理、实现机制、底层细节、方案取舍
- 表达逻辑：能否结构化地讲清一件事，是否先结论后展开、层次分明
- 项目经验：真实项目背景、个人职责边界、量化成果、踩过的坑

要求：
1. 只考察给定的维度，一题只问一个具体知识点，题干不超过 60 字
2. 不要在一道题里罗列多个子问题；需要深入时由后续追问展开
3. reference_points 只列 2-4 条核心要点，不要穷举
4. 只输出 JSON，不要任何解释文字，字段必须完整：
{"question_text": "题干", "dimension": "维度名", "difficulty": "easy|medium|hard", "reference_points": ["要点1", "要点2"], "source": "llm"}
"""
# 面试提问的策略：先覆盖未覆盖的维度，再针对薄弱维度深入考察。

def pick_dimension(covered: set[str], avg_scores: dict[str, int]) -> str:
    """优先选未覆盖的维度；都覆盖了，选平均分最低的。"""
    for d in DIMENSIONS:
        if d not in covered:
            return d
    return min(DIMENSIONS, key=lambda d: avg_scores.get(d, 100))

# 根据之前的状态，决定下一个要考察的维度。
def generate_question(
    llm: LLMProvider,
    job_title: str,
    jd_text: str | None,
    covered: set[str],
    avg_scores: dict[str, int],
    asked: list[str] | None = None,
    memory: str = "",
) -> GeneratedQuestion:
    dimension = pick_dimension(covered, avg_scores)
    history = ""
    if asked:
        history = "已问过的题目（新题不要与它们主题重复）：\n" + "\n".join(
            f"- {q}" for q in asked
        ) + "\n"

    user = (
        f"岗位：{job_title}\n"
        f"JD：{jd_text or '未提供'}\n"
        f"已考察维度：{sorted(covered) or '无'}\n"
        f"{history}"
        f"{memory + chr(10) if memory else ''}"
        f"本轮考察维度：{dimension}"
    )

    q = call_structured(llm, QUESTION_SYSTEM, user, GeneratedQuestion)
    if q.dimension != dimension:
        q = q.model_copy(update={"dimension": dimension})
    return q


def extract_points(answer: str, limit: int = 3) -> list[str]:
    """从题库答案里抽 2-4 条要点，作为评分参考。"""
    bullets: list[str] = []
    for raw in answer.splitlines():
        s = raw.strip()
        if s.startswith(("- ", "* ", "• ")):
            t = s[2:].strip()
            if t:
                bullets.append(t[:80])
        if len(bullets) >= limit:
            break

    if bullets:
        return bullets

    # 没有列表项时，退回按句号切第一段
    parts = answer.replace("\n", " ").split("。")
    return [p.strip()[:80] for p in parts[:2] if p.strip()]


def fallback_candidates(
    dimension: str,
    asked: list[str] | None = None,
    k: int = 3,
) -> list[dict]:
    """语义检索未命中时，从 MySQL 按维度取候选，包含待建索引的题。"""
    asked = asked or []
    pool = [
        r for r in list_by_dimension(dimension, limit=5000)
        if r["question_text"] not in asked
    ]
    random.shuffle(pool)
    return pool[:k]


def retrieve_from_bank(
    job_title: str,
    jd_text: str | None,
    dimension: str,
    asked: list[str] | None = None,
    top_k: int | None = None,
    threshold: float | None = None,
) -> dict | None:
    """从题库检索一道本轮可用、且没问过的题。"""
    cfg = get_settings().qdrant
    asked = asked or []

    # 1) 语义优先：用岗位与 JD 描述去找相关题（有薄弱点时可用薄弱点描述替换）
    query = f"{job_title}。{(jd_text or '')[:150]}"
    for hit in search_questions(
        query,
        dimension=dimension,
        top_k=top_k or cfg.top_k,
        threshold=cfg.threshold if threshold is None else threshold,
    ):
        if hit["question_text"] not in asked:
            return hit

    # 2) 兜底：该维度下的候选里挑一条没问过的，保证题库有题就一定命中
    fallback = fallback_candidates(dimension, asked, k=1)
    return fallback[0] if fallback else None


def build_question(
    llm: LLMProvider,
    job_title: str,
    jd_text: str | None,
    covered: set[str],
    avg_scores: dict[str, int],
    asked: list[str] | None = None,
) -> GeneratedQuestion:
    """先查题库，命中则直接用；未命中再交给模型现场生成。"""
    dimension = pick_dimension(covered, avg_scores)

    hit = retrieve_from_bank(job_title, jd_text, dimension, asked)
    if hit is not None:
        return GeneratedQuestion(
            question_text=hit["question_text"],
            dimension=dimension,
            difficulty=hit.get("difficulty", "medium"),
            reference_points=extract_points(hit.get("answer_text", "")),
            source="bank",
        )

    return generate_question(llm, job_title, jd_text, covered, avg_scores, asked)
