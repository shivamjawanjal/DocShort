# DocShort AI — System Lifecycle

**Version 1.0**
**Date:** 2026-07-12

---

## 1. Startup Sequence

```
┌──────────────────────────────────────────────────────────────────┐
│                      STARTUP SEQUENCE                            │
├──────────────────────────────────────────────────────────────────┤
│                                                                  │
│  1. CLI Entry Point                                              │
│     ├── docushort invoked with sys.argv                          │
│     ├── Parse command (generate | validate | cache | version)    │
│     └── Route to command handler                                 │
│                                                                  │
│  2. Configuration Loading                                        │
│     ├── Load defaults.yaml (packaged defaults)                   │
│     ├── Load user config file (if --config provided)             │
│     ├── Apply CLI flag overrides                                 │
│     ├── Validate merged config against schema                    │
│     └── Return frozen Config object                              │
│                                                                  │
│  3. Logging Initialization                                       │
│     ├── Create DocShortLogger instance                           │
│     ├── Configure stdout handler (human-readable)                │
│     ├── Configure file handler (JSON lines)                      │
│     ├── Set log level from Config.logging.level                  │
│     └── Log startup banner with version info                     │
│                                                                  │
│  4. Cache Initialization                                         │
│     ├── Create CacheManager instance                             │
│     ├── Initialize LRU in-memory store (max size from config)    │
│     ├── Initialize disk store (path from config)                 │
│     ├── Verify disk cache directory exists / create              │
│     ├── Load cache index from disk                               │
│     └── Log cache status (hits, misses, size)                    │
│                                                                  │
│  5. Project Manager Initialization                               │
│     ├── Project path resolved:                                     │
│     │   - If --project provided: use as-is                         │
│     │   - If --resume provided: discovery from working dir         │
│     │   - If generate --topic: create_project() at default path    │
│     │     (config.project_default_dir / topic sanitized as name)   │
│     ├── Call ProjectManager.open_project(path)                     │
│     │   or ProjectManager.create_project(name, path)               │
│     ├── Acquire advisory lock on project.lock (shared)             │
│     ├── Log project loaded: project_id, name, root path            │
│     └── Return ProjectContext                                       │
│                                                                  │
│  6. Asset Manager Initialization                                  │
│     ├── Create AssetManager instance (ProjectContext, AssetConfig) │
│     ├── Load asset_index.json (if exists)                          │
│     ├── Verify asset directories (assets/, cache/)                │
│     └── Log asset count and cache status                           │
│                                                                  │
│  7. Timeline Engine Initialization                                │
│     ├── Create TimelineEngine instance (ProjectContext,            │
│     │   Config, AssetManager)                                      │
│     ├── Load existing timeline (if exists in project)              │
│     ├── Validate loaded timeline (Structural mode)                 │
│     ├── Register event listeners (logging, dirty tracking)         │
│     └── Log timeline status (scenes, tracks, duration)             │
│                                                                  │
│  8. Template Manager Initialization                              │
│     ├── Load all template YAML files from templates/presets/     │
│     ├── Parse and validate template structures                   │
│     └── Log loaded templates count                               │
│                                                                  │
│  9. Plugin Manager Initialization                                │
│     ├── Scan plugin directories from config                      │
│     ├── For each valid plugin file:                              │
│     │   ├── Load Python module                                   │
│     │   ├── Verify plugin protocol (has required hooks)          │
│     │   └── Register hook handlers                               │
│     ├── Log loaded plugins                                       │
│     └── (Non-fatal: plugin load failures logged as warnings)     │
│                                                                  │
│ 10. AI Director Initialization                                   │
│     ├── Initialize LLM client (API key, endpoint, model)         │
│     ├── Verify connectivity (health check / lightweight call)    │
│     ├── Load prompt templates from prompts/ directory            │
│     └── Log AI director ready                                    │
│                                                                  │
│ 11. Workflow Engine Initialization                               │
│     ├── Load stage graph definition (default pipeline)           │
│     ├── Create StageGraph with topological ordering              │
│     ├── Validate all stage modules are importable                │
│     ├── Initialize checkpoint system for resume support          │
│     └── Log pipeline ready with stage list                       │
│                                                                  │
│ 12. Pipeline Execution                                           │
│     ├── Fire plugin hook: before_pipeline                        │
│     ├── Execute stages in dependency order:                      │
│     │   ├── Stage 1: Script Generation                           │
│     │   ├── Stage 2: Scene Planning                              │
│     │   ├── Stage 3: Narration Generation                        │
│     │   ├── Stage 4: Asset Selection                             │
│     │   ├── Stage 5: Timeline Generation                         │
│     │   ├── Stage 6: AITL Validation (pre-render)                │
│     │   └── Stage 7: Render (Rust subprocess)                    │
│     ├── Fire plugin hook: after_render                           │
│     └── Return output path to CLI                                │
│                                                                  │
└──────────────────────────────────────────────────────────────────┘
```

---

## 2. Shutdown Sequence

### 2.1 Normal Shutdown (Success)

```
Pipeline completes successfully
    │
    ├── 1. Finalize artifact manifest (write all paths, checksums)
    ├── 2. Fire plugin hook: after_render (if not already fired)
    ├── 3. Log final summary (duration, file size, scenes)
    ├── 4. CacheManager.flush() (write LRU index to disk)
    ├── 5. Close all log file handles
    ├── 6. Return exit code 0
    └── 7. CLI displays success message + output path
```

### 2.2 Normal Shutdown (User Interrupt)

```
User sends SIGINT / Ctrl+C
    │
    ├── 1. Workflow Engine receives interrupt signal
    ├── 2. If rendering (subprocess):
    │       ├── Send SIGTERM to Rust renderer
    │       ├── Wait for graceful shutdown (5 second timeout)
    │       └── Force kill if timeout exceeded
    ├── 3. Write partial AITL to project directory (checkpoint)
    ├── 4. Log "Interrupted by user — checkpoint saved"
    ├── 5. Cleanup temporary files (not checkpoints)
    ├── 6. Return exit code 130
    └── 7. CLI displays interrupt message + resume command
```

### 2.3 Error Shutdown (Stage Failure)

```
Stage fails after all retries exhausted
    │
    ├── 1. Log error with full context (stage name, exception, AITL snapshot)
    ├── 2. Write partial AITL with error metadata to project directory
    ├── 3. Write error report (JSON) to project directory
    ├── 4. Kill any running subprocesses (Rust renderer if active)
    ├── 5. Cleanup temporary files (keep partial AITL for debugging)
    ├── 6. Return exit code 2
    └── 7. CLI displays error message + path to error report
```

---

## 3. Stage Execution Protocol

Each stage follows a strict protocol:

```
┌──────────────────────────────────────────┐
│           STAGE EXECUTION PROTOCOL       │
├──────────────────────────────────────────┤
│                                          │
│  1. Check for existing checkpoint        │
│     ├── If checkpoint exists AND resume: │
│     │     Skip stage, return cached AITL │
│     └── Else: continue                   │
│                                          │
│  2. Load input AITL                      │
│     ├── Read from previous stage output  │
│     ├── Validate AITL (AITLValidator)    │
│     └── Error → abort stage              │
│                                          │
│  3. Execute stage logic                  │
│     ├── Process AITL data                │
│     ├── Report progress to WorkflowEng.  │
│     └── Error → retry (up to N times)    │
│                                          │
│  4. Validate output AITL                 │
│     ├── Check schema conformance         │
│     ├── Check semantic rules             │
│     └── Error → retry                    │
│                                          │
│  5. Write checkpoint                     │
│     ├── Write AITL to project/aitl/      │
│     ├── Register in artifact manifest    │
│     └── Log stage completion             │
│                                          │
│  6. Fire after-stage plugin hook         │
│     ├── Pass AITL context to plugins     │
│     └── Merge plugin modifications       │
│                                          │
│  7. Return output AITL path              │
│                                          │
└──────────────────────────────────────────┘
```

---

## 4. Config Loading Sequence

```
load_config(config_path, cli_overrides)
    │
    ├── 1. Load defaults.yaml from package data
    │       └── Returns dict with all default values
    │
    ├── 2. If config_path provided:
    │       ├── Read YAML file
    │       ├── Validate file exists and is readable
    │       ├── Parse YAML to dict
    │       └── Merge into defaults (_merge_dicts)
    │
    ├── 3. Apply CLI overrides:
    │       ├── Flatten CLI override dict
    │       ├── Walk nested config dict and apply overrides
    │       └── Preserve type from defaults (no string→int coercion errors)
    │
    ├── 4. Validate merged config:
    │       ├── Check required fields present
    │       ├── Check type correctness
    │       ├── Check value ranges (e.g., fps > 0, duration > 0)
    │       └── Error → raise ConfigError with path + expected + actual
    │
    ├── 5. Construct Config frozen dataclass
    │
    └── 6. Return Config
```

### Config Merge Priority (highest wins)

| Priority | Source |
|----------|--------|
| 1 (highest) | CLI flags (`--duration 120`) |
| 2 | User config file (`--config custom.yaml`) |
| 3 (lowest) | `defaults.yaml` (packaged) |

---

## 5. Plugin Loading Sequence

```
PluginManager.discover(paths)
    │
    ├── For each path in paths:
    │   ├── If file: check if valid Python module
    │   ├── If directory: walk for *.py files
    │   └── Add to candidate list
    │
    ├── For each candidate:
    │   ├── Load module (importlib)
    │   ├── Check for Plugin class or hook functions
    │   ├── Verify implements required interface:
    │   │   ├── Has plugin_name attribute
    │   │   ├── Has hook_handlers dict mapping HookPoint→function
    │   │   └── Hook functions accept (context: dict) → dict
    │   ├── Register handlers in hook registry
    │   └── Log success or warning
    │
    └── Return list of loaded PluginInfo
```

### Plugin Isolation

Each plugin runs in a try/except block. A crashing plugin does not crash the pipeline:

```
try:
    result = plugin_handler(context)
except Exception as e:
    logger.warn(f"Plugin {plugin.name} failed at hook {hook_point}: {e}")
    # Continue without plugin modification
    result = context
```

---

## 6. Rust Renderer Lifecycle

### 6.1 Startup

```
Binary invoked: renderer --input final.aitl.json --output output.mp4
    │
    ├── 1. Parse CLI arguments (clap or manual)
    ├── 2. Read AITL JSON file into memory
    ├── 3. Parse AITL into Rust structs (serde deserialize)
    ├── 4. Validate AITL structs (semantic checks not in JSON schema)
    ├── 5. Discover FFmpeg binary (which crate, cached path)
    │       ├── ffmpeg_path() → PathBuf
    │       ├── Verify: ffmpeg -version
    │       └── Initialize audio_mixer: AudioMixer::new()
    │           video_encoder: VideoEncoder::new(config, path)
    │           audio_encoder: AudioEncoder::new(config, path)
    │           muxer: Muxer (static methods)
    ├── 6. Resolve all asset references (AssetCache)
    ├── 7. Log renderer initialized
    └── 8. Begin frame loop
```

### 6.2 Frame Loop (per scene)

```
for each scene in timeline:
    scene.load_assets_into_memory()  // batch load for speed
    for frame_idx in 0..scene.frame_count:
        render_scene_frame(scene, frame_idx)
    scene.unload_assets()
```

### 6.3 Shutdown

```
Frame loop complete
    │
    ├── 1. Flush encoder buffers:
    │       ├── video_encoder_send_frame(NULL) // drain
    │       ├── audio_encoder_send_samples(NULL, 0)
    │       └── Collect remaining packets
    ├── 2. Close muxer: muxer_close()
    ├── 3. Destroy encoders:
    │       ├── video_encoder_destroy()
    │       ├── audio_encoder_destroy()
    │       └── audio_engine_destroy()
    ├── 4. Verify output (duration, frames, size)
    ├── 5. Write render report JSON to stdout
    └── 6. Exit with code 0
```

---

## 7. Error Handling & Recovery

### 7.1 Error Categories

| Category | Examples | Recovery |
|---|---|---|
| **User error** | Invalid topic, missing config, bad args | Print help, exit 1 |
| **Configuration error** | Invalid YAML, missing required field | Print field + expected, exit 1 |
| **Network error** | LLM API timeout, stock API down | Retry 3× backoff, then fallback |
| **Asset error** | No images found, download corrupt | Log warning, generate via SD |
| **LLM error** | Rate limit, bad response, content filter | Retry with backoff, cached fallback |
| **Render error** | Invalid AITL, encoder failure, disk full | Abort stage, write partial output |
| **Plugin error** | Plugin crash, invalid hook return | Log warning, continue without plugin |

### 7.2 Retry Policy

```
Retry with exponential backoff:
  - max_retries: 3 (configurable per stage)
  - base_delay: 1 second
  - backoff_factor: 2
  - max_delay: 30 seconds
  - retryable_exceptions: [TimeoutError, ConnectionError, APIError, RateLimitError]
  - non_retryable: [ConfigError, ValidationError, TypeError]
```

### 7.3 Graceful Degradation

Where possible, the pipeline degrades gracefully rather than failing:

| Failure | Degradation |
|---|---|
| TTS API unavailable | Use fallback TTS (eSpeak / pyttsx3), log warning |
| Stock image API unavailable | Skip to Stable Diffusion generation |
| Stable Diffusion unavailable | Use solid color backgrounds with text overlays |
| LLM API rate limited | Use cached prompt template, log warning |
| Asset download corrupt | Retry once, then remove from timeline |

### 7.4 Checkpoint / Resume

After each successful stage, the Workflow Engine writes a checkpoint file to track pipeline state:

```
<project_root>/
  timeline/
    01_script_gen.aitl.json
    02_scene_planner.aitl.json
    03_narration_gen.aitl.json
    04_asset_selection.aitl.json
    05_timeline_gen.aitl.json
  checkpoints/
    script_gen.json
    scene_planner.json
    narration_gen.json
  project.yaml        ← metadata, checkpoint index, asset index
```

#### 7.4.1 Checkpoint Invalidation Criteria
Checkpoints are cached intermediate AITL files, but the system must guarantee correctness by invalidating stale cache entries. Invalidation occurs under the following checks:
1. **File Modification Time (mtime) Checks**: The engine checks the mtime of all referenced local assets and configuration inputs. If any local asset file or config file modification timestamp is newer than the checkpoint file's creation timestamp, that stage and all dependent subsequent stages are invalidated.
2. **Configuration Signature Mismatch**: The config hash (including CLI overrides and template selections) is stored inside the checkpoint metadata. If the hash of the current configuration differs from the stored configuration signature, the checkpoint is invalidated.
3. **Stage Dependency Invalidation**: If an early stage (e.g. `script_gen`) is invalidated, all downstream stages (e.g. `narration_gen`, `asset_selection`) are automatically invalidated and marked for regeneration.

#### 7.4.2 Parallel Stage Isolated Execution & Deep Merging
When stages run in parallel (e.g., narration generation and asset selection executing concurrently), they run in isolated workspace subdirectories to prevent write conflicts. Once both complete, a **Deep Merge** is performed by the Timeline Generator:
1. **Deep Merge of Asset Catalogs**: The engine merges the `assets` dictionary from both stages. If duplicate asset IDs exist with different specifications, validation fails with a fatal error; otherwise, they are combined.
2. **Track Concatenation**: Visual and audio tracks from parallel stages are sorted by timeline order and concatenated. The system ensures that track kind rules (e.g., separating captions from video) are strictly preserved during concatenation.
3. **Timeline Continuity Verification**: The merger validates that the timeline ranges for all segments are sequential and do not conflict or overlap unexpectedly, confirming timeline continuity.

#### 7.4.3 Resume Diagnostics & Recovery
When resuming a pipeline via:
```bash
docushort generate --resume <project_id>
```
The Workflow Engine runs active diagnostics before resuming execution:
- It checks each checkpoint file against the invalidation rules (mtime, config mismatch).
- If validation fails, it prints a diagnostic warning to stdout (e.g. `[Warning] Checkpoint timeline/03_narration_gen.aitl.json is stale (mtime mismatch of asset 'narration.wav'). Invalidation cascading to subsequent stages.`).
- It automatically falls back to a clean rebuild of the invalidated stages, skipping only the verified, clean checkpoints. This ensures deterministic outputs without stale assets.

---

## 8. Thread Lifecycle

### 8.1 Python Thread Model

```
Main Thread (async):
    │
    ├── CLI parser
    ├── Config loader
    ├── Workflow Engine
    │       │
    │       ├── Stage 1: Script Gen (async LLM call)
    │       ├── Stage 2: Scene Planner (async LLM call)
    │       ├── Stage 3: Narration Gen (async TTS)
    │       ├── Stage 4: Asset Selection (async downloads)
    │       ├── Stage 5: Timeline Gen (sync assembly)
    │       ├── Stage 6: Validate (sync)
    │       └── Stage 7: Render (subprocess, async read stdout)
    │
    └── Progress display (stdout write)
```

No Python threads are created. All concurrency is handled via `asyncio` for I/O-bound tasks. The subprocess for the Rust renderer runs in its own OS process.

### 8.2 Rust Thread Pool

```
Rust Renderer (main thread):
    │
    ├── Parse AITL, resolve assets (single-threaded)
    │
    ├── Frame Loop:
    │   ├── Per-frame motion compute (single-threaded, cheap)
    │   │
    │   ├── Per-frame effects (rayon thread pool):
    │   │   ├── Thread 1: blur effect on layer 1
    │   │   ├── Thread 2: color grade on layer 2
    │   │   ├── Thread 3: compositing sub-region A
    │   │   ├── Thread 4: compositing sub-region B
    │   │   └── ...
    │   │
    │   └── Encode frame (FFmpeg subprocess)
    │
    └── Audio mixing + muxing (single-threaded)
```

### 8.3 FFmpeg Subprocess Thread Model

```
Audio Engine / FFmpeg Engine:
    ├── Called via std::process::Command (subprocess spawn)
    ├── Blocking call (waits for FFmpeg to complete)
    ├── No internal threads in Rust
    └── FFmpeg may spawn internal threads for codec operations
        (managed by FFmpeg internally, no DocShort intervention)
```

---

## 9. Resource Cleanup Guarantees

| Resource | Cleanup Point | Method |
|---|---|---|
| Temporary AITL files | On success | Removed from timeline/, only final kept |
| Downloaded assets | Eviction | CacheManager LRU eviction, or `cache clean` |
| LLM API connections | After each call | Connection pool close (httpx/requests) |
| Rust subprocess | On pipeline end | SIGTERM → wait → SIGKILL if timeout |
| FFmpeg subprocess | On process end | Stdin drop → wait for exit |
| FFmpeg codec contexts | On encoder finish | FFmpeg process cleanup (automatic) |
| Audio temp files | After mix | TempDir drop (automatic) |
| Log file handles | On shutdown | Logger.close() |
| Timeline Engine | On project close | Auto-save if dirty, flush event listeners |
| Project directory | `docshort cache clean` or manual | User-controlled |

---

## 10. Startup Configuration Validation Rules

The following validation rules are applied to the merged configuration at startup:

| Field | Rule |
|---|---|
| `render.fps` | Must be 24, 25, 30, 48, 50, or 60 |
| `render.resolution.width` | Must be > 0, even number, ≤ 7680 |
| `render.resolution.height` | Must be > 0, even number, ≤ 4320 |
| `project.duration` | Must be between 30 and 3600 seconds |
| `ai.model` | Must be a recognized model string |
| `ai.api_key` | Must be set (if not using local LLM) |
| `cache.max_disk_size_mb` | Must be between 100 and 100000 |
| `logging.level` | Must be DEBUG, INFO, WARN, or ERROR |
| `assets.stock_sources` | Must be subset of [pexels, unsplash, sd] |

## 11. Engineering Lifecycle

DocShort follows a specification-first engineering workflow.

Every feature and module progresses through the following stages:

1. Task Specification
2. Platform CTO Architecture Review
3. Implementation Plan
4. Implementation
5. Milestone Review
6. Integration
7. Implementation Summary
8. Final CTO Approval
9. Documentation Update
10. Release

## Engineering Roles

Platform CTO
• Architecture
• Reviews
• Quality Gates

Platform Engineer
• Implementation
• Refactoring
• Testing

Timeline Engineer
• Timeline subsystem

Integration Engineer
• Wiring modules
• CLI
• Configuration
• Logging

Documentation Engineer
• Specifications
• ADRs
• Session Logs
• Changelogs

## Quality Gates

A module cannot progress until the current gate is approved.

Gate 1 — Specification
✓ Requirements complete
✓ Architecture consistent

Gate 2 — Planning
✓ File plan complete
✓ APIs defined

Gate 3 — Implementation
✓ Builds
✓ Tests
✓ Ruff
✓ mypy

Gate 4 — Integration
✓ Integrated with dependencies
✓ End-to-end verified

Gate 5 — Release
✓ Documentation updated
✓ Session Log updated
✓ CTO approval