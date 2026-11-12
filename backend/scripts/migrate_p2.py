"""阶段二：创建 feedbacks 表（幂等）。用法: python -m scripts.migrate_p2

只建这一张新表，不触碰既有表结构；重复执行会检查后跳过。
用户/会话/反馈管理接口都依赖它，启动后端前先跑一次。
"""

from sqlalchemy import inspect

from app.db import models  # noqa: F401  确保 Feedback 已注册到 metadata
from app.db.session import Base, engine


def main() -> None:
    if "feedbacks" in set(inspect(engine).get_table_names()):
        print("feedbacks 已存在，跳过")
        return
    Base.metadata.create_all(
        bind=engine, tables=[Base.metadata.tables["feedbacks"]]
    )
    print("已创建 feedbacks 表")


if __name__ == "__main__":
    main()
