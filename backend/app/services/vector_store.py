"""Qdrant 封装：题目集合的建立、写入、检索。"""
import threading
from contextlib import contextmanager

from qdrant_client import QdrantClient
from qdrant_client.models import (
    Distance,
    FieldCondition,
    Filter,
    MatchValue,
    PointStruct,
    VectorParams,
)

from app.config import get_settings
from app.services.embedding import get_embedder

# 获取 Qdrant 客户端
def get_client() -> QdrantClient:
    cfg = get_settings().qdrant
    if cfg.mode == "local":
        return QdrantClient(path=cfg.path)
    return QdrantClient(host=cfg.host, port=cfg.port, timeout=10)


# 本地模式是文件锁独占，多线程并发打开会互相踢掉，必须串行化
_LOCAL_LOCK = threading.RLock()


@contextmanager
def open_client():
    """按模式打开客户端；本地模式加锁串行，服务端模式并发安全。"""
    cfg = get_settings().qdrant
    if cfg.mode == "local":
        with _LOCAL_LOCK:
            client = get_client()
            try:
                yield client
            finally:
                client.close()
    else:
        client = get_client()
        try:
            yield client
        finally:
            client.close()

# 数据库的自动化创建
def ensure_collection(client: QdrantClient) -> None:
    cfg = get_settings().qdrant
    dim = get_settings().embedding.dim
    names = {c.name for c in client.get_collections().collections}
    if cfg.collection in names:
        return
    client.create_collection(
        collection_name=cfg.collection,
        vectors_config=VectorParams(size=dim, distance=Distance.COSINE),
    )

# 写入或更新题目
def upsert_questions(rows: list[dict]) -> int:
    cfg = get_settings().qdrant
    vectors = get_embedder().embed([r["question_text"] for r in rows])
    points = [
        PointStruct(id=r["id"], vector=v, payload={
            "id": r["id"], "dimension": r["dimension"], "source": r["source"],
        })
        for r, v in zip(rows, vectors, strict=True)
    ]
    with open_client() as client:
        ensure_collection(client)
        client.upsert(collection_name=cfg.collection, points=points, wait=True)
    return len(points)

# 检索题目
def search_questions(
    query: str,
    dimension: str | None = None,
    top_k: int = 3,
    threshold: float = 0.5,
    source: str | None = None,
) -> list[dict]:
    cfg = get_settings().qdrant
    vector = get_embedder().embed([query])[0]
    with open_client() as client:
        ensure_collection(client)

        must = []
        must_not = []
        if dimension:
            must.append(
                FieldCondition(key="dimension", match=MatchValue(value=dimension))
            )
        if source == "admin":
            must.append(FieldCondition(key="source", match=MatchValue(value="admin")))
        elif source == "external":
            must_not.append(
                FieldCondition(key="source", match=MatchValue(value="admin"))
            )
        qfilter = None
        if must or must_not:
            qfilter = Filter(must=must or None, must_not=must_not or None)

        hits = client.query_points(
            collection_name=cfg.collection,
            query=vector,
            limit=top_k,
            query_filter=qfilter,
            score_threshold=threshold,
        ).points

        return [{"score": round(h.score, 4), "id": h.id} for h in hits]


def delete_questions(ids: list[int]) -> None:
    cfg = get_settings().qdrant
    with open_client() as client:
        ensure_collection(client)
        client.delete(collection_name=cfg.collection, points_selector=ids, wait=True)
