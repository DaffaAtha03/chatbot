import os, sys, tempfile
from pathlib import Path
os.environ["PHC_STATE_DIR"] = tempfile.mkdtemp()
os.environ["ADMIN_TOKEN"] = "test-admin"
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import pytest
from fastapi.testclient import TestClient
import main

@pytest.fixture(scope="session")
def client():
    with TestClient(main.app) as c:
        yield c

def login(client, user, app="smart-procurement"):
    """Simulasi alur widget: cookie login host -> launch token -> session token."""
    c = TestClient(main.app)
    c.cookies.set("demo_user", user)
    lt = c.get(f"/demo/launch-token?app={app}").json()["launch_token"]
    r = c.post("/v1/sessions", json={"app_id": app, "launch_token": lt}, headers={"Origin": "http://localhost:8000"})
    assert r.status_code == 200, r.text
    return {"Authorization": "Bearer " + r.json()["session_token"], "Origin": "http://localhost:8000"}

def ask(client, h, msg):
    r = client.post("/v1/chat", json={"message": msg}, headers=h)
    assert r.status_code == 200, r.text
    return r.json()
