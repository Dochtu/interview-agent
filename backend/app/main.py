import asyncio
from contextlib import asynccontextmanager
from threading import Event, Thread

from fastapi import FastAPI
from sqlalchemy import text

from app.config import get_settings
from app.db.session import SessionLocal, engine
from app.api import auth, sessions
from app.api import admin, admin_users, admin_sessions, admin_feedback, feedback
from app.db.models import QuestionCatalog
from app.services.question_bank import run_index_worker
# 定义应用的生命周期管理器
@asynccontextmanager
async def lifespan(app: FastAPI):
    # 连接数据库，服务器启动时执行，数据库连接不上服务就启动不了
    with engine.connect() as conn:
        conn.execute(text("SELECT 1"))

    with SessionLocal() as db:
        try:
            migrated = db.get(QuestionCatalog, 1) is not None
        except Exception as exc:
            raise RuntimeError("Run python -m scripts.import_questions --migrate first") from exc
        if not migrated:
            raise RuntimeError("Run python -m scripts.import_questions --migrate first")

    stop = Event()
    worker = Thread(target=run_index_worker, args=(stop,), name="question-index")
    worker.start()
    try:
        yield
    finally:
        stop.set()
        await asyncio.to_thread(worker.join)
        engine.dispose()

settings = get_settings()

# 定义FastAPI应用实例
app = FastAPI(
    title=settings.app_name,
    debug=settings.debug,
    lifespan=lifespan,
)

app.include_router(auth.router, prefix=settings.api_prefix)
app.include_router(sessions.router, prefix=settings.api_prefix)
app.include_router(feedback.router, prefix=settings.api_prefix)

app.include_router(admin.router, prefix=settings.admin_prefix)
app.include_router(admin_users.router, prefix=settings.admin_prefix)
app.include_router(admin_sessions.router, prefix=settings.admin_prefix)
# /feedback/stats 必须早于 /feedback/{id} 匹配，注册顺序在本模块内部已保证
app.include_router(admin_feedback.router, prefix=settings.admin_prefix)


# 前端连接状态探测：免认证、不查库，只回答"服务在不在"。
# 直接挂在 app 上而不是业务 router，避免被前缀或权限依赖影响；
# lifespan 在启动时已经验过数据库，能返回 ok 就说明整条链路可用。
@app.get(f"{settings.api_prefix}/health", tags=["系统"])
def health():
    return {"status": "ok", "service": settings.app_name}
