# Graph Report - Leviation  (2026-12-16)

## Corpus Check
- 209 files · ~371,392 words
- Verdict: corpus is large enough that graph structure adds value.
- Unclassified: 34 file(s) not represented in the graph (top: .ttf 23, .ipynb 6, (none) 4)

## Summary
- 3667 nodes · 9280 edges · 164 communities (146 shown, 18 thin omitted)
- Extraction: 96% EXTRACTED · 4% INFERRED · 0% AMBIGUOUS · INFERRED: 380 edges (avg confidence: 0.9)
- Token cost: 0 input · 0 output

## Graph Freshness
- Built from commit: `ae8adc0f`
- Run `git rev-parse HEAD` and compare to check if the graph is stale.
- Run `graphify update .` after code changes (no API cost).

## Community Hubs (Navigation)
- client.ts
- StudioWorkspace
- Btn
- FrameEditor.tsx
- voice.py
- EpisodePlayer.tsx
- SettingsPage.tsx
- story.py
- roundfolk.ts
- assets.py
- blender_directed_scene.py
- clip_stitcher.py
- probe
- re
- paint.ts
- types.ts
- StudioContext.tsx
- typing
- studio.py
- renderer.py
- heroProps.ts
- test_tts_export_and_styles.py
- sets.ts
- numpy
- RenderQueueManager
- schema.py
- test_llm_resilience.py
- post
- test_sprint4_director_v3.py
- stageArchetypes.ts
- normalize_visual_render_mode
- providers.py
- toon.ts
- editor.py
- normalize_channel_id
- tts_export.py
- json
- test_script_quality.py
- stitch_deadlock_ep.py
- clipper.py
- social_accounts.py
- script_quality.py
- test_2d_frames.py
- test_google_ai_studio.py
- routes/publish.py
- RenderFarmManager
- insights.py
- test_audio_sync_guardrails.py
- render_deadlock.py
- bodyFront
- GeminiKeyPool
- _map_whisper_words_to_scenes
- test_layer2_voice_cast.py
- frontend/package.json
- jobs.py
- llm.py
- ingest.py
- subprocess
- worker_client.py
- colab_client.py
- pipeline.py
- upload_scheduler.py
- 1. Stability Baseline — Verified Fixes (Prompts 2–6)
- time
- instagram_scheduler.py
- validate_blueprint
- BaseModel
- media.py
- layouts_and_render.py
- test_string_hygiene.py
- test_director_v2.py
- ToonCharacter3D.tsx
- engine.py
- main.py
- test_day8_caption_blackout.py
- render_page.mjs
- grade.ts
- series.py
- test_sprint3_stages.py
- FakeHttpx
- worker.py
- cel_anime.py
- transcribe_and_rank.py
- test_blueprint_shots.py
- test_sprint2_hero_props.py
- three
- test_render_farm.py
- test_v3_e2e.py
- actors.ts
- test_instagram_publishing.py
- worker_slots
- instagram.py
- WorkerBusyError
- .ell
- WatermarkRemover.tsx
- qa.py
- resolve_speaker_voice
- test_job_channel_reassign.py
- remotion-3d/package.json
- dependencies
- .poly
- compilerOptions
- The workflow
- settings.py
- apps_public
- thumbnail.py
- lensblur.ts
- ChannelContext.tsx
- Path
- JobStore
- instagram_publisher.py
- The score: the six cues in depth
- config.py
- compilerOptions
- get_channel_presets
- Any
- test_poll_survives_3_gaierror_then_succeeds
- Leviathon Studio v2.1
- The Score: <title>
- publish_job
- InkPass
- The twelve principles of animation, as numbers and code
- Sound
- _FontMetric
- The web routes: 2D canvas and three.js
- Leviathon Studio v3 - Read-Only Audit
- _elevenlabs_tts
- aansh-cel-anime — 1980s cel-anime music videos
- Inspiration
- Review
- AGENTS.md
- _clean_cast_member
- _compute_merge_boundaries
- _edge_tts
- render_queue.py
- Leviathon Studio v3.0 — Release Readiness Report
- GrainEffect
- cartoon-3d-short.md
- deadlock-2d-shorts.md
- hook-writer.md
- ig-caption.md
- ig-carousel.md
- ig-human.md
- ig-reel.md
- ig-story.md
- ig-viral.md
- lemo-opuscar.md
- pixelfx.md
- reference-style-replicator.md
- toonshorts.md
- video-shotcraft.md
- youtube-publishing.md
- youtube-shorts.md
- SPRINT_CURRENT
- cancel_post
- _ensure_sfx_assets
- _align_anchor_indices
- test_beat1_stretched_words_clamped_to_shot_window
- postprocessing

## God Nodes (most connected - your core abstractions)
1. `StudioWorkspace()` - 106 edges
2. `validate_blueprint()` - 59 edges
3. `normalize_channel_id()` - 48 edges
4. `Btn()` - 44 edges
5. `probe()` - 43 edges
6. `Pill()` - 43 edges
7. `run_ffmpeg()` - 37 edges
8. `Spinner()` - 36 edges
9. `render_from_props()` - 35 edges
10. `lint_and_repair_storyboard()` - 35 edges

## Surprising Connections (you probably didn't know these)
- `5. Suggested fix order (not applied)` --references--> `render_from_props()`  [INFERRED]
  AUDIT.md → backend/app/engines/remotion_3d/renderer.py
- `TL;DR` --references--> `render_from_props()`  [INFERRED]
  AUDIT.md → backend/app/engines/remotion_3d/renderer.py
- `Rendering: Draft vs HD, Local vs GPU` --references--> `render_from_props()`  [INFERRED]
  README.md → backend/app/engines/remotion_3d/renderer.py
- `2.3 Stray JSX / speaker tags` --references--> `_warn()`  [INFERRED]
  AUDIT.md → backend/app/engines/remotion_3d/schema.py
- `Rollback Procedure` --references--> `sanitize_publish_pack()`  [INFERRED]
  docs/LV_STUDIO_RECORD.md → backend/app/layers/publish.py

## Import Cycles
- 2-file cycle: `backend/app/layers/script_quality.py -> backend/app/layers/story.py -> backend/app/layers/script_quality.py`

## Communities (164 total, 18 thin omitted)

### Community 0 - "client.ts"
Cohesion: 0.02
Nodes (118): AssetCatalog, AutoBatchPayload, BatchStatusResponse, BlueprintActor, BlueprintCastMember, BlueprintHudBadge, CaptionPosition, CaptionStudioPayload (+110 more)

### Community 1 - "StudioWorkspace"
Cohesion: 0.04
Nodes (71): 3.1 "Paste My Script" tab vs "Import Custom Script" modal (the headline duplicate), 3.2 Channel-switch polling snap-back, 3.3 Other duplicated controls / fields / state, 3. Duplicate / overlapping UI controls, req(), uploadCustomVideo(), buildInstagramCaption(), canonicalCastKey() (+63 more)

### Community 2 - "Btn"
Cohesion: 0.08
Nodes (51): ChannelId, ClipperMoment, App(), DirectorScoreCard(), FILTERS, JobsLibrary(), CATEGORY_FILTERS, LAYER_LABELS (+43 more)

### Community 3 - "FrameEditor.tsx"
Cohesion: 0.04
Nodes (58): Annotation, BlueprintShot, CaptionConfig, CastMemberInput, CatalogActionItem, CatalogCameraItem, CatalogCharacterItem, CatalogSetItem (+50 more)

### Community 4 - "voice.py"
Cohesion: 0.07
Nodes (45): run_ffmpeg(), align_audio_groq_whisper(), _transcribe_slice(), align_custom_vo(), _allocate_scene_bounds(), build_bgm_duck_command(), build_concat_command(), build_google_wav_command() (+37 more)

### Community 5 - "EpisodePlayer.tsx"
Cohesion: 0.05
Nodes (65): 1.3 Remotion 3D render bugs (`engines/remotion-3d/src`), createActorMaterial(), mapExpr(), cardShade(), ActorCard(), actorTravels(), anticipateEase(), CaptionBar() (+57 more)

### Community 6 - "SettingsPage.tsx"
Cohesion: 0.06
Nodes (41): RFC-3339, api, ChannelBindingsMap, PublishPack, PublishResultItem, ScheduleCounts, ScheduledUploadItem, SettingsSnapshot (+33 more)

### Community 7 - "story.py"
Cohesion: 0.08
Nodes (32): 2.1 `{next_num}` and other brace placeholders, 2.2 Devanagari leaking into Romanized Hinglish, 2.3 Stray JSX / speaker tags, 2.4 Em dash contradiction, 2. Broken tags & string leaks, format_law_constraint(), get_law_full(), normalize_script_style() (+24 more)

### Community 8 - "roundfolk.ts"
Cohesion: 0.06
Nodes (48): One composition, two character meshes, Remotion 3D, Why Bunty is the plain default in 3D, ActorCardProps, ActorPlacement, DEF, InkOptions, NOINK (+40 more)

### Community 9 - "assets.py"
Cohesion: 0.09
Nodes (32): api_asset_catalog(), api_create_cast_member(), api_delete_cast_member(), api_delete_prop(), api_get_prop_file(), api_get_prop_preview(), api_list_cast(), api_list_props() (+24 more)

### Community 10 - "blender_directed_scene.py"
Cohesion: 0.07
Nodes (29): add_empty(), add_mesh(), aim(), build_set(), build_subject(), cue_depth(), cue_effects(), cue_light() (+21 more)

### Community 11 - "clip_stitcher.py"
Cohesion: 0.07
Nodes (33): api_get_job_clip(), api_layer3_stitch(), build_concat_command(), build_concat_reencode_command(), build_normalize_command(), clear_job_clips(), _clip_dir(), get_clip_info() (+25 more)

### Community 12 - "probe"
Cohesion: 0.10
Nodes (26): 1.1 Why a 51.1s custom VO renders as 0:43 (ranked chain), probe(), detect_bed_audio(), _ensure_bgm_wav(), _mix_audio(), mix_bed_under_voice(), probe_voice_duration(), render_blueprint() (+18 more)

### Community 13 - "re"
Cohesion: 0.08
Nodes (23): _apply_director_variety(), _build_offline_blueprint(), _card_badge(), _card_clean(), direct_episode(), _hero_prop_for_beat(), _infer_beat_action(), _infer_beat_expression() (+15 more)

### Community 14 - "paint.ts"
Cohesion: 0.12
Nodes (44): beam(), beamHD(), bed(), blotch(), brick(), brickCol(), cache, chainHD() (+36 more)

### Community 15 - "types.ts"
Cohesion: 0.07
Nodes (41): 4.4 Dead code inside `engines/remotion-3d`, blinkAt(), Deadlock2DShort(), frameUrlIfExists(), kenBurnsTransform(), KineticOnScreenText(), KineticTextAnimation, OrderedShot (+33 more)

### Community 16 - "StudioContext.tsx"
Cohesion: 0.08
Nodes (37): SkillItem, getRouteMeta(), Layout(), RouteMeta, groupLabels, icons, NavSpec, S (+29 more)

### Community 17 - "typing"
Cohesion: 0.09
Nodes (23): _build_reference_skill_markdown(), create_skill_from_reference(), _extract_palette(), get_skills(), remove_skill(), _study_reference_video(), upload_skill(), normalize_director_score() (+15 more)

### Community 18 - "studio.py"
Cohesion: 0.08
Nodes (26): api_farm_snapshot(), api_get_adhoc_still(), api_get_job(), api_get_job_still(), api_insights(), api_job_asset(), api_job_bed(), api_job_frame() (+18 more)

### Community 19 - "renderer.py"
Cohesion: 0.10
Nodes (24): _caption_hole_sec(), _caption_repeats(), _caption_token(), _char_weighted_words(), _clamp_words_to_window(), _collect_sfx_cues(), _dialogue_tokens(), _first_word_sec() (+16 more)

### Community 20 - "heroProps.ts"
Cohesion: 0.12
Nodes (30): boldFont(), buildCashTube(), buildClockPie(), buildDocumentSlab(), buildHeroProp(), buildImpactBlocks(), buildSmartphone(), canvasTexture() (+22 more)

### Community 21 - "test_tts_export_and_styles.py"
Cohesion: 0.07
Nodes (27): _fake_story_llm(), fake_llm(), _generate(), _sample_script(), test_captions_roman_tokens_when_whisper_count_mismatches(), test_captions_use_storyboard_roman_tokens_not_whisper_devanagari(), test_enforce_series_cta_appended_to_bunty_protagonist(), test_enforce_series_cta_appends_once_no_double_append() (+19 more)

### Community 22 - "sets.ts"
Cohesion: 0.09
Nodes (39): C3, LightPreset, LIGHTS, LOOK, WorldLook, CLOUD_DAY, CLOUD_GOLD, rep() (+31 more)

### Community 23 - "numpy"
Cohesion: 0.11
Nodes (21): audio(), find_cuts(), gray_frames(), need_ffmpeg(), palette(), probe(), rgb_frame(), runs() (+13 more)

### Community 24 - "RenderQueueManager"
Cohesion: 0.12
Nodes (11): _queue_composition_for(), RenderQueueManager, on_progress(), on_stage(), resolve_render_lane(), test_cancelling_queued_item_skips_execution(), test_colab_and_local_lanes_run_concurrently(), test_deleting_finished_item_removes_it() (+3 more)

### Community 25 - "schema.py"
Cohesion: 0.11
Nodes (22): _badge_matches_scene(), build_scene_shots(), _canonical_speaker(), _derive_on_screen_text(), _extract_hud_badge_from_text(), _is_two_d_payload(), _lint_actor_id(), _lint_actor_id_key() (+14 more)

### Community 26 - "test_llm_resilience.py"
Cohesion: 0.08
Nodes (20): _FakeResponse, _once_then_succeed_side_effect(), _call(), _patch_all_providers(), _payload(), _scenes(), test_direct_episode_falls_back_to_deterministic_blueprint(), test_env_configured_tail_providers_sit_last() (+12 more)

### Community 27 - "post"
Cohesion: 0.10
Nodes (22): api_clips_upload(), api_import_script(), api_job_scene_audio_upload(), api_layer1_script(), api_layer2_scene(), api_layer2_upload_vo(), api_layer2_voice(), api_layer4_thumbnail() (+14 more)

### Community 28 - "test_sprint4_director_v3.py"
Cohesion: 0.12
Nodes (24): _camera_move_for_beat(), enrich_cinematography(), infer_beat_roles(), _map_speaker_name(), _bp(), _shot(), test_density_caps_ui_card_and_hero_prop_max_3(), test_director_imports_enrich_cinematography() (+16 more)

### Community 29 - "stageArchetypes.ts"
Cohesion: 0.11
Nodes (24): addBox(), addGlowDots(), basic(), buildIsoMinimap(), buildMetaphorVoid(), buildReskinnableRoom(), buildStageArchetype(), buildTransitStrip() (+16 more)

### Community 30 - "normalize_visual_render_mode"
Cohesion: 0.09
Nodes (24): api_create_job(), api_enqueue_render_queue(), api_farm_enqueue(), api_hooks(), api_layer3_direct(), api_layer3_render(), api_run_job(), api_save_blueprint() (+16 more)

### Community 31 - "providers.py"
Cohesion: 0.11
Nodes (20): _add_key(), build_google_ai_studio_request(), canonical_google_voice_name(), default_google_voice(), get_gemini_key_pool(), google_ai_studio_keys(), google_ai_studio_model(), google_ai_studio_tts_url() (+12 more)

### Community 32 - "toon.ts"
Cohesion: 0.07
Nodes (29): Arms, Blob, Build, BUILD, C3, clamp(), DEF_LIGHT, EyeK (+21 more)

### Community 33 - "editor.py"
Cohesion: 0.11
Nodes (17): ai_edits(), AiEditsRequest, Annotation, clear_frames(), frame_full(), frame_thumb(), get_episode(), _job() (+9 more)

### Community 34 - "normalize_channel_id"
Cohesion: 0.18
Nodes (22): normalize_channel_id(), default_cta_template_for_channel(), resolve_cta_template(), approve_episode(), count_all_needs_review(), _default_series(), _enrich_episode(), generate_next_scripts() (+14 more)

### Community 35 - "tts_export.py"
Cohesion: 0.13
Nodes (22): build_style_prompt(), build_tts_export(), clean_tts_line(), convert_hinglish_to_devanagari(), _decimal_to_hindi(), _deterministic_convert_line(), _deterministic_convert_token(), _display_speaker() (+14 more)

### Community 36 - "json"
Cohesion: 0.13
Nodes (17): test_kaand_mapping_correctness(), test_shots_and_render(), main(), env_exp(), fade(), main(), pick(), s_impact() (+9 more)

### Community 37 - "test_script_quality.py"
Cohesion: 0.09
Nodes (27): api_humanize_script(), HumanizeScriptRequest, _find_phrases(), humanize_script(), humanize_text(), _line_flag_reasons(), score_script_humanity(), _script_lines() (+19 more)

### Community 38 - "stitch_deadlock_ep.py"
Cohesion: 0.13
Nodes (16): build_final_command(), _concat_entry(), concat_sequence(), default_input_dir(), _first_existing(), log(), main(), _natural_key() (+8 more)

### Community 39 - "clipper.py"
Cohesion: 0.15
Nodes (20): _analyze_worker(), _asr_prog(), _dl_prog(), api_clipper_analyze(), api_clipper_delete_session(), api_clipper_layouts(), api_clipper_list_sessions(), api_clipper_render() (+12 more)

### Community 40 - "social_accounts.py"
Cohesion: 0.13
Nodes (21): api_delete_account(), _accounts_file(), _all_raw(), bind_account(), can_connect(), channel_bindings(), clip_link(), connect_finish() (+13 more)

### Community 41 - "script_quality.py"
Cohesion: 0.15
Nodes (24): build_ban_list(), _clamp_int(), contains_romanized_hindi(), _core_snippet(), default_script_style_for_channel(), extract_episode_number(), _extract_law_and_hashtags(), _fallback_hooks() (+16 more)

### Community 42 - "test_2d_frames.py"
Cohesion: 0.08
Nodes (17): default_visual_render_mode(), composition_for_visual_mode(), map_frames_to_shots(), _natural_frame_key(), sorted_frame_files(), sync_frames_to_public(), studio_client(), test_channel_defaults() (+9 more)

### Community 43 - "test_google_ai_studio.py"
Cohesion: 0.08
Nodes (19): _extract_gemini_tts_audio(), _walk(), _google_ai_studio_tts(), _invoke_google_tts(), _is_retryable_google_status(), prepare_tts_text(), _try_google(), _clear_google_env() (+11 more)

### Community 44 - "routes/publish.py"
Cohesion: 0.16
Nodes (20): api_bind_account(), api_connect_callback(), api_connect_start(), api_create_schedule(), api_delete_schedule(), api_get_apps(), api_list_accounts(), api_list_schedule() (+12 more)

### Community 45 - "RenderFarmManager"
Cohesion: 0.15
Nodes (6): RenderFarmManager, load(), on_progress(), on_stage(), _slug(), _WorkerEntry

### Community 46 - "insights.py"
Cohesion: 0.15
Nodes (16): account_for_channel(), _ig_host(), _cache_file(), _compute_best_hour_ist(), _extract_ist_hour(), _fetch_instagram_insights(), _fetch_youtube_insights(), get_live_insights() (+8 more)

### Community 47 - "test_audio_sync_guardrails.py"
Cohesion: 0.11
Nodes (13): _duration(), _make_mp4(), _shot(), test_draft_to_hd_reprobes_full_voice_duration(), test_layer2_upload_vo_default_is_no_trim(), _spy(), test_layer2_upload_vo_explicit_trim_is_conservative(), test_props_export_tags_every_word_with_shot_index() (+5 more)

### Community 48 - "render_deadlock.py"
Cohesion: 0.15
Nodes (15): align_phrases(), build_thriller_audio(), clean_and_prepare_scene(), draw_ab_overlay(), draw_captions(), draw_crimson_x(), draw_end_card(), find_assets() (+7 more)

### Community 49 - "bodyFront"
Cohesion: 0.18
Nodes (17): blobPts(), bodyFront(), drawArm(), hang(), sh(), bodySide(), curve(), hatBehind() (+9 more)

### Community 50 - "GeminiKeyPool"
Cohesion: 0.12
Nodes (4): _error_indicates_daily_quota(), GeminiKeyPool, test_gemini_key_pool_round_robin_and_cooldown(), test_google_tts_429_fails_over_to_key2_without_sleeping()

### Community 51 - "_map_whisper_words_to_scenes"
Cohesion: 0.09
Nodes (12): _complete_scene_word_timings(), _has_alnum(), _map_whisper_words_to_scenes(), _norm_tok(), _repair_whisper_scene_timing(), _silence_midpoints(), _alignment_dry_check(), _make_scenes() (+4 more)

### Community 52 - "test_layer2_voice_cast.py"
Cohesion: 0.17
Nodes (15): synthesize(), _fake_edge(), _fake_elevenlabs(), _fake_ffmpeg(), fake(), _fake_probe(), test_bgm_ducking_command_and_mix(), test_elevenlabs_multi_key_failover() (+7 more)

### Community 53 - "frontend/package.json"
Cohesion: 0.10
Nodes (25): dependencies, react@^18.3.1, react-dom@^18.3.1, react-router-dom@^7.18.7, devDependencies, @types/react@^18.3.12, @types/react-dom@^18.3.1, typescript@^5.6.3 (+17 more)

### Community 54 - "jobs.py"
Cohesion: 0.14
Nodes (12): _even(), _file_dir(), _filter_for(), RemoveRequest, _resolve_box(), _source(), watermark_presets(), watermark_preview() (+4 more)

### Community 55 - "llm.py"
Cohesion: 0.18
Nodes (13): get_channel_api_key(), _call_gemini(), _call_groq(), call_json_llm(), _run_once(), _call_nvidia(), _call_ollama(), _call_openrouter() (+5 more)

### Community 56 - "ingest.py"
Cohesion: 0.13
Nodes (10): media_info(), compute_loudness_per_second(), download_source_url(), extract_audio_16k(), ingest_local_video(), is_youtube_url(), _pick_biggest(), _QuietLogger (+2 more)

### Community 57 - "subprocess"
Cohesion: 0.14
Nodes (15): _local_render(), _render_on_this_pc(), blit(), build_base(), composite(), cut(), ease(), finish() (+7 more)

### Community 58 - "worker_client.py"
Cohesion: 0.13
Nodes (14): build_render_command(), compute_concurrency(), compute_mode_flags(), _env_concurrency(), normalize_compute_mode(), resolve_compute_mode(), worker_compute_mode(), test_build_render_command_inserts_composition_id() (+6 more)

### Community 59 - "colab_client.py"
Cohesion: 0.14
Nodes (11): get_colab_url(), _base_url(), check_colab_health(), colab_status(), diagnose_colab(), _ping_alive(), probe_colab(), _refresh_status() (+3 more)

### Community 60 - "pipeline.py"
Cohesion: 0.18
Nodes (13): job_visual_render_mode(), extract_frame(), apply_ai_edits(), create_and_queue_job(), _enforce_max_scene_duration(), _guard_idle(), _job_dir(), _qa_voice_wav() (+5 more)

### Community 61 - "upload_scheduler.py"
Cohesion: 0.21
Nodes (18): _build_ig_caption(), _day_ist(), delete_schedule_item(), enqueue_schedule(), _ensure_loaded(), _execute_item(), list_schedule(), _next_slot() (+10 more)

### Community 62 - "1. Stability Baseline — Verified Fixes (Prompts 2–6)"
Cohesion: 0.08
Nodes (22): 4.1 `backend/tmpdbg/` - already absent, 4.2 Unused / duplicate routes in `backend/app/api/routes/studio.py`, 4.3 The 3 pre-existing TypeScript errors in `engines/remotion-3d`, 4.5 Cross-reference, 4. Dead code & build errors, makeOutfit(), Cartoon3DSetId, getSetComponent() (+14 more)

### Community 63 - "time"
Cohesion: 0.25
Nodes (16): app_keys(), _check(), _fb_long(), _ig_token(), _instagram_finish(), _instagram_finish_fb(), _instagram_save(), _instagram_save_fb() (+8 more)

### Community 64 - "instagram_scheduler.py"
Cohesion: 0.21
Nodes (17): lifespan(), _claim_due_posts(), _connect(), _connection(), create_post(), _database_path(), _get_post(), initialize() (+9 more)

### Community 65 - "validate_blueprint"
Cohesion: 0.17
Nodes (14): EpisodeBlueprint, normalize_camera_move(), normalize_ui_card(), validate_blueprint(), _bp(), test_camera_move_all_presets_preserved(), test_camera_move_defaults_to_static_when_omitted(), test_camera_move_invalid_falls_back_to_static() (+6 more)

### Community 66 - "BaseModel"
Cohesion: 0.10
Nodes (15): api_farm_add_worker(), api_save_director_score(), api_save_job_metrics(), api_save_script(), api_save_seo(), ClipStitchRequest, ClipUploadRequest, FarmWorkerRequest (+7 more)

### Community 67 - "media.py"
Cohesion: 0.16
Nodes (14): _decode_audio_mono(), detect_music_beats(), extract_frames(), snap_blueprint_to_beats(), synthesize_shot_sfx_track(), _env_exp(), _fade(), _shaped_noise() (+6 more)

### Community 68 - "layouts_and_render.py"
Cohesion: 0.18
Nodes (12): _bgr(), build_clip_ass(), _build_layout_filter(), _clean_ass_text(), detect_facecam_box(), _fonts_dir(), _group_words(), _hook_events() (+4 more)

### Community 69 - "test_string_hygiene.py"
Cohesion: 0.11
Nodes (13): sanitize_romanized_line(), _make_job(), test_generate_storyboard_strips_devanagari_from_final_scene(), test_import_script_parses_bracket_and_colon_speakers(), test_normalize_scenes_strips_devanagari_and_placeholders(), test_resolve_series_cta_all_placeholder_variants_resolved(), test_resolve_series_cta_no_episode_strips_all_braces(), test_sanitizer_never_returns_next_num() (+5 more)

### Community 70 - "test_director_v2.py"
Cohesion: 0.15
Nodes (15): _split_sentences(), _split_text_into_beats(), _actor_ids(), _assert_no_mid_sentence_cuts(), test_director_lint_is_reexported_and_idempotent(), test_lint_preserves_count_and_populates_2d_on_screen_text(), test_lint_reframes_closeup_aimed_at_wrong_actor(), test_lint_repairs_duplicate_actors_and_offcamera_speaker() (+7 more)

### Community 71 - "ToonCharacter3D.tsx"
Cohesion: 0.13
Nodes (19): Current state, Dirty `pov_toon_3d` (Phase 1 + early Phase 2) — done, Last 3 commits, Still open on `pov_toon_3d`, Verification, Arm(), GEO, seedFrom() (+11 more)

### Community 72 - "engine.py"
Cohesion: 0.14
Nodes (9): _caption_filter(), _center_crop_filter(), _generate_ambient_audio(), generate_storyboard_card(), kaands(), _ken_burns_filter(), load_prompts(), run_render() (+1 more)

### Community 73 - "main.py"
Cohesion: 0.13
Nodes (8): active_worker_kind(), get_worker_url(), push_voice(), resolve(), tts(), api_health(), healthz(), run()

### Community 74 - "test_day8_caption_blackout.py"
Cohesion: 0.16
Nodes (12): _assert_full_line_no_repeat(), _build_pipeline(), _load(), _mp2_blueprint(), test_devanagari_scene_run_never_collapses_to_one_second(), test_every_shot_gets_captions_across_the_full_episode(), test_former_blackout_window_is_dense(), test_props_rebuild_the_full_line_from_the_layer_script() (+4 more)

### Community 75 - "render_page.mjs"
Cohesion: 0.10
Nodes (11): frames, { chromium }, die(), loadPlaywright(), MIME, opt, pageDir, pagePath (+3 more)

### Community 76 - "grade.ts"
Cohesion: 0.12
Nodes (16): E_CB, E_CR, GRADE_DAY, GRADE_DAY2, GRADE_DEADLOCK, GRADE_GOLDEN, GRADE_GOLDEN2, GRADE_NIGHT (+8 more)

### Community 77 - "series.py"
Cohesion: 0.19
Nodes (13): api_approve_episode(), api_generate_scripts(), api_get_series(), api_reject_episode(), api_run_queue(), api_update_series(), api_upload_scripts(), ApproveEpisodeRequest (+5 more)

### Community 78 - "test_sprint3_stages.py"
Cohesion: 0.16
Nodes (13): normalize_office_mood(), normalize_stage_config(), _bp(), test_normalize_stage_config_all_archetypes_preserved(), test_normalize_stage_config_defaults(), test_normalize_stage_config_full_spec(), test_normalize_stage_config_invalid_archetype_none(), test_normalize_stage_config_palette_fallback() (+5 more)

### Community 79 - "FakeHttpx"
Cohesion: 0.12
Nodes (5): FakeHttpx, _FakeResponse, _FakeStreamContext, _FakeStreamResponse, test_render_on_colab_uses_colab_worker_routes()

### Community 80 - "worker.py"
Cohesion: 0.19
Nodes (10): render_result(), render_start(), render_status(), RenderStartRequest, _run_render(), worker_config(), worker_diagnose(), worker_status() (+2 more)

### Community 81 - "cel_anime.py"
Cohesion: 0.16
Nodes (10): kaands(), render(), worker(), RenderIn, ShotIn, status(), thumbnail(), upload_shot_frame() (+2 more)

### Community 82 - "transcribe_and_rank.py"
Cohesion: 0.20
Nodes (10): _build_transcript_lines(), _clean_tag(), _curate_hashtags(), add(), _overlap_ratio(), rank_viral_moments(), _snap_to_words(), transcribe_audio_groq() (+2 more)

### Community 83 - "test_blueprint_shots.py"
Cohesion: 0.20
Nodes (9): build_scene_windows(), _assert_shot_invariants(), _build_words(), test_action_filtering_invalid_actions(), test_build_scene_shots_strict_1_to_1(), test_multi_action_normalization(), test_on_screen_text_survives_validation_and_props(), test_validate_blueprint_strict_1_to_1() (+1 more)

### Community 84 - "test_sprint2_hero_props.py"
Cohesion: 0.18
Nodes (13): normalize_hero_prop(), _bp(), test_hero_prop_all_types_round_trip(), test_hero_prop_invalid_type_dropped_in_blueprint(), test_hero_prop_omitted_backward_compatible(), test_normalize_hero_prop_all_types_preserved(), test_normalize_hero_prop_bad_position_dropped(), test_normalize_hero_prop_clamping() (+5 more)

### Community 85 - "three"
Cohesion: 0.16
Nodes (14): CARD_K, GRAD_K, GRAD_KB, TINT_K, createToonMaterial(), INK_OUTLINE_MATERIAL, ToonBox(), ToonBoxProps (+6 more)

### Community 86 - "test_render_farm.py"
Cohesion: 0.19
Nodes (9): _add_vm(), _FakeFarm, farm(), test_add_vm1_and_vm2(), test_auto_routes_to_shorter_queue(), test_cancel_queued_card_with_delete(), test_fifo_order_within_vm1(), test_parallel_execution_across_vm1_and_vm2() (+1 more)

### Community 87 - "test_v3_e2e.py"
Cohesion: 0.17
Nodes (7): isolated_env(), _make_synth_mp4(), _make_synth_wav(), test_stage3_custom_vo_upload_and_overwrite_guard(), test_stage5_audio_sfx_beats_still_and_qa(), test_stage7_clipper_ass_and_session_persistence(), test_stage8_upload_scheduler_native_youtube_and_oauth()

### Community 88 - "actors.ts"
Cohesion: 0.14
Nodes (16): cardCanvasCache, CardCanvasEntry, contactBlobMatCache, createContactBlobMaterial(), drawActorTexture(), EXPR_MAP, WARDROBE_ACCESSORIES, WARDROBE_HAIR_STYLES (+8 more)

### Community 89 - "test_instagram_publishing.py"
Cohesion: 0.15
Nodes (4): isolated_instagram(), test_offline_tunnel_returns_actionable_error(), test_publisher_failure_is_persisted_in_queue(), test_publisher_runs_create_poll_publish_with_channel_credentials()

### Community 90 - "worker_slots"
Cohesion: 0.18
Nodes (7): api_colab_diagnose(), api_colab_status(), colab_config(), ColabConfigRequest, worker_slots(), probe(), status()

### Community 91 - "instagram.py"
Cohesion: 0.18
Nodes (6): api_instagram_publish_now(), api_instagram_queue(), api_instagram_schedule(), api_public_instagram_media(), InstagramPublishRequest, InstagramScheduleRequest

### Community 92 - "WorkerBusyError"
Cohesion: 0.15
Nodes (6): api_delete_job(), api_delete_render_queue_item(), api_farm_delete_queue_item(), api_farm_remove_worker(), _revert_job_after_queue_cancel(), WorkerBusyError

### Community 93 - ".ell"
Cohesion: 0.27
Nodes (12): dmouth(), eye(), eyeKind(), faceFront(), faceSide(), footStroke(), fxCloud(), fxCreak() (+4 more)

### Community 94 - "WatermarkRemover.tsx"
Cohesion: 0.17
Nodes (9): PresetItem, WatermarkUpload, Box, Props, WatermarkRemover(), moveDrag(), startDrag(), toSourcePx() (+1 more)

### Community 95 - "qa.py"
Cohesion: 0.21
Nodes (5): build_contact_sheet(), check_final_mp4(), check_rendered_animation(), resolve_voice_master(), run_vision_qa()

### Community 96 - "resolve_speaker_voice"
Cohesion: 0.16
Nodes (10): canonical_speaker_id(), _entry_voice_and_provider(), _normalize_roster_map(), resolve_speaker_voice(), _sarvam_tts(), _try_sarvam(), test_resolve_speaker_voice_google_ai_studio_per_character(), test_cast_studio_roster_resolution_and_loader() (+2 more)

### Community 97 - "test_job_channel_reassign.py"
Cohesion: 0.23
Nodes (7): isolated_job(), _pending_youtube_channel(), _seed_pending_instagram(), _seed_pending_youtube(), test_reassigns_job_and_pending_schedules(), test_unschedulable_rows_fail_instead_of_publishing_to_old_channel(), test_update_schedule_false_only_moves_the_job()

### Community 98 - "remotion-3d/package.json"
Cohesion: 0.18
Nodes (13): devDependencies, @types/react@^18.3.12, @types/three@^0.169.0, typescript@^5.6.3, @types/react, typescript, name, private (+5 more)

### Community 99 - "dependencies"
Cohesion: 0.14
Nodes (14): dependencies, react@^18.3.1, react-dom@^18.3.1, @react-three/fiber@^8.17.10, @react-three/postprocessing@^2.16.3, remotion@^4.0.0, @remotion/cli@^4.0.0, @remotion/three@^4.0.0 (+6 more)

### Community 100 - ".poly"
Cohesion: 0.23
Nodes (12): swingArm(), ellPts(), fxBurst(), fxDrum(), fxPlank(), fxPuff(), fxSign(), fxSplash() (+4 more)

### Community 101 - "compilerOptions"
Cohesion: 0.14
Nodes (13): compilerOptions, allowImportingTsExtensions, isolatedModules, jsx, lib, module, moduleResolution, noEmit (+5 more)

### Community 102 - "The workflow"
Cohesion: 0.14
Nodes (13): 1. Open the folders, then brief and inspiration, 2. Choose the route, 3. Write the score, 4. Stills first, 5. Animate, 6. Sound, 7. Review before delivery, 8. Deliver (+5 more)

### Community 103 - "settings.py"
Cohesion: 0.19
Nodes (5): get_settings_snapshot(), KeyUpdate, update_key(), _write_env_value(), reset_gemini_key_pool()

### Community 104 - "apps_public"
Cohesion: 0.22
Nodes (9): _apps_file(), apps_public(), _apps_saved(), _env_first(), get_public_base_url(), ig_config(), is_public_https(), save_app() (+1 more)

### Community 105 - "thumbnail.py"
Cohesion: 0.26
Nodes (5): _font(), _is_devanagari(), _line_height(), render_thumbnail(), _wrap()

### Community 106 - "lensblur.ts"
Cohesion: 0.17
Nodes (5): LensBlur, LensBlurEffect, MAIN, PRE, Stage

### Community 107 - "ChannelContext.tsx"
Cohesion: 0.23
Nodes (11): ActiveChannel, ChannelPresetsMap, Props, ACTIVE_CHANNEL_STORAGE_KEY, ChannelContext, ChannelContextValue, ChannelProvider(), channelLabel() (+3 more)

### Community 110 - "instagram_publisher.py"
Cohesion: 0.23
Nodes (5): check_public_tunnel(), _credentials(), _public_base_url(), publish_reel(), _request_json()

### Community 111 - "The score: the six cues in depth"
Cohesion: 0.17
Nodes (11): 10. Order of work, 1. LIGHT, 2. TEXTURE, 3. DEPTH, 4. MOTION, 5. EFFECTS, 6. SOUND, 7. Colour (+3 more)

### Community 112 - "config.py"
Cohesion: 0.29
Nodes (6): get_kaggle_url(), set_colab_url(), set_kaggle_url(), set_worker_url(), worker_url_for(), _write_text()

### Community 113 - "compilerOptions"
Cohesion: 0.18
Nodes (10): compilerOptions, esModuleInterop, jsx, module, moduleResolution, noEmit, skipLibCheck, strict (+2 more)

### Community 114 - "get_channel_presets"
Cohesion: 0.31
Nodes (6): api_update_channel(), ChannelUpdateRequest, get_channel_presets(), _read_json_dict(), update_channel_config(), _write_json_dict()

### Community 115 - "Any"
Cohesion: 0.29
Nodes (5): api_upload_frames(), _frame_listing(), _job_shot_refs(), _mark_job_2d(), _read_blueprint()

### Community 117 - "Leviathon Studio v2.1"
Cohesion: 0.20
Nodes (9): API, GPU Worker (Kaggle T4 x2 / Colab T4), Leviathon Studio v2.1, Quick Start (Windows / Linux), Rendering: Draft vs HD, Local vs GPU, Repository Structure, Skills, Verification (+1 more)

### Community 118 - "The Score: <title>"
Cohesion: 0.22
Nodes (8): Approved, Inspiration, Not checked, Palette, Principles to show, Shot list, The Score: <title>, The six cues

### Community 119 - "publish_job"
Cohesion: 0.36
Nodes (3): _build_ig_caption(), _find_thumbnail(), publish_job()

### Community 121 - "The twelve principles of animation, as numbers and code"
Cohesion: 0.25
Nodes (7): A checklist before rendering, Camera, Text and graphics, The helpers, The twelve principles, The twelve principles of animation, as numbers and code, Timing table (frames at 30 fps)

### Community 122 - "Sound"
Cohesion: 0.25
Nodes (7): Check, Decide in the score, Effects made in code, Sound, The hits file, The mix, The user's music

### Community 124 - "The web routes: 2D canvas and three.js"
Cohesion: 0.29
Nodes (6): A recipe per cue, Pitfalls met while building the templates, with the fix, The frame contract, The web routes: 2D canvas and three.js, Which one, Working from a template

### Community 125 - "Leviathon Studio v3 - Read-Only Audit"
Cohesion: 0.33
Nodes (5): 1.2 Other runtime / sync bugs, 1. Runtime / audio-sync / 3D render bugs, 5. Suggested fix order (not applied), Leviathon Studio v3 - Read-Only Audit, TL;DR

### Community 126 - "_elevenlabs_tts"
Cohesion: 0.33
Nodes (3): _elevenlabs_api_keys(), _elevenlabs_tts(), _try_elevenlabs()

### Community 127 - "aansh-cel-anime — 1980s cel-anime music videos"
Cohesion: 0.33
Nodes (5): 1. The look (never change these), 2. Prompt book (what to hand the user), 3. The edit (scripts/), 4. Carousel (4:5, English), aansh-cel-anime — 1980s cel-anime music videos

### Community 128 - "Inspiration"
Cohesion: 0.33
Nodes (5): Asking, Inspiration, Looks to offer when there is no reference, Studying a reference, What to take and what never to copy

### Community 129 - "Review"
Cohesion: 0.33
Nodes (5): Fixing, Review, The final check (step 7), The still check (after step 4, on every key frame), What to tell the user

### Community 130 - "AGENTS.md"
Cohesion: 0.40
Nodes (3): Rule, Tech Stack, Verify Commands

### Community 131 - "_clean_cast_member"
Cohesion: 0.40
Nodes (4): _clean_cast_member(), Architecture, Episode blueprint (what Remotion actually receives), Routes (`main.py:42-52`)

### Community 132 - "_compute_merge_boundaries"
Cohesion: 0.40
Nodes (3): _compute_merge_boundaries(), group_consecutive_same_speaker_groups(), test_group_consecutive_same_speaker_and_char_weighted_boundaries()

### Community 133 - "_edge_tts"
Cohesion: 0.40
Nodes (3): _edge_tts(), _normalize_edge_hinglish(), _try_edge()

### Community 136 - "Leviathon Studio v3.0 — Release Readiness Report"
Cohesion: 0.50
Nodes (3): 3. Manual Checks Recommended Before / After Merge, 4. Verdict: **GO** (Pending Review & Commit), Leviathon Studio v3.0 — Release Readiness Report

### Community 139 - "cartoon-3d-short.md"
Cohesion: 0.50
Nodes (3): Director, Publish, Story

### Community 140 - "deadlock-2d-shorts.md"
Cohesion: 0.50
Nodes (3): Director, Publish, Story

### Community 141 - "hook-writer.md"
Cohesion: 0.50
Nodes (3): Director, Publish, Story

### Community 142 - "ig-caption.md"
Cohesion: 0.50
Nodes (3): Director, Publish, Story

### Community 143 - "ig-carousel.md"
Cohesion: 0.50
Nodes (3): Director, Publish, Story

### Community 144 - "ig-human.md"
Cohesion: 0.50
Nodes (3): Director, Publish, Story

### Community 145 - "ig-reel.md"
Cohesion: 0.50
Nodes (3): Director, Publish, Story

### Community 146 - "ig-story.md"
Cohesion: 0.50
Nodes (3): Director, Publish, Story

### Community 147 - "ig-viral.md"
Cohesion: 0.50
Nodes (3): Director, Publish, Story

### Community 148 - "lemo-opuscar.md"
Cohesion: 0.50
Nodes (3): Director, Publish, Story

### Community 149 - "pixelfx.md"
Cohesion: 0.50
Nodes (3): Director, Publish, Story

### Community 150 - "reference-style-replicator.md"
Cohesion: 0.50
Nodes (3): Director, Publish, Story

### Community 151 - "toonshorts.md"
Cohesion: 0.50
Nodes (3): Director, Publish, Story

### Community 152 - "video-shotcraft.md"
Cohesion: 0.50
Nodes (3): Director, Publish, Story

### Community 153 - "youtube-publishing.md"
Cohesion: 0.50
Nodes (3): Director, Publish, Story

### Community 154 - "youtube-shorts.md"
Cohesion: 0.50
Nodes (3): Director, Publish, Story

## Knowledge Gaps
- **1 isolated node(s):** `RFC-3339`
  These have ≤1 connection - possible missing edges or undocumented components. (Counts symbols only; 1297 node(s) total have ≤1 connection when file, concept and rationale nodes are included.)
- **18 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `_normalize_scenes()` connect `post` to `BaseModel`, `test_string_hygiene.py`, `story.py`, `studio.py`, `Any`, `1. Stability Baseline — Verified Fixes (Prompts 2–6)`, `normalize_visual_render_mode`?**
  _High betweenness centrality (0.143) - this node is a cross-community bridge._
- **Are the 2 inferred relationships involving `StudioWorkspace()` (e.g. with `3.3 Other duplicated controls / fields / state` and `1.3 UI duplicates removed (AUDIT §3)`) actually correct?**
  _`StudioWorkspace()` has 2 INFERRED edges - model-reasoned connections that need verification._
- **What connects `RFC-3339` to the rest of the system?**
  _1 weakly-connected nodes found - possible documentation gaps or missing edges._
- **Should `client.ts` be split into smaller, more focused modules?**
  _Cohesion score 0.02042322834645669 - nodes in this community are weakly interconnected._
- **Why does `StudioWorkspace()` connect `StudioWorkspace` to `client.ts`, `Btn`, `FrameEditor.tsx`, `SettingsPage.tsx`, `clip_stitcher.py`, `1. Stability Baseline — Verified Fixes (Prompts 2–6)`?**
  _High betweenness centrality (0.137) - this node is a cross-community bridge._
- **Are the 5 inferred relationships involving `validate_blueprint()` (e.g. with `.to_dict()` and `Pipeline`) actually correct?**
  _`validate_blueprint()` has 5 INFERRED edges - model-reasoned connections that need verification._
- **Should `StudioWorkspace` be split into smaller, more focused modules?**
  _Cohesion score 0.042002442002442006 - nodes in this community are weakly interconnected._