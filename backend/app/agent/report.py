from app.agent.schemas import DIMENSIONS, ReportSummary
from app.services.llm import LLMProvider, call_structured

REPORT_SYSTEM = """你是面试复盘顾问，根据各维度平均分给出复盘结论。

要求：
1. 输出 2 条优势、2 条短板，每条不超过 20 字
2. 给出 1 段针对性提升建议，不超过 80 字
3. 只输出 JSON，不要解释：
{"strengths":["..."],"weaknesses":["..."],"suggestion":"..."}
4. strengths 里只能写正向表述；若某维度确实薄弱，放到 weaknesses，不要用“尚可”“基本”这类词充数
"""


def dimension_summary(
    llm: LLMProvider, job_title: str, avg_scores: dict[str, int]
) -> ReportSummary:
    lines = "\n".join(f"{d}：{avg_scores.get(d, 0)} 分" for d in DIMENSIONS)
    user = f"岗位：{job_title}\n各维度平均分：\n{lines}"
    return call_structured(llm, REPORT_SYSTEM, user, ReportSummary)
