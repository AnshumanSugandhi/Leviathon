---
name: insta-hook-lab
description: Generates 3 scroll-stopping 0–3s hooks (visual action + spoken line in Hinglish) tailored to chupchaap or chitraverse, scores them on curiosity gap + scroll-stop clarity, selects the winner, and builds L5 publish_pack.md (YouTube Shorts title, tags, description, IG Reels caption, and comment bait).
---

# Insta Hook Lab

**Trigger**: Invoked by `lab-5layer-orchestrator` at L1 (to generate hooks + write `script.json` + `tts_devanagari.txt`) and at L5 (to generate `publish_pack.md`).

**Negative triggers**: Do NOT use for reverse-engineering, rendering, or audio alignment — use `style-reverse-engineer`, `gpu-render-bridge`, or `prepare_audio.py` instead.

## Model Requirement

**Must use `Gemini 4 Hydrogen`** (Medium) — only model with vision for 3-clip analysis and creative Hinglish generation.

## Input Context

- Channel: `chupchaap` (3D omniscient Kabir) or `chitraverse` (2D Chaipter / Cel-anime)
- Style tokens: from `lab/styles/<style>/tokens.json`
- Style bible: from `lab/styles/<style>/STYLE_BIBLE.md`
- Episode topic: user-provided one-liner

## L1 Hook Generation (3 Candidates)

For each hook, generate:
```json
{
  "hook_id": "A|B|C",
  "visual_beat": "0–3s visual action description (e.g., 'Kabir leans into frame, hoodie drawstring snaps — camera punch-in')",
  "spoken_line": "Hinglish Romanized (e.g., 'Boss ne kaha: \"Outshine mat karo\" — maine kaha \"Outshine kaun karta hai?\"')",
  "devanagari_line": "Pure Devanagari Hinglish (e.g., 'बॉस ने कहा: \"आउटशाइन मत करो\" — मैंने कहा \"आउटशाइन कौन करता है?\"')",
  "curiosity_gap_score": 0.0-1.0,
  "scroll_stop_clarity": 0.0-1.0
}
```

### Scoring Rubric

| Dimension | Weight | High Score = |
|---|---|---|
| Curiosity Gap | 60% | Unfinished loop, counter-intuitive claim, "wait what?" moment |
| Scroll-Stop Clarity | 40% | Visual + audio sync, immediate stakes, zero jargon |

Select winner = highest `(curiosity_gap_score * 0.6 + scroll_stop_clarity * 0.4)`.

## L1 Output: script.json + tts_devanagari.txt

### script.json (Romanized Hinglish captions + beats)
```json
{
  "title": "Episode Title",
  "style": "chupchaap",
  "beats": [
    {"index": 0, "speaker": "narrator", "text": "Hook spoken line (Romanized)", "visual": "Hook visual beat"},
    {"index": 1, "speaker": "narrator", "text": "Beat 2...", "visual": "..."},
    ...
  ],
  "top_card_receipts": [
    {"beat_index": 0, "text": "<=6 words from spoken text ONLY"}
  ],
  "meta": {"hook_type": "counter_intuitive|unfinished_loop|stakes_reveal"}
}
```

### tts_devanagari.txt (Pure Devanagari — COPY-READY FENCED BLOCK)
```
हुक की बोली गई लाइन शुद्ध देवनागरी में
बीट 2 की बोली गई लाइन शुद्ध देवनागरी में
...
```
> **Print this in a fenced code block** so the user can copy-paste into their TTS tool.

## L5 Output: publish_pack.md

```markdown
# Publish Pack: <Episode Title>

## YouTube Shorts
**Title**: <60 chars, hook-driven, includes keyword>
**Description**: <3 lines, CTA + relevant links>
**Tags**: #shorts #hinglish #<style> #<topic> #viral #motivation #mindset
**Pinned Comment**: "Comment bait question?" (e.g., "Kaunsa law sabse mushkil laga? 👇")

## Instagram Reels
**Caption**: <Hook line + 3-line insight + 10 hashtags + CTA>
**Cover Text**: <3-word hook text>

## Metrics to Track (logged via log_experiment.py)
- stayed_pct (retention at 3s / 15s / 30s)
- avg_view_pct
- ctr (click-through on pinned comment)
```

## Usage

```text
# L1 Call
User/Orchestrator: "Generate hooks for chupchaap ep01 topic: 'Law 1: Never Outshine'"
Agent: Runs Gemini 4 Hydrogen → prints 3 hooks + scores → selects winner → writes script.json + prints tts_devanagari.txt (FENCED) → HARD STOP

# L5 Call (after render)
Orchestrator: "Generate publish pack for ep01"
Agent: Reads script.json + meta.json → writes publish_pack.md
```