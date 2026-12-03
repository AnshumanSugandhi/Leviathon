# Leviathon Documentation

Leviathon is the AI Short & Long Video Studio built on top of the PeakCut codebase. Unlike PeakCut (which starts from an existing video link), Leviathon starts from a **topic/idea** and generates a complete video end-to-end:

```
Topic → Script → Voiceover → Visuals → Thumbnail → SEO → Upload
```

This documentation folder contains everything you need to understand, use, extend, and contribute to Leviathon.

## Documentation Index

| Doc | Purpose |
|---|---|
| [`OVERVIEW.md`](OVERVIEW.md) | High-level project summary, features, and tech stack |
| [`PROJECT_HISTORY.md`](PROJECT_HISTORY.md) | How Leviathon evolved from PeakCut |
| [`SCOPE.md`](SCOPE.md) | What Leviathon does and does not do |
| [`ARCHITECTURE.md`](ARCHITECTURE.md) | Module map, data flow, and the 5-layer pipeline |
| [`API_REFERENCE.md`](API_REFERENCE.md) | All FastAPI routes with request/response shapes |
| [`USER_GUIDE.md`](USER_GUIDE.md) | Step-by-step guide to creating your first video |
| [`DEVELOPMENT.md`](DEVELOPMENT.md) | Local setup, running tests, and contributing |
| [`CUSTOM_VOICE.md`](CUSTOM_VOICE.md) | Custom voice upload feature guide |
| [`SKILL_UPLOAD.md`](SKILL_UPLOAD.md) | Custom .md skill upload feature guide |

## Quick Start

```bash
# From the repo root (D:\CODE\Leviation)
.venv\Scripts\python.exe -m leviathon

# Then open: http://127.0.0.1:8765
```

Leviathon shares the same data folder, job queue, and auth model as PeakCut's `studio/`. No separate installation is needed if PeakCut is already set up.

## License

MIT. See the root [`LICENSE`](D:\CODE\Leviation\LICENSE) and [`TRADEMARKS.md`](D:\CODE\Leviation\TRADEMARKS.md).
