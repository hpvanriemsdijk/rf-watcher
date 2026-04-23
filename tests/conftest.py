import pytest
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from starlette.testclient import TestClient

from rf_watcher import models  # noqa: F401 — register models
from rf_watcher.main import app


@pytest.fixture
def test_db_path(tmp_path):
    return tmp_path / "test.db"


@pytest.fixture
def client(test_db_path, monkeypatch):
    url = f"sqlite+aiosqlite:///{test_db_path.as_posix()}"
    test_engine = create_async_engine(url)
    test_sm = async_sessionmaker(test_engine, class_=AsyncSession, expire_on_commit=False)

    import rf_watcher.database as dbm

    monkeypatch.setattr(dbm, "engine", test_engine)
    monkeypatch.setattr(dbm, "async_session_maker", test_sm)

    with TestClient(app) as c:
        yield c
