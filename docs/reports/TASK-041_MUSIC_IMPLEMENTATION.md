# TASK-041 — Music Source + MusicClip Producer (close L3)

**Date:** 2026-07-31
**Scope:** Add documentary background music to the generation pipeline — the last missing PRD headline feature (PRD.md:81 music bed; TASK-039 audit L3, TASK-040 audit).
**Result:** ✅ **L3 closed — every PRD feature now has an upstream implementation.**

---

## 1. Executive Summary

TASK-041 adds a music step to `TimelineGenerator.generate()` that searches a music
source through the existing asset-search infrastructure (TASK-035/036/037) and attaches
a `MusicClip` to each narrated scene, so the renderer's already-tested MusicClip +
ducking support is actually fed real music assets end to end.

- **No new dependencies.** The Freesound provider (`FreesoundProvider`,
  `FreesoundProviderAdapter`, `plugin.toml`) already existed from TASK-037; the music
  step reuses `AssetSearchService`, `Cache`, and `PluginManager`.
- **Deterministic asset ids** (`music-<sha256(url)[:16]>`) — identical searches reuse
  assets across runs, mirroring the narration asset id approach.
- **Safe degradation** — a per-scene search/registration failure logs a warning and
  leaves the scene narration-only; it never fails the render.
- **Track overlap bug fixed** — scenes with narration + music now allocate two audio
  tracks (`"Narration"` + `"Music"`) instead of one overlapping track (TV-009-style).
- **CLI wiring** — `docshort generate` builds the music search service when
  `FREESOUND_API_KEY` is set (env overrides config); disabled/keyless runs stay
  narration-only.
- **20 new tests**; full suite green: 9,431 passed / 1 skipped / 0 failed.

---

## 2. Design

### 2.1 Where music enters the pipeline

```
TimelineGenerator.generate()
  → _validate_generate_inputs()
  → _attach_music()                    ← NEW: attach_music_plans() (music_step.py)
  → TimelineBuilder.build()            → per-scene MusicClip → MusicTrack → TimelineSegment
  → _compute_cache_key()               ← includes music_search_service-active flag
```

The generator constructor gains an optional `music_search_service:` parameter. When
absent, behavior is byte-identical to before (narration-only). No new
`WorkflowStage`; the step lives inside the existing generate call, preserving
checkpoint/resume semantics.

### 2.2 Music step (`music_step.py`)

- `MusicSearchService` — structural Protocol (`search(SearchQuery) -> list[AssetSearchResult]`),
  satisfied by `AssetSearchService`.
- `attach_music_plans(story_plan, asset_manager, music_search)`:
  - Returns a new `StoryPlan` via `dataclasses.replace` — never mutates the input.
  - Skips scenes without narration (music bed belongs with narration) and scenes whose
    `MusicPlan.asset` is already resolved (explicit plan wins).
  - Per scene: `_music_query()` (scene name, fallback `"ambient"`) → `_select_music()`
    (first ranked result, `media_type="music"`, duration ≥ scene duration when known)
    → `_register_music_asset()` (`register_asset(remote://…, asset_id=music-<sha256(url)[:16]>)`,
    reuse via `find_asset(..., by="id")`).
- `_music_query()` is a naive heuristic (`ponytail:` ceiling noted in code) — ScenePlanner
  will later emit explicit `MusicPlan.query`; the step already honors one if present.

### 2.3 Track allocation fix

Narration + music previously shared a single audio track → overlapping segments (TV-009).
`_compute_audio_track_count()` now returns 2 when a scene has both narration and music;
`_populate_audio_tracks()` puts narration on `audio_tracks[0]` and music on
`audio_tracks[1]` (fallback `[0]`). The second track is named `"Music"` and its metadata
carries `audio_track_index`.

### 2.4 Config & CLI

- `config/models.py`: `_StockSources.freesound` (`enabled=True`); `provider_priority`
  default includes `freesound` before `ai_image`.
- `cli/commands/generate.py` `_create_music_search_service(cfg)`:
  - `FREESOUND_API_KEY` env var wins over `assets.stock_source_config.freesound.api_key`.
  - Deferred imports (`AssetSearchService`, `FreesoundProviderAdapter`, `Cache`,
    `PluginManager`) — no new CLI dependencies, lazy startup.
  - Disabled or keyless → `None` → narration-only.

---

## 3. Files Changed

| File | Change |
|---|---|
| `src/docshort/timeline_generator/music_step.py` | **NEW** — music step (Protocol, attach, register, query) |
| `src/docshort/timeline_generator/generator.py` | `music_search_service` param; `_attach_music`; cache key, asset refs, preview, track kinds |
| `src/docshort/timeline_generator/track_allocator.py` | 2 audio tracks when narration+music |
| `src/docshort/timeline_generator/segment_factory.py` | narration → track 0, music → track 1 |
| `src/docshort/config/models.py` | `freesound` stock source; provider_priority default |
| `src/docshort/cli/commands/generate.py` | `_create_music_search_service(cfg)` |
| `src/tests/test_music_step.py` | **NEW** — 11 unit tests |
| `src/tests/test_generator_music.py` | **NEW** — 7 generator integration tests |
| `src/tests/test_pipeline_seam.py` | 2 E2E music tests + fakes |
| `src/tests/test_provider_plugin_registration.py` | `test_full_flow_multiple_managers` selects pexels by ID |

---

## 4. Test Coverage

| Test file | Covers |
|---|---|
| `test_music_step.py` (11) | deterministic ids; attach to narrated scenes; non-narrated/resolved untouched; empty results; search failure degradation; asset reuse; query media_type/duration; input immutability; `"ambient"` fallback |
| `test_generator_music.py` (7) | generate attaches MusicClip; no-service narration-only; missing music asset fails with `asset_id == "music-missing"`; explicit music preserved; preview counts (segment/track); cache key differs |
| `test_pipeline_seam.py` (2) | E2E: music clip present when service configured / absent without |

Existing coverage reused: MusicClip model/serializer/validator tests
(`test_timeline_models.py`, `test_timeline_serializer.py`, `test_timeline_validator.py`)
and workflow asset resolution (`test_workflow_asset_resolution.py`).

---

## 5. Quality Gates

| Gate | Result |
|---|---|
| `ruff check src/docshort` | All checks passed |
| `ruff format --check src/docshort` | All formatted |
| `mypy src/docshort` (strict) | 0 errors |
| `pytest src/tests -q --ignore=src/tests/test_narration_kokoro_provider.py` | **9,431 passed, 1 skipped, 0 failed** |
| `cargo fmt --all --check` (renderer/) | clean |
| `cargo clippy --workspace --all-targets -- -D warnings` (renderer/) | clean |
| `cargo test --workspace` (renderer/) | 335+ passed, 0 failed |

`test_narration_kokoro_provider.py` excluded: requires `numpy` (kokoro TTS extra), a
pre-existing environment limitation documented since TASK-039.

---

## 6. Risks & Known Ceilings

- **Music query heuristic** (`ponytail:` in `music_step.py`): scene-name query with
  `"ambient"` fallback. Upgrade path: ScenePlanner emits explicit `MusicPlan.query`.
- **Config `freesound.api_key`** is read by the CLI helper but the stock-source config
  surface remains otherwise unwired (TASK-042 classification, unchanged).
- **Live-network dependency**: real music search requires `FREESOUND_API_KEY` and network
  access; tests use fakes. A golden E2E with a real key is TASK-043 material.
- **Ducking** in the renderer is already implemented and tested; this task feeds it
  music. Per-track volume/fade/loop AITL control remains TASK-038 M6.

---

## 7. Conclusion

L3 (music bed) is closed: `docshort generate` can now produce timelines with real
`MusicClip`s sourced through the provider/plugin framework, with deterministic ids,
safe degradation, and no regression to narration-only behavior. All PRD headline
features now have upstream implementations. Next: TASK-043 (release hardening: golden
E2E test, telemetry, benchmark CI gate).
