import os
from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker

# 连接串只从环境变量读；默认值是本机 pgserver 的 unix socket 形式
DATABASE_URL = os.environ.get("DATABASE_URL", "postgresql+psycopg://postgres:@/postgres")

engine = create_engine(DATABASE_URL, future=True, pool_pre_ping=True)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False, future=True)


class Base(DeclarativeBase):
    pass


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
