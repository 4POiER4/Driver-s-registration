import os
import sys
from pathlib import Path

TEST_DB = Path(__file__).parent / "test.db"
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
if TEST_DB.exists():
    TEST_DB.unlink()
os.environ["DATABASE_URL"] = f"sqlite:///{TEST_DB.as_posix()}"
os.environ["SECRET_KEY"] = "test-secret"
os.environ["WARNING_DAYS"] = "60"
os.environ["CRITICAL_DAYS"] = "30"

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.database import engine


@pytest.fixture(scope="session")
def client():
    with TestClient(app) as test_client:
        yield test_client
    engine.dispose()
    if TEST_DB.exists():
        TEST_DB.unlink()


@pytest.fixture()
def responsible(client):
    response = client.post("/api/auth/login", json={"username": "admin", "password": "admin12345"})
    assert response.status_code == 200
    return client
