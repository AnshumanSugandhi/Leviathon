"""End-to-end test for standalone Watermark Remover app."""
import subprocess
import sys
import tempfile
from pathlib import Path

import cv2
import numpy as np
from fastapi.testclient import TestClient

sys.path.insert(0, ".")
from watermark_remover import app as wm_app  # noqa: E402


def main():
    with tempfile.TemporaryDirectory() as td:
        mp4 = Path(td) / "genie_local.mp4"
        cmd = [
            "ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "bgr24",
            "-s", "360x640", "-r", "15", "-i", "pipe:0",
            "-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo", "-shortest",
            "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", str(mp4),
        ]
        p = subprocess.Popen(cmd, stdin=subprocess.PIPE)
        for i in range(18):
            fr = np.full((640, 360, 3), (35, 50, 85), dtype=np.uint8)
            cv2.rectangle(fr, (40 + i * 4, 200), (140 + i * 4, 300), (60, 120, 180), -1)
            cv2.putText(fr, "GENIE", (280, 610), cv2.FONT_HERSHEY_SIMPLEX, 0.75, (250, 250, 250), 2, cv2.LINE_AA)
            p.stdin.write(fr.tobytes())
        p.stdin.close()
        p.wait()

        client = TestClient(wm_app.app)
        assert client.get("/healthz").json()["app"] == "WatermarkRemover"
        assert "Watermark Remover" in client.get("/").text
        cfg = client.get("/api/config").json()
        assert len(cfg["presets"]) >= 6 and len(cfg["methods"]) == 4

        with mp4.open("rb") as fh:
            up = client.post("/api/upload", files={"file": ("genie_local.mp4", fh, "video/mp4")})
        assert up.status_code == 200
        sid = up.json()["item"]["id"]

        fr_r = client.get(f"/api/items/{sid}/frame?t=0.5")
        assert fr_r.status_code == 200 and fr_r.headers["content-type"] == "image/jpeg"

        pv_r = client.post(f"/api/items/{sid}/preview", json={"t": 0.5, "preset": "genie_br", "method": "smart"})
        assert pv_r.status_code == 200
        assert client.get(pv_r.json()["after_url"].split("?")[0]).status_code == 200

        cl_r = client.post(f"/api/items/{sid}/clean", json={"preset": "genie_br", "method": "smart", "sync": True})
        assert cl_r.status_code == 200 and cl_r.json()["item"]["has_output"] is True

        dl_r = client.get(f"/api/items/{sid}/download")
        assert dl_r.status_code == 200 and len(dl_r.content) > 2000
        vid_r = client.get(f"/api/items/{sid}/video")
        assert vid_r.status_code == 200 and vid_r.headers["content-type"] == "video/mp4"
        print("STANDALONE WATERMARK REMOVER APP TEST PASSED")


if __name__ == "__main__":
    main()
