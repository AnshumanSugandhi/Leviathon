# Leviathon Memory — Decision & Gotcha Log

> Append-only, dated log of verified technical facts, bugs, and environment constraints.
> **Retro Pruning Rule:** Keep this file under 150 lines. During Sprint Retro, merge redundant entries and archive resolved/obsolete notes.

- **2026-12-16**: Colab T4 `chrome-for-testing` + `concurrency=2` causes 5-band 384px vertical tile flicker; fixed with `--chrome-mode=headless-shell --concurrency=1 --image-format=png` (also ~28% faster).
- **2026-12-16**: `_receipt_facts()` must never read visual prompts or engine jargon (`3D`, `CGI`, `HD`), otherwise `"3D"` leaks into TopCard UI as a numeric fact.
- **2026-12-16**: `FreeLLMAPI` (`:31415`) + `agy-byom` (`:24180`) must stay running for BYOM models; switch to `auto:reliable` during afternoon/evening IST upstream timeouts; avoid `gpt-oss-safeguard-20b` for coding.
- **2026-12-16**: Local laptop is 8GB RAM (i5-8350U) — keep LV Studio dev servers off during Antigravity Lab sprints and never render locally.
- **2026-12-16**: Always use `uv` over `pip`, set `$env:PYTHONUTF8="1"` on Windows PowerShell, and start fresh chats when switching between `Gemini 4 Hydrogen` and `auto:smart`.
