from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from app.config import get_settings

settings = get_settings()

# 创建数据库引擎
engine = create_engine(
    settings.database.url,
    pool_size=settings.database.pool_size,
    max_overflow=settings.database.max_overflow,
    pool_pre_ping=True,
    # 选择是否在控制台输出SQL语句
    echo=settings.database.echo,
)

# 创建数据库会话
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)

# 创建数据库模型的基类
class Base(DeclarativeBase):
    pass
