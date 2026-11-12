import hashlib
from typing import Protocol

import numpy as np

from app.config import get_settings

class EmbeddingProvider(Protocol):
    dim: int

    def embed(self, texts: list[str]) -> list[list[float]]:
        ...

# Mock数据，用来测试
class HashEmbedding:
    """确定性伪向量：同一文本永远得到同一向量。"""

    def __init__(self, dim: int) -> None:
        self.dim = dim

    def _one(self, text: str) -> list[float]:
        seed = int(hashlib.sha256(text.encode("utf-8")).hexdigest()[:16], 16)
        vec = np.random.default_rng(seed).standard_normal(self.dim)
        return (vec / np.linalg.norm(vec)).tolist()

    def embed(self, texts: list[str]) -> list[list[float]]:
        return [self._one(t) for t in texts]


class OpenAIEmbedding:
    """OpenAI 兼容的 embedding 接口。"""

    def __init__(self) -> None:
        from openai import OpenAI

        cfg = get_settings().embedding
        if not cfg.api_key.get_secret_value():
            raise ValueError(
                "EMBEDDING__PROVIDER 不是 hash，但 EMBEDDING__API_KEY 未配置"
            )
        self.dim = cfg.dim
        self._model = cfg.model
        self._client = OpenAI(
            api_key=cfg.api_key.get_secret_value(),
            base_url=cfg.base_url,
            timeout=30,
            max_retries=0,
        )

    def embed(self, texts: list[str]) -> list[list[float]]:
        resp = self._client.embeddings.create(model=self._model, input=texts)
        return [d.embedding for d in resp.data]

# 初始化 embedding 提供者
def get_embedder() -> EmbeddingProvider:
    cfg = get_settings().embedding
    if cfg.provider == "hash":
        return HashEmbedding(cfg.dim)
    return OpenAIEmbedding()
