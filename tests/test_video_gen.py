"""AI-generated short videos: script generation and assembly, with the network replaced.
Nothing leaves this machine and no key is needed."""
import json
import os
import sys
import tempfile

os.environ["PEAKCUT_DATA"] = tempfile.mkdtemp(prefix="pc-vgen-")
os.environ["DATABASE_URL"] = ""
os.environ.update(PEAKCUT_AI_PROVIDER="gemini", PEAKCUT_AI_MODELS="gemini-2.5-flash",
                  PEAKCUT_AI_KEY="test-key-12345678901234567890", PEAKCUT_AI_BASE_URL="")
sys.path.insert(0, ".")
from studio import ai, brain, config, scriptgen, videogen, voiceover, assemble, render  # noqa: E402

fails = []


def check(name, ok, extra=""):
    print(("PASS " if ok else "FAIL ") + name + (f"  {extra}" if extra and not ok else ""))
    ok or fails.append(name)


SCRIPT = {
    "title": "Morning coffee",
    "description": "How to make great coffee at home.",
    "hashtags": ["coffee", "morning", "brew"],
    "scenes": [
        {"prompt": "A steaming cup of coffee on a wooden table, morning light, cinematic",
         "image_prompt": "A steaming cup of coffee, still life",
         "voiceover": "Start with fresh beans, ground just before brewing.",
         "duration": 8},
        {"prompt": "Hot water pouring over coffee grounds in a filter, slow motion",
         "image_prompt": "Water pouring over coffee grounds",
         "voiceover": "Pour hot water slowly, let it bloom.",
         "duration": 7},
    ],
}

seen = []


class Reply:
    def __init__(self, status, data):
        self.status_code, self._data, self.text = status, data, json.dumps(data)

    def json(self):
        return self._data


def fake_post(url, json_body=None, headers=None, timeout=None, **_k):  # noqa: A002
    seen.append(url)
    data = {"candidates": [{"content": {"parts": [{"text": json.dumps(SCRIPT)}]}}],
            "usageMetadata": {"promptTokenCount": 100, "totalTokenCount": 130}}
    return Reply(200, data)


ai.httpx.post = fake_post


# ---- script generation
script, model, tokens = scriptgen.generate_script("how to make coffee", 60, 2, "en")
check("script has title, scenes and hashtags",
      script["title"] == "Morning coffee" and len(script["scenes"]) == 2 and script["hashtags"] == ["coffee", "morning", "brew"],
      str(script))
check("scene durations add up to about the target",
      abs(sum(s["duration"] for s in script["scenes"]) - 60) < 2, str([s["duration"] for s in script["scenes"]]))
check("each scene has prompt, voiceover and duration",
      all(s.get("prompt") and s.get("voiceover") and s.get("duration") for s in script["scenes"]))
check("the AI was asked once", len(seen) == 1, str(seen))


# ---- tidy_script fixes a messy answer
messy = {"title": "   Spaces   ", "scenes": [{"prompt": "", "image_prompt": "", "voiceover": "hello", "duration": 3}]}
tidy = brain.tidy_script(messy)
check("tidy trims titles and scales duration to the target",
      tidy["title"] == "Spaces" and tidy["scenes"][0]["prompt"] == ""
      and tidy["scenes"][0]["voiceover"] == "hello"
      and tidy["scenes"][0]["duration"] == config.VIDEO_DEFAULT_DURATION,
      str(tidy))


# ---- assembly with fake assets: ffmpeg is replaced so no real encode happens
import subprocess
real_run = subprocess.run


def fake_run(cmd, **_k):
    class R:
        returncode = 0
        stderr = ""
        stdout = ""
    # pretend the output file was made
    outs = [a for a in cmd if str(a).endswith((".mp4", ".jpg"))]
    for out in outs:
        Path(out).write_bytes(b"fake-file")
    return R()


subprocess.run = fake_run
from pathlib import Path


def fake_probe(path):
    return {"width": 1080, "height": 1920, "duration": 5.0}
import studio.media as _media
_real_probe = _media.probe
_media.probe = fake_probe

assets = [{"kind": "image", "path": str(Path(tempfile.mkdtemp()) / "a.png"), "duration": 8}]
Path(assets[0]["path"]).write_bytes(b"fake-image")
voiceovers = [{"path": str(Path(tempfile.mkdtemp()) / "v.mp3"), "duration": 8}]
Path(voiceovers[0]["path"]).write_bytes(b"fake-audio")
words = [{"w": "Start", "s": 0.0, "e": 0.5}, {"w": "with", "s": 0.5, "e": 1.0}]

out = Path(tempfile.mkdtemp()) / "final.mp4"
result = assemble.assemble(assets, voiceovers, words, out, style="bounce", hook="Morning coffee")
check("assembly returns file and cover", result.get("file") == "final.mp4" and result.get("cover") == "final.jpg",
      str(result))
check("the output file was created", out.is_file() and out.with_suffix(".jpg").is_file())

subprocess.run = real_run
_media.probe = _real_probe

print("ALL PASSED" if not fails else f"{len(fails)} failed")
import shutil  # noqa: E402
shutil.rmtree(os.environ["PEAKCUT_DATA"], ignore_errors=True)
sys.exit(1 if fails else 0)
