"""ChupChaap 2D engine integration (production `engines/chupchaap-2d`).

Layer 3 wiring for the fast pure-2D beat engine:
  - `blueprint`: deterministic `chupchaap_2d/v1` beat-blueprint builder +
    validator (L1 script + L2 Whisper words in, validated blueprint out).
  - `renderer`:  props writer (`{blueprint, audioFile, sfxFile, captionStyle}`),
    episode SFX synthesis hook, and the fast-CPU-flag local/worker dispatch.
"""