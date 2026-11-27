"""真实 PostgreSQL；只允许显式指定以 _test 结尾的独立数据库。"""

import os
import subprocess
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import database_url
from app.dependencies import get_session
from app.main import app
from app.services.bootstrap import bootstrap_personal


@pytest.fixture(scope="session")
def test_engine():
    name = os.environ.get("TEST_DB_NAME", "")
    if not name.endswith("_test") or name == get_settings().db_name:
        pytest.fail("请设置独立 TEST_DB_NAME（必须以 _test 结尾，不能是开发库）")
    env = dict(os.environ, DB_NAME=name)
    subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        cwd=Path(__file__).parents[1],
        env=env,
        check=True,
    )
    engine = create_engine(database_url.set(database=name))
    yield engine
    engine.dispose()


@pytest.fixture
def api(test_engine, monkeypatch, tmp_path):
    with test_engine.connect() as connection:
        transaction = connection.begin()
        session = Session(
            bind=connection, join_transaction_mode="create_savepoint", info={"background": True}
        )
        first = bootstrap_personal(
            session, email="a@test.example", display_name="A", workspace_name="A空间"
        )
        second = bootstrap_personal(
            session, email="b@test.example", display_name="B", workspace_name="B空间"
        )
        session.commit()
        settings = get_settings()
        monkeypatch.setattr(settings, "object_root", tmp_path / "objects")
        monkeypatch.setattr(settings, "object_backend", "local")
        monkeypatch.setattr(settings, "redis_url", None)
        monkeypatch.setattr(settings, "app_env", "local")
        monkeypatch.setattr(settings, "local_user_id", first.user_id)
        monkeypatch.setattr(settings, "local_access_token", SecretStr("test-token"))

        def override_session():
            yield session

        app.dependency_overrides[get_session] = override_session
        client = TestClient(app)
        try:
            yield client, session, first, second
        finally:
            client.close()
            app.dependency_overrides.clear()
            session.close()
            transaction.rollback()
