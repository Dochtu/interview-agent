from app.db import models  # noqa: F401
from app.db.session import Base, engine

if __name__ == "__main__":
    Base.metadata.create_all(bind=engine)
    print("表清单:", list(Base.metadata.tables.keys()))
