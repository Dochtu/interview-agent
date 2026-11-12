import json,re
from functools import lru_cache
from typing import Protocol, TypeVar

from pydantic import BaseModel, ValidationError
from langchain_core.messages import HumanMessage, SystemMessage
from langchain_openai import ChatOpenAI

from app.config import get_settings
from app.services.operation_metrics import invoke_chat

T = TypeVar("T", bound=BaseModel)

# 面向接口编程，使用 Protocol 定义 LLMProvider 协议
class LLMProvider(Protocol):
    def complete(self, system: str, user: str) -> str:
        """返回模型原始文本。"""
        ...

# 用Mock数据模拟 LLMProvider回答，降低调试成本
class MockProvider:
    """固定返回，用于没有真实模型时验证流程。"""

    def complete(self, system: str, user: str) -> str:
        if "评分" in system:
            return self._mock_score(user)
        if "复盘" in system:
            return self._mock_report(user)
        return self._mock_question(user)

    def _mock_question(self, user: str) -> str:
        m = re.search(r"本轮考察维度：(\S+)", user)
        dimension = m.group(1) if m else "专业能力"
        return json.dumps(
            {
                "question_text": f"[mock] 请谈谈你在{dimension}方面的具体实践。",
                "dimension": dimension,
                "difficulty": "medium",
                "reference_points": ["要点A", "要点B"],
                "source": "llm",
            },
            ensure_ascii=False,
        )

    def _mock_score(self, user: str) -> str:
        answer = user.split("候选人回答：", 1)[-1]
        base = min(95, 30 + len(answer) * 2)
        return json.dumps(
            {
                "scores": [
                    {"dimension": "专业能力", "score": base, "evidence": answer[:15]},
                    {"dimension": "表达逻辑", "score": max(20, base - 5), "evidence": answer[:15]},
                    {"dimension": "项目经验", "score": max(20, base - 15), "evidence": answer[:15]},
                ],
                "need_followup": base < 60,
                "followup_reason": "回答过短" if base < 60 else "",
                "comment": "[mock] 总体评价",
            },
            ensure_ascii=False,
        )

    def _mock_report(self, user: str) -> str:
        return json.dumps(
            {
                "strengths": ["[mock] 技术概念表述准确", "[mock] 回答结构清晰"],
                "weaknesses": ["[mock] 项目细节缺乏量化数据", "[mock] 深度追问准备不足"],
                "suggestion": "[mock] 建议复盘项目中的性能优化案例，准备具体指标与取舍理由。",
            },
            ensure_ascii=False,
        )

class OpenAIChatProvider:
    """真实模型适配器。"""
    def __init__(self) -> None:
        cfg = get_settings().llm
        self._model = ChatOpenAI(
            api_key=cfg.api_key.get_secret_value(),
            base_url=cfg.base_url,
            model=cfg.model,
            temperature=cfg.temperature,
            timeout=cfg.timeout,
            max_retries=2,
            model_kwargs={"response_format": {"type": "json_object"}},
        )

    def complete(self, system: str, user: str) -> str:
        message = invoke_chat(
            self._model,
            [SystemMessage(content=system), HumanMessage(content=user)]
        )
        return message.content

@lru_cache
def get_llm() -> LLMProvider:
    cfg = get_settings().llm
    if cfg.provider == "mock":
        return MockProvider()
    return OpenAIChatProvider()


# 将大模型的回答进行处理，去掉代码块和 JSON 标记
def _strip_fence(text: str) -> str:
    t = text.strip()
    if t.startswith("```"):
        t = t.split("```", 2)[1]
        if t.lstrip().lower().startswith("json"):
            t = t.lstrip()[4:]
    return t.strip()


# 调用结构化接口，返回结构化数据
def call_structured(
    llm: LLMProvider,
    system: str,
    user: str,
    schema: type[T],
    retries: int = 2,
) -> T:
    last_error = ""

    for attempt in range(retries + 1):
        prompt = user
        if attempt > 0:
            prompt = (
                f"{user}\n\n"
                f"你上一次的输出不符合要求，错误如下：\n{last_error}\n"
                f"请严格按要求重新输出，只输出 JSON，不要任何解释。"
            )

        raw = llm.complete(system, prompt)
        try:
            return schema.model_validate_json(_strip_fence(raw))
        except ValidationError as e:
            last_error = str(e)[:300]
            print(f"[structured] 第 {attempt + 1} 次校验失败：{last_error}")

    raise ValueError(
        f"模型连续 {retries + 1} 次输出不符合 {schema.__name__}，最后错误：{last_error}"
    )






def get_chat_model() -> ChatOpenAI:
    """返回可 bind_tools 的原始 Chat 模型。

    注意这里不设 response_format=json_object：
    该模式要求 content 必须是 JSON 对象，会与 tool_calls 冲突，
    导致模型无法发起工具调用。最终 JSON 由 prompt 约束 + 解析兜底。
    """
    cfg = get_settings().llm
    return ChatOpenAI(
        api_key=cfg.api_key.get_secret_value(),
        base_url=cfg.base_url,
        model=cfg.model,
        temperature=cfg.temperature,
        timeout=cfg.timeout,
        max_retries=2,
    )
