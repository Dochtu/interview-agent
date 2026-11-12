"""给 sessions 表补 analysis 列（幂等）。用法: python -m scripts.migrate_p1

Base.metadata.create_all 不会给已存在的表加列，所以需要显式 ALTER。
重复执行会先检查再跳过，可以放心多跑。
"""

from sqlalchemy import inspect, text

from app.db.session import engine


def main() -> None:
    cols = {c["name"] for c in inspect(engine).get_columns("sessions")}
    if "analysis" in cols:
        print("sessions.analysis 已存在，跳过")
        return
    with engine.begin() as conn:
        conn.execute(text("ALTER TABLE sessions ADD COLUMN analysis JSON NULL"))
    print("已添加 sessions.analysis JSON NULL")


if __name__ == "__main__":
    main()
