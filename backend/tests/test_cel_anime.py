from __future__ import annotations
import sys
from pathlib import Path
REPO_ROOT_PATH = Path(__file__).resolve().parents[2]
if str(REPO_ROOT_PATH) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT_PATH))

from fastapi.testclient import TestClient
from backend.app.main import app

client = TestClient(app)


def test_kaands():
    r = client.get("/api/cel-anime/kaands")
    assert r.status_code == 200
    data = r.json()
    assert "kaands" in data
    assert len(data["kaands"]) >= 1
    assert data["kaands"][0]["episodes"]


def test_shots_and_render():
    r = client.post("/api/cel-anime/jobs/j1/shots", json=[{"id": "s1", "prompt": "x"}])
    assert r.status_code == 200
    r2 = client.post("/api/cel-anime/jobs/j1/render", json={"shots": [{"id": "s1"}], "aspect": "9:16"})
    assert r2.status_code == 200
