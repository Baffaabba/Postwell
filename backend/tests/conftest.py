import os
import tempfile

_tmp = tempfile.mkdtemp(prefix="postwell-test-")
os.environ.update({
    "DATABASE_URL": f"sqlite:///{_tmp}/test.db",
    "RUN_SCHEDULER": "false",
    "MEDIA_DIR": f"{_tmp}/media",
    "SECRET_KEY": "test-secret-key-that-is-long-enough",
    "PUBLIC_BASE_URL": "http://testserver",
    "AI_BASE_URL": "",
    "AI_MODEL": "",
})

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.db import Base, engine  # noqa: E402
from app.main import app  # noqa: E402


@pytest.fixture()
def client():
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    with TestClient(app) as c:
        yield c


@pytest.fixture()
def auth(client):
    r = client.post("/api/auth/signup", json={"email": "baffa@example.com", "password": "password123",
                                              "name": "Baffa", "workspace_name": "Kano Shop"})
    assert r.status_code == 200, r.text
    data = r.json()
    headers = {"Authorization": f"Bearer {data['access_token']}", "X-Workspace-Id": str(data["workspaces"][0]["id"])}
    return headers


@pytest.fixture()
def demo_account(client, auth):
    r = client.post("/api/accounts/connect/demo", json={"fields": {"name": "My Shop"}}, headers=auth)
    assert r.status_code == 200, r.text
    return r.json()[0]
