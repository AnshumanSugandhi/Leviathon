from __future__ import annotations
import sys
import time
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
    for kaand in data["kaands"]:
        assert "id" in kaand
        assert "name" in kaand
        assert "kaand" in kaand
        assert kaand["kaand"] in ["Bala", "Ayodhya", "Aranya", "Kishkindha", "Sundara", "Yuddha", "Uttara"]
        assert "episodes" in kaand
        for ep in kaand["episodes"]:
            assert "id" in ep
            assert "title" in ep
            assert "shots" in ep


def test_shots_and_render():
    # Upload shots
    r = client.post("/api/cel-anime/jobs/j1/shots", json=[{"id": "s1", "prompt": "Test shot"}])
    assert r.status_code == 200
    
    # Start render
    r2 = client.post("/api/cel-anime/jobs/j1/render", json={"shots": [{"id": "s1", "prompt": "Test shot"}], "aspect": "9:16"})
    assert r2.status_code == 200
    assert r2.json()["status"] == "running"
    
    # Poll for completion
    for _ in range(30):  # max 30 seconds
        time.sleep(1)
        r3 = client.get("/api/cel-anime/jobs/j1/status")
        assert r3.status_code == 200
        status_data = r3.json()
        if status_data["status"] == "done":
            break
        elif status_data["status"] == "error":
            raise AssertionError(f"Render failed: {status_data.get('stage')}")
    else:
        raise AssertionError("Render timed out")
    
    # Verify result has video_url and thumbnail_url
    assert "video_url" in status_data
    assert "thumbnail_url" in status_data
    assert status_data["video_url"].startswith("/api/cel-anime/jobs/j1/video")
    assert status_data["thumbnail_url"].startswith("/api/cel-anime/jobs/j1/thumbnail")
    
    # Test video endpoint
    r_video = client.get(status_data["video_url"])
    assert r_video.status_code == 200
    assert r_video.headers["content-type"] == "video/mp4"
    # Verify video is non-empty
    assert len(r_video.content) > 1000, "Video file should be non-empty"
    
    # Test thumbnail endpoint
    r_thumb = client.get(status_data["thumbnail_url"])
    assert r_thumb.status_code == 200
    assert r_thumb.headers["content-type"] == "image/png"
    # Verify thumbnail is non-empty
    assert len(r_thumb.content) > 100, "Thumbnail file should be non-empty"
    
    # Verify files exist on disk
    result = status_data.get("result", {})
    if result:
        video_path = Path(result.get("final", ""))
        thumb_path = Path(result.get("thumbnail", ""))
        assert video_path.exists(), f"Video file not found at {video_path}"
        assert thumb_path.exists(), f"Thumbnail file not found at {thumb_path}"
        assert video_path.stat().st_size > 1000, "Video file should be non-empty"
        assert thumb_path.stat().st_size > 100, "Thumbnail file should be non-empty"


def test_kaand_mapping_correctness():
    """Verify that specific scenes map to their correct Kaands."""
    r = client.get("/api/cel-anime/kaands")
    assert r.status_code == 200
    data = r.json()
    ep_to_kaand = {}
    for kaand in data["kaands"]:
        for ep in kaand["episodes"]:
            ep_to_kaand[ep["id"]] = kaand["kaand"]
    
    # Verify specific mappings based on Valmiki Ramayan
    assert ep_to_kaand.get("R1") == "Aranya", "R1 (Golden deer) should be in Aranya Kaand"
    assert ep_to_kaand.get("R2") == "Ayodhya", "R2 (Kevat's boat) should be in Ayodhya Kaand"
    assert ep_to_kaand.get("R3") == "Aranya", "R3 (Shabari's berries) should be in Aranya Kaand"
    assert ep_to_kaand.get("R4") == "Kishkindha", "R4 (Hanuman's leap) should be in Kishkindha Kaand"
    assert ep_to_kaand.get("R5") == "Sundara", "R5 (Ring in Ashok Vatika) should be in Sundara Kaand"
    assert ep_to_kaand.get("R6") == "Yuddha", "R6 (Ram Setu) should be in Yuddha Kaand"
    assert ep_to_kaand.get("R7") == "Uttara", "R7 (Return to Ayodhya) should be in Uttara Kaand"
