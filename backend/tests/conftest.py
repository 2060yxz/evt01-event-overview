import os
import pathlib
import sys

import pgserver  # 真 PostgreSQL 16.2 内嵌二进制，无 docker/无 root

REPO = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "backend"))

_DATA = pathlib.Path(os.environ.get("EVT_PG_DATA", str(pathlib.Path.home() / ".cache" / "evt-pg-test")))
_DATA.mkdir(parents=True, exist_ok=True)
_SRV = pgserver.get_server(str(_DATA))
_URI = _SRV.get_uri()

# 每次测试用一个干净库
_SRV.psql("drop database if exists evt_test;")
_SRV.psql("create database evt_test;")
os.environ["DATABASE_URL"] = _URI.replace("postgresql://", "postgresql+psycopg://", 1).replace(
    "/postgres?", "/evt_test?", 1
)

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.db import Base, SessionLocal, engine  # noqa: E402
from app.main import app  # noqa: E402
from app.seed import seed_all  # noqa: E402


@pytest.fixture(scope="session", autouse=True)
def schema():
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    yield
    Base.metadata.drop_all(engine)


@pytest.fixture()
def db():
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture()
def seeded(db):
    return seed_all(db)


@pytest.fixture()
def client():
    with TestClient(app) as c:
        yield c
