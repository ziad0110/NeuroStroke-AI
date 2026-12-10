# ruff: noqa: E402
# Environment isolation must precede importing application modules.
import os
import tempfile
from pathlib import Path
import pytest

# Separate DB/storage and test signing key, never the developer's data.
test_root = tempfile.TemporaryDirectory(prefix="neurostroke-tests-")
os.environ["DATABASE_URL"] = "sqlite:///" + (Path(test_root.name) / "test.db").as_posix()
os.environ["STORAGE_ROOT"] = str(Path(test_root.name) / "assets")
os.environ["STORAGE_BACKEND"] = "local"
os.environ["JOB_BACKEND"] = "thread"
os.environ["DEMO_MODE"] = "true"
os.environ["MODEL_SERVICE_URL"] = ""
os.environ["MODEL_SERVICE_TOKEN"] = ""
os.environ["SECRET_KEY"] = "test-only-signing-key-never-used-outside-tests"

from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from app.main import app, attempts


@pytest.fixture(scope="session", autouse=True)
def migrate():
    command.upgrade(Config("alembic.ini"), "head")
    yield
    from app.jobs import pool
    from app.db import engine

    pool.shutdown(wait=True)
    engine.dispose()
    test_root.cleanup()


@pytest.fixture
def client():
    attempts.clear()
    with TestClient(app) as c:
        yield c


@pytest.fixture
def signed(client):
    assert client.post("/api/v1/auth/demo").status_code == 200
    return client
